"""The release scripts, run for real with a stand-in for ``gh``.

The stand-in is the first ``gh`` on ``PATH``. It writes down how it was called
and answers what the test wants, so nothing reaches GitHub.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

from conftest import REPO_ROOT

SCRIPTS = REPO_ROOT / "scripts"
COMMIT = "0123456789abcdef0123456789abcdef01234567"
NOT_FOUND = "gh: Not Found (HTTP 404)"

ONE = "## 2.0.1\n\n- One.\n\n### Fixed\n\n- See [the docs][docs].\n\n[docs]: https://example.com\n\n"
TEN = "## 2.0.10\n\n- Ten.\n\n"
ONE_NOTES = "- One.\n\n### Fixed\n\n- See [the docs][docs].\n\n[docs]: https://example.com\n"
OLD = "## 1.0.0\n\n- Old.\n"

FAKE_GH = """#!/bin/sh
printf '%s\\n' "$*" >>"$FAKE_DIR/calls"
case $1 in
api)
  [ -z "$FAKE_LOOKUP_ERROR" ] || { echo "$FAKE_LOOKUP_ERROR" >&2; exit 1; }
  echo '{}'
  ;;
release)
  while [ $# -gt 0 ]; do
    [ "$1" != --notes-file ] || cp "$2" "$FAKE_DIR/notes"
    shift
  done
  exit "$FAKE_CREATE_EXIT"
  ;;
esac
"""


def _section(tmp_path: Path, version: str, changelog: str) -> subprocess.CompletedProcess:
    path = tmp_path / "CHANGELOG.md"
    path.write_text(changelog)
    return subprocess.run(
        [SCRIPTS / "changelog-section.sh", version, path], capture_output=True, text=True
    )


@pytest.mark.parametrize("sections", [ONE + TEN, TEN + ONE])
def test_section_is_the_one_of_the_version(tmp_path, sections):
    changelog = "# Changelog\n\n## Unreleased\n\n- Next.\n\n" + sections + OLD
    assert _section(tmp_path, "2.0.1", changelog).stdout == ONE_NOTES
    assert _section(tmp_path, "2.0.10", changelog).stdout == "- Ten.\n"
    assert _section(tmp_path, "1.0.0", changelog).stdout == "- Old.\n"


def test_section_heading_may_carry_a_date(tmp_path):
    result = _section(tmp_path, "2.0.1", "## 2.0.1 - 2026-01-02\n\n- One.\n")
    assert (result.returncode, result.stdout) == (0, "- One.\n")


@pytest.mark.parametrize(
    ("version", "changelog", "message"),
    [
        ("2.0.1", TEN + OLD, "no section"),
        ("2.0.1", "## 2x0y1\n\n- Not a pattern.\n", "no section"),
        ("2.0.1", "", "no section"),
        ("2.0.1", "## 2.0.1\n\n \n" + OLD, "empty section"),
        ("2.0.1", OLD + "\n## 2.0.1\n", "empty section"),
    ],
)
def test_missing_or_empty_section_fails_without_output(tmp_path, version, changelog, message):
    result = _section(tmp_path, version, changelog)
    assert (result.returncode, result.stdout) == (1, "")
    assert message in result.stderr


@pytest.fixture
def release(tmp_path):
    """Run github-release.sh in a copy of the repository's layout.

    Returns the result, the calls to ``gh`` and the notes it was given.
    """
    repo = tmp_path / "repo"
    (repo / "scripts").mkdir(parents=True)
    for name in ("changelog-section.sh", "github-release.sh"):
        shutil.copy(SCRIPTS / name, repo / "scripts" / name)
    (repo / "CHANGELOG.md").write_text("# Changelog\n\n" + TEN + ONE + OLD)
    fake = tmp_path / "fake"
    fake.mkdir()
    (fake / "gh").write_text(FAKE_GH)
    (fake / "gh").chmod(0o755)

    def run(version: str = "2.0.1", lookup_error: str = "", create_exit: int = 0):
        env = {
            "PATH": f"{fake}{os.pathsep}{os.environ['PATH']}",
            "TMPDIR": str(tmp_path),
            "FAKE_DIR": str(fake),
            "FAKE_LOOKUP_ERROR": lookup_error,
            "FAKE_CREATE_EXIT": str(create_exit),
            "VERSION": version,
            "COMMIT": COMMIT,
            "GH_REPO": "someone/something",
            "GH_TOKEN": "invented",
        }
        result = subprocess.run(
            [repo / "scripts" / "github-release.sh"], env=env, capture_output=True, text=True
        )
        calls = fake / "calls"
        notes = fake / "notes"
        return (
            result,
            calls.read_text().splitlines() if calls.exists() else [],
            notes.read_text() if notes.exists() else None,
        )

    return run


LOOKUP = "api repos/someone/something/releases/tags/v2.0.1"


def test_existing_release_is_left_alone(release):
    result, calls, _ = release()
    assert result.returncode == 0
    assert calls == [LOOKUP]


def test_missing_release_is_made_at_the_commit_with_the_notes(release):
    result, calls, notes = release(lookup_error=NOT_FOUND)
    assert result.returncode == 0, result.stderr
    assert len(calls) == 2
    assert calls[0] == LOOKUP
    assert calls[1].startswith("release create v2.0.1 --title v2.0.1 --notes-file ")
    assert calls[1].endswith(f" --target {COMMIT}")
    assert notes == ONE_NOTES


@pytest.mark.parametrize(
    "error",
    [
        "gh: Bad credentials (HTTP 401)",
        "gh: Resource not accessible by integration (HTTP 403)",
        "gh: Server Error (HTTP 502)",
        "error connecting to api.github.com",
    ],
)
def test_any_other_lookup_error_fails_and_makes_nothing(release, error):
    result, calls, _ = release(lookup_error=error)
    assert result.returncode == 1
    assert error in result.stderr
    assert calls == [LOOKUP]


def test_version_without_a_section_makes_nothing(release):
    result, calls, _ = release(version="2.0.2", lookup_error=NOT_FOUND)
    assert result.returncode == 1
    assert "no section" in result.stderr
    assert calls == ["api repos/someone/something/releases/tags/v2.0.2"]


@pytest.mark.parametrize("version", ["", "null", "2.0.1/../x", "2.0.1 x", "$(id)"])
def test_bad_version_asks_nothing(release, version):
    result, calls, _ = release(version=version)
    assert result.returncode == 1
    assert calls == []


def test_failed_create_fails_the_script(release):
    result, _, _ = release(lookup_error=NOT_FOUND, create_exit=1)
    assert result.returncode == 1
