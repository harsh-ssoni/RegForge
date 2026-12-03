"""Repository code index: blocks plus their dependency relations.

This is CodePlan's dependency graph D, built in memory from tree-sitter ASTs.
Nodes are blocks (classes, functions/methods, and one module-scope block per
file); relations are CalledBy, InstantiatedBy, Base/DerivedClassOf,
Overrides/OverriddenBy, UsedBy (fields) and ImportedBy.

Names are resolved statically, without types, so every call edge records how
it was resolved:

    local      callee is defined in the caller's own file
    import     callee is defined in a file the caller imports
    self       self./this. call resolved through the class and its bases
    name_match unique-enough name match elsewhere in the repository
"""

from __future__ import annotations

import hashlib
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

from ai_services.abstract_syntax_tree.extractor.symbol_extractor import extract_symbols
from ai_services.abstract_syntax_tree.models.ast_models import ASTNode, FileAST
from ai_services.abstract_syntax_tree.parser.language_parser import detect_language, parse_file
from ai_services.change_impact.models import Block, CallSite
from ai_services.graph.graph_builder import GraphBuilder

logger = logging.getLogger(__name__)

MAX_FILE_BYTES = 1_000_000
MAX_FILES = 8_000
# A name defined this many times or more is too ambiguous to resolve by name.
NAME_MATCH_LIMIT = 3

IGNORED_DIRECTORIES = {
    ".git", ".github", "node_modules", "venv", ".venv", "__pycache__",
    ".next", "dist", "build", "target", "coverage", ".tox", ".mypy_cache",
}

CLASS_NODE_TYPES = {"class_definition", "class_declaration", "class"}
FUNCTION_NODE_TYPES = {
    "function_definition", "function_declaration", "method_definition",
    "method_declaration", "constructor_declaration", "arrow_function",
    "function_expression",
}
BODY_NODE_TYPES = {"block", "statement_block", "constructor_body", "class_body"}
COMMENT_NODE_TYPES = {"comment", "line_comment", "block_comment"}
SELF_NAMES = {"self", "this", "cls"}

# Method names too common to link by name alone.
COMMON_METHOD_NAMES = {
    "get", "set", "add", "append", "extend", "update", "pop", "remove", "clear",
    "items", "keys", "values", "copy", "join", "split", "strip", "format",
    "replace", "find", "index", "count", "sort", "map", "filter", "reduce",
    "push", "slice", "splice", "forEach", "then", "catch", "toString",
    "equals", "hashCode", "size", "length", "put", "close", "open", "read",
    "write", "run", "execute", "send", "start", "stop", "init", "load", "save",
    "delete", "create", "list", "query", "first", "all", "filter_by", "commit",
    "rollback", "refresh", "flush", "log", "info", "debug", "warning", "error",
    "__init__", "constructor", "main", "render", "setState", "emit", "on",
}
MUTATING_METHODS = {
    "append", "extend", "insert", "pop", "remove", "clear", "update", "add",
    "discard", "setdefault", "popitem", "sort", "reverse", "push", "shift",
    "unshift", "splice", "set", "put", "putAll", "delete",
}

TEST_PATH_PATTERNS = (
    re.compile(r"(^|/)(tests?|__tests__|spec)(/|$)"),
    re.compile(r"(^|/)test_[^/]+\.py$"),
    re.compile(r"_test\.py$"),
    re.compile(r"\.(test|spec)\.[jt]sx?$"),
    re.compile(r"(^|/)src/test/"),
    re.compile(r"Tests?\.java$"),
)


def is_test_path(path: str) -> bool:
    return any(pattern.search(path) for pattern in TEST_PATH_PATTERNS)


