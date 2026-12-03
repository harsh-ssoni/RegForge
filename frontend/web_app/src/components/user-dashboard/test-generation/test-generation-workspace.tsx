"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { FlaskConical, FolderGit2, GitCommitHorizontal, History, Loader2, Plus } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { SelectMenu } from "@/components/ui/select-menu";
import { useDashboardData } from "@/components/user-dashboard/dashboard-data-provider";

import { getImpact, listCommits, listImpacts, requestImpact } from "../code-review/impact-api";
import { relativeTime, shortSha } from "../code-review/presentation";
import type { ImpactDetail, ImpactSummary, ReviewCommit } from "../code-review/types";
import { OUTCOME_META } from "./presentation";
import { TargetPicker } from "./target-picker";
import { getCandidates, getTestRun, listTestRuns, requestTestRun } from "./test-api";
import { TestRunReport } from "./test-run-report";
import type { CandidatesResponse, TestRunDetail, TestRunSummary } from "./types";

const POLL_MS = 2500;
const ACTIVE = new Set(["queued", "running"]);

function usePolling<T extends { status: string }>(
  load: (() => Promise<T>) | null,
  onData: (data: T) => void,
  onError: (message: string) => void,
) {
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  useEffect(() => {
    if (!load) return;
    let cancelled = false;
    const tick = async () => {
      try {
        const data = await load();
        if (cancelled) return;
        onData(data);
        if (ACTIVE.has(data.status)) timer.current = setTimeout(tick, POLL_MS);
      } catch (reason) {
        if (!cancelled) onError(reason instanceof Error ? reason.message : "Request failed.");
      }
    };
    void tick();
    return () => {
      cancelled = true;
      if (timer.current) clearTimeout(timer.current);
    };
  }, [load]); // eslint-disable-line react-hooks/exhaustive-deps
}

