"""Test generation: target selection, failure classification, the
differential pipeline (fake runner + fake LLM), the Podman client
(mock transport) and the API."""

import io
import json
import tarfile
from pathlib import Path

import httpx
import pytest

from ai_services.test_generation.context import TargetContext, python_import_root
from ai_services.test_generation.generator import extract_code, validate
from ai_services.test_generation.pipeline import TestGenerationPipeline, classify_case
from ai_services.test_generation.runner import (
    ABSENT, ASSERTION, ENV, EXCEPTION, PASSED, CaseResult, Environment, FileRun, classify_failure, parse_junit,
)
from ai_services.test_generation.sandbox import PodmanClient, build_archive
from ai_services.test_generation.targets import candidate_targets, select_targets, target_id_for
from conftest import make_project_with_version, make_session, make_user

# ----------------------------------------------------------------------
# Targets
# ----------------------------------------------------------------------

IMPACT_RESULT = {
    "changes": [
        {"change_id": "c1", "label": "MMS", "file_path": "app/pricing.py", "block_id": "app/pricing.py::total",
         "qualname": "total", "kind": "function", "start_line": 3, "end_line": 9, "side": "head", "escaping": True},
        {"change_id": "c2", "label": "MMB", "file_path": "web/Button.tsx", "block_id": "web/Button.tsx::Button",
         "qualname": "Button", "kind": "function", "start_line": 1, "end_line": 5, "side": "head", "escaping": True},
        {"change_id": "c3", "label": "MMB", "file_path": "tests/test_pricing.py",
         "block_id": "tests/test_pricing.py::test_total", "qualname": "test_total", "kind": "function",
         "start_line": 1, "end_line": 4, "side": "head", "escaping": False},
    ],
    "obligations": [
        {"obligation_id": "o1", "block_id": "app/cart.py::Cart.checkout", "file_path": "app/cart.py",
         "qualname": "Cart.checkout", "kind": "method", "start_line": 10, "end_line": 20, "exists_in_head": True,
         "status": "at_risk", "is_test": False, "priority": 7.5,
         "causes": [{"change_id": "c1", "relation": "CalledBy", "explanation": "Calls total(), whose signature changed."}]},
        {"obligation_id": "o2", "block_id": "app/cart.py::Cart.add", "file_path": "app/cart.py",
         "qualname": "Cart.add", "kind": "method", "start_line": 22, "end_line": 25, "exists_in_head": True,
         "status": "co_changed", "is_test": False, "priority": 3.0, "causes": []},
    ],
    "test_links": [],
}


def test_candidates_cover_changed_and_dependent_code_and_flag_unsupported():
    candidates = candidate_targets(IMPACT_RESULT)
    by_name = {c["qualname"]: c for c in candidates}
    assert set(by_name) == {"total", "Button", "Cart.checkout"}  # test files and co-changed code excluded
    assert by_name["total"]["role"] == "changed" and by_name["total"]["language"] == "python"
    assert "no existing test" in by_name["total"]["reason"]
    assert by_name["Cart.checkout"]["role"] == "dependent"
    assert by_name["Cart.checkout"]["labels"] == ["MMS"]
    assert by_name["Button"]["supported"] is False and "TSX" in by_name["Button"]["unsupported_reason"]
    assert candidates[-1]["qualname"] == "Button"  # unsupported last


def test_select_targets_honours_requested_ids_and_skips_unsupported():
    wanted = [target_id_for("app/cart.py::Cart.checkout"), target_id_for("web/Button.tsx::Button")]
    chosen = select_targets(IMPACT_RESULT, wanted, limit=10)
    assert [c["qualname"] for c in chosen] == ["Cart.checkout"]
    assert len(select_targets(IMPACT_RESULT, None, limit=1)) == 1


def test_python_import_root_is_above_the_outermost_package(tmp_path):
    (tmp_path / "backend/app/services").mkdir(parents=True)
    (tmp_path / "backend/app/__init__.py").write_text("")
    (tmp_path / "backend/app/services/__init__.py").write_text("")
    assert python_import_root(tmp_path, "backend/app/services/price.py") == ("backend", "app.services.price")
    assert python_import_root(tmp_path, "scripts/tool.py") == ("scripts", "tool")


