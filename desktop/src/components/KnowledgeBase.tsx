import React, { useState } from "react";
import { motion } from "framer-motion";
import { FileText, Search, Trash2, Upload, ShieldCheck } from "lucide-react";
import { api } from "../services/api";
import { useAppStore } from "../store/useAppStore";
import type { DocumentType } from "../types";

const DOC_TYPES: { value: DocumentType; label: string }[] = [
  { value: "resume", label: "Resume (Explicit Facts)" },
  { value: "job_description", label: "Job Description" },
  { value: "project", label: "Project Description" },
  { value: "notes", label: "Technical Notes" },
  { value: "prep", label: "Interview Prep Doc" },
];

export const KnowledgeBase: React.FC = () => {
  const { documents, refreshBootstrap } = useAppStore();
  const [docType, setDocType] = useState<DocumentType>("resume");
  const [uploading, setUploading] = useState(false);
  const [uploadMsg, setUploadMsg] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState("");
  const [searchResults, setSearchResults] = useState<any[]>([]);
  const [searchMs, setSearchMs] = useState<number | null>(null);

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    setUploadMsg(null);
    try {
      const rec = await api.uploadDocument(file, docType, true);
      setUploadMsg(`Indexed ${rec.filename} (${rec.chunk_count} chunks)`);
      await refreshBootstrap();
    } catch (err) {
      setUploadMsg(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setUploading(false);
      e.target.value = "";
    }
  };

  const handleDelete = async (id: string) => {
    await api.deleteDocument(id);
    await refreshBootstrap();
  };

  const handleSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!searchQuery.trim()) return;
    const res = await api.searchKnowledge(searchQuery.trim());
    setSearchResults(res.results);
    setSearchMs(res.retrieval_ms);
  };

  return (
    <div className="space-y-6">
      <div className="rounded-2xl border border-border bg-surface p-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h2 className="text-base font-semibold text-white">Personal Knowledge Base</h2>
            <p className="mt-1 text-xs text-slate-400">
              Upload your resume, job description, project write-ups, and technical notes (PDF, DOCX, TXT, MD).
              Resume items are tagged as explicit facts; notes and JDs are treated as inferred context.
            </p>
          </div>
          <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-1 text-[11px] font-medium text-emerald-300">
            <ShieldCheck className="h-3.5 w-3.5" />
            Local SQLite FTS5 + BM25
          </span>
        </div>

        <div className="mt-4 flex flex-wrap items-center gap-3">
          <select
            value={docType}
            onChange={(e) => setDocType(e.target.value as DocumentType)}
            className="rounded-lg border border-border bg-elevated px-3 py-2 text-sm text-slate-100 outline-none focus:border-accent"
          >
            {DOC_TYPES.map((t) => (
              <option key={t.value} value={t.value}>
                {t.label}
              </option>
            ))}
          </select>

          <label className="inline-flex cursor-pointer items-center gap-2 rounded-lg bg-accent px-4 py-2 text-sm font-medium text-white transition hover:bg-indigo-500">
            <Upload className="h-4 w-4" />
            {uploading ? "Indexing..." : "Upload Document"}
            <input
              type="file"
              accept=".pdf,.docx,.txt,.md"
              onChange={handleUpload}
              disabled={uploading}
              className="hidden"
            />
          </label>

          {uploadMsg && <span className="text-xs text-indigo-300">{uploadMsg}</span>}
        </div>
      </div>

      {/* Document List */}
      <div className="rounded-2xl border border-border bg-surface p-5">
        <h3 className="text-sm font-medium text-slate-200">
          Indexed Documents ({documents.length})
        </h3>
        {documents.length === 0 ? (
          <p className="mt-3 text-xs text-slate-500">
            No documents uploaded yet. Upload your resume first so answers reflect your real experience.
          </p>
        ) : (
          <div className="mt-3 divide-y divide-border/60">
            {documents.map((doc) => (
              <motion.div
                key={doc.id}
                initial={{ opacity: 0, y: 4 }}
                animate={{ opacity: 1, y: 0 }}
                className="flex items-center justify-between py-2.5"
              >
                <div className="flex items-center gap-3">
                  <FileText className="h-4 w-4 text-indigo-400" />
                  <div>
                    <div className="text-sm font-medium text-slate-100">{doc.filename}</div>
                    <div className="flex items-center gap-2 text-[11px] text-slate-400">
                      <span className="rounded bg-elevated px-1.5 py-0.5 uppercase tracking-wide text-indigo-300">
                        {doc.doc_type.replace("_", " ")}
                      </span>
                      <span>{doc.chunk_count} chunks</span>
                      <span>·</span>
                      <span>{doc.char_count.toLocaleString()} chars</span>
                    </div>
                  </div>
                </div>
                <button
                  onClick={() => handleDelete(doc.id)}
                  className="rounded-lg p-1.5 text-slate-400 transition hover:bg-rose-500/10 hover:text-rose-400"
                  title="Delete document"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </motion.div>
            ))}
          </div>
        )}
      </div>

      {/* Retrieval Tester */}
      <div className="rounded-2xl border border-border bg-surface p-5">
        <h3 className="text-sm font-medium text-slate-200">Test Retrieval Speed & Grounding</h3>
        <form onSubmit={handleSearch} className="mt-3 flex gap-2">
          <input
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Query e.g. 'distributed caching latency' or 'FastAPI project'..."
            className="flex-1 rounded-lg border border-border bg-elevated px-3 py-2 text-sm text-slate-100 outline-none focus:border-accent"
          />
          <button
            type="submit"
            className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-elevated px-4 py-2 text-sm font-medium text-slate-200 hover:border-accent"
          >
            <Search className="h-4 w-4" />
            Search
          </button>
        </form>
        {searchMs !== null && (
          <div className="mt-2 text-xs text-emerald-400">
            Retrieved {searchResults.length} chunks in {searchMs} ms
          </div>
        )}
        <div className="mt-3 space-y-2">
          {searchResults.map((r) => (
            <div key={r.chunk_id} className="rounded-lg border border-border/70 bg-elevated/70 p-3 text-xs">
              <div className="mb-1 flex items-center justify-between text-[11px] text-slate-400">
                <span className="font-medium text-indigo-300">
                  {r.source_tier === "resume_explicit" ? "EXPLICIT RESUME" : "DOCUMENT INFERRED"} ·{" "}
                  {r.filename} ({r.section_hint})
                </span>
                <span className="font-mono">score {r.score}</span>
              </div>
              <p className="whitespace-pre-wrap text-slate-200">{r.content}</p>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
