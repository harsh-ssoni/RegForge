"use client";

import {
  AlertTriangle,
  ArrowUpRight,
  Bug,
  CheckCircle2,
  ChevronDown,
  Copy,
  Download,
  Loader2,
  RefreshCcw,
  RotateCcw,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  XCircle,
} from "lucide-react";
import { useMemo, useState } from "react";

import { displayName, relativeTime, shortSha, sourceUrl } from "../code-review/presentation";
import { KIND_META, LANGUAGE_LABEL, OUTCOME_META, RUN_STAGES, fileName } from "./presentation";
import type { GeneratedTest, Outcome, SideResult, TestRunDetail, TestRunStats } from "./types";

interface TestRunReportProps {
  run: TestRunDetail;
  repositoryUrl?: string;
  onNewRun: () => void;
  onRetry: () => void;
  retrying: boolean;
}

export function TestRunReport({ run, repositoryUrl, onNewRun, onRetry, retrying }: TestRunReportProps) {
  if (run.status === "queued" || run.status === "running") return <RunProgress run={run} />;
  if (run.status === "failed" || !run.result) {
    return (
      <div className="rounded-2xl border border-red-200 bg-white p-8 text-center">
        <XCircle className="mx-auto h-8 w-8 text-red-500" />
        <p className="mt-3 text-sm font-semibold text-[#191725]">Test generation failed</p>
        <p className="mx-auto mt-1 max-w-lg text-sm text-[#6F6B7D]">{run.failure_reason ?? "Unknown error."}</p>
        <div className="mt-5 flex justify-center gap-2">
          <button type="button" onClick={onRetry} disabled={retrying}
            className="inline-flex h-9 items-center gap-2 rounded-xl bg-[#7547E8] px-4 text-xs font-semibold text-white hover:bg-[#6335D1] disabled:opacity-50">
            {retrying ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RotateCcw className="h-3.5 w-3.5" />} Try again
          </button>
          <button type="button" onClick={onNewRun}
            className="h-9 rounded-xl border border-[#EAE8F0] px-4 text-xs font-semibold text-[#6F6B7D] hover:border-[#D5C8F5]">
            Pick other targets
          </button>
        </div>
      </div>
    );
  }
  return <CompletedReport run={run} result={run.result} repositoryUrl={repositoryUrl} onNewRun={onNewRun} />;
}

// ---------------------------------------------------------------------------
// Progress
// ---------------------------------------------------------------------------