# ----------------------------------------------------------------------
# Generator output handling
# ----------------------------------------------------------------------


def test_extract_and_validate_generated_code():
    reply = "Here you go:\n```python\nfrom m import f\n\ndef test_f():\n    assert f() == 1\n```\n"
    code = extract_code(reply)
    assert code.startswith("from m import f") and validate(code, "python") is None
    assert "SyntaxError" in validate("def test_x(:\n", "python")
    assert validate("def helper():\n    pass\n", "python") == "The file defines no test_ functions."
    assert validate("import { test } from 'node:test';\ntest('x', () => {});\n", "javascript") is None
    assert "Jest" in validate("import { test } from 'node:test';\ntest('x', () => { expect(1) });", "javascript")


# ----------------------------------------------------------------------
# Results
# ----------------------------------------------------------------------


def _case(kind):
    return CaseResult("t", kind)


@pytest.mark.parametrize(
    "head, base, has_base, expected",
    [
        (PASSED, PASSED, True, "stable"),
        (ASSERTION, PASSED, True, "regression"),
        (EXCEPTION, PASSED, True, "regression"),
        (PASSED, ASSERTION, True, "behaviour_changed"),
        (PASSED, ABSENT, True, "new_behaviour"),
        (ASSERTION, ASSERTION, True, "fails_both"),
        (PASSED, None, False, "passes"),
        (ENV, PASSED, True, "not_run"),
        (PASSED, ENV, True, "passes"),
    ],
)
def test_case_classification(head, base, has_base, expected):
    assert classify_case(_case(head), _case(base) if base else None, has_base) == expected


def test_failure_kinds():
    local = {"app"}
    names = {"total"}
    assert classify_failure("ModuleNotFoundError: No module named 'fastapi'", target_names=names, local_modules=local) == ENV
    assert classify_failure("ModuleNotFoundError: No module named 'app.pricing'", target_names=names, local_modules=local) == ABSENT
    assert classify_failure("ImportError: cannot import name 'total' from 'app.pricing'", target_names=names, local_modules=local) == ABSENT
    assert classify_failure("SyntaxError: The requested module './p.js' does not provide an export named 'total'", target_names=names, local_modules=local) == ABSENT
    assert classify_failure("Error [ERR_MODULE_NOT_FOUND]: Cannot find package 'lodash'", target_names=names, local_modules=local) == ENV
    assert classify_failure("E       assert 3 == 4", target_names=names, local_modules=local) == ASSERTION
    assert classify_failure("TypeError: unsupported operand", target_names=names, local_modules=local) == EXCEPTION


def test_parse_pytest_junit():
    xml = b"""<?xml version="1.0"?><testsuites><testsuite>
      <testcase classname="test_rf" name="test_ok" time="0.01"/>
      <testcase classname="test_rf" name="test_bad" time="0.02"><failure message="assert 1 == 2">E   assert 1 == 2</failure></testcase>
      <testcase classname="test_rf" name="test_skip"><skipped message="nope"/></testcase>
    </testsuite></testsuites>"""
    run = parse_junit(xml, target_names={"f"}, local_modules=set())
    assert [(c.name, c.kind) for c in run.cases] == [("test_ok", PASSED), ("test_bad", ASSERTION), ("test_skip", "skipped")]
    assert run.file_kind is None

    collection = b"""<testsuites><testsuite><testcase classname="" name=".regforge_tests.test_rf_x">
      <error message="collection failure">ImportError: cannot import name 'f' from 'm'</error></testcase></testsuite></testsuites>"""
    run = parse_junit(collection, target_names={"f"}, local_modules=set())
    assert run.cases == [] and run.file_kind == ABSENT


# ----------------------------------------------------------------------
# Pipeline (fake runner + fake LLM)
# ----------------------------------------------------------------------


