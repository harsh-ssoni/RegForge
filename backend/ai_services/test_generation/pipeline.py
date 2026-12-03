"""Differential test generation.

For each target: generate a contract-based test, run it against the
commit before the change (base) and the commit itself (head), classify
every test case by its pair of results, repair tests that never pass,
and re-run every divergent case once to rule out flakiness.

    base \\ head        passes               fails
    passes             stable               REGRESSION SUSPECTED
    fails              behaviour changed    fails on both -> repair, or suspected bug
    code absent        new behaviour        fails on both
"""

from __future__ import annotations

import logging
from collections import Counter
from pathlib import Path
from typing import Any, Callable, Protocol

from ai_services.test_generation.context import TargetContext
from ai_services.test_generation.generator import Generate, generate_test, repair_test
from ai_services.test_generation.runner import (
    ABSENT, ENV, FAILURES, MISSING, PASSED, SKIPPED, CaseResult, Environment, FileRun, TestFile,
)

logger = logging.getLogger(__name__)

Progress = Callable[[str, int, int, str], None]

# Most to least important, for a target's overall outcome.
OUTCOME_ORDER = [
    "regression", "suspected_bug", "behaviour_changed", "flaky", "new_behaviour",
    "fails_both", "stable", "passes", "not_run",
]
DIVERGENT = {"regression", "behaviour_changed"}


class Runner(Protocol):
    def prepare_environment(self, language: str, run_root: str, repo_root: Path) -> Environment: ...
    def run_tests(self, env: Environment, repo_root: Path, tests: list[TestFile]) -> dict[str, FileRun]: ...


def classify_case(head: CaseResult | None, base: CaseResult | None, has_base: bool) -> str:
    if head is None or head.kind in {ENV, MISSING, SKIPPED, ABSENT}:
        return "not_run"
    if head.kind == PASSED:
        if not has_base or base is None or base.kind in {ENV, MISSING, SKIPPED}:
            return "passes"
        if base.kind == PASSED:
            return "stable"
        if base.kind == ABSENT:
            return "new_behaviour"
        return "behaviour_changed"
    # head failed
    if has_base and base is not None and base.kind == PASSED:
        return "regression"
    return "fails_both"


def _cases(run: FileRun | None) -> dict[str, CaseResult]:
    if run is None:
        return {}
    return {case.name: case for case in run.cases}


def _file_case(run: FileRun | None) -> CaseResult | None:
    if run is None:
        return CaseResult("(test file)", MISSING, "Not run.")
    if run.file_kind:
        return CaseResult("(test file)", run.file_kind, run.file_message)
    return None


def compare(head: FileRun | None, base: FileRun | None, has_base: bool) -> list[dict[str, Any]]:
    """Pair head and base results by test name and classify each pair."""
    head_file, base_file = _file_case(head), _file_case(base) if has_base else None
    head_cases, base_cases = _cases(head), _cases(base)
    names = list(head_cases) or ([] if head_file else list(base_cases))
    rows: list[dict[str, Any]] = []
    if head_file is not None:
        base_result = base_file or (next(iter(base_cases.values()), None) if base_cases else None)
        rows.append(_row(head_file.name, head_file, base_result, has_base))
        return rows
    for name in names:
        head_result = head_cases.get(name)
        base_result = base_file or base_cases.get(name)
        rows.append(_row(name, head_result, base_result, has_base))
    return rows


def _row(name: str, head: CaseResult | None, base: CaseResult | None, has_base: bool) -> dict[str, Any]:
    return {
        "name": name,
        "head": head.to_dict() if head else None,
        "base": base.to_dict() if (base and has_base) else None,
        "outcome": classify_case(head, base, has_base),
        "confirmed": False,
    }


def overall(outcomes: list[str]) -> str:
    present = set(outcomes) or {"not_run"}
    return next(o for o in OUTCOME_ORDER if o in present)


def failure_text(head: FileRun | None, base: FileRun | None) -> str:
    parts = []
    for label, run in (("AFTER the change", head), ("BEFORE the change", base)):
        if run is None:
            continue
        details = [run.file_message] if run.file_kind else [
            f"{case.name}: {case.message}" for case in run.cases if case.kind in FAILURES
        ]
        if details:
            parts.append(f"--- {label} ---\n" + "\n".join(d for d in details if d)[:1400])
    return "\n".join(parts) or (head.log[-1500:] if head else "")


