"""Run generated test files in the sandbox and read back per-test results.

Dependencies are installed once per (language, dependency manifest) into a
committed image, ``localhost/regforge-sandbox-<lang>:<hash>``, with network
access. Tests then run from that image with no network at all.
"""

from __future__ import annotations

import hashlib
import logging
import re
import shlex
import tomllib
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ai_services.test_generation.sandbox import PodmanClient, build_archive

logger = logging.getLogger(__name__)

PASSED, SKIPPED = "passed", "skipped"
ASSERTION, EXCEPTION, TIMEOUT = "assertion", "exception", "timeout"
ABSENT, ENV, MISSING = "absent", "env", "missing"
FAILURES = {ASSERTION, EXCEPTION, TIMEOUT}

PY_TOOLS = "pytest pytest-timeout pytest-asyncio"

NETWORK_FAILURE = re.compile(
    r"Temporary failure in name resolution|Name or service not known|Network is unreachable"
    r"|nodename nor servname|getaddrinfo (?:EAI_AGAIN|ENOTFOUND)|ENETUNREACH"
    r"|ConnectError: \[Errno|NewConnectionError|Max retries exceeded with url"
    r"|LocalEntryNotFoundError|offline mode is enabled",
    re.IGNORECASE,
)
NETWORK_NOTE = (
    "The code tried to reach the network (often while its module is being imported), "
    "and tests run without network access."
)


@dataclass
class Environment:
    language: str
    run_root: str
    image: str | None
    status: str  # ready | failed
    detail: str = ""
    has_node_modules: bool = False

    @property
    def key(self) -> str:
        return f"{self.language}:{self.run_root}"

    def to_dict(self) -> dict[str, Any]:
        return {
            "language": self.language, "run_root": self.run_root, "image": self.image,
            "status": self.status, "detail": self.detail,
        }


@dataclass
class CaseResult:
    name: str
    kind: str
    message: str = ""
    duration: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {"kind": self.kind, "message": self.message, "duration": round(self.duration, 3)}


@dataclass
class FileRun:
    """One test file run on one side (before or after the change)."""

    cases: list[CaseResult] = field(default_factory=list)
    file_kind: str | None = None  # set when the whole file failed (import, collection, timeout)
    file_message: str = ""
    log: str = ""


@dataclass
class TestFile:
    test_id: str
    path: str  # repository-relative
    code: str
    target_name: str


# ---------------------------------------------------------------------------
# Failure classification
# ---------------------------------------------------------------------------

def classify_failure(text: str, *, target_names: set[str], local_modules: set[str]) -> str:
    missing = re.search(r"No module named '([\w.]+)'", text)
    if missing:
        top = missing.group(1).split(".")[0]
        return ABSENT if top in local_modules else ENV
    if re.search(r"cannot import name '(\w+)'", text) or re.search(r"does not provide an export named '(\w+)'", text):
        name = re.search(r"(?:cannot import name|does not provide an export named) '(\w+)'", text).group(1)
        return ABSENT if name in target_names else EXCEPTION
    attribute = re.search(r"has no attribute '(\w+)'", text)
    if attribute and attribute.group(1) in target_names:
        return ABSENT
    if re.search(r"ERR_MODULE_NOT_FOUND|Cannot find (module|package)", text):
        package = re.search(r"Cannot find (?:module|package) '([^']+)'", text)
        if package and package.group(1).startswith("."):
            return ABSENT
        return ENV
    if re.search(r"ERR_UNKNOWN_FILE_EXTENSION|Cannot use import statement outside a module|ERR_REQUIRE_ESM", text):
        return ENV
    if NETWORK_FAILURE.search(text):
        # The sandbox has no network on purpose: code (often at import time)
        # tried to reach a server. Not a verdict on the change or the test.
        return ENV
    if re.search(r"Failed: Timeout|timed out|ERR_TEST_TIMEOUT|test timed out", text, re.IGNORECASE):
        return TIMEOUT
    if re.search(r"AssertionError|ERR_ASSERTION|^E\s+assert ", text, re.MULTILINE):
        return ASSERTION
    return EXCEPTION


def _first_lines(text: str, limit: int = 1200) -> str:
    text = (text or "").strip()
    return text if len(text) <= limit else text[:limit] + "…"