def _context(target_id, qualname, role="dependent"):
    target = {"target_id": target_id, "qualname": qualname, "file_path": "app/m.py", "role": role,
              "reason": "Calls total()", "priority": 5.0, "is_new": False, "change_ids": []}
    return TargetContext(target=target, language="python", run_root="", test_path=f".regforge_tests/test_rf_{target_id}.py",
                         import_hint=f"from app.m import {qualname}", head_source=f"def {qualname}():\n    return 1",
                         base_source=None, file_header="")


class FakeRunner:
    """Scripted results per (test id, side, call number)."""

    def __init__(self, script):
        self.script = script
        self.calls = {}
        self.environments = 0

    def prepare_environment(self, language, run_root, repo_root):
        self.environments += 1
        return Environment(language, run_root, "img", "ready")

    def run_tests(self, env, repo_root, tests):
        side = "head" if repo_root.name == "head" else "base"
        out = {}
        for test in tests:
            n = self.calls.get((test.test_id, side), 0)
            self.calls[(test.test_id, side)] = n + 1
            kinds = self.script[test.test_id][side]
            kind = kinds[min(n, len(kinds) - 1)]
            out[test.test_id] = FileRun(cases=[CaseResult("test_behaviour", kind, "assert 1 == 2" if kind != PASSED else "")])
        return out


GOOD_TEST = "```python\nfrom app.m import f\n\ndef test_behaviour():\n    assert f() == 1\n```"
BUG_TEST = "```python\n# regforge: suspected-bug: returns 2 for an empty cart\nfrom app.m import f\n\ndef test_behaviour():\n    assert f() == 1\n```"


def test_pipeline_finds_regressions_repairs_and_confirms(tmp_path):
    head, base = tmp_path / "head", tmp_path / "base"
    head.mkdir(), base.mkdir()
    contexts = [_context("reg", "checkout"), _context("bug", "total"), _context("flk", "add"), _context("ok", "tax")]
    runner = FakeRunner({
        "reg": {"head": [ASSERTION], "base": [PASSED]},                 # confirmed regression
        "bug": {"head": [ASSERTION], "base": [ASSERTION]},              # never passes -> repair -> suspected bug
        "flk": {"head": [ASSERTION, PASSED], "base": [PASSED]},         # diverges once, not on re-run
        "ok": {"head": [PASSED], "base": [PASSED]},
    })
    prompts = []

    def generate(system, prompt):
        prompts.append(prompt)
        return BUG_TEST if "fails against BOTH" in prompt else GOOD_TEST

    progress = []
    result = TestGenerationPipeline(
        contexts=contexts, head_root=head, base_root=base, generate=generate, runner=runner,
        progress=lambda *a: progress.append(a[0]),
    ).run()

    by_id = {t["target_id"]: t for t in result["tests"]}
    assert by_id["reg"]["outcome"] == "regression" and by_id["reg"]["cases"][0]["confirmed"] is True
    assert by_id["bug"]["outcome"] == "suspected_bug" and by_id["bug"]["repaired"] is True
    assert by_id["bug"]["suspected_bug"] == "returns 2 for an empty cart"
    assert by_id["flk"]["outcome"] == "flaky"
    assert by_id["ok"]["outcome"] == "stable"
    assert [t["target_id"] for t in result["tests"]][:2] == ["reg", "bug"]  # most important first
    assert result["stats"]["regressions"] == 1 and result["stats"]["repaired"] == 1
    assert result["stats"]["matrix"]["pass_fail"] == 1
    assert runner.environments == 1  # one environment per (language, root)
    assert "contract" in prompts[0] and "was NOT edited" in prompts[0]
    assert {"environment", "generating", "running", "repairing", "confirming"} <= set(progress)


