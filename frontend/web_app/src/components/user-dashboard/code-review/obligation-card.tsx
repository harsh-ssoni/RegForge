"use client";

import { ArrowUpRight, ChevronDown, FlaskConical } from "lucide-react";
import { useState } from "react";

import {
  CONFIDENCE_META,
  RELATION_LABEL,
  STATUS_META,
  displayName,
  labelTone,
  sourceUrl,
} from "./presentation";
import type { AtomicChange, Obligation } from "./types";

interface ObligationCardProps {
  obligation: Obligation;
  changes: Map<string, AtomicChange>;
  repositoryUrl?: string;
  headSha: string | null;
  baseSha: string | null;
  maxPriority: number;
  defaultOpen?: boolean;
  highlighted?: boolean;
}

export function ObligationCard({
  obligation,
  changes,
  repositoryUrl,
  headSha,
  baseSha,
  maxPriority,
  defaultOpen = false,
  highlighted = false,
}: ObligationCardProps) {
  const [open, setOpen] = useState(defaultOpen);
  const status = STATUS_META[obligation.status];
  const href = sourceUrl(
    repositoryUrl,
    obligation.exists_in_head ? headSha : baseSha,
    obligation.file_path,
    obligation.start_line,
    obligation.end_line,
  );
  const weight = maxPriority > 0 ? Math.max(8, Math.round((obligation.priority / maxPriority) * 100)) : 0;

  return (
    <article
      id={`obligation-${obligation.obligation_id}`}
      className={`rounded-xl border bg-white transition ${
        highlighted ? "border-[#9F82F0] shadow-[0_0_0_3px_rgba(117,71,232,0.12)]" : "border-[#EAE8F0]"
      }`}
    >
      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        aria-expanded={open}
        className="flex w-full items-start gap-3 px-4 py-3.5 text-left"
      >
        <span className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${status.dot}`} />
        <span className="min-w-0 flex-1">
          <span className="flex flex-wrap items-center gap-2">
            <span className="font-mono text-sm font-semibold text-[#191725]">{displayName(obligation.qualname)}</span>
            <span className={`rounded-md border px-1.5 py-0.5 text-[10px] font-semibold ${status.tone}`} title={status.hint}>
              {status.label}
            </span>
            {obligation.is_test && (
              <span className="inline-flex items-center gap-1 rounded-md bg-[#EEF6FF] px-1.5 py-0.5 text-[10px] font-semibold text-[#2F6FD1]">
                <FlaskConical className="h-3 w-3" /> Test
              </span>
            )}
          </span>
          <span className="mt-1 block truncate font-mono text-[11px] text-[#6F6B7D]">
            {obligation.file_path}:{obligation.start_line}
          </span>
          <span className="mt-2 block text-xs leading-5 text-[#4A4658]">{obligation.causes[0]?.explanation}</span>
        </span>
        <span className="flex shrink-0 flex-col items-end gap-2">
          <span className="text-[10px] font-semibold uppercase tracking-[0.08em] text-[#9A96A6]">
            Priority {obligation.priority.toFixed(1)}
          </span>
          <span className="h-1.5 w-20 overflow-hidden rounded-full bg-[#F1EFF8]">
            <span className="block h-full rounded-full bg-[#7547E8]" style={{ width: `${weight}%` }} />
          </span>
          <ChevronDown className={`h-4 w-4 text-[#9A96A6] transition ${open ? "rotate-180" : ""}`} />
        </span>
      </button>

      {open && (
        <div className="space-y-3 border-t border-[#F1EFF8] px-4 py-3.5">
          <p className="text-[11px] font-semibold uppercase tracking-[0.08em] text-[#9A96A6]">
            Why it needs a look ({obligation.causes.length})
          </p>
          <ol className="space-y-2.5">
            {obligation.causes.map((cause) => {
              const change = changes.get(cause.change_id);
              const confidence = CONFIDENCE_META[cause.confidence] ?? CONFIDENCE_META.resolved;
              return (
                <li key={`${cause.change_id}-${cause.relation}`} className="rounded-lg bg-[#FAF9FD] p-3">
                  <div className="flex flex-wrap items-center gap-1.5">
                    {change && (
                      <span className={`rounded border px-1.5 py-0.5 font-mono text-[10px] font-semibold ${labelTone(change.label)}`} title={change.label_name}>
                        {change.label}
                      </span>
                    )}
                    {change && <span className="font-mono text-[11px] font-semibold text-[#191725]">{displayName(change.qualname)}</span>}
                    <span className="text-[11px] text-[#9A96A6]">→</span>
                    <span className="rounded bg-[#F0EAFF] px-1.5 py-0.5 text-[10px] font-semibold text-[#6335D1]">
                      {RELATION_LABEL[cause.relation] ?? cause.relation}
                    </span>
                    <span
                      title={confidence.hint}
                      className={`rounded px-1.5 py-0.5 text-[10px] font-medium ${
                        confidence.weak ? "bg-amber-50 text-amber-800" : "bg-[#F1F3F7] text-[#6F6B7D]"
                      }`}
                    >
                      {confidence.label}
                    </span>
                  </div>
                  <p className="mt-2 text-xs leading-5 text-[#4A4658]">{cause.explanation}</p>
                  {change && change.details.length > 1 && (
                    <ul className="mt-2 space-y-0.5">
                      {change.details.slice(1, 4).map((detail) => (
                        <li key={detail} className="truncate font-mono text-[11px] text-[#6F6B7D]">· {detail}</li>
                      ))}
                    </ul>
                  )}
                </li>
              );
            })}
          </ol>
          {href && (
            <a
              href={href}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 text-xs font-semibold text-[#7547E8] hover:text-[#6335D1]"
            >
              Open on GitHub <ArrowUpRight className="h-3.5 w-3.5" />
            </a>
          )}
        </div>
      )}
    </article>
  );
}
