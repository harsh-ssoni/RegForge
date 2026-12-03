"use client";

import { Check, FileCheck2, FlaskConical, GitCompareArrows, Loader2, Play, ShieldCheck } from "lucide-react";

import { displayName } from "../code-review/presentation";
import { LANGUAGE_LABEL } from "./presentation";
import type { TestTarget } from "./types";

interface TargetPickerProps {
  candidates: TestTarget[];
  selected: Set<string>;
  maxTargets: number;
  hasBase: boolean;
  starting: boolean;
  onToggle: (targetId: string) => void;
  onSelectDefault: () => void;
  onClear: () => void;
  onGenerate: () => void;
}

const STEPS = [
  {
    icon: FileCheck2,
    title: "Tests from the contract",
    text: "Expected results come from docstrings, names and how callers use the code, not from the new implementation.",
  },
  {
    icon: GitCompareArrows,
    title: "Run before and after",
    text: "Each test runs on the parent commit and on this commit, in a sandbox with no network.",
  },
  {
    icon: ShieldCheck,
    title: "Compare and confirm",
    text: "Passed before but fails now is a suspected regression. Tests that never pass are repaired once; divergences are re-run.",
  },
];

export function TargetPicker({
  candidates,
  selected,
  maxTargets,
  hasBase,
  starting,
  onToggle,
  onSelectDefault,
  onClear,
  onGenerate,
}: TargetPickerProps) {
  const supported = candidates.filter((c) => c.supported);
  const changed = candidates.filter((c) => c.role === "changed");
  const dependent = candidates.filter((c) => c.role === "dependent");
  const atLimit = selected.size >= maxTargets;

  return (
    <div className="space-y-5">
      <div className="grid gap-3 md:grid-cols-3">
        {STEPS.map(({ icon: Icon, title, text }, index) => (
          <div key={title} className="rounded-2xl border border-[#EAE8F0] bg-white p-4">
            <div className="flex items-center gap-2">
              <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-[#F0EAFF] text-[#7547E8]">
                <Icon className="h-4 w-4" />
              </span>
              <span className="text-[10px] font-semibold uppercase tracking-[0.1em] text-[#9A96A6]">Step {index + 1}</span>
            </div>
            <p className="mt-2.5 text-sm font-semibold text-[#191725]">{title}</p>
            <p className="mt-1 text-xs leading-5 text-[#6F6B7D]">{text}</p>
          </div>
        ))}
      </div>

      {!hasBase && (
        <p className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-800">
          This commit has no parent, so tests run on this commit only and cannot detect regressions.
        </p>
      )}

      <section className="overflow-hidden rounded-2xl border border-[#EAE8F0] bg-white">
        <header className="flex flex-wrap items-center gap-3 border-b border-[#EAE8F0] px-5 py-4">
          <div className="min-w-0">
            <h2 className="text-sm font-semibold text-[#191725]">Choose what to test</h2>
            <p className="mt-0.5 text-xs text-[#6F6B7D]">
              {changed.length} changed · {dependent.length} depend on the change · up to {maxTargets} per run
            </p>
          </div>
          <div className="ml-auto flex items-center gap-2">
            <button type="button" onClick={onSelectDefault} className="rounded-lg px-2.5 py-1.5 text-xs font-semibold text-[#7547E8] hover:bg-[#F6F3FF]">
              Recommended
            </button>
            <button type="button" onClick={onClear} className="rounded-lg px-2.5 py-1.5 text-xs font-semibold text-[#6F6B7D] hover:bg-[#F6F5F9]">
              Clear
            </button>
            <button
              type="button"
              onClick={onGenerate}
              disabled={!selected.size || starting}
              className="inline-flex h-9 items-center gap-2 rounded-xl bg-[#7547E8] px-4 text-xs font-semibold text-white shadow-[0_6px_18px_rgba(117,71,232,0.28)] transition hover:bg-[#6335D1] disabled:cursor-not-allowed disabled:opacity-50 disabled:shadow-none"
            >
              {starting ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Play className="h-3.5 w-3.5" />}
              Generate &amp; run {selected.size || ""} test{selected.size === 1 ? "" : "s"}
            </button>
          </div>
        </header>

        {candidates.length === 0 ? (
          <div className="px-5 py-10 text-center">
            <FlaskConical className="mx-auto h-7 w-7 text-[#C9C5D3]" />
            <p className="mt-2 text-sm font-semibold text-[#191725]">Nothing to test in this commit</p>
            <p className="mt-1 text-xs text-[#6F6B7D]">
              It changed no functions or methods, and no other code depends on what it changed.
            </p>
          </div>
        ) : (
          <ul className="divide-y divide-[#F4F2F8]">
            {candidates.map((candidate) => {
              const checked = selected.has(candidate.target_id);
              const disabled = !candidate.supported || (!checked && atLimit);
              const maxPriority = Math.max(...supported.map((c) => c.priority), 1);
              return (
                <li key={candidate.target_id}>
                  <button
                    type="button"
                    disabled={disabled}
                    onClick={() => onToggle(candidate.target_id)}
                    title={!candidate.supported ? candidate.unsupported_reason ?? undefined : atLimit && !checked ? `At most ${maxTargets} per run` : undefined}
                    className={`flex w-full items-start gap-3 px-5 py-3.5 text-left transition ${
                      checked ? "bg-[#FAF8FF]" : "hover:bg-[#FAFAFC]"
                    } disabled:cursor-not-allowed ${!candidate.supported ? "opacity-50" : ""}`}
                  >
                    <span
                      className={`mt-0.5 flex h-[18px] w-[18px] shrink-0 items-center justify-center rounded-md border transition ${
                        checked ? "border-[#7547E8] bg-[#7547E8] text-white" : "border-[#D5D1E0] bg-white"
                      }`}
                    >
                      {checked && <Check className="h-3 w-3" strokeWidth={3} />}
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="flex flex-wrap items-center gap-2">
                        <span className="font-mono text-[13px] font-semibold text-[#191725]">{displayName(candidate.qualname)}</span>
                        <span
                          className={`rounded-md px-1.5 py-0.5 text-[10px] font-semibold ${
                            candidate.role === "dependent" ? "bg-red-50 text-red-700" : "bg-[#F0EAFF] text-[#6335D1]"
                          }`}
                        >
                          {candidate.role === "dependent" ? "Depends on the change" : candidate.is_new ? "New" : "Changed"}
                        </span>
                        {candidate.labels.slice(0, 3).map((label) => (
                          <span key={label} className="rounded border border-[#EAE8F0] px-1 font-mono text-[9px] font-semibold text-[#6F6B7D]">
                            {label}
                          </span>
                        ))}
                      </span>
                      <span className="mt-1 block truncate font-mono text-[11px] text-[#9A96A6]">
                        {candidate.file_path}:{candidate.start_line}
                      </span>
                      <span className="mt-1 block text-xs leading-5 text-[#6F6B7D]">
                        {candidate.supported ? candidate.reason : candidate.unsupported_reason}
                      </span>
                    </span>
                    <span className="hidden w-32 shrink-0 flex-col items-end gap-1.5 sm:flex">
                      <span className="text-[10px] font-medium text-[#9A96A6]">
                        {candidate.language ? LANGUAGE_LABEL[candidate.language] : "Not supported"}
                      </span>
                      {candidate.supported && (
                        <span className="h-1.5 w-24 overflow-hidden rounded-full bg-[#F1EFF8]" title={`Priority ${candidate.priority}`}>
                          <span
                            className="block h-full rounded-full bg-gradient-to-r from-[#A98BF5] to-[#7547E8]"
                            style={{ width: `${Math.max(8, (candidate.priority / maxPriority) * 100)}%` }}
                          />
                        </span>
                      )}
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </section>
    </div>
  );
}