def test_pipeline_without_a_parent_commit_only_runs_the_head(tmp_path):
    head = tmp_path / "head"
    head.mkdir()
    runner = FakeRunner({"a": {"head": [PASSED], "base": [PASSED]}})
    result = TestGenerationPipeline(
        contexts=[_context("a", "f", role="changed")], head_root=head, base_root=None,
        generate=lambda s, p: GOOD_TEST, runner=runner,
    ).run()
    assert result["tests"][0]["outcome"] == "passes" and result["has_base"] is False
    assert all(side == "head" for _, side in runner.calls)


def test_target_with_problems_is_reported_not_run_without_calling_the_llm(tmp_path):
    context = _context("x", "f")
    context.problems.append("f is not exported")
    called = []
    result = TestGenerationPipeline(
        contexts=[context], head_root=tmp_path, base_root=None,
        generate=lambda s, p: called.append(1) or GOOD_TEST, runner=FakeRunner({}),
    ).run()
    assert result["tests"][0]["outcome"] == "not_run" and called == []


# ----------------------------------------------------------------------
# Podman client (mock transport)
# ----------------------------------------------------------------------


def _tar(files):
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as tar:
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


def test_podman_client_runs_an_isolated_container_and_always_removes_it():
    seen = []

    def handler(request: httpx.Request):
        seen.append((request.method, request.url.path))
        path = request.url.path
        if path.endswith("/containers/create"):
            body = json.loads(request.content)
            seen.append(("body", body))
            return httpx.Response(201, json={"Id": "c1"})
        if path.endswith("/wait"):
            return httpx.Response(200, json={"StatusCode": 0})
        if path.endswith("/logs"):
            frame = b"\x01\x00\x00\x00" + len(b"hello\n").to_bytes(4, "big") + b"hello\n"
            return httpx.Response(200, content=frame)
        if request.method == "GET" and path.endswith("/archive"):
            return httpx.Response(200, content=_tar({"out/t1.exit": b"0\n"}))
        return httpx.Response(200, json={})

    client = PodmanClient("/nowhere.sock", transport=httpx.MockTransport(handler))
    archive, _ = build_archive(repo_root=None, files={"work/run.sh": "echo hi"})
    run = client.run(image="img", command=["sh", "/work/run.sh"], archive=archive, timeout=10)

    body = next(item for kind, item in seen if kind == "body")
    host = body["HostConfig"]
    assert host["NetworkMode"] == "none" and body["NetworkDisabled"] is True
    assert host["CapDrop"] == ["ALL"] and "no-new-privileges" in host["SecurityOpt"]
    assert host["PidsLimit"] and host["Memory"] and body["User"] == "65534:65534"
    assert run.exit_code == 0 and run.logs == "hello\n" and run.outputs == {"t1.exit": b"0\n"}
    assert ("DELETE", "/v1.41/containers/c1") in seen


def test_archive_skips_vcs_and_dependency_folders(tmp_path):
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git/config").write_text("x")
    (tmp_path / "node_modules/pkg").mkdir(parents=True)
    (tmp_path / "node_modules/pkg/index.js").write_text("x")
    (tmp_path / "app").mkdir()
    (tmp_path / "app/m.py").write_text("x = 1")
    archive, _ = build_archive(repo_root=tmp_path, files={"work/repo/.regforge_tests/test_a.py": "def test(): pass"})
    with tarfile.open(fileobj=archive) as tar:
        names = set(tar.getnames())
    assert "work/repo/app/m.py" in names and "work/repo/.regforge_tests/test_a.py" in names
    assert not any(".git" in n.split("/") or "node_modules" in n for n in names)


# ----------------------------------------------------------------------
# API
# ----------------------------------------------------------------------


@pytest.fixture()
def owner(db_session):
    user = make_user(db_session)
    project, _ = make_project_with_version(db_session, user)
    headers = {"Authorization": f"Bearer {make_session(db_session, user)}"}
    return user, project, headers


@pytest.fixture()
def analysis(db_session, owner):
    from app.models.change_impact_analysis import ChangeImpactAnalysis

    _, project, _ = owner
    item = ChangeImpactAnalysis(project_id=project.id, head_sha="a" * 40, base_sha="b" * 40,
                                status="completed", stage="completed", result=IMPACT_RESULT)
    db_session.add(item)
    db_session.commit()
    return item


