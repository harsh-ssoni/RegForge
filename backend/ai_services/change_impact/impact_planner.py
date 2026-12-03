"""Change may-impact analysis (CodePlan, Table 1, last column).

For every atomic change the planner follows the dependency relations the
rule names, in the base graph D and/or the head graph D', and records each
reached block as an *obligation* with the cause that produced it.

CodePlan sends every obligation to an LLM to edit. RegForge instead sorts
them by status, because the interesting ones for review and testing are the
blocks the author did NOT touch:

    at_risk     depends on the change but was not edited in it
    co_changed  was edited in the same change: check it is consistent
    removed     no longer exists at head
"""

from __future__ import annotations

import re

from ai_services.change_impact.code_index import CodeIndex
from ai_services.change_impact.models import AtomicChange, Cause, FileChange, Obligation

MAX_OBLIGATIONS = 400
MAX_TEST_HOPS = 2

# label -> [(graph, relation, target)] where graph is "D" (base) or "D'"
# (head) and target says which block the relation starts from.
RULES: dict[str, list[tuple[str, str, str]]] = {
    "MMB": [("D", "CalledBy", "self")],  # only when the change escapes
    "MMS": [("D", "CalledBy", "self"), ("D", "Overrides", "self"), ("D", "OverriddenBy", "self"),
            ("D'", "Overrides", "self"), ("D'", "OverriddenBy", "self")],
    "MF": [("D", "UsedBy", "self"), ("D", "ConstructedBy", "self"), ("D", "BaseClassOf", "self"),
           ("D", "DerivedClassOf", "self")],
    "MC": [("D", "InstantiatedBy", "self"), ("D", "BaseClassOf", "self"), ("D", "DerivedClassOf", "self"),
           ("D'", "BaseClassOf", "self"), ("D'", "DerivedClassOf", "self")],
    "MCC": [("D", "InstantiatedBy", "class"), ("D", "BaseClassOf", "class"), ("D", "DerivedClassOf", "class")],
    "MI": [("D", "ImportedBy", "self")],
    "AM": [("D", "BaseClassOf", "class"), ("D", "DerivedClassOf", "class"), ("D'", "CalledBy", "self")],
    "AF": [("D", "ConstructedBy", "self"), ("D", "BaseClassOf", "self"), ("D", "DerivedClassOf", "self")],
    "AC": [],
    "ACC": [("D", "InstantiatedBy", "class"), ("D", "BaseClassOf", "class"), ("D", "DerivedClassOf", "class")],
    "AI": [],
    "DM": [("D", "CalledBy", "self"), ("D", "Overrides", "self"), ("D", "OverriddenBy", "self")],
    "DF": [("D", "UsedBy", "self"), ("D", "ConstructedBy", "self"), ("D", "BaseClassOf", "self"),
           ("D", "DerivedClassOf", "self")],
    "DC": [("D", "InstantiatedBy", "self"), ("D", "BaseClassOf", "self"), ("D", "DerivedClassOf", "self")],
    "DCC": [("D", "InstantiatedBy", "class"), ("D", "BaseClassOf", "class"), ("D", "DerivedClassOf", "class")],
    "DI": [("D'", "ImportedBy", "self")],
}

BREAKING = {"DM", "DC", "DCC", "DI"}
SIGNATURE = {"MMS", "MCC"}
DIRECT_RELATIONS = {"CalledBy", "InstantiatedBy", "ImportedBy", "UsedBy"}
STATUS_WEIGHT = {"at_risk": 1.5, "co_changed": 1.0, "removed": 0.3}
MODULE_NAME = re.compile(r"^assign:(?:export )?(?:const |let |var )?([A-Za-z_]\w*)")


def _short(qualname: str) -> str:
    return qualname.split("@", 1)[0]


