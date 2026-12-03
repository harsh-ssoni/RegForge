export type ImpactStatus = "queued" | "running" | "completed" | "failed";
export type ObligationStatus = "at_risk" | "co_changed" | "removed";
export type Confidence = "local" | "import" | "self" | "name_match" | "resolved";

export interface ImpactStats {
  files_changed: number;
  atomic_changes: number;
  change_labels: Record<string, number>;
  obligations: number;
  at_risk: number;
  co_changed: number;
  removed: number;
  affected_tests: number;
  covering_tests: number;
  warnings?: number;
}

export interface ImpactFile {
  path: string;
  previous_path: string | null;
  status: string;
  additions: number;
  deletions: number;
  language: string | null;
  analyzed: boolean;
  is_test: boolean;
  hunks: { old_start: number; old_lines: number; new_start: number; new_lines: number }[];
  change_ids: string[];
}

export interface AtomicChange {
  change_id: string;
  label: string;
  label_name: string;
  file_path: string;
  block_id: string;
  qualname: string;
  kind: string;
  start_line: number;
  end_line: number;
  side: "head" | "base";
  escaping: boolean;
  details: string[];
  before: string | null;
  after: string | null;
  member: string | null;
}

export interface Cause {
  change_id: string;
  relation: string;
  explanation: string;
  evidence_lines: number[];
  confidence: Confidence;
}

export interface Obligation {
  obligation_id: string;
  block_id: string;
  file_path: string;
  qualname: string;
  kind: string;
  start_line: number;
  end_line: number;
  exists_in_head: boolean;
  status: ObligationStatus;
  is_test: boolean;
  causes: Cause[];
  priority: number;
}

export interface TestLink {
  change_id: string;
  test_block_id: string;
  file_path: string;
  qualname: string;
  start_line: number;
  hops: number;
}

export interface ImpactResult {
  base_sha: string | null;
  head_sha: string | null;
  stats: ImpactStats;
  files: ImpactFile[];
  changes: AtomicChange[];
  obligations: Obligation[];
  edges: { source: string; target: string; relation: string; confidence: Confidence }[];
  test_links: TestLink[];
  warnings: string[];
}

export interface ImpactSummary {
  id: number;
  project_id: number;
  head_sha: string;
  base_sha: string | null;
  requested_base_sha: string | null;
  source: string;
  pull_request_number: number | null;
  status: ImpactStatus;
  stage: string | null;
  summary: ImpactStats | null;
  failure_reason: string | null;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
}

export interface ImpactDetail extends ImpactSummary {
  result: ImpactResult | null;
}

export interface ReviewCommit {
  sha: string;
  message: string;
  author: string;
  avatar_url?: string | null;
  created_at: string;
  html_url?: string | null;
}
