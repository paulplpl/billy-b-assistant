"""DEP-04.5a contract tests: disposable filesystem, real backup verifier."""
import json
import os
from pathlib import Path

import pytest

from tools import deploy_import as imp, deploy_backup as backup, deploy_activate as act

OLD, NEW, USER = "a" * 40, "b" * 40, "operator"


@pytest.fixture
def snapshot(tmp_path, monkeypatch):
    root = tmp_path / "app"
    root.mkdir()
    (root / ".env").write_text("WIFI_ONBOARDING_MODE='unified'\nBLUETOOTH_AUTO_SWITCH='false'\n")
    (root / ".env").chmod(0o600)
    for name, value in {
        "profiles/test.json": "{}",
        "state/last_song.json": '{"song":"example"}',
        "news_sources.json": '{"version":1,"sources":[]}',
        "state/software/selection.json": "{}",
        "private/extension/__init__.py": "pass",
        "wakewords/hey-billy.ppn": "tracked default",
    }.items():
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(value)
    vault = tmp_path / "vault"
    vault.mkdir(mode=0o700)
    snap = vault / "backup"
    if os.getuid() == 0:
        monkeypatch.setattr(backup, "check_identity", lambda root, *args: Path(root))
    backup.create(root, snap, USER, OLD, os.getuid())
    root.rename(tmp_path / "retained-original")
    root.mkdir()
    monkeypatch.setattr(imp.deploy_host, "absent_units", lambda *a: None)
    def query(args, **kw):
        if args[:2] == ["git", "check-ignore"]:
            return None if args[-1] == "wakewords/hey-billy.ppn" else ""
        if args[:2] == ["git", "ls-files"]:
            return args[-1] if args[-1] == "wakewords/hey-billy.ppn" else None
        raise AssertionError(args)
    return root, snap, query


def seed(snapshot):
    root, snap, query = snapshot
    return imp.seed_config(root, snap, USER, OLD, query)


def prepared(snapshot, monkeypatch):
    root, snap, query = snapshot
    seed(snapshot)
    (root / "state/deployment").mkdir(parents=True)
    (root / "wakewords").mkdir()
    (root / "wakewords/hey-billy.ppn").write_text("tracked default")
    monkeypatch.setattr(act, "validate_prepared", lambda *a: imp.prep.private_config(root))
    monkeypatch.setattr(imp.prep, "service_contract", lambda *a: None)
    return root, snap, query


def apply(snapshot):
    root, snap, query = snapshot
    return imp.import_data(root, snap, USER, NEW, OLD, {}, query)


def test_seed_is_exclusive_and_idempotent(snapshot):
    root, snap, query = snapshot
    assert seed(snapshot)["phase"] == "config-seeded"
    assert seed(snapshot)["phase"] == "config-seeded"
    assert (root / ".env").read_bytes() == (snap / "data/.env").read_bytes()
    assert not (root / "state").exists()
    assert not (root / "private").exists()
    assert (root / ".env").stat().st_mode & 0o777 == 0o600
    (root / ".env").write_text("different")
    with pytest.raises(ValueError):
        seed(snapshot)
    assert (root / ".env").read_text() == "different"


def test_import_after_prepare_and_repeat(snapshot, monkeypatch):
    root, snap, query = prepared(snapshot, monkeypatch)
    result = apply(snapshot)
    assert result["phase"] == "imported"
    assert result["private_extension_files_retained_in_backup"] == 1
    assert (root / "state/last_song.json").read_bytes() == (snap / "data/state/last_song.json").read_bytes()
    assert not (root / "state/software/selection.json").exists()
    assert (root / "news_sources.json").read_bytes() == (snap / "data/news_sources.json").read_bytes()
    assert (root / "news_sources.json").stat().st_mode & 0o777 == 0o600
    assert not (root / "private").exists()
    assert (root / "profiles/test.json").stat().st_mode & 0o777 == 0o600
    assert apply(snapshot) == result


def test_conflicting_default_blocks_all_payload(snapshot, monkeypatch):
    root, snap, query = prepared(snapshot, monkeypatch)
    (root / "wakewords/hey-billy.ppn").write_text("new reviewed default")
    with pytest.raises(ValueError):
        apply(snapshot)
    assert not (root / "profiles").exists()
    assert json.loads((root / imp.RECEIPT).read_text())["phase"] == "interrupted"


def test_interrupted_import_can_resume_same_snapshot(snapshot, monkeypatch):
    root, snap, query = prepared(snapshot, monkeypatch)
    original = backup.read_regular
    def failing(path, uid, **kw):
        if kw.get("target") == root / "state/last_song.json":
            raise OSError("synthetic failure")
        return original(path, uid, **kw)
    with monkeypatch.context() as m:
        m.setattr(backup, "read_regular", failing)
        with pytest.raises(OSError):
            apply(snapshot)
    assert (root / "profiles/test.json").exists()
    assert json.loads((root / imp.RECEIPT).read_text())["phase"] == "interrupted"
    assert apply(snapshot)["phase"] == "imported"


def test_seed_rejects_tampered_backup(snapshot):
    root, snap, query = snapshot
    (snap / "data/.env").write_text("changed")
    with pytest.raises(ValueError):
        seed(snapshot)
    assert not (root / ".env").exists()


def test_import_rejects_nonignored_new_file(snapshot, monkeypatch):
    root, snap, query = prepared(snapshot, monkeypatch)
    def deny(args, **kw):
        return None if args[-1] == "profiles/test.json" else query(args, **kw)
    with pytest.raises(ValueError):
        imp.import_data(root, snap, USER, NEW, OLD, {}, deny)
    assert not (root / "profiles").exists()


def test_activation_blocks_interrupted_import(snapshot, monkeypatch):
    root, snap, query = prepared(snapshot, monkeypatch)
    (root / imp.RECEIPT).write_text('{"phase":"interrupted"}')
    (root / imp.RECEIPT).chmod(0o600)
    with pytest.raises(ValueError, match="Data import requires reconciliation"):
        act.activate(root, USER, NEW, {}, query,
                     run=lambda *a: pytest.fail("unexpected service mutation"))


def test_conflicting_news_registry_blocks_import_without_overwrite(snapshot, monkeypatch):
    root, snap, query = prepared(snapshot, monkeypatch)
    target = root / "news_sources.json"
    target.write_text('{"version":1,"sources":[{"id":"existing"}]}')
    target.chmod(0o600)
    original = target.read_bytes()
    with pytest.raises(ValueError):
        apply(snapshot)
    assert target.read_bytes() == original
    assert not (root / "profiles").exists()
