"use client";

import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import Link from "next/link";
import {
  AlertCircle,
  CheckCircle2,
  GitCompare,
  Loader2,
  Play,
  Plus,
  Sparkles,
  Star,
  Trash2,
} from "lucide-react";
import { useAuth } from "@/components/providers/AuthProvider";
import { ApiError, modelsApi, promptsApi } from "@/lib/api";
import { cn, formatTime } from "@/lib/utils";
import type { ProviderStatus } from "@/types/chat";
import type {
  PromptCompareResponse,
  PromptTemplate,
  PromptTemplateDetail,
  PromptTestRun,
} from "@/types/prompts";

function detectVars(text: string): string[] {
  const regex = /\{\{\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*\}\}/g;
  const found: string[] = [];
  let match: RegExpExecArray | null;
  while ((match = regex.exec(text)) !== null) {
    if (!found.includes(match[1])) found.push(match[1]);
  }
  return found;
}

export default function PromptsPage() {
  const { activeOrg, activeWorkspace, workspaces, setActiveWorkspaceId } = useAuth();

  const [templates, setTemplates] = useState<PromptTemplate[]>([]);
  const [selectedDetail, setSelectedDetail] = useState<PromptTemplateDetail | null>(null);
  const [selectedVersionId, setSelectedVersionId] = useState<string | null>(null);
  const [compareVersionBId, setCompareVersionBId] = useState<string | null>(null);

  const [providers, setProviders] = useState<ProviderStatus[]>([]);
  const [notice, setNotice] = useState<{ type: "ok" | "err"; text: string } | null>(null);
  const [mode, setMode] = useState<"playground" | "new" | "version" | "compare">("playground");

  // Create/Version form fields
  const [formName, setFormName] = useState("");
  const [formCategory, setFormCategory] = useState("rag");
  const [formSystem, setFormSystem] = useState(
    "You are an enterprise knowledge assistant. Use only the provided context and cite sources."
  );
  const [formUser, setFormUser] = useState(
    "Question: {{question}}\n\nContext: {{retrieved_context}}"
  );
  const [formProvider, setFormProvider] = useState("simulator");
  const [formModel, setFormModel] = useState("omnimind-sim-v1");
  const [formTemp, setFormTemp] = useState(0.2);
  const [formChangelog, setFormChangelog] = useState("");

  // Test & Compare state
  const [varInputs, setVarInputs] = useState<Record<string, string>>({});
  const [running, setRunning] = useState(false);
  const [latestRun, setLatestRun] = useState<PromptTestRun | null>(null);
  const [compareResult, setCompareResult] = useState<PromptCompareResponse | null>(null);

  const canEdit =
    activeOrg?.role === "org_admin" ||
    activeOrg?.role === "analyst" ||
    activeWorkspace?.role === "org_admin" ||
    activeWorkspace?.role === "analyst";

  const loadTemplates = useCallback(async () => {
    if (!activeWorkspace) {
      setTemplates([]);
      setSelectedDetail(null);
      return;
    }
    try {
      const list = await promptsApi.list(activeWorkspace.id);
      setTemplates(list);
      if (list.length > 0) {
        const targetId =
          selectedDetail && list.some((t) => t.id === selectedDetail.id)
            ? selectedDetail.id
            : list[0].id;
        const detail = await promptsApi.get(targetId);
        setSelectedDetail(detail);
        setSelectedVersionId(detail.versions[0]?.id || null);
        setCompareVersionBId(detail.versions[1]?.id || detail.versions[0]?.id || null);
      } else {
        setSelectedDetail(null);
        setSelectedVersionId(null);
      }
    } catch (err) {
      setNotice({
        type: "err",
        text: err instanceof ApiError ? err.message : "Failed to load prompts.",
      });
    }
  }, [activeWorkspace, selectedDetail?.id]);

  useEffect(() => {
    void loadTemplates();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeWorkspace?.id]);

  useEffect(() => {
    (async () => {
      try {
        const list = await modelsApi.listProviders();
        setProviders(list);
        const first = list.find((p) => p.available && p.models.length > 0);
        if (first) {
          setFormProvider(first.id);
          setFormModel(first.models[0].id);
        }
      } catch {
        // leave simulator defaults
      }
    })();
  }, []);

  const activeVersion = useMemo(
    () =>
      selectedDetail?.versions.find((v) => v.id === selectedVersionId) ||
      selectedDetail?.versions[0] ||
      null,
    [selectedDetail, selectedVersionId]
  );

  const detectedFormVars = useMemo(
    () => detectVars(`${formSystem}\n${formUser}`),
    [formSystem, formUser]
  );

  const selectTemplate = async (id: string) => {
    try {
      const detail = await promptsApi.get(id);
      setSelectedDetail(detail);
      setSelectedVersionId(detail.versions[0]?.id || null);
      setCompareVersionBId(detail.versions[1]?.id || detail.versions[0]?.id || null);
      setLatestRun(detail.test_runs[0] || null);
      setCompareResult(null);
      setMode("playground");
    } catch (err) {
      setNotice({
        type: "err",
        text: err instanceof ApiError ? err.message : "Failed to load template.",
      });
    }
  };

  const handleCreateTemplate = async (e: FormEvent) => {
    e.preventDefault();
    if (!activeWorkspace) return;
    setNotice(null);
    try {
      const created = await promptsApi.create({
        workspace_id: activeWorkspace.id,
        name: formName,
        category: formCategory,
        system_prompt: formSystem,
        user_template: formUser,
        provider: formProvider,
        model: formModel,
        temperature: formTemp,
        max_tokens: 1024,
        changelog: formChangelog || "Initial version",
      });
      setFormName("");
      setFormChangelog("");
      setSelectedDetail(created);
      setSelectedVersionId(created.versions[0]?.id || null);
      setTemplates((prev) => [created, ...prev]);
      setMode("playground");
      setNotice({ type: "ok", text: `Created "${created.name}" (v1).` });
    } catch (err) {
      setNotice({
        type: "err",
        text: err instanceof ApiError ? err.message : "Could not create prompt.",
      });
    }
  };

  const handlePublishVersion = async (e: FormEvent) => {
    e.preventDefault();
    if (!selectedDetail) return;
    setNotice(null);
    try {
      const ver = await promptsApi.createVersion(selectedDetail.id, {
        system_prompt: formSystem,
        user_template: formUser,
        provider: formProvider,
        model: formModel,
        temperature: formTemp,
        max_tokens: 1024,
        changelog: formChangelog || undefined,
      });
      const updated = await promptsApi.get(selectedDetail.id);
      setSelectedDetail(updated);
      setSelectedVersionId(ver.id);
      setCompareVersionBId(updated.versions[1]?.id || ver.id);
      setFormChangelog("");
      setMode("playground");
      setNotice({ type: "ok", text: `Published v${ver.version_number}.` });
    } catch (err) {
      setNotice({
        type: "err",
        text: err instanceof ApiError ? err.message : "Could not publish version.",
      });
    }
  };

  const handleDelete = async (id: string) => {
    try {
      await promptsApi.delete(id);
      setSelectedDetail(null);
      setLatestRun(null);
      setTemplates((prev) => prev.filter((t) => t.id !== id));
      setNotice({ type: "ok", text: "Prompt template deleted." });
    } catch (err) {
      setNotice({
        type: "err",
        text: err instanceof ApiError ? err.message : "Delete failed.",
      });
    }
  };

  const handleRunTest = async () => {
    if (!selectedDetail || !activeVersion) return;
    setRunning(true);
    setNotice(null);
    try {
      const run = await promptsApi.test(selectedDetail.id, {
        version_id: activeVersion.id,
        variables: varInputs,
      });
      setLatestRun(run);
      const updated = await promptsApi.get(selectedDetail.id);
      setSelectedDetail(updated);
    } catch (err) {
      setNotice({
        type: "err",
        text: err instanceof ApiError ? err.message : "Test run failed.",
      });
    } finally {
      setRunning(false);
    }
  };

  const handleCompare = async () => {
    if (!selectedDetail || !selectedVersionId || !compareVersionBId) return;
    setRunning(true);
    setNotice(null);
    try {
      const res = await promptsApi.compare(selectedDetail.id, {
        version_a_id: selectedVersionId,
        version_b_id: compareVersionBId,
        variables: varInputs,
      });
      setCompareResult(res);
    } catch (err) {
      setNotice({
        type: "err",
        text: err instanceof ApiError ? err.message : "Comparison failed.",
      });
    } finally {
      setRunning(false);
    }
  };

  const handleScore = async (runId: string, score: number) => {
    try {
      const updated = await promptsApi.scoreRun(runId, { eval_score: score });
      setLatestRun(updated);
      if (selectedDetail) {
        setSelectedDetail(await promptsApi.get(selectedDetail.id));
      }
      setNotice({ type: "ok", text: `Saved evaluation score ${score}/5.` });
    } catch (err) {
      setNotice({
        type: "err",
        text: err instanceof ApiError ? err.message : "Scoring failed.",
      });
    }
  };

  if (!activeOrg || !activeWorkspace) {
    return (
      <div className="flex min-h-[80vh] flex-col items-center justify-center px-6 text-center">
        <Sparkles className="h-9 w-9 text-accent" />
        <h1 className="mt-4 text-xl font-semibold text-white">
          Select or Create a Workspace
        </h1>
        <p className="mt-1.5 max-w-md text-sm text-slate-400">
          Prompt templates, versions, and evaluations are isolated per workspace.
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
                Prompt Engineering Studio
              </h1>
              <span className="rounded-full bg-blue-500/10 px-2.5 py-0.5 text-xs font-medium text-blue-300 ring-1 ring-blue-500/25">
                Phase 5
              </span>
            </div>
            <p className="mt-0.5 text-xs text-slate-400">
              Reusable templates · Auto-detected {"{{variables}}"} · Immutable versions · Compare &amp; score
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
                onClick={() => {
                  setFormName("");
                  setFormSystem(
                    "You are an enterprise knowledge assistant. Use only provided context."
                  );
                  setFormUser("Question: {{question}}\n\nContext: {{retrieved_context}}");
                  setMode("new");
                }}
                className="inline-flex items-center gap-1.5 rounded-lg bg-accent px-3.5 py-2 text-xs font-medium text-white hover:bg-blue-500"
              >
                <Plus className="h-3.5 w-3.5" />
                New Prompt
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
          {/* Template Library */}
          <aside className="rounded-2xl border border-borderSubtle bg-surface p-4 space-y-2 lg:col-span-1">
            <h2 className="px-1 text-xs font-semibold uppercase tracking-wider text-slate-400">
              Templates ({templates.length})
            </h2>
            {templates.length === 0 ? (
              <p className="py-6 text-center text-xs text-slate-500">
                No prompt templates yet.
              </p>
            ) : (
              <div className="space-y-1.5">
                {templates.map((t) => (
                  <div
                    key={t.id}
                    onClick={() => void selectTemplate(t.id)}
                    className={cn(
                      "group cursor-pointer rounded-xl border p-3 text-xs transition-colors",
                      selectedDetail?.id === t.id && mode !== "new"
                        ? "border-accent/40 bg-accent/15 text-blue-200"
                        : "border-borderSubtle bg-canvas/50 text-slate-300 hover:border-slate-700"
                    )}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="truncate font-medium">{t.name}</span>
                      {canEdit ? (
                        <button
                          onClick={(e) => {
                            e.stopPropagation();
                            void handleDelete(t.id);
                          }}
                          className="hidden rounded p-1 text-slate-500 hover:text-rose-300 group-hover:block"
                        >
                          <Trash2 className="h-3 w-3" />
                        </button>
                      ) : null}
                    </div>
                    <p className="mt-1 font-mono text-[10px] text-slate-400">
                      {t.category} · v{t.latest_version}
                    </p>
                  </div>
                ))}
              </div>
            )}
          </aside>

          {/* Studio Main Panel */}
          <div className="lg:col-span-3 space-y-6">
            {mode === "new" || mode === "version" ? (
              <form
                onSubmit={mode === "new" ? handleCreateTemplate : handlePublishVersion}
                className="rounded-2xl border border-borderSubtle bg-surface p-6 space-y-4"
              >
                <div className="flex items-center justify-between">
                  <h2 className="text-base font-semibold text-white">
                    {mode === "new"
                      ? "Create Prompt Template (v1)"
                      : `Publish New Version for "${selectedDetail?.name}"`}
                  </h2>
                  {selectedDetail ? (
                    <button
                      type="button"
                      onClick={() => setMode("playground")}
                      className="text-xs text-slate-400 hover:text-white"
                    >
                      Cancel
                    </button>
                  ) : null}
                </div>

                {mode === "new" ? (
                  <div className="grid gap-3 sm:grid-cols-3">
                    <input
                      required
                      value={formName}
                      onChange={(e) => setFormName(e.target.value)}
                      placeholder="Template name"
                      className="sm:col-span-2 rounded-xl border border-borderSubtle bg-canvas px-3 py-2 text-xs text-slate-100 outline-none focus:border-accent"
                    />
                    <input
                      value={formCategory}
                      onChange={(e) => setFormCategory(e.target.value)}
                      placeholder="Category (rag, sql, report)"
                      className="rounded-xl border border-borderSubtle bg-canvas px-3 py-2 text-xs text-slate-100 outline-none focus:border-accent"
                    />
                  </div>
                ) : null}

                <div>
                  <label className="mb-1 block text-xs text-slate-400">System Instructions</label>
                  <textarea
                    rows={3}
                    value={formSystem}
                    onChange={(e) => setFormSystem(e.target.value)}
                    className="w-full rounded-xl border border-borderSubtle bg-canvas px-3 py-2 font-mono text-xs text-slate-100 outline-none focus:border-accent"
                  />
                </div>

                <div>
                  <label className="mb-1 block text-xs text-slate-400">
                    User Template (use {"{{variable_name}}"})
                  </label>
                  <textarea
                    rows={4}
                    required
                    value={formUser}
                    onChange={(e) => setFormUser(e.target.value)}
                    className="w-full rounded-xl border border-borderSubtle bg-canvas px-3 py-2 font-mono text-xs text-slate-100 outline-none focus:border-accent"
                  />
                  <div className="mt-2 flex flex-wrap items-center gap-1.5">
                    <span className="text-[11px] text-slate-400">Detected variables:</span>
                    {detectedFormVars.length === 0 ? (
                      <span className="text-[11px] text-slate-500">none</span>
                    ) : (
                      detectedFormVars.map((v) => (
                        <span
                          key={v}
                          className="rounded bg-blue-500/15 px-2 py-0.5 font-mono text-[10px] text-blue-300"
                        >
                          {`{{${v}}}`}
                        </span>
                      ))
                    )}
                  </div>
                </div>

                <div className="grid gap-3 sm:grid-cols-4">
                  <select
                    value={formProvider}
                    onChange={(e) => {
                      setFormProvider(e.target.value);
                      const p = providers.find((item) => item.id === e.target.value);
                      if (p?.models[0]) setFormModel(p.models[0].id);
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
                    value={formModel}
                    onChange={(e) => setFormModel(e.target.value)}
                    className="sm:col-span-2 rounded-xl border border-borderSubtle bg-canvas px-3 py-2 font-mono text-xs text-blue-300"
                  />
                  <input
                    type="number"
                    min={0}
                    max={2}
                    step={0.1}
                    value={formTemp}
                    onChange={(e) => setFormTemp(Number(e.target.value))}
                    className="rounded-xl border border-borderSubtle bg-canvas px-3 py-2 font-mono text-xs text-slate-100"
                    title="Temperature"
                  />
                </div>

                <input
                  value={formChangelog}
                  onChange={(e) => setFormChangelog(e.target.value)}
                  placeholder="Changelog note (optional)"
                  className="w-full rounded-xl border border-borderSubtle bg-canvas px-3 py-2 text-xs text-slate-100 outline-none focus:border-accent"
                />

                <button
                  type="submit"
                  className="rounded-xl bg-accent px-4 py-2 text-xs font-medium text-white hover:bg-blue-500"
                >
                  {mode === "new" ? "Create Template" : "Publish Version"}
                </button>
              </form>
            ) : !selectedDetail || !activeVersion ? (
              <div className="rounded-2xl border border-borderSubtle bg-surface p-10 text-center">
                <Sparkles className="mx-auto h-7 w-7 text-accent" />
                <p className="mt-3 text-sm font-medium text-slate-200">
                  Create your first prompt template to start experimenting
                </p>
              </div>
            ) : (
              <div className="rounded-2xl border border-borderSubtle bg-surface p-6 space-y-5">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <h2 className="text-lg font-semibold text-white">
                      {selectedDetail.name}
                    </h2>
                    <p className="font-mono text-[11px] text-slate-400">
                      {activeVersion.provider} · {activeVersion.model} · temp {activeVersion.temperature}
                    </p>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <select
                      value={selectedVersionId || ""}
                      onChange={(e) => setSelectedVersionId(e.target.value)}
                      className="rounded-lg border border-borderSubtle bg-canvas px-2.5 py-1.5 font-mono text-xs text-blue-300"
                    >
                      {selectedDetail.versions.map((v) => (
                        <option key={v.id} value={v.id}>
                          v{v.version_number}
                        </option>
                      ))}
                    </select>
                    <button
                      onClick={() => setMode(mode === "compare" ? "playground" : "compare")}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-borderSubtle bg-canvas px-3 py-1.5 text-xs text-slate-200 hover:bg-surfaceHover"
                    >
                      <GitCompare className="h-3.5 w-3.5" />
                      {mode === "compare" ? "Playground" : "Compare"}
                    </button>
                    {canEdit ? (
                      <button
                        onClick={() => {
                          setFormSystem(activeVersion.system_prompt);
                          setFormUser(activeVersion.user_template);
                          setFormProvider(activeVersion.provider);
                          setFormModel(activeVersion.model);
                          setFormTemp(activeVersion.temperature);
                          setMode("version");
                        }}
                        className="rounded-lg bg-accent/20 px-3 py-1.5 text-xs font-medium text-blue-200 ring-1 ring-accent/35 hover:bg-accent/30"
                      >
                        New Version
                      </button>
                    ) : null}
                  </div>
                </div>

                {/* Active Prompt Preview */}
                <div className="grid gap-3 md:grid-cols-2 text-xs">
                  <div className="rounded-xl border border-borderSubtle bg-canvas/60 p-3">
                    <p className="mb-1 text-[10px] font-semibold uppercase text-slate-500">
                      System Prompt
                    </p>
                    <p className="whitespace-pre-wrap font-mono text-slate-300">
                      {activeVersion.system_prompt || "(none)"}
                    </p>
                  </div>
                  <div className="rounded-xl border border-borderSubtle bg-canvas/60 p-3">
                    <p className="mb-1 text-[10px] font-semibold uppercase text-slate-500">
                      User Template
                    </p>
                    <p className="whitespace-pre-wrap font-mono text-slate-300">
                      {activeVersion.user_template}
                    </p>
                  </div>
                </div>

                {/* Variable Inputs */}
                {activeVersion.variables.length > 0 ? (
                  <div className="space-y-2.5">
                    <p className="text-xs font-semibold text-slate-300">Variables</p>
                    <div className="grid gap-3 sm:grid-cols-2">
                      {activeVersion.variables.map((v) => (
                        <div key={v}>
                          <label className="mb-1 block font-mono text-[11px] text-blue-300">
                            {`{{${v}}}`}
                          </label>
                          <input
                            value={varInputs[v] || ""}
                            onChange={(e) =>
                              setVarInputs((prev) => ({ ...prev, [v]: e.target.value }))
                            }
                            placeholder={`Enter value for ${v}...`}
                            className="w-full rounded-xl border border-borderSubtle bg-canvas px-3 py-2 text-xs text-slate-100 outline-none focus:border-accent"
                          />
                        </div>
                      ))}
                    </div>
                  </div>
                ) : null}

                {mode === "compare" ? (
                  <div className="space-y-4">
                    <div className="flex flex-wrap items-center gap-3">
                      <span className="text-xs text-slate-400">
                        Compare v{activeVersion.version_number} vs
                      </span>
                      <select
                        value={compareVersionBId || ""}
                        onChange={(e) => setCompareVersionBId(e.target.value)}
                        className="rounded-lg border border-borderSubtle bg-canvas px-2.5 py-1.5 font-mono text-xs text-emerald-300"
                      >
                        {selectedDetail.versions.map((v) => (
                          <option key={v.id} value={v.id}>
                            v{v.version_number}
                          </option>
                        ))}
                      </select>
                      <button
                        onClick={() => void handleCompare()}
                        disabled={running}
                        className="inline-flex items-center gap-1.5 rounded-xl bg-accent px-4 py-2 text-xs font-medium text-white hover:bg-blue-500 disabled:opacity-60"
                      >
                        {running ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <GitCompare className="h-3.5 w-3.5" />}
                        Run Side-by-Side
                      </button>
                    </div>
                    {compareResult ? (
                      <div className="grid gap-4 md:grid-cols-2">
                        {[
                          { label: "Version A", run: compareResult.run_a },
                          { label: "Version B", run: compareResult.run_b },
                        ].map((item) => (
                          <div
                            key={item.label}
                            className="rounded-xl border border-borderSubtle bg-canvas/60 p-4 text-xs space-y-2"
                          >
                            <div className="flex items-center justify-between font-mono text-[10px] text-slate-400">
                              <span className="font-semibold text-blue-300">{item.label}</span>
                              <span>
                                {item.run.latency_ms} ms · {item.run.prompt_tokens + item.run.completion_tokens} tok
                              </span>
                            </div>
                            <p className="whitespace-pre-wrap leading-relaxed text-slate-100">
                              {item.run.output_text || item.run.error_message}
                            </p>
                          </div>
                        ))}
                      </div>
                    ) : null}
                  </div>
                ) : (
                  <div className="space-y-4">
                    <button
                      onClick={() => void handleRunTest()}
                      disabled={running}
                      className="inline-flex items-center gap-1.5 rounded-xl bg-accent px-4 py-2 text-xs font-medium text-white hover:bg-blue-500 disabled:opacity-60"
                    >
                      {running ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Play className="h-3.5 w-3.5" />}
                      Run Test Playground
                    </button>

                    {latestRun ? (
                      <div className="rounded-xl border border-accent/30 bg-canvas/70 p-4 space-y-3">
                        <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
                          <span className="font-medium text-blue-300">Latest Test Output</span>
                          <span className="font-mono text-slate-400">
                            {latestRun.model} · {latestRun.latency_ms} ms · {latestRun.prompt_tokens + latestRun.completion_tokens} tok · {formatTime(latestRun.created_at)}
                          </span>
                        </div>
                        <p className="text-xs leading-relaxed text-slate-100 whitespace-pre-wrap">
                          {latestRun.output_text || latestRun.error_message}
                        </p>
                        <div className="flex items-center gap-2 pt-1 text-xs text-slate-400">
                          <span>Score:</span>
                          {[1, 2, 3, 4, 5].map((star) => (
                            <button
                              key={star}
                              onClick={() => void handleScore(latestRun.id, star)}
                              className={cn(
                                "rounded p-1 transition-colors",
                                (latestRun.eval_score ?? 0) >= star
                                  ? "text-amber-400"
                                  : "text-slate-600 hover:text-amber-300"
                              )}
                              title={`Rate ${star}/5`}
                            >
                              <Star className="h-3.5 w-3.5 fill-current" />
                            </button>
                          ))}
                          {latestRun.eval_score !== null ? (
                            <span className="font-mono text-[11px] text-amber-300">
                              {latestRun.eval_score}/5
                            </span>
                          ) : null}
                        </div>
                      </div>
                    ) : null}
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      </div>
    </>
  );
}
