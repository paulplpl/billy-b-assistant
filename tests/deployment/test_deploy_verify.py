"""DEP-04.5d: native selection and health on disposable runtime trees."""
import hashlib
import json
import time

import pytest

from billy_runtime import updates
from billy_runtime.recovery import Recovery
from tools import deploy_verify as v

REV = "a" * 40
USER = "operator"
PILOT = ("WIFI_ONBOARDING_MODE=unified\nBLUETOOTH_AUTO_SWITCH=false\n"
         "MOTOR_HEAD_PIN=17\nMOTOR_MOUTH_PIN=22\nMOTOR_TAIL_PIN=27\nBUTTON_PIN=24\n")


@pytest.fixture
def runtime(tmp_path, monkeypatch):
    root = tmp_path / "app"
    root.mkdir()
    env = root / ".env"
    env.write_text(PILOT)
    env.chmod(0o600)
    digest = hashlib.sha256(env.read_bytes()).hexdigest()
    folder = updates.directory(root)
    folder.mkdir(parents=True)
    (folder / "operation.lock").touch(mode=0o600)
    (root / "venv/bin").mkdir(parents=True)
    (root / "venv/bin/python").touch(mode=0o700)
    reports = tmp_path / "reports"
    reports.mkdir()
    now = time.time()
    old = {"config_sha256": "old", "native_host": {}}
    activated = {"config_sha256": "old", "started": now - 100}
    monkeypatch.setattr(v, "historical_installation", lambda *a: (old, activated))
    monkeypatch.setattr(v, "selected_configuration", lambda *a: None)
    monkeypatch.setattr(v.prep.system_packages, "check", lambda *a: {"state": "ready"})
    monkeypatch.setattr(v.deploy_host, "native_host_receipt", lambda *a: {})
    monkeypatch.setattr(v.prep, "service_contract", lambda *a, **kw: None)
    monkeypatch.setattr(v.act, "runtime_directory", lambda *_: reports)
    monkeypatch.setattr(updates, "runtime_directory", lambda *_: reports)
    monkeypatch.setattr(Recovery, "read_state", lambda *_: {
        "mode": "healthy", "good": digest, "needs_setup": False})
    def refresh():
        record = {"since": now - 45, "seen": time.time(), "revision": digest,
                  "software": updates.generation(root), "effective": "same",
                  "healthy": True, "identity": "synthetic-worker"}
        for role in ("core", "web"):
            (reports / f"{role}.json").write_text(json.dumps(record))
    refresh()
    def query(args):
        return {"MainPID": "42", "ActiveState": "active", "SubState": "running",
                "UnitFileState": "enabled", "NRestarts": "2"}[args[4]]
    return root, folder, reports, refresh, query


def write(folder, name, value):
    path = folder / name
    path.write_text(json.dumps(value))
    path.chmod(0o600)


def verify(runtime):
    return v.verify(runtime[0], USER, REV, {}, runtime[4])


def managed(runtime):
    root, folder, _, refresh, _ = runtime
    identity = "b" * 32
    release = folder / "releases" / identity
    source = release / "source"
    env = release / "environments" / "locked"
    (source / "dependencies").mkdir(parents=True)
    (env / "bin").mkdir(parents=True)
    (env / "bin/python").touch(mode=0o700)
    lock = source / "dependencies/example.lock"
    lock.write_text("synthetic-lock")
    digest = hashlib.sha256(lock.read_bytes()).hexdigest()
    write(env, "manifest.json", {"lock": lock.name, "lock_sha256": digest})
    (env / ".complete").write_text(digest)
    record = {"id": identity, "version": "v9.0.0", "commit": "c"*40,
              "environment": str(env)}
    write(folder, "selection.json", {"current": record, "generation": "d"*32,
          "previous": updates.baseline(root), "trial": False})
    write(folder, "job.json", {"state": "complete"})
    refresh()
    return source, env


def test_changed_config_and_prior_restarts(runtime):
    result = verify(runtime)
    assert result["runtime_healthy"] and result["configuration_changed_since_install"]
    assert result["software"] == "baseline"
    assert result["selected_commit"] == REV
    assert not result["physical_acceptance"]


def test_native_managed_selection(runtime, monkeypatch):
    source, env = managed(runtime)
    probes = []
    monkeypatch.setattr(v, "selected_configuration", lambda root, src, py: probes.append((src, py)))
    result = verify(runtime)
    assert result["software"] == "managed" and result["selected_commit"] == "c"*40
    assert probes == [(source, env / "bin/python")]


def test_rollback_to_baseline(runtime):
    root, folder, _, refresh, _ = runtime
    write(folder, "selection.json", {"current": updates.baseline(root),
          "generation": "d"*32, "trial": False})
    write(folder, "job.json", {"state": "rolled_back"})
    refresh()
    assert verify(runtime)["native_job_state"] == "rolled_back"


def test_damaged_selected_release_not_healthy_fallback(runtime):
    _, env = managed(runtime)
    (env / ".complete").unlink()
    with pytest.raises((OSError, ValueError)):
        verify(runtime)


@pytest.mark.parametrize("state", ["queued", "validating", "rolling_back", "unknown"])
def test_busy_or_unknown_job_blocks(runtime, state):
    write(runtime[1], "job.json", {"state": state})
    with pytest.raises(ValueError, match="job is active"):
        verify(runtime)


def test_trial_selection_blocks(runtime):
    root, folder, *_ = runtime
    write(folder, "selection.json", {"current": updates.baseline(root),
          "generation": "d"*32, "trial": True})
    with pytest.raises(ValueError, match="on trial"):
        verify(runtime)


def test_malformed_selection_not_treated_as_absent(runtime):
    path = runtime[1] / "selection.json"
    path.write_text("{")
    path.chmod(0o600)
    with pytest.raises(ValueError):
        verify(runtime)


def test_stale_worker_report_blocks(runtime):
    path = runtime[2] / "core.json"
    record = json.loads(path.read_text())
    record["seen"] -= 30
    path.write_text(json.dumps(record))
    with pytest.raises(ValueError, match="runtime not healthy"):
        verify(runtime)


def test_recovery_not_normal_health(runtime, monkeypatch):
    monkeypatch.setattr(Recovery, "read_state", lambda *_: {"mode": "restored"})
    with pytest.raises(ValueError, match="runtime not healthy"):
        verify(runtime)


def test_host_drift_reported_not_hidden(runtime, monkeypatch):
    monkeypatch.setattr(v.deploy_host, "native_host_receipt", lambda *_: {"changed": True})
    assert verify(runtime)["host_artifacts_changed_since_install"]


def test_operation_lock_busy_blocks(runtime):
    with v.prep.operation_lock(runtime[0]):
        with pytest.raises(ValueError, match="absent or busy"):
            verify(runtime)


def test_selection_change_during_verification_blocks(runtime, monkeypatch):
    original = v.act.current_health
    def changed(*args):
        result = original(*args)
        write(runtime[1], "job.json", {"state": "complete"})
        return result
    monkeypatch.setattr(v.act, "current_health", changed)
    with pytest.raises(ValueError, match="changed during"):
        verify(runtime)


def test_selected_probe_uses_selected_source(tmp_path, monkeypatch):
    source = tmp_path / "release/source"
    env = tmp_path / "release/env"
    calls = []
    monkeypatch.setattr(v.prep, "check_interpreter", lambda *args: calls.append(args))
    v.selected_configuration(tmp_path, source, env / "bin/python")
    assert calls[0][1] == env / "bin/python"
    assert repr(str(source)) in calls[0][2]
    assert calls[0][3] == env
