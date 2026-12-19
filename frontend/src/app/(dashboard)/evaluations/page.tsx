"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import Link from "next/link";
import { LineChart, Loader2, Play, Trash2 } from "lucide-react";
import { useAuth } from "@/components/providers/AuthProvider";
import { apiFetch } from "@/lib/api";
import { formatTime } from "@/lib/utils";

interface EvalCaseResult {
  question: string;
  expected_answer: string;
  actual_answer: string;
  relevance: number;
  faithfulness: number;
  retrieval_precision: number;
  latency_ms: number;
  status: string;
}

interface EvaluationRun {
  id: string;
  name: string;
  eval_type: string;
  provider: string;
  model: string;
  avg_relevance: number;
  avg_faithfulness: number;
  avg_retrieval_precision: number;
  avg_latency_ms: number;
  error_rate: number;
  results_json: EvalCaseResult[];
  created_at: string;
}

export default function EvaluationsPage() {
  const { activeOrg, activeWorkspace, workspaces, setActiveWorkspaceId } = useAuth();
  const [runs, setRuns] = useState<EvaluationRun[]>([]);
  const [name, setName] = useState("RAG Baseline Eval");
  const [question, setQuestion] = useState("What is the refund window?");
  const [expected, setExpected] = useState("30 days full refund");
  const [running, setRunning] = useState(false);

  const canEdit =
    activeOrg?.role === "org_admin" ||
    activeOrg?.role === "analyst" ||
    activeWorkspace?.role === "org_admin" ||
    activeWorkspace?.role === "analyst";

  const loadRuns = useCallback(async () => {
    if (!activeWorkspace) return;
    try {
      setRuns(
        await apiFetch<EvaluationRun[]>(
          `/api/v1/evaluations?workspace_id=${encodeURIComponent(activeWorkspace.id)}`
        )
      );
    } catch {
      // ignore
    }
  }, [activeWorkspace]);

  useEffect(() => {
    void loadRuns();
  }, [loadRuns]);

  const handleRun = async (e: FormEvent) => {
    e.preventDefault();
    if (!activeWorkspace) return;
    setRunning(true);
    try {
      await apiFetch("/api/v1/evaluations", {
        method: "POST",
        body: JSON.stringify({
          workspace_id: activeWorkspace.id,
          name,
          eval_type: "rag",
          provider: "simulator",
          model: "omnimind-sim-v1",
          test_cases: [{ question, expected_answer: expected }],
        }),
      });
      await loadRuns();
    } finally {
      setRunning(false);
    }
  };

  if (!activeOrg || !activeWorkspace) {
    return (
      <div className="flex min-h-[80vh] flex-col items-center justify-center px-6 text-center">
        <LineChart className="h-9 w-9 text-accent" />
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
              <h1 className="text-xl font-semibold tracking-tight text-slate-100">Evaluations &amp; LLMOps</h1>
              <span className="rounded-full bg-emerald-500/15 px-2.5 py-0.5 text-xs font-medium text-emerald-300 ring-1 ring-emerald-500/25">
                Phase 11
              </span>
            </div>
            <p className="mt-0.5 text-xs text-slate-400">
              Measured relevance, faithfulness, retrieval precision, latency, and error rates
            </p>
          </div>
          <select value={activeWorkspace.id} onChange={(e) => setActiveWorkspaceId(e.target.value)}
            className="rounded-lg border border-borderSubtle bg-surface px-3 py-2 text-xs text-slate-200">
            {workspaces.map((ws) => <option key={ws.id} value={ws.id}>{ws.name}</option>)}
          </select>
        </div>
      </header>

      <div className="mx-auto max-w-6xl space-y-6 px-6 py-8 lg:px-10">
        <form onSubmit={handleRun} className="rounded-2xl border border-borderSubtle bg-surface p-5 space-y-3">
          <h2 className="text-sm font-semibold text-white">Run Measured Evaluation</h2>
          <div className="grid gap-3 md:grid-cols-3">
            <input required value={name} onChange={(e) => setName(e.target.value)}
              placeholder="Evaluation suite name"
              className="rounded-xl border border-borderSubtle bg-canvas px-3 py-2 text-xs text-slate-100" />
            <input required value={question} onChange={(e) => setQuestion(e.target.value)}
              placeholder="Test question"
              className="rounded-xl border border-borderSubtle bg-canvas px-3 py-2 text-xs text-slate-100" />
            <input value={expected} onChange={(e) => setExpected(e.target.value)}
              placeholder="Expected answer keywords"
              className="rounded-xl border border-borderSubtle bg-canvas px-3 py-2 text-xs text-slate-100" />
          </div>
          <button type="submit" disabled={!canEdit || running}
            className="inline-flex items-center gap-1.5 rounded-xl bg-accent px-4 py-2 text-xs font-medium text-white hover:bg-blue-500 disabled:opacity-50">
            {running ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Play className="h-3.5 w-3.5" />}
            Run Evaluation
          </button>
        </form>

        <div className="space-y-4">
          {runs.length === 0 ? (
            <p className="text-xs text-slate-500">No evaluation runs recorded yet.</p>
          ) : (
            runs.map((r) => (
              <div key={r.id} className="rounded-2xl border border-borderSubtle bg-surface p-5 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <p className="text-sm font-semibold text-white">{r.name}</p>
                    <p className="font-mono text-[10px] text-slate-400">
                      {r.provider} · {r.model} · {formatTime(r.created_at)}
                    </p>
                  </div>
                  {canEdit ? (
                    <button onClick={async () => { await apiFetch(`/api/v1/evaluations/${r.id}`, { method: "DELETE" }); await loadRuns(); }}
                      className="text-slate-500 hover:text-rose-300"><Trash2 className="h-3.5 w-3.5" /></button>
                  ) : null}
                </div>
                <div className="grid gap-3 sm:grid-cols-5 font-mono text-xs">
                  <div className="rounded-lg bg-canvas p-2.5"><span className="text-slate-500 block text-[10px]">RELEVANCE</span>{(r.avg_relevance * 100).toFixed(1)}%</div>
                  <div className="rounded-lg bg-canvas p-2.5"><span className="text-slate-500 block text-[10px]">FAITHFULNESS</span>{(r.avg_faithfulness * 100).toFixed(1)}%</div>
                  <div className="rounded-lg bg-canvas p-2.5"><span className="text-slate-500 block text-[10px]">RETRIEVAL</span>{(r.avg_retrieval_precision * 100).toFixed(1)}%</div>
                  <div className="rounded-lg bg-canvas p-2.5"><span className="text-slate-500 block text-[10px]">AVG LATENCY</span>{r.avg_latency_ms} ms</div>
                  <div className="rounded-lg bg-canvas p-2.5"><span className="text-slate-500 block text-[10px]">ERROR RATE</span>{(r.error_rate * 100).toFixed(1)}%</div>
                </div>
              </div>
            ))
          )}
        </div>
      </div>
    </>
  );
}
