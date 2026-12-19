"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import Link from "next/link";
import {
  AlertCircle,
  Bot,
  CheckCircle2,
  Loader2,
  Play,
  Plus,
  ShieldAlert,
  Trash2,
  Wrench,
  XCircle,
} from "lucide-react";
import { useAuth } from "@/components/providers/AuthProvider";
import { agentsApi, ApiError, modelsApi } from "@/lib/api";
import { cn, formatTime } from "@/lib/utils";
import type { Agent, AgentDetail, AgentRun, ToolInfo } from "@/types/agents";
import type { ProviderStatus } from "@/types/chat";

export default function AgentsPage() {
  const { activeOrg, activeWorkspace, workspaces, setActiveWorkspaceId } = useAuth();

  const [tools, setTools] = useState<ToolInfo[]>([]);
  const [providers, setProviders] = useState<ProviderStatus[]>([]);
  const [agents, setAgents] = useState<Agent[]>([]);
  const [selectedDetail, setSelectedDetail] = useState<AgentDetail | null>(null);
  const [activeRun, setActiveRun] = useState<AgentRun | null>(null);

  const [showCreate, setShowCreate] = useState(false);
  const [name, setName] = useState("");
  const [roleType, setRoleType] = useState("research");
  const [instructions, setInstructions] = useState(
    "You are an enterprise research agent. Use only approved workspace tools and summarize clearly."
  );
  const [selectedTools, setSelectedTools] = useState<string[]>([
    "list_documents",
    "search_knowledge",
    "calculate",
    "summarize_context",
    "draft_report",
  ]);
  const [maxSteps, setMaxSteps] = useState(6);
  const [requireApproval, setRequireApproval] = useState(true);
  const [provider, setProvider] = useState("simulator");
  const [model, setModel] = useState("omnimind-sim-v1");

  const [taskInput, setTaskInput] = useState("");
  const [approvalNote, setApprovalNote] = useState("");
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
        const [toolList, provList] = await Promise.all([
          agentsApi.listTools(),
          modelsApi.listProviders(),
        ]);
        setTools(toolList);
        setProviders(provList);
        const first = provList.find((p) => p.available && p.models.length > 0);
        if (first) {
          setProvider(first.id);
          setModel(first.models[0].id);
        }
      } catch {
        // ignore initial load error
      }
    })();
  }, []);

  const loadAgents = useCallback(async () => {
    if (!activeWorkspace) {
      setAgents([]);
      setSelectedDetail(null);
      return;
    }
    try {
      const list = await agentsApi.list(activeWorkspace.id);
      setAgents(list);
      if (list.length > 0) {
        const detail = await agentsApi.get(list[0].id);
        setSelectedDetail(detail);
        setActiveRun(detail.runs[0] || null);
      } else {
        setSelectedDetail(null);
        setActiveRun(null);
      }
    } catch (err) {
      setNotice({
        type: "err",
        text: err instanceof ApiError ? err.message : "Failed to load agents.",
      });
    }
  }, [activeWorkspace]);

  useEffect(() => {
    void loadAgents();
  }, [loadAgents]);

  const toggleTool = (id: string) => {
    setSelectedTools((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
    );
  };

  const handleSelectAgent = async (agentId: string) => {
    try {
      const detail = await agentsApi.get(agentId);
      setSelectedDetail(detail);
      setActiveRun(detail.runs[0] || null);
      setShowCreate(false);
    } catch (err) {
      setNotice({
        type: "err",
        text: err instanceof ApiError ? err.message : "Could not load agent.",
      });
    }
  };

  const handleCreateAgent = async (e: FormEvent) => {
    e.preventDefault();
    if (!activeWorkspace) return;
    setNotice(null);
    try {
      const created = await agentsApi.create({
        workspace_id: activeWorkspace.id,
        name,
        role_type: roleType,
        system_instructions: instructions,
        provider,
        model,
        allowed_tools: selectedTools,
        max_steps: maxSteps,
        require_approval: requireApproval,
      });
      setName("");
      setShowCreate(false);
      setAgents((prev) => [created, ...prev]);
      const detail = await agentsApi.get(created.id);
      setSelectedDetail(detail);
      setActiveRun(null);
      setNotice({ type: "ok", text: `Created agent "${created.name}".` });
    } catch (err) {
      setNotice({
        type: "err",
        text: err instanceof ApiError ? err.message : "Could not create agent.",
      });
    }
  };

  const handleDelete = async (agentId: string) => {
    try {
      await agentsApi.delete(agentId);
      setAgents((prev) => prev.filter((a) => a.id !== agentId));
      if (selectedDetail?.id === agentId) {
        setSelectedDetail(null);
        setActiveRun(null);
      }
      setNotice({ type: "ok", text: "Agent deleted." });
    } catch (err) {
      setNotice({
        type: "err",
        text: err instanceof ApiError ? err.message : "Could not delete agent.",
      });
    }
  };

  const handleRunTask = async (e: FormEvent) => {
    e.preventDefault();
    if (!selectedDetail || !taskInput.trim()) return;
    setRunning(true);
    setNotice(null);
    try {
      const run = await agentsApi.startRun(selectedDetail.id, taskInput.trim());
      setActiveRun(run);
      setSelectedDetail(await agentsApi.get(selectedDetail.id));
      if (run.status === "awaiting_approval") {
        setNotice({
          type: "ok",
          text: `Paused for human approval before "${run.pending_action?.tool_name}".`,
        });
      }
    } catch (err) {
      setNotice({
        type: "err",
        text: err instanceof ApiError ? err.message : "Agent execution failed.",
      });
    } finally {
      setRunning(false);
    }
  };

  const handleApproval = async (approved: boolean) => {
    if (!activeRun || !selectedDetail) return;
    setRunning(true);
    setNotice(null);
    try {
      const updated = await agentsApi.decideApproval(
        activeRun.id,
        approved,
        approvalNote || undefined
      );
      setActiveRun(updated);
      setApprovalNote("");
      setSelectedDetail(await agentsApi.get(selectedDetail.id));
      setNotice({
        type: "ok",
        text: approved ? "Action approved and completed." : "Action rejected.",
      });
    } catch (err) {
      setNotice({
        type: "err",
        text: err instanceof ApiError ? err.message : "Approval decision failed.",
      });
    } finally {
      setRunning(false);
    }
  };

  if (!activeOrg || !activeWorkspace) {
    return (
      <div className="flex min-h-[80vh] flex-col items-center justify-center px-6 text-center">
        <Bot className="h-9 w-9 text-accent" />
        <h1 className="mt-4 text-xl font-semibold text-white">
          Select or Create a Workspace
        </h1>
        <p className="mt-1.5 max-w-md text-sm text-slate-400">
          AI agents, tool allowlists, and approval logs are scoped per workspace.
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

  return (
    <>
      <header className="sticky top-0 z-10 border-b border-borderSubtle bg-canvas/85 px-6 py-4 backdrop-blur-md lg:px-10">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2.5">
              <h1 className="text-xl font-semibold tracking-tight text-slate-100">
                AI Agent Studio
              </h1>
              <span className="rounded-full bg-blue-500/10 px-2.5 py-0.5 text-xs font-medium text-blue-300 ring-1 ring-blue-500/25">
                Phase 6
              </span>
            </div>
            <p className="mt-0.5 text-xs text-slate-400">
              Allowlisted safe tools · Step guardrails · Human-in-the-loop approvals
            </p>
          </div>
          <div className="flex items-center gap-2.5">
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
            {canEdit ? (
              <button
                onClick={() => setShowCreate(true)}
                className="inline-flex items-center gap-1.5 rounded-lg bg-accent px-3.5 py-2 text-xs font-medium text-white hover:bg-blue-500"
              >
                <Plus className="h-3.5 w-3.5" />
                New Agent
              </button>
            ) : null}
          </div>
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

        <div className="grid gap-6 lg:grid-cols-4">
          {/* Agent Sidebar */}
          <aside className="rounded-2xl border border-borderSubtle bg-surface p-4 space-y-2 lg:col-span-1">
            <h2 className="px-1 text-xs font-semibold uppercase tracking-wider text-slate-400">
              Agents ({agents.length})
            </h2>
            {agents.length === 0 ? (
              <p className="py-6 text-center text-xs text-slate-500">
                No agents created yet.
              </p>
            ) : (
              <div className="space-y-1.5">
                {agents.map((a) => (
                  <div
                    key={a.id}
                    onClick={() => void handleSelectAgent(a.id)}
                    className={cn(
                      "group cursor-pointer rounded-xl border p-3 text-xs transition-colors",
                      selectedDetail?.id === a.id && !showCreate
                        ? "border-accent/40 bg-accent/15 text-blue-200"
                        : "border-borderSubtle bg-canvas/50 text-slate-300 hover:border-slate-700"
                    )}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="truncate font-medium">{a.name}</span>
                      {canEdit ? (
                        <button
                          onClick={(e) => {
                            e.stopPropagation();
                            void handleDelete(a.id);
                          }}
                          className="hidden rounded p-1 text-slate-500 hover:text-rose-300 group-hover:block"
                        >
                          <Trash2 className="h-3 w-3" />
                        </button>
                      ) : null}
                    </div>
                    <p className="mt-1 font-mono text-[10px] text-slate-400">
                      {a.role_type} · {a.allowed_tools.length} tools
                    </p>
                  </div>
                ))}
              </div>
            )}
          </aside>

          {/* Main Area */}
          <div className="lg:col-span-3 space-y-6">
            {showCreate ? (
              <form
                onSubmit={handleCreateAgent}
                className="rounded-2xl border border-borderSubtle bg-surface p-6 space-y-4"
              >
                <div className="flex items-center justify-between">
                  <h2 className="text-base font-semibold text-white">Create AI Agent</h2>
                  <button
                    type="button"
                    onClick={() => setShowCreate(false)}
                    className="text-xs text-slate-400 hover:text-white"
                  >
                    Cancel
                  </button>
                </div>

                <div className="grid gap-3 sm:grid-cols-3">
                  <input
                    required
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder="Agent name (e.g. Research Analyst)"
                    className="sm:col-span-2 rounded-xl border border-borderSubtle bg-canvas px-3 py-2 text-xs text-slate-100 outline-none focus:border-accent"
                  />
                  <select
                    value={roleType}
                    onChange={(e) => setRoleType(e.target.value)}
                    className="rounded-xl border border-borderSubtle bg-canvas px-3 py-2 text-xs text-slate-200"
                  >
                    <option value="research">Research Agent</option>
                    <option value="document">Document Agent</option>
                    <option value="analyst">Data Analyst Agent</option>
                    <option value="report">Report Agent</option>
                    <option value="workflow">Workflow Agent</option>
                  </select>
                </div>

                <textarea
                  rows={3}
                  value={instructions}
                  onChange={(e) => setInstructions(e.target.value)}
                  className="w-full rounded-xl border border-borderSubtle bg-canvas px-3 py-2 text-xs text-slate-100 outline-none focus:border-accent"
                  placeholder="System instructions..."
                />

                <div>
                  <p className="mb-2 flex items-center gap-1.5 text-xs font-medium text-slate-300">
                    <Wrench className="h-3.5 w-3.5 text-accent" />
                    Permitted Tool Allowlist
                  </p>
                  <div className="grid gap-2 sm:grid-cols-2">
                    {tools.map((t) => (
                      <label
                        key={t.id}
                        className="flex cursor-pointer items-start gap-2.5 rounded-xl border border-borderSubtle bg-canvas/60 p-3 text-xs"
                      >
                        <input
                          type="checkbox"
                          checked={selectedTools.includes(t.id)}
                          onChange={() => toggleTool(t.id)}
                          className="mt-0.5 accent-blue-500"
                        />
                        <span>
                          <span className="font-medium text-slate-100">{t.name}</span>
                          {t.sensitive ? (
                            <span className="ml-1.5 rounded bg-amber-500/15 px-1.5 py-0.5 text-[10px] text-amber-300">
                              sensitive
                            </span>
                          ) : null}
                          <span className="block text-[11px] text-slate-400">
                            {t.description}
                          </span>
                        </span>
                      </label>
                    ))}
                  </div>
                </div>

                <div className="grid gap-3 sm:grid-cols-4">
                  <select
                    value={provider}
                    onChange={(e) => {
                      setProvider(e.target.value);
                      const p = providers.find((item) => item.id === e.target.value);
                      if (p?.models[0]) setModel(p.models[0].id);
                    }}
                    className="rounded-xl border border-borderSubtle bg-canvas px-3 py-2 text-xs text-slate-200"
                  >
                    {providers.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.name}
                      </option>
                    ))}
                  </select>
                  <input
                    value={model}
                    onChange={(e) => setModel(e.target.value)}
                    className="rounded-xl border border-borderSubtle bg-canvas px-3 py-2 font-mono text-xs text-blue-300"
                  />
                  <input
                    type="number"
                    min={1}
                    max={10}
                    value={maxSteps}
                    onChange={(e) => setMaxSteps(Number(e.target.value))}
                    className="rounded-xl border border-borderSubtle bg-canvas px-3 py-2 font-mono text-xs text-slate-100"
                    title="Max steps"
                  />
                  <label className="flex items-center gap-2 rounded-xl border border-borderSubtle bg-canvas px-3 py-2 text-xs text-slate-200">
                    <input
                      type="checkbox"
                      checked={requireApproval}
                      onChange={(e) => setRequireApproval(e.target.checked)}
                      className="accent-blue-500"
                    />
                    Human approval
                  </label>
                </div>

                <button
                  type="submit"
                  className="rounded-xl bg-accent px-4 py-2 text-xs font-medium text-white hover:bg-blue-500"
                >
                  Create Agent
                </button>
              </form>
            ) : !selectedDetail ? (
              <div className="rounded-2xl border border-borderSubtle bg-surface p-10 text-center">
                <Bot className="mx-auto h-7 w-7 text-accent" />
                <p className="mt-3 text-sm font-medium text-slate-200">
                  Create an agent with safe allowlisted tools to run multi-step tasks
                </p>
              </div>
            ) : (
              <div className="space-y-6">
                <div className="rounded-2xl border border-borderSubtle bg-surface p-6 space-y-4">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <h2 className="text-lg font-semibold text-white">
                        {selectedDetail.name}
                      </h2>
                      <p className="mt-0.5 font-mono text-[11px] text-slate-400">
                        {selectedDetail.role_type} · max {selectedDetail.max_steps} steps ·{" "}
                        {selectedDetail.require_approval ? "approval required" : "auto-execute"}
                      </p>
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {selectedDetail.allowed_tools.map((t) => (
                        <span
                          key={t}
                          className="rounded-full bg-slate-800 px-2.5 py-0.5 font-mono text-[10px] text-blue-300"
                        >
                          {t}
                        </span>
                      ))}
                    </div>
                  </div>

                  <form onSubmit={handleRunTask} className="flex gap-2.5">
                    <input
                      required
                      disabled={!canEdit}
                      value={taskInput}
                      onChange={(e) => setTaskInput(e.target.value)}
                      placeholder="Try: Draft an executive report for Q4 revenue 500 + 250 using workspace documents"
                      className="flex-1 rounded-xl border border-borderSubtle bg-canvas px-4 py-2.5 text-sm text-slate-100 outline-none focus:border-accent disabled:opacity-50"
                    />
                    <button
                      type="submit"
                      disabled={!canEdit || running || !taskInput.trim()}
                      className="inline-flex items-center gap-1.5 rounded-xl bg-accent px-4 py-2.5 text-xs font-medium text-white hover:bg-blue-500 disabled:opacity-50"
                    >
                      {running ? <Loader2 className="h-4 w-4 animate-spin" /> : <Play className="h-4 w-4" />}
                      Run Agent
                    </button>
                  </form>
                </div>

                {activeRun ? (
                  <div className="rounded-2xl border border-borderSubtle bg-surface p-6 space-y-4">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <p className="text-sm font-semibold text-white">
                          Run Trace
                        </p>
                        <p className="text-xs text-slate-400">{activeRun.task_input}</p>
                      </div>
                      <span
                        className={cn(
                          "rounded-full px-2.5 py-1 text-xs font-medium",
                          activeRun.status === "completed" && "bg-emerald-500/15 text-emerald-300",
                          activeRun.status === "awaiting_approval" && "bg-amber-500/15 text-amber-300",
                          (activeRun.status === "rejected" || activeRun.status === "failed") &&
                            "bg-rose-500/15 text-rose-300"
                        )}
                      >
                        {activeRun.status}
                      </span>
                    </div>

                    {activeRun.status === "awaiting_approval" && activeRun.pending_action ? (
                      <div className="rounded-xl border border-amber-500/35 bg-amber-500/10 p-4 space-y-3">
                        <div className="flex items-start gap-2.5 text-xs text-amber-200">
                          <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" />
                          <div>
                            <p className="font-semibold">
                              Human Approval Required: {activeRun.pending_action.tool_name}
                            </p>
                            <p className="mt-0.5 text-amber-100/80">
                              {activeRun.pending_action.reason}
                            </p>
                          </div>
                        </div>
                        <div className="flex flex-wrap items-center gap-2">
                          <input
                            value={approvalNote}
                            onChange={(e) => setApprovalNote(e.target.value)}
                            placeholder="Optional reviewer note..."
                            className="flex-1 rounded-lg border border-amber-500/30 bg-canvas px-3 py-1.5 text-xs text-slate-100 outline-none"
                          />
                          <button
                            onClick={() => void handleApproval(true)}
                            disabled={running || !canEdit}
                            className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-500 disabled:opacity-50"
                          >
                            <CheckCircle2 className="h-3.5 w-3.5" />
                            Approve
                          </button>
                          <button
                            onClick={() => void handleApproval(false)}
                            disabled={running || !canEdit}
                            className="inline-flex items-center gap-1 rounded-lg border border-rose-500/40 bg-rose-500/15 px-3 py-1.5 text-xs font-medium text-rose-200 hover:bg-rose-500/25 disabled:opacity-50"
                          >
                            <XCircle className="h-3.5 w-3.5" />
                            Reject
                          </button>
                        </div>
                      </div>
                    ) : null}

                    {/* Step Trace */}
                    <div className="space-y-2">
                      {activeRun.execution_logs.map((step, i) => (
                        <div
                          key={i}
                          className="rounded-xl border border-borderSubtle bg-canvas/50 px-3.5 py-2.5 text-xs"
                        >
                          <div className="flex items-center justify-between font-mono text-[10px]">
                            <span className="text-blue-300">
                              {i + 1}. {step.node}
                              {step.tool ? ` · ${step.tool}` : ""}
                            </span>
                            <span className="text-slate-400">
                              {step.status} · {formatTime(step.timestamp)}
                            </span>
                          </div>
                          {step.detail ? (
                            <p className="mt-1 text-slate-300">{step.detail}</p>
                          ) : null}
                          {step.output && typeof step.output.summary === "string" ? (
                            <p className="mt-1 text-slate-300 whitespace-pre-wrap">
                              {step.output.summary}
                            </p>
                          ) : null}
                        </div>
                      ))}
                    </div>

                    {activeRun.final_output ? (
                      <div className="rounded-xl border border-accent/30 bg-canvas/70 p-4 text-xs leading-relaxed text-slate-100 whitespace-pre-wrap">
                        <p className="mb-1.5 font-mono text-[10px] font-semibold uppercase text-blue-300">
                          Final Output ({activeRun.steps_executed} steps · {activeRun.latency_ms} ms)
                        </p>
                        {activeRun.final_output}
                      </div>
                    ) : null}
                  </div>
                ) : null}
              </div>
            )}
          </div>
        </div>
      </div>
    </>
  );
}
