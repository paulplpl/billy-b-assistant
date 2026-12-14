"""DEP-04.6: real native job/selection/health with synthetic release trees."""
import hashlib
from unittest.mock import Mock

import pytest

from billy_runtime import updates
from tools import deploy, deploy_managed as m
from test_deploy_verify import runtime, managed, write, REV, USER

TARGET = "c" * 40
IDENTITY = "e" * 32


@pytest.fixture
def reviewed(runtime, monkeypatch):
    root, folder, reports, refresh, native_query = runtime
    digest = hashlib.sha256((root / ".env").read_bytes()).hexdigest()
    manifest = {"records": {".env": {"sha256": digest}}}
    monkeypatch.setattr(m.backup, "verify", Mock(return_value=manifest))
    dispatch = Mock()
    monkeypatch.setattr(updates, "dispatch", dispatch)

    def query(args, **kwargs):
        if args[0] == "git":
            if "get-url" in args:
                return "https://github.com/paulplpl/billy-b-assistant.git"
            if "ls-remote" in args:
                return TARGET + "\t" + args[3]
            raise AssertionError(args)
        return native_query(args)
    return root, folder, refresh, query, manifest, dispatch


def submit(reviewed, action="update", commit=TARGET, version="v9.0.0"):
    root, _, _, query, _, _ = reviewed
    return m.submit(root, USER, REV, {}, query, action,
                    snapshot=root.parent / "backup", version=version, commit=commit)


def status(reviewed, identity=IDENTITY):
    root, _, _, query, _, _ = reviewed
    return m.status(root, USER, REV, {}, query, identity)


def test_submission_uses_native_queue_with_exact_approval(reviewed):
    root, _, _, _, _, dispatch = reviewed
    result = submit(reviewed)
    work = updates.job(root)
    assert result["job_id"] == work["id"]
    assert result["submitted"] and not result["operation_succeeded"]
    assert work["expected_commit"] == TARGET
    assert work["expected_selection"] == {}
    assert work["expected_config_sha256"] == hashlib.sha256((root / ".env").read_bytes()).hexdigest()
    dispatch.assert_called_once()
    observed = status(reviewed, result["job_id"])
    assert not observed["terminal"] and observed["runtime_healthy"] is None


@pytest.mark.parametrize("case", ["backup", "tag", "channel", "busy"])
def test_submission_blocks_unapproved_or_busy(reviewed, case):
    _, folder, _, _, manifest, dispatch = reviewed
    commit, version = TARGET, "v9.0.0"
    if case == "backup":
        manifest["records"][".env"]["sha256"] = "0" * 64
    elif case == "tag":
        commit = "d" * 40
    elif case == "channel":
        version = "v9.0.0-beta.1"
    else:
        write(folder, "job.json", {"state": "queued"})
    with pytest.raises(ValueError):
        submit(reviewed, commit=commit, version=version)
    dispatch.assert_not_called()


def test_rollback_targets_previous_record(runtime, reviewed):
    managed(runtime)
    with pytest.raises(ValueError, match="Previous release"):
        submit(reviewed, action="rollback", commit=TARGET, version=None)
    result = submit(reviewed, action="rollback", commit=REV, version=None)
    assert result["submitted"]
    assert updates.job(runtime[0])["expected_selection"]["previous"]["id"] == "baseline"


@pytest.mark.parametrize("state,expected", [
    ("complete", True), ("failed", False), ("rolled_back", False),
])
def test_terminal_job_separate_from_current_health(runtime, reviewed, state, expected):
    managed(runtime)
    root, folder, _, _, _, _ = reviewed
    candidate = updates.state(root)["current"]
    write(folder, "job.json", {"id": IDENTITY, "state": state, "action": "update",
          "expected_commit": TARGET, "candidate": candidate,
          "expected_config_sha256": hashlib.sha256((root / ".env").read_bytes()).hexdigest()})
    result = status(reviewed)
    assert result["terminal"] and result["runtime_healthy"]
    assert result["operation_succeeded"] is expected


def test_complete_wrong_selected_commit_is_not_success(runtime, reviewed):
    managed(runtime)
    root, folder, _, _, _, _ = reviewed
    write(folder, "job.json", {"id": IDENTITY, "state": "complete", "action": "update",
          "expected_commit": REV, "candidate": updates.state(root)["current"]})
    assert not status(reviewed)["operation_succeeded"]


def test_status_rejects_superseded_job(reviewed):
    write(reviewed[1], "job.json", {"id": "a" * 32, "state": "complete", "action": "update"})
    with pytest.raises(ValueError, match="superseded"):
        status(reviewed)


@pytest.mark.parametrize("command,extra", [
    ("update", []), ("rollback", ["--release", "v9.0.0"]),
    ("update-status", []), ("verify", ["--confirm-idle"]),
])
def test_cli_rejects_incomplete_or_misplaced_approval(command, extra):
    with pytest.raises(SystemExit) as error:
        deploy.main([command, "--root", "/tmp/billy", "--user", USER,
                     "--revision", REV, *extra])
    assert error.value.code == 2

def test_healthy_complete_job_with_changed_config_not_accepted(runtime, reviewed):
    managed(runtime)
    root, folder, _, _, _, _ = reviewed
    write(folder, "job.json", {"id": IDENTITY, "state": "complete", "action": "update",
          "expected_commit": TARGET, "candidate": updates.state(root)["current"],
          "expected_config_sha256": "0" * 64})
    result = status(reviewed)
    assert result["runtime_healthy"] and not result["configuration_matches_approval"]
    assert not result["operation_succeeded"]
