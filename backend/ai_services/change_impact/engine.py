"""Change-impact engine: one entry point shared by Code Review and Test
Generation.

    base snapshot ─┐                ┌─► atomic changes (Table 1 labels)
                   ├─► CodeIndex D ─┤
    head snapshot ─┘    and D'      └─► obligations: blocks that may need
                                         review/tests, each with its causes

The head revision is parsed in full. The base revision reuses the head's
parsed files and re-parses only the files the change touched, so the cost
is roughly one repository parse.
"""

from __future__ import annotations

import re
from pathlib import Path

from ai_services.abstract_syntax_tree.parser.language_parser import FAILED_LANGUAGES, detect_language
from ai_services.change_impact.change_classifier import ChangeClassifier
from ai_services.change_impact.code_index import CodeIndex
from ai_services.change_impact.impact_planner import ImpactPlanner
from ai_services.change_impact.models import DiffHunk, FileChange, ImpactReport

HUNK_HEADER = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", re.MULTILINE)


def parse_hunks(patch: str | None) -> list[DiffHunk]:
    if not patch:
        return []
    return [
        DiffHunk(
            old_start=int(m.group(1)), old_lines=int(m.group(2) or 1),
            new_start=int(m.group(3)), new_lines=int(m.group(4) or 1),
        )
        for m in HUNK_HEADER.finditer(patch)
    ]


def build_indexes(
    base_root: Path | None,
    head_root: Path,
    file_changes: list[FileChange],
) -> tuple[CodeIndex, CodeIndex]:
    head = CodeIndex.from_directory(head_root)
    if base_root is None:  # first commit: everything is new
        return CodeIndex({}), head
    reparse = [fc.base_path for fc in file_changes if fc.status != "added"]
    absent_in_base = [fc.path for fc in file_changes if fc.status == "added" or fc.path != fc.base_path]
    base = head.derive(base_root, changed_paths=reparse, removed_paths=absent_in_base)
    return base, head


def analyze_change(
    *,
    base_root: Path | None,
    head_root: Path,
    file_changes: list[FileChange],
    base_sha: str | None = None,
    head_sha: str | None = None,
) -> ImpactReport:
    for fc in file_changes:
        if not fc.hunks:
            fc.hunks = parse_hunks(fc.patch)

    base, head = build_indexes(base_root, head_root, file_changes)
    base.build_relations()
    head.build_relations()

    changes = ChangeClassifier(base, head).classify(file_changes)
    planner = ImpactPlanner(base, head, file_changes)
    obligations = planner.plan(changes)
    test_links = planner.test_links(changes)

    warnings: list[str] = []
    if planner.truncated:
        warnings.append("The change affects more code than one report holds; the lowest-priority items were left out.")
    if any(fc.patch is None and fc.status == "modified" for fc in file_changes):
        warnings.append("GitHub did not return a diff for some large files; they were compared from the snapshots.")
    affected = sorted({
        language for language in FAILED_LANGUAGES
        if any(detect_language(fc.path) == language for fc in file_changes)
    })
    if affected:
        warnings.append(
            f"The {', '.join(affected)} parser could not be loaded, so changes in those files were not "
            "analysed. Run the analysis again; if it persists, rebuild the backend image."
        )

    changes_by_file: dict[str, list[str]] = {}
    for change in changes:
        changes_by_file.setdefault(change.file_path, []).append(change.change_id)

    files = []
    for fc in file_changes:
        indexed = fc.path in head.files or fc.base_path in base.files
        language = (head.files.get(fc.path) or base.files.get(fc.base_path))
        files.append({
            "path": fc.path,
            "previous_path": fc.previous_path,
            "status": fc.status,
            "additions": fc.additions,
            "deletions": fc.deletions,
            "language": language.language if language else None,
            "analyzed": indexed,
            "is_test": bool(language and language.is_test),
            "hunks": [h.__dict__ for h in fc.hunks],
            "change_ids": changes_by_file.get(fc.path, []) + (
                changes_by_file.get(fc.base_path, []) if fc.base_path != fc.path else []
            ),
        })

    return ImpactReport(
        base_sha=base_sha, head_sha=head_sha, files=files, changes=changes,
        obligations=obligations, test_links=test_links, warnings=warnings,
    )
