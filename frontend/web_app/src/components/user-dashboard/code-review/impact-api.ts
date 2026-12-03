import type { ImpactDetail, ImpactSummary, ReviewCommit } from "./types";

export const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8001";

export async function parseResponse<T>(response: Response): Promise<T> {
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = data?.detail;
    throw new Error(typeof detail === "string" ? detail : `Request failed (${response.status})`);
  }
  return data as T;
}

export const options: RequestInit = { credentials: "include", cache: "no-store" };

export async function listImpacts(projectId: number): Promise<ImpactSummary[]> {
  return parseResponse(await fetch(`${API_URL}/api/projects/${projectId}/impact`, options));
}

export async function getImpact(projectId: number, impactId: number): Promise<ImpactDetail> {
  return parseResponse(await fetch(`${API_URL}/api/projects/${projectId}/impact/${impactId}`, options));
}

export async function requestImpact(
  projectId: number,
  headSha: string,
  { baseSha, force = false }: { baseSha?: string | null; force?: boolean } = {},
): Promise<ImpactSummary & { reused: boolean }> {
  return parseResponse(
    await fetch(`${API_URL}/api/projects/${projectId}/impact`, {
      ...options,
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ head_sha: headSha, base_sha: baseSha || null, force }),
    }),
  );
}

export async function listCommits(projectId: number): Promise<ReviewCommit[]> {
  const data = await parseResponse<{ commits?: ReviewCommit[] } | ReviewCommit[]>(
    await fetch(`${API_URL}/api/projects/${projectId}/commits`, options),
  );
  return Array.isArray(data) ? data : data.commits ?? [];
}
