"""DEP-04.5b orchestration tests; no real host or hardware operations."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from tools import deploy_install as ins

REV, OLD, USER = "b" * 40, "a" * 40, "operator"


@pytest.fixture
def fixture(tmp_path, monkeypatch):
    root = tmp_path / "app"
    root.mkdir()
    (root / ".env").write_text("WIFI_ONBOARDING_MODE=unified\nBLUETOOTH_AUTO_SWITCH=false\n")
    (root / ".env").chmod(0o600)
    calls = []
    monkeypatch.setattr(ins.deploy_import, "verified", lambda *a: ({}, "snapshot-hash"))
    results = {"plan": {"preliminary_checks_pass": True},
               "seed-config": {"phase": "config-seeded"},
               "prepare": {"phase": "prepared"},
               "import-data": {"phase": "imported"},
               "activate": {"phase": "activated", "runtime_healthy": True},
               "verify": {"runtime_healthy": True}}

    def run(root, user, revision, command, flags, *, prepared):
        assert user == USER and revision == REV
        calls.append((command, prepared, tuple(flags)))
        return results[command]

    return root, calls, run, results


def invoke(fixture, *, fresh=False, hardware=False):
    root, _, run, _ = fixture
    return ins.install(root, USER, REV, lambda *a, **k: "",
                       snapshot=None if fresh else root.parent / "backup",
                       source_revision=None if fresh else OLD, fresh=fresh,
                       hardware_reviewed=hardware, run=run)


def names(fixture):
    return [c[0] for c in fixture[1]]


def test_backup_workflow_requires_separate_activation(fixture):
    assert invoke(fixture)["phase"] == "ready"
    assert names(fixture) == ["plan", "seed-config", "prepare", "import-data"]
    assert invoke(fixture)["phase"] == "ready"
    assert len(names(fixture)) == 4
    assert invoke(fixture, hardware=True)["phase"] == "complete"
    assert names(fixture)[4:] == ["import-data", "activate", "verify"]
    assert all(prepared for cmd, prepared, _ in fixture[1] if cmd in ("import-data", "activate", "verify"))
    assert "--confirm-hardware-reviewed" in fixture[1][-2][2]
    assert invoke(fixture)["reused"]
    assert names(fixture)[-1] == "verify"
    assert names(fixture).count("activate") == 1


def test_fresh_workflow_skips_snapshot(fixture):
    assert invoke(fixture, fresh=True)["phase"] == "ready"
    assert names(fixture) == ["plan", "prepare"]
    assert invoke(fixture, fresh=True, hardware=True)["phase"] == "complete"
    assert names(fixture) == ["plan", "prepare", "activate", "verify"]


def test_first_invocation_cannot_authorize_hardware(fixture):
    with pytest.raises(ValueError, match="Hardware approval"):
        invoke(fixture, hardware=True)
    assert not names(fixture)
    assert not (fixture[0] / ins.RECEIPT).exists()


@pytest.mark.parametrize("phase", ["seed-config", "prepare", "import-data"])
def test_preparation_failure_stops_sequence(fixture, phase):
    fixture[3][phase] = {}
    with pytest.raises(ValueError):
        invoke(fixture)
    assert names(fixture)[-1] == phase
    assert "activate" not in names(fixture)
    record = ins.read_receipt(fixture[0])
    assert record["phase"] == "interrupted" and record["step"] == phase
    with pytest.raises(ValueError, match="explicit reconciliation"):
        invoke(fixture, hardware=True)
    assert names(fixture)[-1] == phase


def test_blocked_plan_creates_no_intent(fixture):
    fixture[3]["plan"] = {"preliminary_checks_pass": False}
    with pytest.raises(ValueError):
        invoke(fixture)
    assert names(fixture) == ["plan"]
    assert not (fixture[0] / ins.RECEIPT).exists()


def test_changed_snapshot_or_mode_blocks_activation(fixture, monkeypatch):
    invoke(fixture)
    with pytest.raises(ValueError, match="identity changed"):
        invoke(fixture, fresh=True, hardware=True)
    monkeypatch.setattr(ins.deploy_import, "verified", lambda *a: ({}, "other-hash"))
    with pytest.raises(ValueError, match="identity changed"):
        invoke(fixture, hardware=True)
    assert "activate" not in names(fixture)


def test_failed_final_verification_not_marked_complete(fixture):
    invoke(fixture)
    fixture[3]["verify"] = {"runtime_healthy": False}
    with pytest.raises(ValueError, match="Final verification"):
        invoke(fixture, hardware=True)
    assert ins.read_receipt(fixture[0])["phase"] == "interrupted"
    assert ins.read_receipt(fixture[0])["step"] == "verify"


def test_activation_gate_requires_active_coordinator_and_import(fixture):
    root = fixture[0]
    invoke(fixture)
    record = ins.read_receipt(root)
    record.update(phase="activating", step="activate")
    ins.atomic_write(root / ins.RECEIPT, json.dumps(record))
    with pytest.raises(ValueError, match="coordinator is not active"):
        ins.activation_gate(root, USER, REV)
    with ins.transaction(root / ins.RECEIPT):
        with pytest.raises(OSError):
            ins.activation_gate(root, USER, REV)
        receipt = root / ins.deploy_import.RECEIPT
        ins.atomic_write(receipt, json.dumps({"phase": "imported",
            "snapshot_sha256": "snapshot-hash", "source_revision": OLD}))
        ins.activation_gate(root, USER, REV)
        ins.atomic_write(receipt, '{"phase":"interrupted"}')
        with pytest.raises(ValueError, match="import is not complete"):
            ins.activation_gate(root, USER, REV)


def test_child_execution_uses_stable_python_and_sanitizes_errors(fixture, monkeypatch, capsys):
    root = fixture[0]
    monkeypatch.setenv("BILLY_INSTALL_ROOT", "/wrong/root")
    monkeypatch.setenv("PYTHONPATH", "/wrong/path")
    def child(args, **kw):
        assert args[0] == str(root / "venv/bin/python")
        assert args[1:3] == ["-B", str(root / "tools/deploy.py")]
        assert "BILLY_INSTALL_ROOT" not in kw["env"] and "PYTHONPATH" not in kw["env"]
        return SimpleNamespace(returncode=1, stdout="PRIVATE", stderr="PRIVATE")
    monkeypatch.setattr(ins.subprocess, "run", child)
    with pytest.raises(ValueError) as exc:
        ins.run_step(root, USER, REV, "verify", prepared=True)
    assert "PRIVATE" not in str(exc.value)
    assert "PRIVATE" not in capsys.readouterr().err


@pytest.mark.parametrize("stderr,reason", [
    ("private log\nDeployment diagnostic: unsafe-file-permissions\n",
     "unsafe-file-permissions"),
    ("Deployment diagnostic: PRIVATE_SECRET\n", "child-failed"),
])
def test_child_failure_codes_are_allowlisted(fixture, monkeypatch, stderr, reason):
    monkeypatch.setattr(ins.subprocess, "run", lambda *a, **k:
                        SimpleNamespace(returncode=1, stdout="PRIVATE", stderr=stderr))
    with pytest.raises(ins.PhaseFailure) as exc:
        ins.run_step(fixture[0], USER, REV, "import-data", prepared=True)
    assert ins.diagnostic(exc.value) == "import-data: " + reason
    assert "PRIVATE" not in str(exc.value)


def test_invalid_child_response_is_not_echoed(fixture, monkeypatch):
    monkeypatch.setattr(ins.subprocess, "run", lambda *a, **k:
                        SimpleNamespace(returncode=0, stdout="PRIVATE\n{}", stderr="PRIVATE"))
    with pytest.raises(ins.PhaseFailure) as exc:
        ins.run_step(fixture[0], USER, REV, "prepare")
    assert ins.diagnostic(exc.value) == "prepare: invalid-child-response"
    assert "PRIVATE" not in str(exc.value)


def test_direct_diagnostic_does_not_expose_unknown_exception():
    assert ins.diagnostic(ValueError("Unsafe deployment directory")) == "unsafe-directory-permissions"
    assert ins.diagnostic(ValueError("PRIVATE_SECRET")) == "validation-failed"
    assert ins.diagnostic(RuntimeError("PRIVATE_SECRET")) == "operation-failed"
