import { getCsrfToken } from "@/lib/auth";
import type {
  APIKeyCreated,
  APIKeyItem,
  AuditLogEntry,
  AuthResponse,
  MemberRole,
  Organization,
  OrganizationMember,
  User,
  Workspace,
} from "@/types/auth";
import type { ReadinessResponse } from "@/types/health";

export const API_DOCS_URL =
  (process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") || "http://localhost:8000") +
  "/docs";

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

async function parseErrorMessage(response: Response): Promise<string> {
  try {
    const body = await response.json();
    if (typeof body?.detail === "string") return body.detail;
    if (Array.isArray(body?.detail) && body.detail[0]?.msg) {
      return body.detail[0].msg;
    }
  } catch {
    // ignore JSON parse failure
  }
  return `Request failed with HTTP ${response.status}`;
}

export async function apiFetch<T>(
  path: string,
  options: RequestInit = {},
  retryOn401 = true
): Promise<T> {
  const method = (options.method || "GET").toUpperCase();
  const headers = new Headers(options.headers || {});
  if (options.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (!["GET", "HEAD", "OPTIONS"].includes(method)) {
    const csrf = getCsrfToken();
    if (csrf && !headers.has("X-CSRF-Token")) {
      headers.set("X-CSRF-Token", csrf);
    }
  }

  const response = await fetch(path, {
    ...options,
    method,
    headers,
    credentials: "include",
    cache: "no-store",
  });

  if (
    response.status === 401 &&
    retryOn401 &&
    !path.startsWith("/api/v1/auth/login") &&
    !path.startsWith("/api/v1/auth/register") &&
    !path.startsWith("/api/v1/auth/refresh")
  ) {
    const refreshed = await tryRefreshSession();
    if (refreshed) {
      return apiFetch<T>(path, options, false);
    }
  }

  if (!response.ok) {
    throw new ApiError(await parseErrorMessage(response), response.status);
  }
  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

async function tryRefreshSession(): Promise<boolean> {
  try {
    const csrf = getCsrfToken();
    const res = await fetch("/api/v1/auth/refresh", {
      method: "POST",
      credentials: "include",
      headers: csrf ? { "X-CSRF-Token": csrf } : {},
    });
    return res.ok;
  } catch {
    return false;
  }
}

export async function fetchReadiness(): Promise<{
  data: ReadinessResponse | null;
  latencyMs: number;
  error: string | null;
}> {
  const start = performance.now();
  try {
    const response = await fetch("/api/v1/health/ready", {
      cache: "no-store",
    });
    const latencyMs = Math.round(performance.now() - start);
    const data = (await response.json()) as ReadinessResponse;
    return {
      data,
      latencyMs,
      error: response.ok ? null : `Backend returned HTTP ${response.status}`,
    };
  } catch (err) {
    const latencyMs = Math.round(performance.now() - start);
    return {
      data: null,
      latencyMs,
      error: err instanceof Error ? err.message : "Unable to reach FastAPI backend.",
    };
  }
}

// Auth API
export const authApi = {
  register: (payload: { email: string; full_name: string; password: string }) =>
    apiFetch<AuthResponse>("/api/v1/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  login: (payload: { email: string; password: string }) =>
    apiFetch<AuthResponse>("/api/v1/auth/login", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  logout: () => apiFetch<void>("/api/v1/auth/logout", { method: "POST" }),
  me: () => apiFetch<User>("/api/v1/auth/me"),
  updateProfile: (payload: { full_name: string }) =>
    apiFetch<User>("/api/v1/auth/me", {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  changePassword: (payload: { current_password: string; new_password: string }) =>
    apiFetch<void>("/api/v1/auth/change-password", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listApiKeys: () => apiFetch<APIKeyItem[]>("/api/v1/auth/api-keys"),
  createApiKey: (payload: { organization_id: string; name: string }) =>
    apiFetch<APIKeyCreated>("/api/v1/auth/api-keys", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  revokeApiKey: (id: string) =>
    apiFetch<void>(`/api/v1/auth/api-keys/${id}`, { method: "DELETE" }),
};

// Organizations & Workspaces API
export const orgApi = {
  list: () => apiFetch<Organization[]>("/api/v1/organizations"),
  create: (payload: { name: string; description?: string }) =>
    apiFetch<Organization>("/api/v1/organizations", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listMembers: (orgId: string) =>
    apiFetch<OrganizationMember[]>(`/api/v1/organizations/${orgId}/members`),
  addMember: (orgId: string, payload: { email: string; role: MemberRole }) =>
    apiFetch<OrganizationMember>(`/api/v1/organizations/${orgId}/members`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateMemberRole: (orgId: string, memberId: string, role: MemberRole) =>
    apiFetch<OrganizationMember>(
      `/api/v1/organizations/${orgId}/members/${memberId}`,
      {
        method: "PATCH",
        body: JSON.stringify({ role }),
      }
    ),
  removeMember: (orgId: string, memberId: string) =>
    apiFetch<void>(`/api/v1/organizations/${orgId}/members/${memberId}`, {
      method: "DELETE",
    }),
  listAuditLogs: (orgId: string) =>
    apiFetch<AuditLogEntry[]>(`/api/v1/organizations/${orgId}/audit-logs?limit=50`),
};

export const workspaceApi = {
  list: (organizationId: string) =>
    apiFetch<Workspace[]>(
      `/api/v1/workspaces?organization_id=${encodeURIComponent(organizationId)}`
    ),
  create: (payload: { organization_id: string; name: string; description?: string }) =>
    apiFetch<Workspace>("/api/v1/workspaces", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
};
