"use client";

import { AlertTriangle, CheckCircle2, Loader2, RefreshCw, Search, X } from "lucide-react";
import { useMemo, useState } from "react";

import { ChangeList } from "./change-list";
import { ImpactGraph } from "./impact-graph";
import { ObligationCard } from "./obligation-card";
import { STAGES, STATUS_META, displayName, relativeTime, shortSha } from "./presentation";
import type { ImpactDetail, ObligationStatus } from "./types";

type Tab = "review" | "all" | "changes" | "graph";

interface ImpactReportProps {
  impact: ImpactDetail;
  repositoryUrl?: string;
  onRerun: () => void;
  rerunning: boolean;
}

export function ImpactReport({ impact, repositoryUrl, onRerun, rerunning }: ImpactReportProps) {
  if (impact.status === "queued" || impact.status === "running") {
    return <ProgressCard impact={impact} />;
  }
  if (impact.status === "failed" || !impact.result) {
    return (
      <section className="rounded-2xl border border-red-200 bg-white p-6">
        <div className="flex items-start gap-3">
          <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-red-500" />
          <div className="min-w-0 flex-1">
            <h2 className="text-sm font-semibold text-[#191725]">The analysis of {shortSha(impact.head_sha)} failed</h2>
            <p className="mt-1 text-sm text-[#6F6B7D]">{impact.failure_reason ?? "Something went wrong while analysing this change."}</p>
            <button
              type="button"
              onClick={onRerun}
              disabled={rerunning}
              className="mt-4 inline-flex items-center gap-2 rounded-lg bg-[#7547E8] px-3.5 py-2 text-xs font-semibold text-white hover:bg-[#6335D1] disabled:opacity-60"
            >
              {rerunning ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />}
              Try again
            </button>
          </div>
        </div>
      </section>
    );
  }
  return <CompletedReport impact={impact} repositoryUrl={repositoryUrl} onRerun={onRerun} rerunning={rerunning} />;
}

