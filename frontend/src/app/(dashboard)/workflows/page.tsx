"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import Link from "next/link";
import {
  AlertCircle,
  ArrowRight,
  CheckCircle2,
  GitBranch,
  Loader2,
  Play,
  Plus,
  ShieldAlert,
  Trash2,
  XCircle,
} from "lucide-react";
import { useAuth } from "@/components/providers/AuthProvider";
import { ApiError, workflowsApi } from "@/lib/api";
import { cn, formatTime } from "@/lib/utils";
import type {
  ApprovalRequest,
  Workflow,
  WorkflowDetail,
  WorkflowRun,
  WorkflowTemplateInfo,
} from "@/types/workflows";

export default function WorkflowsPage() {
  const { activeOrg, activeWorkspace, workspaces, setActiveWorkspaceId } = useAuth();

  const [templates, setTemplates] = useState<WorkflowTemplateInfo[]>([]);
  const [workflows, setWorkflows] = useState<Workflow[]>([]);
  const [selectedDetail, setSelectedDetail] = useState<WorkflowDetail | null>(null);
  const [activeRun, setActiveRun] = useState<WorkflowRun | null>(null);
  const [approvals, setApprovals] = useState<ApprovalRequest[]>([]);

  const [topic, setTopic] = useState("");
  const [running, setRunning] = useState(false);
  const [notice, setNotice] = useState<{ type: "ok" | "err"; text: string } | null>(null);

  const canEdit =
    activeOrg?.role === "org_admin" ||
    activeOrg?.role === "analyst" ||
    activeWorkspace?.role === "org_admin" ||
    activeWorkspace?.role === "analyst";

  useEffect(() => {
    (async () => {
      try {
        setTemplates(await workflowsApi.listTemplates());
      } catch {
        // ignore
      }
    })();
  }, []);

  const loadData = useCallback(async () => {
    if (!activeWorkspace) {
      setWorkflows([]);
      setSelectedDetail(null);
      setApprovals([]);
      return;
    }
    try {
      const [wfList, approvalList] = await Promise.all([
        workflowsApi.list(activeWorkspace.id),
        workflowsApi.listApprovals(activeWorkspace.id),
      ]);
      setWorkflows(wfList);
      setApprovals(approvalList);
      if (wfList.length > 0) {
        const detail = await workflowsApi.get(
          selectedDetail && wfList.some((w) => w.id === selectedDetail.id)
            ? selectedDetail.id
            : wfList[0].id
        );
        setSelectedDetail(detail);
        setActiveRun(detail.runs[0] || null);
      } else {
        setSelectedDetail(null);
        setActiveRun(null);
      }
    } catch (err) {
      setNotice({
        type: "err",
        text: err instanceof ApiError ? err.message : "Failed to load workflows.",
      });
    }
  }, [activeWorkspace, selectedDetail?.id]);

  useEffect(() => {
    void loadData();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeWorkspace?.id]);

  const handleInstantiate = async (templateId: string) => {
    if (!activeWorkspace) return;
    setNotice(null);
    try {
      const created = await workflowsApi.createFromTemplate(activeWorkspace.id, templateId);
      setWorkflows((prev) => [created, ...prev]);
      setSelectedDetail(created);
      setActiveRun(null);
      setNotice({ type: "ok", text: `Created workflow "${created.name}".` });
    } catch (err) {
      setNotice({
        type: "err",
        text: err instanceof ApiError ? err.message : "Could not create workflow.",
      });
    }
  };

  const handleSelect = async (id: string) => {
    try {
      const detail = await workflowsApi.get(id);
      setSelectedDetail(detail);
      setActiveRun(detail.runs[0] || null);
    } catch (err) {
      setNotice({
        type: "err",
        text: err instanceof ApiError ? err.message : "Failed to load workflow.",
      });
    }
  };

  const handleDelete = async (id: string) => {
    try {
      await workflowsApi.delete(id);
      setWorkflows((prev) => prev.filter((w) => w.id !== id));
      if (selectedDetail?.id === id) {
        setSelectedDetail(null);
        setActiveRun(null);
      }
      setNotice({ type: "ok", text: "Workflow deleted." });
    } catch (err) {
      setNotice({
        type: "err",
        text: err instanceof ApiError ? err.message : "Delete failed.",
      });
    }
  };

  const handleRun = async (e: FormEvent) => {
    e.preventDefault();
    if (!selectedDetail || !topic.trim() || !activeWorkspace) return;
    setRunning(true);
    setNotice(null);
    try {
      const run = await workflowsApi.startRun(selectedDetail.id, topic.trim());
      setActiveRun(run);
      setTopic("");
      await loadData();
      setNotice(
        run.status === "failed"
          ? {
              type: "err",
              text: run.error_message || "Workflow execution failed.",
            }
          : {
              type: "ok",
              text:
                run.status === "awaiting_approval"
                  ? "Workflow paused in Approval Queue."
                  : `Workflow finished (${run.status}).`,
            }
      );
    } catch (err) {
      setNotice({
        type: "err",
        text: err instanceof ApiError ? err.message : "Workflow execution failed.",
      });
    } finally {
      setRunning(false);
    }
  };

  const handleDecide = async (approvalId: string, approved: boolean) => {
    setRunning(true);
    setNotice(null);
    try {
      await workflowsApi.decideApproval(approvalId, approved);
      await loadData();
      setNotice({
        type: "ok",
        text: approved ? "Approved — workflow resumed." : "Rejected — workflow stopped.",
      });
    } catch (err) {
      setNotice({
        type: "err",
        text: err instanceof ApiError ? err.message : "Decision failed.",
      });
    } finally {
      setRunning(false);
    }
  };

  if (!activeOrg || !activeWorkspace) {
    return (
      <div className="flex min-h-[80vh] flex-col items-center justify-center px-6 text-center">
        <GitBranch className="h-9 w-9 text-accent" />
        <h1 className="mt-4 text-xl font-semibold text-white">
          Select or Create a Workspace
        </h1>
        <p className="mt-1.5 max-w-md text-sm text-slate-400">
          Workflows, runs, and approval queues are isolated per workspace.
        </p>
        <Link
          href="/settings"
          className="mt-6 rounded-xl bg-accent px-4 py-2.5 text-sm font-medium text-white hover:bg-blue-500"
        >
          Go to Settings
        </Link>
      </div>
    );
  }

  const pendingApprovals = approvals.filter((a) => a.status === "pending");

  return (
    <>
      <header className="sticky top-0 z-10 border-b border-borderSubtle bg-canvas/85 px-6 py-4 backdrop-blur-md lg:px-10">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2.5">
              <h1 className="text-xl font-semibold tracking-tight text-slate-100">
                Workflow Automation
              </h1>
              <span className="rounded-full bg-blue-500/10 px-2.5 py-0.5 text-xs font-medium text-blue-300 ring-1 ring-blue-500/25">
                Phase 7
              </span>
            </div>
            <p className="mt-0.5 text-xs text-slate-400">
              Multi-step DAG pipelines · Conditional branching · Approval queue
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
              {notice.type === "ok" ? (
                <CheckCircle2 className="h-4 w-4" />
              ) : (
                <AlertCircle className="h-4 w-4" />
              )}
              {notice.text}
            </span>
            <button onClick={() => setNotice(null)} className="text-slate-400 hover:text-white">
              Dismiss
            </button>
          </div>
        ) : null}

        {/* Approval Queue */}
        {pendingApprovals.length > 0 ? (
          <section className="rounded-2xl border border-amber-500/35 bg-amber-500/10 p-5 space-y-3">
            <div className="flex items-center gap-2 text-sm font-semibold text-amber-200">
              <ShieldAlert className="h-4 w-4" />
              Pending Approval Queue ({pendingApprovals.length})
            </div>
            <div className="space-y-2.5">
              {pendingApprovals.map((a) => (
                <div
                  key={a.id}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-500/25 bg-canvas/70 p-3.5 text-xs"
                >
                  <div className="min-w-0 flex-1">
                    <p className="font-semibold text-slate-100">{a.title}</p>
                    <p className="mt-0.5 line-clamp-2 text-slate-400">{a.summary}</p>
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      disabled={!canEdit || running}
                      onClick={() => void handleDecide(a.id, true)}
                      className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-3 py-1.5 font-medium text-white hover:bg-emerald-500 disabled:opacity-50"
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      Approve
                    </button>
                    <button
                      disabled={!canEdit || running}
                      onClick={() => void handleDecide(a.id, false)}
                      className="inline-flex items-center gap-1 rounded-lg border border-rose-500/40 bg-rose-500/15 px-3 py-1.5 font-medium text-rose-200 hover:bg-rose-500/25 disabled:opacity-50"
                    >
                      <XCircle className="h-3.5 w-3.5" />
                      Reject
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </section>
        ) : null}

        {/* Templates */}
        <section className="grid gap-4 md:grid-cols-2">
          {templates.map((tpl) => (
            <div
              key={tpl.id}
              className="flex flex-col justify-between rounded-2xl border border-borderSubtle bg-surface p-5"
            >
              <div>
                <p className="text-sm font-semibold text-white">{tpl.name}</p>
                <p className="mt-1 text-xs text-slate-400">{tpl.description}</p>
                <div className="mt-3 flex flex-wrap items-center gap-1.5">
                  {tpl.nodes.map((n, i) => (
                    <span key={n.node_key} className="inline-flex items-center gap-1">
                      <span className="rounded bg-canvas px-2 py-0.5 font-mono text-[10px] text-blue-300 ring-1 ring-borderSubtle">
                        {n.label}
                      </span>
                      {i < tpl.nodes.length - 1 ? (
                        <ArrowRight className="h-3 w-3 text-slate-600" />
                      ) : null}
                    </span>
                  ))}
                </div>
              </div>
              {canEdit ? (
                <button
                  onClick={() => void handleInstantiate(tpl.id)}
                  className="mt-4 inline-flex w-fit items-center gap-1.5 rounded-xl bg-accent/15 px-3.5 py-2 text-xs font-medium text-blue-200 ring-1 ring-accent/30 hover:bg-accent/25"
                >
                  <Plus className="h-3.5 w-3.5" />
                  Add to Workspace
                </button>
              ) : null}
            </div>
          ))}
        </section>

        {/* Workspace Workflows & Run Inspector */}
        <div className="grid gap-6 lg:grid-cols-4">
          <aside className="rounded-2xl border border-borderSubtle bg-surface p-4 space-y-2 lg:col-span-1">
            <h2 className="px-1 text-xs font-semibold uppercase tracking-wider text-slate-400">
              Workflows ({workflows.length})
            </h2>
            {workflows.length === 0 ? (
              <p className="py-6 text-center text-xs text-slate-500">
                Add a template above to get started.
              </p>
            ) : (
              workflows.map((wf) => (
                <div
                  key={wf.id}
                  onClick={() => void handleSelect(wf.id)}
                  className={cn(
                    "group flex cursor-pointer items-center justify-between gap-2 rounded-xl border p-3 text-xs",
                    selectedDetail?.id === wf.id
                      ? "border-accent/40 bg-accent/15 text-blue-200"
                      : "border-borderSubtle bg-canvas/50 text-slate-300 hover:border-slate-700"
                  )}
                >
                  <span className="truncate font-medium">{wf.name}</span>
                  {canEdit ? (
                    <button
                      onClick={(e) => {
                        e.stopPropagation();
                        void handleDelete(wf.id);
                      }}
                      className="hidden rounded p-1 text-slate-500 hover:text-rose-300 group-hover:block"
                    >
                      <Trash2 className="h-3 w-3" />
                    </button>
                  ) : null}
                </div>
              ))
            )}
          </aside>

          <div className="lg:col-span-3 space-y-6">
            {selectedDetail ? (
              <div className="rounded-2xl border border-borderSubtle bg-surface p-6 space-y-5">
                <div>
                  <h2 className="text-lg font-semibold text-white">{selectedDetail.name}</h2>
                  <p className="mt-0.5 text-xs text-slate-400">{selectedDetail.description}</p>
                </div>

                {/* Flow Pipeline View */}
                <div className="flex flex-wrap items-center gap-2 rounded-xl border border-borderSubtle bg-canvas/60 p-4">
                  {selectedDetail.nodes.map((n, idx) => (
                    <span key={n.node_key} className="inline-flex items-center gap-2">
                      <span
                        className={cn(
                          "rounded-lg border px-2.5 py-1.5 font-mono text-[11px]",
                          n.node_type === "approval"
                            ? "border-amber-500/40 bg-amber-500/10 text-amber-300"
                            : n.node_type === "condition"
                              ? "border-purple-500/40 bg-purple-500/10 text-purple-300"
                              : "border-borderSubtle bg-surface text-slate-200"
                        )}
                      >
                        {n.label}
                      </span>
                      {idx < selectedDetail.nodes.length - 1 ? (
                        <ArrowRight className="h-3.5 w-3.5 text-slate-600" />
                      ) : null}
                    </span>
                  ))}
                </div>

                <form onSubmit={handleRun} className="flex gap-2.5">
                  <input
                    required
                    disabled={!canEdit}
                    value={topic}
                    onChange={(e) => setTopic(e.target.value)}
                    placeholder="Enter workflow topic (e.g. Q4 Refund Policy Audit)..."
                    className="flex-1 rounded-xl border border-borderSubtle bg-canvas px-4 py-2.5 text-sm text-slate-100 outline-none focus:border-accent disabled:opacity-50"
                  />
                  <button
                    type="submit"
                    disabled={!canEdit || running || !topic.trim()}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-accent px-4 py-2.5 text-xs font-medium text-white hover:bg-blue-500 disabled:opacity-50"
                  >
                    {running ? <Loader2 className="h-4 w-4 animate-spin" /> : <Play className="h-4 w-4" />}
                    Execute
                  </button>
                </form>

                {activeRun ? (
                  <div className="space-y-3 border-t border-borderSubtle pt-4">
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-semibold text-slate-200">
                        Latest Run · {formatTime(activeRun.created_at)}
                      </span>
                      <span
                        className={cn(
                          "rounded-full px-2.5 py-0.5 text-[11px] font-medium",
                          activeRun.status === "completed" && "bg-emerald-500/15 text-emerald-300",
                          activeRun.status === "awaiting_approval" && "bg-amber-500/15 text-amber-300",
                          (activeRun.status === "rejected" || activeRun.status === "failed") &&
                            "bg-rose-500/15 text-rose-300"
                        )}
                      >
                        {activeRun.status}
                      </span>
                    </div>
                    <div className="space-y-2">
                      {activeRun.steps.map((s) => (
                        <div
                          key={s.id}
                          className="flex items-center justify-between rounded-lg border border-borderSubtle bg-canvas/50 px-3 py-2 text-xs"
                        >
                          <span>
                            <span className="font-medium text-slate-100">{s.label}</span>
                            <span className="ml-2 font-mono text-[10px] text-slate-500">
                              {s.node_type}
                            </span>
                          </span>
                          <span className="font-mono text-[10px] text-slate-400">
                            {s.status} · {s.latency_ms} ms
                          </span>
                        </div>
                      ))}
                    </div>
                    {activeRun.final_output ? (
                      <div className="rounded-xl border border-accent/30 bg-canvas/70 p-4 text-xs text-slate-100 whitespace-pre-wrap">
                        {activeRun.final_output}
                      </div>
                    ) : null}
                  </div>
                ) : null}
              </div>
            ) : null}
          </div>
        </div>
      </div>
    </>
  );
}
