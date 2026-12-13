"""DEP-04.5c: real private receipts and locks, mocked host effects."""
import json
from pathlib import Path

import pytest

from tools import deploy_reconcile as rec

USER, REV = "operator", "b" * 40


@pytest.fixture
def setup(tmp_path, monkeypatch):
    root = tmp_path / "app"
    root.mkdir()
    intent = {"schema": 1, "root": str(root), "user": USER,
              "revision": REV, "mode": "fresh", "source_revision": None,
              "phase": "interrupted", "step": "prepare"}
    rec.atomic_write(root / rec.ins.RECEIPT, json.dumps(intent))
    (root / (rec.ins.RECEIPT + ".lock")).touch(mode=0o600)
    calls = []
    templates = {name: "synthetic" for name in rec.deploy_host.UNITS}
    status = {name: {"LoadState": "loaded", "ActiveState": "inactive",
                     "UnitFileState": "disabled"} for name in rec.deploy_host.UNITS}
    for name in rec.deploy_host.LEGACY:
        status[name] = {"LoadState": "not-found", "ActiveState": "inactive",
                        "UnitFileState": "not-found"}
    def query(args):
        return status[args[2]][args[4]]
    def run(root, user, revision, command, flags, *, prepared):
        calls.append(command)
        return {"seed-config": {"phase": "config-seeded"}, "prepare": {"phase": "prepared"},
                "import-data": {"phase": "imported"}, "verify": {"runtime_healthy": True}}[command]
    def privileged(*args):
        _, action, name = args
        calls.append((action, name))
        if action == "stop":
            status[name]["ActiveState"] = "inactive"
        elif action == "disable":
            status[name]["UnitFileState"] = "disabled"
        else:
            pytest.fail("Unexpected privileged action")
    monkeypatch.setattr(rec.prep, "service_contract", lambda *a, **k: None)
    monkeypatch.setattr(rec.deploy_host, "absent_units", lambda *a: None)
    monkeypatch.setattr(rec.deploy_host, "native_host_preflight", lambda *a: None)
    return root, intent, templates, status, calls, query, run, privileged


def apply(setup, action, **kw):
    root, _, templates, _, _, query, run, privileged = setup
    return rec.reconcile(root, USER, REV, templates, query, action,
                         run=run, privileged=privileged, **kw)


def write_intent(setup, **changes):
    root, intent, *_ = setup
    intent.update(changes)
    rec.atomic_write(root / rec.ins.RECEIPT, json.dumps(intent))


def prepared(setup, phase="prepared"):
    root, intent, templates, *_ = setup
    with rec.prep.operation_lock(root):
        pass
    rec.atomic_write(root / rec.prep.RECEIPT, json.dumps({
        **intent, "phase": phase, "unit_sha256": rec.deploy_host.unit_hashes(templates)}))


def activation(setup, phase="starting"):
    root, intent, _, status, *_ = setup
    prepared(setup)
    write_intent(setup, step="activate")
    rec.atomic_write(root / rec.act.RECEIPT, json.dumps({**intent, "phase": phase}))
    for name in rec.act.WORKERS:
        status[name].update(ActiveState="active", UnitFileState="enabled")


def test_inspection_readonly(setup):
    root, _, _, _, calls, query, *_ = setup
    before = {p.name: p.read_bytes() for p in root.iterdir()}
    result = rec.inspect(root, USER, REV, query)
    assert result["phase"] == "interrupted"
    assert result["receipts"] == {"prepare": "absent", "import": "absent", "activation": "absent"}
    assert result["native_operation_lock"] == "absent"
    assert {p.name: p.read_bytes() for p in root.iterdir()} == before
    assert not calls


def test_resume_before_host_changes(setup):
    assert apply(setup, "resume-preparation")["phase"] == "ready"
    assert setup[4] == ["prepare"]
    assert rec.ins.read_receipt(setup[0])["step"] == "activation-approval"


def test_resume_after_completed_prepare(setup):
    prepared(setup)
    assert apply(setup, "resume-preparation")["activation_required"]
    assert setup[4] == ["prepare"]


def test_partial_native_preparation_needs_manual_review(setup):
    prepared(setup, "interrupted")
    with pytest.raises(ValueError, match="manual review"):
        apply(setup, "resume-preparation")
    assert not setup[4]


def test_changed_snapshot_rejected(setup, monkeypatch):
    write_intent(setup, mode="backup", source_revision="a"*40, snapshot_sha256="old")
    monkeypatch.setattr(rec.imp, "verified", lambda *a: ({}, "different"))
    with pytest.raises(ValueError, match="Snapshot identity changed"):
        apply(setup, "resume-preparation", snapshot=setup[0].parent / "backup", source_revision="a"*40)
    assert not setup[4]


def test_resume_backup_import_rechecks_existing_receipt(setup, monkeypatch):
    prepared(setup)
    write_intent(setup, mode="backup", source_revision="a"*40,
                 snapshot_sha256="same", step="import-data")
    monkeypatch.setattr(rec.imp, "verified", lambda *a: ({}, "same"))
    rec.atomic_write(setup[0] / rec.imp.RECEIPT, json.dumps({**setup[1], "phase": "imported"}))
    assert apply(setup, "resume-preparation", snapshot=setup[0].parent / "backup",
                 source_revision="a"*40)["phase"] == "ready"
    assert setup[4] == ["prepare", "import-data"]


def test_finalize_already_activated_never_starts(setup):
    activation(setup, "activated")
    assert apply(setup, "finalize")["phase"] == "complete"
    assert setup[4] == ["verify"]


def test_incomplete_activation_cannot_finalize(setup):
    activation(setup)
    with pytest.raises(ValueError, match="not completed"):
        apply(setup, "finalize")
    assert not setup[4]


def test_stop_preserves_native_evidence_and_blocks_restart(setup):
    activation(setup)
    root = setup[0]
    original = (root / rec.act.RECEIPT).read_bytes()
    assert apply(setup, "stop")["stopped_and_disabled"]
    assert setup[4] == [(a, n) for a in ("stop", "disable") for n in reversed(rec.act.WORKERS)]
    assert (root / rec.act.RECEIPT).read_bytes() == original
    assert rec.ins.read_receipt(root)["phase"] == "stopped"
    with pytest.raises(ValueError, match="No interrupted"):
        apply(setup, "stop")


def test_stop_failure_does_not_claim_shutdown(setup, monkeypatch):
    activation(setup)
    monkeypatch.setattr(rec.act, "stop_and_disable", lambda *a: False)
    with pytest.raises(ValueError, match="shutdown not confirmed"):
        apply(setup, "stop")
    assert rec.ins.read_receipt(setup[0])["phase"] == "interrupted"


def test_foreign_unit_identity_blocks_stop(setup, monkeypatch):
    activation(setup)
    def reject(*a, **k):
        raise ValueError("Foreign unit")
    monkeypatch.setattr(rec.prep, "service_contract", reject)
    with pytest.raises(ValueError, match="Foreign unit"):
        apply(setup, "stop")
    assert not setup[4]


def test_native_operation_busy_blocks_reconciliation(setup):
    activation(setup)
    with rec.prep.operation_lock(setup[0]):
        assert rec.inspect(setup[0], USER, REV, setup[5])["native_operation_lock"] == "busy"
        with pytest.raises(ValueError, match="still running"):
            apply(setup, "stop")
    assert not setup[4]


def test_managed_selection_blocks_reconciliation(setup):
    activation(setup)
    rec.atomic_write(setup[0] / "state/software/selection.json", "{}")
    with pytest.raises(ValueError, match="managed software state"):
        apply(setup, "stop")
    assert not setup[4]
