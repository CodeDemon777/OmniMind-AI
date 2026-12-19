export interface ColumnProfile {
  name: string;
  dtype: string;
  missing_count: number;
  missing_pct: number;
  unique_count: number;
  top_values: Array<{ value: string; count: number }>;
  stats?: {
    min: number;
    max: number;
    mean: number;
    median: number;
    std: number;
    sum: number;
    outliers: number;
  };
}

export interface DatasetProfile {
  row_count: number;
  column_count: number;
  duplicate_row_count: number;
  outlier_count: number;
  headers: string[];
  columns: ColumnProfile[];
  numeric_columns: string[];
  correlations: Array<{ column: string; values: Record<string, number | null> }>;
  preview_rows: Array<Record<string, string>>;
}

export interface DatasetItem {
  id: string;
  organization_id: string;
  workspace_id: string;
  name: string;
  filename: string;
  file_type: string;
  file_size_bytes: number;
  row_count: number;
  column_count: number;
  duplicate_row_count: number;
  has_cleaned_version: boolean;
  status: string;
  created_at: string;
  updated_at: string;
}

export interface DatasetDetail extends DatasetItem {
  profile_json: DatasetProfile;
}

export interface AskDatasetResponse {
  dataset_id: string;
  question: string;
  answer: string;
  provider: string;
  model: string;
  latency_ms: number;
}
