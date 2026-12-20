"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import Link from "next/link";
import {
  AlertCircle,
  CheckCircle2,
  Cpu,
  Gauge,
  Loader2,
  Play,
  RefreshCw,
  RotateCcw,
  ShieldCheck,
  Sparkles,
  Star,
  Trash2,
  TrendingUp,
} from "lucide-react";
import { useAuth } from "@/components/providers/AuthProvider";
import { apiFetch, ApiError, modelsApi } from "@/lib/api";
import { cn } from "@/lib/utils";
import type { ProviderStatus } from "@/types/chat";

interface HarnessRunResult {
  allowed: boolean;
  blocked_reason: string | null;
  response_text: string;
  experience_id: string;
  classification: {
    task_type: string;
    complexity: string;
    confidence: number;
    signals: string[];
    use_structured_cot: boolean;
  };
  routing: {
    provider: string;
    model: string;
    temperature: number;
    max_tokens: number;
    reason: string;
    fallback_used: boolean;
  };
  runtime_tuning: {
    num_ctx?: number;
    num_predict?: number;
    keep_alive?: string;
    rationale?: string;
  };
  input_guardrails: { allowed: boolean; flags: string[]; redactions: string[]; reason: string | null };
  output_guardrails: { allowed?: boolean; flags?: string[]; redactions?: string[]; reason?: string | null };
  prompt_version: string;
  sources: Array<{ citation_index: number; filename: string; score: number; content: string }>;
  cache_hit: boolean;
  cache_similarity: number;
  attempts: number;
  retry_errors: string[];
  structured_data: Record<string, unknown> | null;
  structured_valid: boolean | null;
  verification: {
    risk_level: string;
    total_claims: number;
    supported_claims: number;
    unsupported_claims: number;
    unsupported_ratio: number;
    notes: string[];
    citations: { valid_ids: number[]; invalid_ids: number[]; is_valid: boolean; coverage: number };
    claim_checks: Array<{
      claim: string;
      supported: boolean;
      overlap_score: number;
      numeric_mismatch: boolean;
    }>;
  } | null;
  cove: {
    ran: boolean;
    questions: string[];
    answers: string[];
    independent_verification: boolean;
    note: string;
    latency_ms: number;
  } | null;
  prompt_tokens: number;
  completion_tokens: number;
  latency_ms: number;
  tokens_per_sec: number;
}

interface OptimizationOverview {
  quantization: {
    ollama_reachable: boolean;
    installed_models: Array<{
      name: string;
      parameter_size: string;
      quantization_level: string;
      size_gb: number;
      family: string;
    }>;
    recommended_quantization: string;
    recommended_context: number;
    speculative_decoding_status: string;
    notes: string[];
  };
  memory: { total_gb: number | null; available_gb: number | null; used_percent: number | null; source: string };
  semantic_cache: { active_entries: number; total_hits: number };
  runtime_profiles: Array<{
    task_type: string;
    num_ctx: number;
    num_predict: number;
    temperature: number;
    keep_alive: string;
    rationale: string;
  }>;
}

interface RSIOverview {
  analysis: {
    total_experiences: number;
    failure_counts: Record<string, number>;
    risk_counts: Record<string, number>;
    cache_hit_rate: number;
    avg_latency_ms: number;
    avg_tokens_per_sec: number;
    avg_feedback: number | null;
    top_issue_task_type: string | null;
    recommendations: string[];
  };
  prompt_versions: Array<{
    version_id: string;
    task_type: string;
    label: string;
    system_prompt: string;
    parent_version_id: string | null;
    rationale: string;
    is_active: boolean;
    benchmark_score: number | null;
  }>;
  benchmark_suites: Array<{ suite: string; filename: string; question_count: number }>;
  recent_benchmarks: Array<{
    id: string;
    suite_name: string;
    configuration: string;
    provider: string;
    model: string;
    total_questions: number;
    accuracy: number;
    avg_latency_ms: number;
    avg_tokens_per_sec: number;
    avg_unsupported_ratio: number;
  }>;
}

const SAMPLE_SCHEMA = JSON.stringify(
  {
    type: "object",
    required: ["summary", "confidence"],
    properties: {
      summary: { type: "string" },
      confidence: { type: "string" },
    },
  },
  null,
  2
);

