"""DEP-04.1 tests: no actual host commands or hardware."""
from pathlib import Path
from types import SimpleNamespace
import json

import pytest

from tools import deploy

REV = "a" * 40


@pytest.mark.parametrize("root,user,rev", [
    ("/", "pi", REV), ("relative/path", "pi", REV),
    ("/home/pi/a b", "pi", REV), ("/home/pi/billy", "root", REV),
    ("/home/pi/billy", "pi;echo", REV), ("/home/pi/billy", "pi", "a123"),
])
def test_bad_identity(root, user, rev):
    with pytest.raises(ValueError):
        deploy.safe_identity(root, user, rev)


def test_metadata_does_not_follow_links(tmp_path):
    secret = tmp_path / "private"
    secret.write_text("synthetic-private-value")
    link = tmp_path / "link"
    link.symlink_to(secret)
    assert deploy.metadata(link)["state"] == "symlink"
    assert "synthetic-private-value" not in json.dumps(deploy.metadata(secret))
    assert deploy.metadata(tmp_path / "missing") == {"state": "absent"}


def templates(root):
    directory = root / "setup/system"
    directory.mkdir(parents=True)
    source = Path(deploy.__file__).resolve().parents[1] / "setup/system"
    for unit in deploy.UNITS:
        (directory / unit).write_text((source / unit).read_text())


def test_render_native_units(tmp_path):
    templates(tmp_path)
    result = deploy.render_units(tmp_path, "operator", REV)
    assert set(result) == set(deploy.UNITS)
    for name in ("billy.service", "billy-webconfig.service"):
        assert "User=operator\n" in result[name]
        assert str(tmp_path / "venv/bin/python") in result[name]
        assert "/home/pi/billy-b-assistant" not in result[name]
    assert "LimitRTPRIO=95" in result["billy.service"]
    assert "LimitMEMLOCK=infinity" in result["billy.service"]
    assert "User=root" in result["billy-wifi-check.service"]


def test_changed_template_rejected(tmp_path):
    templates(tmp_path)
    path = tmp_path / "setup/system/billy.service"
    path.write_text(path.read_text().replace("User=pi", "User=root"))
    with pytest.raises(ValueError):
        deploy.render_units(tmp_path, "operator", REV)


def test_inventory_classifies_native_and_legacy():
    manifest = dict(deploy.host_manifest("/home/operator"))
    assert manifest[Path("/etc/bluetooth/main.conf")] == "shared-native-config-review"
    assert manifest[Path("/etc/systemd/system/billy-wifi-rollback.timer")] == "legacy-or-test-review"
    assert manifest[Path("/home/operator/.config/wireplumber/wireplumber.conf.d/51-billy-bluetooth.conf")] == "native-bluetooth"


def test_read_only_plan_blocks_conflicts(tmp_path, monkeypatch):
    templates(tmp_path)
    (tmp_path / ".env").write_text("SYNTHETIC_SECRET=not-for-output\n")
    (tmp_path / "venv").mkdir()
    monkeypatch.setattr(deploy.pwd, "getpwnam", lambda _: SimpleNamespace(
        pw_uid=tmp_path.stat().st_uid, pw_dir=str(tmp_path)))
    monkeypatch.setattr(deploy.os, "getuid", lambda: tmp_path.stat().st_uid)
    commands = []
    def query(args, **kwargs):
        commands.append(args)
        if args[:2] == ["git", "rev-parse"]:
            return str(tmp_path) if args[-1] == "--show-toplevel" else REV
        if args[:2] == ["git", "remote"]:
            return "https://synthetic-secret@example.invalid/repo"
        if args[:2] == ["git", "status"]:
            return ""
        if args[:2] == ["systemctl", "show"]:
            return "loaded" if args[2] == "billy.service" else "not-found"
        raise AssertionError(args)
    monkeypatch.setattr(deploy, "query", query)
    monkeypatch.setattr(deploy.canary_preflight, "installed", lambda _: False)
    monkeypatch.setattr(deploy.canary_preflight, "os_codename", lambda: "trixie")
    before = {str(p.relative_to(tmp_path)): p.read_bytes()
              for p in tmp_path.rglob("*") if p.is_file()}
    report = deploy.collect(tmp_path, "operator", REV)
    after = {str(p.relative_to(tmp_path)): p.read_bytes()
             for p in tmp_path.rglob("*") if p.is_file()}
    assert before == after
    blocked = {c["check"] for c in report["checks"] if c["status"] == "BLOCK"}
    assert {"origin", "bootstrap", "unit:billy.service"} <= blocked
    assert report["ready_for_preparation"] is False
    assert "synthetic-secret" not in json.dumps(report)
    assert "not-for-output" not in json.dumps(report)
    assert all(c[0] in ("git", "systemctl") for c in commands)
    assert all(not x["enable_during_prepare"] for x in report["planned_units"].values())


@pytest.mark.parametrize("phase,space_status,bootstrap_status", [
    ("plan", "BLOCK", "BLOCK"),
    ("prepare", "BLOCK", None),
    ("activate", "WARN", "PASS"),
    ("verify", "WARN", "PASS"),
])
def test_phase_specific_preflight(tmp_path, monkeypatch, phase, space_status, bootstrap_status):
    templates(tmp_path)
    (tmp_path / ".env").write_text("FLASK_PORT=8080\n")
    (tmp_path / "venv").symlink_to(tmp_path / "environment")
    monkeypatch.setattr(deploy.pwd, "getpwnam", lambda _: SimpleNamespace(
        pw_uid=1000, pw_dir=str(tmp_path)))
    monkeypatch.setattr(deploy.os, "getuid", lambda: 1000)
    monkeypatch.setattr(deploy.shutil, "disk_usage", lambda _: SimpleNamespace(free=1))
    monkeypatch.setattr(deploy.canary_preflight, "installed", lambda _: False)
    monkeypatch.setattr(deploy.canary_preflight, "os_codename", lambda: "trixie")
    commands = []
    def query(args, **kw):
        commands.append(args)
        if args[:2] == ["git", "rev-parse"]:
            return str(tmp_path) if args[-1] == "--show-toplevel" else REV
        if args[:2] == ["git", "remote"]:
            return deploy.FORK
        if args[:2] == ["git", "status"]:
            return ""
        if args[:2] == ["systemctl", "show"]:
            return "loaded" if args[2] in deploy.UNITS else "not-found"
        raise AssertionError(args)
    monkeypatch.setattr(deploy, "query", query)
    report = deploy.collect(tmp_path, "operator", REV, phase=phase)
    checks = {row["check"]: row["status"] for row in report["checks"]}
    assert checks["free_space"] == space_status
    assert checks.get("bootstrap") == bootstrap_status
    assert ("unit:billy.service" in checks) == (phase == "plan")
    assert "unit:billy-wifi-rollback.timer" in checks
    assert report["phase"] == phase


def test_inventory_uses_actual_account_name():
    from tools import deploy_host
    home = Path("/home/custom-directory")
    manifest = dict(deploy.host_manifest(home, "operator"))
    paths = deploy_host.bluetooth_artifacts(home, "operator")
    assert set(paths) <= set(manifest)
    assert Path("/var/lib/systemd/linger/operator") in manifest
    assert Path("/var/lib/systemd/linger/custom-directory") not in manifest