export function TestGenerationWorkspace({ username }: { username: string }) {
  const { projects, loading: projectsLoading } = useDashboardData();
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();

  const projectId = Number(searchParams.get("project")) || projects[0]?.id || null;
  const impactId = Number(searchParams.get("impact")) || null;
  const runId = Number(searchParams.get("run")) || null;
  const project = projects.find((p) => p.id === projectId) ?? null;

  const [commits, setCommits] = useState<ReviewCommit[]>([]);
  const [commitsLoading, setCommitsLoading] = useState(false);
  const [impacts, setImpacts] = useState<ImpactSummary[]>([]);
  const [runs, setRuns] = useState<TestRunSummary[]>([]);
  const [impact, setImpact] = useState<ImpactDetail | null>(null);
  const [candidates, setCandidates] = useState<CandidatesResponse | null>(null);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [run, setRun] = useState<TestRunDetail | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const setParams = useCallback(
    (next: { project?: number | null; impact?: number | null; run?: number | null }) => {
      const params = new URLSearchParams(searchParams.toString());
      for (const [key, value] of Object.entries(next)) {
        if (value) params.set(key, String(value));
        else params.delete(key);
      }
      router.replace(`${pathname}?${params.toString()}`, { scroll: false });
    },
    [pathname, router, searchParams],
  );

  const upsertRun = (item: TestRunSummary) => setRuns((list) => [item, ...list.filter((r) => r.id !== item.id)]);

  // Commits, analyses and runs of the project.
  useEffect(() => {
    if (!projectId) return;
    let cancelled = false;
    setCommitsLoading(true);
    setError(null);
    Promise.all([listCommits(projectId), listImpacts(projectId), listTestRuns(projectId)])
      .then(([commitList, impactList, runList]) => {
        if (cancelled) return;
        setCommits(commitList);
        setImpacts(impactList);
        setRuns(runList);
      })
      .catch((reason) => !cancelled && setError(reason instanceof Error ? reason.message : "Unable to load commits."))
      .finally(() => !cancelled && setCommitsLoading(false));
    return () => {
      cancelled = true;
    };
  }, [projectId]);

  // The change analysis the tests are based on (polled while it runs).
  const loadImpact = useMemo(
    () => (projectId && impactId ? () => getImpact(projectId, impactId) : null),
    [projectId, impactId],
  );
  useEffect(() => {
    if (!impactId) setImpact(null);
  }, [impactId]);
  usePolling(loadImpact, setImpact, setError);

  // Candidates once the analysis is done and no run is open.
  useEffect(() => {
    setCandidates(null);
    if (!projectId || !impact || impact.id !== impactId || impact.status !== "completed" || runId) return;
    let cancelled = false;
    getCandidates(projectId, impact.id)
      .then((data) => {
        if (cancelled) return;
        setCandidates(data);
        setSelected(new Set(data.candidates.filter((c) => c.default_selected).map((c) => c.target_id)));
      })
      .catch((reason) => !cancelled && setError(reason instanceof Error ? reason.message : "Unable to load targets."));
    return () => {
      cancelled = true;
    };
  }, [projectId, impact?.id, impact?.status, impactId, runId]); // eslint-disable-line react-hooks/exhaustive-deps

  // The selected run (polled while it runs).
  const loadRun = useMemo(() => (projectId && runId ? () => getTestRun(projectId, runId) : null), [projectId, runId]);
  useEffect(() => {
    if (!runId) setRun(null);
  }, [runId]);
  usePolling(
    loadRun,
    (data) => {
      setRun(data);
      upsertRun(data);
    },
    setError,
  );

  const latestRunByHead = useMemo(() => {
    const map = new Map<string, TestRunSummary>();
    for (const item of runs) {
      const existing = map.get(item.head_sha);
      if (!existing || item.id > existing.id) map.set(item.head_sha, item);
    }
    return map;
  }, [runs]);

  const impactByHead = useMemo(() => {
    const map = new Map<string, ImpactSummary>();
    for (const item of impacts) {
      if (item.requested_base_sha || item.status === "failed") continue;
      const existing = map.get(item.head_sha);
      if (!existing || item.id > existing.id) map.set(item.head_sha, item);
    }
    return map;
  }, [impacts]);

  const runsForImpact = runs.filter((r) => r.impact_analysis_id === impactId).sort((a, b) => b.id - a.id);
  const selectedCommit = commits.find((c) => c.sha === impact?.head_sha) ?? null;

  async function openCommit(commit: ReviewCommit) {
    if (!projectId || busy) return;
    setError(null);
    const latestRun = latestRunByHead.get(commit.sha);
    if (latestRun) return setParams({ impact: latestRun.impact_analysis_id, run: latestRun.id });
    const existing = impactByHead.get(commit.sha);
    if (existing) return setParams({ impact: existing.id, run: null });
    setBusy(commit.sha);
    try {
      const queued = await requestImpact(projectId, commit.sha);
      setImpacts((list) => [queued, ...list.filter((i) => i.id !== queued.id)]);
      setParams({ impact: queued.id, run: null });
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to analyse the commit.");
    } finally {
      setBusy(null);
    }
  }

  async function startRun(targetIds: string[]) {
    if (!projectId || !impactId || !targetIds.length) return;
    setBusy("run");
    setError(null);
    try {
      const queued = await requestTestRun(projectId, impactId, targetIds);
      upsertRun(queued);
      setParams({ run: queued.id });
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to start the test run.");
    } finally {
      setBusy(null);
    }
  }

  if (!projectsLoading && projects.length === 0) {
    return (
      <div className="mx-auto max-w-[1440px] rounded-2xl border border-dashed border-[#DCD8E8] bg-white p-10 text-center">
        <FlaskConical className="mx-auto h-8 w-8 text-[#7547E8]" />
        <p className="mt-3 text-sm font-semibold text-[#191725]">No projects yet</p>
        <p className="mt-1 text-sm text-[#6F6B7D]">Create a project from a connected repository first.</p>
        <Link href={`/${username}/projects`} className="mt-4 inline-block text-sm font-semibold text-[#7547E8]">
          Go to Projects →
        </Link>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-[1440px] space-y-6">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <p className="max-w-2xl text-sm text-[#6F6B7D]">
          Pick a commit. RegForge writes tests for the code it changed and for the code that depends on it, then runs
          them on the commit before and after to catch regressions.
        </p>
        <SelectMenu
          ariaLabel="Project"
          value={projectId}
          icon={<FolderGit2 className="h-4 w-4" />}
          onChange={(id) => setParams({ project: id, impact: null, run: null })}
          options={projects.map((p) => ({
            value: p.id,
            label: p.name,
            description: p.repositoryName,
            icon: <FolderGit2 className="h-4 w-4" />,
          }))}
          placeholder="Choose a project"
          align="end"
          className="w-full sm:w-[340px]"
        />
      </header>

      {error && <p className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{error}</p>}

      <div className="grid gap-6 lg:grid-cols-[340px_minmax(0,1fr)]">
        <aside className="flex h-fit max-h-[calc(100vh-180px)] min-h-[420px] flex-col overflow-clip rounded-2xl border border-[#EAE8F0] bg-white lg:sticky lg:top-6">
          <div className="flex shrink-0 items-center gap-2 border-b border-[#EAE8F0] px-4 py-4">
            <GitCommitHorizontal className="h-4 w-4 text-[#7547E8]" />
            <h2 className="text-sm font-semibold text-[#191725]">Commits</h2>
            {!commitsLoading && (
              <span className="ml-auto rounded-md bg-[#F1F3F7] px-2 py-0.5 text-[10px] font-semibold text-[#6F6B7D]">{commits.length}</span>
            )}
          </div>
          <ul className="min-h-0 flex-1 divide-y divide-[#F4F2F8] overflow-y-auto">
            {commitsLoading &&
              Array.from({ length: 6 }).map((_, i) => (
                <li key={i} className="px-4 py-3.5">
                  <div className="h-3 w-3/4 animate-pulse rounded bg-[#F1EFF8]" />
                  <div className="mt-2 h-2.5 w-1/3 animate-pulse rounded bg-[#F4F2F8]" />
                </li>
              ))}
            {!commitsLoading && commits.length === 0 && (
              <li className="px-4 py-8 text-center text-xs text-[#9A96A6]">No commits found for this repository.</li>
            )}
            {!commitsLoading &&
              commits.map((commit) => {
                const isSelected = impact?.head_sha === commit.sha;
                return (
                  <li key={commit.sha}>
                    <button
                      type="button"
                      onClick={() => void openCommit(commit)}
                      disabled={Boolean(busy)}
                      className={`w-full px-4 py-3 text-left transition disabled:cursor-wait ${isSelected ? "bg-[#F0EAFF]" : "hover:bg-[#FAFAFC]"}`}
                    >
                      <p className={`line-clamp-2 text-xs font-semibold leading-4 ${isSelected ? "text-[#6335D1]" : "text-[#191725]"}`}>
                        {commit.message.split("\n")[0]}
                      </p>
                      <p className="mt-1.5 flex items-center gap-2 text-[11px] text-[#9A96A6]">
                        <span className="font-mono">{shortSha(commit.sha)}</span>
                        <span className="truncate">{commit.author}</span>
                        <span className="ml-auto shrink-0">{relativeTime(commit.created_at)}</span>
                      </p>
                      <CommitBadge run={latestRunByHead.get(commit.sha)} analysed={impactByHead.has(commit.sha)} starting={busy === commit.sha} />
                    </button>
                  </li>
                );
              })}
          </ul>
        </aside>

        <main className="min-w-0 space-y-5">
          {impactId && (
            <div className="flex flex-wrap items-center gap-3 rounded-2xl border border-[#EAE8F0] bg-white px-5 py-3.5">
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-semibold text-[#191725]">
                  {selectedCommit?.message.split("\n")[0] ?? (impact ? shortSha(impact.head_sha) : "Loading…")}
                </p>
                {impact && (
                  <p className="mt-0.5 font-mono text-[11px] text-[#9A96A6]">
                    {impact.base_sha ? `${shortSha(impact.base_sha)} → ` : ""}
                    {shortSha(impact.head_sha)}
                  </p>
                )}
              </div>
              {runsForImpact.length > 0 && (
                <SelectMenu<number>
                  ariaLabel="Test runs"
                  size="sm"
                  align="end"
                  value={runId ?? 0}
                  icon={<History className="h-3.5 w-3.5" />}
                  onChange={(id) => setParams({ run: id || null })}
                  className="w-[250px]"
                  options={[
                    { value: 0, label: "New run", description: "Choose targets and generate", icon: <Plus className="h-3.5 w-3.5" /> },
                    ...runsForImpact.map((r) => ({
                      value: r.id,
                      label: `Run #${r.id}`,
                      description: `${runLabel(r)} · ${relativeTime(r.created_at)}`,
                      meta: `${r.target_ids?.length ?? 0} tests`,
                    })),
                  ]}
                />
              )}
            </div>
          )}

          {!impactId ? (
            <div className="rounded-2xl border border-dashed border-[#DCD8E8] bg-white p-10 text-center">
              <FlaskConical className="mx-auto h-8 w-8 text-[#7547E8]" />
              <p className="mt-3 text-sm font-semibold text-[#191725]">Select a commit to generate tests for</p>
              <p className="mx-auto mt-1 max-w-md text-sm text-[#6F6B7D]">
                RegForge first works out what the commit changed and what depends on it, then lets you choose what to test.
              </p>
            </div>
          ) : runId ? (
            run ? (
              <TestRunReport
                run={run}
                repositoryUrl={project?.repositoryUrl}
                onNewRun={() => setParams({ run: null })}
                onRetry={() => void startRun(run.target_ids ?? [])}
                retrying={busy === "run"}
              />
            ) : (
              <Spinner />
            )
          ) : !impact || impact.id !== impactId || impact.status === "queued" || impact.status === "running" ? (
            <div className="flex items-center gap-3 rounded-2xl border border-[#EAE8F0] bg-white p-6">
              <Loader2 className="h-5 w-5 animate-spin text-[#7547E8]" />
              <div>
                <p className="text-sm font-semibold text-[#191725]">Working out what this commit changed…</p>
                <p className="text-xs text-[#6F6B7D]">The change analysis finds the code worth testing. It usually takes a few seconds.</p>
              </div>
            </div>
          ) : impact.status === "failed" ? (
            <p className="rounded-2xl border border-red-200 bg-white p-6 text-sm text-red-700">
              The change analysis failed: {impact.failure_reason ?? "unknown error"}. Retry it from Code Review.
            </p>
          ) : candidates ? (
            <TargetPicker
              candidates={candidates.candidates}
              selected={selected}
              maxTargets={candidates.max_targets}
              hasBase={Boolean(candidates.base_sha)}
              starting={busy === "run"}
              onToggle={(id) =>
                setSelected((current) => {
                  const next = new Set(current);
                  if (next.has(id)) next.delete(id);
                  else next.add(id);
                  return next;
                })
              }
              onSelectDefault={() =>
                setSelected(new Set(candidates.candidates.filter((c) => c.default_selected).map((c) => c.target_id)))
              }
              onClear={() => setSelected(new Set())}
              onGenerate={() => void startRun([...selected])}
            />
          ) : (
            <Spinner />
          )}
        </main>
      </div>
    </div>
  );
}

function runLabel(run: TestRunSummary): string {
  if (run.status === "queued" || run.status === "running") return "Running";
  if (run.status === "failed") return "Failed";
  const s = run.summary;
  if (!s) return "Finished";
  if (s.regressions) return `${s.regressions} regression${s.regressions === 1 ? "" : "s"}`;
  if (s.suspected_bugs) return `${s.suspected_bugs} suspected bug${s.suspected_bugs === 1 ? "" : "s"}`;
  return `${s.stable} stable`;
}

function Spinner() {
  return (
    <div className="flex h-60 items-center justify-center rounded-2xl border border-[#EAE8F0] bg-white">
      <Loader2 className="h-5 w-5 animate-spin text-[#7547E8]" />
    </div>
  );
}

function CommitBadge({ run, analysed, starting }: { run?: TestRunSummary; analysed: boolean; starting: boolean }) {
  if (starting) {
    return (
      <span className="mt-2 inline-flex items-center gap-1 text-[10px] font-semibold text-[#7547E8]">
        <Loader2 className="h-3 w-3 animate-spin" /> Analysing…
      </span>
    );
  }
  if (!run) {
    return analysed ? (
      <span className="mt-2 inline-block rounded bg-[#F1F3F7] px-1.5 py-0.5 text-[10px] font-semibold text-[#6F6B7D]">No tests yet</span>
    ) : null;
  }
  if (run.status === "queued" || run.status === "running") {
    return (
      <span className="mt-2 inline-flex items-center gap-1 text-[10px] font-semibold text-[#7547E8]">
        <Loader2 className="h-3 w-3 animate-spin" /> Testing
      </span>
    );
  }
  if (run.status === "failed") {
    return <span className="mt-2 inline-block rounded bg-red-50 px-1.5 py-0.5 text-[10px] font-semibold text-red-700">Run failed</span>;
  }
  const s = run.summary;
  const meta = s?.regressions
    ? OUTCOME_META.regression
    : s?.suspected_bugs
      ? OUTCOME_META.suspected_bug
      : OUTCOME_META.stable;
  return (
    <span className={`mt-2 inline-block rounded border px-1.5 py-0.5 text-[10px] font-semibold ${meta.tone}`}>
      {runLabel(run)}
    </span>
  );
}