class ImpactPlanner:
    def __init__(self, base: CodeIndex, head: CodeIndex, file_changes: list[FileChange]):
        self.base = base
        self.head = head
        # head path <-> base path for renamed files
        self.base_to_head: dict[str, str | None] = {}
        self.head_to_base: dict[str, str] = {}
        for fc in file_changes:
            if fc.status == "removed":
                self.base_to_head[fc.base_path] = None
            elif fc.previous_path and fc.previous_path != fc.path:
                self.base_to_head[fc.previous_path] = fc.path
                self.head_to_base[fc.path] = fc.previous_path
        self.obligations: dict[str, Obligation] = {}
        self.changed_blocks: set[str] = set()
        self.labels: dict[str, str] = {}
        self.truncated = False
        self._extra = 0

    # ------------------------------------------------------------------
    # Block id translation between revisions
    # ------------------------------------------------------------------

    def _to_base(self, head_block_id: str) -> str:
        path, _, qualname = head_block_id.partition("::")
        return f"{self.head_to_base.get(path, path)}::{qualname}"

    def _to_head(self, base_block_id: str) -> str | None:
        path, _, qualname = base_block_id.partition("::")
        if path in self.base_to_head:
            mapped = self.base_to_head[path]
            return f"{mapped}::{qualname}" if mapped else None
        return base_block_id

    # ------------------------------------------------------------------

    def plan(self, changes: list[AtomicChange]) -> list[Obligation]:
        for change in changes:
            self.labels[change.change_id] = change.label
            head_id = change.block_id if change.side == "head" else self._to_head(change.block_id)
            if head_id:
                self.changed_blocks.add(head_id)
        for change in changes:
            self._apply(change)
        return self.sorted_obligations()

    def expand(self, block_id: str, label: str, detail: str) -> list[Obligation]:
        """Adaptive step: treat ``block_id`` (head) as changed with ``label``
        and return the obligations that creates. Used when a reviewer or the
        LLM decides an at-risk block must change too."""
        block = self.head.block(block_id)
        if block is None:
            return []
        self._extra += 1
        change = AtomicChange(
            change_id=f"x{self._extra}", label=label, file_path=block.file_path, block_id=block_id,
            qualname=block.qualname, kind=block.kind, start_line=block.start_line,
            end_line=block.end_line, side="head", escaping=True, details=[detail],
        )
        before = set(self.obligations)
        self.labels[change.change_id] = label
        self.changed_blocks.add(block_id)
        self._apply(change)
        return [self.obligations[o] for o in self.obligations if o not in before]

    def sorted_obligations(self) -> list[Obligation]:
        return sorted(self.obligations.values(), key=lambda o: (-o.priority, o.file_path, o.start_line))

    # ------------------------------------------------------------------

    def _apply(self, change: AtomicChange) -> None:
        if change.label == "MMB" and not change.escaping:
            return
        if change.kind == "module":
            if change.label == "MMB":
                self._module_change(change)
                return
        for graph_name, relation, target in RULES.get(change.label, []):
            graph = self.base if graph_name == "D" else self.head
            start = change.block_id
            if graph_name == "D" and change.side == "head":
                start = self._to_base(start)
            if graph_name == "D'" and change.side == "base":
                mapped = self._to_head(start)
                if not mapped:
                    continue
                start = mapped
            if target == "class":
                block = graph.block(start)
                if block is None or not block.parent_class:
                    continue
                start = f"{block.file_path}::{block.parent_class}"
            for affected_id, lines, confidence in graph.rel(start, relation, member=change.member):
                head_id = self._to_head(affected_id) if graph_name == "D" else affected_id
                self._record(change, relation, affected_id, head_id, graph, lines, confidence)

    def _module_change(self, change: AtomicChange) -> None:
        names = set()
        for detail in change.details:
            signal = detail.split(": ", 1)[-1]
            match = MODULE_NAME.match(signal)
            if match:
                names.add(match.group(1))
        base_path = self._to_base(change.block_id).partition("::")[0]
        self.base.build_relations()
        for importer in sorted(self.base.importers.get(base_path, set())):
            for block in self.base.files[importer].blocks.values():
                used = names & block.identifiers
                if used and block.kind != "class":
                    member = sorted(used)[0]
                    self._record(change, "ImportedBy", block.block_id, self._to_head(block.block_id),
                                 self.base, [], "import", member=member)

    def _record(self, change, relation, graph_block_id, head_id, graph, lines, confidence, member=None) -> None:
        if head_id == change.block_id or graph_block_id == change.block_id:
            return
        exists = head_id is not None and self.head.block(head_id) is not None
        block = self.head.block(head_id) if exists else graph.block(graph_block_id)
        if block is None:
            return
        key = head_id if exists else graph_block_id
        obligation = self.obligations.get(key)
        if obligation is None:
            if len(self.obligations) >= MAX_OBLIGATIONS:
                self.truncated = True
                return
            status = "removed" if not exists else ("co_changed" if head_id in self.changed_blocks else "at_risk")
            obligation = Obligation(
                obligation_id=f"o{len(self.obligations) + 1}", block_id=key, file_path=block.file_path,
                qualname=block.qualname, kind=block.kind, start_line=block.start_line,
                end_line=block.end_line, exists_in_head=exists, status=status, is_test=block.is_test,
            )
            self.obligations[key] = obligation
        if any(c.change_id == change.change_id and c.relation == relation for c in obligation.causes):
            return
        obligation.causes.append(Cause(
            change_id=change.change_id, relation=relation,
            explanation=self._explain(change, relation, obligation.qualname, lines, member or change.member),
            evidence_lines=sorted(lines), confidence=confidence,
        ))
        obligation.priority = round(sum(self._weight(c, obligation) for c in obligation.causes), 2)

    def _weight(self, cause: Cause, obligation: Obligation) -> float:
        change_label = self.labels.get(cause.change_id, "")
        if change_label in BREAKING and cause.relation in DIRECT_RELATIONS:
            base = 5.0
        elif change_label in SIGNATURE and cause.relation in DIRECT_RELATIONS:
            base = 4.0
        elif cause.relation in {"Overrides", "OverriddenBy", "UsedBy", "ConstructedBy"} or change_label == "MMB":
            base = 3.0
        elif cause.relation in {"BaseClassOf", "DerivedClassOf"}:
            base = 2.0
        else:
            base = 1.0
        if cause.confidence == "name_match":
            base *= 0.6
        weight = base * STATUS_WEIGHT[obligation.status]
        return weight * (0.8 if obligation.is_test else 1.0)

    @staticmethod
    def _explain(change: AtomicChange, relation: str, affected: str, lines: list[int], member: str | None) -> str:
        changed = f"`{_short(change.qualname)}`"
        who = f"`{_short(affected)}`"
        where = f" (line {', '.join(str(l) for l in sorted(lines)[:3])})" if lines else ""
        what = change.label_name.lower()
        detail = f": {change.details[0]}" if change.details else ""
        if relation == "CalledBy":
            if change.label == "AM":
                return f"{who} calls {changed}{where}, which is new in this change"
            if change.label == "DM":
                return f"{who} calls {changed}{where}, which this change deletes"
            aspect = {"MMS": "signature changed", "MMB": "behaviour changed"}.get(change.label, what)
            return f"{who} calls {changed}{where}, whose {aspect}{detail}"
        if relation == "InstantiatedBy":
            return f"{who} creates {changed}{where}; {what}{detail}"
        if relation == "Overrides":
            return f"{changed} overrides {who}; {what}{detail}, so the two may no longer agree"
        if relation == "OverriddenBy":
            return f"{who} overrides {changed}; {what}{detail}, so the two may no longer agree"
        if relation == "BaseClassOf":
            return f"{who} is a subclass of {changed}; {what}{detail}"
        if relation == "DerivedClassOf":
            return f"{who} is a base class of {changed}; {what}{detail}"
        if relation == "ConstructedBy":
            return f"{who} constructs {changed}; {what}{detail}, so initialisation may need updating"
        if relation == "UsedBy":
            return f"{who} uses field `{member}` of {changed}; {what}"
        if relation == "ImportedBy":
            return f"{who} uses `{member}`, which changed: {what}{detail}"
        return f"{who} is related to {changed} by {relation}"

    # ------------------------------------------------------------------
    # Existing tests that exercise the change
    # ------------------------------------------------------------------

    def test_links(self, changes: list[AtomicChange]) -> list[dict]:
        self.head.build_relations()
        links: list[dict] = []
        seen: set[tuple[str, str]] = set()
        for change in changes:
            if change.side != "head" or change.kind == "module":
                continue
            frontier = {change.block_id}
            visited = set(frontier)
            for hop in range(1, MAX_TEST_HOPS + 1):
                next_frontier = set()
                for block_id in frontier:
                    edges = self.head.called_by.get(block_id, []) + self.head.instantiated_by.get(block_id, [])
                    for edge in edges:
                        caller = self.head.block(edge.caller_id)
                        if caller is None or edge.caller_id in visited:
                            continue
                        visited.add(edge.caller_id)
                        if caller.is_test:
                            key = (change.change_id, caller.block_id)
                            if key not in seen:
                                seen.add(key)
                                links.append({
                                    "change_id": change.change_id, "test_block_id": caller.block_id,
                                    "file_path": caller.file_path, "qualname": caller.qualname,
                                    "start_line": caller.start_line, "hops": hop,
                                })
                        else:
                            next_frontier.add(edge.caller_id)
                frontier = next_frontier
        return links