class TestGenerationPipeline:
    __test__ = False  # not a pytest test class

    def __init__(
        self,
        *,
        contexts: list[TargetContext],
        head_root: Path,
        base_root: Path | None,
        generate: Generate,
        runner: Runner,
        progress: Progress | None = None,
    ):
        self.contexts = contexts
        self.head_root = head_root
        self.base_root = base_root
        self.generate = generate
        self.runner = runner
        self.progress = progress or (lambda *_: None)
        self.environments: dict[str, Environment] = {}
        self.records: dict[str, dict[str, Any]] = {}
        self.warnings: list[str] = []

    # ---------------------------------------------------------------- stages
    def run(self) -> dict[str, Any]:
        self._prepare_environments()
        self._generate()
        runnable = [c for c in self.contexts if self._can_run(c)]
        self._run_and_classify(runnable, stage="running")
        self._repair()
        self._confirm()
        return self._result()

    def _env_for(self, context: TargetContext) -> Environment | None:
        return self.environments.get(f"{context.language}:{context.run_root}")

    def _can_run(self, context: TargetContext) -> bool:
        record = self.records[context.target_id]
        env = self._env_for(context)
        return not record["generation_error"] and not context.problems and env is not None and env.status == "ready"

    def _prepare_environments(self) -> None:
        groups = sorted({(c.language, c.run_root) for c in self.contexts if not c.problems})
        for index, (language, run_root) in enumerate(groups):
            self.progress("environment", index, len(groups), f"{language} · {run_root or 'repository root'}")
            env = self.runner.prepare_environment(language, run_root, self.head_root)
            self.environments[env.key] = env

    def _generate(self) -> None:
        total = len(self.contexts)
        for index, context in enumerate(self.contexts):
            self.progress("generating", index, total, context.target["qualname"])
            record = {
                "target_id": context.target_id,
                "target": context.target,
                "language": context.language,
                "run_root": context.run_root,
                "test_path": context.test_path,
                "code": "",
                "attempts": 0,
                "repaired": False,
                "suspected_bug": None,
                "generation_error": None,
                "problems": list(context.problems),
                "cases": [],
                "outcome": "not_run",
                "head_log": "",
                "base_log": "",
            }
            self.records[context.target_id] = record
            env = self._env_for(context)
            if env is not None and env.status != "ready":
                record["problems"].append(env.detail or "The sandbox environment could not be prepared.")
            if context.problems:
                continue
            try:
                generated = generate_test(self.generate, context)
            except Exception as exc:
                if type(exc).__name__ == "ModelNotAvailableError":
                    raise
                logger.exception("Generating a test for %s failed", context.target["qualname"])
                record["generation_error"] = f"Generation failed: {type(exc).__name__}"
                continue
            record["code"], record["attempts"] = generated.code, 1
            record["generation_error"] = generated.error

    def _test_file(self, context: TargetContext) -> TestFile:
        record = self.records[context.target_id]
        return TestFile(context.target_id, context.test_path, record["code"], context.target["qualname"].split(".")[-1])

    def _execute(self, contexts: list[TargetContext], stage: str) -> tuple[dict[str, FileRun], dict[str, FileRun]]:
        head: dict[str, FileRun] = {}
        base: dict[str, FileRun] = {}
        groups: dict[str, list[TargetContext]] = {}
        for context in contexts:
            groups.setdefault(f"{context.language}:{context.run_root}", []).append(context)
        sides = 2 if self.base_root is not None else 1
        steps, step = len(groups) * sides, 0
        for key, members in groups.items():
            env = self.environments[key]
            files = [self._test_file(c) for c in members]
            self.progress(stage, step, steps, f"after the change · {len(files)} test file(s)")
            head.update(self.runner.run_tests(env, self.head_root, files))
            step += 1
            if self.base_root is not None:
                self.progress(stage, step, steps, f"before the change · {len(files)} test file(s)")
                base.update(self.runner.run_tests(env, self.base_root, files))
                step += 1
        return head, base

    def _run_and_classify(self, contexts: list[TargetContext], stage: str) -> None:
        if not contexts:
            return
        head, base = self._execute(contexts, stage)
        has_base = self.base_root is not None
        for context in contexts:
            record = self.records[context.target_id]
            head_run, base_run = head.get(context.target_id), base.get(context.target_id)
            record["cases"] = compare(head_run, base_run, has_base)
            record["head_log"] = head_run.log if head_run else ""
            record["base_log"] = base_run.log if base_run else ""
            record["_failure"] = failure_text(head_run, base_run)
            if head_run is not None and head_run.file_kind == ENV and head_run.file_message:
                reason = head_run.file_message.split("\n\n")[0].strip()
                if reason not in record["problems"]:
                    record["problems"].append(reason[:300])
            self._finish_record(record)

    def _finish_record(self, record: dict[str, Any]) -> None:
        if record["suspected_bug"]:
            for case in record["cases"]:
                if case["outcome"] == "fails_both":
                    case["outcome"] = "suspected_bug"
        record["outcome"] = overall([case["outcome"] for case in record["cases"]])

    def _repair(self) -> None:
        needs = [
            c for c in self.contexts
            if self._can_run(c) and self.records[c.target_id]["outcome"] in {"fails_both", "not_run"}
            and any(case["head"] and case["head"]["kind"] in FAILURES | {ABSENT}
                    for case in self.records[c.target_id]["cases"])
        ]
        repaired: list[TargetContext] = []
        for index, context in enumerate(needs):
            self.progress("repairing", index, len(needs), context.target["qualname"])
            record = self.records[context.target_id]
            try:
                fixed = repair_test(self.generate, context, record["code"], record.get("_failure", ""))
            except Exception as exc:
                if type(exc).__name__ == "ModelNotAvailableError":
                    raise
                logger.exception("Repairing the test for %s failed", context.target["qualname"])
                continue
            if fixed.error:
                continue
            record["code"], record["attempts"] = fixed.code, record["attempts"] + 1
            record["repaired"], record["suspected_bug"] = True, fixed.suspected_bug
            repaired.append(context)
        self._run_and_classify(repaired, stage="repairing")

    def _confirm(self) -> None:
        divergent = [
            c for c in self.contexts
            if self._can_run(c) and any(case["outcome"] in DIVERGENT for case in self.records[c.target_id]["cases"])
        ]
        if not divergent:
            return
        head, base = self._execute(divergent, "confirming")
        has_base = self.base_root is not None
        for context in divergent:
            record = self.records[context.target_id]
            again = {row["name"]: row for row in compare(head.get(context.target_id), base.get(context.target_id), has_base)}
            for case in record["cases"]:
                if case["outcome"] not in DIVERGENT:
                    continue
                second = again.get(case["name"])
                if second is not None and second["outcome"] == case["outcome"]:
                    case["confirmed"] = True
                else:
                    case["outcome"], case["confirmed"] = "flaky", False
            self._finish_record(record)

    # ---------------------------------------------------------------- result
    def _result(self) -> dict[str, Any]:
        tests = []
        for context in self.contexts:
            record = self.records.get(context.target_id)
            if record is None:
                continue
            record.pop("_failure", None)
            tests.append(record)
        order = {name: index for index, name in enumerate(OUTCOME_ORDER)}
        tests.sort(key=lambda r: (order[r["outcome"]], -float(r["target"].get("priority") or 0)))
        outcome_counts = Counter(r["outcome"] for r in tests)
        case_counts = Counter(case["outcome"] for r in tests for case in r["cases"])
        matrix = Counter()
        for record in tests:
            for case in record["cases"]:
                head, base = case["head"], case["base"]
                if case["outcome"] == "flaky" or not head or not base or head["kind"] in {ENV, MISSING, SKIPPED} or base["kind"] in {ENV, MISSING, SKIPPED}:
                    continue
                before = "pass" if base["kind"] == PASSED else ("absent" if base["kind"] == ABSENT else "fail")
                after = "pass" if head["kind"] == PASSED else "fail"
                matrix[f"{before}_{after}"] += 1
        return {
            "has_base": self.base_root is not None,
            "environments": [env.to_dict() for env in self.environments.values()],
            "tests": tests,
            "stats": {
                "targets": len(tests),
                "generated": sum(1 for r in tests if r["code"]),
                "cases": sum(len(r["cases"]) for r in tests),
                "outcomes": dict(outcome_counts),
                "case_outcomes": dict(case_counts),
                "matrix": dict(matrix),
                "regressions": outcome_counts.get("regression", 0),
                "suspected_bugs": outcome_counts.get("suspected_bug", 0),
                "behaviour_changes": outcome_counts.get("behaviour_changed", 0) + outcome_counts.get("new_behaviour", 0),
                "stable": outcome_counts.get("stable", 0) + outcome_counts.get("passes", 0),
                "not_run": outcome_counts.get("not_run", 0),
                "repaired": sum(1 for r in tests if r["repaired"]),
            },
            "warnings": self.warnings,
        }
