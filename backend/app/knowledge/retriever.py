"""Fast hybrid SQLite FTS5 + BM25 knowledge retriever with source-tier awareness."""

from __future__ import annotations

import re
import time
from typing import Any

from rank_bm25 import BM25Okapi

from app.database import Database
from app.models.schemas import DocumentType, KnowledgeSearchResult, SourceTier

TOKEN_RE = re.compile(r"[A-Za-z0-9_+#.-]{2,}")


def _tokenize(text: str) -> list[str]:
    return [t.lower() for t in TOKEN_RE.findall(text)]


def _build_fts_query(query: str) -> str:
    tokens = _tokenize(query)
    if not tokens:
        return ""
    unique = list(dict.fromkeys(tokens))[:10]
    safe = [t.replace('"', "") for t in unique if len(t) >= 2]
    return " OR ".join(f'"{tok}"' for tok in safe)


class KnowledgeRetriever:
    """In-memory BM25 index backed by SQLite FTS5 for sub-10ms local retrieval."""

    def __init__(self, db: Database) -> None:
        self.db = db
        self._chunks: list[dict[str, Any]] = []
        self._bm25: BM25Okapi | None = None

    async def rebuild_index(self) -> int:
        self._chunks = await self.db.get_all_chunks()
        if not self._chunks:
            self._bm25 = None
            return 0
        corpus = [
            _tokenize(f"{c['section_hint']} {c['content']}") for c in self._chunks
        ]
        self._bm25 = BM25Okapi(corpus)
        return len(self._chunks)

    async def search(
        self,
        query: str,
        top_k: int = 5,
        always_include_resume: bool = True,
    ) -> tuple[list[KnowledgeSearchResult], float]:
        t0 = time.perf_counter()
        if not self._chunks:
            await self.rebuild_index()
        if not self._chunks:
            return [], 0.0

        scores_by_id: dict[str, float] = {}
        chunk_by_id: dict[str, dict[str, Any]] = {
            c["chunk_id"]: c for c in self._chunks
        }

        # 1. BM25 scoring across all chunks
        q_tokens = _tokenize(query)
        if self._bm25 is not None and q_tokens:
            bm25_scores = self._bm25.get_scores(q_tokens)
            for chunk, score in zip(self._chunks, bm25_scores):
                if score > 0:
                    scores_by_id[chunk["chunk_id"]] = float(score)

        # 2. SQLite FTS5 boost for exact phrase / stemmed matches
        fts_q = _build_fts_query(query)
        if fts_q:
            try:
                fts_rows = await self.db.fts_search_chunks(fts_q, limit=10)
                for rank_idx, row in enumerate(fts_rows):
                    cid = row["chunk_id"]
                    fts_bonus = max(0.2, 2.0 - rank_idx * 0.18)
                    scores_by_id[cid] = scores_by_id.get(cid, 0.0) + fts_bonus
            except Exception:
                pass

        # 3. Prioritize candidate's actual resume & projects over JD/notes
        priority_boost = {
            DocumentType.RESUME.value: 1.5,
            DocumentType.PROJECT.value: 1.25,
            DocumentType.NOTES.value: 1.0,
            DocumentType.PREP.value: 1.0,
            DocumentType.JOB_DESCRIPTION.value: 0.85,
        }
        for cid in list(scores_by_id.keys()):
            doc_type = chunk_by_id[cid]["doc_type"]
            scores_by_id[cid] *= priority_boost.get(doc_type, 1.0)

        ranked_ids = sorted(
            scores_by_id.keys(), key=lambda cid: scores_by_id[cid], reverse=True
        )

        selected: list[KnowledgeSearchResult] = []
        seen_ids: set[str] = set()

        for cid in ranked_ids:
            if len(selected) >= top_k:
                break
            c = chunk_by_id[cid]
            seen_ids.add(cid)
            selected.append(
                KnowledgeSearchResult(
                    chunk_id=cid,
                    document_id=c["document_id"],
                    filename=c["filename"],
                    doc_type=DocumentType(c["doc_type"]),
                    source_tier=SourceTier(c["source_tier"]),
                    section_hint=c["section_hint"],
                    content=c["content"],
                    score=round(scores_by_id[cid], 3),
                )
            )

        # Ensure at least one explicit resume chunk is available if uploaded
        if always_include_resume and not any(
            r.doc_type == DocumentType.RESUME for r in selected
        ):
            for c in self._chunks:
                if (
                    c["doc_type"] == DocumentType.RESUME.value
                    and c["chunk_id"] not in seen_ids
                ):
                    selected.append(
                        KnowledgeSearchResult(
                            chunk_id=c["chunk_id"],
                            document_id=c["document_id"],
                            filename=c["filename"],
                            doc_type=DocumentType(c["doc_type"]),
                            source_tier=SourceTier(c["source_tier"]),
                            section_hint=c["section_hint"],
                            content=c["content"],
                            score=0.1,
                        )
                    )
                    break

        elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
        return selected, elapsed_ms

    @staticmethod
    def format_context_block(results: list[KnowledgeSearchResult]) -> str:
        if not results:
            return "NO USER DOCUMENTS UPLOADED."
        lines = []
        for item in results:
            tier_label = (
                "EXPLICIT RESUME FACT"
                if item.source_tier == SourceTier.RESUME_EXPLICIT
                else "INFERRED FROM USER DOCUMENT"
            )
            lines.append(
                f"[{tier_label} | {item.filename} | {item.section_hint}]\n{item.content}"
            )
        return "\n\n---\n\n".join(lines)
