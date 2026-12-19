export interface WorkflowNode {
  node_key: string;
  node_type: string;
  label: string;
  config: Record<string, unknown>;
  position_index: number;
}

export interface WorkflowEdge {
  source_key: string;
  target_key: string;
  condition_label: string | null;
}

export interface WorkflowTemplateInfo {
  id: string;
  name: string;
  description: string;
  nodes: WorkflowNode[];
  edges: WorkflowEdge[];
}

export interface WorkflowStep {
  id: string;
  node_key: string;
  node_type: string;
  label: string;
  status: string;
  output_data: Record<string, unknown>;
  latency_ms: number;
  created_at: string;
}

export interface WorkflowRun {
  id: string;
  workflow_id: string;
  organization_id: string;
  workspace_id: string;
  input_payload: Record<string, unknown>;
  current_node_key: string | null;
  status: string;
  retry_count: number;
  final_output: string | null;
  error_message: string | null;
  started_at: string;
  completed_at: string | null;
  created_at: string;
  steps: WorkflowStep[];
}

export interface Workflow {
  id: string;
  organization_id: string;
  workspace_id: string;
  name: string;
  description: string | null;
  status: string;
  created_at: string;
  updated_at: string;
}

export interface WorkflowDetail extends Workflow {
  nodes: WorkflowNode[];
  edges: WorkflowEdge[];
  runs: WorkflowRun[];
}

export interface ApprovalRequest {
  id: string;
  workflow_run_id: string;
  organization_id: string;
  workspace_id: string;
  node_key: string;
  title: string;
  summary: string;
  status: string;
  decided_by: string | null;
  decision_note: string | null;
  decided_at: string | null;
  created_at: string;
}
