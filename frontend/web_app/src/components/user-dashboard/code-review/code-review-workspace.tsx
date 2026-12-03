"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { FolderGit2, GitCommitHorizontal, GitCompareArrows, Loader2, ScanSearch } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { SelectMenu } from "@/components/ui/select-menu";
import { useDashboardData } from "@/components/user-dashboard/dashboard-data-provider";

import { getImpact, listCommits, listImpacts, requestImpact } from "./impact-api";
import { ImpactReport } from "./impact-report";
import { relativeTime, shortSha } from "./presentation";
import type { ImpactDetail, ImpactSummary, ReviewCommit } from "./types";

const POLL_MS = 2500;

interface CodeReviewWorkspaceProps {
  username: string;
}

export function CodeReviewWorkspace({ username }: CodeReviewWorkspaceProps) {
  const { projects, loading: projectsLoading } = useDashboardData();
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();

  const projectId = Number(searchParams.get("project")) || projects[0]?.id || null;
  const impactId = Number(searchParams.get("impact")) || null;
  const project = projects.find((p) => p.id === projectId) ?? null;

  const [commits, setCommits] = useState<ReviewCommit[]>([]);
  const [commitsLoading, setCommitsLoading] = useState(false);
  const [impacts, setImpacts] = useState<ImpactSummary[]>([]);
  const [impact, setImpact] = useState<ImpactDetail | null>(null);
  const [baseSha, setBaseSha] = useState<string>("");
  const [requesting, setRequesting] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const pollRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const setParams = useCallback(
    (next: { project?: number | null; impact?: number | null }) => {
      const params = new URLSearchParams(searchParams.toString());
      for (const [key, value] of Object.entries(next)) {
        if (value) params.set(key, String(value));
        else params.delete(key);
      }
      router.replace(`${pathname}?${params.toString()}`, { scroll: false });
    },
    [pathname, router, searchParams],
  );

  // Commits and previous analyses for the selected project.
  useEffect(() => {
    if (!projectId) return;
    let cancelled = false;
    setCommitsLoading(true);
    setError(null);
    Promise.all([listCommits(projectId), listImpacts(projectId)])
      .then(([commitList, impactList]) => {
        if (cancelled) return;
        setCommits(commitList);
        setImpacts(impactList);
      })
      .catch((reason) => !cancelled && setError(reason instanceof Error ? reason.message : "Unable to load commits."))
      .finally(() => !cancelled && setCommitsLoading(false));
    return () => {
      cancelled = true;
    };
  }, [projectId]);

  // Load the selected analysis; poll while it runs.
  useEffect(() => {
    if (pollRef.current) clearTimeout(pollRef.current);
    if (!projectId || !impactId) {
      setImpact(null);
      return;
    }
    let cancelled = false;
    const load = async () => {
      try {
        const detail = await getImpact(projectId, impactId);
        if (cancelled) return;
        setImpact(detail);
        setImpacts((list) => [detail, ...list.filter((item) => item.id !== detail.id)]);
        if (detail.status === "queued" || detail.status === "running") {
          pollRef.current = setTimeout(load, POLL_MS);
        }
      } catch (reason) {
        if (!cancelled) setError(reason instanceof Error ? reason.message : "Unable to load the analysis.");
      }
    };
    void load();
    return () => {
      cancelled = true;
      if (pollRef.current) clearTimeout(pollRef.current);
    };
  }, [projectId, impactId]);

  // Latest analysis of each commit against its parent, for list badges.
  const latestByCommit = useMemo(() => {
    const map = new Map<string, ImpactSummary>();
    for (const item of impacts) {
      if (item.requested_base_sha) continue;
      const existing = map.get(item.head_sha);
      if (!existing || new Date(item.created_at) > new Date(existing.created_at)) map.set(item.head_sha, item);
    }
    return map;
  }, [impacts]);

  async function analyse(headSha: string, options: { force?: boolean; base?: string } = {}) {
    if (!projectId || requesting) return;
    setRequesting(headSha);
    setError(null);
    try {
      const queued = await requestImpact(projectId, headSha, { baseSha: options.base ?? (baseSha || null), force: options.force });
      setImpacts((list) => [queued, ...list.filter((item) => item.id !== queued.id)]);
      setParams({ impact: queued.id });
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to start the analysis.");
    } finally {
      setRequesting(null);
    }
  }

  const selectedHead = impact?.head_sha ?? null;
  const commitIndex = (sha: string | null) => commits.findIndex((c) => sha && c.sha.startsWith(sha));

  if (!projectsLoading && projects.length === 0) {
    return (
      <div className="mx-auto max-w-[1440px] rounded-2xl border border-dashed border-[#DCD8E8] bg-white p-10 text-center">
        <ScanSearch className="mx-auto h-8 w-8 text-[#7547E8]" />
        <p className="mt-3 text-sm font-semibold text-[#191725]">No projects to review yet</p>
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
          Pick a commit. RegForge traces what it changed through calls, inheritance, fields and imports, and lists the
          code that depends on it but was left untouched.
        </p>
        <SelectMenu
          ariaLabel="Project"
          value={projectId}
          icon={<FolderGit2 className="h-4 w-4" />}
          onChange={(id) => {
            setBaseSha("");
            setParams({ project: id, impact: null });
          }}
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
          <div className="shrink-0 border-b border-[#EAE8F0] px-4 py-4">
            <div className="flex items-center gap-2">
              <GitCommitHorizontal className="h-4 w-4 text-[#7547E8]" />
              <h2 className="text-sm font-semibold text-[#191725]">Commits</h2>
              {!commitsLoading && <span className="ml-auto rounded-md bg-[#F1F3F7] px-2 py-0.5 text-[10px] font-semibold text-[#6F6B7D]">{commits.length}</span>}
            </div>
            <div className="mt-3">
              <p className="mb-1.5 flex items-center gap-1.5 text-[11px] font-medium text-[#6F6B7D]">
                <GitCompareArrows className="h-3.5 w-3.5" /> Compare with
              </p>
              <SelectMenu
                ariaLabel="Compare with"
                size="sm"
                value={baseSha}
                onChange={setBaseSha}
                searchPlaceholder="Filter commits…"
                options={[
                  { value: "", label: "Its parent commit", description: "Review each commit on its own" },
                  ...commits.map((c, index) => ({
                    value: c.sha,
                    label: c.message.split("\n")[0],
                    description: `${c.author} · ${relativeTime(c.created_at)}`,
                    meta: shortSha(c.sha),
                    disabled: index === 0,
                    disabledReason: "The newest commit has nothing newer to compare against it",
                  })),
                ]}
              />
            </div>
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
              commits.map((commit, index) => {
                const previous = latestByCommit.get(commit.sha);
                const selected = selectedHead === commit.sha;
                const invalidBase = baseSha && commitIndex(baseSha) <= index;
                return (
                  <li key={commit.sha}>
                    <button
                      type="button"
                      onClick={() => (previous && !baseSha ? setParams({ impact: previous.id }) : void analyse(commit.sha))}
                      disabled={Boolean(requesting) || Boolean(invalidBase)}
                      title={invalidBase ? "Pick a commit newer than the one you compare with" : undefined}
                      className={`w-full px-4 py-3 text-left transition disabled:cursor-not-allowed ${
                        selected ? "bg-[#F0EAFF]" : "hover:bg-[#FAFAFC]"
                      } ${invalidBase ? "opacity-40" : ""}`}
                    >
                      <p className={`line-clamp-2 text-xs font-semibold leading-4 ${selected ? "text-[#6335D1]" : "text-[#191725]"}`}>
                        {commit.message.split("\n")[0]}
                      </p>
                      <p className="mt-1.5 flex items-center gap-2 text-[11px] text-[#9A96A6]">
                        <span className="font-mono">{shortSha(commit.sha)}</span>
                        <span className="truncate">{commit.author}</span>
                        <span className="ml-auto shrink-0">{relativeTime(commit.created_at)}</span>
                      </p>
                      <CommitBadge summary={previous} requesting={requesting === commit.sha} />
                    </button>
                  </li>
                );
              })}
          </ul>
        </aside>

        <main className="min-w-0">
          {impact ? (
            <ImpactReport
              impact={impact}
              repositoryUrl={project?.repositoryUrl}
              rerunning={requesting === impact.head_sha}
              onRerun={() => void analyse(impact.head_sha, { force: true, base: impact.requested_base_sha ?? "" })}
            />
          ) : impactId ? (
            <div className="flex h-60 items-center justify-center rounded-2xl border border-[#EAE8F0] bg-white">
              <Loader2 className="h-5 w-5 animate-spin text-[#7547E8]" />
            </div>
          ) : (
            <div className="rounded-2xl border border-dashed border-[#DCD8E8] bg-white p-10 text-center">
              <ScanSearch className="mx-auto h-8 w-8 text-[#7547E8]" />
              <p className="mt-3 text-sm font-semibold text-[#191725]">Select a commit to review</p>
              <p className="mx-auto mt-1 max-w-md text-sm text-[#6F6B7D]">
                Each commit is compared with its parent (or the commit you choose above). Analyses are kept, so reopening a
                commit is instant.
              </p>
            </div>
          )}
        </main>
      </div>
    </div>
  );
}

function CommitBadge({ summary, requesting }: { summary?: ImpactSummary; requesting: boolean }) {
  if (requesting) {
    return (
      <span className="mt-2 inline-flex items-center gap-1 text-[10px] font-semibold text-[#7547E8]">
        <Loader2 className="h-3 w-3 animate-spin" /> Starting…
      </span>
    );
  }
  if (!summary) return null;
  if (summary.status === "queued" || summary.status === "running") {
    return (
      <span className="mt-2 inline-flex items-center gap-1 text-[10px] font-semibold text-[#7547E8]">
        <Loader2 className="h-3 w-3 animate-spin" /> Analysing
      </span>
    );
  }
  if (summary.status === "failed") {
    return <span className="mt-2 inline-block rounded bg-red-50 px-1.5 py-0.5 text-[10px] font-semibold text-red-700">Analysis failed</span>;
  }
  const atRisk = summary.summary?.at_risk ?? 0;
  return (
    <span
      className={`mt-2 inline-block rounded px-1.5 py-0.5 text-[10px] font-semibold ${
        atRisk ? "bg-red-50 text-red-700" : "bg-emerald-50 text-emerald-700"
      }`}
    >
      {atRisk ? `${atRisk} at risk` : "Nothing at risk"}
    </span>
  );
}