def parse_junit(xml_bytes: bytes, *, target_names: set[str], local_modules: set[str]) -> FileRun:
    run = FileRun()
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError:
        run.file_kind, run.file_message = EXCEPTION, "The test report could not be read."
        return run
    for case in root.iter("testcase"):
        name = case.get("name") or "test"
        duration = float(case.get("time") or 0.0)
        problem = next((child for child in case if child.tag in {"failure", "error"}), None)
        skipped = case.find("skipped")
        if problem is None and skipped is None:
            run.cases.append(CaseResult(name, PASSED, duration=duration))
            continue
        if problem is None:
            run.cases.append(CaseResult(name, SKIPPED, _first_lines(skipped.get("message") or ""), duration))
            continue
        text = f"{problem.get('message') or ''}\n{problem.text or ''}"
        kind = classify_failure(text, target_names=target_names, local_modules=local_modules)
        file_level = (
            problem.get("message") == "collection failure"
            or (not case.get("classname") and name.startswith(".regforge_tests"))
            or (problem.get("type") or "").lower() in {"testfilefailure"}
        )
        message = _first_lines(problem.text or problem.get("message") or "")
        if file_level:
            run.file_kind, run.file_message = kind, message
        else:
            run.cases.append(CaseResult(name, kind, message, duration))
    return run


# ---------------------------------------------------------------------------
# Runner
# ---------------------------------------------------------------------------

def _hash(*parts: str) -> str:
    digest = hashlib.sha256()
    for part in parts:
        digest.update(part.encode("utf-8"))
        digest.update(b"\0")
    return digest.hexdigest()[:16]


def _python_requirements(repo_root: Path, run_root: str) -> str:
    """Flattened, installable requirement lines for one Python run root."""
    lines: list[str] = []
    for directory in dict.fromkeys([run_root, ""]):
        base = repo_root / directory if directory else repo_root
        requirements = base / "requirements.txt"
        if requirements.is_file():
            for line in requirements.read_text(encoding="utf-8", errors="replace").splitlines():
                stripped = line.split(" #")[0].strip()
                if stripped and not stripped.startswith(("#", "-")):
                    lines.append(stripped)
        pyproject = base / "pyproject.toml"
        if pyproject.is_file():
            try:
                data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
            except (tomllib.TOMLDecodeError, OSError):
                data = {}
            lines.extend(data.get("project", {}).get("dependencies", []))
            poetry = data.get("tool", {}).get("poetry", {}).get("dependencies", {})
            lines.extend(name for name in poetry if name.lower() != "python")
        if lines:
            break
    return "\n".join(dict.fromkeys(lines))


PY_INSTALL = """\
set -u
export PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_NO_INPUT=1 PIP_PREFER_BINARY=1 PIP_ROOT_USER_ACTION=ignore
pip install --no-cache-dir {tools} || exit 3
REQ=/work/deps/requirements.txt
if grep -qiE '^(torch|sentence-transformers)' "$REQ"; then
  pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu || true
fi
if [ -s "$REQ" ]; then
  if ! pip install --no-cache-dir -r "$REQ"; then
    echo "REGFORGE: installing requirements one by one"
    while read -r req; do
      [ -n "$req" ] && { pip install --no-cache-dir "$req" || echo "REGFORGE-FAILED: $req"; }
    done < "$REQ"
  fi
fi
rm -rf /work/deps
"""

NODE_INSTALL = """\
set -u
cd /deps
if [ -f package-lock.json ]; then
  npm ci --ignore-scripts --no-audit --no-fund || npm install --ignore-scripts --no-audit --no-fund || exit 3
else
  npm install --ignore-scripts --no-audit --no-fund || exit 3
fi
"""


