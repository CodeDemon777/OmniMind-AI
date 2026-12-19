"use client";

import { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  Database,
  ExternalLink,
  Layers,
  RefreshCw,
  Server,
  Sparkles,
  Zap,
} from "lucide-react";
import { Sidebar } from "@/components/layout/Sidebar";
import { API_BASE_URL, fetchReadiness } from "@/lib/api";
import { cn, formatTime } from "@/lib/utils";
import type { ReadinessResponse } from "@/types/health";

const milestones = [
  { num: "01", title: "Foundation", desc: "FastAPI, Next.js, PostgreSQL, Redis", status: "active" },
  { num: "02", title: "Authentication", desc: "JWT, Argon2, RBAC, workspaces", status: "next" },
  { num: "03", title: "AI Chat", desc: "LLM gateway, history, streaming", status: "planned" },
  { num: "04", title: "Knowledge & RAG", desc: "PDF ingestion, embeddings, citations", status: "planned" },
  { num: "05", title: "Prompt Studio", desc: "Templates, variables, versions", status: "planned" },
  { num: "06", title: "Agent Studio", desc: "LangGraph, tools, human approvals", status: "planned" },
  { num: "07", title: "Workflows", desc: "Multi-step task automation", status: "planned" },
  { num: "08", title: "Dataset Intelligence", desc: "CSV profiling, charts, insights", status: "planned" },
  { num: "09", title: "Multimodal AI", desc: "OCR, image and audio pipelines", status: "planned" },
  { num: "10", title: "Model Lab", desc: "Training, LoRA, model registry", status: "planned" },
  { num: "11", title: "LLMOps", desc: "RAGAS, MLflow, telemetry", status: "planned" },
  { num: "12", title: "Final Release", desc: "Security, E2E tests, docs", status: "planned" },
] as const;

interface StatusCardProps {
  title: string;
  icon: React.ComponentType<{ className?: string }>;
  healthy: boolean | null;
  primaryValue: string;
  detail: string;
  error?: string | null;
}

function StatusCard({
  title,
  icon: Icon,
  healthy,
  primaryValue,
  detail,
  error,
}: StatusCardProps) {
  return (
    <div className="rounded-2xl border border-borderSubtle bg-surface p-5 transition-colors hover:border-slate-700">
      <div className="flex items-start justify-between">
        <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-slate-800/80 text-slate-300 ring-1 ring-slate-700/70">
          <Icon className="h-5 w-5" />
        </div>
        <span
          className={cn(
            "inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium ring-1",
            healthy === null && "bg-slate-800/60 text-slate-400 ring-slate-700",
            healthy === true &&
              "bg-emerald-500/10 text-emerald-300 ring-emerald-500/25",
            healthy === false && "bg-rose-500/10 text-rose-300 ring-rose-500/25"
          )}
        >
          {healthy === true ? (
            <CheckCircle2 className="h-3.5 w-3.5" />
          ) : healthy === false ? (
            <AlertCircle className="h-3.5 w-3.5" />
          ) : null}
          {healthy === null ? "Checking" : healthy ? "Online" : "Offline"}
        </span>
      </div>

      <p className="mt-4 text-xs font-medium uppercase tracking-wider text-slate-400">
        {title}
      </p>
      <p className="mt-1 font-mono text-lg font-semibold text-slate-100">
        {primaryValue}
      </p>
      <p className="mt-1 text-xs text-slate-400">{detail}</p>
      {error ? (
        <p className="mt-2 truncate rounded-lg bg-rose-950/40 px-2.5 py-1.5 font-mono text-[11px] text-rose-300">
          {error}
        </p>
      ) : null}
    </div>
  );
}

