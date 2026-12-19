"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Activity, RefreshCw } from "lucide-react";
import { useAuth } from "@/components/providers/AuthProvider";
import { apiFetch } from "@/lib/api";
import { cn, formatTime } from "@/lib/utils";

interface MonitoringUsage {
  total_requests: number;
  success_count: number;
  error_count: number;
  error_rate: number;
  total_tokens: number;
  avg_latency_ms: number;
  by_provider: Array<{ provider: string; requests: number; tokens: number; avg_latency_ms: number }>;
  recent_logs: Array<{
    id: string;
    provider: string;
    model: string;
    total_tokens: number;
    latency_ms: number;
    status: string;
    error_message: string | null;
    created_at: string;
  }>;
  resource_counts: Record<string, number>;
}

export default function MonitoringPage() {
  const { activeOrg, activeWorkspace, workspaces, setActiveWorkspaceId } = useAuth();
  const [usage, setUsage] = useState<MonitoringUsage | null>(null);
  const [loading, setLoading] = useState(false);

  const load = useCallback(async () => {
    if (!activeWorkspace) return;
    setLoading(true);
    try {
      setUsage(
        await apiFetch<MonitoringUsage>(
          `/api/v1/monitoring/usage?workspace_id=${encodeURIComponent(activeWorkspace.id)}`
        )
      );
    } finally {
      setLoading(false);
    }
  }, [activeWorkspace]);

  useEffect(() => {
    void load();
  }, [load]);

  if (!activeOrg || !activeWorkspace) {
    return (
      <div className="flex min-h-[80vh] flex-col items-center justify-center px-6 text-center">
        <Activity className="h-9 w-9 text-accent" />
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
              <h1 className="text-xl font-semibold tracking-tight text-slate-100">Monitoring &amp; Telemetry</h1>
              <span className="rounded-full bg-emerald-500/15 px-2.5 py-0.5 text-xs font-medium text-emerald-300 ring-1 ring-emerald-500/25">
                Live
              </span>
            </div>
            <p className="mt-0.5 text-xs text-slate-400">
              Usage, tokens, latency, errors, and platform resource counts
            </p>
          </div>
          <div className="flex items-center gap-2.5">
            <select value={activeWorkspace.id} onChange={(e) => setActiveWorkspaceId(e.target.value)}
              className="rounded-lg border border-borderSubtle bg-surface px-3 py-2 text-xs text-slate-200">
              {workspaces.map((ws) => <option key={ws.id} value={ws.id}>{ws.name}</option>)}
            </select>
            <button onClick={() => void load()}
              className="inline-flex items-center gap-1.5 rounded-lg bg-accent px-3 py-2 text-xs font-medium text-white hover:bg-blue-500">
              <RefreshCw className={cn("h-3.5 w-3.5", loading && "animate-spin")} />
              Refresh
            </button>
          </div>
        </div>
      </header>

      <div className="mx-auto max-w-6xl space-y-6 px-6 py-8 lg:px-10">
        {usage ? (
          <>
            <div className="grid gap-4 sm:grid-cols-4">
              {[
                { label: "Total Requests", value: usage.total_requests },
                { label: "Total Tokens", value: usage.total_tokens },
                { label: "Avg Latency", value: `${usage.avg_latency_ms} ms` },
                { label: "Error Rate", value: `${(usage.error_rate * 100).toFixed(1)}%` },
              ].map((kpi) => (
                <div key={kpi.label} className="rounded-2xl border border-borderSubtle bg-surface p-5">
                  <p className="text-xs text-slate-400">{kpi.label}</p>
                  <p className="mt-1 font-mono text-2xl font-semibold text-white">{kpi.value}</p>
                </div>
              ))}
            </div>

            <div className="rounded-2xl border border-borderSubtle bg-surface p-5 space-y-3">
              <h2 className="text-sm font-semibold text-white">Workspace Asset Counts</h2>
              <div className="grid gap-3 sm:grid-cols-4 lg:grid-cols-7">
                {Object.entries(usage.resource_counts).map(([k, v]) => (
                  <div key={k} className="rounded-xl bg-canvas p-3 text-center">
                    <p className="font-mono text-lg font-semibold text-blue-300">{v}</p>
                    <p className="text-[10px] uppercase tracking-wider text-slate-400">{k}</p>
                  </div>
                ))}
              </div>
            </div>

            <div className="rounded-2xl border border-borderSubtle bg-surface p-5 space-y-3">
              <h2 className="text-sm font-semibold text-white">Recent LLM Usage Logs</h2>
              {usage.recent_logs.length === 0 ? (
                <p className="text-xs text-slate-500">No LLM calls logged in this workspace yet.</p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left font-mono text-[11px]">
                    <thead>
                      <tr className="border-b border-borderSubtle text-slate-400">
                        <th className="py-2 pr-3">Provider / Model</th>
                        <th className="py-2 pr-3">Tokens</th>
                        <th className="py-2 pr-3">Latency</th>
                        <th className="py-2 pr-3">Status</th>
                        <th className="py-2">Time</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-borderSubtle/60">
                      {usage.recent_logs.map((l) => (
                        <tr key={l.id}>
                          <td className="py-2 pr-3 text-slate-200">{l.provider} · {l.model}</td>
                          <td className="py-2 pr-3 text-slate-300">{l.total_tokens}</td>
                          <td className="py-2 pr-3 text-slate-300">{l.latency_ms} ms</td>
                          <td className={cn("py-2 pr-3", l.status === "success" ? "text-emerald-300" : "text-rose-300")}>{l.status}</td>
                          <td className="py-2 text-slate-500">{formatTime(l.created_at)}</td>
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
    </>
  );
}
