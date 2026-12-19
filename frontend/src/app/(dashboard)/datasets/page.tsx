"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import Link from "next/link";
import {
  AlertCircle,
  CheckCircle2,
  Database,
  Download,
  Loader2,
  Sparkles,
  Trash2,
  Upload,
} from "lucide-react";
import { useAuth } from "@/components/providers/AuthProvider";
import { ApiError, datasetsApi } from "@/lib/api";
import { cn } from "@/lib/utils";
import type { AskDatasetResponse, DatasetDetail, DatasetItem } from "@/types/datasets";

export default function DatasetsPage() {
  const { activeOrg, activeWorkspace, workspaces, setActiveWorkspaceId } = useAuth();

  const [datasets, setDatasets] = useState<DatasetItem[]>([]);
  const [selected, setSelected] = useState<DatasetDetail | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [name, setName] = useState("");
  const [uploading, setUploading] = useState(false);

  const [dropDupes, setDropDupes] = useState(true);
  const [fillMissing, setFillMissing] = useState<"none" | "mean_mode" | "drop_rows">("mean_mode");
  const [cleaning, setCleaning] = useState(false);

  const [question, setQuestion] = useState("");
  const [asking, setAsking] = useState(false);
  const [insight, setInsight] = useState<AskDatasetResponse | null>(null);

  const [notice, setNotice] = useState<{ type: "ok" | "err"; text: string } | null>(null);

  const canEdit =
    activeOrg?.role === "org_admin" ||
    activeOrg?.role === "analyst" ||
    activeWorkspace?.role === "org_admin" ||
    activeWorkspace?.role === "analyst";

  const loadDatasets = useCallback(async () => {
    if (!activeWorkspace) {
      setDatasets([]);
      setSelected(null);
      return;
    }
    try {
      const list = await datasetsApi.list(activeWorkspace.id);
      setDatasets(list);
      if (list.length > 0) {
        const targetId =
          selected && list.some((d) => d.id === selected.id) ? selected.id : list[0].id;
        setSelected(await datasetsApi.get(targetId));
      } else {
        setSelected(null);
      }
    } catch (err) {
      setNotice({
        type: "err",
        text: err instanceof ApiError ? err.message : "Failed to load datasets.",
      });
    }
  }, [activeWorkspace, selected?.id]);

  useEffect(() => {
    void loadDatasets();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeWorkspace?.id]);

  const handleUpload = async (e: FormEvent) => {
    e.preventDefault();
    if (!activeWorkspace || !file) return;
    setUploading(true);
    setNotice(null);
    try {
      const created = await datasetsApi.upload(activeWorkspace.id, file, name);
      setFile(null);
      setName("");
      setSelected(created);
      setDatasets((prev) => [created, ...prev]);
      setNotice({
        type: "ok",
        text: `Profiled "${created.name}" (${created.row_count} rows, ${created.column_count} columns).`,
      });
    } catch (err) {
      setNotice({
        type: "err",
        text: err instanceof ApiError ? err.message : "Upload failed.",
      });
    } finally {
      setUploading(false);
    }
  };

  const handleClean = async () => {
    if (!selected) return;
    setCleaning(true);
    setNotice(null);
    try {
      const updated = await datasetsApi.clean(selected.id, {
        drop_duplicates: dropDupes,
        fill_missing: fillMissing,
      });
      setSelected(updated);
      setDatasets((prev) => prev.map((d) => (d.id === updated.id ? updated : d)));
      setNotice({
        type: "ok",
        text: `Cleaned dataset (${updated.row_count} rows remaining, ${updated.duplicate_row_count} duplicates).`,
      });
    } catch (err) {
      setNotice({
        type: "err",
        text: err instanceof ApiError ? err.message : "Cleaning failed.",
      });
    } finally {
      setCleaning(false);
    }
  };

  const handleAsk = async (e: FormEvent) => {
    e.preventDefault();
    if (!selected || !question.trim()) return;
    setAsking(true);
    setNotice(null);
    try {
      setInsight(await datasetsApi.ask(selected.id, question.trim()));
    } catch (err) {
      setNotice({
        type: "err",
        text: err instanceof ApiError ? err.message : "Insight request failed.",
      });
    } finally {
      setAsking(false);
    }
  };

  const handleDelete = async (id: string) => {
    try {
      await datasetsApi.delete(id);
      setDatasets((prev) => prev.filter((d) => d.id !== id));
      if (selected?.id === id) setSelected(null);
      setNotice({ type: "ok", text: "Dataset deleted." });
    } catch (err) {
      setNotice({
        type: "err",
        text: err instanceof ApiError ? err.message : "Delete failed.",
      });
    }
  };

  if (!activeOrg || !activeWorkspace) {
    return (
      <div className="flex min-h-[80vh] flex-col items-center justify-center px-6 text-center">
        <Database className="h-9 w-9 text-accent" />
        <h1 className="mt-4 text-xl font-semibold text-white">
          Select or Create a Workspace
        </h1>
        <p className="mt-1.5 max-w-md text-sm text-slate-400">
          Uploaded datasets, profiles, and cleaned exports are scoped per workspace.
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

  const profile = selected?.profile_json;

  return (
    <>
      <header className="sticky top-0 z-10 border-b border-borderSubtle bg-canvas/85 px-6 py-4 backdrop-blur-md lg:px-10">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2.5">
              <h1 className="text-xl font-semibold tracking-tight text-slate-100">
                Dataset Intelligence
              </h1>
              <span className="rounded-full bg-blue-500/10 px-2.5 py-0.5 text-xs font-medium text-blue-300 ring-1 ring-blue-500/25">
                Phase 8
              </span>
            </div>
            <p className="mt-0.5 text-xs text-slate-400">
              CSV &amp; Excel profiling · Missing values &amp; outliers · Correlations · Safe cleaning &amp; AI Q&amp;A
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

        <div className="grid gap-6 lg:grid-cols-4">
          <div className="space-y-4 lg:col-span-1">
            <form
              onSubmit={handleUpload}
              className="rounded-2xl border border-borderSubtle bg-surface p-4 space-y-3"
            >
              <p className="text-xs font-semibold text-slate-100">Upload CSV / XLSX</p>
              <input
                value={name}
                onChange={(e) => setName(e.target.value)}
                disabled={!canEdit}
                placeholder="Dataset name (optional)"
                className="w-full rounded-xl border border-borderSubtle bg-canvas px-3 py-2 text-xs text-slate-100 outline-none focus:border-accent"
              />
              <label className="flex cursor-pointer flex-col items-center rounded-xl border border-dashed border-slate-700 bg-canvas/50 px-3 py-4 text-center text-[11px] text-slate-300 hover:border-accent/50">
                <Upload className="h-4 w-4 text-slate-400" />
                <span className="mt-1.5">{file ? file.name : "Select .csv or .xlsx"}</span>
                <input
                  type="file"
                  accept=".csv,.xlsx"
                  disabled={!canEdit}
                  onChange={(e) => setFile(e.target.files?.[0] || null)}
                  className="hidden"
                />
              </label>
              <button
                type="submit"
                disabled={!canEdit || !file || uploading}
                className="flex w-full items-center justify-center gap-1.5 rounded-xl bg-accent px-3 py-2 text-xs font-medium text-white hover:bg-blue-500 disabled:opacity-50"
              >
                {uploading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : null}
                Upload &amp; Profile
              </button>
            </form>

            <div className="rounded-2xl border border-borderSubtle bg-surface p-4 space-y-2">
              <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                Datasets ({datasets.length})
              </p>
              {datasets.length === 0 ? (
                <p className="py-4 text-center text-xs text-slate-500">No datasets yet.</p>
              ) : (
                datasets.map((d) => (
                  <div
                    key={d.id}
                    onClick={async () => {
                      setSelected(await datasetsApi.get(d.id));
                      setInsight(null);
                    }}
                    className={cn(
                      "group cursor-pointer rounded-xl border p-3 text-xs",
                      selected?.id === d.id
                        ? "border-accent/40 bg-accent/15 text-blue-200"
                        : "border-borderSubtle bg-canvas/50 text-slate-300 hover:border-slate-700"
                    )}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="truncate font-medium">{d.name}</span>
                      {canEdit ? (
                        <button
                          onClick={(e) => {
                            e.stopPropagation();
                            void handleDelete(d.id);
                          }}
                          className="hidden rounded p-1 text-slate-500 hover:text-rose-300 group-hover:block"
                        >
                          <Trash2 className="h-3 w-3" />
                        </button>
                      ) : null}
                    </div>
                    <p className="mt-1 font-mono text-[10px] text-slate-400">
                      {d.row_count} rows · {d.column_count} cols
                    </p>
                  </div>
                ))
              )}
            </div>
          </div>

          <div className="lg:col-span-3 space-y-6">
            {selected && profile ? (
              <>
                {/* KPI Summary */}
                <div className="grid gap-3 sm:grid-cols-4">
                  {[
                    { label: "Rows", value: profile.row_count },
                    { label: "Columns", value: profile.column_count },
                    { label: "Duplicates", value: profile.duplicate_row_count },
                    { label: "IQR Outliers", value: profile.outlier_count },
                  ].map((kpi) => (
                    <div
                      key={kpi.label}
                      className="rounded-xl border border-borderSubtle bg-surface p-4"
                    >
                      <p className="text-[11px] text-slate-400">{kpi.label}</p>
                      <p className="mt-1 font-mono text-2xl font-semibold text-white">
                        {kpi.value}
                      </p>
                    </div>
                  ))}
                </div>

                {/* Schema Profile Table */}
                <div className="rounded-2xl border border-borderSubtle bg-surface p-5 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <h2 className="text-sm font-semibold text-white">
                      Schema &amp; Quality Profile
                    </h2>
                    <a
                      href={`/api/v1/datasets/${selected.id}/export`}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-borderSubtle bg-canvas px-3 py-1.5 text-xs text-slate-200 hover:bg-surfaceHover"
                    >
                      <Download className="h-3.5 w-3.5" />
                      Export {selected.has_cleaned_version ? "Cleaned " : ""}CSV
                    </a>
                  </div>
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead>
                        <tr className="border-b border-borderSubtle text-slate-400">
                          <th className="py-2 pr-3 font-medium">Column</th>
                          <th className="py-2 pr-3 font-medium">Type</th>
                          <th className="py-2 pr-3 font-medium">Missing</th>
                          <th className="py-2 pr-3 font-medium">Unique</th>
                          <th className="py-2 font-medium">Stats / Top Values</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-borderSubtle/60">
                        {profile.columns.map((c) => (
                          <tr key={c.name}>
                            <td className="py-2.5 pr-3 font-medium text-slate-100">{c.name}</td>
                            <td className="py-2.5 pr-3 font-mono text-[11px] text-blue-300">
                              {c.dtype}
                            </td>
                            <td className="py-2.5 pr-3 font-mono text-[11px] text-slate-300">
                              {c.missing_count} ({c.missing_pct}%)
                            </td>
                            <td className="py-2.5 pr-3 font-mono text-[11px] text-slate-300">
                              {c.unique_count}
                            </td>
                            <td className="py-2.5 font-mono text-[11px] text-slate-400">
                              {c.stats
                                ? `mean=${c.stats.mean} · min=${c.stats.min} · max=${c.stats.max} · sum=${c.stats.sum}`
                                : c.top_values
                                    .slice(0, 3)
                                    .map((tv) => `${tv.value}(${tv.count})`)
                                    .join(", ")}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>

                {/* Correlation Matrix */}
                {profile.correlations.length >= 2 ? (
                  <div className="rounded-2xl border border-borderSubtle bg-surface p-5 space-y-3">
                    <h2 className="text-sm font-semibold text-white">
                      Pearson Correlation Matrix
                    </h2>
                    <div className="overflow-x-auto">
                      <table className="w-full text-left font-mono text-[11px]">
                        <thead>
                          <tr className="text-slate-400">
                            <th className="py-1.5 pr-3" />
                            {profile.numeric_columns.map((nc) => (
                              <th key={nc} className="px-2 py-1.5">
                                {nc}
                              </th>
                            ))}
                          </tr>
                        </thead>
                        <tbody>
                          {profile.correlations.map((row) => (
                            <tr key={row.column}>
                              <td className="py-1.5 pr-3 font-semibold text-slate-200">
                                {row.column}
                              </td>
                              {profile.numeric_columns.map((nc) => {
                                const val = row.values[nc];
                                return (
                                  <td
                                    key={nc}
                                    className={cn(
                                      "px-2 py-1.5",
                                      val !== null && val >= 0.7
                                        ? "text-emerald-300"
                                        : val !== null && val <= -0.7
                                          ? "text-rose-300"
                                          : "text-slate-400"
                                    )}
                                  >
                                    {val !== null ? val.toFixed(2) : "—"}
                                  </td>
                                );
                              })}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                ) : null}

                {/* Cleaning & AI Insights */}
                <div className="grid gap-4 md:grid-cols-2">
                  <div className="rounded-2xl border border-borderSubtle bg-surface p-5 space-y-3">
                    <h2 className="text-sm font-semibold text-white">Clean Dataset</h2>
                    <label className="flex items-center gap-2 text-xs text-slate-300">
                      <input
                        type="checkbox"
                        checked={dropDupes}
                        onChange={(e) => setDropDupes(e.target.checked)}
                        className="accent-blue-500"
                      />
                      Drop duplicate rows
                    </label>
                    <select
                      value={fillMissing}
                      onChange={(e) =>
                        setFillMissing(e.target.value as "none" | "mean_mode" | "drop_rows")
                      }
                      className="w-full rounded-xl border border-borderSubtle bg-canvas px-3 py-2 text-xs text-slate-200"
                    >
                      <option value="mean_mode">Impute missing (mean / mode)</option>
                      <option value="drop_rows">Drop rows with missing values</option>
                      <option value="none">Keep missing values</option>
                    </select>
                    <button
                      onClick={() => void handleClean()}
                      disabled={!canEdit || cleaning}
                      className="rounded-xl bg-emerald-600 px-4 py-2 text-xs font-medium text-white hover:bg-emerald-500 disabled:opacity-50"
                    >
                      {cleaning ? "Cleaning..." : "Apply Cleaning & Save CSV"}
                    </button>
                  </div>

                  <form
                    onSubmit={handleAsk}
                    className="rounded-2xl border border-borderSubtle bg-surface p-5 space-y-3"
                  >
                    <h2 className="flex items-center gap-1.5 text-sm font-semibold text-white">
                      <Sparkles className="h-4 w-4 text-accent" />
                      Ask About Dataset
                    </h2>
                    <input
                      required
                      value={question}
                      onChange={(e) => setQuestion(e.target.value)}
                      placeholder="Which column has highest sum or missing data?"
                      className="w-full rounded-xl border border-borderSubtle bg-canvas px-3 py-2 text-xs text-slate-100 outline-none focus:border-accent"
                    />
                    <button
                      type="submit"
                      disabled={asking || !question.trim()}
                      className="rounded-xl bg-accent px-4 py-2 text-xs font-medium text-white hover:bg-blue-500 disabled:opacity-50"
                    >
                      {asking ? "Analyzing..." : "Generate Insights"}
                    </button>
                    {insight ? (
                      <p className="max-h-40 overflow-y-auto rounded-lg bg-canvas/60 p-3 text-[11px] leading-relaxed text-slate-200 whitespace-pre-wrap">
                        {insight.answer}
                      </p>
                    ) : null}
                  </form>
                </div>
              </>
            ) : (
              <div className="rounded-2xl border border-borderSubtle bg-surface p-10 text-center">
                <Database className="mx-auto h-7 w-7 text-accent" />
                <p className="mt-3 text-sm font-medium text-slate-200">
                  Upload a CSV or Excel dataset to inspect schema, stats, and correlations
                </p>
              </div>
            )}
          </div>
        </div>
      </div>
    </>
  );
}
