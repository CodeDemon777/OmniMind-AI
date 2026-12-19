export interface PromptVersion {
  id: string;
  template_id: string;
  version_number: number;
  system_prompt: string;
  user_template: string;
  variables: string[];
  provider: string;
  model: string;
  temperature: number;
  max_tokens: number;
  changelog: string | null;
  created_by: string | null;
  created_at: string;
}

export interface PromptTestRun {
  id: string;
  template_id: string;
  version_id: string;
  executed_by: string | null;
  variables_input: Record<string, string>;
  rendered_prompt: string;
  output_text: string;
  provider: string;
  model: string;
  prompt_tokens: number;
  completion_tokens: number;
  latency_ms: number;
  status: string;
  error_message: string | null;
  eval_score: number | null;
  eval_notes: string | null;
  created_at: string;
}

export interface PromptTemplate {
  id: string;
  organization_id: string;
  workspace_id: string;
  created_by: string | null;
  name: string;
  description: string | null;
  category: string;
  latest_version: number;
  created_at: string;
  updated_at: string;
}

export interface PromptTemplateDetail extends PromptTemplate {
  versions: PromptVersion[];
  test_runs: PromptTestRun[];
}

export interface PromptCompareResponse {
  template_id: string;
  variables: Record<string, string>;
  run_a: PromptTestRun;
  run_b: PromptTestRun;
}