function RunProgress({ run }: { run: TestRunDetail }) {
  const stage = run.stage === "preparing" || run.stage === "retrying" ? "queued" : run.stage ?? "queued";
  const current = Math.max(0, RUN_STAGES.findIndex((s) => s.key === stage));
  const progress = run.progress;
  return (
    <div className="rounded-2xl border border-[#EAE8F0] bg-white p-6">
      <div className="flex items-center gap-3">
        <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-[#F0EAFF]">
          <Loader2 className="h-5 w-5 animate-spin text-[#7547E8]" />
        </span>
        <div className="min-w-0">
          <p className="text-sm font-semibold text-[#191725]">
            {run.stage === "retrying" ? "Retrying after an error…" : `${RUN_STAGES[current].label}…`}
          </p>
          <p className="truncate text-xs text-[#6F6B7D]">
            {progress?.label ? progress.label : `${run.target_ids?.length ?? 0} target(s) · started ${relativeTime(run.started_at ?? run.created_at)}`}
          </p>
        </div>
        {progress && progress.total > 0 && (
          <span className="ml-auto font-mono text-xs text-[#6F6B7D]">
            {Math.min(progress.done + 1, progress.total)} / {progress.total}
          </span>
        )}
      </div>
      <ol className="mt-6 grid gap-2 sm:grid-cols-7">
        {RUN_STAGES.map((item, index) => {
          const done = index < current;
          const active = index === current;
          return (
            <li key={item.key} className="flex flex-col gap-1.5">
              <span className={`h-1.5 rounded-full ${done ? "bg-[#7547E8]" : active ? "animate-pulse bg-[#B9A6F5]" : "bg-[#F1EFF8]"}`} />
              <span className={`text-[10px] font-medium ${active ? "text-[#6335D1]" : done ? "text-[#6F6B7D]" : "text-[#B5B1C0]"}`}>
                {item.label}
              </span>
            </li>
          );
        })}
      </ol>
      <p className="mt-5 text-xs text-[#9A96A6]">
        The first run for a repository installs its dependencies into a cached sandbox image, which can take several
        minutes. Later runs reuse it.
      </p>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Completed report
// ---------------------------------------------------------------------------

const FILTERS: { key: string; label: string; outcomes: Outcome[] }[] = [
  { key: "all", label: "All", outcomes: [] },
  { key: "attention", label: "Needs attention", outcomes: ["regression", "suspected_bug", "flaky"] },
  { key: "changed", label: "Behaviour changed", outcomes: ["behaviour_changed", "new_behaviour"] },
  { key: "stable", label: "Stable", outcomes: ["stable", "passes"] },
  { key: "other", label: "Unusable", outcomes: ["fails_both", "not_run"] },
];

function CompletedReport({
  run,
  result,
  repositoryUrl,
  onNewRun,
}: {
  run: TestRunDetail;
  result: NonNullable<TestRunDetail["result"]>;
  repositoryUrl?: string;
  onNewRun: () => void;
}) {
  const stats = result.stats;
  const [filter, setFilter] = useState("all");
  const counts = useMemo(() => {
    const map: Record<string, number> = {};
    for (const f of FILTERS) {
      map[f.key] = f.outcomes.length ? result.tests.filter((t) => f.outcomes.includes(t.outcome)).length : result.tests.length;
    }
    return map;
  }, [result.tests]);
  const active = FILTERS.find((f) => f.key === filter)!;
  const tests = active.outcomes.length ? result.tests.filter((t) => active.outcomes.includes(t.outcome)) : result.tests;

  const metrics = [
    { label: "Regressions suspected", value: stats.regressions, icon: ShieldAlert, tone: stats.regressions ? "text-red-600" : "text-[#191725]" },
    { label: "Suspected bugs", value: stats.suspected_bugs, icon: Bug, tone: stats.suspected_bugs ? "text-amber-600" : "text-[#191725]" },
    { label: "Behaviour changed", value: stats.behaviour_changes, icon: Sparkles, tone: "text-[#191725]" },
    { label: "Stable guards", value: stats.stable, icon: ShieldCheck, tone: stats.stable ? "text-emerald-600" : "text-[#191725]" },
    { label: "Couldn't run", value: stats.not_run, icon: AlertTriangle, tone: "text-[#191725]" },
  ];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center gap-3 text-xs text-[#6F6B7D]">
        <span className="font-mono">
          {result.base_sha ? `${shortSha(result.base_sha)} → ` : ""}
          {shortSha(result.head_sha)}
        </span>
        <span>
          {stats.targets} test file{stats.targets === 1 ? "" : "s"} · {stats.cases} case{stats.cases === 1 ? "" : "s"}
          {stats.repaired ? ` · ${stats.repaired} repaired` : ""} · finished {relativeTime(run.completed_at ?? run.created_at)}
        </span>
        <button type="button" onClick={onNewRun}
          className="ml-auto inline-flex h-8 items-center gap-1.5 rounded-xl border border-[#EAE8F0] bg-white px-3 text-xs font-semibold text-[#6335D1] hover:border-[#D5C8F5]">
          <RefreshCcw className="h-3.5 w-3.5" /> New run
        </button>
      </div>

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
        {metrics.map(({ label, value, icon: Icon, tone }) => (
          <div key={label} className="rounded-2xl border border-[#EAE8F0] bg-white p-4">
            <p className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-[0.08em] text-[#9A96A6]">
              <Icon className="h-3.5 w-3.5" /> {label}
            </p>
            <p className={`mt-2 text-2xl font-semibold ${tone}`}>{value}</p>
          </div>
        ))}
      </div>

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_300px]">
        <div className="min-w-0 space-y-3">
          <div className="flex flex-wrap gap-1.5">
            {FILTERS.map((f) => (
              <button
                key={f.key}
                type="button"
                onClick={() => setFilter(f.key)}
                className={`inline-flex h-8 items-center gap-1.5 rounded-xl px-3 text-xs font-semibold transition ${
                  filter === f.key ? "bg-[#7547E8] text-white" : "border border-[#EAE8F0] bg-white text-[#6F6B7D] hover:border-[#D5C8F5]"
                }`}
              >
                {f.label}
                <span className={`rounded-md px-1.5 text-[10px] ${filter === f.key ? "bg-white/20" : "bg-[#F1F3F7]"}`}>{counts[f.key]}</span>
              </button>
            ))}
          </div>
          {tests.length === 0 ? (
            <p className="rounded-2xl border border-dashed border-[#DCD8E8] bg-white p-8 text-center text-sm text-[#6F6B7D]">
              No tests in this group.
            </p>
          ) : (
            tests.map((test, index) => (
              <TestCard
                key={test.target_id}
                test={test}
                hasBase={result.has_base}
                headSha={result.head_sha}
                repositoryUrl={repositoryUrl}
                defaultOpen={index === 0 && ["regression", "suspected_bug"].includes(test.outcome)}
              />
            ))
          )}
        </div>

        <aside className="space-y-4">
          {result.has_base && <OutcomeMatrix matrix={stats.matrix} />}
          <div className="rounded-2xl border border-[#EAE8F0] bg-white p-4">
            <p className="text-xs font-semibold text-[#191725]">Sandbox</p>
            <ul className="mt-2 space-y-2">
              {result.environments.map((env) => (
                <li key={`${env.language}:${env.run_root}`} className="text-[11px]">
                  <p className="flex items-center gap-1.5 font-medium text-[#191725]">
                    {env.status === "ready" ? <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" /> : <XCircle className="h-3.5 w-3.5 text-red-500" />}
                    {LANGUAGE_LABEL[env.language] ?? env.language}
                    <span className="truncate font-mono text-[#9A96A6]">/{env.run_root}</span>
                  </p>
                  <p className="mt-0.5 pl-5 leading-4 text-[#6F6B7D]">{env.detail}</p>
                </li>
              ))}
              {result.environments.length === 0 && <li className="text-[11px] text-[#9A96A6]">No sandbox was needed.</li>}
            </ul>
            <p className="mt-3 border-t border-[#F1EFF8] pt-3 text-[10px] leading-4 text-[#9A96A6]">
              Tests ran in throwaway Podman containers: no network, no capabilities, unprivileged user, memory and time limits.
            </p>
          </div>
          {result.warnings.map((warning) => (
            <p key={warning} className="rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-[11px] text-amber-800">{warning}</p>
          ))}
        </aside>
      </div>
    </div>
  );
}

function OutcomeMatrix({ matrix }: { matrix: TestRunStats["matrix"] }) {
  const cell = (key: keyof typeof matrix, outcome: Outcome) => {
    const meta = OUTCOME_META[outcome];
    const value = matrix[key] ?? 0;
    return (
      <div className={`rounded-xl border p-2.5 ${value ? meta.tone : "border-[#F1EFF8] bg-[#FCFBFE] text-[#B5B1C0]"}`} title={meta.help}>
        <p className="text-lg font-semibold leading-none">{value}</p>
        <p className="mt-1 text-[10px] font-semibold leading-3">{meta.label}</p>
      </div>
    );
  };
  return (
    <div className="rounded-2xl border border-[#EAE8F0] bg-white p-4">
      <p className="text-xs font-semibold text-[#191725]">Before vs after</p>
      <p className="mt-0.5 text-[11px] text-[#9A96A6]">Every test case, by its result on each commit</p>
      <div className="mt-3 grid grid-cols-[52px_1fr_1fr] gap-1.5 text-[10px]">
        <span />
        <span className="text-center font-semibold uppercase tracking-[0.08em] text-[#9A96A6]">After: pass</span>
        <span className="text-center font-semibold uppercase tracking-[0.08em] text-[#9A96A6]">After: fail</span>
        <span className="self-center font-semibold uppercase tracking-[0.08em] text-[#9A96A6]">Before pass</span>
        {cell("pass_pass", "stable")}
        {cell("pass_fail", "regression")}
        <span className="self-center font-semibold uppercase tracking-[0.08em] text-[#9A96A6]">Before fail</span>
        {cell("fail_pass", "behaviour_changed")}
        {cell("fail_fail", "fails_both")}
        <span className="self-center font-semibold uppercase tracking-[0.08em] text-[#9A96A6]">Didn't exist</span>
        {cell("absent_pass", "new_behaviour")}
        {cell("absent_fail", "fails_both")}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// One generated test
// ---------------------------------------------------------------------------

function ResultChip({ result, missingLabel = "—" }: { result: SideResult | null; missingLabel?: string }) {
  if (!result) return <span className="text-[11px] text-[#B5B1C0]">{missingLabel}</span>;
  const meta = KIND_META[result.kind];
  return <span className={`inline-flex rounded-md px-1.5 py-0.5 text-[10px] font-semibold ${meta.tone}`}>{meta.label}</span>;
}

function TestCard({
  test,
  hasBase,
  headSha,
  repositoryUrl,
  defaultOpen,
}: {
  test: GeneratedTest;
  hasBase: boolean;
  headSha: string;
  repositoryUrl?: string;
  defaultOpen: boolean;
}) {
  const [open, setOpen] = useState(defaultOpen);
  const [copied, setCopied] = useState(false);
  const meta = OUTCOME_META[test.outcome];
  const target = test.target;
  const href = sourceUrl(repositoryUrl, headSha, target.file_path, target.start_line, target.end_line);
  const failures = test.cases.filter((c) => (c.head && c.head.kind !== "passed" && c.head.message) || (c.base && c.base.kind !== "passed" && c.base.message));
  const confirmed = test.cases.some((c) => c.confirmed);

  function download() {
    const blob = new Blob([test.code], { type: "text/plain" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = fileName(test.test_path);
    link.click();
    URL.revokeObjectURL(url);
  }

  async function copy() {
    await navigator.clipboard.writeText(test.code);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  }

  return (
    <article className={`overflow-hidden rounded-2xl border bg-white transition ${open ? "border-[#D5C8F5] shadow-[0_8px_28px_rgba(35,25,65,0.06)]" : "border-[#EAE8F0]"}`}>
      <button type="button" onClick={() => setOpen((v) => !v)} className="flex w-full items-start gap-3 px-5 py-4 text-left">
        <span className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${meta.dot}`} />
        <span className="min-w-0 flex-1">
          <span className="flex flex-wrap items-center gap-2">
            <span className={`rounded-md border px-2 py-0.5 text-[10px] font-semibold ${meta.tone}`}>{meta.label}</span>
            <span className="font-mono text-[13px] font-semibold text-[#191725]">{displayName(target.qualname)}</span>
            <span className="text-[10px] font-medium text-[#9A96A6]">
              {target.role === "dependent" ? "depends on the change" : target.is_new ? "new code" : "changed code"}
            </span>
            {confirmed && (
              <span className="rounded-md bg-[#F1F3F7] px-1.5 py-0.5 text-[10px] font-semibold text-[#5F5A6E]" title="Re-run once with the same result">
                Confirmed ×2
              </span>
            )}
            {test.repaired && (
              <span className="rounded-md bg-[#F1F3F7] px-1.5 py-0.5 text-[10px] font-semibold text-[#5F5A6E]">Repaired</span>
            )}
          </span>
          <span className="mt-1 block truncate font-mono text-[11px] text-[#9A96A6]">
            {target.file_path}:{target.start_line}
          </span>
          <span className="mt-1 block text-xs text-[#6F6B7D]">{meta.help}</span>
        </span>
        <span className="flex shrink-0 items-center gap-3">
          <span className="hidden text-right text-[10px] text-[#9A96A6] sm:block">
            {test.cases.length} case{test.cases.length === 1 ? "" : "s"}
          </span>
          <ChevronDown className={`h-4 w-4 text-[#9A96A6] transition-transform ${open ? "rotate-180" : ""}`} />
        </span>
      </button>

      {open && (
        <div className="space-y-4 border-t border-[#F1EFF8] px-5 py-4">
          <p className="text-xs leading-5 text-[#6F6B7D]">
            <span className="font-semibold text-[#191725]">Why this was tested: </span>
            {target.reason}
          </p>

          {test.suspected_bug && (
            <div className="flex gap-2 rounded-xl border border-amber-200 bg-amber-50 px-3 py-2.5 text-xs text-amber-900">
              <Bug className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              <span><span className="font-semibold">Possible bug that predates this change: </span>{test.suspected_bug}</span>
            </div>
          )}

          {[...test.problems, ...(test.generation_error ? [test.generation_error] : [])].map((problem) => (
            <p key={problem} className="flex gap-2 rounded-xl border border-[#EAE8F0] bg-[#FAF9FC] px-3 py-2.5 text-xs text-[#5F5A6E]">
              <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#9A96A6]" /> {problem}
            </p>
          ))}

          {test.cases.length > 0 && (
            <div className="overflow-hidden rounded-xl border border-[#EAE8F0]">
              <table className="w-full text-left text-xs">
                <thead className="bg-[#FAF9FD] text-[10px] font-semibold uppercase tracking-[0.08em] text-[#9A96A6]">
                  <tr>
                    <th className="px-3 py-2 font-semibold">Test case</th>
                    {hasBase && <th className="px-3 py-2 font-semibold">Before</th>}
                    <th className="px-3 py-2 font-semibold">After</th>
                    <th className="px-3 py-2 font-semibold">Verdict</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#F4F2F8]">
                  {test.cases.map((testCase) => {
                    const caseMeta = OUTCOME_META[testCase.outcome];
                    return (
                      <tr key={testCase.name}>
                        <td className="max-w-[260px] truncate px-3 py-2 font-mono text-[11px] text-[#191725]" title={testCase.name}>{testCase.name}</td>
                        {hasBase && <td className="px-3 py-2"><ResultChip result={testCase.base} /></td>}
                        <td className="px-3 py-2"><ResultChip result={testCase.head} /></td>
                        <td className="px-3 py-2">
                          <span className="inline-flex items-center gap-1.5 text-[11px] font-medium text-[#5F5A6E]">
                            <span className={`h-1.5 w-1.5 rounded-full ${caseMeta.dot}`} /> {caseMeta.label}
                          </span>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}

          {failures.length > 0 && (
            <div className="space-y-2">
              {failures.slice(0, 4).map((testCase) => (
                <div key={testCase.name} className="rounded-xl border border-[#F1EFF8] bg-[#FCFBFE] p-3">
                  <p className="font-mono text-[11px] font-semibold text-[#191725]">{testCase.name}</p>
                  {testCase.head && testCase.head.kind !== "passed" && testCase.head.message && (
                    <FailureMessage label="After the change" message={testCase.head.message} />
                  )}
                  {testCase.base && testCase.base.kind !== "passed" && testCase.base.message && (
                    <FailureMessage label="Before the change" message={testCase.base.message} />
                  )}
                </div>
              ))}
            </div>
          )}

          {test.code && (
            <div className="overflow-hidden rounded-xl border border-[#2A2540] bg-[#17141F]">
              <div className="flex items-center gap-2 border-b border-white/10 px-3 py-2">
                <span className="truncate font-mono text-[11px] text-white/70">{test.test_path}</span>
                <span className="text-[10px] text-white/40">{LANGUAGE_LABEL[test.language] ?? test.language}</span>
                <span className="ml-auto flex items-center gap-1">
                  <button type="button" onClick={copy} className="inline-flex h-7 items-center gap-1 rounded-lg px-2 text-[11px] text-white/70 hover:bg-white/10 hover:text-white">
                    <Copy className="h-3.5 w-3.5" /> {copied ? "Copied" : "Copy"}
                  </button>
                  <button type="button" onClick={download} className="inline-flex h-7 items-center gap-1 rounded-lg px-2 text-[11px] text-white/70 hover:bg-white/10 hover:text-white">
                    <Download className="h-3.5 w-3.5" /> Download
                  </button>
                </span>
              </div>
              <pre className="code-editor max-h-[420px] overflow-auto p-4 font-mono text-[11.5px] leading-[1.6] text-[#E9E6F2]">{test.code}</pre>
            </div>
          )}

          <div className="flex flex-wrap items-center gap-4">
            {href && (
              <a href={href} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-xs font-semibold text-[#7547E8] hover:text-[#6335D1]">
                Open code on GitHub <ArrowUpRight className="h-3.5 w-3.5" />
              </a>
            )}
            {(test.head_log || test.base_log) && (
              <details className="text-xs text-[#6F6B7D]">
                <summary className="cursor-pointer font-semibold">Raw output</summary>
                {test.base_log && <LogBlock label="Before the change" text={test.base_log} />}
                {test.head_log && <LogBlock label="After the change" text={test.head_log} />}
              </details>
            )}
          </div>
        </div>
      )}
    </article>
  );
}

function FailureMessage({ label, message }: { label: string; message: string }) {
  return (
    <div className="mt-2">
      <p className="text-[10px] font-semibold uppercase tracking-[0.08em] text-[#9A96A6]">{label}</p>
      <pre className="code-editor mt-1 max-h-40 overflow-auto whitespace-pre-wrap font-mono text-[11px] leading-[1.5] text-red-700">{message}</pre>
    </div>
  );
}

function LogBlock({ label, text }: { label: string; text: string }) {
  return (
    <div className="mt-2">
      <p className="text-[10px] font-semibold uppercase tracking-[0.08em] text-[#9A96A6]">{label}</p>
      <pre className="code-editor mt-1 max-h-60 overflow-auto rounded-lg bg-[#F6F5F9] p-2 font-mono text-[10.5px] leading-[1.5] text-[#5F5A6E]">{text}</pre>
    </div>
  );
}
