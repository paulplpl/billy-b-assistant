"""DEP-04.3: use disposable roots and mocked native/host boundaries."""
import hashlib
import json
import os
from pathlib import Path

import pytest

from tools import deploy_prepare as prep

REV = "a" * 40


@pytest.fixture
def setup(tmp_path, monkeypatch):
    root = tmp_path / "app"
    root.mkdir()
    env = root / ".env"
    env.write_text("WIFI_ONBOARDING_MODE=unified\nBLUETOOTH_AUTO_SWITCH=false\n")
    env.chmod(0o600)
    (root / "dependencies").mkdir()
    profile = "linux-aarch64-py313.lock"
    lock = root / "dependencies" / profile
    lock.write_text("synthetic lock\n")
    digest = hashlib.sha256(lock.read_bytes()).hexdigest()
    calls = []
    monkeypatch.setattr(prep, "service_contract", lambda *a, **k: calls.append("services"))
    monkeypatch.setattr(prep.deploy_host, "absent_units", lambda *a: None)
    monkeypatch.setattr(prep.deploy_host, "native_host_preflight", lambda *a: None)
    monkeypatch.setattr(prep.deploy_host, "native_host_receipt", lambda *a: {"synthetic": {"state": "present"}})
    def register(templates, *a, **k):
        calls.append("registration")
        return prep.deploy_host.unit_hashes(templates)
    monkeypatch.setattr(prep.deploy_host, "register", register)
    monkeypatch.setattr(prep.environments, "lock_profile", lambda: profile)
    monkeypatch.setattr(prep.system_packages, "check", lambda *a: {"state": "ready"})

    def packages(source, target, progress, *, repair):
        assert source == target == root and not repair
        assert not (root / "venv").exists()
        assert "registration" in calls
        calls.append("packages")

    def environment(release, *, source, directory):
        assert release == REV and source == root
        assert "packages" in calls
        calls.append("environment")
        candidate = directory / "candidate"
        (candidate / "bin").mkdir(parents=True)
        python = candidate / "bin/python"
        python.write_text("synthetic interpreter")
        python.chmod(0o700)
        (candidate / ".complete").write_text(digest + "\n")
        (candidate / "manifest.json").write_text(json.dumps({
            "schema": 1, "release": REV, "lock": profile, "lock_sha256": digest}))
        return candidate

    monkeypatch.setattr(prep.system_packages, "ensure", packages)
    monkeypatch.setattr(prep.environments, "prepare", environment)
    monkeypatch.setattr(prep, "check_interpreter", lambda *a: calls.append("interpreter"))
    return root, calls


def run(root):
    return prep.prepare(root, "operator", REV, {name: "synthetic" for name in prep.UNIT_NAMES}, lambda _: None)


def test_prepare_and_verified_noop(setup):
    root, calls = setup
    assert run(root) == {"phase": "prepared", "reused": False, "activated": False}
    candidate = root / "state/environments/candidate"
    assert (root / "venv").is_symlink()
    assert (root / "venv").resolve() == candidate
    assert (root / "venv/bin/python").is_file()
    assert json.loads((root / prep.RECEIPT).read_text())["phase"] == "prepared"
    assert run(root)["reused"]
    assert calls.count("packages") == calls.count("environment") == calls.count("registration") == 1


@pytest.mark.parametrize("kind", ["directory", "dangling", "old-state"])
def test_reject_inherited_runtime(setup, kind):
    root, calls = setup
    if kind == "directory":
        (root / "venv").mkdir()
    elif kind == "dangling":
        (root / "venv").symlink_to(root / "missing")
    else:
        (root / "state").mkdir()
    with pytest.raises(ValueError):
        run(root)
    assert "packages" not in calls


@pytest.mark.parametrize("extra", ["WIFI_ONBOARDING_MODE=legacy\n",
                                  "BLUETOOTH_AUTO_SWITCH=true\n",
                                  "BILLY_DEVICE=private_device\n"])
