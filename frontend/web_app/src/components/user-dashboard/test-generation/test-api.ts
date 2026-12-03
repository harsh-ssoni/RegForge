import { API_URL, options, parseResponse } from "../code-review/impact-api";
import type { CandidatesResponse, TestRunDetail, TestRunSummary } from "./types";

export async function getCandidates(projectId: number, impactId: number): Promise<CandidatesResponse> {
  return parseResponse(
    await fetch(`${API_URL}/api/projects/${projectId}/test-runs/candidates?impact_id=${impactId}`, options),
  );
}

export async function listTestRuns(projectId: number, impactId?: number): Promise<TestRunSummary[]> {
  const query = impactId ? `?impact_id=${impactId}` : "";
  return parseResponse(await fetch(`${API_URL}/api/projects/${projectId}/test-runs${query}`, options));
}

export async function getTestRun(projectId: number, runId: number): Promise<TestRunDetail> {
  return parseResponse(await fetch(`${API_URL}/api/projects/${projectId}/test-runs/${runId}`, options));
}

export async function requestTestRun(
  projectId: number,
  impactId: number,
  targetIds: string[],
): Promise<TestRunSummary & { reused: boolean }> {
  return parseResponse(
    await fetch(`${API_URL}/api/projects/${projectId}/test-runs`, {
      ...options,
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ impact_id: impactId, target_ids: targetIds }),
    }),
  );
}