class SandboxRunner:
    """Prepares environments and runs test files through a PodmanClient."""

    def __init__(
        self,
        client: PodmanClient,
        *,
        python_image: str,
        node_image: str,
        test_timeout: int,
        install_timeout: int,
        memory_mb: int,
    ):
        self.client = client
        self.python_image = python_image
        self.node_image = node_image
        self.test_timeout = test_timeout
        self.install_timeout = install_timeout
        self.memory_mb = memory_mb

    # ---------------------------------------------------------- environments
    def prepare_environment(self, language: str, run_root: str, repo_root: Path) -> Environment:
        try:
            if language == "python":
                return self._python_environment(run_root, repo_root)
            return self._node_environment(language, run_root, repo_root)
        except Exception as exc:  # the run continues; these tests are reported as not run
            logger.exception("Preparing the %s sandbox for %r failed", language, run_root)
            return Environment(language, run_root, None, "failed", f"Preparing the sandbox failed: {exc}"[:400])

    def _install(self, *, base_image: str, repository: str, key: str, files: dict[str, str], script: str,
                 language: str, run_root: str, has_node_modules: bool = False) -> Environment:
        image = f"localhost/{repository}:{key}"
        if self.client.image_exists(image):
            return Environment(language, run_root, image, "ready", "Dependencies were already installed.", has_node_modules)
        self.client.ensure_image(base_image)
        archive, _ = build_archive(repo_root=None, files={**files, "work/install.sh": script}, owner=0)
        run = self.client.run(
            image=base_image, command=["sh", "/work/install.sh"], archive=archive,
            timeout=self.install_timeout, network=True, user="0:0", memory_mb=max(self.memory_mb, 2048),
            keep=True, labels={"io.regforge.sandbox.role": "install"},
        )
        try:
            failed = re.findall(r"REGFORGE-FAILED: (.+)", run.logs)
            if run.timed_out or run.exit_code not in (0, None):
                tail = "\n".join(run.logs.strip().splitlines()[-6:])
                reason = "timed out" if run.timed_out else f"exited with code {run.exit_code}"
                return Environment(language, run_root, None, "failed",
                                   f"Installing test dependencies {reason}. {tail}"[:600], has_node_modules)
            self.client.commit(run.container_id, f"localhost/{repository}", key)
        finally:
            if run.container_id:
                self.client.remove(run.container_id)
        detail = "Dependencies installed."
        if failed:
            detail = f"Installed, except: {', '.join(failed[:8])}" + (" …" if len(failed) > 8 else "")
        return Environment(language, run_root, image, "ready", detail, has_node_modules)

    def _python_environment(self, run_root: str, repo_root: Path) -> Environment:
        requirements = _python_requirements(repo_root, run_root)
        return self._install(
            base_image=self.python_image, repository="regforge-sandbox-py",
            key=_hash(self.python_image, PY_TOOLS, requirements),
            files={"work/deps/requirements.txt": requirements + "\n"},
            script=PY_INSTALL.replace("{tools}", PY_TOOLS), language="python", run_root=run_root,
        )

    def _node_environment(self, language: str, run_root: str, repo_root: Path) -> Environment:
        base = repo_root / run_root if run_root else repo_root
        package = base / "package.json"
        if not package.is_file():
            self.client.ensure_image(self.node_image)
            return Environment(language, run_root, self.node_image, "ready", "No package.json: built-in modules only.")
        files = {"deps/package.json": package.read_text(encoding="utf-8", errors="replace")}
        lock = base / "package-lock.json"
        if lock.is_file():
            files["deps/package-lock.json"] = lock.read_text(encoding="utf-8", errors="replace")
        return self._install(
            base_image=self.node_image, repository="regforge-sandbox-node",
            key=_hash(self.node_image, *[files[k] for k in sorted(files)]),
            files=files, script=NODE_INSTALL, language=language, run_root=run_root, has_node_modules=True,
        )

    # ------------------------------------------------------------------ runs
    def _script(self, env: Environment, tests: list[TestFile]) -> str:
        root = f"/work/repo/{env.run_root}" if env.run_root else "/work/repo"
        lines = ["#!/bin/sh", "set -u", f"cd {shlex.quote(root)} || exit 0",
                 "export HOME=/tmp PYTHONDONTWRITEBYTECODE=1 NODE_ENV=test CI=1 NO_COLOR=1",
                 # No network in the sandbox: make model hubs fail fast instead of retrying.
                 "export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_DATASETS_OFFLINE=1"]
        if env.has_node_modules:
            lines.append("[ -e node_modules ] || ln -s /deps/node_modules node_modules 2>/dev/null")
        limit = self.test_timeout
        for test in tests:
            relative = test.path[len(env.run_root) + 1:] if env.run_root else test.path
            out = f"/out/{test.test_id}"
            if env.language == "python":
                command = (
                    f"PYTHONPATH={shlex.quote(root)} timeout -k 5 {limit} python -m pytest -c /dev/null "
                    f"--rootdir={shlex.quote(root)} --noconftest -p no:cacheprovider -q "
                    f"-o junit_family=xunit2 -o asyncio_mode=auto --timeout=30 "
                    f"--junitxml={out}.xml {shlex.quote(relative)}"
                )
            else:
                strip = "--experimental-strip-types " if env.language == "typescript" else ""
                command = (
                    f"timeout -k 5 {limit} node --no-warnings {strip}--test --test-timeout=30000 "
                    f"--test-reporter=junit --test-reporter-destination={out}.xml "
                    f"--test-reporter=spec --test-reporter-destination=stdout {shlex.quote(relative)}"
                )
            lines.append(f"{command} > {out}.log 2>&1; echo $? > {out}.exit")
        return "\n".join(lines) + "\n"

    def run_tests(self, env: Environment, repo_root: Path, tests: list[TestFile]) -> dict[str, FileRun]:
        """Run ``tests`` against one snapshot; one result per test id."""
        if env.status != "ready" or not tests:
            return {}
        local_modules = self._local_modules(repo_root, env.run_root)
        files = {f"work/repo/{t.path}": t.code for t in tests}
        files["work/run.sh"] = self._script(env, tests)
        archive, _ = build_archive(repo_root=repo_root, files=files)
        run = self.client.run(
            image=env.image, command=["sh", "/work/run.sh"], archive=archive,
            timeout=self.test_timeout * len(tests) + 30, memory_mb=self.memory_mb,
            labels={"io.regforge.sandbox.role": "test"},
        )
        results: dict[str, FileRun] = {}
        for test in tests:
            names = {test.target_name, test.target_name.split(".")[0]}
            log = (run.outputs.get(f"{test.test_id}.log") or b"").decode("utf-8", errors="replace")
            exit_raw = (run.outputs.get(f"{test.test_id}.exit") or b"").decode().strip()
            xml = run.outputs.get(f"{test.test_id}.xml")
            if xml:
                file_run = parse_junit(xml, target_names=names, local_modules=local_modules)
            else:
                file_run = FileRun()
            if not file_run.cases and file_run.file_kind is None:
                if run.timed_out or exit_raw in {"124", "137"}:
                    file_run.file_kind, file_run.file_message = TIMEOUT, "The test file did not finish in time."
                elif not exit_raw:
                    file_run.file_kind, file_run.file_message = MISSING, "The test file was not run."
                else:
                    file_run.file_kind = classify_failure(log, target_names=names, local_modules=local_modules)
                    file_run.file_message = _first_lines(log[-1500:])
            elif file_run.file_kind is not None and not file_run.file_message:
                file_run.file_message = _first_lines(log[-1500:])
            # Node reports a file that fails to load as a test named after the file.
            file_name = test.path.rsplit("/", 1)[-1]
            file_cases = [c for c in file_run.cases if file_name in c.name]
            if file_cases:
                file_run.cases = [c for c in file_run.cases if file_name not in c.name]
                failed = next((c for c in file_cases if c.kind != PASSED), None)
                if failed and file_run.file_kind is None:
                    file_run.file_kind, file_run.file_message = failed.kind, failed.message
            if file_run.file_kind == EXCEPTION:
                # The report's message can be terse; the log often names the cause.
                file_run.file_kind = classify_failure(
                    f"{file_run.file_message}\n{log}", target_names=names, local_modules=local_modules
                )
            if file_run.file_kind == ENV and NETWORK_FAILURE.search(f"{file_run.file_message}\n{log}"):
                file_run.file_message = f"{NETWORK_NOTE}\n\n{file_run.file_message}"
            file_run.log = log[-4000:]
            results[test.test_id] = file_run
        return results

    @staticmethod
    def _local_modules(repo_root: Path, run_root: str) -> set[str]:
        base = repo_root / run_root if run_root else repo_root
        try:
            return {p.stem if p.is_file() else p.name for p in base.iterdir()}
        except OSError:
            return set()
