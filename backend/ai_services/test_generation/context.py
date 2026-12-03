"""Everything the generator and the runner need to know about one target."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

from ai_services.change_impact.code_index import CodeIndex

MAX_SOURCE_LINES = 160
MAX_HEADER_LINES = 45
MAX_EXAMPLE_LINES = 60
TEST_DIR = ".regforge_tests"


@dataclass
class TargetContext:
    target: dict[str, Any]
    language: str  # python | javascript | typescript
    run_root: str  # repository-relative directory the test runs from ("" = repo root)
    test_path: str  # repository-relative path of the generated test file
    import_hint: str
    head_source: str
    base_source: str | None
    file_header: str
    class_context: str | None = None
    module_style: str = "esm"  # javascript/typescript: esm | commonjs
    docstring_present: bool = False
    example_test: str | None = None
    problems: list[str] = field(default_factory=list)

    @property
    def target_id(self) -> str:
        return self.target["target_id"]

    @property
    def name(self) -> str:
        return self.target["qualname"].split(".")[-1]

    @property
    def top_level_name(self) -> str:
        return self.target["qualname"].split(".")[0]


def _read_lines(root: Path | None, path: str) -> list[str] | None:
    if root is None:
        return None
    file_path = root / path
    if not file_path.is_file():
        return None
    try:
        return file_path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return None


def _slice(lines: list[str], start: int, end: int, limit: int = MAX_SOURCE_LINES) -> str:
    chunk = lines[max(start - 1, 0): end]
    if len(chunk) > limit:
        chunk = chunk[:limit] + [f"... ({len(chunk) - limit} more lines)"]
    return "\n".join(chunk)


def _file_header(lines: list[str], language: str) -> str:
    """Imports and module-level constants: what the target can see."""
    header: list[str] = []
    for line in lines[:200]:
        stripped = line.strip()
        if language == "python" and re.match(r"^(async\s+def|def|class|@)\b", stripped) and not line.startswith(" "):
            break
        if language != "python" and re.match(r"^(export\s+)?(default\s+)?(async\s+)?(function|class)\b", stripped):
            break
        header.append(line)
    while header and not header[-1].strip():
        header.pop()
    return "\n".join(header[:MAX_HEADER_LINES])


def _locate(index: CodeIndex, path: str, qualname: str):
    file_index = index.files.get(path)
    return file_index.blocks.get(qualname) if file_index else None


def python_import_root(repo_root: Path, path: str) -> tuple[str, str]:
    """(run root, dotted module) for a Python file: the root is the first
    directory above the outermost package (a folder with __init__.py)."""
    parts = PurePosixPath(path).parts
    directory = len(parts) - 1
    while directory > 0 and (repo_root.joinpath(*parts[:directory]) / "__init__.py").is_file():
        directory -= 1
    root = "/".join(parts[:directory])
    module_parts = list(parts[directory:])
    module_parts[-1] = PurePosixPath(module_parts[-1]).stem
    if module_parts[-1] == "__init__":
        module_parts.pop()
    return root, ".".join(module_parts)


def js_package_root(repo_root: Path, path: str) -> str:
    parts = PurePosixPath(path).parts
    for depth in range(len(parts) - 1, -1, -1):
        if repo_root.joinpath(*parts[:depth], "package.json").is_file():
            return "/".join(parts[:depth])
    return ""


def _js_module_style(repo_root: Path, run_root: str, path: str, source: str) -> str:
    if path.endswith((".mjs", ".mts")) or path.endswith(".ts"):
        return "esm"
    if path.endswith(".cjs"):
        return "commonjs"
    package_json = repo_root / run_root / "package.json" if run_root else repo_root / "package.json"
    try:
        if json.loads(package_json.read_text(encoding="utf-8")).get("type") == "module":
            return "esm"
    except (OSError, ValueError):
        pass
    if re.search(r"\bmodule\.exports\b|\bexports\.\w+\s*=|\brequire\(", source):
        return "commonjs"
    return "esm"


def _js_is_exported(source: str, name: str) -> bool:
    escaped = re.escape(name)
    patterns = [
        rf"\bexport\s+(default\s+)?(async\s+)?(function\*?|class|const|let|var)\s+{escaped}\b",
        rf"\bexport\s*\{{[^}}]*\b{escaped}\b[^}}]*\}}",
        rf"\bexport\s+default\s+{escaped}\b",
        rf"\bmodule\.exports\s*=\s*{escaped}\b",
        rf"\bmodule\.exports\s*=\s*\{{[^}}]*\b{escaped}\b",
        rf"\b(module\.)?exports\.{escaped}\s*=",
    ]
    return any(re.search(p, source) for p in patterns)


def _relative_import(from_dir: str, to_path: str) -> str:
    from_parts = [p for p in PurePosixPath(from_dir).parts if p]
    to_parts = list(PurePosixPath(to_path).parts)
    common = 0
    while common < min(len(from_parts), len(to_parts) - 1) and from_parts[common] == to_parts[common]:
        common += 1
    ups = [".."] * (len(from_parts) - common)
    relative = "/".join(ups + to_parts[common:])
    return relative if relative.startswith("..") else f"./{relative}"


def _example_test(head_root: Path, target: dict[str, Any], test_links: list[dict[str, Any]]) -> str | None:
    change_ids = set(target.get("change_ids") or [])
    for link in sorted(test_links, key=lambda l: l.get("hops", 9)):
        if link["change_id"] not in change_ids:
            continue
        lines = _read_lines(head_root, link["file_path"])
        if not lines:
            continue
        start = max(int(link.get("start_line") or 1), 1)
        return _slice(lines, start, start + MAX_EXAMPLE_LINES, MAX_EXAMPLE_LINES)
    return None


def build_contexts(
    *,
    head_root: Path,
    base_root: Path | None,
    targets: list[dict[str, Any]],
    impact_result: dict[str, Any],
) -> list[TargetContext]:
    paths = sorted({t["file_path"] for t in targets})
    head_index = CodeIndex.from_directory(head_root, only=[p for p in paths if (head_root / p).is_file()])
    base_index = (
        CodeIndex.from_directory(base_root, only=[p for p in paths if (base_root / p).is_file()])
        if base_root is not None else None
    )
    contexts: list[TargetContext] = []
    for target in targets:
        context = _build_one(head_root, base_root, head_index, base_index, target, impact_result)
        if context is not None:
            contexts.append(context)
    return contexts


def _build_one(head_root, base_root, head_index, base_index, target, impact_result) -> TargetContext | None:
    path, qualname, language = target["file_path"], target["qualname"], target["language"]
    head_lines = _read_lines(head_root, path)
    if not head_lines:
        return None
    block = _locate(head_index, path, qualname)
    start, end = (block.start_line, block.end_line) if block else (target["start_line"], target["end_line"])
    if language != "python":
        # Pull in the JSDoc / line comments above the declaration: they are
        # the documented contract the tests are written against.
        while start > 1 and re.match(r"^\s*(/\*\*|\*|//|\*/)", head_lines[start - 2]):
            start -= 1
    head_source = _slice(head_lines, start, end)

    base_source = None
    if base_index is not None:
        base_block = _locate(base_index, path, qualname)
        base_lines = _read_lines(base_root, path)
        if base_block and base_lines:
            base_source = _slice(base_lines, base_block.start_line, base_block.end_line)

    class_context = None
    parent = getattr(block, "parent_class", None) if block else None
    if parent is None and "." in qualname:
        parent = qualname.rsplit(".", 1)[0]
    if parent:
        class_block = _locate(head_index, path, parent)
        if class_block is not None:
            init = next(
                (b for q, b in head_index.files[path].blocks.items()
                 if q in {f"{parent}.__init__", f"{parent}.constructor"}),
                None,
            )
            class_header = _slice(head_lines, class_block.start_line, min(class_block.start_line + 12, class_block.end_line), 13)
            class_context = class_header + ("\n    ...\n" + _slice(head_lines, init.start_line, init.end_line, 40) if init and init.start_line > class_block.start_line + 12 else "")

    problems: list[str] = []
    file_name = PurePosixPath(path)
    if language == "python":
        run_root, module = python_import_root(head_root, path)
        import_hint = f"from {module} import {qualname.split('.')[0]}" if module else f"import {file_name.stem}"
        test_rel = f"{TEST_DIR}/test_rf_{target['target_id']}.py"
        module_style = "python"
        docstring = bool(re.search(r'^\s*("""|\'\'\'|r""")', "\n".join(head_source.splitlines()[1:6]), re.MULTILINE))
    else:
        run_root = js_package_root(head_root, path)
        source_text = "\n".join(head_lines)
        module_style = _js_module_style(head_root, run_root, path, source_text)
        top = qualname.split(".")[0]
        if not _js_is_exported(source_text, top):
            problems.append(f"{top} is not exported from {path}, so a test cannot import it.")
        extension = "ts" if language == "typescript" else "mjs"
        test_rel = f"{TEST_DIR}/rf_{target['target_id']}.test.{extension}"
        root_relative = path[len(run_root) + 1:] if run_root else path
        target_import = _relative_import(TEST_DIR, root_relative)
        if module_style == "commonjs":
            import_hint = f"import mod from '{target_import}';\nconst {{ {top} }} = mod;"
        else:
            import_hint = f"import {{ {top} }} from '{target_import}';"
        docstring = "/**" in head_source

    test_path = f"{run_root}/{test_rel}" if run_root else test_rel
    return TargetContext(
        target=target,
        language=language,
        run_root=run_root,
        test_path=test_path,
        import_hint=import_hint,
        head_source=head_source,
        base_source=base_source,
        file_header=_file_header(head_lines, language),
        class_context=class_context,
        module_style=module_style,
        docstring_present=docstring,
        example_test=_example_test(head_root, target, impact_result.get("test_links", [])),
        problems=problems,
    )
