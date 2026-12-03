"use client";

import { ArrowUpRight, FileCode2, FlaskConical } from "lucide-react";

import { displayName, labelTone, sourceUrl } from "./presentation";
import type { AtomicChange, ImpactFile, Obligation, TestLink } from "./types";

interface ChangeListProps {
  files: ImpactFile[];
  changes: AtomicChange[];
  obligations: Obligation[];
  testLinks: TestLink[];
  repositoryUrl?: string;
  headSha: string | null;
  baseSha: string | null;
  onShowImpacts: (changeId: string) => void;
}

const FILE_STATUS_TONE: Record<string, string> = {
  added: "text-emerald-700 bg-emerald-50",
  removed: "text-red-700 bg-red-50",
  renamed: "text-[#2F6FD1] bg-[#EEF6FF]",
};

export function ChangeList({
  files,
  changes,
  obligations,
  testLinks,
  repositoryUrl,
  headSha,
  baseSha,
  onShowImpacts,
}: ChangeListProps) {
  const byId = new Map(changes.map((change) => [change.change_id, change]));
  const impactCount = new Map<string, number>();
  for (const obligation of obligations) {
    for (const cause of obligation.causes) {
      impactCount.set(cause.change_id, (impactCount.get(cause.change_id) ?? 0) + 1);
    }
  }
  const testsFor = new Map<string, TestLink[]>();
  for (const link of testLinks) {
    testsFor.set(link.change_id, [...(testsFor.get(link.change_id) ?? []), link]);
  }

  const withChanges = files.filter((file) => file.change_ids.length > 0);
  const other = files.filter((file) => file.change_ids.length === 0);

  return (
    <div className="space-y-4">
      {withChanges.length === 0 && (
        <p className="rounded-xl border border-dashed border-[#DCD8E8] bg-white p-6 text-center text-sm text-[#6F6B7D]">
          No code-level changes were found in supported languages (Python, JavaScript, TypeScript, Java).
        </p>
      )}

      {withChanges.map((file) => (
        <section key={file.path} className="overflow-hidden rounded-xl border border-[#EAE8F0] bg-white">
          <header className="flex items-center gap-2 border-b border-[#F1EFF8] bg-[#FAF9FD] px-4 py-2.5">
            <FileCode2 className="h-4 w-4 shrink-0 text-[#7547E8]" />
            <span className="min-w-0 truncate font-mono text-xs font-semibold text-[#191725]">
              {file.previous_path && file.previous_path !== file.path ? `${file.previous_path} → ` : ""}
              {file.path}
            </span>
            <span className={`rounded px-1.5 py-0.5 text-[10px] font-semibold capitalize ${FILE_STATUS_TONE[file.status] ?? "bg-[#F1F3F7] text-[#6F6B7D]"}`}>
              {file.status}
            </span>
            <span className="ml-auto shrink-0 font-mono text-[11px]">
              <span className="text-emerald-700">+{file.additions}</span>{" "}
              <span className="text-red-600">−{file.deletions}</span>
            </span>
          </header>
          <ul className="divide-y divide-[#F1EFF8]">
            {file.change_ids.map((id) => byId.get(id)).filter(Boolean).map((change) => {
              const c = change as AtomicChange;
              const impacts = impactCount.get(c.change_id) ?? 0;
              const tests = testsFor.get(c.change_id) ?? [];
              const href = sourceUrl(repositoryUrl, c.side === "head" ? headSha : baseSha, c.file_path, c.start_line, c.end_line);
              return (
                <li key={c.change_id} className="px-4 py-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className={`rounded border px-1.5 py-0.5 font-mono text-[10px] font-semibold ${labelTone(c.label)}`}>{c.label}</span>
                    <span className="text-xs text-[#6F6B7D]">{c.label_name}</span>
                    <span className="font-mono text-xs font-semibold text-[#191725]">
                      {displayName(c.qualname)}
                      {c.member ? <span className="text-[#6F6B7D]"> · {c.member}</span> : null}
                    </span>
                    {c.label === "MMB" && (
                      <span className={`rounded px-1.5 py-0.5 text-[10px] font-semibold ${c.escaping ? "bg-[#F0EAFF] text-[#6335D1]" : "bg-[#F1F3F7] text-[#9A96A6]"}`}>
                        {c.escaping ? "visible to callers" : "internal only"}
                      </span>
                    )}
                    <span className="ml-auto flex items-center gap-3">
                      {impacts > 0 && (
                        <button type="button" onClick={() => onShowImpacts(c.change_id)} className="text-xs font-semibold text-[#7547E8] hover:text-[#6335D1]">
                          {impacts} affected
                        </button>
                      )}
                      {href && (
                        <a href={href} target="_blank" rel="noreferrer" aria-label="Open on GitHub" className="text-[#9A96A6] hover:text-[#7547E8]">
                          <ArrowUpRight className="h-3.5 w-3.5" />
                        </a>
                      )}
                    </span>
                  </div>
                  {c.details.length > 0 && (
                    <ul className="mt-1.5 space-y-0.5">
                      {c.details.slice(0, 4).map((detail) => (
                        <li key={detail} className="truncate font-mono text-[11px] text-[#6F6B7D]" title={detail}>· {detail}</li>
                      ))}
                    </ul>
                  )}
                  {(c.before || c.after) && (c.label === "MMS" || c.label === "MCC" || c.label === "MC") && (
                    <div className="mt-2 space-y-1 rounded-lg bg-[#FAF9FD] p-2 font-mono text-[11px]">
                      {c.before && <p className="truncate text-red-700" title={c.before}>− {c.before}</p>}
                      {c.after && <p className="truncate text-emerald-700" title={c.after}>+ {c.after}</p>}
                    </div>
                  )}
                  {tests.length > 0 && (
                    <p className="mt-2 flex flex-wrap items-center gap-1.5 text-[11px] text-[#2F6FD1]">
                      <FlaskConical className="h-3 w-3" />
                      Exercised by {tests.slice(0, 3).map((t) => displayName(t.qualname)).join(", ")}
                      {tests.length > 3 ? ` and ${tests.length - 3} more` : ""}
                    </p>
                  )}
                </li>
              );
            })}
          </ul>
        </section>
      ))}

      {other.length > 0 && (
        <details className="rounded-xl border border-[#EAE8F0] bg-white px-4 py-3">
          <summary className="cursor-pointer text-xs font-semibold text-[#6F6B7D]">
            {other.length} other changed file{other.length === 1 ? "" : "s"} with no code-level changes
          </summary>
          <ul className="mt-2 space-y-1">
            {other.map((file) => (
              <li key={file.path} className="flex items-center gap-2 font-mono text-[11px] text-[#6F6B7D]">
                <span className="min-w-0 truncate">{file.path}</span>
                <span className="ml-auto shrink-0 capitalize">{file.analyzed ? file.status : "not analysed"}</span>
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}