@pytest.fixture()
def dispatched(monkeypatch):
    from app.routes import test_generation as route

    sent = []

    def fake_dispatch(db, run):
        run.celery_task_id = f"task-{run.id}"
        db.commit()
        sent.append(run.id)

    monkeypatch.setattr(route, "dispatch_test_generation", fake_dispatch)
    return sent


def test_candidates_endpoint_preselects_the_top_supported_targets(client, owner, analysis):
    _, project, headers = owner
    response = client.get(f"/api/projects/{project.id}/test-runs/candidates",
                          params={"impact_id": analysis.id}, headers=headers)
    assert response.status_code == 200, response.text
    candidates = response.json()["candidates"]
    assert [c["default_selected"] for c in candidates] == [True, True, False]


def test_request_queues_once_per_analysis(client, owner, analysis, dispatched):
    _, project, headers = owner
    first = client.post(f"/api/projects/{project.id}/test-runs",
                        json={"impact_id": analysis.id, "target_ids": [target_id_for("app/pricing.py::total")]},
                        headers=headers)
    assert first.status_code == 202, first.text
    body = first.json()
    assert body["status"] == "queued" and body["target_ids"] == [target_id_for("app/pricing.py::total")]
    assert body["base_sha"] == "b" * 40

    again = client.post(f"/api/projects/{project.id}/test-runs", json={"impact_id": analysis.id}, headers=headers)
    assert again.status_code == 200 and again.json()["reused"] is True
    assert dispatched == [body["id"]]

    listed = client.get(f"/api/projects/{project.id}/test-runs", params={"impact_id": analysis.id}, headers=headers)
    assert [r["id"] for r in listed.json()] == [body["id"]]
    detail = client.get(f"/api/projects/{project.id}/test-runs/{body['id']}", headers=headers)
    assert detail.status_code == 200 and detail.json()["result"] is None


def test_only_unsupported_targets_is_rejected(client, owner, analysis, dispatched):
    _, project, headers = owner
    response = client.post(f"/api/projects/{project.id}/test-runs",
                           json={"impact_id": analysis.id, "target_ids": [target_id_for("web/Button.tsx::Button")]},
                           headers=headers)
    assert response.status_code == 422 and dispatched == []


def test_unfinished_analysis_has_no_candidates(client, db_session, owner, analysis):
    _, project, headers = owner
    analysis.status = "running"
    db_session.commit()
    response = client.get(f"/api/projects/{project.id}/test-runs/candidates",
                          params={"impact_id": analysis.id}, headers=headers)
    assert response.status_code == 409


# ----------------------------------------------------------------------
# Lessons from the first real run (medify_backend)
# ----------------------------------------------------------------------


def test_network_blocked_by_the_sandbox_is_not_a_test_failure():
    import_time_download = (
        "httpcore2.ConnectError: [Errno -3] Temporary failure in name resolution\n"
        "The above exception was the direct cause of the following exception:"
    )
    assert classify_failure(import_time_download, target_names={"health"}, local_modules={"app"}) == ENV
    assert classify_failure("requests.exceptions.ConnectionError: Max retries exceeded with url: /v1",
                            target_names=set(), local_modules=set()) == ENV


def test_tests_that_mock_the_code_under_test_are_rejected():
    from ai_services.test_generation.generator import generate_test, mocks_target

    context = _context("h", "health")
    tautology = "from app import health\nfrom unittest.mock import patch\n\ndef test_h():\n    with patch('app.health') as m:\n        m.return_value = 1\n        assert health() == 1\n"
    honest = "from app import health\nfrom unittest.mock import patch\n\ndef test_h():\n    with patch('app.db.ping', return_value=True):\n        assert health() == {'status': 'healthy'}\n"
    assert mocks_target(tautology, context) and not mocks_target(honest, context)

    method = _context("m", "Cart.checkout")
    assert mocks_target("patch.object(Cart, 'checkout')", method)
    assert not mocks_target("patch('app.cart.Cart.save')", method)

    replies = iter([f"```python\n{tautology}```", f"```python\n{honest}```"])
    prompts = []
    result = generate_test(lambda s, p: prompts.append(p) or next(replies), context)
    assert result.error is None and "app.db.ping" in result.code
    assert "mocks `health` itself" in prompts[1] and "Never patch, mock or stub it" in prompts[0]


