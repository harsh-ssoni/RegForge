export type RunStatus = "queued" | "running" | "completed" | "failed";

export type Outcome =
  | "regression"
  | "suspected_bug"
  | "behaviour_changed"
  | "flaky"
  | "new_behaviour"
  | "fails_both"
  | "stable"
  | "passes"
  | "not_run";

export type ResultKind = "passed" | "skipped" | "assertion" | "exception" | "timeout" | "absent" | "env" | "missing";

export interface TestTarget {
  target_id: string;
  block_id: string;
  file_path: string;
  qualname: string;
  kind: string;
  start_line: number;
  end_line: number;
  role: "changed" | "dependent";
  reason: string;
  priority: number;
  change_ids: string[];
  labels: string[];
  is_new: boolean;
  language: "python" | "javascript" | "typescript" | null;
  supported: boolean;
  unsupported_reason: string | null;
  default_selected?: boolean;
}

export interface CandidatesResponse {
  impact_id: number;
  head_sha: string;
  base_sha: string | null;
  candidates: TestTarget[];
  max_targets: number;
}

export interface SideResult {
  kind: ResultKind;
  message: string;
  duration: number;
}

export interface TestCase {
  name: string;
  head: SideResult | null;
  base: SideResult | null;
  outcome: Outcome;
  confirmed: boolean;
}

export interface GeneratedTest {
  target_id: string;
  target: TestTarget;
  language: string;
  run_root: string;
  test_path: string;
  code: string;
  attempts: number;
  repaired: boolean;
  suspected_bug: string | null;
  generation_error: string | null;
  problems: string[];
  cases: TestCase[];
  outcome: Outcome;
  head_log: string;
  base_log: string;
}

export interface TestRunStats {
  targets: number;
  generated: number;
  cases: number;
  outcomes: Partial<Record<Outcome, number>>;
  case_outcomes: Partial<Record<Outcome, number>>;
  matrix: Partial<Record<"pass_pass" | "pass_fail" | "fail_pass" | "fail_fail" | "absent_pass" | "absent_fail", number>>;
  regressions: number;
  suspected_bugs: number;
  behaviour_changes: number;
  stable: number;
  not_run: number;
  repaired: number;
}

export interface TestRunResult {
  has_base: boolean;
  head_sha: string;
  base_sha: string | null;
  environments: { language: string; run_root: string; image: string | null; status: "ready" | "failed"; detail: string }[];
  tests: GeneratedTest[];
  stats: TestRunStats;
  warnings: string[];
}

export interface TestRunSummary {
  id: number;
  project_id: number;
  impact_analysis_id: number;
  head_sha: string;
  base_sha: string | null;
  target_ids: string[] | null;
  status: RunStatus;
  stage: string | null;
  progress: { done: number; total: number; label: string } | null;
  summary: TestRunStats | null;
  failure_reason: string | null;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
}

export interface TestRunDetail extends TestRunSummary {
  result: TestRunResult | null;
}
