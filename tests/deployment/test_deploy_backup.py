"""Synthetic private snapshots only; no live services, networks or hardware."""
import hashlib
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from tools import deploy, deploy_backup as backup

REV = "a" * 40
USER = "operator"


@pytest.fixture
def fixture(tmp_path, monkeypatch):
    root = tmp_path / "app"
    root.mkdir()
    (root / ".env").write_text("API_KEY=synthetic-private-value\n")
    (root / "persona.ini").write_text("[persona]\nname=test\n")
    (root / "news_sources.json").write_text('{"version":1,"sources":[]}\n')
    (root / "profiles").mkdir()
    (root / "profiles/profile.json").write_text('{"name":"synthetic"}')
    (root / "profiles/empty").mkdir()
    (root / "state/software").mkdir(parents=True)
    (root / "state/software/selection.json").write_text("old-absolute-path")
    (root / "state/last_song.json").write_text('{"song":"test"}')
    (root / "state/unknown.json").write_text("needs-classification")
    (root / "venv").mkdir()
    (root / "venv/old").write_text("old-runtime")
    private = tmp_path / "snapshots"
    private.mkdir(mode=0o700)
    uid = os.getuid()
    if uid == 0:
        # Disposable root-runner fixtures exercise file handling; production
        # root rejection is checked separately without this test override.
        monkeypatch.setattr(backup, "check_identity", lambda root, *args: Path(root))
    return root, private, uid


def create(fixture):
    root, private, uid = fixture
    target = private / "backup-001"
    manifest = backup.create(root, target, USER, REV, uid)
    return target, manifest


def test_roundtrip_and_private_modes(fixture):
    root, private, uid = fixture
    target, manifest = create(fixture)
    stage = private / "stage-001"
    assert backup.verify(root, target, USER, REV, uid) == manifest
    assert backup.stage(root, target, stage, USER, REV, uid) == manifest
    assert (stage / ".env").read_bytes() == (root / ".env").read_bytes()
    assert (stage / "profiles/empty").is_dir()
    assert (stage / "state/last_song.json").is_file()
    assert (stage / "news_sources.json").read_bytes() == (root / "news_sources.json").read_bytes()
    for path in ("state/software", "state/unknown.json", "venv"):
        assert not (stage / path).exists()
    for base in (target, stage):
        for item in [base, *base.rglob("*")]:
            assert item.stat().st_mode & 0o777 == (0o700 if item.is_dir() else 0o600)
    assert "synthetic-private-value" not in json.dumps(backup.summary(manifest))
    assert (root / "venv/old").read_text() == "old-runtime"


def test_no_overwrite(fixture):
    root, private, uid = fixture
    target, manifest = create(fixture)
    with pytest.raises(FileExistsError):
        backup.create(root, target, USER, REV, uid)
    assert backup.verify(root, target, USER, REV, uid) == manifest
    dest = private / "existing"
    dest.mkdir()
    (dest / "keep").write_text("untouched")
    with pytest.raises(FileExistsError):
        backup.stage(root, target, dest, USER, REV, uid)
    assert (dest / "keep").read_text() == "untouched"


@pytest.mark.parametrize("mutation", ["content", "mode", "extra", "symlink", "hardlink",
                                     "marker", "manifest", "traversal"])
def test_corrupt_backup_rejected_before_staging(fixture, mutation):
    root, private, uid = fixture
    target, manifest = create(fixture)
    item = target / "data/.env"
    if mutation == "content":
        item.write_text("modified")
    elif mutation == "mode":
        item.chmod(0o644)
    elif mutation == "extra":
        (target / "data/extra").write_text("extra")
    elif mutation == "symlink":
        item.unlink()
        item.symlink_to(root / ".env")
    elif mutation == "hardlink":
        item.unlink()
        os.link(root / ".env", item)
    elif mutation == "marker":
        (target / ".complete").write_text("corrupt")
    elif mutation == "manifest":
        (target / "manifest.json").write_text("{}")
    else:
        manifest["records"]["../../escape"] = {"type": "file", "size": 0}
        raw = json.dumps(manifest).encode()
        (target / "manifest.json").write_bytes(raw)
        (target / ".complete").write_text(hashlib.sha256(raw).hexdigest() + "\n")
    dest = private / "never-created"
    with pytest.raises((ValueError, OSError)):
        backup.stage(root, target, dest, USER, REV, uid)
    assert not dest.exists()


@pytest.mark.parametrize("kind", ["symlink", "hardlink", "fifo", "news-directory"])
def test_source_special_file_rejected(fixture, kind):
    root, private, uid = fixture
    source = root / "profiles/bad"
    if kind == "news-directory":
        (root / "news_sources.json").unlink()
        (root / "news_sources.json").mkdir()
    elif kind == "symlink":
        source.symlink_to(root / ".env")
    elif kind == "hardlink":
        os.link(root / ".env", source)
    else:
        os.mkfifo(source)
    target = private / "invalid"
    with pytest.raises((ValueError, OSError)):
        backup.create(root, target, USER, REV, uid)
    assert not (target / ".complete").exists()


def test_reject_internal_or_nonprivate_destination(fixture):
    root, private, uid = fixture
    with pytest.raises(ValueError):
        backup.create(root, root / "inside", USER, REV, uid)
    private.chmod(0o755)
    with pytest.raises(ValueError):
        backup.create(root, private / "not-private", USER, REV, uid)


def test_reject_git_destination(fixture):
    root, private, uid = fixture
    (private / ".git").mkdir()
    with pytest.raises(ValueError):
        backup.create(root, private / "inside-git", USER, REV, uid)


def test_cli_blocks_active_service(fixture, monkeypatch, capsys):
    root, private, uid = fixture
    monkeypatch.setattr(deploy.os, "getuid", lambda: 1000)
    monkeypatch.setattr(deploy.pwd, "getpwnam", lambda _: SimpleNamespace(pw_uid=1000))
    def query(args, **kwargs):
        if args[:2] == ["git", "rev-parse"]:
            return str(root) if args[-1] == "--show-toplevel" else REV
        if args[:2] == ["git", "remote"]:
            return deploy.FORK
        if args[-2] == "LoadState":
            return "loaded"
        return "active"
    monkeypatch.setattr(deploy, "query", query)
    dest = private / "blocked"
    assert deploy.main(["backup", "--root", str(root), "--user", USER, "--revision", REV,
                        "--backup", str(dest), "--confirm-quiescent"]) == 1
    assert not dest.exists()
    assert "synthetic-private-value" not in capsys.readouterr().err


def test_root_rejected(monkeypatch, tmp_path):
    monkeypatch.setattr(backup.os, "getuid", lambda: 0)
    with pytest.raises(ValueError):
        backup.check_identity(tmp_path, USER, REV, 0)
