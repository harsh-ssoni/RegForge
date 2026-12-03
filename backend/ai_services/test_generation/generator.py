"""Write and repair test files with the local LLM.

The oracle is the code's *contract* (docstring/JSDoc, name, parameters and
how callers use it), not its current implementation. A test derived from
the implementation always agrees with it and can never reveal a
regression; a test derived from the contract can disagree with either
version of the code.
"""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass
from typing import Callable

from ai_services.test_generation.context import TargetContext

Generate = Callable[[str, str], str]  # (system, prompt) -> completion

SUSPECTED_BUG = re.compile(r"(?:#|//)\s*regforge:\s*suspected[- ]bug:\s*(.+)", re.IGNORECASE)
FENCE = re.compile(r"```[a-zA-Z0-9_+-]*\s*\n(.*?)```", re.DOTALL)

SYSTEM = (
    "You are a senior engineer writing focused, deterministic unit tests. "
    "You derive expected results from the documented contract of the code, "
    "never by copying what the implementation happens to compute. "
    "Reply with exactly one fenced code block containing the complete test file and nothing else."
)

FRAMEWORK_RULES = {
    "python": """\
- Use pytest. Write 2 to 4 test functions named test_<behaviour>.
- Import the code under test exactly like this: {import_hint}
- The tests run with NO network and no database. Replace network calls, databases, files outside tmp_path, clocks and randomness with unittest.mock (patch where the name is looked up).
- Do not use fixtures from any conftest.py; define what you need in the file.
- Keep each test independent and fast (well under a second).""",
    "javascript": """\
- Use the built-in runner: import {{ test }} from 'node:test'; import assert from 'node:assert/strict';
- Write 2 to 4 tests with test('<behaviour>', ...). No Jest, Mocha or other libraries.
- Import the code under test exactly like this:
{import_hint}
- The tests run with NO network. Stub I/O by passing fakes or replacing object methods; do not call real services.
- Keep each test independent and fast.""",
    "typescript": """\
- This file is TypeScript run by Node's type stripping: use only erasable type annotations (no enums, namespaces or parameter properties).
- Use the built-in runner: import {{ test }} from 'node:test'; import assert from 'node:assert/strict';
- Write 2 to 4 tests with test('<behaviour>', ...). No Jest, Vitest or other libraries.
- Import the code under test exactly like this:
{import_hint}
- The tests run with NO network. Stub I/O with fakes; do not call real services.
- Keep each test independent and fast.""",
}

LANGUAGE_FENCE = {"python": "python", "javascript": "javascript", "typescript": "typescript"}


@dataclass
class GeneratedTest:
    code: str
    suspected_bug: str | None = None
    error: str | None = None


def _role_brief(context: TargetContext) -> str:
    target = context.target
    if target["role"] == "dependent":
        return (
            f"`{target['qualname']}` was NOT edited, but code it depends on changed: {target['reason']} "
            "Test the behaviour its own contract promises; such a test shows whether the change "
            "broke it."
        )
    if target.get("is_new"):
        return f"`{target['qualname']}` is new in this change. Test the behaviour its contract promises."
    return (
        f"`{target['qualname']}` was edited in this change ({target['reason'].lower()}). "
        "Test the behaviour its contract promises."
    )


def build_prompt(context: TargetContext) -> str:
    fence = LANGUAGE_FENCE[context.language]
    sections = [
        f"Write a test file for `{context.target['qualname']}` in `{context.target['file_path']}`.",
        _role_brief(context),
        "Where to take expected values from, in order:\n"
        "1. its docstring / doc comment;\n"
        "2. its name, parameter names and types;\n"
        "3. ordinary expectations for code like this.\n"
        "If the implementation disagrees with the documented contract, follow the contract.\n"
        f"Call the real `{context.target['qualname']}`. Never patch, mock or stub it (or its class): a test of a "
        "mock proves nothing. Mock only what it depends on.",
        "Rules:\n" + FRAMEWORK_RULES[context.language].format(import_hint=context.import_hint),
        f"Module imports and constants of `{context.target['file_path']}`:\n```{fence}\n{context.file_header or '(none)'}\n```",
    ]
    if context.class_context:
        sections.append(f"Its class (construct it as shown):\n```{fence}\n{context.class_context}\n```")
    sections.append(f"The code under test:\n```{fence}\n{context.head_source}\n```")
    if context.example_test:
        sections.append(f"An existing test in this project, for style only:\n```{fence}\n{context.example_test}\n```")
    sections.append(f"Reply with the complete test file in one ```{fence} block.")
    return "\n\n".join(sections)


