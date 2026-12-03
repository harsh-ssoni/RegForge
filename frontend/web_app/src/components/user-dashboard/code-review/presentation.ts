import type { Confidence, ObligationStatus } from "./types";

/** Tone of an atomic change label: deletions break callers, modifications may. */
export function labelTone(label: string): string {
  if (label.startsWith("D")) return "border-red-200 bg-red-50 text-red-700";
  if (label.startsWith("A")) return "border-emerald-200 bg-emerald-50 text-emerald-700";
  return "border-amber-200 bg-amber-50 text-amber-800";
}

export const STATUS_META: Record<ObligationStatus, { label: string; hint: string; tone: string; dot: string }> = {
  at_risk: {
    label: "At risk",
    hint: "Depends on the change but was not edited in it",
    tone: "border-red-200 bg-red-50 text-red-700",
    dot: "bg-red-500",
  },
  co_changed: {
    label: "Changed too",
    hint: "Edited in the same change; check the edits agree",
    tone: "border-amber-200 bg-amber-50 text-amber-800",
    dot: "bg-amber-500",
  },
  removed: {
    label: "Removed",
    hint: "No longer exists after the change",
    tone: "border-[#E3E0EC] bg-[#F4F3F8] text-[#6F6B7D]",
    dot: "bg-[#9A96A6]",
  },
};

export const RELATION_LABEL: Record<string, string> = {
  CalledBy: "calls it",
  InstantiatedBy: "creates it",
  Overrides: "overridden by it",
  OverriddenBy: "overrides it",
  BaseClassOf: "subclass",
  DerivedClassOf: "base class",
  ConstructedBy: "constructor",
  UsedBy: "uses field",
  ImportedBy: "uses import",
};

export const CONFIDENCE_META: Record<Confidence, { label: string; hint: string; weak: boolean }> = {
  local: { label: "same file", hint: "Resolved to a definition in the same file", weak: false },
  import: { label: "via import", hint: "Resolved through the file's imports", weak: false },
  self: { label: "via class", hint: "Resolved through the class and its base classes", weak: false },
  resolved: { label: "structural", hint: "Class hierarchy or field relation", weak: false },
  name_match: { label: "name match", hint: "Matched by name only; may be a different function", weak: true },
};

export const STAGES = [
  { key: "queued", label: "Queued" },
  { key: "diff", label: "Reading the diff" },
  { key: "snapshots", label: "Downloading both revisions" },
  { key: "analysis", label: "Tracing impact" },
] as const;

export function shortSha(sha: string | null | undefined): string {
  return sha ? sha.slice(0, 7) : "—";
}

export function displayName(qualname: string): string {
  return qualname === "<module>" ? "module scope" : qualname.split("@")[0];
}

export function relativeTime(value: string | null | undefined): string {
  if (!value) return "";
  const minutes = Math.max(0, Math.floor((Date.now() - new Date(value).getTime()) / 60000));
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes}m ago`;
  if (minutes < 1440) return `${Math.floor(minutes / 60)}h ago`;
  return `${Math.floor(minutes / 1440)}d ago`;
}

/** Link to a line range on GitHub at an exact commit. */
export function sourceUrl(
  repositoryUrl: string | undefined,
  sha: string | null | undefined,
  path: string,
  start?: number,
  end?: number,
): string | null {
  if (!repositoryUrl || !sha) return null;
  const encoded = path.split("/").map(encodeURIComponent).join("/");
  const range = start ? `#L${start}${end && end !== start ? `-L${end}` : ""}` : "";
  return `${repositoryUrl.replace(/\/$/, "")}/blob/${sha}/${encoded}${range}`;
}