function ProgressCard({ impact }: { impact: ImpactDetail }) {
  const current = Math.max(0, STAGES.findIndex((stage) => stage.key === impact.stage));
  return (
    <section className="rounded-2xl border border-[#EAE8F0] bg-white p-6">
      <div className="flex items-center gap-3">
        <Loader2 className="h-5 w-5 animate-spin text-[#7547E8]" />
        <div>
          <h2 className="text-sm font-semibold text-[#191725]">Analysing {shortSha(impact.head_sha)}</h2>
          <p className="text-xs text-[#6F6B7D]">
            {impact.stage === "retrying" ? "The last attempt failed; trying again." : "This usually takes under a minute."}
          </p>
        </div>
      </div>
      <ol className="mt-6 grid gap-3 sm:grid-cols-4">
        {STAGES.map((stage, index) => {
          const done = index < current;
          const active = index === current;
          return (
            <li
              key={stage.key}
              className={`rounded-xl border px-3 py-3 text-xs ${
                active ? "border-[#CDBDFF] bg-[#FAF8FF] text-[#6335D1]" : done ? "border-[#EAE8F0] text-[#191725]" : "border-[#F1EFF8] text-[#9A96A6]"
              }`}
            >
              <span className="flex items-center gap-1.5 font-semibold">
                {done ? <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" /> : active ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <span className="h-3.5 w-3.5 rounded-full border border-current" />}
                {stage.label}
              </span>
            </li>
          );
        })}
      </ol>
    </section>
  );
}

function Metric({ label, value, hint, tone }: { label: string; value: number; hint: string; tone?: string }) {
  return (
    <div className="rounded-2xl border border-[#EAE8F0] bg-white p-4" title={hint}>
      <p className="text-[11px] font-medium uppercase tracking-[0.08em] text-[#9A96A6]">{label}</p>
      <p className={`mt-1.5 text-2xl font-semibold ${tone ?? "text-[#191725]"}`}>{value}</p>
    </div>
  );
}

function CompletedReport({ impact, repositoryUrl, onRerun, rerunning }: ImpactReportProps) {
  const result = impact.result!;
  const stats = result.stats;
  const [tab, setTab] = useState<Tab>(stats.at_risk > 0 ? "review" : "changes");
  const [statusFilter, setStatusFilter] = useState<ObligationStatus | "all">("all");
  const [changeFilter, setChangeFilter] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [highlighted, setHighlighted] = useState<string | null>(null);

  const changes = useMemo(() => new Map(result.changes.map((change) => [change.change_id, change])), [result.changes]);
  const maxPriority = Math.max(0, ...result.obligations.map((o) => o.priority));
  const atRisk = result.obligations.filter((o) => o.status === "at_risk");

  const filtered = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return result.obligations.filter(
      (o) =>
        (statusFilter === "all" || o.status === statusFilter) &&
        (!changeFilter || o.causes.some((c) => c.change_id === changeFilter)) &&
        (!needle || `${o.qualname} ${o.file_path}`.toLowerCase().includes(needle)),
    );
  }, [result.obligations, statusFilter, changeFilter, query]);

  const shared = { changes, repositoryUrl, headSha: result.head_sha, baseSha: result.base_sha, maxPriority };

  function showObligation(id: string) {
    setStatusFilter("all");
    setChangeFilter(null);
    setQuery("");
    setHighlighted(id);
    setTab("all");
    requestAnimationFrame(() =>
      document.getElementById(`obligation-${id}`)?.scrollIntoView({ behavior: "smooth", block: "center" }),
    );
  }

  const tabs: { key: Tab; label: string; count?: number }[] = [
    { key: "review", label: "Needs review", count: stats.at_risk },
    { key: "all", label: "All affected", count: stats.obligations },
    { key: "changes", label: "What changed", count: stats.atomic_changes },
    { key: "graph", label: "Impact graph" },
  ];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="font-mono text-xs text-[#6F6B7D]">
          {shortSha(result.base_sha)} → {shortSha(result.head_sha)}
          <span className="ml-2 font-sans text-[#9A96A6]">analysed {relativeTime(impact.completed_at)}</span>
        </p>
        <button
          type="button"
          onClick={onRerun}
          disabled={rerunning}
          className="inline-flex items-center gap-1.5 rounded-lg border border-[#EAE8F0] bg-white px-3 py-1.5 text-xs font-semibold text-[#6F6B7D] hover:border-[#CDBDFF] hover:text-[#6335D1] disabled:opacity-60"
        >
          {rerunning ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />}
          Re-analyse
        </button>
      </div>

      <section className="grid grid-cols-2 gap-3 lg:grid-cols-5">
        <Metric label="Files changed" value={stats.files_changed} hint="Files in the diff" />
        <Metric label="Code changes" value={stats.atomic_changes} hint="Functions, classes, fields and imports that changed" />
        <Metric label="At risk" value={stats.at_risk} tone={stats.at_risk ? "text-red-600" : "text-emerald-600"} hint={STATUS_META.at_risk.hint} />
        <Metric label="Changed too" value={stats.co_changed} hint={STATUS_META.co_changed.hint} />
        <Metric label="Covering tests" value={stats.covering_tests} hint="Existing tests that reach the changed code within two calls" />
      </section>

      {result.warnings.length > 0 && (
        <div className="space-y-1 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-900">
          {result.warnings.map((warning) => <p key={warning}>{warning}</p>)}
        </div>
      )}

      <nav className="flex gap-1 border-b border-[#EAE8F0]" role="tablist">
        {tabs.map((item) => (
          <button
            key={item.key}
            type="button"
            role="tab"
            aria-selected={tab === item.key}
            onClick={() => setTab(item.key)}
            className={`-mb-px flex items-center gap-1.5 border-b-2 px-3 py-2.5 text-sm font-medium transition ${
              tab === item.key ? "border-[#7547E8] text-[#6335D1]" : "border-transparent text-[#6F6B7D] hover:text-[#191725]"
            }`}
          >
            {item.label}
            {item.count !== undefined && (
              <span className={`rounded-md px-1.5 py-0.5 text-[10px] font-semibold ${tab === item.key ? "bg-[#F0EAFF] text-[#6335D1]" : "bg-[#F1F3F7] text-[#6F6B7D]"}`}>
                {item.count}
              </span>
            )}
          </button>
        ))}
      </nav>

      {tab === "review" &&
        (atRisk.length ? (
          <div className="space-y-3">
            <p className="text-xs text-[#6F6B7D]">
              Code that depends on this change but was <span className="font-semibold text-[#191725]">not edited</span> in it,
              highest priority first. These are the places a reviewer is most likely to miss.
            </p>
            {atRisk.map((obligation, index) => (
              <ObligationCard key={obligation.obligation_id} obligation={obligation} defaultOpen={index === 0} {...shared} />
            ))}
          </div>
        ) : (
          <div className="flex items-start gap-3 rounded-xl border border-emerald-200 bg-emerald-50 p-5">
            <CheckCircle2 className="mt-0.5 h-5 w-5 text-emerald-600" />
            <div>
              <p className="text-sm font-semibold text-emerald-900">Nothing outside the change looks affected</p>
              <p className="mt-1 text-xs text-emerald-800">
                {stats.co_changed
                  ? `${stats.co_changed} dependent place${stats.co_changed === 1 ? " was" : "s were"} updated in the same change; see All affected.`
                  : "No other code depends on what changed in a way the analysis can see."}
              </p>
            </div>
          </div>
        ))}

      {tab === "all" && (
        <div className="space-y-3">
          <div className="flex flex-wrap items-center gap-2">
            {(["all", "at_risk", "co_changed", "removed"] as const).map((key) => (
              <button
                key={key}
                type="button"
                onClick={() => setStatusFilter(key)}
                className={`rounded-full border px-3 py-1 text-xs font-medium ${
                  statusFilter === key ? "border-[#7547E8] bg-[#F0EAFF] text-[#6335D1]" : "border-[#EAE8F0] bg-white text-[#6F6B7D]"
                }`}
              >
                {key === "all" ? "All" : STATUS_META[key].label}
              </button>
            ))}
            {changeFilter && changes.get(changeFilter) && (
              <span className="inline-flex items-center gap-1 rounded-full border border-[#CDBDFF] bg-[#FAF8FF] px-3 py-1 text-xs text-[#6335D1]">
                Caused by {displayName(changes.get(changeFilter)!.qualname)}
                <button type="button" onClick={() => setChangeFilter(null)} aria-label="Clear change filter">
                  <X className="h-3 w-3" />
                </button>
              </span>
            )}
            <label className="ml-auto flex h-8 w-full max-w-xs items-center gap-2 rounded-lg border border-[#EAE8F0] bg-white px-2.5 text-xs text-[#6F6B7D]">
              <Search className="h-3.5 w-3.5" />
              <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Filter by name or file…" className="w-full bg-transparent outline-none" />
            </label>
          </div>
          {filtered.map((obligation) => (
            <ObligationCard
              key={obligation.obligation_id}
              obligation={obligation}
              highlighted={highlighted === obligation.obligation_id}
              defaultOpen={highlighted === obligation.obligation_id}
              {...shared}
            />
          ))}
          {!filtered.length && <p className="py-8 text-center text-sm text-[#6F6B7D]">No affected code matches these filters.</p>}
        </div>
      )}

      {tab === "changes" && (
        <ChangeList
          files={result.files}
          changes={result.changes}
          obligations={result.obligations}
          testLinks={result.test_links}
          repositoryUrl={repositoryUrl}
          headSha={result.head_sha}
          baseSha={result.base_sha}
          onShowImpacts={(changeId) => {
            setStatusFilter("all");
            setQuery("");
            setChangeFilter(changeId);
            setTab("all");
          }}
        />
      )}

      {tab === "graph" && (
        <ImpactGraph changes={result.changes} obligations={result.obligations} onSelectObligation={showObligation} />
      )}
    </div>
  );
}