export default function EngineLabPage() {
  const { activeOrg, activeWorkspace, workspaces, setActiveWorkspaceId } = useAuth();
  const [tab, setTab] = useState<"harness" | "optimization" | "rsi">("harness");
  const [providers, setProviders] = useState<ProviderStatus[]>([]);
  const [notice, setNotice] = useState<{ type: "ok" | "err"; text: string } | null>(null);

  // Harness state
  const [prompt, setPrompt] = useState("Explain the refund policy window using workspace documents.");
  const [provider, setProvider] = useState("simulator");
  const [model, setModel] = useState("omnimind-sim-v1");
  const [useRag, setUseRag] = useState(true);
  const [useCache, setUseCache] = useState(true);
  const [enableCove, setEnableCove] = useState(true);
  const [redactPii, setRedactPii] = useState(false);
  const [structuredMode, setStructuredMode] = useState(false);
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState<HarnessRunResult | null>(null);
  const [ratedScore, setRatedScore] = useState<number | null>(null);

  // Optimization & RSI state
  const [optData, setOptData] = useState<OptimizationOverview | null>(null);
  const [rsiData, setRsiData] = useState<RSIOverview | null>(null);
  const [evolveTask, setEvolveTask] = useState("rag_grounded");
  const [benchSuite, setBenchSuite] = useState<"factual" | "coding" | "reasoning">("factual");
  const [benchConfig, setBenchConfig] = useState<"raw" | "harness" | "harness_verified">("harness_verified");
  const [busy, setBusy] = useState(false);

  const canEdit =
    activeOrg?.role === "org_admin" ||
    activeOrg?.role === "analyst" ||
    activeWorkspace?.role === "org_admin" ||
    activeWorkspace?.role === "analyst";

  useEffect(() => {
    (async () => {
      try {
        const list = await modelsApi.listProviders();
        setProviders(list);
      } catch {
        // leave simulator defaults
      }
    })();
  }, []);

  const loadOptimization = useCallback(async () => {
    if (!activeWorkspace) return;
    try {
      setOptData(
        await apiFetch<OptimizationOverview>(
          `/api/v1/engine/optimization/overview?workspace_id=${encodeURIComponent(activeWorkspace.id)}`
        )
      );
    } catch (err) {
      setNotice({ type: "err", text: err instanceof ApiError ? err.message : "Failed to load optimization data." });
    }
  }, [activeWorkspace]);

  const loadRsi = useCallback(async () => {
    if (!activeWorkspace) return;
    try {
      setRsiData(
        await apiFetch<RSIOverview>(
          `/api/v1/engine/rsi/overview?workspace_id=${encodeURIComponent(activeWorkspace.id)}`
        )
      );
    } catch (err) {
      setNotice({ type: "err", text: err instanceof ApiError ? err.message : "Failed to load RSI data." });
    }
  }, [activeWorkspace]);

  useEffect(() => {
    if (tab === "optimization") void loadOptimization();
    if (tab === "rsi") void loadRsi();
  }, [tab, loadOptimization, loadRsi]);

  const handleRunHarness = async (e: FormEvent) => {
    e.preventDefault();
    if (!activeWorkspace || !prompt.trim()) return;
    setRunning(true);
    setNotice(null);
    setRatedScore(null);
    try {
      const res = await apiFetch<HarnessRunResult>("/api/v1/engine/harness/run", {
        method: "POST",
        body: JSON.stringify({
          workspace_id: activeWorkspace.id,
          prompt: prompt.trim(),
          provider,
          model,
          use_rag: useRag,
          use_semantic_cache: useCache,
          enable_cove: enableCove,
          redact_pii: redactPii,
          json_schema: structuredMode ? JSON.parse(SAMPLE_SCHEMA) : null,
        }),
      });
      setResult(res);
    } catch (err) {
      setNotice({ type: "err", text: err instanceof ApiError ? err.message : "Harness execution failed." });
    } finally {
      setRunning(false);
    }
  };

  const handleRate = async (score: number) => {
    if (!result?.experience_id) return;
    try {
      await apiFetch(`/api/v1/engine/rsi/experiences/${result.experience_id}/feedback`, {
        method: "POST",
        body: JSON.stringify({ score }),
      });
      setRatedScore(score);
      setNotice({ type: "ok", text: `Recorded feedback (${score}/5) in RSI experience store.` });
    } catch (err) {
      setNotice({ type: "err", text: err instanceof ApiError ? err.message : "Failed to save feedback." });
    }
  };

  const handleClearCache = async () => {
    if (!activeWorkspace) return;
    setBusy(true);
    try {
      const resp = await apiFetch<{ cleared: number }>(
        `/api/v1/engine/optimization/cache?workspace_id=${encodeURIComponent(activeWorkspace.id)}`,
        { method: "DELETE" }
      );
      setNotice({ type: "ok", text: `Cleared ${resp.cleared} semantic cache entries.` });
      await loadOptimization();
    } catch (err) {
      setNotice({ type: "err", text: err instanceof ApiError ? err.message : "Failed to clear cache." });
    } finally {
      setBusy(false);
    }
  };

  const handleEvolve = async () => {
    if (!activeWorkspace) return;
    setBusy(true);
    setNotice(null);
    try {
      const resp = await apiFetch<{ candidate: { label: string } }>("/api/v1/engine/rsi/prompts/evolve", {
        method: "POST",
        body: JSON.stringify({ workspace_id: activeWorkspace.id, task_type: evolveTask }),
      });
      setNotice({ type: "ok", text: `Proposed candidate: ${resp.candidate.label}` });
      await loadRsi();
    } catch (err) {
      setNotice({ type: "err", text: err instanceof ApiError ? err.message : "Evolution failed." });
    } finally {
      setBusy(false);
    }
  };

  const handlePromote = async (versionId: string) => {
    if (!activeWorkspace) return;
    setBusy(true);
    try {
      await apiFetch(`/api/v1/engine/rsi/prompts/${encodeURIComponent(versionId)}/promote?workspace_id=${encodeURIComponent(activeWorkspace.id)}`, { method: "POST" });
      setNotice({ type: "ok", text: `Promoted ${versionId} as active prompt.` });
      await loadRsi();
    } catch (err) {
      setNotice({ type: "err", text: err instanceof ApiError ? err.message : "Promote failed." });
    } finally {
      setBusy(false);
    }
  };

  const handleRollback = async (taskType: string) => {
    if (!activeWorkspace) return;
    setBusy(true);
    try {
      const resp = await apiFetch<{ version_id: string }>(
        `/api/v1/engine/rsi/prompts/${encodeURIComponent(taskType)}/rollback?workspace_id=${encodeURIComponent(activeWorkspace.id)}`,
        { method: "POST" }
      );
      setNotice({ type: "ok", text: `Rolled back ${taskType} to ${resp.version_id}.` });
      await loadRsi();
    } catch (err) {
      setNotice({ type: "err", text: err instanceof ApiError ? err.message : "Rollback failed." });
    } finally {
      setBusy(false);
    }
  };

  const handleRunBenchmark = async () => {
    if (!activeWorkspace) return;
    setBusy(true);
    setNotice(null);
    try {
      const resp = await apiFetch<{ accuracy: number; suite_name: string; configuration: string }>(
        "/api/v1/engine/rsi/benchmarks/run",
        {
          method: "POST",
          body: JSON.stringify({
            workspace_id: activeWorkspace.id,
            suite_name: benchSuite,
            configuration: benchConfig,
            provider,
            model,
            max_questions: 5,
          }),
        }
      );
      setNotice({
        type: "ok",
        text: `Benchmark ${resp.suite_name} (${resp.configuration}): accuracy ${(resp.accuracy * 100).toFixed(1)}%`,
      });
      await loadRsi();
    } catch (err) {
      setNotice({ type: "err", text: err instanceof ApiError ? err.message : "Benchmark failed." });
    } finally {
      setBusy(false);
    }
  };

  const selectedProvObj = providers.find((p) => p.id === provider);

  if (!activeOrg || !activeWorkspace) {
    return (
      <div className="flex min-h-[80vh] flex-col items-center justify-center px-6 text-center">
        <ShieldCheck className="h-9 w-9 text-accent" />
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
                Engine Lab
              </h1>
              <span className="rounded-full bg-blue-500/10 px-2.5 py-0.5 text-xs font-medium text-blue-300 ring-1 ring-blue-500/25">
                Harness · Verify · Optimize · RSI
              </span>
            </div>
            <p className="mt-0.5 text-xs text-slate-400">
              Model-agnostic 5-layer reliability, caching, quantization, and measured self-improvement console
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
        {/* Tabs */}
        <div className="flex flex-wrap gap-2">
          {[
            { id: "harness", label: "Harness & Verification", icon: ShieldCheck },
            { id: "optimization", label: "Inference Optimization", icon: Gauge },
            { id: "rsi", label: "RSI & Benchmarks", icon: TrendingUp },
          ].map((item) => {
            const Icon = item.icon;
            return (
              <button
                key={item.id}
                onClick={() => setTab(item.id as "harness" | "optimization" | "rsi")}
                className={cn(
                  "inline-flex items-center gap-2 rounded-xl border px-4 py-2 text-xs font-medium transition-colors",
                  tab === item.id
                    ? "border-accent/40 bg-accent/15 text-blue-200"
                    : "border-borderSubtle bg-surface text-slate-300 hover:bg-surfaceHover"
                )}
              >
                <Icon className="h-3.5 w-3.5" />
                {item.label}
              </button>
            );
          })}
        </div>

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

        {/* TAB 1: HARNESS & VERIFICATION */}
        {tab === "harness" ? (
          <div className="space-y-6">
            <form onSubmit={handleRunHarness} className="rounded-2xl border border-borderSubtle bg-surface p-6 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <h2 className="flex items-center gap-2 text-sm font-semibold text-white">
                  <Sparkles className="h-4 w-4 text-accent" />
                  5-Layer Harness Playground
                </h2>
                <div className="flex flex-wrap items-center gap-2">
                  <select
                    value={provider}
                    onChange={(e) => {
                      const pid = e.target.value;
                      setProvider(pid);
                      const p = providers.find((item) => item.id === pid);
                      if (p?.models[0]) setModel(p.models[0].id);
                    }}
                    className="rounded-lg border border-borderSubtle bg-canvas px-2.5 py-1.5 text-xs text-slate-200"
                  >
                    {providers.length > 0 ? (
                      providers.map((p) => (
                        <option key={p.id} value={p.id}>
                          {p.name}
                        </option>
                      ))
                    ) : (
                      <option value="simulator">Local Simulator (Dev)</option>
                    )}
                  </select>
                  <select
                    value={model}
                    onChange={(e) => setModel(e.target.value)}
                    className="rounded-lg border border-borderSubtle bg-canvas px-2.5 py-1.5 font-mono text-xs text-blue-300"
                  >
                    {(selectedProvObj?.models || [{ id: model, name: model }]).map((m) => (
                      <option key={m.id} value={m.id}>
                        {m.id}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <textarea
                rows={3}
                required
                value={prompt}
                onChange={(e) => setPrompt(e.target.value)}
                placeholder="Enter a prompt (try normal Q&A, coding, PII text, or prompt injection to test guardrails)..."
                className="w-full rounded-xl border border-borderSubtle bg-canvas px-4 py-3 text-sm text-slate-100 outline-none focus:border-accent"
              />

              <div className="flex flex-wrap items-center gap-4 text-xs text-slate-300">
                <label className="flex items-center gap-1.5">
                  <input type="checkbox" checked={useRag} onChange={(e) => setUseRag(e.target.checked)} className="accent-blue-500" />
                  RAG Grounding
                </label>
                <label className="flex items-center gap-1.5">
                  <input type="checkbox" checked={useCache} onChange={(e) => setUseCache(e.target.checked)} className="accent-blue-500" />
                  Semantic Cache
                </label>
                <label className="flex items-center gap-1.5">
                  <input type="checkbox" checked={enableCove} onChange={(e) => setEnableCove(e.target.checked)} className="accent-blue-500" />
                  CoVe Verification
                </label>
                <label className="flex items-center gap-1.5">
                  <input type="checkbox" checked={redactPii} onChange={(e) => setRedactPii(e.target.checked)} className="accent-blue-500" />
                  Redact PII
                </label>
                <label className="flex items-center gap-1.5">
                  <input type="checkbox" checked={structuredMode} onChange={(e) => setStructuredMode(e.target.checked)} className="accent-blue-500" />
                  JSON Schema
                </label>
              </div>

              <button
                type="submit"
                disabled={running || !prompt.trim()}
                className="inline-flex items-center gap-2 rounded-xl bg-accent px-5 py-2.5 text-xs font-medium text-white hover:bg-blue-500 disabled:opacity-50"
              >
                {running ? <Loader2 className="h-4 w-4 animate-spin" /> : <Play className="h-4 w-4" />}
                {running ? "Running 5-Layer Pipeline..." : "Run Harness Pipeline"}
              </button>
            </form>

            {result ? (
              <div className="space-y-4">
                <div className="grid gap-3 sm:grid-cols-5 text-xs font-mono">
                  <div className="rounded-xl border border-borderSubtle bg-surface p-3">
                    <span className="block text-[10px] text-slate-500">TASK / TIER</span>
                    <span className="text-blue-300">{result.classification.task_type}</span> ({result.classification.complexity})
                  </div>
                  <div className="rounded-xl border border-borderSubtle bg-surface p-3">
                    <span className="block text-[10px] text-slate-500">CACHE</span>
                    <span className={result.cache_hit ? "text-emerald-300" : "text-slate-300"}>
                      {result.cache_hit ? `HIT (${(result.cache_similarity * 100).toFixed(1)}%)` : "MISS"}
                    </span>
                  </div>
                  <div className="rounded-xl border border-borderSubtle bg-surface p-3">
                    <span className="block text-[10px] text-slate-500">RISK LEVEL</span>
                    <span
                      className={cn(
                        result.verification?.risk_level === "low" && "text-emerald-300",
                        result.verification?.risk_level === "medium" && "text-amber-300",
                        result.verification?.risk_level === "high" && "text-rose-300",
                        (!result.verification || result.verification.risk_level === "unverified") && "text-slate-300"
                      )}
                    >
                      {result.verification?.risk_level || (result.allowed ? "unverified" : "blocked")}
                    </span>
                  </div>
                  <div className="rounded-xl border border-borderSubtle bg-surface p-3">
                    <span className="block text-[10px] text-slate-500">LATENCY</span>
                    <span>{result.latency_ms} ms</span>
                  </div>
                  <div className="rounded-xl border border-borderSubtle bg-surface p-3">
                    <span className="block text-[10px] text-slate-500">THROUGHPUT</span>
                    <span>{result.tokens_per_sec} tok/s</span>
                  </div>
                </div>

                {!result.allowed ? (
                  <div className="rounded-2xl border border-rose-500/40 bg-rose-500/10 p-5 text-xs text-rose-200 space-y-1">
                    <p className="font-semibold">Blocked by Input Guardrails</p>
                    <p>{result.blocked_reason}</p>
                    <p className="font-mono text-[10px] text-rose-300">flags: {result.input_guardrails.flags.join(", ")}</p>
                  </div>
                ) : (
                  <div className="rounded-2xl border border-accent/30 bg-surface p-5 space-y-3">
                    <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                      <span className="font-semibold text-blue-300">
                        Response · {result.routing.provider}/{result.routing.model} · prompt {result.prompt_version}
                      </span>
                      <span className="font-mono text-[10px] text-slate-400">
                        attempts: {result.attempts} · sources: {result.sources.length}
                      </span>
                    </div>
                    <p className="whitespace-pre-wrap text-sm leading-relaxed text-slate-100">
                      {result.response_text}
                    </p>
                    {result.input_guardrails.redactions.length > 0 ? (
                      <p className="font-mono text-[10px] text-amber-300">
                        PII Redacted: {result.input_guardrails.redactions.join(", ")}
                      </p>
                    ) : null}
                    <div className="flex items-center gap-2 pt-2 text-xs text-slate-400">
                      <span>RSI Feedback:</span>
                      {[1, 2, 3, 4, 5].map((star) => (
                        <button
                          key={star}
                          onClick={() => void handleRate(star)}
                          className={cn(
                            "rounded p-1",
                            (ratedScore ?? 0) >= star ? "text-amber-400" : "text-slate-600 hover:text-amber-300"
                          )}
                          title={`Rate ${star}/5`}
                        >
                          <Star className="h-3.5 w-3.5 fill-current" />
                        </button>
                      ))}
                    </div>
                  </div>
                )}

                {result.verification || result.cove ? (
                  <div className="grid gap-4 md:grid-cols-2 text-xs">
                    {result.verification ? (
                      <div className="rounded-2xl border border-borderSubtle bg-surface p-4 space-y-2">
                        <p className="font-semibold text-slate-100">Hallucination &amp; Citation Check</p>
                        <p className="font-mono text-[11px] text-slate-400">
                          Claims: {result.verification.supported_claims}/{result.verification.total_claims} supported ·
                          Invalid citations: {result.verification.citations.invalid_ids.length}
                        </p>
                        {result.verification.notes.map((n, i) => (
                          <p key={i} className="text-amber-300/90">• {n}</p>
                        ))}
                      </div>
                    ) : null}
                    {result.cove ? (
                      <div className="rounded-2xl border border-borderSubtle bg-surface p-4 space-y-2">
                        <p className="font-semibold text-slate-100">Chain-of-Verification (CoVe)</p>
                        <p className="text-[11px] text-slate-400">{result.cove.note}</p>
                        <p className="font-mono text-[10px] text-slate-500">
                          independent_verification: {String(result.cove.independent_verification)} · {result.cove.latency_ms} ms
                        </p>
                      </div>
                    ) : null}
                  </div>
                ) : null}
              </div>
            ) : null}
          </div>
        ) : null}

        {/* TAB 2: INFERENCE OPTIMIZATION */}
        {tab === "optimization" ? (
          <div className="space-y-6">
            <div className="flex justify-end">
              <button
                onClick={() => void loadOptimization()}
                className="inline-flex items-center gap-1.5 rounded-lg border border-borderSubtle bg-surface px-3 py-1.5 text-xs text-slate-200 hover:bg-surfaceHover"
              >
                <RefreshCw className="h-3.5 w-3.5" />
                Refresh Telemetry
              </button>
            </div>
            {optData ? (
              <>
                <div className="grid gap-4 sm:grid-cols-3">
                  <div className="rounded-2xl border border-borderSubtle bg-surface p-5 space-y-1">
                    <p className="flex items-center gap-1.5 text-xs text-slate-400">
                      <Cpu className="h-3.5 w-3.5 text-accent" />
                      Host RAM ({optData.memory.source})
                    </p>
                    <p className="font-mono text-2xl font-semibold text-white">
                      {optData.memory.used_percent !== null ? `${optData.memory.used_percent}%` : "N/A"}
                    </p>
                    <p className="font-mono text-[11px] text-slate-400">
                      {optData.memory.available_gb ?? "—"} GB free / {optData.memory.total_gb ?? "—"} GB total
                    </p>
                  </div>
                  <div className="rounded-2xl border border-borderSubtle bg-surface p-5 space-y-1">
                    <p className="text-xs text-slate-400">Recommended Quantization</p>
                    <p className="font-mono text-2xl font-semibold text-emerald-300">
                      {optData.quantization.recommended_quantization}
                    </p>
                    <p className="font-mono text-[11px] text-slate-400">
                      num_ctx ceiling: {optData.quantization.recommended_context}
                    </p>
                  </div>
                  <div className="rounded-2xl border border-borderSubtle bg-surface p-5 space-y-2">
                    <div className="flex items-center justify-between">
                      <p className="text-xs text-slate-400">Semantic Cache</p>
                      {canEdit ? (
                        <button
                          onClick={() => void handleClearCache()}
                          disabled={busy}
                          className="inline-flex items-center gap-1 text-[11px] text-rose-300 hover:text-rose-200"
                        >
                          <Trash2 className="h-3 w-3" /> Purge
                        </button>
                      ) : null}
                    </div>
                    <p className="font-mono text-2xl font-semibold text-blue-300">
                      {optData.semantic_cache.active_entries} entries
                    </p>
                    <p className="font-mono text-[11px] text-slate-400">
                      {optData.semantic_cache.total_hits} total hits
                    </p>
                  </div>
                </div>

                <div className="rounded-2xl border border-borderSubtle bg-surface p-5 space-y-3">
                  <h2 className="text-sm font-semibold text-white">Installed Ollama Models &amp; Quantization</h2>
                  {optData.quantization.installed_models.length === 0 ? (
                    <p className="text-xs text-slate-400">Ollama not reachable or no models installed.</p>
                  ) : (
                    <div className="overflow-x-auto">
                      <table className="w-full text-left text-xs">
                        <thead>
                          <tr className="border-b border-borderSubtle text-slate-400">
                            <th className="py-2 pr-4">Model</th>
                            <th className="py-2 pr-4">Params</th>
                            <th className="py-2 pr-4">Quantization</th>
                            <th className="py-2 pr-4">Size</th>
                            <th className="py-2">Family</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-borderSubtle/60 font-mono">
                          {optData.quantization.installed_models.map((m) => (
                            <tr key={m.name}>
                              <td className="py-2 pr-4 text-blue-300">{m.name}</td>
                              <td className="py-2 pr-4 text-slate-200">{m.parameter_size}</td>
                              <td className="py-2 pr-4 text-emerald-300">{m.quantization_level}</td>
                              <td className="py-2 pr-4 text-slate-300">{m.size_gb} GB</td>
                              <td className="py-2 text-slate-400">{m.family}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                  <p className="text-[11px] text-slate-400">{optData.quantization.speculative_decoding_status}</p>
                </div>

                <div className="rounded-2xl border border-borderSubtle bg-surface p-5 space-y-3">
                  <h2 className="text-sm font-semibold text-white">Task-Tuned Ollama KV-Cache Profiles</h2>
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead>
                        <tr className="border-b border-borderSubtle text-slate-400">
                          <th className="py-2 pr-3">Task Type</th>
                          <th className="py-2 pr-3">num_ctx</th>
                          <th className="py-2 pr-3">num_predict</th>
                          <th className="py-2 pr-3">temp</th>
                          <th className="py-2">Rationale</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-borderSubtle/60">
                        {optData.runtime_profiles.map((rp) => (
                          <tr key={rp.task_type}>
                            <td className="py-2 pr-3 font-mono text-blue-300">{rp.task_type}</td>
                            <td className="py-2 pr-3 font-mono text-slate-200">{rp.num_ctx}</td>
                            <td className="py-2 pr-3 font-mono text-slate-200">{rp.num_predict}</td>
                            <td className="py-2 pr-3 font-mono text-slate-200">{rp.temperature}</td>
                            <td className="py-2 text-slate-400">{rp.rationale}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              </>
            ) : null}
          </div>
        ) : null}

        {/* TAB 3: RSI & BENCHMARKS */}
        {tab === "rsi" ? (
          <div className="space-y-6">
            {rsiData ? (
              <>
                <div className="grid gap-4 sm:grid-cols-4 font-mono">
                  <div className="rounded-2xl border border-borderSubtle bg-surface p-4">
                    <span className="text-[10px] text-slate-500 block">EXPERIENCES</span>
                    <span className="text-2xl text-white">{rsiData.analysis.total_experiences}</span>
                  </div>
                  <div className="rounded-2xl border border-borderSubtle bg-surface p-4">
                    <span className="text-[10px] text-slate-500 block">CACHE HIT RATE</span>
                    <span className="text-2xl text-emerald-300">{(rsiData.analysis.cache_hit_rate * 100).toFixed(1)}%</span>
                  </div>
                  <div className="rounded-2xl border border-borderSubtle bg-surface p-4">
                    <span className="text-[10px] text-slate-500 block">AVG LATENCY</span>
                    <span className="text-2xl text-blue-300">{rsiData.analysis.avg_latency_ms} ms</span>
                  </div>
                  <div className="rounded-2xl border border-borderSubtle bg-surface p-4">
                    <span className="text-[10px] text-slate-500 block">AVG FEEDBACK</span>
                    <span className="text-2xl text-amber-300">{rsiData.analysis.avg_feedback ?? "—"}</span>
                  </div>
                </div>

                <div className="grid gap-4 md:grid-cols-2">
                  <div className="rounded-2xl border border-borderSubtle bg-surface p-5 space-y-3">
                    <h2 className="text-sm font-semibold text-white">Failure Analysis &amp; Prompt Evolution</h2>
                    <div className="space-y-1 text-xs text-slate-300">
                      {rsiData.analysis.recommendations.map((rec, i) => (
                        <p key={i}>• {rec}</p>
                      ))}
                    </div>
                    {canEdit ? (
                      <div className="flex flex-wrap items-center gap-2 pt-2">
                        <select
                          value={evolveTask}
                          onChange={(e) => setEvolveTask(e.target.value)}
                          className="rounded-lg border border-borderSubtle bg-canvas px-2.5 py-1.5 font-mono text-xs text-slate-200"
                        >
                          {["factual_qa", "rag_grounded", "structured_json", "coding", "reasoning", "summarization", "data_analysis"].map((t) => (
                            <option key={t} value={t}>{t}</option>
                          ))}
                        </select>
                        <button
                          onClick={() => void handleEvolve()}
                          disabled={busy}
                          className="rounded-lg bg-accent px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-500 disabled:opacity-50"
                        >
                          Propose Candidate
                        </button>
                        <button
                          onClick={() => void handleRollback(evolveTask)}
                          disabled={busy}
                          className="inline-flex items-center gap-1 rounded-lg border border-borderSubtle bg-canvas px-3 py-1.5 text-xs text-slate-200 hover:bg-surfaceHover"
                        >
                          <RotateCcw className="h-3 w-3" />
                          Rollback
                        </button>
                      </div>
                    ) : null}
                  </div>

                  <div className="rounded-2xl border border-borderSubtle bg-surface p-5 space-y-3">
                    <h2 className="text-sm font-semibold text-white">Benchmark Runner</h2>
                    <div className="grid grid-cols-2 gap-2">
                      <select
                        value={benchSuite}
                        onChange={(e) => setBenchSuite(e.target.value as "factual" | "coding" | "reasoning")}
                        className="rounded-lg border border-borderSubtle bg-canvas px-2.5 py-1.5 text-xs text-slate-200"
                      >
                        <option value="factual">Factual Suite</option>
                        <option value="coding">Coding Suite</option>
                        <option value="reasoning">Reasoning Suite</option>
                      </select>
                      <select
                        value={benchConfig}
                        onChange={(e) => setBenchConfig(e.target.value as "raw" | "harness" | "harness_verified")}
                        className="rounded-lg border border-borderSubtle bg-canvas px-2.5 py-1.5 text-xs text-slate-200"
                      >
                        <option value="raw">Raw Baseline</option>
                        <option value="harness">Harness Only</option>
                        <option value="harness_verified">Harness + Context</option>
                      </select>
                    </div>
                    <button
                      onClick={() => void handleRunBenchmark()}
                      disabled={!canEdit || busy}
                      className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-4 py-2 text-xs font-medium text-white hover:bg-emerald-500 disabled:opacity-50"
                    >
                      <Play className="h-3.5 w-3.5" />
                      Run Benchmark ({provider})
                    </button>
                  </div>
                </div>

                <div className="rounded-2xl border border-borderSubtle bg-surface p-5 space-y-3">
                  <h2 className="text-sm font-semibold text-white">Prompt Versions ({rsiData.prompt_versions.length})</h2>
                  <div className="space-y-2">
                    {rsiData.prompt_versions.slice(0, 10).map((v) => (
                      <div key={v.version_id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-borderSubtle bg-canvas/50 p-3 text-xs">
                        <div className="min-w-0 flex-1">
                          <p className="font-medium text-slate-100">
                            <span className="font-mono text-blue-300">{v.task_type}</span> · {v.label}
                            {v.is_active ? (
                              <span className="ml-2 rounded-full bg-emerald-500/15 px-2 py-0.5 text-[10px] text-emerald-300">active</span>
                            ) : null}
                          </p>
                          <p className="truncate font-mono text-[10px] text-slate-400">{v.rationale || v.version_id}</p>
                        </div>
                        {canEdit && !v.is_active ? (
                          <button
                            onClick={() => void handlePromote(v.version_id)}
                            disabled={busy}
                            className="rounded-lg bg-accent/20 px-2.5 py-1 text-[11px] font-medium text-blue-200 ring-1 ring-accent/30 hover:bg-accent/30"
                          >
                            Promote
                          </button>
                        ) : null}
                      </div>
                    ))}
                  </div>
                </div>

                <div className="rounded-2xl border border-borderSubtle bg-surface p-5 space-y-3">
                  <h2 className="text-sm font-semibold text-white">Measured Benchmark Runs ({rsiData.recent_benchmarks.length})</h2>
                  {rsiData.recent_benchmarks.length === 0 ? (
                    <p className="text-xs text-slate-500">No benchmark runs recorded yet.</p>
                  ) : (
                    <div className="overflow-x-auto">
                      <table className="w-full text-left font-mono text-xs">
                        <thead>
                          <tr className="border-b border-borderSubtle text-slate-400">
                            <th className="py-2 pr-3">Suite</th>
                            <th className="py-2 pr-3">Config</th>
                            <th className="py-2 pr-3">Provider</th>
                            <th className="py-2 pr-3">Accuracy</th>
                            <th className="py-2 pr-3">Latency</th>
                            <th className="py-2">Unsupported</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-borderSubtle/60">
                          {rsiData.recent_benchmarks.map((b) => (
                            <tr key={b.id}>
                              <td className="py-2 pr-3 text-blue-300">{b.suite_name}</td>
                              <td className="py-2 pr-3 text-slate-200">{b.configuration}</td>
                              <td className="py-2 pr-3 text-slate-400">{b.provider}/{b.model}</td>
                              <td className="py-2 pr-3 text-emerald-300">{(b.accuracy * 100).toFixed(1)}%</td>
                              <td className="py-2 pr-3 text-slate-300">{b.avg_latency_ms} ms</td>
                              <td className="py-2 text-amber-300">{(b.avg_unsupported_ratio * 100).toFixed(1)}%</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </div>
              </>
            ) : null}
          </div>
        ) : null}
      </div>
    </>
  );
}
