"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  Building2,
  CheckCircle2,
  Database,
  ExternalLink,
  FolderKanban,
  Layers,
  RefreshCw,
  Server,
  ShieldCheck,
  Sparkles,
  Zap,
} from "lucide-react";
import { useAuth } from "@/components/providers/AuthProvider";
import { API_DOCS_URL, fetchReadiness } from "@/lib/api";
import { cn, formatTime } from "@/lib/utils";
import type { ReadinessResponse } from "@/types/health";

const milestones = [
  { num: "01", title: "Foundation", desc: "FastAPI, Next.js, PostgreSQL, Redis", status: "done" },
  { num: "02", title: "Authentication", desc: "JWT, Argon2, RBAC, workspaces", status: "active" },
  { num: "03", title: "AI Chat", desc: "LLM gateway, history, streaming", status: "next" },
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
  const {
    user,
    organizations,
    activeOrg,
    workspaces,
    activeWorkspace,
    setActiveOrgId,
    setActiveWorkspaceId,
  } = useAuth();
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
    void loadHealth();
  }, [loadHealth]);

  const backendHealthy = readiness ? true : fetchError ? false : null;
  const pgHealthy = readiness ? readiness.database.connected : fetchError ? false : null;
  const vectorHealthy = readiness
    ? readiness.database.pgvector_enabled
    : fetchError
      ? false
      : null;
  const redisHealthy = readiness ? readiness.redis.connected : fetchError ? false : null;

  return (
    <>
      <header className="sticky top-0 z-10 border-b border-borderSubtle bg-canvas/85 px-6 py-4 backdrop-blur-md lg:px-10">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2.5">
              <h1 className="text-xl font-semibold tracking-tight text-slate-100">
                Enterprise Workspace
              </h1>
              <span className="rounded-full bg-blue-500/10 px-2.5 py-0.5 text-xs font-medium text-blue-300 ring-1 ring-blue-500/25">
                Phase 2
              </span>
            </div>
            <p className="mt-0.5 text-xs text-slate-400">
              Signed in as {user?.full_name} ({user?.email})
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            {organizations.length > 0 ? (
              <select
                value={activeOrg?.id || ""}
                onChange={(e) => setActiveOrgId(e.target.value)}
                className="rounded-lg border border-borderSubtle bg-surface px-3 py-2 text-xs text-slate-200 outline-none focus:border-accent"
              >
                {organizations.map((org) => (
                  <option key={org.id} value={org.id}>
                    {org.name} ({org.role})
                  </option>
                ))}
              </select>
            ) : null}
            {workspaces.length > 0 ? (
              <select
                value={activeWorkspace?.id || ""}
                onChange={(e) => setActiveWorkspaceId(e.target.value)}
                className="rounded-lg border border-borderSubtle bg-surface px-3 py-2 text-xs text-slate-200 outline-none focus:border-accent"
              >
                {workspaces.map((ws) => (
                  <option key={ws.id} value={ws.id}>
                    {ws.name}
                  </option>
                ))}
              </select>
            ) : null}
            <a
              href={API_DOCS_URL}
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
              Refresh
            </button>
          </div>
        </div>
      </header>

      <div className="mx-auto max-w-6xl space-y-8 px-6 py-8 lg:px-10">
        {/* Tenant Context Banner */}
        <section className="rounded-2xl border border-borderSubtle bg-gradient-to-br from-surface via-surface to-blue-950/25 p-6">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <p className="inline-flex items-center gap-1.5 text-xs font-medium text-blue-300">
                <ShieldCheck className="h-3.5 w-3.5" />
                Authenticated &amp; Tenant-Scoped Session
              </p>
              <h2 className="mt-2 text-2xl font-semibold tracking-tight text-white">
                {activeOrg
                  ? `${activeOrg.name}${activeWorkspace ? ` · ${activeWorkspace.name}` : ""}`
                  : "Welcome to OmniMind AI"}
              </h2>
              <p className="mt-1.5 max-w-2xl text-sm text-slate-400">
                {activeOrg
                  ? `Active role: ${activeOrg.role}. Manage workspaces, team members, API keys, and audit logs from Settings.`
                  : "Create your first organization and workspace in Settings to unlock multi-tenant RAG, agents, and RBAC."}
              </p>
            </div>

            <div className="flex items-center gap-3">
              <Link
                href="/settings"
                className="inline-flex items-center gap-2 rounded-xl border border-accent/35 bg-accent/15 px-4 py-2.5 text-xs font-medium text-blue-200 transition-colors hover:bg-accent/25"
              >
                <Building2 className="h-4 w-4" />
                {activeOrg ? "Manage Org & RBAC" : "Create Organization"}
              </Link>
              <div className="hidden sm:flex gap-5 rounded-xl border border-borderSubtle bg-canvas/70 px-4 py-2.5 font-mono text-xs">
                <div>
                  <p className="text-slate-500">LATENCY</p>
                  <p className="mt-0.5 text-sm font-semibold text-slate-100">
                    {latencyMs !== null ? `${latencyMs} ms` : "—"}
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
          </div>

          <div className="mt-5 grid gap-3 sm:grid-cols-3">
            <div className="flex items-center gap-3 rounded-xl border border-borderSubtle bg-canvas/50 px-4 py-3">
              <Building2 className="h-4 w-4 text-blue-400" />
              <div>
                <p className="text-[11px] text-slate-400">Organizations</p>
                <p className="font-mono text-sm font-semibold text-white">
                  {organizations.length}
                </p>
              </div>
            </div>
            <div className="flex items-center gap-3 rounded-xl border border-borderSubtle bg-canvas/50 px-4 py-3">
              <FolderKanban className="h-4 w-4 text-emerald-400" />
              <div>
                <p className="text-[11px] text-slate-400">Workspaces in Org</p>
                <p className="font-mono text-sm font-semibold text-white">
                  {workspaces.length}
                </p>
              </div>
            </div>
            <div className="flex items-center gap-3 rounded-xl border border-borderSubtle bg-canvas/50 px-4 py-3">
              <Sparkles className="h-4 w-4 text-amber-400" />
              <div>
                <p className="text-[11px] text-slate-400">Current Role</p>
                <p className="font-mono text-sm font-semibold text-white">
                  {activeOrg?.role || (user?.is_super_admin ? "super_admin" : "none")}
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
              detail={readiness ? `Env: ${readiness.environment} · :8000` : "Proxy /api/v1"}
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

        {/* Roadmap */}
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
                  m.status === "done"
                    ? "border-emerald-500/30 bg-emerald-500/5"
                    : m.status === "active"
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
                      m.status === "done"
                        ? "text-emerald-300"
                        : m.status === "active"
                          ? "text-blue-300"
                          : "text-slate-400"
                    )}
                  >
                    {m.num}
                  </span>
                  <span
                    className={cn(
                      "rounded-full px-2 py-0.5 text-[10px] font-medium uppercase tracking-wider",
                      m.status === "done"
                        ? "bg-emerald-500/15 text-emerald-300"
                        : m.status === "active"
                          ? "bg-blue-500/20 text-blue-300"
                          : m.status === "next"
                            ? "bg-amber-500/15 text-amber-300"
                            : "bg-slate-800 text-slate-500"
                    )}
                  >
                    {m.status === "done"
                      ? "Done"
                      : m.status === "active"
                        ? "Active"
                        : m.status === "next"
                          ? "Up Next"
                          : "Planned"}
                  </span>
                </div>
                <p className="mt-2.5 text-sm font-semibold text-slate-100">{m.title}</p>
                <p className="mt-0.5 text-xs text-slate-400">{m.desc}</p>
              </div>
            ))}
          </div>
        </section>
      </div>
    </>
  );
}
