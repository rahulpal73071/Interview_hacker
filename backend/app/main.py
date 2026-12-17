"""FastAPI entrypoint for InterviewPilot local backend service."""

from __future__ import annotations

import logging
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import (
    FastAPI,
    File,
    Form,
    HTTPException,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.middleware.cors import CORSMiddleware

from app.audio.devices import list_audio_devices
from app.audio.transcriber import StreamingTranscriber
from app.config import RuntimeConfigStore
from app.database import Database
from app.intelligence.llm_router import LLMRouter
from app.knowledge.parser import chunk_document, extract_text_from_file
from app.knowledge.retriever import KnowledgeRetriever
from app.models.schemas import (
    AIProvider,
    AudioDeviceInfo,
    DocumentRecord,
    DocumentType,
    ManualAskRequest,
    SessionCreateRequest,
    SessionRecord,
    SessionUpdateRequest,
    SettingsUpdateRequest,
)
from app.pipeline.orchestrator import SessionOrchestrator

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("interviewpilot.backend")


class AppState:
    def __init__(self) -> None:
        self.started_at = time.monotonic()
        self.config_store = RuntimeConfigStore()
        self.db = Database(self.config_store.settings.db_path)
        self.retriever = KnowledgeRetriever(self.db)
        self.transcriber = StreamingTranscriber(self.config_store.settings)
        self.llm_router = LLMRouter(self.config_store.settings)
        self.orchestrators: dict[str, SessionOrchestrator] = {}

    async def get_or_create_orchestrator(self, session_id: str) -> SessionOrchestrator:
        if session_id in self.orchestrators:
            return self.orchestrators[session_id]
        session = await self.db.get_session(session_id)
        if not session:
            raise HTTPException(status_code=404, detail="Session not found")
        orch = SessionOrchestrator(
            session=session,
            db=self.db,
            config_store=self.config_store,
            retriever=self.retriever,
            transcriber=self.transcriber,
            llm_router=self.llm_router,
        )
        self.orchestrators[session_id] = orch
        return orch


state: AppState | None = None


def get_state() -> AppState:
    if state is None:
        raise RuntimeError("Application state not initialized")
    return state


@asynccontextmanager
async def lifespan(app: FastAPI):
    global state
    st = AppState()
    await st.db.connect()
    await st.retriever.rebuild_index()
    state = st
    logger.info("InterviewPilot backend ready (data dir: %s)", st.config_store.settings.data_dir)
    try:
        yield
    finally:
        for orch in list(st.orchestrators.values()):
            await orch.shutdown()
        st.transcriber.shutdown()
        await st.db.close()
        state = None


app = FastAPI(title="InterviewPilot Backend", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
async def health() -> dict[str, Any]:
    st = get_state()
    return {
        "status": "ok",
        "version": "1.0.0",
        "uptime_sec": round(time.monotonic() - st.started_at, 2),
        "data_dir": str(st.config_store.settings.data_dir),
    }


@app.get("/api/devices", response_model=list[AudioDeviceInfo])
async def get_devices() -> list[AudioDeviceInfo]:
    return list_audio_devices()


@app.get("/api/settings")
async def get_settings() -> dict[str, Any]:
    return get_state().config_store.public_summary()


@app.put("/api/settings")
async def update_settings(req: SettingsUpdateRequest) -> dict[str, Any]:
    st = get_state()
    updates = req.model_dump(exclude_none=True)
    if "default_provider" in updates and isinstance(updates["default_provider"], AIProvider):
        updates["default_provider"] = updates["default_provider"].value
    if "stt_engine" in updates:
        updates["stt_engine"] = updates["stt_engine"].value
    st.config_store.save(updates)
    return st.config_store.public_summary()


# ------------------------------------------------------------------
# Knowledge Base Documents
# ------------------------------------------------------------------
@app.post("/api/documents", response_model=DocumentRecord)
async def upload_document(
    file: UploadFile = File(...),
    doc_type: DocumentType = Form(DocumentType.RESUME),
    pinned: bool = Form(True),
) -> DocumentRecord:
    st = get_state()
    filename = Path(file.filename or "document.txt").name
    suffix = Path(filename).suffix.lower()
    if suffix not in {".pdf", ".docx", ".txt", ".md"}:
        raise HTTPException(
            status_code=400,
            detail="Unsupported file type. Upload PDF, DOCX, TXT, or Markdown.",
        )

    doc_id = uuid.uuid4().hex[:12]
    dest = st.config_store.settings.uploads_dir / f"{doc_id}_{filename}"
    content_bytes = await file.read()
    dest.write_bytes(content_bytes)

    raw_text = extract_text_from_file(dest)
    if not raw_text.strip():
        dest.unlink(missing_ok=True)
        raise HTTPException(
            status_code=400,
            detail="Could not extract readable text from the uploaded document.",
        )

    chunks = chunk_document(raw_text, doc_type=doc_type)
    record = await st.db.save_document(
        doc_id=doc_id,
        filename=filename,
        doc_type=doc_type,
        file_path=str(dest),
        raw_text=raw_text,
        chunks=chunks,
        pinned=pinned,
    )
    await st.retriever.rebuild_index()
    return record


@app.get("/api/documents", response_model=list[DocumentRecord])
async def list_documents() -> list[DocumentRecord]:
    return await get_state().db.list_documents()


@app.delete("/api/documents/{doc_id}")
async def delete_document(doc_id: str) -> dict[str, bool]:
    st = get_state()
    deleted = await st.db.delete_document(doc_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Document not found")
    await st.retriever.rebuild_index()
    return {"deleted": True}


@app.get("/api/knowledge/search")
async def search_knowledge(q: str, top_k: int = 5) -> dict[str, Any]:
    st = get_state()
    results, elapsed_ms = await st.retriever.search(q, top_k=top_k)
    return {
        "query": q,
        "retrieval_ms": elapsed_ms,
        "results": [r.model_dump() for r in results],
    }


# ------------------------------------------------------------------
# Sessions & Live Control
# ------------------------------------------------------------------
@app.post("/api/sessions", response_model=SessionRecord)
async def create_session(req: SessionCreateRequest) -> SessionRecord:
    st = get_state()
    s = st.config_store.settings
    provider = req.provider or AIProvider(s.default_provider)
    model = st.llm_router.resolve_model(provider, req.model)
    rec = await st.db.create_session(req, default_provider=provider.value, default_model=model)
    await st.get_or_create_orchestrator(rec.id)
    return rec


@app.get("/api/sessions", response_model=list[SessionRecord])
async def list_sessions(q: str = "", limit: int = 50) -> list[SessionRecord]:
    return await get_state().db.list_sessions(query=q, limit=limit)


@app.get("/api/sessions/{session_id}")
async def get_session_detail(session_id: str) -> dict[str, Any]:
    st = get_state()
    session = await st.db.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    transcripts = await st.db.list_transcripts(session_id)
    answers = await st.db.list_answers(session_id)
    return {
        "session": session.model_dump(),
        "transcripts": [t.model_dump() for t in transcripts],
        "answers": [a.model_dump() for a in answers],
    }


@app.patch("/api/sessions/{session_id}", response_model=SessionRecord)
async def update_session(session_id: str, req: SessionUpdateRequest) -> SessionRecord:
    st = get_state()
    updated = await st.db.update_session(session_id, req)
    if not updated:
        raise HTTPException(status_code=404, detail="Session not found")
    if session_id in st.orchestrators:
        st.orchestrators[session_id].session = updated
    return updated


@app.delete("/api/sessions/{session_id}")
async def delete_session(session_id: str) -> dict[str, bool]:
    st = get_state()
    if session_id in st.orchestrators:
        await st.orchestrators[session_id].shutdown()
        st.orchestrators.pop(session_id, None)
    deleted = await st.db.delete_session(session_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Session not found")
    return {"deleted": True}


@app.post("/api/sessions/{session_id}/start-audio")
async def start_audio(
    session_id: str,
    system_device_index: int | None = None,
    mic_device_index: int | None = None,
) -> dict[str, Any]:
    st = get_state()
    orch = await st.get_or_create_orchestrator(session_id)
    sys_idx = (
        system_device_index
        if system_device_index is not None
        else orch.session.system_device_index
    )
    mic_idx = (
        mic_device_index
        if mic_device_index is not None
        else orch.session.mic_device_index
    )
    orch.start_audio(sys_idx, mic_idx)
    return {"audio_active": orch._audio_active, "system_device_index": sys_idx, "mic_device_index": mic_idx}


@app.post("/api/sessions/{session_id}/stop-audio")
async def stop_audio(session_id: str) -> dict[str, bool]:
    st = get_state()
    orch = await st.get_or_create_orchestrator(session_id)
    orch.stop_audio()
    await orch.emit_status(stt_state="idle")
    return {"audio_active": False}


@app.post("/api/sessions/{session_id}/pause")
async def pause_session(session_id: str) -> dict[str, bool]:
    st = get_state()
    orch = await st.get_or_create_orchestrator(session_id)
    orch.set_paused(True)
    await st.db.update_session(session_id, SessionUpdateRequest(status="paused"))
    return {"paused": True}


@app.post("/api/sessions/{session_id}/resume")
async def resume_session(session_id: str) -> dict[str, bool]:
    st = get_state()
    orch = await st.get_or_create_orchestrator(session_id)
    orch.set_paused(False)
    await st.db.update_session(session_id, SessionUpdateRequest(status="active"))
    return {"paused": False}


@app.post("/api/sessions/{session_id}/ask")
async def manual_ask(session_id: str, req: ManualAskRequest) -> dict[str, str]:
    st = get_state()
    orch = await st.get_or_create_orchestrator(session_id)
    await orch.handle_utterance_text(
        speaker=req.speaker, text=req.question, stt_latency_ms=0.0, force=req.force
    )
    return {"status": "accepted"}


@app.post("/api/sessions/{session_id}/cancel-ai")
async def cancel_ai(session_id: str) -> dict[str, bool]:
    st = get_state()
    orch = await st.get_or_create_orchestrator(session_id)
    await orch.cancel_active_ai("Cancelled by user")
    return {"cancelled": True}


# ------------------------------------------------------------------
# WebSocket Streaming Endpoint
# ------------------------------------------------------------------
@app.websocket("/ws/{session_id}")
async def websocket_endpoint(websocket: WebSocket, session_id: str) -> None:
    st = get_state()
    await websocket.accept()
    try:
        orch = await st.get_or_create_orchestrator(session_id)
    except HTTPException:
        await websocket.send_json({"type": "error", "data": {"message": "Session not found"}})
        await websocket.close(code=4004)
        return

    orch.register_ws(websocket)
    await orch.emit_status(
        stt_state="paused" if orch._paused else ("listening" if orch._audio_active else "idle")
    )
    try:
        while True:
            msg = await websocket.receive_json()
            mtype = msg.get("type")
            if mtype == "ping":
                await websocket.send_json({"type": "pong", "ts": msg.get("ts")})
            elif mtype == "manual_ask":
                q = str(msg.get("question", "")).strip()
                if q:
                    await orch.handle_utterance_text(
                        speaker="manual", text=q, stt_latency_ms=0.0, force=True
                    )
            elif mtype == "cancel_ai":
                await orch.cancel_active_ai("Cancelled from UI")
    except WebSocketDisconnect:
        orch.unregister_ws(websocket)
    except Exception:
        orch.unregister_ws(websocket)


if __name__ == "__main__":
    import uvicorn

    cfg = RuntimeConfigStore().settings
    uvicorn.run("app.main:app", host=cfg.host, port=cfg.port, reload=False)
