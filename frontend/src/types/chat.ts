export interface ModelInfo {
  id: string;
  name: string;
  provider: string;
  description: string;
  is_local: boolean;
}

export interface ProviderStatus {
  id: string;
  name: string;
  available: boolean;
  configured: boolean;
  is_local: boolean;
  is_simulator: boolean;
  detail: string;
  models: ModelInfo[];
}

export interface ChatMessageItem {
  id: string;
  conversation_id: string;
  role: "system" | "user" | "assistant";
  content: string;
  provider: string | null;
  model: string | null;
  prompt_tokens: number;
  completion_tokens: number;
  latency_ms: number | null;
  error: string | null;
  created_at: string;
}

export interface Conversation {
  id: string;
  organization_id: string;
  workspace_id: string;
  user_id: string;
  title: string;
  provider: string;
  model: string;
  system_prompt: string | null;
  created_at: string;
  updated_at: string;
}

export interface ConversationDetail extends Conversation {
  messages: ChatMessageItem[];
}

export interface UsageSummary {
  workspace_id: string;
  total_requests: number;
  successful_requests: number;
  error_requests: number;
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  avg_latency_ms: number;
}
