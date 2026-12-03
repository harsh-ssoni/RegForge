"""Change-impact engine on small two-revision repositories.

Scenarios mirror the CodePlan paper's examples where oracle-guided repair
(build / type checker) finds nothing, but dependent code still needs work.
"""

from pathlib import Path

import pytest

from ai_services.change_impact.models import FileChange


def _grammars_available() -> bool:
    try:
        from tree_sitter_language_pack import get_parser

        for language in ("python", "typescript", "java"):
            get_parser(language)
        return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(not _grammars_available(), reason="tree-sitter grammars not downloadable")


def _write(root: Path, files: dict[str, str]) -> None:
    for path, content in files.items():
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")


def run(tmp_path, base: dict[str, str], head: dict[str, str], renames: dict[str, str] | None = None):
    """Build both revisions, derive GitHub-style file changes, run the engine."""
    from ai_services.change_impact import analyze_change

    renames = renames or {}  # head path -> base path
    base_root, head_root = tmp_path / "base", tmp_path / "head"
    _write(base_root, base)
    _write(head_root, head)
    renamed_from = set(renames.values())
    changes = []
    for path in sorted(set(base) | set(head)):
        if path in renames:
            changes.append(FileChange(path=path, status="renamed", previous_path=renames[path]))
        elif path in renamed_from:
            continue
        elif path not in base:
            changes.append(FileChange(path=path, status="added"))
        elif path not in head:
            changes.append(FileChange(path=path, status="removed"))
        elif base[path] != head[path]:
            changes.append(FileChange(path=path, status="modified"))
    return analyze_change(base_root=base_root, head_root=head_root, file_changes=changes,
                          base_sha="b" * 40, head_sha="h" * 40)


def labels(report) -> set[tuple[str, str]]:
    return {(c.label, c.qualname) for c in report.changes}


def obligation(report, qualname):
    matches = [o for o in report.obligations if o.qualname == qualname]
    assert matches, f"no obligation for {qualname}: {[o.qualname for o in report.obligations]}"
    return matches[0]


LOADER = '''
def load_ckpt(path, cache_dir=None):
    return _get_state(path, filename="all.pt", cache_dir=cache_dir)


def _get_state(path, filename, cache_dir):
    return (path, filename, cache_dir)
'''

LOADER_HEAD = '''
def load_ckpt(path, filename=None, cache_dir=None):
    return _get_state(path, filename=filename, cache_dir=cache_dir)


def _get_state(path, filename, cache_dir):
    return (path, filename, cache_dir)
'''

USER = '''
from pkg.loader import load_ckpt


def build_model(path):
    state = load_ckpt(path)
    return state
'''


def test_default_parameter_signature_change_flags_untouched_callers(tmp_path):
    """CodePlan T-2: a defaulted parameter breaks no build, yet callers need review."""
    report = run(tmp_path, {"pkg/loader.py": LOADER, "pkg/user.py": USER},
                 {"pkg/loader.py": LOADER_HEAD, "pkg/user.py": USER})

    assert ("MMS", "load_ckpt") in labels(report)
    caller = obligation(report, "build_model")
    assert caller.status == "at_risk"
    assert caller.file_path == "pkg/user.py"
    cause = caller.causes[0]
    assert cause.relation == "CalledBy"
    assert cause.confidence == "import"
    assert "added parameter `filename` (with a default)" in cause.explanation
    assert cause.evidence_lines == [6]


SENDER = '''
def send_request(data):
    api_key = data.pop("api_key")
    return api_key
'''
SENDER_HEAD = '''
def send_request(data):
    api_key = data.pop("api_key")
    api_endpoint = data.pop("api_endpoint")
    return api_key, api_endpoint
'''
CLIENT = '''
from sender import send_request


def ask(question):
    return send_request({"api_key": "k", "q": question})
'''


def test_body_change_that_reads_a_new_key_escapes_to_callers(tmp_path):
    """CodePlan T-3: the function now expects a new key in its argument."""
    report = run(tmp_path, {"sender.py": SENDER, "client.py": CLIENT},
                 {"sender.py": SENDER_HEAD, "client.py": CLIENT})

    body = [c for c in report.changes if c.label == "MMB"]
    assert body and body[0].escaping
    assert any("api_endpoint" in d for d in body[0].details)
    assert obligation(report, "ask").status == "at_risk"


def test_local_only_body_change_has_no_impact(tmp_path):
    head = SENDER.replace("api_key = data", "key = data").replace("return api_key", "return key")
    report = run(tmp_path, {"sender.py": SENDER, "client.py": CLIENT},
                 {"sender.py": head, "client.py": CLIENT})

    assert [(c.label, c.escaping) for c in report.changes] == [("MMB", False)]
    assert report.obligations == []


def test_comment_only_change_is_not_a_change(tmp_path):
    head = SENDER.replace('    return api_key', '    # keep the key\n    return api_key')
    report = run(tmp_path, {"sender.py": SENDER}, {"sender.py": head})
    assert report.changes == []


SUBSCRIBER = '''
class Subscriber:
    def __init__(self):
        self._acc = 0

    def on_complete(self):
        print("Accumulated", self._acc)


def make():
    return Subscriber()
'''
SUBSCRIBER_HEAD = '''
class Subscriber:
    def __init__(self):
        self._acc = 0

    def on_complete(self):
        self._output.write_line("Accumulated", self._acc)

    def attach(self, output):
        self._output = output


def make():
    return Subscriber()
'''


