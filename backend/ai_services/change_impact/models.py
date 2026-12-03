"""Data model for the change-impact engine.

The engine follows CodePlan (Bairi et al., 2023): a change is broken into
atomic changes (Table 1 labels), and each label says which dependency
relations to follow to reach code that *may* be affected. RegForge applies
that analysis to review and test generation instead of automated editing:
the affected-but-untouched blocks are what a reviewer and a test generator
should look at.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


# ----------------------------------------------------------------------
# Atomic change labels (CodePlan, Table 1) plus DI (import removed).
# ----------------------------------------------------------------------

CHANGE_LABELS: dict[str, str] = {
    "MMB": "Method body modified",
    "MMS": "Method signature modified",
    "MF": "Field modified",
    "MC": "Class declaration modified",
    "MCC": "Constructor signature modified",
    "MI": "Import modified",
    "AM": "Method added",
    "AF": "Field added",
    "AC": "Class added",
    "ACC": "Constructor added",
    "AI": "Import added",
    "DM": "Method deleted",
    "DF": "Field deleted",
    "DC": "Class deleted",
    "DCC": "Constructor deleted",
    "DI": "Import removed",
}


# Dependency relations, named as in CodePlan: Rel(D, B, rel) is the set of
# blocks connected to B by rel. "M CalledBy X" means X calls M.
RELATIONS = (
    "CalledBy",
    "Overrides",
    "OverriddenBy",
    "BaseClassOf",
    "DerivedClassOf",
    "InstantiatedBy",
    "ConstructedBy",
    "UsedBy",
    "ImportedBy",
)


@dataclass
class DiffHunk:
    old_start: int
    old_lines: int
    new_start: int
    new_lines: int


@dataclass
class FileChange:
    """One file in a commit or comparison, as GitHub reports it."""

    path: str
    status: str  # added | removed | modified | renamed | copied | changed
    previous_path: str | None = None
    additions: int = 0
    deletions: int = 0
    patch: str | None = None
    hunks: list[DiffHunk] = field(default_factory=list)

    @property
    def base_path(self) -> str:
        return self.previous_path or self.path


@dataclass
class CallSite:
    name: str
    receiver: str | None
    line: int
    kind: str = "call"  # call | new | super


@dataclass
class Block:
    """A code block: a class, a function/method, or a file's module scope."""

    block_id: str  # "<path>::<qualname>"
    file_path: str
    language: str
    kind: str  # class | function | method | constructor | module
    name: str
    qualname: str
    parent_class: str | None
    start_line: int
    end_line: int
    symbol_type: str  # class | function | method | module (Neo4j id part)
    signature: str = ""
    body_hash: str = ""
    params: list[dict[str, Any]] = field(default_factory=list)
    escape_signals: set[str] = field(default_factory=set)
    calls: list[CallSite] = field(default_factory=list)
    attribute_uses: set[str] = field(default_factory=set)
    identifiers: set[str] = field(default_factory=set)
    bases: list[str] = field(default_factory=list)
    fields: dict[str, str] = field(default_factory=dict)
    is_test: bool = False

    @property
    def is_callable(self) -> bool:
        return self.kind in {"function", "method", "constructor"}


@dataclass
class AtomicChange:
    change_id: str
    label: str
    file_path: str
    block_id: str
    qualname: str
    kind: str
    start_line: int
    end_line: int
    # "head" when the block exists after the change, else "base".
    side: str
    escaping: bool = False
    details: list[str] = field(default_factory=list)
    before: str | None = None
    after: str | None = None
    member: str | None = None  # field or import name for MF/AF/DF/MI/AI/DI

    @property
    def label_name(self) -> str:
        return CHANGE_LABELS.get(self.label, self.label)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["label_name"] = self.label_name
        return data


@dataclass
class Cause:
    change_id: str
    relation: str
    explanation: str
    evidence_lines: list[int] = field(default_factory=list)
    confidence: str = "resolved"


@dataclass
class Obligation:
    """A block that may need attention because of the change."""

    obligation_id: str
    block_id: str
    file_path: str
    qualname: str
    kind: str
    start_line: int
    end_line: int
    exists_in_head: bool
    # at_risk: untouched by the change; co_changed: also edited; removed.
    status: str
    is_test: bool
    causes: list[Cause] = field(default_factory=list)
    priority: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ImpactReport:
    base_sha: str | None
    head_sha: str | None
    files: list[dict[str, Any]]
    changes: list[AtomicChange]
    obligations: list[Obligation]
    test_links: list[dict[str, Any]]
    warnings: list[str] = field(default_factory=list)

    def stats(self) -> dict[str, Any]:
        labels: dict[str, int] = {}
        for change in self.changes:
            labels[change.label] = labels.get(change.label, 0) + 1
        return {
            "files_changed": len(self.files),
            "atomic_changes": len(self.changes),
            "change_labels": labels,
            "obligations": len(self.obligations),
            "at_risk": sum(1 for o in self.obligations if o.status == "at_risk"),
            "co_changed": sum(1 for o in self.obligations if o.status == "co_changed"),
            "removed": sum(1 for o in self.obligations if o.status == "removed"),
            "affected_tests": sum(1 for o in self.obligations if o.is_test),
            "covering_tests": len({link["test_block_id"] for link in self.test_links}),
        }

    def to_dict(self) -> dict[str, Any]:
        edges = [
            {
                "source": cause.change_id,
                "target": obligation.obligation_id,
                "relation": cause.relation,
                "confidence": cause.confidence,
            }
            for obligation in self.obligations
            for cause in obligation.causes
        ]
        return {
            "base_sha": self.base_sha,
            "head_sha": self.head_sha,
            "stats": self.stats(),
            "files": self.files,
            "changes": [change.to_dict() for change in self.changes],
            "obligations": [obligation.to_dict() for obligation in self.obligations],
            "edges": edges,
            "test_links": self.test_links,
            "warnings": self.warnings,
        }
