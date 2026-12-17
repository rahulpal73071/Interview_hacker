"""Local latency benchmark for InterviewPilot pipeline stages."""

from __future__ import annotations

import asyncio
import tempfile
import time
from pathlib import Path

import numpy as np

from app.audio.capture import TARGET_FRAME_SAMPLES, resample_to_16k_mono
from app.audio.vad import AdaptiveVAD
from app.database import Database
from app.intelligence.question_detector import detect_question
from app.knowledge.parser import chunk_document
from app.knowledge.retriever import KnowledgeRetriever
from app.models.schemas import DocumentType


async def run_benchmarks() -> None:
    with tempfile.TemporaryDirectory() as td:
        db = Database(Path(td) / "bench.db")
        await db.connect()
        try:
            sample_resume = "\n".join(
                [
                    "EXPERIENCE",
                    "Senior Backend Engineer at CloudScale (2022-2025)",
                    "Designed low-latency FastAPI WebSocket services, Redis write-through caches, and PostgreSQL B-tree/GIN partial indexes cutting p99 API latency from 420ms to 38ms.",
                    "PROJECTS",
                    "Real-Time Audio Copilot: Windows WASAPI loopback + adaptive VAD + streaming LLM orchestration.",
                ]
                * 10
            )
            t0 = time.perf_counter()
            chunks = chunk_document(sample_resume, DocumentType.RESUME)
            await db.save_document("bench_doc", "resume.pdf", DocumentType.RESUME, "resume.pdf", sample_resume, chunks)
            retriever = KnowledgeRetriever(db)
            await retriever.rebuild_index()
            index_ms = (time.perf_counter() - t0) * 1000

            latencies = []
            for _ in range(20):
                _, ms = await retriever.search("PostgreSQL partial indexes latency")
                latencies.append(ms)
            avg_kb_ms = sum(latencies) / len(latencies)

            # VAD + resampling benchmark (100 frames = 3 seconds of 48kHz stereo audio)
            raw_stereo = (np.random.randn(1440 * 2) * 500).astype(np.int16).tobytes()
            vad = AdaptiveVAD()
            t_vad = time.perf_counter()
            for _ in range(100):
                f = resample_to_16k_mono(raw_stereo, 48000, 2)
                vad.process_frame(f[:TARGET_FRAME_SAMPLES])
            vad_total_ms = (time.perf_counter() - t_vad) * 1000

            # Question detection benchmark
            t_qd = time.perf_counter()
            for _ in range(200):
                detect_question("What are its disadvantages?", last_topic="database indexing")
            qd_avg_ms = ((time.perf_counter() - t_qd) * 1000) / 200

            print(f"KB Index Build ({len(chunks)} chunks): {index_ms:.2f} ms")
            print(f"KB Hybrid Search Avg (20 runs): {avg_kb_ms:.2f} ms")
            print(f"Resample + VAD (3s audio / 100 frames): {vad_total_ms:.2f} ms ({vad_total_ms/100:.3f} ms/frame)")
            print(f"Question Detection + Coreference Avg: {qd_avg_ms:.3f} ms")
        finally:
            await db.close()


if __name__ == "__main__":
    asyncio.run(run_benchmarks())
