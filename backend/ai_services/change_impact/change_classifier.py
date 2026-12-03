"""Classify a revision change into CodePlan's atomic changes (Table 1).

Unlike CodePlan, which classifies an edit the LLM just made, this compares
two revisions of every changed file: the base (D) and head (D') indexes.
"""

from __future__ import annotations

from ai_services.change_impact.code_index import CodeIndex, FileIndex
from ai_services.change_impact.models import AtomicChange, Block, FileChange

MAX_SIGNAL_DETAILS = 6
MAX_DETAIL_CHARS = 160


def _clip(text: str) -> str:
    return text if len(text) <= MAX_DETAIL_CHARS else text[: MAX_DETAIL_CHARS - 1] + "…"


def _describe_params(before: list[dict], after: list[dict]) -> list[str]:
    old = {p["name"]: p for p in before}
    new = {p["name"]: p for p in after}
    details = []
    for name, param in new.items():
        if name not in old:
            suffix = " (with a default)" if param["has_default"] else " (required)"
            details.append(f"added parameter `{name}`{suffix}")
        elif old[name]["text"] != param["text"]:
            details.append(f"parameter `{name}` changed: `{old[name]['text']}` -> `{param['text']}`")
    for name in old:
        if name not in new:
            details.append(f"removed parameter `{name}`")
    if not details and [p["name"] for p in before] != [p["name"] for p in after]:
        details.append("parameters were reordered")
    return details


def _describe_signals(before: set[str], after: set[str]) -> list[str]:
    details = []
    for signal in sorted(after - before)[:MAX_SIGNAL_DETAILS]:
        details.append(_clip(f"now: {signal}"))
    for signal in sorted(before - after)[:MAX_SIGNAL_DETAILS]:
        details.append(_clip(f"no longer: {signal}"))
    return details


class ChangeClassifier:
    def __init__(self, base: CodeIndex, head: CodeIndex):
        self.base = base
        self.head = head
        self.changes: list[AtomicChange] = []

    def classify(self, file_changes: list[FileChange]) -> list[AtomicChange]:
        for file_change in file_changes:
            base_file = None if file_change.status == "added" else self.base.files.get(file_change.base_path)
            head_file = None if file_change.status == "removed" else self.head.files.get(file_change.path)
            if base_file is None and head_file is None:
                continue
            self._classify_file(base_file, head_file)
        return self.changes

    # ------------------------------------------------------------------

    def _add(self, label: str, block: Block, side: str, **kwargs) -> AtomicChange:
        change = AtomicChange(
            change_id=f"c{len(self.changes) + 1}",
            label=label,
            file_path=block.file_path,
            block_id=block.block_id,
            qualname=block.qualname,
            kind=block.kind,
            start_line=block.start_line,
            end_line=block.end_line,
            side=side,
            **kwargs,
        )
        self.changes.append(change)
        return change

    def _classify_file(self, base_file: FileIndex | None, head_file: FileIndex | None) -> None:
        base_blocks = base_file.blocks if base_file else {}
        head_blocks = head_file.blocks if head_file else {}

        for qualname, block in base_blocks.items():
            if qualname == "<module>" or qualname in head_blocks:
                continue
            label = {"class": "DC", "constructor": "DCC"}.get(block.kind, "DM")
            self._add(label, block, "base", before=block.signature)

        for qualname, block in head_blocks.items():
            if qualname == "<module>" or qualname in base_blocks:
                continue
            label = {"class": "AC", "constructor": "ACC"}.get(block.kind, "AM")
            self._add(label, block, "head", after=block.signature)

        for qualname, after in head_blocks.items():
            before = base_blocks.get(qualname)
            if before is None:
                continue
            if after.kind == "module":
                self._module_change(before, after)
            elif after.kind == "class":
                self._class_change(before, after)
            else:
                self._callable_change(before, after)

        self._import_changes(base_file, head_file)

    def _callable_change(self, before: Block, after: Block) -> None:
        if before.signature != after.signature:
            label = "MCC" if after.kind == "constructor" else "MMS"
            details = _describe_params(before.params, after.params) or ["declaration changed"]
            self._add(label, after, "head", before=before.signature, after=after.signature, details=details)
        if before.body_hash != after.body_hash:
            escaping = before.escape_signals != after.escape_signals
            details = _describe_signals(before.escape_signals, after.escape_signals) if escaping else [
                "implementation changed; no change visible to callers was detected"
            ]
            self._add("MMB", after, "head", escaping=escaping, details=details)

    def _class_change(self, before: Block, after: Block) -> None:
        if before.signature != after.signature:
            details = []
            if before.bases != after.bases:
                details.append(f"bases: {before.bases or '[]'} -> {after.bases or '[]'}")
            self._add("MC", after, "head", before=before.signature, after=after.signature,
                      details=details or ["class declaration changed"])
        for name, text in after.fields.items():
            if name not in before.fields:
                self._add("AF", after, "head", member=name, after=text, details=[f"added field `{name}`"])
            elif before.fields[name] != text:
                self._add("MF", after, "head", member=name, before=before.fields[name], after=text,
                          details=[f"field `{name}` changed"])
        for name, text in before.fields.items():
            if name not in after.fields:
                self._add("DF", after, "head", member=name, before=text, details=[f"removed field `{name}`"])

    def _module_change(self, before: Block, after: Block) -> None:
        if before.escape_signals != after.escape_signals:
            self._add("MMB", after, "head", escaping=True,
                      details=_describe_signals(before.escape_signals, after.escape_signals))

    def _import_changes(self, base_file: FileIndex | None, head_file: FileIndex | None) -> None:
        if head_file is None:
            return  # deleted file: its importers are handled through DM/DC
        old = {info.module: info for info in base_file.imports} if base_file else {}
        new = {info.module: info for info in head_file.imports}
        module = head_file.module_block
        still_bound = set().union(*(info.bound_names for info in head_file.imports)) if head_file.imports else set()
        # member: the names the change unbinds, comma-separated; the planner
        # looks for blocks that still use them.
        for name, info in new.items():
            if name not in old:
                if base_file is not None:
                    self._add("AI", module, "head", member=None, after=info.text, details=[info.text])
            elif old[name].text != info.text:
                lost = sorted(old[name].bound_names - still_bound)
                self._add("MI", module, "head", member=",".join(lost) or None, before=old[name].text,
                          after=info.text, details=[f"no longer imports `{n}`" for n in lost] or [info.text])
        for name, info in old.items():
            if name not in new:
                lost = sorted(info.bound_names - still_bound)
                self._add("DI", module, "head", member=",".join(lost) or None, before=info.text,
                          details=[f"removed `{info.text}`"])
