import type { Outcome, ResultKind } from "./types";

export const OUTCOME_META: Record<Outcome, { label: string; tone: string; dot: string; help: string }> = {
  regression: {
    label: "Regression suspected",
    tone: "border-red-200 bg-red-50 text-red-700",
    dot: "bg-red-500",
    help: "Passed before this change and fails after it.",
  },
  suspected_bug: {
    label: "Suspected bug",
    tone: "border-amber-200 bg-amber-50 text-amber-800",
    dot: "bg-amber-500",
    help: "Fails before and after the change; the model judged the code, not the test, to be wrong.",
  },
  behaviour_changed: {
    label: "Behaviour changed",
    tone: "border-[#CFE0FB] bg-[#EEF6FF] text-[#2F6FD1]",
    dot: "bg-[#2F6FD1]",
    help: "Failed before this change and passes after it: the change altered (or fixed) this behaviour.",
  },
  flaky: {
    label: "Flaky",
    tone: "border-orange-200 bg-orange-50 text-orange-700",
    dot: "bg-orange-500",
    help: "Gave a different result when run again; not trustworthy.",
  },
  new_behaviour: {
    label: "New behaviour",
    tone: "border-[#DCD2FB] bg-[#F4F0FF] text-[#6335D1]",
    dot: "bg-[#7547E8]",
    help: "The code did not exist before; the test passes on the new code.",
  },
  fails_both: {
    label: "Fails on both",
    tone: "border-[#E4E1EC] bg-[#F6F5F9] text-[#5F5A6E]",
    dot: "bg-[#9A96A6]",
    help: "Never passed, even after one repair: most likely a wrong test.",
  },
  stable: {
    label: "Stable guard",
    tone: "border-emerald-200 bg-emerald-50 text-emerald-700",
    dot: "bg-emerald-500",
    help: "Passes before and after: safe to add as a regression test.",
  },
  passes: {
    label: "Passes",
    tone: "border-emerald-200 bg-emerald-50 text-emerald-700",
    dot: "bg-emerald-500",
    help: "Passes on this commit; the version before could not be run.",
  },
  not_run: {
    label: "Couldn't run",
    tone: "border-[#E4E1EC] bg-[#F6F5F9] text-[#6F6B7D]",
    dot: "bg-[#C9C5D3]",
    help: "The test could not be executed (missing dependency, unsupported setup or generation failure).",
  },
};

export const KIND_META: Record<ResultKind, { label: string; tone: string }> = {
  passed: { label: "Pass", tone: "bg-emerald-50 text-emerald-700" },
  assertion: { label: "Fail", tone: "bg-red-50 text-red-700" },
  exception: { label: "Error", tone: "bg-red-50 text-red-700" },
  timeout: { label: "Timeout", tone: "bg-orange-50 text-orange-700" },
  absent: { label: "Code absent", tone: "bg-[#F4F0FF] text-[#6335D1]" },
  env: { label: "Missing dependency", tone: "bg-[#F6F5F9] text-[#6F6B7D]" },
  skipped: { label: "Skipped", tone: "bg-[#F6F5F9] text-[#6F6B7D]" },
  missing: { label: "Not run", tone: "bg-[#F6F5F9] text-[#6F6B7D]" },
};

export const RUN_STAGES: { key: string; label: string }[] = [
  { key: "queued", label: "Queued" },
  { key: "snapshots", label: "Fetching both commits" },
  { key: "environment", label: "Preparing sandbox" },
  { key: "generating", label: "Writing tests" },
  { key: "running", label: "Running before & after" },
  { key: "repairing", label: "Repairing failing tests" },
  { key: "confirming", label: "Re-running to confirm" },
];

export const LANGUAGE_LABEL: Record<string, string> = {
  python: "Python · pytest",
  javascript: "JavaScript · node:test",
  typescript: "TypeScript · node:test",
};

export function fileName(path: string): string {
  return path.split("/").pop() ?? path;
}