def test_reject_unapproved_configuration(setup, extra):
    root, calls = setup
    with (root / ".env").open("a") as out:
        out.write(extra)
    with pytest.raises(ValueError):
        run(root)
    assert "packages" not in calls


def test_package_failure_preserves_receipt(setup, monkeypatch):
    root, calls = setup
    def fail(*a, **k):
        raise RuntimeError("synthetic failure")
    monkeypatch.setattr(prep.system_packages, "ensure", fail)
    with pytest.raises(RuntimeError):
        run(root)
    assert not os.path.lexists(root / "venv")
    assert json.loads((root / prep.RECEIPT).read_text())["phase"] == "interrupted"
    with pytest.raises(ValueError):
        run(root)
    assert "environment" not in calls


def test_prefix_failure_does_not_publish(setup, monkeypatch):
    root, calls = setup
    def fail(*a):
        raise ValueError("synthetic prefix mismatch")
    monkeypatch.setattr(prep, "check_interpreter", fail)
    with pytest.raises(ValueError):
        run(root)
    assert not os.path.lexists(root / "venv")


def test_link_probe_failure_removes_only_new_link(setup, monkeypatch):
    root, calls = setup
    def probe(root, python, code, candidate):
        if python == root / "venv/bin/python":
            raise ValueError("synthetic link probe failure")
    monkeypatch.setattr(prep, "check_interpreter", probe)
    with pytest.raises(ValueError):
        run(root)
    assert not os.path.lexists(root / "venv")
    assert (root / "state/environments/candidate").is_dir()


def test_modified_lock_blocks_reuse(setup):
    root, calls = setup
    run(root)
    (root / "dependencies/linux-aarch64-py313.lock").write_text("changed")
    with pytest.raises(ValueError):
        run(root)
    assert calls.count("packages") == 1


def test_concurrent_native_operation_lock(setup):
    root, calls = setup
    with prep.operation_lock(root):
        with pytest.raises(BlockingIOError):
            with prep.operation_lock(root):
                pytest.fail("lock already held")
    assert "packages" not in calls


def test_unknown_dropin_rejected(tmp_path, monkeypatch):
    root = tmp_path / "app"
    units = tmp_path / "units"
    units.mkdir()
    templates = {name: "[Service]\nUser=operator\n" for name in prep.UNIT_NAMES}
    for name, text in templates.items():
        (units / name).write_text(text)
    monkeypatch.setattr(prep.deploy_host, "verify_unit_file", lambda *a: None)
    def query(args):
        name, prop = args[2], args[4]
        return {"LoadState": "loaded", "FragmentPath": str(units / name),
                "ActiveState": "inactive", "UnitFileState": "disabled",
                "WorkingDirectory": str(root), "User": "operator",
                "DropInPaths": "/unexpected.conf"}[prop]
    with pytest.raises(ValueError, match="Unreviewed service override"):
        prep.service_contract(root, templates, query, unit_dir=units)


def test_registration_failure_blocks_packages(setup, monkeypatch):
    root, calls = setup
    def fail(*a, **k):
        raise ValueError("synthetic registration failure")
    monkeypatch.setattr(prep.deploy_host, "register", fail)
    with pytest.raises(ValueError):
        run(root)
    receipt = json.loads((root / prep.RECEIPT).read_text())
    assert receipt["phase"] == "interrupted"
    assert receipt["host_registration"] == "planned"
    assert set(receipt["unit_sha256"]) == set(prep.UNIT_NAMES)
    assert "packages" not in calls
    with pytest.raises(ValueError):
        run(root)


def test_changed_host_receipt_blocks_reuse(setup, monkeypatch):
    root, calls = setup
    run(root)
    monkeypatch.setattr(prep.deploy_host, "native_host_receipt", lambda *a: {})
    with pytest.raises(ValueError, match="Native host artifacts changed"):
        run(root)
    assert calls.count("registration") == 1
