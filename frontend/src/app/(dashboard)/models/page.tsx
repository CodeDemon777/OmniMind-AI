"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import Link from "next/link";
import {
  AlertCircle,
  BookOpen,
  CheckCircle2,
  FlaskConical,
  PackageCheck,
  Plus,
  Trash2,
} from "lucide-react";
import { useAuth } from "@/components/providers/AuthProvider";
import { apiFetch, ApiError } from "@/lib/api";
import { cn, formatTime } from "@/lib/utils";

interface NotebookItem {
  id: string;
  title: string;
  environment: string;
  path: string;
  description: string;
}

interface TrainingJob {
  id: string;
  name: string;
  task_type: string;
  base_model: string;
  dataset_name: string;
  environment: string;
  status: string;
  metrics_json: Record<string, unknown>;
  created_at: string;
}

interface RegisteredModel {
  id: string;
  name: string;
  version: string;
  base_model: string;
  task_type: string;
  license_name: string;
  created_at: string;
}

export default function ModelsPage() {
  const { activeOrg, activeWorkspace, workspaces, setActiveWorkspaceId } = useAuth();
  const [notebooks, setNotebooks] = useState<NotebookItem[]>([]);
  const [jobs, setJobs] = useState<TrainingJob[]>([]);
  const [models, setModels] = useState<RegisteredModel[]>([]);

  const [jobName, setJobName] = useState("");
  const [baseModel, setBaseModel] = useState("distilbert-base-uncased");
  const [datasetName, setDatasetName] = useState("glue/sst2");
  const [env, setEnv] = useState<"colab" | "kaggle" | "local">("colab");
  const [taskType, setTaskType] = useState("classification");

  const [regName, setRegName] = useState("");
  const [regVersion, setRegVersion] = useState("1.0.0");
  const [regLicense, setRegLicense] = useState("Apache-2.0");
  const [notice, setNotice] = useState<{ type: "ok" | "err"; text: string } | null>(null);

  const canEdit =
    activeOrg?.role === "org_admin" ||
    activeOrg?.role === "analyst" ||
    activeWorkspace?.role === "org_admin" ||
    activeWorkspace?.role === "analyst";

  const loadData = useCallback(async () => {
    try {
      setNotebooks(await apiFetch<NotebookItem[]>("/api/v1/training/notebooks"));
      if (activeWorkspace) {
        const [j, m] = await Promise.all([
          apiFetch<TrainingJob[]>(`/api/v1/training/jobs?workspace_id=${activeWorkspace.id}`),
          apiFetch<RegisteredModel[]>(`/api/v1/training/models?workspace_id=${activeWorkspace.id}`),
        ]);
        setJobs(j);
        setModels(m);
      }
    } catch {
      // ignore
    }
  }, [activeWorkspace]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleCreateJob = async (e: FormEvent) => {
    e.preventDefault();
    if (!activeWorkspace) return;
    try {
      await apiFetch("/api/v1/training/jobs", {
        method: "POST",
        body: JSON.stringify({
          workspace_id: activeWorkspace.id,
          name: jobName,
          task_type: taskType,
          base_model: baseModel,
          dataset_name: datasetName,
          environment: env,
          hyperparameters: { epochs: 2, lr: 2e-5 },
        }),
      });
      setJobName("");
      await loadData();
      setNotice({ type: "ok", text: "Training job planned." });
    } catch (err) {
      setNotice({ type: "err", text: err instanceof ApiError ? err.message : "Failed." });
    }
  };

  const handleRegisterModel = async (e: FormEvent) => {
    e.preventDefault();
    if (!activeWorkspace) return;
    try {
      await apiFetch("/api/v1/training/models", {
        method: "POST",
        body: JSON.stringify({
          workspace_id: activeWorkspace.id,
          name: regName,
          version: regVersion,
          base_model: baseModel,
          task_type: taskType,
          license_name: regLicense,
        }),
      });
      setRegName("");
      await loadData();
      setNotice({ type: "ok", text: "Model registered in workspace registry." });
    } catch (err) {
      setNotice({ type: "err", text: err instanceof ApiError ? err.message : "Failed." });
    }
  };

  if (!activeOrg || !activeWorkspace) {
    return (
      <div className="flex min-h-[80vh] flex-col items-center justify-center px-6 text-center">
        <FlaskConical className="h-9 w-9 text-accent" />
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
              <h1 className="text-xl font-semibold tracking-tight text-slate-100">Model Lab</h1>
              <span className="rounded-full bg-blue-500/10 px-2.5 py-0.5 text-xs font-medium text-blue-300 ring-1 ring-blue-500/25">
                Phase 10
              </span>
            </div>
            <p className="mt-0.5 text-xs text-slate-400">
              Training experiments · Colab / Kaggle notebooks · Model registry &amp; license tracking
            </p>
          </div>
          <select value={activeWorkspace.id} onChange={(e) => setActiveWorkspaceId(e.target.value)}
            className="rounded-lg border border-borderSubtle bg-surface px-3 py-2 text-xs text-slate-200">
            {workspaces.map((ws) => <option key={ws.id} value={ws.id}>{ws.name}</option>)}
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

        {/* Reproducible Notebooks */}
        <section className="grid gap-4 md:grid-cols-3">
          {notebooks.map((nb) => (
            <div key={nb.id} className="rounded-2xl border border-borderSubtle bg-surface p-5 space-y-2">
              <div className="flex items-center justify-between">
                <BookOpen className="h-4 w-4 text-accent" />
                <span className="rounded-full bg-blue-500/15 px-2 py-0.5 font-mono text-[10px] text-blue-300">
                  {nb.environment}
                </span>
              </div>
              <p className="text-sm font-semibold text-white">{nb.title}</p>
              <p className="text-xs text-slate-400">{nb.description}</p>
              <p className="break-all rounded bg-canvas px-2 py-1 font-mono text-[10px] text-slate-300">
                {nb.path}
              </p>
            </div>
          ))}
        </section>

        {/* Create Job & Register Model */}
        <section className="grid gap-6 md:grid-cols-2">
          <form onSubmit={handleCreateJob} className="rounded-2xl border border-borderSubtle bg-surface p-5 space-y-3">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-white">
              <Plus className="h-4 w-4 text-accent" /> Plan Training Job
            </h2>
            <input required disabled={!canEdit} value={jobName} onChange={(e) => setJobName(e.target.value)}
              placeholder="Experiment name (e.g. DistilBERT SST-2 v1)"
              className="w-full rounded-xl border border-borderSubtle bg-canvas px-3 py-2 text-xs text-slate-100" />
            <div className="grid grid-cols-2 gap-2">
              <input value={baseModel} onChange={(e) => setBaseModel(e.target.value)}
                className="rounded-xl border border-borderSubtle bg-canvas px-3 py-2 font-mono text-xs text-blue-300" />
              <input value={datasetName} onChange={(e) => setDatasetName(e.target.value)}
                className="rounded-xl border border-borderSubtle bg-canvas px-3 py-2 font-mono text-xs text-slate-200" />
            </div>
            <div className="grid grid-cols-2 gap-2">
              <select value={taskType} onChange={(e) => setTaskType(e.target.value)}
                className="rounded-xl border border-borderSubtle bg-canvas px-3 py-2 text-xs text-slate-200">
                <option value="classification">classification</option>
                <option value="embeddings">embeddings</option>
                <option value="lora_finetune">lora_finetune</option>
                <option value="qlora_finetune">qlora_finetune</option>
              </select>
              <select value={env} onChange={(e) => setEnv(e.target.value as "colab" | "kaggle" | "local")}
                className="rounded-xl border border-borderSubtle bg-canvas px-3 py-2 text-xs text-slate-200">
                <option value="colab">Google Colab</option>
                <option value="kaggle">Kaggle T4</option>
                <option value="local">Local CPU</option>
              </select>
            </div>
            <button type="submit" disabled={!canEdit}
              className="rounded-xl bg-accent px-4 py-2 text-xs font-medium text-white hover:bg-blue-500 disabled:opacity-50">
              Create Training Job
            </button>
          </form>

          <form onSubmit={handleRegisterModel} className="rounded-2xl border border-borderSubtle bg-surface p-5 space-y-3">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-white">
              <PackageCheck className="h-4 w-4 text-emerald-400" /> Register Model Version
            </h2>
            <input required disabled={!canEdit} value={regName} onChange={(e) => setRegName(e.target.value)}
              placeholder="Model name (e.g. omnimind-sentiment)"
              className="w-full rounded-xl border border-borderSubtle bg-canvas px-3 py-2 text-xs text-slate-100" />
            <div className="grid grid-cols-2 gap-2">
              <input value={regVersion} onChange={(e) => setRegVersion(e.target.value)} placeholder="1.0.0"
                className="rounded-xl border border-borderSubtle bg-canvas px-3 py-2 font-mono text-xs text-slate-100" />
              <input value={regLicense} onChange={(e) => setRegLicense(e.target.value)} placeholder="License"
                className="rounded-xl border border-borderSubtle bg-canvas px-3 py-2 font-mono text-xs text-amber-300" />
            </div>
            <button type="submit" disabled={!canEdit}
              className="rounded-xl bg-emerald-600 px-4 py-2 text-xs font-medium text-white hover:bg-emerald-500 disabled:opacity-50">
              Register Model
            </button>
          </form>
        </section>

        {/* Jobs & Registry Lists */}
        <section className="grid gap-6 md:grid-cols-2">
          <div className="rounded-2xl border border-borderSubtle bg-surface p-5 space-y-2.5">
            <h3 className="text-sm font-semibold text-white">Training Jobs ({jobs.length})</h3>
            {jobs.length === 0 ? <p className="text-xs text-slate-500">No experiments tracked yet.</p> : jobs.map((j) => (
              <div key={j.id} className="flex items-center justify-between rounded-xl border border-borderSubtle bg-canvas/50 p-3 text-xs">
                <div>
                  <p className="font-medium text-slate-100">{j.name}</p>
                  <p className="font-mono text-[10px] text-slate-400">{j.base_model} · {j.environment} · {formatTime(j.created_at)}</p>
                </div>
                <div className="flex items-center gap-2">
                  <span className="rounded-full bg-blue-500/15 px-2 py-0.5 text-[10px] text-blue-300">{j.status}</span>
                  {canEdit ? (
                    <button onClick={async () => { await apiFetch(`/api/v1/training/jobs/${j.id}`, { method: "DELETE" }); await loadData(); }}
                      className="text-slate-500 hover:text-rose-300"><Trash2 className="h-3.5 w-3.5" /></button>
                  ) : null}
                </div>
              </div>
            ))}
          </div>

          <div className="rounded-2xl border border-borderSubtle bg-surface p-5 space-y-2.5">
            <h3 className="text-sm font-semibold text-white">Registered Models ({models.length})</h3>
            {models.length === 0 ? <p className="text-xs text-slate-500">No models registered yet.</p> : models.map((m) => (
              <div key={m.id} className="flex items-center justify-between rounded-xl border border-borderSubtle bg-canvas/50 p-3 text-xs">
                <div>
                  <p className="font-medium text-slate-100">{m.name} <span className="font-mono text-blue-300">v{m.version}</span></p>
                  <p className="font-mono text-[10px] text-slate-400">{m.base_model} · {m.license_name}</p>
                </div>
                {canEdit ? (
                  <button onClick={async () => { await apiFetch(`/api/v1/training/models/${m.id}`, { method: "DELETE" }); await loadData(); }}
                    className="text-slate-500 hover:text-rose-300"><Trash2 className="h-3.5 w-3.5" /></button>
                ) : null}
              </div>
            ))}
          </div>
        </section>
      </div>
    </>
  );
}
