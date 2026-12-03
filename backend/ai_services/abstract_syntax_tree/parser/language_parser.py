import logging
import os
from pathlib import Path

from tree_sitter_language_pack import get_parser

logger = logging.getLogger(__name__)

# Grammars are baked into the image under TSLP_CACHE_DIR (see Containerfile).
# Without it the pack downloads them into a per-user home cache at runtime,
# which every container recreate loses (and a slow network times out).
if os.getenv("TSLP_CACHE_DIR"):
    from tree_sitter_language_pack import PackConfig, configure

    configure(PackConfig(cache_dir=os.environ["TSLP_CACHE_DIR"]))

# Languages whose grammar could not be loaded in this process. Callers report
# them, because files in these languages are silently left unparsed.
FAILED_LANGUAGES: set[str] = set()

from ai_services.abstract_syntax_tree.models.ast_models import (
    ASTNode,
    FileAST,
)


LANGUAGE_MAP = {
    ".py": "python",
    ".js": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".jsx": "javascript",
    ".ts": "typescript",
    ".mts": "typescript",
    ".tsx": "tsx",
    ".java": "java",
}


NAMED_DECLARATION_TYPES = {
    # Python
    "class_definition",
    "function_definition",

    # JavaScript / TypeScript
    "class_declaration",
    "function_declaration",
    "method_definition",

    # Java
    "method_declaration",
    "constructor_declaration",
}


# Anonymous functions take the name of the variable they are assigned to:
#     const handler = (req) => { ... }
ANONYMOUS_FUNCTION_TYPES = {
    "arrow_function",
    "function_expression",
    "function",
}


def detect_language(file_path: str) -> str | None:
    """Detect supported language from the file extension."""

    return LANGUAGE_MAP.get(
        Path(file_path).suffix.lower()
    )


def get_parser_for_file(file_path: str):
    """Return detected language and Tree-sitter parser."""

    language = detect_language(file_path)

    if not language:
        return None, None

    if language in FAILED_LANGUAGES:
        return language, None  # do not retry a failed grammar download per file

    try:
        parser = get_parser(language)
        return language, parser

    except Exception as exc:
        FAILED_LANGUAGES.add(language)
        logger.warning("Failed to load parser for %s: %s", language, exc)

        return language, None


def _extract_node_name(node) -> str | None:
    """
    Extract the identifier associated with a declaration.

    The grammar's ``name`` field is used first: scanning children for the
    first identifier picks the return type for Java methods such as
    ``String format()``.
    """

    name_node = node.child_by_field_name("name")

    if name_node is not None and name_node.text:
        return name_node.text.decode("utf-8")

    for child in node.named_children:

        if child.type in {
            "identifier",
            "type_identifier",
            "property_identifier",
            "field_identifier",
        }:

            if child.text:
                return child.text.decode("utf-8")

    return None


def build_node(node, name_hint: str | None = None) -> ASTNode:
    """
    Convert a Tree-sitter node into our normalized ASTNode.
    """

    name = None

    if node.type in NAMED_DECLARATION_TYPES:
        name = _extract_node_name(node)

    elif node.type in ANONYMOUS_FUNCTION_TYPES:
        name = name_hint

    # const handler = () => {...}  /  handler = function () {...}
    child_hint = None

    if node.type in {"variable_declarator", "assignment_expression"}:
        target = (
            node.child_by_field_name("name")
            or node.child_by_field_name("left")
        )
        value = (
            node.child_by_field_name("value")
            or node.child_by_field_name("right")
        )

        if (
            target is not None
            and value is not None
            and value.type in ANONYMOUS_FUNCTION_TYPES
            and target.type == "identifier"
            and target.text
        ):
            child_hint = target.text.decode("utf-8")

    text = None

    if node.text:
        try:
            text = node.text.decode("utf-8")
        except UnicodeDecodeError:
            text = None

    return ASTNode(
        node_type=node.type,
        name=name,
        text=text,
        start_line=node.start_point[0] + 1,
        end_line=node.end_point[0] + 1,
        children=[
            build_node(child, child_hint)
            for child in node.named_children
        ],
    )


def parse_file(file_path: str) -> FileAST | None:
    """
    Parse a supported source file and return normalized AST.
    """

    language, parser = get_parser_for_file(file_path)

    if not language or parser is None:
        return None

    path = Path(file_path)

    try:
        source = path.read_bytes()

        tree = parser.parse(source)

        return FileAST(
            path=str(path),
            language=language,
            root=build_node(tree.root_node),
            parse_error=tree.root_node.has_error,
        )

    except Exception as exc:
        print(
            f"Failed to parse {file_path}: {exc}"
        )

        return None