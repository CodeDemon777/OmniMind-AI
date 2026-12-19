"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import Link from "next/link";
import {
  AlertCircle,
  AudioLines,
  CheckCircle2,
  Image as ImageIcon,
  Loader2,
  Sparkles,
  Upload,
  Volume2,
} from "lucide-react";
import { useAuth } from "@/components/providers/AuthProvider";
import { apiFetch, ApiError } from "@/lib/api";
import { getCsrfToken } from "@/lib/auth";
import { cn, formatTime } from "@/lib/utils";

interface CapabilityItem {
  id: string;
  modality: string;
  name: string;
  available: boolean;
  engine: string;
  detail: string;
}

interface MultimodalJob {
  id: string;
  modality: string;
  engine: string;
  filename: string | null;
  status: string;
  result_json: Record<string, unknown>;
  output_text: string | null;
  created_at: string;
}

export default function MultimodalPage() {
  const { activeOrg, activeWorkspace, workspaces, setActiveWorkspaceId } = useAuth();
  const [capabilities, setCapabilities] = useState<CapabilityItem[]>([]);
  const [jobs, setJobs] = useState<MultimodalJob[]>([]);
  const [imageFile, setImageFile] = useState<File | null>(null);
  const [ttsText, setTtsText] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<{ type: "ok" | "err"; text: string } | null>(null);

  const canEdit =
    activeOrg?.role === "org_admin" ||
    activeOrg?.role === "analyst" ||
    activeWorkspace?.role === "org_admin" ||
    activeWorkspace?.role === "analyst";

  const loadData = useCallback(async () => {
    try {
      setCapabilities(await apiFetch<CapabilityItem[]>("/api/v1/multimodal/capabilities"));
      if (activeWorkspace) {
        setJobs(
          await apiFetch<MultimodalJob[]>(
            `/api/v1/multimodal/jobs?workspace_id=${encodeURIComponent(activeWorkspace.id)}`
          )
        );
      }
    } catch {
      // ignore
    }
  }, [activeWorkspace]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleInspectImage = async (e: FormEvent) => {
    e.preventDefault();
    if (!activeWorkspace || !imageFile) return;
    setBusy(true);
    setNotice(null);
    try {
      const fd = new FormData();
      fd.append("workspace_id", activeWorkspace.id);
      fd.append("run_ocr", "true");
      fd.append("file", imageFile);
      const csrf = getCsrfToken();
      const res = await fetch("/api/v1/multimodal/image/inspect", {
        method: "POST",
        credentials: "include",
        headers: csrf ? { "X-CSRF-Token": csrf } : {},
        body: fd,
      });
      if (!res.ok) throw new ApiError(`Upload failed (HTTP ${res.status})`, res.status);
      setImageFile(null);
      await loadData();
      setNotice({ type: "ok", text: "Image inspected successfully." });
    } catch (err) {
      setNotice({ type: "err", text: err instanceof Error ? err.message : "Failed." });
    } finally {
      setBusy(false);
    }
  };

  const handleTTS = async (e: FormEvent) => {
    e.preventDefault();
    if (!activeWorkspace || !ttsText.trim()) return;
    setBusy(true);
    setNotice(null);
    try {
      await apiFetch<MultimodalJob>("/api/v1/multimodal/tts", {
        method: "POST",
        body: JSON.stringify({ workspace_id: activeWorkspace.id, text: ttsText.trim() }),
      });
      setTtsText("");
      await loadData();
      setNotice({ type: "ok", text: "TTS job recorded." });
    } catch (err) {
      setNotice({ type: "err", text: err instanceof Error ? err.message : "Failed." });
    } finally {
      setBusy(false);
    }
  };

  if (!activeOrg || !activeWorkspace) {
    return (
      <div className="flex min-h-[80vh] flex-col items-center justify-center px-6 text-center">
        <Sparkles className="h-9 w-9 text-accent" />
        <h1 className="mt-4 text-xl font-semibold text-white">Select a Workspace</h1>
        <Link href="/settings" className="mt-6 rounded-xl bg-accent px-4 py-2.5 text-sm font-medium text-white">
          Go to Settings
        </Link>
      </div>
    );
  }

  return (
    <>
      <header className="sticky top-0 z-10 border-b border-borderSubtle bg-canvas/85 px-6 py-4 backdrop-blur-md lg:px-10">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2.5">
              <h1 className="text-xl font-semibold tracking-tight text-slate-100">
                Multimodal AI
              </h1>
              <span className="rounded-full bg-blue-500/10 px-2.5 py-0.5 text-xs font-medium text-blue-300 ring-1 ring-blue-500/25">
                Phase 9
              </span>
            </div>
            <p className="mt-0.5 text-xs text-slate-400">
              Modular adapters for image inspection, OCR, Whisper STT, and Piper TTS
            </p>
          </div>
          <select
            value={activeWorkspace.id}
            onChange={(e) => setActiveWorkspaceId(e.target.value)}
            className="rounded-lg border border-borderSubtle bg-surface px-3 py-2 text-xs text-slate-200"
          >
            {workspaces.map((ws) => (
              <option key={ws.id} value={ws.id}>{ws.name}</option>
            ))}
          </select>
        </div>
      </header>

      <div className="mx-auto max-w-6xl space-y-6 px-6 py-8 lg:px-10">
        {notice ? (
          <div className={cn("flex items-center justify-between rounded-xl border px-4 py-3 text-xs",
            notice.type === "ok"
              ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
              : "border-rose-500/30 bg-rose-500/10 text-rose-300")}>
            <span className="flex items-center gap-2">
              {notice.type === "ok" ? <CheckCircle2 className="h-4 w-4" /> : <AlertCircle className="h-4 w-4" />}
              {notice.text}
            </span>
            <button onClick={() => setNotice(null)} className="text-slate-400 hover:text-white">Dismiss</button>
          </div>
        ) : null}

        {/* Capabilities */}
        <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {capabilities.map((cap) => (
            <div key={cap.id} className="rounded-2xl border border-borderSubtle bg-surface p-4 space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold text-slate-100">{cap.name}</span>
                <span className={cn("rounded-full px-2 py-0.5 text-[10px] font-medium",
                  cap.available ? "bg-emerald-500/15 text-emerald-300" : "bg-amber-500/15 text-amber-300")}>
                  {cap.available ? "Ready" : "Optional"}
                </span>
              </div>
              <p className="font-mono text-[10px] text-blue-300">{cap.engine}</p>
              <p className="text-[11px] text-slate-400">{cap.detail}</p>
            </div>
          ))}
        </section>

        <section className="grid gap-6 md:grid-cols-2">
          <form onSubmit={handleInspectImage} className="rounded-2xl border border-borderSubtle bg-surface p-5 space-y-3">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-white">
              <ImageIcon className="h-4 w-4 text-blue-400" />
              Image Inspection &amp; OCR
            </h2>
            <label className="flex cursor-pointer flex-col items-center rounded-xl border border-dashed border-slate-700 bg-canvas/50 px-4 py-5 text-xs text-slate-300 hover:border-accent/50">
              <Upload className="h-5 w-5 text-slate-400" />
              <span className="mt-2">{imageFile ? imageFile.name : "Upload PNG, JPEG, GIF, or WEBP"}</span>
              <input type="file" accept=".png,.jpg,.jpeg,.gif,.webp" disabled={!canEdit}
                onChange={(e) => setImageFile(e.target.files?.[0] || null)} className="hidden" />
            </label>
            <button type="submit" disabled={!canEdit || !imageFile || busy}
              className="inline-flex items-center gap-1.5 rounded-xl bg-accent px-4 py-2 text-xs font-medium text-white hover:bg-blue-500 disabled:opacity-50">
              {busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : null}
              Inspect Image
            </button>
          </form>

          <form onSubmit={handleTTS} className="rounded-2xl border border-borderSubtle bg-surface p-5 space-y-3">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-white">
              <Volume2 className="h-4 w-4 text-emerald-400" />
              Speech Synthesis Probe (Piper)
            </h2>
            <textarea rows={3} required disabled={!canEdit} value={ttsText}
              onChange={(e) => setTtsText(e.target.value)}
              placeholder="Enter text to synthesize via Piper when installed..."
              className="w-full rounded-xl border border-borderSubtle bg-canvas px-3 py-2 text-xs text-slate-100 outline-none focus:border-accent" />
            <button type="submit" disabled={!canEdit || !ttsText.trim() || busy}
              className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-4 py-2 text-xs font-medium text-white hover:bg-emerald-500 disabled:opacity-50">
              <AudioLines className="h-3.5 w-3.5" />
              Run TTS Adapter
            </button>
          </form>
        </section>

        <section className="rounded-2xl border border-borderSubtle bg-surface p-5 space-y-3">
          <h2 className="text-sm font-semibold text-white">Recent Multimodal Jobs ({jobs.length})</h2>
          {jobs.length === 0 ? (
            <p className="text-xs text-slate-500">No multimodal jobs run yet.</p>
          ) : (
            <div className="space-y-2">
              {jobs.map((j) => (
                <div key={j.id} className="rounded-xl border border-borderSubtle bg-canvas/50 p-3 text-xs space-y-1">
                  <div className="flex items-center justify-between font-mono text-[10px]">
                    <span className="text-blue-300">{j.modality.toUpperCase()} · {j.engine} {j.filename ? `· ${j.filename}` : ""}</span>
                    <span className={j.status === "completed" ? "text-emerald-300" : "text-amber-300"}>
                      {j.status} · {formatTime(j.created_at)}
                    </span>
                  </div>
                  <p className="font-mono text-[11px] text-slate-400">
                    {JSON.stringify(j.result_json)}
                  </p>
                  {j.output_text ? <p className="text-slate-200">{j.output_text}</p> : null}
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    </>
  );
}