def test_network_failure_is_reported_not_run_and_skips_repair(tmp_path):
    head, base = tmp_path / "head", tmp_path / "base"
    head.mkdir(), base.mkdir()

    class OfflineRunner(FakeRunner):
        def run_tests(self, env, repo_root, tests):
            note = "The code tried to reach the network.\n\nConnectError: [Errno -3] Temporary failure in name resolution"
            return {t.test_id: FileRun(file_kind=ENV, file_message=note) for t in tests}

    calls = []
    result = TestGenerationPipeline(
        contexts=[_context("n", "root")], head_root=head, base_root=base,
        generate=lambda s, p: calls.append(p) or GOOD_TEST, runner=OfflineRunner({}),
    ).run()
    record = result["tests"][0]
    assert record["outcome"] == "not_run" and record["repaired"] is False
    assert record["problems"] == ["The code tried to reach the network."]
    assert len(calls) == 1  # generated once, never sent for repair


# ----------------------------------------------------------------------
# Tree-based snapshots
# ----------------------------------------------------------------------


def test_tree_snapshot_skips_large_files_and_caches_blobs(tmp_path):
    from app.services.github_tree_snapshot_service import GitHubTreeSnapshotService

    blob_requests = []
    tree = {"truncated": False, "tree": [
        {"path": "app.py", "type": "blob", "mode": "100644", "sha": "s1", "size": 20},
        {"path": "pkg/util.py", "type": "blob", "mode": "100644", "sha": "s2", "size": 10},
        {"path": "faiss_cache/faiss.index", "type": "blob", "mode": "100644", "sha": "big", "size": 25_000_000},
        {"path": "link", "type": "blob", "mode": "120000", "sha": "s3", "size": 5},
        {"path": "pkg", "type": "tree", "mode": "040000", "sha": "t1"},
    ]}

    def handler(request: httpx.Request):
        if "/git/trees/" in request.url.path:
            return httpx.Response(200, json=tree)
        sha = request.url.path.rsplit("/", 1)[-1]
        blob_requests.append(sha)
        return httpx.Response(200, content=f"content of {sha}".encode())

    service = GitHubTreeSnapshotService(cache_dir=tmp_path / "cache",
                                        client=httpx.Client(transport=httpx.MockTransport(handler)))
    root = service.download_snapshot("o", "r", "abc1234", "token")
    assert (root / "app.py").read_text() == "content of s1"
    assert (root / "pkg/util.py").read_text() == "content of s2"
    assert not (root / "faiss_cache").exists() and not (root / "link").exists()
    assert service.skipped == ["faiss_cache/faiss.index"]
    assert sorted(blob_requests) == ["s1", "s2"]

    again = service.download_snapshot("o", "r", "def5678", "token")  # same blobs: served from cache
    assert (again / "app.py").read_text() == "content of s1" and sorted(blob_requests) == ["s1", "s2"]
    service.cleanup_snapshot(root.parent.parent)
    assert not root.exists()


def test_tree_snapshot_falls_back_to_tarball_for_huge_repositories(tmp_path):
    from app.services.github_tree_snapshot_service import GitHubTreeSnapshotService

    class Tarball:
        def download_snapshot(self, *args):
            return tmp_path / "from-tarball"

    transport = httpx.MockTransport(lambda r: httpx.Response(200, json={"truncated": True, "tree": []}))
    service = GitHubTreeSnapshotService(cache_dir=tmp_path / "c", client=httpx.Client(transport=transport), fallback=Tarball())
    assert service.download_snapshot("o", "r", "abc", "t") == tmp_path / "from-tarball"
