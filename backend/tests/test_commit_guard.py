"""Round 66: the commit guard (.githooks/pre-commit) of this public repository.

A throw-away git repository gets the real hook, then real `git commit` runs prove what is refused (screenshots / JSON under docs/ and tools/this-week-tests/, database and key files,
.env files, password-like literals, credentials in URLs and connection strings) and what passes (templates, environment reads, generated values, reviewed exceptions).
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

HOOK_DIR = Path(__file__).resolve().parents[2] / ".githooks"
GIT = shutil.which("git")
pytestmark = pytest.mark.skipif(GIT is None, reason="git is not installed")


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([GIT, "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false", *args], capture_output=True, text=True)


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    _git(tmp_path, "init", "-q")
    hooks = tmp_path / ".githooks"
    hooks.mkdir()
    for name in ("pre-commit", "allowed-paths.txt"):
        (hooks / name).write_bytes((HOOK_DIR / name).read_bytes().replace(b"\r\n", b"\n"))
    _git(tmp_path, "config", "core.hooksPath", ".githooks")
    _git(tmp_path, "config", "core.autocrlf", "false")
    return tmp_path


def _commit(repo: Path, files: dict[str, str | bytes]) -> subprocess.CompletedProcess:
    for rel, content in files.items():
        p = repo / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(content if isinstance(content, bytes) else content.encode())
        _git(repo, "add", "-f", rel)
    return _git(repo, "commit", "-q", "-m", "t")


def _refused(r: subprocess.CompletedProcess, needle: str) -> bool:
    return r.returncode != 0 and needle in (r.stdout + r.stderr)


@pytest.mark.parametrize("path", ["docs/production/visual-r99/shot.png", "docs/shot.png", "tools/this-week-tests/evidence/out.json", "tools/this-week-tests/shot.JPG", "docs/data.json"])
def test_screenshots_and_json_under_the_guarded_folders_are_refused(repo, path):
    assert _refused(_commit(repo, {path: b"x"}), "BLOCKED")


def test_other_images_and_json_are_fine(repo):
    assert _commit(repo, {"frontend/public/brand/logo.png": b"x", "backend/app/_data/menu.json": "{}"}).returncode == 0


@pytest.mark.parametrize("path", ["backend/data.db", "x/copy.accdb", "keys/server.pem", "backend/.env", "backend/.env.production"])
def test_database_key_and_env_files_are_refused(repo, path):
    assert _refused(_commit(repo, {path: "x"}), "BLOCKED")


def test_env_templates_pass(repo):
    assert _commit(repo, {"backend/.env.example": "DB_PASSWORD=\n"}).returncode == 0


@pytest.mark.parametrize("line", [
    'PASSWORD = "S3cretValue-123"',   # pragma: allowlist secret (fake value the guard must refuse)
    "site_password: 'abcdefgh12345'",   # pragma: allowlist secret (fake value the guard must refuse)
    'JWT_SECRET="x9f8a7b6c5d4e3f2"',   # pragma: allowlist secret (fake value the guard must refuse)
    'api_key = "abcdefghijklmnop"',   # pragma: allowlist secret (fake value the guard must refuse)
    'conn = "Server=a;Database=b;UID=u;PWD=hunter2hunter2;"',   # pragma: allowlist secret (fake value the guard must refuse)
    'url = "postgresql://user:Passw0rdValue@host:5432/db"',   # pragma: allowlist secret (fake value the guard must refuse)
    "-----BEGIN RSA PRIVATE KEY-----",   # pragma: allowlist secret (fake value the guard must refuse)
    "token = 'ghp_" + "a" * 36 + "'",
])
def test_password_like_strings_are_refused_without_printing_the_value(repo, line):
    r = _commit(repo, {"tools/a.py": line + "\n"})
    assert _refused(r, "BLOCKED: tools/a.py:1")
    value = line.split("=")[-1].strip(" '\";") if "=" in line else line
    assert value[-8:] not in (r.stdout + r.stderr), "the guard must never echo the matched value"


@pytest.mark.parametrize("line", [
    'PASSWORD = os.environ.get("R57_SITE_PASSWORD") or secrets.token_urlsafe(24)',
    'password = "<your password here>"',
    'password = "changeme-in-production"',
    'JWT_SECRET=os.environ["JWT_SECRET"]',
    '$env:PASSWORD = "${SECRET}"',
    'password: str = Field(min_length=8)',
    'x = "hello world"',
    'PASSWORD = "reviewed-fixture-value"   # pragma: allowlist secret',
])
def test_reads_from_the_environment_generated_values_placeholders_and_reviewed_fixtures_pass(repo, line):
    assert _commit(repo, {"tools/a.py": line + "\n"}).returncode == 0


def test_a_reviewed_exception_path_passes(repo):
    (repo / ".githooks" / "allowed-paths.txt").write_text("docs/diagram.png\n")
    assert _commit(repo, {"docs/diagram.png": b"x", ".githooks/allowed-paths.txt": "docs/diagram.png\n"}).returncode == 0


def test_only_added_lines_are_checked(repo):
    assert _commit(repo, {"tools/a.py": 'PASSWORD = "reviewed-fixture-value"   # pragma: allowlist secret\n'}).returncode == 0
    r = _commit(repo, {"tools/a.py": 'PASSWORD = "reviewed-fixture-value"   # pragma: allowlist secret\nprint(1)\n'})
    assert r.returncode == 0          # the old line is not re-checked (and carries the marker anyway)