def test_added_field_puts_the_untouched_constructor_at_risk(tmp_path):
    """CodePlan Ext-1: a new member needs initialising in the constructor."""
    report = run(tmp_path, {"subscriber.py": SUBSCRIBER}, {"subscriber.py": SUBSCRIBER_HEAD})

    assert ("AF", "Subscriber") in labels(report)
    ctor = obligation(report, "Subscriber.__init__")
    assert ctor.status == "at_risk"
    assert any(c.relation == "ConstructedBy" for c in ctor.causes)


SHAPES = '''
class Shape:
    def area(self, scale):
        raise NotImplementedError


class Square(Shape):
    def area(self, scale):
        return 4 * scale

    def describe(self):
        return f"square {self.area(1)}"
'''


def test_signature_change_reaches_the_overridden_base_method(tmp_path):
    """Build tools blame the override; the base declaration needs the edit."""
    head = SHAPES.replace("class Square(Shape):\n    def area(self, scale):",
                          "class Square(Shape):\n    def area(self, scale, unit):")
    report = run(tmp_path, {"shapes.py": SHAPES}, {"shapes.py": head})

    base = obligation(report, "Shape.area")
    assert base.status == "at_risk"
    assert {c.relation for c in base.causes} == {"Overrides"}
    assert obligation(report, "Square.describe").causes[0].confidence == "self"


def test_deleted_function_outranks_softer_impacts(tmp_path):
    base = {
        "util.py": "def helper(x):\n    return x\n\n\ndef other(y):\n    return [y]\n",
        "app.py": "from util import helper, other\n\n\ndef run_a():\n    return helper(1)\n\n\ndef run_b():\n    return other(2)\n",
    }
    head = dict(base, **{"util.py": "def other(y):\n    return (y,)\n"})
    report = run(tmp_path, base, head)

    assert ("DM", "helper") in labels(report)
    run_a, run_b = obligation(report, "run_a"), obligation(report, "run_b")
    assert run_a.priority > run_b.priority
    assert report.obligations[0].qualname == "run_a"


def test_existing_tests_that_exercise_the_change_are_linked(tmp_path):
    files = {"sender.py": SENDER, "client.py": CLIENT,
             "tests/test_client.py": "from client import ask\n\n\ndef test_ask():\n    assert ask('q')\n"}
    report = run(tmp_path, files, dict(files, **{"sender.py": SENDER_HEAD}))

    links = {(link["qualname"], link["hops"]) for link in report.test_links}
    assert ("test_ask", 2) in links
    assert report.stats()["covering_tests"] == 1


TS_UTIL = "export function formatPrice(amount: number): string {\n  return `$${amount}`;\n}\n"
TS_CART = (
    'import { formatPrice } from "./util";\n\n'
    "export const total = (items: number[]) => formatPrice(items.reduce((a, b) => a + b, 0));\n"
)


def test_typescript_signature_change_reaches_arrow_function_caller(tmp_path):
    head_util = TS_UTIL.replace("amount: number)", "amount: number, currency: string)")
    report = run(tmp_path, {"src/util.ts": TS_UTIL, "src/cart.ts": TS_CART},
                 {"src/util.ts": head_util, "src/cart.ts": TS_CART})

    assert ("MMS", "formatPrice") in labels(report)
    caller = obligation(report, "total")
    assert caller.status == "at_risk"
    assert "added parameter `currency` (required)" in caller.causes[0].explanation


JAVA_SERVICE = (
    "package app;\n\npublic class Billing {\n"
    "    public String invoice(int amount) { return \"\" + amount; }\n}\n"
)
JAVA_USER = (
    "package app;\n\npublic class Checkout {\n"
    "    public String pay() { return new Billing().invoice(5); }\n}\n"
)


def test_java_same_package_caller_and_return_type_name(tmp_path):
    head = JAVA_SERVICE.replace("invoice(int amount)", "invoice(int amount, String currency)")
    report = run(tmp_path, {"src/app/Billing.java": JAVA_SERVICE, "src/app/Checkout.java": JAVA_USER},
                 {"src/app/Billing.java": head, "src/app/Checkout.java": JAVA_USER})

    # `String invoice(...)` must be named after the method, not its return type.
    assert ("MMS", "Billing.invoice") in labels(report)
    assert obligation(report, "Checkout.pay").status == "at_risk"


def test_renamed_file_maps_callers_to_their_head_location(tmp_path):
    base = {"pkg/loader.py": LOADER, "pkg/user.py": USER}
    head = {"pkg/checkpoints.py": LOADER_HEAD,
            "pkg/user.py": USER.replace("pkg.loader", "pkg.checkpoints")}
    report = run(tmp_path, base, head, renames={"pkg/checkpoints.py": "pkg/loader.py"})

    assert ("MMS", "load_ckpt") in labels(report)
    caller = obligation(report, "build_model")
    assert caller.file_path == "pkg/user.py"
    assert caller.status == "at_risk"  # only the import line was updated
    # The import moved to the new module but still binds load_ckpt, so the
    # removed import itself puts nothing at risk.
    assert all(c.relation != "ImportedBy" for c in caller.causes)


def test_report_serialises_to_json(tmp_path):
    import json

    report = run(tmp_path, {"pkg/loader.py": LOADER, "pkg/user.py": USER},
                 {"pkg/loader.py": LOADER_HEAD, "pkg/user.py": USER})
    data = json.loads(json.dumps(report.to_dict()))
    assert data["stats"]["at_risk"] == 1
    assert data["edges"][0]["relation"] == "CalledBy"
    assert data["changes"][0]["label_name"] == "Method signature modified"