export default function DashboardPage() {
  const [readiness, setReadiness] = useState<ReadinessResponse | null>(null);
  const [latencyMs, setLatencyMs] = useState<number | null>(null);
  const [fetchError, setFetchError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const loadHealth = useCallback(async () => {
    setLoading(true);
    const result = await fetchReadiness();
    setReadiness(result.data);
    setLatencyMs(result.latencyMs);
    setFetchError(result.error);
    setLoading(false);
  }, []);

  useEffect(() => {
    loadHealth();
  }, [loadHealth]);

  const backendHealthy = readiness ? true : fetchError ? false : null;
  const pgHealthy = readiness ? readiness.database.connected : fetchError ? false : null;
  const vectorHealthy = readiness
    ? readiness.database.pgvector_enabled
    : fetchError
      ? false
      : null;
  const redisHealthy = readiness ? readiness.redis.connected : fetchError ? false : null;
  const systemReady = readiness?.status === "ready";

  return (
    <div className="flex min-h-screen bg-canvas">
      <Sidebar />

      <main className="flex-1 overflow-y-auto">
        <header className="sticky top-0 z-10 border-b border-borderSubtle bg-canvas/85 px-6 py-4 backdrop-blur-md lg:px-10">
          <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4">
            <div>
              <div className="flex items-center gap-2.5">
                <h1 className="text-xl font-semibold tracking-tight text-slate-100">
                  System Foundation
                </h1>
                <span className="rounded-full bg-blue-500/10 px-2.5 py-0.5 text-xs font-medium text-blue-300 ring-1 ring-blue-500/25">
                  Phase 1
                </span>
              </div>
              <p className="mt-0.5 text-xs text-slate-400">
                Modular-monolith runtime status &amp; zero-cost local infrastructure
              </p>
            </div>

            <div className="flex items-center gap-2.5">
              <a
                href={`${API_BASE_URL}/docs`}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1.5 rounded-lg border border-borderSubtle bg-surface px-3 py-2 text-xs font-medium text-slate-200 transition-colors hover:bg-surfaceHover"
              >
                API Docs
                <ExternalLink className="h-3.5 w-3.5 text-slate-400" />
              </a>
              <button
                onClick={loadHealth}
                disabled={loading}
                className="inline-flex items-center gap-1.5 rounded-lg bg-accent px-3.5 py-2 text-xs font-medium text-white transition-colors hover:bg-blue-500 disabled:opacity-60"
              >
                <RefreshCw className={cn("h-3.5 w-3.5", loading && "animate-spin")} />
                Check Health
              </button>
            </div>
          </div>
        </header>

        <div className="mx-auto max-w-6xl space-y-8 px-6 py-8 lg:px-10">
          {/* Status Banner */}
          <section className="rounded-2xl border border-borderSubtle bg-gradient-to-br from-surface via-surface to-blue-950/25 p-6">
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div>
                <p className="inline-flex items-center gap-1.5 text-xs font-medium text-blue-300">
                  <Sparkles className="h-3.5 w-3.5" />
                  OmniMind AI Control Plane
                </p>
                <h2 className="mt-2 text-2xl font-semibold tracking-tight text-white">
                  {loading && !readiness
                    ? "Verifying local infrastructure..."
                    : systemReady
                      ? "All Phase 1 services are online"
                      : "Infrastructure check needs attention"}
                </h2>
                <p className="mt-1.5 max-w-2xl text-sm text-slate-400">
                  {systemReady
                    ? "FastAPI backend, PostgreSQL with pgvector, and Redis are connected and healthy. Ready to proceed to Phase 2 (Authentication & Multi-Tenancy)."
                    : fetchError
                      ? `Could not connect to ${API_BASE_URL}. Confirm the FastAPI server and Docker services are running.`
                      : "One or more backing services reported an unhealthy status."}
                </p>
              </div>

              <div className="flex gap-6 rounded-xl border border-borderSubtle bg-canvas/70 px-5 py-3.5 font-mono text-xs">
                <div>
                  <p className="text-slate-500">LATENCY</p>
                  <p className="mt-0.5 text-sm font-semibold text-slate-100">
                    {latencyMs !== null ? `${latencyMs} ms` : "—"}
                  </p>
                </div>
                <div className="w-px bg-borderSubtle" />
                <div>
                  <p className="text-slate-500">VERSION</p>
                  <p className="mt-0.5 text-sm font-semibold text-slate-100">
                    {readiness?.version ?? "0.1.0"}
                  </p>
                </div>
                <div className="w-px bg-borderSubtle" />
                <div>
                  <p className="text-slate-500">CHECKED</p>
                  <p className="mt-0.5 text-sm font-semibold text-slate-100">
                    {formatTime(readiness?.timestamp)}
                  </p>
                </div>
              </div>
            </div>
          </section>

          {/* Service Health Cards */}
          <section>
            <h3 className="mb-4 text-sm font-semibold text-slate-200">
              Service Readiness
            </h3>
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
              <StatusCard
                title="FastAPI Backend"
                icon={Server}
                healthy={backendHealthy}
                primaryValue={readiness ? `v${readiness.version}` : "Unavailable"}
                detail={
                  readiness
                    ? `Env: ${readiness.environment} · :8000`
                    : `Target: ${API_BASE_URL}`
                }
                error={!readiness ? fetchError : null}
              />
              <StatusCard
                title="PostgreSQL"
                icon={Database}
                healthy={pgHealthy}
                primaryValue={
                  readiness?.database.postgres_version
                    ? `PG ${readiness.database.postgres_version.split(" ")[0]}`
                    : "Unavailable"
                }
                detail="Primary relational store · :5433"
                error={readiness?.database.error}
              />
              <StatusCard
                title="pgvector Extension"
                icon={Layers}
                healthy={vectorHealthy}
                primaryValue={
                  readiness?.database.pgvector_version
                    ? `v${readiness.database.pgvector_version}`
                    : "Not enabled"
                }
                detail="Vector embeddings for RAG search"
              />
              <StatusCard
                title="Redis Cache"
                icon={Zap}
                healthy={redisHealthy}
                primaryValue={
                  readiness?.redis.redis_version
                    ? `v${readiness.redis.redis_version}`
                    : "Unavailable"
                }
                detail="Caching & job coordination · :6379"
                error={readiness?.redis.error}
              />
            </div>
          </section>

          {/* Implementation Milestones */}
          <section>
            <div className="mb-4 flex items-center justify-between">
              <h3 className="text-sm font-semibold text-slate-200">
                Implementation Roadmap
              </h3>
              <span className="font-mono text-xs text-slate-400">
                12-Milestone Modular Rollout
              </span>
            </div>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {milestones.map((m) => (
                <div
                  key={m.num}
                  className={cn(
                    "rounded-xl border p-4 transition-colors",
                    m.status === "active"
                      ? "border-accent/40 bg-accent/10"
                      : m.status === "next"
                        ? "border-slate-700 bg-surface"
                        : "border-borderSubtle bg-surface/50"
                  )}
                >
                  <div className="flex items-center justify-between">
                    <span
                      className={cn(
                        "font-mono text-xs font-semibold",
                        m.status === "active"
                          ? "text-blue-300"
                          : m.status === "next"
                            ? "text-slate-300"
                            : "text-slate-500"
                      )}
                    >
                      {m.num}
                    </span>
                    <span
                      className={cn(
                        "rounded-full px-2 py-0.5 text-[10px] font-medium uppercase tracking-wider",
                        m.status === "active"
                          ? "bg-emerald-500/15 text-emerald-300"
                          : m.status === "next"
                            ? "bg-blue-500/15 text-blue-300"
                            : "bg-slate-800 text-slate-500"
                      )}
                    >
                      {m.status === "active"
                        ? "Active"
                        : m.status === "next"
                          ? "Up Next"
                          : "Planned"}
                    </span>
                  </div>
                  <p className="mt-2.5 text-sm font-semibold text-slate-100">
                    {m.title}
                  </p>
                  <p className="mt-0.5 text-xs text-slate-400">{m.desc}</p>
                </div>
              ))}
            </div>
          </section>
        </div>
      </main>
    </div>
  );
}
