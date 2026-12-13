"""DEP-04.4: synthetic activation; no real service or GPIO access."""
import json
from pathlib import Path
import time

import pytest

from tools import deploy_activate as act

REV = "a" * 40
DIGEST = "b" * 64
PILOT = "WIFI_ONBOARDING_MODE=\'unified\'\nBLUETOOTH_AUTO_SWITCH=\'false\'\n"


@pytest.fixture
def fake(tmp_path, monkeypatch):
    root = tmp_path / "app"
    (root / "state/deployment").mkdir(parents=True)
    calls = []
    status = {name: {"ActiveState": "inactive", "SubState": "dead",
                     "UnitFileState": "disabled", "NRestarts": "0", "MainPID": "0"}
              for name in act.WORKERS}

    def query(args):
        return status[args[2]][args[4]]

    def run(*args):
        _, action, name = args
        assert args[0] == "/usr/bin/systemctl"
        assert name in act.WORKERS
        calls.append((action, name))
        unit = status[name]
        if action == "start":
            unit.update(ActiveState="active", SubState="running", MainPID="100")
        elif action == "stop":
            unit.update(ActiveState="inactive", SubState="dead", MainPID="0")
        elif action == "enable":
            unit["UnitFileState"] = "enabled"
        elif action == "disable":
            unit["UnitFileState"] = "disabled"
        else:
            pytest.fail("unexpected operation")

    def contract(root, templates, query, **kw):
        for unit in status.values():
            assert unit["ActiveState"] == ("active" if kw.get("workers_active") else "inactive")
            assert unit["UnitFileState"] == ("enabled" if kw.get("workers_enabled") else "disabled")

    def health(*a):
        assert all(unit["ActiveState"] == "active" for unit in status.values())
        return True

    monkeypatch.setattr(act, "validate_prepared", lambda *a: DIGEST)
    monkeypatch.setattr(act.prep, "private_config", lambda *a: DIGEST)
    monkeypatch.setattr(act.prep, "service_contract", contract)
    monkeypatch.setattr(act, "health_evidence", health)
    return root, calls, status, query, run


def activate(fake):
    root, _, _, query, run = fake
    return act.activate(root, "operator", REV, {}, query, run=run)


def receipt(fake):
    return json.loads((fake[0] / act.RECEIPT).read_text())


def test_success_and_readonly_verify(fake):
    root, calls, status, query, run = fake
    assert activate(fake) == {"phase": "activated", "runtime_healthy": True,
                              "physical_acceptance": False}
    assert calls == [("start", n) for n in act.WORKERS] + [("enable", n) for n in act.WORKERS]
    before = (root / act.RECEIPT).read_bytes()
    assert act.verify(root, "operator", REV, {}, query)["runtime_healthy"]
    assert before == (root / act.RECEIPT).read_bytes()
    assert len(calls) == 4
    with pytest.raises(ValueError):
        activate(fake)


def test_health_failure_never_enables(fake, monkeypatch):
    root, calls, status, query, run = fake
    def fail(*a):
        raise RuntimeError("synthetic probation failure")
    monkeypatch.setattr(act, "wait_health", fail)
    with pytest.raises(RuntimeError):
        activate(fake)
    assert not any(a == "enable" for a, _ in calls)
    assert calls[2] == ("stop", "billy.service")
    assert receipt(fake)["phase"] == "failed"
    assert receipt(fake)["stopped_and_disabled"] is True
    assert all(v["ActiveState"] == "inactive" for v in status.values())


@pytest.mark.parametrize("failed_action", ["start", "enable"])
def test_partial_command_failure_cleanup(fake, failed_action):
    root, calls, status, query, run = fake
    def fail(*args):
        if args[1:] == (failed_action, "billy.service"):
            raise RuntimeError("synthetic command failure")
        return run(*args)
    with pytest.raises(RuntimeError):
        act.activate(root, "operator", REV, {}, query, run=fail)
    assert receipt(fake)["stopped_and_disabled"] is True
    assert all(v["UnitFileState"] == "disabled" for v in status.values())


def test_cleanup_failure_reported(fake):
    root, calls, status, query, run = fake
    def fail(*args):
        if args[1] in ("enable", "stop"):
            raise RuntimeError("synthetic failure")
        return run(*args)
    with pytest.raises(RuntimeError, match="shutdown not confirmed"):
        act.activate(root, "operator", REV, {}, query, run=fail)
    assert receipt(fake)["stopped_and_disabled"] is False


def test_unapproved_recovery_blocks_start(fake):
    root, calls, *_ = fake
    (root / "state/recovery").mkdir()
    with pytest.raises(ValueError):
        activate(fake)
    assert not calls


def test_restart_during_probation_blocks(fake, monkeypatch):
    root, calls, status, query, run = fake
    def restart(*args):
        run(*args)
        if args[1:] == ("start", "billy.service"):
            status["billy.service"]["NRestarts"] = "1"
    with pytest.raises(ValueError, match="restarted"):
        act.activate(root, "operator", REV, {}, query, run=restart)
    assert receipt(fake)["stopped_and_disabled"] is True


def test_configuration_drift_blocks_startup(fake, monkeypatch):
    monkeypatch.setattr(act.prep, "private_config", lambda *a: "different")
    with pytest.raises(ValueError, match="Configuration changed"):
        activate(fake)
    assert receipt(fake)["stopped_and_disabled"] is True


