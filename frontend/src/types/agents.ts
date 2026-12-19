export interface ToolInfo {
  id: string;
  name: string;
  description: string;
  sensitive: boolean;
}

export interface AgentExecutionLog {
  node: string;
  tool?: string;
  status: string;
  detail?: string;
  planned_tools?: string[];
  output?: Record<string, unknown>;
  timestamp?: string;
}

export interface AgentRun {
  id: string;
  agent_id: string;
  organization_id: string;
  workspace_id: string;
  triggered_by: string | null;
  task_input: string;
  status: "running" | "awaiting_approval" | "completed" | "rejected" | "failed";
  steps_executed: number;
  execution_logs: AgentExecutionLog[];
  pending_action: { tool_id: string; tool_name: string; reason: string } | null;
  final_output: string | null;
  error_message: string | null;
  latency_ms: number;
  approved_by: string | null;
  approval_note: string | null;
  started_at: string;
  completed_at: string | null;
  created_at: string;
}

export interface Agent {
  id: string;
  organization_id: string;
  workspace_id: string;
  created_by: string | null;
  name: string;
  role_type: string;
  description: string | null;
  system_instructions: string;
  provider: string;
  model: string;
  allowed_tools: string[];
  max_steps: number;
  require_approval: boolean;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface AgentDetail extends Agent {
  runs: AgentRun[];
}
