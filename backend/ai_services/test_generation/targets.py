"""Choose what to write tests for, from a finished change-impact analysis.

Two kinds of target:

* ``changed``: a function or method the change edited or added. A test of
  it pins down what it does now.
* ``dependent``: code the change did not touch but that depends on what
  changed (an at-risk obligation). Regressions surface here: the caller's
  contract was met before the change and may not be after it.
"""

from __future__ import annotations

import hashlib
from pathlib import PurePosixPath
from typing import Any

from ai_services.change_impact.code_index import is_test_path

CALLABLE_KINDS = {"function", "method", "constructor"}

LANGUAGE_BY_SUFFIX = {
    ".py": "python",
    ".js": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".ts": "typescript",
    ".mts": "typescript",
}
UNSUPPORTED_SUFFIX_REASON = {
    ".jsx": "JSX components need a browser test setup, which is not supported yet.",
    ".tsx": "TSX components need a browser test setup, which is not supported yet.",
    ".java": "Java tests need the project's Maven or Gradle build, which is not supported yet.",
}

# (base weight, reason) for each change label that yields a changed target.
CHANGE_TARGETS: dict[str, tuple[float, str]] = {
    "MMS": (5.0, "Its signature changed"),
    "MMB": (2.0, "Its body changed internally"),
    "MCC": (4.0, "Its constructor changed"),
    "AM": (3.0, "New code"),
    "ACC": (3.0, "New constructor"),
}
ESCAPING_MMB = (4.5, "Its body changed in a way callers can see")
UNTESTED_BONUS = 1.3


def target_id_for(block_id: str) -> str:
    return "t" + hashlib.sha1(block_id.encode("utf-8")).hexdigest()[:10]


def language_for(path: str) -> tuple[str | None, str | None]:
    """(language, reason it is unsupported)."""
    suffix = PurePosixPath(path).suffix.lower()
    if suffix in LANGUAGE_BY_SUFFIX:
        return LANGUAGE_BY_SUFFIX[suffix], None
    return None, UNSUPPORTED_SUFFIX_REASON.get(suffix, "Tests for this language are not supported yet.")


def candidate_targets(result: dict[str, Any]) -> list[dict[str, Any]]:
    """Every testable block in an impact result, most important first."""
    changes = {change["change_id"]: change for change in result.get("changes", [])}
    tested_changes = {link["change_id"] for link in result.get("test_links", [])}
    candidates: dict[str, dict[str, Any]] = {}

    def add(candidate: dict[str, Any]) -> None:
        existing = candidates.get(candidate["block_id"])
        if existing is None or candidate["priority"] > existing["priority"]:
            candidates[candidate["block_id"]] = candidate

    for change in changes.values():
        if change.get("side") != "head" or change.get("kind") not in CALLABLE_KINDS:
            continue
        label = change["label"]
        if label not in CHANGE_TARGETS or is_test_path(change["file_path"]):
            continue
        weight, reason = ESCAPING_MMB if label == "MMB" and change.get("escaping") else CHANGE_TARGETS[label]
        untested = change["change_id"] not in tested_changes
        if untested:
            weight *= UNTESTED_BONUS
        add(_candidate(
            block_id=change["block_id"], file_path=change["file_path"], qualname=change["qualname"],
            kind=change["kind"], start_line=change["start_line"], end_line=change["end_line"],
            role="changed", reason=reason + ("; no existing test reaches it" if untested else ""),
            priority=weight, change_ids=[change["change_id"]], labels=[label],
            is_new=label in {"AM", "ACC"},
        ))

    for obligation in result.get("obligations", []):
        if (
            obligation.get("status") != "at_risk"
            or not obligation.get("exists_in_head")
            or obligation.get("is_test")
            or obligation.get("kind") not in CALLABLE_KINDS
        ):
            continue
        causes = obligation.get("causes", [])
        change_ids = [cause["change_id"] for cause in causes]
        add(_candidate(
            block_id=obligation["block_id"], file_path=obligation["file_path"], qualname=obligation["qualname"],
            kind=obligation["kind"], start_line=obligation["start_line"], end_line=obligation["end_line"],
            role="dependent",
            reason=causes[0]["explanation"] if causes else "Depends on changed code",
            priority=float(obligation.get("priority") or 0.0),
            change_ids=change_ids,
            labels=sorted({changes[cid]["label"] for cid in change_ids if cid in changes}),
            is_new=False,
        ))

    ordered = sorted(
        candidates.values(),
        key=lambda c: (not c["supported"], -c["priority"], c["file_path"], c["start_line"]),
    )
    return ordered


def _candidate(**fields: Any) -> dict[str, Any]:
    language, unsupported = language_for(fields["file_path"])
    if language and "<" in fields["qualname"]:
        language, unsupported = None, "Anonymous or nested code cannot be imported by a test."
    return {
        "target_id": target_id_for(fields["block_id"]),
        **fields,
        "priority": round(float(fields["priority"]), 2),
        "language": language,
        "supported": language is not None,
        "unsupported_reason": unsupported,
    }


def select_targets(
    result: dict[str, Any], requested_ids: list[str] | None, limit: int
) -> list[dict[str, Any]]:
    """The requested targets (or the top ``limit`` supported ones)."""
    supported = [c for c in candidate_targets(result) if c["supported"]]
    if requested_ids:
        wanted = set(requested_ids)
        chosen = [c for c in supported if c["target_id"] in wanted]
    else:
        chosen = supported
    return chosen[:limit]