def test_existing_selection_is_not_overwritten(tmp_path):
    folder = tmp_path / "state/software"
    folder.mkdir(parents=True)
    path = folder / "selection.json"
    path.write_text("{}")
    with pytest.raises(ValueError):
        act.baseline_only(tmp_path)
    assert path.read_text() == "{}"


def test_native_health_rejects_stale_and_recovery(tmp_path, monkeypatch):
    from billy_runtime import updates
    from billy_runtime.recovery import Recovery
    runtime = tmp_path / "reports"
    runtime.mkdir()
    started = time.time() - 60
    monkeypatch.setattr(act, "runtime_directory", lambda root: runtime)
    monkeypatch.setattr(updates, "healthy", lambda *a: True)
    monkeypatch.setattr(Recovery, "read_state", lambda self: {
        "mode": "healthy", "good": DIGEST, "needs_setup": False})
    for role in ("core", "web"):
        (runtime / f"{role}.json").write_text(json.dumps({
            "since": started - 1, "revision": DIGEST, "identity": role}))
    assert not act.health_evidence(tmp_path, DIGEST, started)
    for role in ("core", "web"):
        (runtime / f"{role}.json").write_text(json.dumps({
            "since": started + 1, "revision": DIGEST, "identity": role}))
    assert act.health_evidence(tmp_path, DIGEST, started)
    monkeypatch.setattr(Recovery, "read_state", lambda self: {"mode": "probation", "good": DIGEST})
    assert not act.health_evidence(tmp_path, DIGEST, started)


def test_activation_confirmation_required(monkeypatch):
    from tools import deploy
    monkeypatch.setattr(act, "activate", lambda *a: pytest.fail("activation not authorized"))
    with pytest.raises(SystemExit) as exc:
        deploy.main(["activate", "--root", "/home/operator/billy",
                     "--user", "operator", "--revision", REV, "--confirm-quiescent"])
    assert exc.value.code == 2


@pytest.mark.parametrize("extra", [
    "BUTTON_PIN=17\n",  # duplicate assignment
    "GPIO_RESERVED_PINS=17\n",  # physical collision
    "MOCKFISH=true\n",
])
def test_native_config_rejects_invalid_pilot(tmp_path, monkeypatch, extra):
    candidate = tmp_path / "candidate"
    candidate.mkdir()
    monkeypatch.setattr(act.sys, "prefix", str(candidate))
    if act.sys.version_info[:2] != (3, 13):
        pytest.skip("Physical pilot runtime is Python 3.13")
    (tmp_path / ".env").write_text(
        PILOT + "MOTOR_HEAD_PIN=17\nMOTOR_MOUTH_PIN=22\n"
        "MOTOR_TAIL_PIN=27\nBUTTON_PIN=24\n" + extra)
    with pytest.raises(ValueError):
        act.native_configuration(tmp_path, candidate)


def test_native_config_accepts_explicit_hardware_b(tmp_path, monkeypatch):
    candidate = tmp_path / "candidate"
    candidate.mkdir()
    monkeypatch.setattr(act.sys, "prefix", str(candidate))
    if act.sys.version_info[:2] != (3, 13):
        pytest.skip("Physical pilot runtime is Python 3.13")
    path = tmp_path / ".env"
    path.write_text(PILOT + "MOTOR_HEAD_PIN=17\nMOTOR_MOUTH_PIN=22\n"
                    "MOTOR_TAIL_PIN=27\nBUTTON_PIN=24\n")
    act.native_configuration(tmp_path, candidate)
    path.write_text(PILOT + "MOTOR_HEAD_PIN=17\nMOTOR_MOUTH_PIN=22\nMOTOR_TAIL_PIN=27\n")
    with pytest.raises(ValueError, match="physical GPIO"):
        act.native_configuration(tmp_path, candidate)


def test_actual_native_health_gate(tmp_path, monkeypatch):
    import hashlib
    from billy_runtime import updates
    from billy_runtime.recovery import Recovery
    raw = b"FLASK_PORT=8080\n"
    (tmp_path / ".env").write_bytes(raw)
    digest = hashlib.sha256(raw).hexdigest()
    runtime = tmp_path / "reports"
    runtime.mkdir()
    monkeypatch.setattr(act, "runtime_directory", lambda root: runtime)
    monkeypatch.setattr(updates, "runtime_directory", lambda root: runtime)
    monkeypatch.setattr(Recovery, "read_state", lambda self: {
        "mode": "healthy", "good": digest, "needs_setup": False})
    now = time.time()
    record = {"since": now - 45, "seen": now, "revision": digest,
              "software": updates.generation(tmp_path), "effective": "synthetic", "healthy": True,
              "identity": "worker"}
    for role in ("core", "web"):
        (runtime / f"{role}.json").write_text(json.dumps(record))
    assert act.health_evidence(tmp_path, digest, now - 60)
    for change in ({"effective": "different"}, {"software": "other:release"},
                   {"seen": now - 20}, {"since": now - 5}, {"healthy": False}):
        (runtime / "web.json").write_text(json.dumps({**record, **change}))
        assert not act.health_evidence(tmp_path, digest, now - 60)
