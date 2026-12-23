"""scripts/release/release.sh and check.sh in a temporary repo; release.sh gets stand-ins for check.sh and the gate."""

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[1] / "scripts" / "release" / "release.sh"
CHECK = SCRIPT.with_name("check.sh")


def git(repo: Path, *args: str) -> str:
    identity = ["-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "core.hooksPath=/dev/null"]
    done = subprocess.run(  # noqa: S603 - fixed git argv, no shell
        ["git", "-C", str(repo), *identity, *args],  # noqa: S607 - git from PATH
        check=True,
        capture_output=True,
        text=True,
    )
    return done.stdout.strip()


def commit(repo: Path, path: str) -> None:
    file = repo / path
    file.parent.mkdir(parents=True, exist_ok=True)
    _ = file.write_text(f"{path}\n")
    _ = git(repo, "add", "-A")
    _ = git(repo, "commit", "-q", "-m", path)


def release(repo: Path, version: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 - the script under test, no shell
        ["scripts/release/release.sh", version],  # noqa: S607 - relative to the temporary repo
        cwd=repo,
        check=False,
        capture_output=True,
        text=True,
    )


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    # `git tag -a` needs an identity, and the developer's own git config must not matter.
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    monkeypatch.setenv("GIT_COMMITTER_NAME", "t")
    monkeypatch.setenv("GIT_COMMITTER_EMAIL", "t@example.com")
    _ = git(tmp_path, "init", "-q", "-b", "main")
    for name in ("scripts/release/check.sh", "scripts/quality/gate.sh"):
        stub = tmp_path / name
        stub.parent.mkdir(parents=True, exist_ok=True)
        _ = stub.write_text("#!/usr/bin/env bash\n")
        _ = stub.chmod(0o755)
    _ = shutil.copy(SCRIPT, tmp_path / "scripts" / "release" / "release.sh")
    commit(tmp_path, "docs/changelog/README.md")
    return tmp_path


def test_changelog_directory_needs_an_entry(repo: Path) -> None:
    refused = release(repo, "0.1.0")
    assert refused.returncode == 1
    assert "docs/changelog/" in refused.stderr

    commit(repo, "docs/changelog/2026-01-01-first.md")
    assert release(repo, "0.1.0").returncode == 0
    assert git(repo, "tag", "--list") == "v0.1.0"


def test_changelog_entry_must_be_newer_than_the_last_tag(repo: Path) -> None:
    commit(repo, "docs/changelog/2026-01-01-first.md")
    assert release(repo, "0.1.0").returncode == 0

    commit(repo, "code.txt")
    refused = release(repo, "0.2.0")
    assert refused.returncode == 1
    assert "since v0.1.0" in refused.stderr

    commit(repo, "docs/changelog/2026-02-01-second.md")
    assert release(repo, "0.2.0").returncode == 0


def test_changelog_file_wins_and_needs_the_version_section(repo: Path) -> None:
    commit(repo, "docs/changelog/2026-01-01-first.md")
    commit(repo, "CHANGELOG.md")
    refused = release(repo, "0.1.0")
    assert refused.returncode == 1
    assert "## [0.1.0]" in refused.stderr


@dataclass
class CheckRepo:
    """A repo with the real check.sh, and a PATH that holds only its tools (so a developer's `hq` is not found)."""

    root: Path
    tools: Path

    def fake_hq(self, body: str) -> None:
        hq = self.tools / "hq"
        _ = hq.write_text(f"#!/usr/bin/env bash\n{body}\n")
        _ = hq.chmod(0o755)

    def add(self, path: str, text: str) -> None:
        file = self.root / path
        _ = file.write_text(text)
        _ = git(self.root, "add", "-A")
        _ = git(self.root, "commit", "-q", "-m", path)

    def check(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(  # noqa: S603 - the script under test, no shell
            ["scripts/release/check.sh", *args],  # noqa: S607 - relative to the temporary repo
            cwd=self.root,
            env={"PATH": str(self.tools), "GIT_CONFIG_GLOBAL": "/dev/null"},
            check=False,
            capture_output=True,
            text=True,
        )


@pytest.fixture
def check_repo(tmp_path: Path) -> CheckRepo:
    root, tools = tmp_path / "repo", tmp_path / "bin"
    tools.mkdir()
    for name in ("bash", "git", "head", "sed"):
        found = shutil.which(name)
        assert found
        (tools / name).symlink_to(found)
    script = root / "scripts" / "release" / "check.sh"
    script.parent.mkdir(parents=True)
    _ = shutil.copy(CHECK, script)
    _ = git(root, "init", "-q", "-b", "main")
    made = CheckRepo(root, tools)
    made.add("Cargo.toml", '[package]\nversion = "1.0.0"\n')
    return made


def test_check_takes_the_version_from_hq(check_repo: CheckRepo) -> None:
    check_repo.add("versions.yaml", "format: versions/0\n")
    check_repo.fake_hq('[[ "$*" == "repos-versions release ${PWD} --ref HEAD" ]] || exit 9\necho 2.0.0')
    done = check_repo.check()
    assert done.returncode == 0, done.stderr
    assert done.stdout == "release-check: ok, v2.0.0 matches versions.yaml\n"

    refused = check_repo.check("v1.0.0")
    assert refused.returncode == 1
    assert "does not equal v2.0.0 from versions.yaml" in refused.stderr


def test_check_fails_with_the_error_of_hq(check_repo: CheckRepo) -> None:
    check_repo.add("versions.yaml", "format: versions/0\n")
    check_repo.fake_hq("echo 'declares no part with id release' >&2\nexit 1")
    refused = check_repo.check()
    assert refused.returncode == 1
    assert "declares no part with id release" in refused.stderr
    assert "from versions.yaml at HEAD" in refused.stderr


def test_check_without_hq_reads_the_manifest_and_says_so(check_repo: CheckRepo) -> None:
    check_repo.add("versions.yaml", "format: versions/0\n")
    done = check_repo.check()
    assert done.returncode == 0, done.stderr
    assert done.stdout == "release-check: ok, v1.0.0 matches Cargo.toml\n"
    assert done.stderr == "release-check: note: no hq command, read Cargo.toml instead of versions.yaml\n"


def test_check_without_versions_yaml_does_not_ask_hq(check_repo: CheckRepo) -> None:
    check_repo.fake_hq("exit 9")
    done = check_repo.check()
    assert done.returncode == 0, done.stderr
    assert done.stdout == "release-check: ok, v1.0.0 matches Cargo.toml\n"
    assert not done.stderr


@pytest.mark.parametrize(
    ("cargo", "source"),
    [('[package]\nversion = "1.0.0"\n', "Cargo.toml"), ("[workspace]\n", "web/package.json")],
)
def test_check_prefers_a_cargo_version_over_the_web_one(check_repo: CheckRepo, cargo: str, source: str) -> None:
    (check_repo.root / "web").mkdir()
    check_repo.add("web/package.json", '{\n  "version": "1.0.0",\n}\n')
    _ = (check_repo.root / "Cargo.toml").write_text(cargo + "# changed\n")
    check_repo.add("notes.txt", "")
    done = check_repo.check()
    assert done.returncode == 0, done.stderr
    assert done.stdout == f"release-check: ok, v1.0.0 matches {source}\n"


def test_check_manifest_argument_wins_over_versions_yaml(check_repo: CheckRepo) -> None:
    check_repo.add("versions.yaml", "format: versions/0\n")
    check_repo.fake_hq("exit 9")
    done = check_repo.check("v1.0.0", "Cargo.toml")
    assert done.returncode == 0, done.stderr
    assert done.stdout == "release-check: ok, v1.0.0 matches Cargo.toml\n"
    assert not done.stderr


def test_check_reads_the_only_package_when_the_example_was_renamed(tmp_path: Path) -> None:
    _ = git(tmp_path, "init", "-q", "-b", "main")
    manifest = tmp_path / "packages" / "renamed" / "pyproject.toml"
    manifest.parent.mkdir(parents=True)
    _ = manifest.write_text('version = "1.2.3"\n', encoding="utf-8")
    _ = git(tmp_path, "add", "-A")
    _ = git(tmp_path, "commit", "-q", "-m", "package")

    done = subprocess.run([str(CHECK), "v9.9.9"], cwd=tmp_path, check=False, capture_output=True, text=True)  # noqa: S603 - the script under test

    assert "does not equal v1.2.3 from packages/renamed/pyproject.toml" in done.stderr
