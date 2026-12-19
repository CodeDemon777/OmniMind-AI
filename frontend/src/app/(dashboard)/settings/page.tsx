"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import {
  AlertCircle,
  Building2,
  CheckCircle2,
  FolderKanban,
  KeyRound,
  Plus,
  ScrollText,
  Trash2,
  UserCheck,
  Users,
} from "lucide-react";
import { useAuth } from "@/components/providers/AuthProvider";
import { ApiError, authApi, orgApi, workspaceApi } from "@/lib/api";
import { cn, formatTime } from "@/lib/utils";
import type {
  APIKeyItem,
  AuditLogEntry,
  MemberRole,
  OrganizationMember,
} from "@/types/auth";

export default function SettingsPage() {
  const router = useRouter();
  const {
    user,
    organizations,
    activeOrg,
    workspaces,
    setActiveOrgId,
    refreshUser,
    refreshTenants,
  } = useAuth();

  const [notice, setNotice] = useState<{ type: "ok" | "err"; text: string } | null>(null);

  // Profile
  const [fullName, setFullName] = useState(user?.full_name || "");
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");

  // Org & Workspace creation
  const [newOrgName, setNewOrgName] = useState("");
  const [newOrgDesc, setNewOrgDesc] = useState("");
  const [newWsName, setNewWsName] = useState("");
  const [newWsDesc, setNewWsDesc] = useState("");

  // Members, API keys, Audit logs
  const [members, setMembers] = useState<OrganizationMember[]>([]);
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState<MemberRole>("analyst");
  const [apiKeys, setApiKeys] = useState<APIKeyItem[]>([]);
  const [newKeyName, setNewKeyName] = useState("");
  const [createdRawKey, setCreatedRawKey] = useState<string | null>(null);
  const [auditLogs, setAuditLogs] = useState<AuditLogEntry[]>([]);

  const isOrgAdmin =
    activeOrg?.role === "org_admin" || Boolean(user?.is_super_admin);

  useEffect(() => {
    setFullName(user?.full_name || "");
  }, [user?.full_name]);

  const loadOrgDetails = useCallback(async () => {
    try {
      const keys = await authApi.listApiKeys();
      setApiKeys(keys);
    } catch {
      setApiKeys([]);
    }

    if (!activeOrg) {
      setMembers([]);
      setAuditLogs([]);
      return;
    }

    try {
      const m = await orgApi.listMembers(activeOrg.id);
      setMembers(m);
    } catch {
      setMembers([]);
    }

    if (activeOrg.role === "org_admin" || user?.is_super_admin) {
      try {
        const logs = await orgApi.listAuditLogs(activeOrg.id);
        setAuditLogs(logs);
      } catch {
        setAuditLogs([]);
      }
    } else {
      setAuditLogs([]);
    }
  }, [activeOrg, user?.is_super_admin]);

  useEffect(() => {
    void loadOrgDetails();
  }, [loadOrgDetails]);

  const flash = (type: "ok" | "err", text: string) => {
    setNotice({ type, text });
  };

  const handleUpdateProfile = async (e: FormEvent) => {
    e.preventDefault();
    try {
      await authApi.updateProfile({ full_name: fullName });
      await refreshUser();
      flash("ok", "Profile updated.");
    } catch (err) {
      flash("err", err instanceof ApiError ? err.message : "Update failed.");
    }
  };

  const handleChangePassword = async (e: FormEvent) => {
    e.preventDefault();
    try {
      await authApi.changePassword({
        current_password: currentPassword,
        new_password: newPassword,
      });
      setCurrentPassword("");
      setNewPassword("");
      await refreshUser();
      router.push("/login");
    } catch (err) {
      flash("err", err instanceof ApiError ? err.message : "Password change failed.");
    }
  };

  const handleCreateOrg = async (e: FormEvent) => {
    e.preventDefault();
    try {
      const created = await orgApi.create({
        name: newOrgName,
        description: newOrgDesc || undefined,
      });
      setNewOrgName("");
      setNewOrgDesc("");
      await refreshTenants(created.id);
      flash("ok", `Organization "${created.name}" created.`);
    } catch (err) {
      flash("err", err instanceof ApiError ? err.message : "Could not create organization.");
    }
  };

  const handleCreateWorkspace = async (e: FormEvent) => {
    e.preventDefault();
    if (!activeOrg) return;
    try {
      const ws = await workspaceApi.create({
        organization_id: activeOrg.id,
        name: newWsName,
        description: newWsDesc || undefined,
      });
      setNewWsName("");
      setNewWsDesc("");
      await refreshTenants(activeOrg.id);
      await loadOrgDetails();
      flash("ok", `Workspace "${ws.name}" created.`);
    } catch (err) {
      flash("err", err instanceof ApiError ? err.message : "Could not create workspace.");
    }
  };

  const handleAddMember = async (e: FormEvent) => {
    e.preventDefault();
    if (!activeOrg) return;
    try {
      await orgApi.addMember(activeOrg.id, {
        email: inviteEmail,
        role: inviteRole,
      });
      setInviteEmail("");
      await loadOrgDetails();
      flash("ok", "Member added to organization.");
    } catch (err) {
      flash("err", err instanceof ApiError ? err.message : "Could not add member.");
    }
  };

  const handleRoleChange = async (memberId: string, role: MemberRole) => {
    if (!activeOrg) return;
    try {
      await orgApi.updateMemberRole(activeOrg.id, memberId, role);
      await loadOrgDetails();
      flash("ok", "Member role updated.");
    } catch (err) {
      flash("err", err instanceof ApiError ? err.message : "Could not update role.");
    }
  };

  const handleRemoveMember = async (memberId: string) => {
    if (!activeOrg) return;
    try {
      await orgApi.removeMember(activeOrg.id, memberId);
      await loadOrgDetails();
      flash("ok", "Member removed.");
    } catch (err) {
      flash("err", err instanceof ApiError ? err.message : "Could not remove member.");
    }
  };

  const handleCreateApiKey = async (e: FormEvent) => {
    e.preventDefault();
    if (!activeOrg) return;
    try {
      const created = await authApi.createApiKey({
        organization_id: activeOrg.id,
        name: newKeyName,
      });
      setNewKeyName("");
      setCreatedRawKey(created.raw_key);
      await loadOrgDetails();
      flash("ok", "API key created. Copy it now — it will not be shown again.");
    } catch (err) {
      flash("err", err instanceof ApiError ? err.message : "Could not create API key.");
    }
  };

  const handleRevokeKey = async (id: string) => {
    try {
      await authApi.revokeApiKey(id);
      await loadOrgDetails();
      flash("ok", "API key revoked.");
    } catch (err) {
      flash("err", err instanceof ApiError ? err.message : "Could not revoke API key.");
    }
  };

  return (
    <>
      <header className="sticky top-0 z-10 border-b border-borderSubtle bg-canvas/85 px-6 py-4 backdrop-blur-md lg:px-10">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-xl font-semibold tracking-tight text-slate-100">
              Settings, Multi-Tenancy &amp; RBAC
            </h1>
            <p className="mt-0.5 text-xs text-slate-400">
              Profile, organizations, workspaces, role-based access, API keys, and audit logs
            </p>
          </div>
          {organizations.length > 0 ? (
            <select
              value={activeOrg?.id || ""}
              onChange={(e) => setActiveOrgId(e.target.value)}
              className="rounded-lg border border-borderSubtle bg-surface px-3 py-2 text-xs text-slate-200 outline-none focus:border-accent"
            >
              {organizations.map((o) => (
                <option key={o.id} value={o.id}>
                  {o.name} ({o.role})
                </option>
              ))}
            </select>
          ) : null}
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
            <button
              onClick={() => setNotice(null)}
              className="text-slate-400 hover:text-white"
            >
              Dismiss
            </button>
          </div>
        ) : null}

        {/* Profile & Password */}
        <section className="grid gap-4 lg:grid-cols-2">
          <form
            onSubmit={handleUpdateProfile}
            className="rounded-2xl border border-borderSubtle bg-surface p-5 space-y-4"
          >
            <div className="flex items-center gap-2 text-sm font-semibold text-slate-100">
              <UserCheck className="h-4 w-4 text-accent" />
              User Profile
            </div>
            <div>
              <label className="mb-1 block text-xs text-slate-400">Email</label>
              <input
                disabled
                value={user?.email || ""}
                className="w-full rounded-xl border border-borderSubtle bg-canvas/50 px-3 py-2 text-xs text-slate-400"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs text-slate-400">Full name</label>
              <input
                required
                minLength={2}
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                className="w-full rounded-xl border border-borderSubtle bg-canvas px-3 py-2 text-xs text-slate-100 outline-none focus:border-accent"
              />
            </div>
            <button
              type="submit"
              className="rounded-xl bg-accent px-4 py-2 text-xs font-medium text-white hover:bg-blue-500"
            >
              Save Profile
            </button>
          </form>

          <form
            onSubmit={handleChangePassword}
            className="rounded-2xl border border-borderSubtle bg-surface p-5 space-y-4"
          >
            <div className="flex items-center gap-2 text-sm font-semibold text-slate-100">
              <KeyRound className="h-4 w-4 text-amber-400" />
              Change Password
            </div>
            <div>
              <label className="mb-1 block text-xs text-slate-400">Current password</label>
              <input
                type="password"
                required
                value={currentPassword}
                onChange={(e) => setCurrentPassword(e.target.value)}
                className="w-full rounded-xl border border-borderSubtle bg-canvas px-3 py-2 text-xs text-slate-100 outline-none focus:border-accent"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs text-slate-400">New password</label>
              <input
                type="password"
                required
                minLength={8}
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                placeholder="Min 8 chars, include letter & number"
                className="w-full rounded-xl border border-borderSubtle bg-canvas px-3 py-2 text-xs text-slate-100 outline-none focus:border-accent"
              />
            </div>
            <button
              type="submit"
              className="rounded-xl border border-amber-500/35 bg-amber-500/15 px-4 py-2 text-xs font-medium text-amber-200 hover:bg-amber-500/25"
            >
              Update Password &amp; Revoke Sessions
            </button>
          </form>
        </section>

        {/* Organizations & Workspaces */}
        <section className="grid gap-4 lg:grid-cols-2">
          <form
            onSubmit={handleCreateOrg}
            className="rounded-2xl border border-borderSubtle bg-surface p-5 space-y-4"
          >
            <div className="flex items-center gap-2 text-sm font-semibold text-slate-100">
              <Building2 className="h-4 w-4 text-blue-400" />
              Create Organization
            </div>
            <input
              required
              minLength={2}
              value={newOrgName}
              onChange={(e) => setNewOrgName(e.target.value)}
              placeholder="Organization name (e.g. Acme AI Labs)"
              className="w-full rounded-xl border border-borderSubtle bg-canvas px-3 py-2 text-xs text-slate-100 outline-none focus:border-accent"
            />
            <input
              value={newOrgDesc}
              onChange={(e) => setNewOrgDesc(e.target.value)}
              placeholder="Optional description"
              className="w-full rounded-xl border border-borderSubtle bg-canvas px-3 py-2 text-xs text-slate-100 outline-none focus:border-accent"
            />
            <button
              type="submit"
              className="inline-flex items-center gap-1.5 rounded-xl bg-accent px-4 py-2 text-xs font-medium text-white hover:bg-blue-500"
            >
              <Plus className="h-3.5 w-3.5" />
              Create Organization
            </button>
          </form>

          <form
            onSubmit={handleCreateWorkspace}
            className="rounded-2xl border border-borderSubtle bg-surface p-5 space-y-4"
          >
            <div className="flex items-center gap-2 text-sm font-semibold text-slate-100">
              <FolderKanban className="h-4 w-4 text-emerald-400" />
              Create Workspace {activeOrg ? `in ${activeOrg.name}` : ""}
            </div>
            <input
              required
              minLength={2}
              disabled={!activeOrg || !isOrgAdmin}
              value={newWsName}
              onChange={(e) => setNewWsName(e.target.value)}
              placeholder="Workspace name (e.g. Research)"
              className="w-full rounded-xl border border-borderSubtle bg-canvas px-3 py-2 text-xs text-slate-100 outline-none focus:border-accent disabled:opacity-50"
            />
            <input
              disabled={!activeOrg || !isOrgAdmin}
              value={newWsDesc}
              onChange={(e) => setNewWsDesc(e.target.value)}
              placeholder="Optional description"
              className="w-full rounded-xl border border-borderSubtle bg-canvas px-3 py-2 text-xs text-slate-100 outline-none focus:border-accent disabled:opacity-50"
            />
            <div className="flex items-center justify-between gap-2">
              <button
                type="submit"
                disabled={!activeOrg || !isOrgAdmin}
                className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-4 py-2 text-xs font-medium text-white hover:bg-emerald-500 disabled:opacity-50"
              >
                <Plus className="h-3.5 w-3.5" />
                Create Workspace
              </button>
              <span className="font-mono text-[11px] text-slate-400">
                {workspaces.length} active
              </span>
            </div>
          </form>
        </section>

        {/* Organization Members */}
        {activeOrg ? (
          <section className="rounded-2xl border border-borderSubtle bg-surface p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-2 text-sm font-semibold text-slate-100">
                <Users className="h-4 w-4 text-blue-400" />
                Organization Members ({activeOrg.name})
              </div>
              {isOrgAdmin ? (
                <form onSubmit={handleAddMember} className="flex flex-wrap items-center gap-2">
                  <input
                    type="email"
                    required
                    value={inviteEmail}
                    onChange={(e) => setInviteEmail(e.target.value)}
                    placeholder="existing-user@company.com"
                    className="rounded-lg border border-borderSubtle bg-canvas px-3 py-1.5 text-xs text-slate-100 outline-none focus:border-accent"
                  />
                  <select
                    value={inviteRole}
                    onChange={(e) => setInviteRole(e.target.value as MemberRole)}
                    className="rounded-lg border border-borderSubtle bg-canvas px-2.5 py-1.5 text-xs text-slate-200 outline-none"
                  >
                    <option value="viewer">viewer</option>
                    <option value="analyst">analyst</option>
                    <option value="org_admin">org_admin</option>
                  </select>
                  <button
                    type="submit"
                    className="rounded-lg bg-accent px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-500"
                  >
                    Add Member
                  </button>
                </form>
              ) : null}
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-borderSubtle text-slate-400">
                    <th className="py-2 pr-4 font-medium">Name</th>
                    <th className="py-2 pr-4 font-medium">Email</th>
                    <th className="py-2 pr-4 font-medium">Role</th>
                    {isOrgAdmin ? <th className="py-2 text-right font-medium">Actions</th> : null}
                  </tr>
                </thead>
                <tbody className="divide-y divide-borderSubtle/60">
                  {members.map((m) => (
                    <tr key={m.id}>
                      <td className="py-2.5 pr-4 font-medium text-slate-100">{m.full_name}</td>
                      <td className="py-2.5 pr-4 text-slate-400">{m.email}</td>
                      <td className="py-2.5 pr-4">
                        {isOrgAdmin ? (
                          <select
                            value={m.role}
                            onChange={(e) =>
                              void handleRoleChange(m.id, e.target.value as MemberRole)
                            }
                            className="rounded border border-borderSubtle bg-canvas px-2 py-1 font-mono text-[11px] text-slate-200"
                          >
                            <option value="viewer">viewer</option>
                            <option value="analyst">analyst</option>
                            <option value="org_admin">org_admin</option>
                          </select>
                        ) : (
                          <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-[11px] text-slate-300">
                            {m.role}
                          </span>
                        )}
                      </td>
                      {isOrgAdmin ? (
                        <td className="py-2.5 text-right">
                          <button
                            onClick={() => void handleRemoveMember(m.id)}
                            className="rounded p-1 text-slate-400 hover:bg-rose-500/15 hover:text-rose-300"
                            title="Remove member"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </td>
                      ) : null}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        ) : null}

        {/* API Keys */}
        <section className="rounded-2xl border border-borderSubtle bg-surface p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2 text-sm font-semibold text-slate-100">
              <KeyRound className="h-4 w-4 text-amber-400" />
              API Keys
            </div>
            {activeOrg && (activeOrg.role === "org_admin" || activeOrg.role === "analyst" || user?.is_super_admin) ? (
              <form onSubmit={handleCreateApiKey} className="flex items-center gap-2">
                <input
                  required
                  minLength={2}
                  value={newKeyName}
                  onChange={(e) => setNewKeyName(e.target.value)}
                  placeholder="Key label (e.g. Local CLI)"
                  className="rounded-lg border border-borderSubtle bg-canvas px-3 py-1.5 text-xs text-slate-100 outline-none focus:border-accent"
                />
                <button
                  type="submit"
                  className="rounded-lg bg-accent px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-500"
                >
                  Generate
                </button>
              </form>
            ) : null}
          </div>

          {createdRawKey ? (
            <div className="rounded-xl border border-amber-500/35 bg-amber-500/10 p-3 text-xs text-amber-200">
              <p className="font-medium">Copy your new API key (shown once):</p>
              <code className="mt-1 block break-all font-mono text-amber-100">
                {createdRawKey}
              </code>
            </div>
          ) : null}

          <div className="space-y-2">
            {apiKeys.length === 0 ? (
              <p className="text-xs text-slate-500">No API keys created yet.</p>
            ) : (
              apiKeys.map((k) => (
                <div
                  key={k.id}
                  className="flex items-center justify-between rounded-xl border border-borderSubtle bg-canvas/50 px-3.5 py-2.5 text-xs"
                >
                  <div>
                    <p className="font-medium text-slate-100">{k.name}</p>
                    <p className="font-mono text-[11px] text-slate-400">
                      {k.key_prefix}… · {k.is_active ? "active" : "revoked"}
                    </p>
                  </div>
                  {k.is_active ? (
                    <button
                      onClick={() => void handleRevokeKey(k.id)}
                      className="rounded-lg border border-rose-500/30 px-2.5 py-1 text-[11px] text-rose-300 hover:bg-rose-500/15"
                    >
                      Revoke
                    </button>
                  ) : null}
                </div>
              ))
            )}
          </div>
        </section>

        {/* Audit Logs */}
        {isOrgAdmin && activeOrg ? (
          <section className="rounded-2xl border border-borderSubtle bg-surface p-5 space-y-4">
            <div className="flex items-center gap-2 text-sm font-semibold text-slate-100">
              <ScrollText className="h-4 w-4 text-emerald-400" />
              Organization Audit Logs
            </div>
            {auditLogs.length === 0 ? (
              <p className="text-xs text-slate-500">No audit events recorded yet.</p>
            ) : (
              <div className="max-h-72 overflow-y-auto divide-y divide-borderSubtle/60 text-xs">
                {auditLogs.map((log) => (
                  <div key={log.id} className="flex flex-wrap items-center justify-between gap-2 py-2.5">
                    <div>
                      <span className="font-mono font-medium text-blue-300">{log.action}</span>
                      <span className="ml-2 text-slate-400">
                        {log.resource_type}
                        {log.resource_id ? ` · ${log.resource_id.slice(0, 8)}…` : ""}
                      </span>
                    </div>
                    <span className="font-mono text-[11px] text-slate-500">
                      {formatTime(log.created_at)}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </section>
        ) : null}
      </div>
    </>
  );
}
