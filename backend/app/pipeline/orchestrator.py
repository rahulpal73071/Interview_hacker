"""Coordinates dual-channel audio, STT, question detection, KB retrieval, and streaming AI."""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from typing import Any

from fastapi import WebSocket

from app.audio.capture import AudioChannelCapture
from app.audio.transcriber import StreamingTranscriber
from app.audio.vad import VADSegmentEvent
from app.config import RuntimeConfigStore
from app.database import Database
from app.intelligence.context_manager import ConversationContextManager
from app.intelligence.llm_router import LLMRouter
from app.intelligence.prompt_builder import build_messages
from app.intelligence.question_detector import detect_question
from app.knowledge.retriever import KnowledgeRetriever
from app.models.schemas import (
    AIProvider,
    AnswerRecord,
    LatencyMetrics,
    SessionRecord,
    TranscriptSegment,
    utc_now_iso,
)

logger = logging.getLogger(__name__)


class SessionOrchestrator:
    """Manages one active interview session's audio, transcription, and AI streams."""

    def __init__(
        self,
        session: SessionRecord,
        db: Database,
        config_store: RuntimeConfigStore,
        retriever: KnowledgeRetriever,
        transcriber: StreamingTranscriber,
        llm_router: LLMRouter,
    ) -> None:
        self.session = session
        self.db = db
        self.config_store = config_store
        self.retriever = retriever
        self.transcriber = transcriber
        self.llm_router = llm_router

        self.context = ConversationContextManager()
        self.clients: set[WebSocket] = set()

        self._loop = asyncio.get_running_loop()
        self._sys_capture: AudioChannelCapture | None = None
        self._mic_capture: AudioChannelCapture | None = None
        self._paused: bool = session.status == "paused"
        self._audio_active: bool = False

        self._ai_task: asyncio.Task[None] | None = None
        self._ai_cancel_event: asyncio.Event | None = None
        self._active_answer_id: str | None = None

        self._last_stt_ms: float = 0.0
        self._last_partial_text: dict[str, str] = {}
        self._stt_busy: bool = False

    def register_ws(self, ws: WebSocket) -> None:
        self.clients.add(ws)

    def unregister_ws(self, ws: WebSocket) -> None:
        self.clients.discard(ws)

    async def broadcast(self, event_type: str, data: dict[str, Any]) -> None:
        if not self.clients:
            return
        payload = {"type": event_type, "data": data, "ts": utc_now_iso()}
        dead: list[WebSocket] = []
        for ws in list(self.clients):
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.clients.discard(ws)

    async def emit_status(self, stt_state: str = "idle", ai_state: str = "idle") -> None:
        await self.broadcast(
            "status_update",
            {
                "session_id": self.session.id,
                "audio_active": self._audio_active,
                "paused": self._paused,
                "stt_state": stt_state,
                "ai_state": ai_state,
            },
        )

    def start_audio(
        self, system_device_index: int | None, mic_device_index: int | None
    ) -> None:
        self.stop_audio()
        s = self.config_store.settings
        if system_device_index is not None:
            self._sys_capture = AudioChannelCapture(
                speaker="interviewer",
                device_index=system_device_index,
                loop=self._loop,
                on_segment=self._on_vad_segment_threadsafe,
                on_level=self._on_level_threadsafe,
                on_error=self._on_audio_error_threadsafe,
                silence_ms=s.vad_silence_ms,
                min_speech_ms=s.min_speech_ms,
            )
            self._sys_capture.set_paused(self._paused)
            self._sys_capture.start()

        if mic_device_index is not None:
            self._mic_capture = AudioChannelCapture(
                speaker="candidate",
                device_index=mic_device_index,
                loop=self._loop,
                on_segment=self._on_vad_segment_threadsafe,
                on_level=self._on_level_threadsafe,
                on_error=self._on_audio_error_threadsafe,
                silence_ms=s.vad_silence_ms,
                min_speech_ms=s.min_speech_ms,
            )
            self._mic_capture.set_paused(self._paused)
            self._mic_capture.start()

        self._audio_active = bool(self._sys_capture or self._mic_capture)
        asyncio.create_task(self.emit_status(stt_state="listening" if self._audio_active else "idle"))

    def stop_audio(self) -> None:
        if self._sys_capture:
            self._sys_capture.stop()
            self._sys_capture = None
        if self._mic_capture:
            self._mic_capture.stop()
            self._mic_capture = None
        self._audio_active = False

    def set_paused(self, paused: bool) -> None:
        self._paused = paused
        if self._sys_capture:
            self._sys_capture.set_paused(paused)
        if self._mic_capture:
            self._mic_capture.set_paused(paused)
        asyncio.create_task(self.emit_status(stt_state="paused" if paused else ("listening" if self._audio_active else "idle")))

    def _on_level_threadsafe(self, speaker: str, rms: float) -> None:
        if self.clients:
            asyncio.create_task(
                self.broadcast("audio_level", {"speaker": speaker, "rms": round(rms, 4)})
            )

    def _on_audio_error_threadsafe(self, speaker: str, message: str) -> None:
        asyncio.create_task(
            self.broadcast("error", {"source": f"audio:{speaker}", "message": message})
        )

    def _on_vad_segment_threadsafe(self, speaker: str, event: VADSegmentEvent) -> None:
        asyncio.create_task(self._handle_vad_segment(speaker, event))

    async def _handle_vad_segment(self, speaker: str, event: VADSegmentEvent) -> None:
        if self._paused:
            return
        # Skip overlapping partial work if STT is busy, but always process finals
        if not event.is_final and self._stt_busy:
            return

        self._stt_busy = True
        await self.emit_status(stt_state="transcribing")
        try:
            text, stt_ms = await self.transcriber.transcribe(
                event.audio_16k, language=self.session.language
            )
        except Exception as exc:
            logger.exception("Transcription error")
            await self.broadcast(
                "error", {"source": "stt", "message": f"Transcription failed: {exc}"}
            )
            await self.emit_status(stt_state="listening" if self._audio_active else "idle")
            return
        finally:
            self._stt_busy = False

        if not text:
            await self.emit_status(stt_state="listening" if self._audio_active else "idle")
            return

        self._last_stt_ms = stt_ms

        if not event.is_final:
            if self._last_partial_text.get(speaker) != text:
                self._last_partial_text[speaker] = text
                await self.broadcast(
                    "transcript_partial",
                    {"speaker": speaker, "text": text, "stt_latency_ms": stt_ms},
                )
            await self.emit_status(stt_state="listening" if self._audio_active else "idle")
            return

        # Final utterance
        self._last_partial_text.pop(speaker, None)
        await self.handle_utterance_text(
            speaker=speaker, text=text, stt_latency_ms=stt_ms, force=False
        )
        await self.emit_status(stt_state="listening" if self._audio_active else "idle")

    async def handle_utterance_text(
        self,
        speaker: str,
        text: str,
        stt_latency_ms: float = 0.0,
        force: bool = False,
    ) -> None:
        """Persist finalized transcript segment and trigger AI if an interview question is ready."""
        clean = text.strip()
        if not clean:
            return

        seg = TranscriptSegment(
            id=uuid.uuid4().hex[:12],
            session_id=self.session.id,
            speaker=speaker,  # type: ignore[arg-type]
            text=clean,
            is_final=True,
            stt_latency_ms=stt_latency_ms,
        )
        await self.db.add_transcript(seg)
        await self.broadcast("transcript_final", seg.model_dump())

        if speaker == "candidate" and not force:
            return

        if not self.session.auto_answer and not force:
            return

        q_info = detect_question(
            clean,
            last_topic=self.context.last_topic,
            last_question=self.context.last_question,
            default_mode=self.session.mode,
            force=force,
        )
        await self.broadcast("question_detected", q_info.model_dump())

        if not force and (not q_info.is_question or not q_info.is_complete or q_info.confidence < 0.45):
            return

        if not force and self.context.is_duplicate_question(q_info.resolved_question):
            return

        await self.trigger_ai_answer(
            question_text=clean,
            resolved_question=q_info.resolved_question,
            category=q_info.category,
            stt_latency_ms=stt_latency_ms,
        )

    async def cancel_active_ai(self, reason: str = "Superseded by new question") -> None:
        if self._ai_cancel_event:
            self._ai_cancel_event.set()
        if self._ai_task and not self._ai_task.done():
            self._ai_task.cancel()
            try:
                await self._ai_task
            except asyncio.CancelledError:
                pass
            if self._active_answer_id:
                await self.broadcast(
                    "ai_stream_cancelled",
                    {"answer_id": self._active_answer_id, "reason": reason},
                )
        self._ai_task = None
        self._ai_cancel_event = None
        self._active_answer_id = None
        self.context.clear_active_question()

    async def trigger_ai_answer(
        self,
        question_text: str,
        resolved_question: str,
        category: Any,
        stt_latency_ms: float = 0.0,
    ) -> None:
        await self.cancel_active_ai("Newer question received")

        provider = AIProvider(self.session.provider)
        configured, err_msg = self.llm_router.is_provider_configured(provider)
        if not configured:
            await self.broadcast("error", {"source": "ai", "message": err_msg})
            return

        model = self.llm_router.resolve_model(provider, self.session.model)
        answer_id = uuid.uuid4().hex[:12]
        self._active_answer_id = answer_id
        cancel_event = asyncio.Event()
        self._ai_cancel_event = cancel_event
        self.context.mark_question_dispatched(resolved_question)

        self._ai_task = asyncio.create_task(
            self._stream_ai_worker(
                answer_id=answer_id,
                question_text=question_text,
                resolved_question=resolved_question,
                category=category,
                provider=provider,
                model=model,
                stt_latency_ms=stt_latency_ms,
                cancel_event=cancel_event,
            )
        )

    async def _stream_ai_worker(
        self,
        answer_id: str,
        question_text: str,
        resolved_question: str,
        category: Any,
        provider: AIProvider,
        model: str,
        stt_latency_ms: float,
        cancel_event: asyncio.Event,
    ) -> None:
        t_pipeline_start = time.perf_counter()
        await self.emit_status(ai_state="retrieving")
        try:
            kb_results, retrieval_ms = await self.retriever.search(
                resolved_question, top_k=5, always_include_resume=True
            )
            rolling_history = self.context.format_rolling_history(max_chars=1100)
            sys_prompt, usr_prompt = build_messages(
                question=question_text,
                resolved_question=resolved_question,
                mode=category,
                response_length=self.session.response_length,
                kb_results=kb_results,
                rolling_history=rolling_history,
                company=self.session.company,
                role=self.session.role,
                language=self.session.language,
            )

            kb_sources = [
                {
                    "filename": r.filename,
                    "doc_type": r.doc_type.value,
                    "source_tier": r.source_tier.value,
                    "section_hint": r.section_hint,
                    "score": r.score,
                }
                for r in kb_results
            ]

            await self.broadcast(
                "ai_stream_start",
                {
                    "answer_id": answer_id,
                    "question_text": question_text,
                    "resolved_question": resolved_question,
                    "category": category.value,
                    "provider": provider.value,
                    "model": model,
                    "kb_sources": kb_sources,
                    "retrieval_ms": retrieval_ms,
                },
            )
            await self.emit_status(ai_state="streaming")

            full_parts: list[str] = []
            ttft_ms = 0.0
            async for chunk in self.llm_router.stream_answer(
                provider=provider,
                model=model,
                system_prompt=sys_prompt,
                user_prompt=usr_prompt,
                response_length=self.session.response_length,
                cancel_event=cancel_event,
            ):
                if cancel_event.is_set():
                    return
                if chunk.ttft_ms is not None:
                    ttft_ms = chunk.ttft_ms
                full_parts.append(chunk.text)
                await self.broadcast(
                    "ai_stream_chunk", {"answer_id": answer_id, "delta": chunk.text}
                )

            if cancel_event.is_set():
                return

            answer_text = "".join(full_parts).strip()
            total_ms = round((time.perf_counter() - t_pipeline_start) * 1000, 2)
            needs_confirmation = "[needs confirmation" in answer_text.lower()
            metrics = LatencyMetrics(
                stt_ms=stt_latency_ms,
                retrieval_ms=retrieval_ms,
                ttft_ms=ttft_ms,
                total_ms=total_ms,
                tokens_approx=max(1, len(answer_text) // 4),
                cancelled=False,
            )
            record = AnswerRecord(
                id=answer_id,
                session_id=self.session.id,
                question_text=question_text,
                resolved_question=resolved_question,
                category=category,
                answer_text=answer_text,
                provider=provider.value,
                model=model,
                kb_sources=kb_sources,
                needs_confirmation=needs_confirmation,
                latency=metrics,
            )
            await self.db.add_answer(record)
            self.context.record_completed_turn(question_text, answer_text)
            await self.broadcast("ai_stream_done", record.model_dump())
            await self.broadcast("diagnostics", metrics.model_dump())
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.exception("AI streaming failure")
            await self.broadcast(
                "error", {"source": "ai", "message": f"AI provider error: {exc}"}
            )
        finally:
            self._active_answer_id = None
            await self.emit_status(ai_state="idle")

    async def shutdown(self) -> None:
        self.stop_audio()
        await self.cancel_active_ai("Session closed")