def _norm(text: str | None) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def _hash(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


@dataclass
class ImportInfo:
    text: str
    module: str
    bound_names: set[str]
    line: int


@dataclass
class FileIndex:
    path: str
    language: str
    blocks: dict[str, Block] = field(default_factory=dict)  # qualname -> Block
    imports: list[ImportInfo] = field(default_factory=list)
    is_test: bool = False

    @property
    def module_block(self) -> Block:
        return self.blocks["<module>"]


# ======================================================================
# Per-file extraction
# ======================================================================


def _iter(node: ASTNode):
    yield node
    for child in node.children:
        yield from _iter(child)


def _first_child(node: ASTNode, types: set[str]) -> ASTNode | None:
    for child in node.children:
        if child.node_type in types:
            return child
    return None


def _strip_comments(node: ASTNode) -> str:
    text = node.text or ""
    for child in _iter(node):
        if child.node_type in COMMENT_NODE_TYPES and child.text:
            text = text.replace(child.text, " ")
    return text


def _root_identifier(node: ASTNode) -> str | None:
    """Leftmost identifier of an expression such as a.b[c].d."""
    current = node
    while current.children:
        if current.node_type in {"identifier", "this", "self"}:
            break
        current = current.children[0]
    if current.node_type in {"identifier", "this", "self", "super"}:
        return current.text
    return None


def _split_signature(node: ASTNode) -> tuple[str, ASTNode | None]:
    """Return (declaration text before the body, body node)."""
    text = node.text or ""
    body = None
    for child in reversed(node.children):
        if child.node_type in BODY_NODE_TYPES:
            body = child
            break
    if body is None and node.node_type == "arrow_function" and node.children:
        body = node.children[-1]  # expression body
    if body is None or not body.text:
        return _norm(text), None
    cut = text.rfind(body.text)
    return _norm(text[:cut] if cut >= 0 else text), body


def _params(node: ASTNode) -> list[dict]:
    params_node = _first_child(node, {"parameters", "formal_parameters"})
    if params_node is None:
        if node.node_type == "arrow_function" and node.children and node.children[0].node_type == "identifier":
            return [{"name": node.children[0].text, "has_default": False, "text": node.children[0].text}]
        return []
    result = []
    for param in params_node.children:
        if param.node_type in COMMENT_NODE_TYPES:
            continue
        name = None
        if param.node_type == "identifier":
            name = param.text
        else:
            for child in param.children:
                if child.node_type == "identifier":
                    name = child.text
                    if param.node_type != "formal_parameter":
                        break
        text = _norm(param.text)
        result.append({
            "name": name or text,
            "has_default": "default" in param.node_type or param.node_type == "optional_parameter" or "=" in text,
            "text": text,
        })
    return result


def _call_target(node: ASTNode, language: str) -> CallSite | None:
    """Describe a call/instantiation node, or None if it is not one."""
    line = node.start_line
    kind = node.node_type

    if kind == "call" and node.children:  # Python
        func = node.children[0]
        if func.node_type == "identifier":
            return CallSite(func.text or "", None, line)
        if func.node_type == "attribute" and func.children:
            receiver_node = func.children[0]
            name = func.children[-1].text or ""
            if receiver_node.node_type == "call" and receiver_node.children and receiver_node.children[0].text == "super":
                return CallSite(name, "super", line, "super")
            return CallSite(name, _norm(receiver_node.text), line)
        return None

    if kind == "call_expression" and node.children:  # JS / TS
        func = node.children[0]
        if func.node_type == "identifier":
            return CallSite(func.text or "", None, line)
        if func.node_type == "super":
            return CallSite("constructor", "super", line, "super")
        if func.node_type == "member_expression" and func.children:
            receiver = _norm(func.children[0].text)
            kind_ = "super" if receiver == "super" else "call"
            return CallSite(func.children[-1].text or "", receiver, line, kind_)
        return None

    if kind == "new_expression" and node.children:
        target = node.children[0]
        name = (target.children[-1].text if target.node_type == "member_expression" and target.children else target.text) or ""
        return CallSite(name, None, line, "new")

    if kind == "method_invocation":  # Java
        before_args = [c for c in node.children if c.node_type != "argument_list"]
        identifiers = [c for c in before_args if c.node_type == "identifier"]
        if not identifiers:
            return None
        name = identifiers[-1].text or ""
        receiver = _norm(before_args[0].text) if len(before_args) > 1 else None
        return CallSite(name, receiver, line, "super" if receiver == "super" else "call")

    if kind == "object_creation_expression":
        target = _first_child(node, {"type_identifier", "scoped_type_identifier", "generic_type"})
        if target is None:
            return None
        name = (target.text or "").split("<", 1)[0].split(".")[-1]
        return CallSite(name, None, line, "new")

    if kind == "explicit_constructor_invocation":
        return CallSite("<init>", "super", line, "super")

    return None


ASSIGNMENT_TYPES = {
    "assignment", "augmented_assignment", "assignment_expression",
    "augmented_assignment_expression",
}
MEMBER_TYPES = {"attribute", "member_expression", "subscript", "subscript_expression", "field_access", "array_access"}
STRING_TYPES = {"string", "string_literal", "template_string"}


def _escape_signals(body: ASTNode, params: set[str]) -> set[str]:
    """Effects a caller can observe (CodePlan escape analysis, approximated).

    Two versions of a function whose signal sets differ changed something
    callers depend on: what it returns or raises, what it writes through
    its parameters or self/this, or which keys it expects in an argument.
    """
    roots = params | SELF_NAMES

    # Local variables: renaming one must not look like a visible change, so
    # a returned local is replaced by what was assigned to it and other
    # local names by "_".
    local_values: dict[str, list[str]] = {}
    for node in _iter(body):
        if node.node_type in {"assignment", "variable_declarator"} and len(node.children) >= 2:
            target = node.children[0]
            if target.node_type == "identifier" and target.text and target.text not in roots:
                local_values.setdefault(target.text, []).append(_norm(node.children[-1].text))
    local_pattern = (
        re.compile(r"(?<![\w.'\"`])(" + "|".join(map(re.escape, local_values)) + r")(?![\w'\"`])")
        if local_values else None
    )

    def anonymise(text: str) -> str:
        text = _norm(text)
        return local_pattern.sub("_", text) if local_pattern else text

    def returned(node: ASTNode) -> list[str]:
        value = node.children[0] if node.children else None
        if value is not None and value.node_type == "identifier" and value.text in local_values:
            return [anonymise(v) for v in local_values[value.text]]
        return [anonymise(node.text or "")]

    signals: set[str] = set()
    for node in _iter(body):
        kind = node.node_type
        if kind in {"return_statement", "yield", "yield_expression"}:
            signals.update("return:" + value for value in returned(node))
        elif kind in {"raise_statement", "throw_statement"}:
            signals.add("raise:" + anonymise(node.text or ""))
        elif kind in {"global_statement", "nonlocal_statement"}:
            signals.add("global:" + _norm(node.text))
        elif kind in ASSIGNMENT_TYPES and node.children:
            target = node.children[0]
            if target.node_type in MEMBER_TYPES and _root_identifier(target) in roots:
                signals.add("mutate:" + _norm(target.text))
        elif kind in {"subscript", "subscript_expression"} and node.children:
            if _root_identifier(node) in params and any(c.node_type in STRING_TYPES for c in node.children[1:]):
                signals.add("key:" + _norm(node.text))
        elif kind in {"call", "call_expression", "method_invocation"}:
            site = _call_target(node, "")
            if not site or not site.receiver:
                continue
            root = site.receiver.split(".", 1)[0].split("[", 1)[0]
            if root not in roots:
                continue
            if site.name in MUTATING_METHODS:
                signals.add(f"mutcall:{site.receiver}.{site.name}")
            if site.name in {"get", "pop", "setdefault"} and root in params:
                args = node.children[-1] if node.children else None
                first_arg = args.children[0] if args and args.children else None
                if first_arg is not None and first_arg.node_type in STRING_TYPES:
                    signals.add(f"key:{site.receiver}.{site.name}({_norm(first_arg.text)})")
    return signals


def _class_bases(node: ASTNode) -> list[str]:
    bases: list[str] = []
    for child in node.children:
        if child.node_type == "argument_list":  # Python
            for arg in child.children:
                if arg.node_type in {"identifier", "attribute"} and arg.text:
                    bases.append(arg.text.split(".")[-1])
        elif child.node_type in {"class_heritage", "superclass", "super_interfaces", "extends_clause", "implements_clause"}:
            for sub in _iter(child):
                if sub.node_type in {"identifier", "type_identifier"} and sub.text:
                    bases.append(sub.text)
    seen: list[str] = []
    for base in bases:
        if base not in seen and base not in {"object"}:
            seen.append(base)
    return seen


def _class_fields(body: ASTNode | None) -> dict[str, str]:
    fields: dict[str, str] = {}
    if body is None:
        return fields
    for child in body.children:
        node = child
        if node.node_type == "expression_statement" and node.children:
            node = node.children[0]
        if node.node_type == "assignment" and node.children and node.children[0].node_type == "identifier":
            fields[node.children[0].text or ""] = _norm(node.text)
        elif node.node_type in {"public_field_definition", "field_definition"}:
            name = _first_child(node, {"property_identifier", "private_property_identifier", "identifier"})
            if name is not None and name.text:
                fields[name.text] = _norm(node.text)
        elif node.node_type == "field_declaration":
            for declarator in node.children:
                if declarator.node_type == "variable_declarator":
                    name = _first_child(declarator, {"identifier"})
                    if name is not None and name.text:
                        fields[name.text] = _norm(node.text)
    return fields


def _parse_imports(file_ast: FileAST) -> list[ImportInfo]:
    imports: list[ImportInfo] = []
    for node in _iter(file_ast.root):
        text = _norm(node.text)
        kind = node.node_type
        if kind == "import_statement" and file_ast.language == "python":
            for item in text[len("import "):].split(","):
                item = item.strip()
                module, _, alias = item.partition(" as ")
                module = module.strip()
                if module:
                    bound = alias.strip() or module.split(".")[0]
                    imports.append(ImportInfo(text, module, {bound}, node.start_line))
        elif kind == "import_from_statement":
            match = re.match(r"from\s+(\S+)\s+import\s+(.+)", text)
            if match:
                names = set()
                for item in match.group(2).strip("() ").split(","):
                    name, _, alias = item.strip().partition(" as ")
                    if name.strip() and name.strip() != "*":
                        names.add((alias or name).strip())
                imports.append(ImportInfo(text, match.group(1), names, node.start_line))
        elif kind in {"import_statement", "import_declaration"} and file_ast.language in {"javascript", "typescript", "tsx"}:
            match = re.search(r"""from\s+['"]([^'"]+)['"]|^import\s+['"]([^'"]+)['"]""", text)
            if match:
                module = match.group(1) or match.group(2)
                clause = text.split(" from ", 1)[0][len("import "):] if " from " in text else ""
                names = {
                    part.split(" as ")[-1].strip()
                    for part in re.split(r"[{},*]", clause)
                    if part.strip() and part.strip() != "type"
                }
                imports.append(ImportInfo(text, module, names, node.start_line))
        elif kind == "import_declaration" and file_ast.language == "java":
            module = text[len("import "):].rstrip(";").replace("static ", "").strip()
            imports.append(ImportInfo(text, module, {module.split(".")[-1]}, node.start_line))
    return imports


def index_file(file_ast: FileAST, relative_path: str) -> FileIndex:
    """Build the blocks of one parsed file. ``file_ast.path`` is ignored."""
    language = file_ast.language
    path = relative_path
    file_index = FileIndex(path=path, language=language, is_test=is_test_path(path))
    file_index.imports = _parse_imports(file_ast)

    ast_for_symbols = FileAST(path=path, language=language, root=file_ast.root, parse_error=file_ast.parse_error)
    symbols = extract_symbols(ast_for_symbols)

    # Declaration nodes, keyed the way symbols identify themselves.
    decl_nodes: dict[tuple[str, int], ASTNode] = {}
    for node in _iter(file_ast.root):
        if node.name and (node.node_type in CLASS_NODE_TYPES or node.node_type in FUNCTION_NODE_TYPES):
            decl_nodes.setdefault((node.name, node.start_line), node)

    module = Block(
        block_id=f"{path}::<module>", file_path=path, language=language, kind="module",
        name="<module>", qualname="<module>", parent_class=None, start_line=1,
        end_line=file_ast.root.end_line, symbol_type="module", is_test=file_index.is_test,
    )
    file_index.blocks["<module>"] = module

    node_to_block: dict[int, Block] = {}
    self_fields: dict[str, set[str]] = {}

    for symbol in symbols:
        qualname = f"{symbol.parent_name}.{symbol.name}" if symbol.parent_name else symbol.name
        if qualname in file_index.blocks:
            qualname = f"{qualname}@{symbol.start_line}"
        node = decl_nodes.get((symbol.name, symbol.start_line))
        if symbol.symbol_type == "class":
            kind = "class"
        elif symbol.name in {"__init__", "constructor"} or (node is not None and node.node_type == "constructor_declaration"):
            kind = "constructor"
        else:
            kind = symbol.symbol_type
        block = Block(
            block_id=f"{path}::{qualname}", file_path=path, language=language, kind=kind,
            name=symbol.name, qualname=qualname, parent_class=symbol.parent_name,
            start_line=symbol.start_line, end_line=symbol.end_line,
            symbol_type=symbol.symbol_type, is_test=file_index.is_test,
        )
        file_index.blocks[qualname] = block
        if node is None:
            continue
        node_to_block[id(node)] = block
        signature, body = _split_signature(node)
        block.signature = signature
        if kind == "class":
            block.bases = _class_bases(node)
            block.fields = _class_fields(body)
        else:
            block.params = _params(node)
            body_node = body or node
            block.body_hash = _hash(_norm(_strip_comments(body_node)))
            param_names = {p["name"] for p in block.params}
            block.escape_signals = _escape_signals(body_node, param_names)
            if symbol.parent_name:
                for signal in block.escape_signals:
                    match = re.match(r"mutate:(?:self|this)\.(\w+)$", signal)
                    if match:
                        self_fields.setdefault(symbol.parent_name, set()).add(match.group(1))

    for class_name, names in self_fields.items():
        class_block = file_index.blocks.get(class_name)
        if class_block is not None and class_block.kind == "class":
            for name in names:
                class_block.fields.setdefault(name, f"self.{name}")

    # Attribute calls, attribute uses and identifiers to the innermost block.
    module_signals: set[str] = set()

    def walk(node: ASTNode, current: Block) -> None:
        block = node_to_block.get(id(node), current)
        site = _call_target(node, language)
        if site is not None and site.name:
            block.calls.append(site)
        kind = node.node_type
        if kind in {"attribute", "member_expression", "field_access"} and node.children:
            last = node.children[-1]
            if last.text:
                block.attribute_uses.add(last.text)
        elif kind in {"identifier", "type_identifier"} and node.text:
            block.identifiers.add(node.text)
        if block is module and kind in {"assignment", "lexical_declaration", "variable_declaration"} and node is not file_ast.root:
            module_signals.add("assign:" + _norm(node.text))
        for child in node.children:
            walk(child, block)

    walk(file_ast.root, module)

    module.escape_signals = module_signals
    module.body_hash = _hash("\n".join(sorted(module_signals)))
    return file_index


# ======================================================================
# Repository index
# ======================================================================


@dataclass
class CallEdge:
    caller_id: str
    callee_id: str
    line: int
    confidence: str
    kind: str


class CodeIndex:
    """CodePlan's dependency graph for one repository revision."""

    def __init__(self, files: dict[str, FileIndex]):
        self.files = files
        self._relations_built = False

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------

    @classmethod
    def from_directory(cls, root: Path, only: Iterable[str] | None = None) -> "CodeIndex":
        """Parse every supported file under ``root`` (or just ``only``)."""
        files: dict[str, FileIndex] = {}
        candidates = (
            (root / path for path in only)
            if only is not None
            else (p for p in root.rglob("*") if p.is_file())
        )
        for file_path in candidates:
            relative = file_path.relative_to(root).as_posix()
            file_index = cls._index_path(file_path, relative)
            if file_index is not None:
                files[relative] = file_index
            if len(files) >= MAX_FILES:
                logger.warning("Code index stopped at %s files.", MAX_FILES)
                break
        return cls(files)

    @classmethod
    def from_file_asts(cls, file_asts: Iterable[FileAST]) -> "CodeIndex":
        """Build from ASTs whose ``path`` is already repository-relative."""
        files = {}
        for file_ast in file_asts:
            files[file_ast.path] = index_file(file_ast, file_ast.path)
        return cls(files)

    def derive(self, root: Path, changed_paths: Iterable[str], removed_paths: Iterable[str]) -> "CodeIndex":
        """Index of another revision that differs from this one only in the
        given paths, which are parsed from ``root``."""
        files = dict(self.files)
        for path in removed_paths:
            files.pop(path, None)
        for path in changed_paths:
            files.pop(path, None)
            file_index = self._index_path(root / path, path)
            if file_index is not None:
                files[path] = file_index
        return CodeIndex(files)

    @staticmethod
    def _index_path(file_path: Path, relative: str) -> FileIndex | None:
        if any(part in IGNORED_DIRECTORIES for part in Path(relative).parts):
            return None
        if not detect_language(relative) or not file_path.is_file():
            return None
        try:
            if file_path.stat().st_size > MAX_FILE_BYTES:
                return None
        except OSError:
            return None
        file_ast = parse_file(str(file_path))
        if file_ast is None:
            return None
        try:
            return index_file(file_ast, relative)
        except Exception:  # one odd file must not sink the whole analysis
            logger.exception("Could not index %s", relative)
            return None

    # ------------------------------------------------------------------
    # Lookups
    # ------------------------------------------------------------------

    def block(self, block_id: str) -> Block | None:
        path, _, qualname = block_id.partition("::")
        file_index = self.files.get(path)
        return file_index.blocks.get(qualname) if file_index else None

    def blocks(self) -> Iterable[Block]:
        for file_index in self.files.values():
            yield from file_index.blocks.values()

    # ------------------------------------------------------------------
    # Relations
    # ------------------------------------------------------------------

    def build_relations(self) -> None:
        if self._relations_built:
            return
        self._suffix_map: dict[str, list[str]] = {}
        for path in self.files:
            parts = path.split("/")
            for k in range(1, len(parts) + 1):
                self._suffix_map.setdefault("/".join(parts[-k:]), []).append(path)

        self._defs_by_name: dict[str, list[Block]] = {}
        self._classes_by_name: dict[str, list[Block]] = {}
        for block in self.blocks():
            if block.kind == "class":
                self._classes_by_name.setdefault(block.name, []).append(block)
            elif block.is_callable:
                self._defs_by_name.setdefault(block.name, []).append(block)

        self.file_imports: dict[str, set[str]] = {}
        self.importers: dict[str, set[str]] = {}
        self.import_bindings: dict[str, dict[str, str]] = {}  # file -> name -> target file
        for path, file_index in self.files.items():
            targets: set[str] = set()
            bindings: dict[str, str] = {}
            for info in file_index.imports:
                resolved = self.resolve_import(path, info.module)
                if resolved:
                    targets.add(resolved)
                    for name in info.bound_names:
                        bindings[name] = resolved
            self.file_imports[path] = targets
            self.import_bindings[path] = bindings
            for target in targets:
                self.importers.setdefault(target, set()).add(path)

        # Classes: bases, derived classes, overrides.
        self.base_classes: dict[str, set[str]] = {}
        self.derived_classes: dict[str, set[str]] = {}
        for block in self.blocks():
            if block.kind != "class":
                continue
            for base_name in block.bases:
                base = self._resolve_class(block.file_path, base_name)
                if base is not None and base.block_id != block.block_id:
                    self.base_classes.setdefault(block.block_id, set()).add(base.block_id)
                    self.derived_classes.setdefault(base.block_id, set()).add(block.block_id)

        self.overrides: dict[str, set[str]] = {}
        self.overridden_by: dict[str, set[str]] = {}
        for block in self.blocks():
            if not block.is_callable or not block.parent_class or block.kind == "constructor":
                continue
            owner = self.files[block.file_path].blocks.get(block.parent_class)
            if owner is None:
                continue
            for ancestor_id in self._ancestors(owner.block_id):
                base_method = self._method_of(ancestor_id, block.name)
                if base_method is not None:
                    self.overrides.setdefault(block.block_id, set()).add(base_method.block_id)
                    self.overridden_by.setdefault(base_method.block_id, set()).add(block.block_id)
                    break

        # Calls and instantiations.
        self.call_edges: list[CallEdge] = []
        self.called_by: dict[str, list[CallEdge]] = {}
        self.instantiated_by: dict[str, list[CallEdge]] = {}
        for block in self.blocks():
            seen: set[tuple[str, int]] = set()
            for site in block.calls:
                for callee, confidence in self._resolve_call(block, site):
                    key = (callee.block_id, site.line)
                    if key in seen or callee.block_id == block.block_id:
                        continue
                    seen.add(key)
                    edge = CallEdge(block.block_id, callee.block_id, site.line, confidence, site.kind)
                    if callee.kind == "class":
                        self.instantiated_by.setdefault(callee.block_id, []).append(edge)
                    else:
                        self.call_edges.append(edge)
                        self.called_by.setdefault(callee.block_id, []).append(edge)
        self._relations_built = True

    def resolve_import(self, source_path: str, module: str) -> str | None:
        for candidate in GraphBuilder._dependency_candidates(source_path=source_path, target=module):
            if candidate in self.files:
                return candidate
        if module.startswith("."):
            return None
        for candidate in GraphBuilder._dependency_candidates(source_path=source_path, target=module):
            matches = self._suffix_map.get(candidate, [])
            if len(matches) == 1:
                return matches[0]
        return None

    def _ancestors(self, class_id: str) -> list[str]:
        order, queue, seen = [], list(self.base_classes.get(class_id, ())), {class_id}
        while queue:
            current = queue.pop(0)
            if current in seen:
                continue
            seen.add(current)
            order.append(current)
            queue.extend(self.base_classes.get(current, ()))
        return order

    def _method_of(self, class_id: str, name: str) -> Block | None:
        cls = self.block(class_id)
        if cls is None:
            return None
        file_index = self.files[cls.file_path]
        for block in file_index.blocks.values():
            if block.parent_class == cls.name and block.name == name and block.is_callable:
                return block
        return None

    def constructor_of(self, class_id: str) -> Block | None:
        cls = self.block(class_id)
        if cls is None:
            return None
        for block in self.files[cls.file_path].blocks.values():
            if block.parent_class == cls.name and block.kind == "constructor":
                return block
        return None

    def _visible_files(self, path: str) -> list[str]:
        visible = [path, *sorted(self.file_imports.get(path, ()))]
        file_index = self.files.get(path)
        if file_index is not None and file_index.language == "java":
            # Classes in the same package need no import.
            package = path.rsplit("/", 1)[0] if "/" in path else ""
            visible += sorted(
                other for other, idx in self.files.items()
                if idx.language == "java" and other != path
                and (other.rsplit("/", 1)[0] if "/" in other else "") == package
            )
        return visible

    def _resolve_class(self, path: str, name: str) -> Block | None:
        bound = self.import_bindings.get(path, {}).get(name)
        for candidate_path in ([bound] if bound else []) + self._visible_files(path):
            block = self.files.get(candidate_path, FileIndex("", "")).blocks.get(name)
            if block is not None and block.kind == "class":
                return block
        candidates = self._classes_by_name.get(name, [])
        return candidates[0] if len(candidates) == 1 else None

    def _resolve_call(self, caller: Block, site: CallSite) -> list[tuple[Block, str]]:
        path = caller.file_path
        name = site.name

        if site.kind == "super":
            owner = self.files[path].blocks.get(caller.parent_class or "")
            if owner is None:
                return []
            for ancestor_id in self._ancestors(owner.block_id):
                if name in {"constructor", "<init>"} or (name == "__init__"):
                    target = self.constructor_of(ancestor_id)
                else:
                    target = self._method_of(ancestor_id, name)
                if target is not None:
                    return [(target, "self")]
            return []

        if site.kind == "new" or (site.receiver is None and name[:1].isupper()):
            cls = self._resolve_class(path, name)
            if cls is not None:
                results = [(cls, "local" if cls.file_path == path else "import")]
                ctor = self.constructor_of(cls.block_id)
                if ctor is not None:
                    results.append((ctor, results[0][1]))
                return results
            if site.kind == "new":
                return []

        receiver = site.receiver
        if receiver in SELF_NAMES and caller.parent_class:
            owner = self.files[path].blocks.get(caller.parent_class)
            if owner is not None:
                for class_id in [owner.block_id, *self._ancestors(owner.block_id)]:
                    target = self._method_of(class_id, name)
                    if target is not None:
                        return [(target, "self")]
            return []

        if receiver is None:
            for block in self.files[path].blocks.values():
                if block.name == name and block.is_callable and not block.parent_class:
                    return [(block, "local")]
            bound = self.import_bindings.get(path, {}).get(name)
            if bound:
                target = self.files[bound].blocks.get(name)
                if target is not None and target.is_callable:
                    return [(target, "import")]
                return []
            return self._name_match(name, top_level=True)

        # Square().area() / new Square().area() / Square.create(): the
        # receiver names its class, so use that class and its ancestors.
        class_match = re.match(r"^(?:new\s+)?([A-Z]\w*)\s*(?:\(.*\))?$", receiver or "")
        if class_match:
            cls = self._resolve_class(path, class_match.group(1))
            if cls is not None:
                for class_id in [cls.block_id, *self._ancestors(cls.block_id)]:
                    target = self._method_of(class_id, name)
                    if target is not None:
                        return [(target, "local" if target.file_path == path else "import")]
                return []

        # module.func() where module is an imported alias.
        root = receiver.split(".")[0]
        bound = self.import_bindings.get(path, {}).get(root)
        if bound and "." not in receiver:
            target = self.files[bound].blocks.get(name)
            if target is not None and target.is_callable:
                return [(target, "import")]
            cls_target = self.files[bound].blocks.get(root)
            if cls_target is None:
                return []
        # ClassName.method() or obj.method(): methods defined in visible files.
        matches = []
        for visible in self._visible_files(path):
            for block in self.files[visible].blocks.values():
                if block.name == name and block.parent_class and block.is_callable:
                    matches.append(block)
        if 0 < len(matches) <= NAME_MATCH_LIMIT:
            confidence = "local" if all(m.file_path == path for m in matches) else "import"
            return [(m, confidence) for m in matches]
        if matches:
            return []
        return self._name_match(name, top_level=False)

    def _name_match(self, name: str, *, top_level: bool) -> list[tuple[Block, str]]:
        if name in COMMON_METHOD_NAMES or name.startswith("__"):
            return []
        candidates = [
            b for b in self._defs_by_name.get(name, [])
            if (b.parent_class is None) == top_level
        ]
        if 0 < len(candidates) < NAME_MATCH_LIMIT:
            return [(c, "name_match") for c in candidates]
        return []

    # ------------------------------------------------------------------
    # CodePlan Rel(D, B, rel)
    # ------------------------------------------------------------------

    def rel(self, block_id: str, relation: str, member: str | None = None) -> list[tuple[str, list[int], str]]:
        """Blocks related to ``block_id`` by ``relation``.

        Returns (block_id, evidence line numbers, confidence) triples.
        """
        self.build_relations()
        block = self.block(block_id)
        if block is None:
            return []
        out: dict[str, tuple[list[int], str]] = {}

        def add(target_id: str, line: int | None = None, confidence: str = "resolved") -> None:
            lines, conf = out.setdefault(target_id, ([], confidence))
            if line is not None and line not in lines:
                lines.append(line)

        if relation == "CalledBy":
            for edge in self.called_by.get(block_id, []):
                add(edge.caller_id, edge.line, edge.confidence)
        elif relation == "InstantiatedBy":
            for edge in self.instantiated_by.get(block_id, []):
                add(edge.caller_id, edge.line, edge.confidence)
        elif relation == "Overrides":
            for target in self.overrides.get(block_id, ()):
                add(target)
        elif relation == "OverriddenBy":
            for target in self.overridden_by.get(block_id, ()):
                add(target)
        elif relation == "BaseClassOf":
            for target in self.derived_classes.get(block_id, ()):
                add(target)
        elif relation == "DerivedClassOf":
            for target in self.base_classes.get(block_id, ()):
                add(target)
        elif relation == "ConstructedBy":
            ctor = self.constructor_of(block_id)
            if ctor is not None:
                add(ctor.block_id)
        elif relation == "UsedBy" and member:
            scope = {block.file_path} | self.importers.get(block.file_path, set())
            for path in scope:
                for other in self.files[path].blocks.values():
                    if other.kind != "class" and member in other.attribute_uses:
                        add(other.block_id)
        elif relation == "ImportedBy" and member:
            names = set(member.split(","))
            for other in self.files[block.file_path].blocks.values():
                if names & other.identifiers and other.kind != "class":
                    add(other.block_id)
        out.pop(block_id, None)
        return [(target, lines, confidence) for target, (lines, confidence) in out.items()]

    def importer_blocks(self, path: str) -> list[str]:
        """Module blocks of files that import ``path``."""
        self.build_relations()
        return [f"{importer}::<module>" for importer in sorted(self.importers.get(path, ()))]
