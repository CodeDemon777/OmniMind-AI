"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import Link from "next/link";
import {
  AlertCircle,
  CheckCircle2,
  Loader2,
  Monitor,
  Play,
  Plus,
  RefreshCw,
  ShieldCheck,
  Terminal,
  Trash2,
} from "lucide-react";
import { useAuth } from "@/components/providers/AuthProvider";
import { apiFetch, ApiError } from "@/lib/api";
import { cn } from "@/lib/utils";

interface RashyStatus {
  installed: boolean;
  version: string | null;
  executable: string | null;
  mode_policy: string;
  allowed_providers: string[];
  mcp_command: string;
  platform_note: string;
}

interface RashyDryRunResult {
  exit_code: number;
  provider: string;
  mode: string;
  latency_ms: number;
  commands: Array<{ step: string; command: string }>;
  safety_gates: string[];
  result_summary: string;
  raw_output: string;
}

export default function RashyPage() {
  const { activeOrg, activeWorkspace, workspaces, setActiveWorkspaceId } = useAuth();
  const [status, setStatus] = useState<RashyStatus | null>(null);
  const [provider, setProvider] = useState("fake:demo");
  const [taskText, setTaskText] = useState("scroll down");
  const [running, setRunning] = useState(false);
  const [dryRun, setDryRun] = useState<RashyDryRunResult | null>(null);

  const [doctorOut, setDoctorOut] = useState<string | null>(null);
  const [doctorLoading, setDoctorLoading] = useState(false);

  const [notesOut, setNotesOut] = useState<string>("");
  const [appName, setAppName] = useState("");
  const [noteText, setNoteText] = useState("");
  const [notice, setNotice] = useState<{ type: "ok" | "err"; text: string } | null>(null);

  const canEdit =
    activeOrg?.role === "org_admin" ||
    activeOrg?.role === "analyst" ||
    activeWorkspace?.role === "org_admin" ||
    activeWorkspace?.role === "analyst";

  const loadMeta = useCallback(async () => {
    try {
      const [st, nt] = await Promise.all([
        apiFetch<RashyStatus>("/api/v1/rashy/status"),
        apiFetch<{ output: string }>("/api/v1/rashy/notes"),
      ]);
      setStatus(st);
      setNotesOut(nt.output || "");
    } catch (err) {
      setNotice({ type: "err", text: err instanceof ApiError ? err.message : "Failed to load Rashy status." });
    }
  }, []);

  useEffect(() => {
    void loadMeta();
  }, [loadMeta]);

  const handleDryRun = async (e: FormEvent) => {
    e.preventDefault();
    if (!activeWorkspace || !taskText.trim()) return;
    setRunning(true);
    setNotice(null);
    try {
      const res = await apiFetch<RashyDryRunResult>("/api/v1/rashy/dry-run", {
        method: "POST",
        body: JSON.stringify({
          workspace_id: activeWorkspace.id,
          task_text: taskText.trim(),
          provider,
          max_turns: 2,
        }),
      });
      setDryRun(res);
      setNotice({
        type: res.exit_code === 0 ? "ok" : "err",
        text: res.result_summary || `Dry-run exited (${res.exit_code}).`,
      });
    } catch (err) {
      setNotice({ type: "err", text: err instanceof ApiError ? err.message : "Dry-run failed." });
    } finally {
      setRunning(false);
    }
  };

  const handleDoctor = async () => {
    setDoctorLoading(true);
    setNotice(null);
    try {
      const resp = await apiFetch<{ output: string }>("/api/v1/rashy/doctor");
      setDoctorOut(resp.output);
    } catch (err) {
      setNotice({ type: "err", text: err instanceof ApiError ? err.message : "Doctor check failed." });
    } finally {
      setDoctorLoading(false);
    }
  };

  const handleAddNote = async (e: FormEvent) => {
    e.preventDefault();
    if (!activeWorkspace || !appName.trim() || !noteText.trim()) return;
    setNotice(null);
    try {
      await apiFetch("/api/v1/rashy/notes", {
        method: "POST",
        body: JSON.stringify({
          workspace_id: activeWorkspace.id,
          app_name: appName.trim(),
          note: noteText.trim(),
        }),
      });
      setAppName("");
      setNoteText("");
      await loadMeta();
      setNotice({ type: "ok", text: "Added per-app Rashy note." });
    } catch (err) {
      setNotice({ type: "err", text: err instanceof ApiError ? err.message : "Failed to add note." });
    }
  };

  const handleRemoveNotes = async (targetApp: string) => {
    if (!activeWorkspace || !targetApp.trim()) return;
    try {
      await apiFetch(
        `/api/v1/rashy/notes/${encodeURIComponent(targetApp.trim())}?workspace_id=${encodeURIComponent(activeWorkspace.id)}`,
        { method: "DELETE" }
      );
      await loadMeta();
      setNotice({ type: "ok", text: `Removed notes for "${targetApp.trim()}".` });
    } catch (err) {
      setNotice({ type: "err", text: err instanceof ApiError ? err.message : "Failed to remove notes." });
    }
  };

  if (!activeOrg || !activeWorkspace) {
    return (
      <div className="flex min-h-[80vh] flex-col items-center justify-center px-6 text-center">
        <Monitor className="h-9 w-9 text-accent" />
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
                Desktop Agent (Rashy)
              </h1>
              <span className="rounded-full bg-emerald-500/15 px-2.5 py-0.5 text-xs font-medium text-emerald-300 ring-1 ring-emerald-500/25">
                Dry-Run Only
              </span>
            </div>
            <p className="mt-0.5 text-xs text-slate-400">
              Isolated eniyos/rashy integration · Screen planning &amp; safety gate checks · Zero OS input injection from web API
            </p>
          </div>
          <select
            value={activeWorkspace.id}
            onChange={(e) => setActiveWorkspaceId(e.target.value)}
            className="rounded-lg border border-borderSubtle bg-surface px-3 py-2 text-xs text-slate-200 outline-none focus:border-accent"
          >
            {workspaces.map((ws) => (
              <option key={ws.id} value={ws.id}>
                {ws.name}
              </option>
            ))}
          </select>
        </div>
      </header>

      <div className="mx-auto max-w-6xl space-y-6 px-6 py-8 lg:px-10">
        {notice ? (
          <div
            className={cn(
              "flex items-center justify-between gap-2 rounded-xl border px-4 py-3 text-xs",
              notice.type === "ok"
                ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                : "border-rose-500/30 bg-rose-500/10 text-rose-300"
            )}
          >
            <span className="flex items-center gap-2">
              {notice.type === "ok" ? <CheckCircle2 className="h-4 w-4" /> : <AlertCircle className="h-4 w-4" />}
              {notice.text}
            </span>
            <button onClick={() => setNotice(null)} className="text-slate-400 hover:text-white">
              Dismiss
            </button>
          </div>
        ) : null}

        {/* Status Card */}
        <section className="grid gap-4 md:grid-cols-3">
          <div className="rounded-2xl border border-borderSubtle bg-surface p-5 space-y-1">
            <p className="text-xs text-slate-400">Installation</p>
            <p className="font-mono text-lg font-semibold text-white">
              {status?.installed ? status.version || "installed" : "Not installed"}
            </p>
            <p className="truncate font-mono text-[10px] text-slate-400">{status?.executable || "—"}</p>
          </div>
          <div className="rounded-2xl border border-borderSubtle bg-surface p-5 space-y-1">
            <p className="flex items-center gap-1.5 text-xs text-slate-400">
              <ShieldCheck className="h-3.5 w-3.5 text-emerald-400" />
              Safety Policy
            </p>
            <p className="font-mono text-lg font-semibold text-emerald-300">
              {status?.mode_policy || "dry-run-only"}
            </p>
            <p className="text-[11px] text-slate-400">Harness guardrails + Rashy gate</p>
          </div>
          <div className="rounded-2xl border border-borderSubtle bg-surface p-5 space-y-1">
            <p className="flex items-center gap-1.5 text-xs text-slate-400">
              <Terminal className="h-3.5 w-3.5 text-blue-400" />
              MCP Server Command
            </p>
            <code className="block break-all rounded bg-canvas px-2 py-1 font-mono text-[10px] text-blue-300">
              {status?.mcp_command || "rashy mcp"}
            </code>
          </div>
        </section>

        {/* Dry-Run Planner */}
        <section className="rounded-2xl border border-borderSubtle bg-surface p-6 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-sm font-semibold text-white">Safe Dry-Run Task Planner</h2>
            <select
              value={provider}
              onChange={(e) => setProvider(e.target.value)}
              className="rounded-lg border border-borderSubtle bg-canvas px-3 py-1.5 font-mono text-xs text-blue-300"
            >
              {(status?.allowed_providers || ["fake:demo", "ollama:qwen3:4b"]).map((p) => (
                <option key={p} value={p}>
                  {p}
                </option>
              ))}
            </select>
          </div>
          <form onSubmit={handleDryRun} className="flex flex-wrap gap-2.5">
            <input
              required
              disabled={!canEdit}
              value={taskText}
              onChange={(e) => setTaskText(e.target.value)}
              placeholder="e.g. scroll down, open Notepad, or describe a safe dry-run task..."
              className="flex-1 rounded-xl border border-borderSubtle bg-canvas px-4 py-2.5 text-sm text-slate-100 outline-none focus:border-accent disabled:opacity-50"
            />
            <button
              type="submit"
              disabled={!canEdit || running || !status?.installed}
              className="inline-flex items-center gap-2 rounded-xl bg-accent px-5 py-2.5 text-xs font-medium text-white hover:bg-blue-500 disabled:opacity-50"
            >
              {running ? <Loader2 className="h-4 w-4 animate-spin" /> : <Play className="h-4 w-4" />}
              Run Dry-Run
            </button>
          </form>

          {dryRun ? (
            <div className="space-y-3 border-t border-borderSubtle pt-4">
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                <span className="font-semibold text-blue-300">
                  Planned Commands ({dryRun.commands.length})
                </span>
                <span className="font-mono text-[10px] text-slate-400">
                  {dryRun.provider} · {dryRun.latency_ms} ms
                </span>
              </div>
              {dryRun.commands.length > 0 ? (
                <div className="space-y-1.5">
                  {dryRun.commands.map((c, i) => (
                    <div
                      key={`${c.step}-${i}`}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-borderSubtle bg-canvas/60 px-3 py-2 font-mono text-[11px]"
                    >
                      <span className="text-slate-100">
                        <span className="mr-2 text-blue-300">{c.step}</span>
                        {c.command}
                      </span>
                      {dryRun.safety_gates[i] ? (
                        <span
                          className={cn(
                            "rounded px-2 py-0.5 text-[10px]",
                            dryRun.safety_gates[i].startsWith("allow")
                              ? "bg-emerald-500/15 text-emerald-300"
                              : "bg-amber-500/15 text-amber-300"
                          )}
                        >
                          {dryRun.safety_gates[i].split("|")[0].trim()}
                        </span>
                      ) : null}
                    </div>
                  ))}
                </div>
              ) : null}
              <details className="rounded-lg border border-borderSubtle bg-canvas/40 p-3 text-[11px]">
                <summary className="cursor-pointer font-medium text-slate-300">Raw CLI Output</summary>
                <pre className="mt-2 max-h-60 overflow-auto whitespace-pre-wrap font-mono text-[10px] text-slate-400">
                  {dryRun.raw_output}
                </pre>
              </details>
            </div>
          ) : null}
        </section>

        {/* Per-App Notes & Doctor */}
        <section className="grid gap-6 md:grid-cols-2">
          <div className="rounded-2xl border border-borderSubtle bg-surface p-5 space-y-3">
            <h2 className="text-sm font-semibold text-white">Per-App Notes</h2>
            <form onSubmit={handleAddNote} className="space-y-2">
              <div className="flex gap-2">
                <input
                  required
                  disabled={!canEdit}
                  value={appName}
                  onChange={(e) => setAppName(e.target.value)}
                  placeholder="App (e.g. Mail)"
                  className="w-36 rounded-xl border border-borderSubtle bg-canvas px-3 py-2 text-xs text-slate-100"
                />
                <input
                  required
                  disabled={!canEdit}
                  value={noteText}
                  onChange={(e) => setNoteText(e.target.value)}
                  placeholder="Instruction note..."
                  className="flex-1 rounded-xl border border-borderSubtle bg-canvas px-3 py-2 text-xs text-slate-100"
                />
              </div>
              <div className="flex gap-2">
                <button
                  type="submit"
                  disabled={!canEdit}
                  className="inline-flex items-center gap-1 rounded-lg bg-accent px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-500 disabled:opacity-50"
                >
                  <Plus className="h-3.5 w-3.5" /> Add Note
                </button>
                {canEdit && appName.trim() ? (
                  <button
                    type="button"
                    onClick={() => void handleRemoveNotes(appName)}
                    className="inline-flex items-center gap-1 rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-1.5 text-xs text-rose-300"
                  >
                    <Trash2 className="h-3.5 w-3.5" /> Remove App Notes
                  </button>
                ) : null}
              </div>
            </form>
            <pre className="max-h-40 overflow-auto whitespace-pre-wrap rounded-xl border border-borderSubtle bg-canvas/50 p-3 font-mono text-[10px] text-slate-300">
              {notesOut || "No notes loaded."}
            </pre>
          </div>

          <div className="rounded-2xl border border-borderSubtle bg-surface p-5 space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-white">Rashy Doctor Diagnostics</h2>
              <button
                onClick={() => void handleDoctor()}
                disabled={doctorLoading || !status?.installed}
                className="inline-flex items-center gap-1.5 rounded-lg border border-borderSubtle bg-canvas px-3 py-1.5 text-xs text-slate-200 hover:bg-surfaceHover disabled:opacity-50"
              >
                <RefreshCw className={cn("h-3.5 w-3.5", doctorLoading && "animate-spin")} />
                Run Doctor
              </button>
            </div>
            <pre className="max-h-56 overflow-auto whitespace-pre-wrap rounded-xl border border-borderSubtle bg-canvas/50 p-3 font-mono text-[10px] text-slate-300">
              {doctorOut || 'Click "Run Doctor" to check screen capture, displays, and local Ollama reachability.'}
            </pre>
          </div>
        </section>
      </div>
    </>
  );
}
