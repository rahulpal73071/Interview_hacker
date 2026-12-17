"""End-to-end FastAPI REST & WebSocket streaming tests with mocked LLM stream."""

from __future__ import annotations

import asyncio
from pathlib import Path

from fastapi.testclient import TestClient

from app.intelligence.llm_router import StreamChunk
from app.main import app, get_state
from app.models.schemas import AIProvider


def test_rest_and_websocket_streaming_flow(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("INTERVIEWPILOT_DATA_DIR", str(tmp_path))

    with TestClient(app) as client:
        # 1. Health & Devices
        r = client.get("/api/health")
        assert r.status_code == 200
        assert r.json()["status"] == "ok"

        dev_r = client.get("/api/devices")
        assert dev_r.status_code == 200
        assert isinstance(dev_r.json(), list)

        # 2. Settings key masking (never leak raw key)
        put_r = client.put("/api/settings", json={"gemini_api_key": "AIzaSyTestSecretKey9876"})
        assert put_r.status_code == 200
        pub = put_r.json()
        assert pub["providers"]["gemini"]["configured"] is True
        assert "AIzaSyTestSecretKey9876" not in str(pub)
        assert pub["providers"]["gemini"]["masked_key"].endswith("9876")

        # 3. Document upload & search
        up_r = client.post(
            "/api/documents",
            files={"file": ("resume.txt", b"EXPERIENCE\nBuilt high-speed FastAPI WebSocket backend.", "text/plain")},
            data={"doc_type": "resume", "pinned": "true"},
        )
        assert up_r.status_code == 200
        doc_id = up_r.json()["id"]

        sr = client.get("/api/knowledge/search", params={"q": "FastAPI WebSocket"})
        assert sr.status_code == 200
        assert len(sr.json()["results"]) >= 1

        # 4. Create session & mock LLM streaming
        sess_r = client.post(
            "/api/sessions",
            json={"title": "Test Interview", "provider": "gemini", "mode": "technical"},
        )
        assert sess_r.status_code == 200
        session_id = sess_r.json()["id"]

        st = get_state()

        async def fake_stream_answer(provider, model, system_prompt, user_prompt, response_length, cancel_event=None):
            assert provider == AIProvider.GEMINI
            yield StreamChunk(text="Database indexes ", ttft_ms=12.4)
            await asyncio.sleep(0.01)
            yield StreamChunk(text="speed up reads using B-tree structures.")

        monkeypatch.setattr(st.llm_router, "stream_answer", fake_stream_answer)

        # 5. WebSocket manual_ask + streaming verification
        with client.websocket_connect(f"/ws/{session_id}") as ws:
            status_msg = ws.receive_json()
            assert status_msg["type"] == "status_update"

            ws.send_json({"type": "manual_ask", "question": "What is database indexing?"})

            seen_types: list[str] = []
            chunks: list[str] = []
            done_payload = None
            for _ in range(15):
                ev = ws.receive_json()
                seen_types.append(ev["type"])
                if ev["type"] == "ai_stream_chunk":
                    chunks.append(ev["data"]["delta"])
                elif ev["type"] == "ai_stream_done":
                    done_payload = ev["data"]
                    break

            assert "transcript_final" in seen_types
            assert "ai_stream_start" in seen_types
            assert "".join(chunks) == "Database indexes speed up reads using B-tree structures."
            assert done_payload is not None
            assert done_payload["latency"]["ttft_ms"] == 12.4

        # 6. Mid-session update + pause/resume + cleanup
        patch_r = client.patch(
            f"/api/sessions/{session_id}",
            json={"mode": "system_design", "response_length": "concise", "language": "en"},
        )
        assert patch_r.status_code == 200
        assert patch_r.json()["mode"] == "system_design"
        assert patch_r.json()["response_length"] == "concise"

        assert client.post(f"/api/sessions/{session_id}/pause").json()["paused"] is True
        assert client.post(f"/api/sessions/{session_id}/resume").json()["paused"] is False

        del_r = client.delete(f"/api/documents/{doc_id}")
        assert del_r.status_code == 200
