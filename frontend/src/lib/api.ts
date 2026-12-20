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
import type {
  ChatMessageItem,
  Conversation,
  ConversationDetail,
  ModelInfo,
  ProviderStatus,
  UsageSummary,
} from "@/types/chat";
import type {
  DocumentDetail,
  DocumentItem,
  KnowledgeQueryResponse,
  KnowledgeSearchResponse,
} from "@/types/knowledge";
import type {
  PromptCompareResponse,
  PromptTemplate,
  PromptTemplateDetail,
  PromptTestRun,
  PromptVersion,
} from "@/types/prompts";
import type {
  Agent,
  AgentDetail,
  AgentRun,
  ToolInfo,
} from "@/types/agents";
import type {
  ApprovalRequest,
  Workflow,
  WorkflowDetail,
  WorkflowRun,
  WorkflowTemplateInfo,
} from "@/types/workflows";
import type {
  AskDatasetResponse,
  DatasetDetail,
  DatasetItem,
} from "@/types/datasets";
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
    // Skip refresh when no CSRF cookie is present (unauthenticated visitor on public pages).
    if (!csrf) return false;
    const res = await fetch("/api/v1/auth/refresh", {
      method: "POST",
      credentials: "include",
      headers: { "X-CSRF-Token": csrf },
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

export const modelsApi = {
  listProviders: () => apiFetch<ProviderStatus[]>("/api/v1/models/providers"),
  listModels: () => apiFetch<ModelInfo[]>("/api/v1/models"),
};

export const chatApi = {
  listConversations: (workspaceId: string) =>
    apiFetch<Conversation[]>(
      `/api/v1/chat/conversations?workspace_id=${encodeURIComponent(workspaceId)}`
    ),
  createConversation: (payload: {
    workspace_id: string;
    title?: string;
    provider?: string;
    model?: string;
    system_prompt?: string;
  }) =>
    apiFetch<Conversation>("/api/v1/chat/conversations", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getConversation: (conversationId: string) =>
    apiFetch<ConversationDetail>(`/api/v1/chat/conversations/${conversationId}`),
  updateConversation: (
    conversationId: string,
    payload: { title?: string; provider?: string; model?: string; system_prompt?: string }
  ) =>
    apiFetch<Conversation>(`/api/v1/chat/conversations/${conversationId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteConversation: (conversationId: string) =>
    apiFetch<void>(`/api/v1/chat/conversations/${conversationId}`, {
      method: "DELETE",
    }),
  getUsage: (workspaceId: string) =>
    apiFetch<UsageSummary>(
      `/api/v1/chat/usage?workspace_id=${encodeURIComponent(workspaceId)}`
    ),
};

export const knowledgeApi = {
  listDocuments: (workspaceId: string) =>
    apiFetch<DocumentItem[]>(
      `/api/v1/documents?workspace_id=${encodeURIComponent(workspaceId)}`
    ),
  getDocument: (documentId: string) =>
    apiFetch<DocumentDetail>(`/api/v1/documents/${documentId}`),
  uploadDocument: async (workspaceId: string, file: File, title?: string) => {
    const formData = new FormData();
    formData.append("workspace_id", workspaceId);
    if (title?.trim()) formData.append("title", title.trim());
    formData.append("file", file);

    const csrf = getCsrfToken();
    const headers: Record<string, string> = {};
    if (csrf) headers["X-CSRF-Token"] = csrf;

    const response = await fetch("/api/v1/documents", {
      method: "POST",
      credentials: "include",
      headers,
      body: formData,
    });
    if (!response.ok) {
      throw new ApiError(await parseErrorMessage(response), response.status);
    }
    return (await response.json()) as DocumentItem;
  },
  deleteDocument: (documentId: string) =>
    apiFetch<void>(`/api/v1/documents/${documentId}`, { method: "DELETE" }),
  search: (payload: { workspace_id: string; query: string; top_k?: number }) =>
    apiFetch<KnowledgeSearchResponse>("/api/v1/knowledge/search", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  query: (payload: {
    workspace_id: string;
    question: string;
    top_k?: number;
    provider?: string;
    model?: string;
  }) =>
    apiFetch<KnowledgeQueryResponse>("/api/v1/knowledge/query", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
};

export const promptsApi = {
  list: (workspaceId: string) =>
    apiFetch<PromptTemplate[]>(
      `/api/v1/prompts?workspace_id=${encodeURIComponent(workspaceId)}`
    ),
  get: (templateId: string) =>
    apiFetch<PromptTemplateDetail>(`/api/v1/prompts/${templateId}`),
  create: (payload: {
    workspace_id: string;
    name: string;
    description?: string;
    category?: string;
    system_prompt: string;
    user_template: string;
    provider: string;
    model: string;
    temperature: number;
    max_tokens: number;
    changelog?: string;
  }) =>
    apiFetch<PromptTemplateDetail>("/api/v1/prompts", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  delete: (templateId: string) =>
    apiFetch<void>(`/api/v1/prompts/${templateId}`, { method: "DELETE" }),
  createVersion: (
    templateId: string,
    payload: {
      system_prompt: string;
      user_template: string;
      provider: string;
      model: string;
      temperature: number;
      max_tokens: number;
      changelog?: string;
    }
  ) =>
    apiFetch<PromptVersion>(`/api/v1/prompts/${templateId}/versions`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  test: (
    templateId: string,
    payload: {
      version_id?: string;
      variables: Record<string, string>;
      provider?: string;
      model?: string;
    }
  ) =>
    apiFetch<PromptTestRun>(`/api/v1/prompts/${templateId}/test`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  compare: (
    templateId: string,
    payload: {
      version_a_id: string;
      version_b_id: string;
      variables: Record<string, string>;
    }
  ) =>
    apiFetch<PromptCompareResponse>(`/api/v1/prompts/${templateId}/compare`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  scoreRun: (runId: string, payload: { eval_score: number; eval_notes?: string }) =>
    apiFetch<PromptTestRun>(`/api/v1/prompts/runs/${runId}/score`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
};

export const agentsApi = {
  listTools: () => apiFetch<ToolInfo[]>("/api/v1/agents/tools"),
  list: (workspaceId: string) =>
    apiFetch<Agent[]>(`/api/v1/agents?workspace_id=${encodeURIComponent(workspaceId)}`),
  get: (agentId: string) => apiFetch<AgentDetail>(`/api/v1/agents/${agentId}`),
  create: (payload: {
    workspace_id: string;
    name: string;
    role_type: string;
    description?: string;
    system_instructions: string;
    provider: string;
    model: string;
    allowed_tools: string[];
    max_steps: number;
    require_approval: boolean;
  }) =>
    apiFetch<Agent>("/api/v1/agents", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  delete: (agentId: string) =>
    apiFetch<void>(`/api/v1/agents/${agentId}`, { method: "DELETE" }),
  startRun: (agentId: string, taskInput: string) =>
    apiFetch<AgentRun>(`/api/v1/agents/${agentId}/runs`, {
      method: "POST",
      body: JSON.stringify({ task_input: taskInput }),
    }),
  decideApproval: (runId: string, approved: boolean, note?: string) =>
    apiFetch<AgentRun>(`/api/v1/agents/runs/${runId}/approve`, {
      method: "POST",
      body: JSON.stringify({ approved, note }),
    }),
};

export const workflowsApi = {
  listTemplates: () => apiFetch<WorkflowTemplateInfo[]>("/api/v1/workflows/templates"),
  list: (workspaceId: string) =>
    apiFetch<Workflow[]>(
      `/api/v1/workflows?workspace_id=${encodeURIComponent(workspaceId)}`
    ),
  get: (workflowId: string) => apiFetch<WorkflowDetail>(`/api/v1/workflows/${workflowId}`),
  createFromTemplate: (workspaceId: string, templateId: string, name?: string) =>
    apiFetch<WorkflowDetail>("/api/v1/workflows/from-template", {
      method: "POST",
      body: JSON.stringify({ workspace_id: workspaceId, template_id: templateId, name }),
    }),
  delete: (workflowId: string) =>
    apiFetch<void>(`/api/v1/workflows/${workflowId}`, { method: "DELETE" }),
  startRun: (workflowId: string, topic: string) =>
    apiFetch<WorkflowRun>(`/api/v1/workflows/${workflowId}/runs`, {
      method: "POST",
      body: JSON.stringify({ topic }),
    }),
  listApprovals: (workspaceId: string) =>
    apiFetch<ApprovalRequest[]>(
      `/api/v1/workflows/approvals?workspace_id=${encodeURIComponent(workspaceId)}`
    ),
  decideApproval: (approvalId: string, approved: boolean, note?: string) =>
    apiFetch<ApprovalRequest>(`/api/v1/workflows/approvals/${approvalId}/decide`, {
      method: "POST",
      body: JSON.stringify({ approved, note }),
    }),
};

export const datasetsApi = {
  list: (workspaceId: string) =>
    apiFetch<DatasetItem[]>(
      `/api/v1/datasets?workspace_id=${encodeURIComponent(workspaceId)}`
    ),
  get: (datasetId: string) => apiFetch<DatasetDetail>(`/api/v1/datasets/${datasetId}`),
  upload: async (workspaceId: string, file: File, name?: string) => {
    const formData = new FormData();
    formData.append("workspace_id", workspaceId);
    if (name?.trim()) formData.append("name", name.trim());
    formData.append("file", file);

    const csrf = getCsrfToken();
    const headers: Record<string, string> = {};
    if (csrf) headers["X-CSRF-Token"] = csrf;

    const response = await fetch("/api/v1/datasets", {
      method: "POST",
      credentials: "include",
      headers,
      body: formData,
    });
    if (!response.ok) {
      throw new ApiError(await parseErrorMessage(response), response.status);
    }
    return (await response.json()) as DatasetDetail;
  },
  clean: (
    datasetId: string,
    payload: { drop_duplicates: boolean; fill_missing: "none" | "mean_mode" | "drop_rows" }
  ) =>
    apiFetch<DatasetDetail>(`/api/v1/datasets/${datasetId}/clean`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  ask: (datasetId: string, question: string) =>
    apiFetch<AskDatasetResponse>(`/api/v1/datasets/${datasetId}/ask`, {
      method: "POST",
      body: JSON.stringify({ question }),
    }),
  delete: (datasetId: string) =>
    apiFetch<void>(`/api/v1/datasets/${datasetId}`, { method: "DELETE" }),
};

export interface StreamHandlers {
  onMeta?: (payload: {
    conversation_id: string;
    title: string;
    provider: string;
    model: string;
    user_message: ChatMessageItem;
  }) => void;
  onDelta?: (text: string) => void;
  onDone?: (assistantMessage: ChatMessageItem) => void;
  onError?: (message: string) => void;
}

export async function streamChatMessage(
  conversationId: string,
  payload: {
    content: string;
    provider?: string;
    model?: string;
    temperature?: number;
    use_guardrails?: boolean;
    redact_pii?: boolean;
  },
  handlers: StreamHandlers,
  signal?: AbortSignal
): Promise<void> {
  const csrf = getCsrfToken();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    Accept: "text/event-stream",
  };
  if (csrf) headers["X-CSRF-Token"] = csrf;

  const response = await fetch(`/api/v1/chat/conversations/${conversationId}/stream`, {
    method: "POST",
    headers,
    credentials: "include",
    body: JSON.stringify(payload),
    signal,
  });

  if (!response.ok || !response.body) {
    throw new ApiError(await parseErrorMessage(response), response.status);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    const blocks = buffer.split("\n\n");
    buffer = blocks.pop() || "";

    for (const block of blocks) {
      let eventName = "";
      let dataRaw = "";
      for (const line of block.split("\n")) {
        if (line.startsWith("event: ")) {
          eventName = line.slice(7).trim();
        } else if (line.startsWith("data: ")) {
          dataRaw += line.slice(6).trim();
        }
      }
      if (!eventName || !dataRaw) continue;
      const data = JSON.parse(dataRaw);
      if (eventName === "meta") handlers.onMeta?.(data);
      else if (eventName === "delta") handlers.onDelta?.(data.content || "");
      else if (eventName === "done") handlers.onDone?.(data.assistant_message);
      else if (eventName === "error") handlers.onError?.(data.detail || "Stream error");
    }
  }
}