def build_repair_prompt(context: TargetContext, code: str, failure: str) -> str:
    fence = LANGUAGE_FENCE[context.language]
    comment = "#" if context.language == "python" else "//"
    return "\n\n".join([
        f"This test file for `{context.target['qualname']}` fails against BOTH the version before "
        "and the version after the latest change, so it has never passed.",
        f"The code under test:\n```{fence}\n{context.head_source}\n```",
        f"The test file:\n```{fence}\n{code}\n```",
        f"The failure output:\n```\n{failure[:2500]}\n```",
        "Decide which side is wrong:\n"
        "- If the TEST is wrong (bad import, wrong setup, wrong mock target, wrong expectation that "
        "the contract does not support), fix the test.\n"
        "- If the CODE violates its documented contract, keep the assertion that shows it and put "
        f"this line at the top of the file: `{comment} regforge: suspected-bug: <one sentence>`.\n"
        "Rules:\n" + FRAMEWORK_RULES[context.language].format(import_hint=context.import_hint),
        f"Reply with the complete test file in one ```{fence} block.",
    ])


def extract_code(completion: str) -> str:
    blocks = FENCE.findall(completion)
    if blocks:
        return max(blocks, key=len).strip() + "\n"
    return completion.strip().strip("`").strip() + "\n"


def validate(code: str, language: str) -> str | None:
    """A reason the file cannot be a usable test, or None."""
    if language == "python":
        try:
            tree = ast.parse(code)
        except SyntaxError as exc:
            return f"SyntaxError on line {exc.lineno}: {exc.msg}"
        if not any(
            isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test")
            for node in ast.walk(tree)
        ):
            return "The file defines no test_ functions."
        return None
    if "node:test" not in code or not re.search(r"\b(test|it)\s*\(", code):
        return "The file does not define node:test tests."
    if re.search(r"\b(jest|vitest|describe\.each|expect\()", code):
        return "The file uses Jest/Vitest APIs instead of node:test."
    return None


def mocks_target(code: str, context: TargetContext) -> bool:
    """True when the test replaces the code under test with a mock."""
    names = {re.escape(part) for part in context.target["qualname"].split(".")}
    pattern = "|".join(sorted(names))
    return bool(
        re.search(rf"patch(?:\.object)?\(\s*['\"][\w.]*\b(?:{pattern})['\"]", code)
        or re.search(rf"patch\.object\(\s*\w+\s*,\s*['\"](?:{pattern})['\"]", code)
        or re.search(rf"\b(?:mock\.method|t\.mock\.method|jest\.spyOn)\([^)]*['\"](?:{pattern})['\"]", code)
    )


def _problem(code: str, context: TargetContext) -> str | None:
    error = validate(code, context.language)
    if error is None and mocks_target(code, context):
        error = (
            f"It mocks `{context.target['qualname']}` itself, so it tests nothing. Call the real code and "
            "mock only its dependencies."
        )
    return error


def _ensure_node_imports(code: str, language: str) -> str:
    if language == "python":
        return code
    lines = []
    if not re.search(r"from\s+['\"]node:test['\"]", code):
        lines.append("import { test } from 'node:test';")
    if "assert" in code and not re.search(r"from\s+['\"]node:assert", code):
        lines.append("import assert from 'node:assert/strict';")
    return ("\n".join(lines) + "\n" + code) if lines else code


def generate_test(generate: Generate, context: TargetContext) -> GeneratedTest:
    """Generate, with one retry when the reply is not a usable test file."""
    prompt = build_prompt(context)
    last_error = None
    for _ in range(2):
        code = _ensure_node_imports(extract_code(generate(SYSTEM, prompt)), context.language)
        last_error = _problem(code, context)
        if last_error is None:
            return GeneratedTest(code=code)
        prompt = (
            build_prompt(context)
            + f"\n\nYour previous reply was not usable: {last_error} Reply again with a valid file."
        )
    return GeneratedTest(code=code, error=last_error)


def repair_test(generate: Generate, context: TargetContext, code: str, failure: str) -> GeneratedTest:
    repaired = _ensure_node_imports(
        extract_code(generate(SYSTEM, build_repair_prompt(context, code, failure))), context.language
    )
    error = _problem(repaired, context)
    if error:
        return GeneratedTest(code=code, error=error)
    match = SUSPECTED_BUG.search(repaired)
    return GeneratedTest(code=repaired, suspected_bug=match.group(1).strip()[:300] if match else None)
