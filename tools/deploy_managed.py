"""DEP-04.6: supervised native software jobs, not a second updater."""

import os
import re
from pathlib import Path

from tools import deploy_backup as backup, deploy_prepare as prep, deploy_verify as verify

SHA = re.compile(r"[a-f0-9]{40}\Z")
JOB_ID = re.compile(r"[a-f0-9]{32}\Z")


def target_commit(record, revision):
    prep.require(isinstance(record, dict), "Missing approved release record")
    value = revision if record.get("id") == "baseline" else record.get("commit")
    prep.require(isinstance(value, str) and SHA.fullmatch(value), "Invalid release commit")
    return value


def submit(root, user, revision, templates, query, action, *, snapshot, version, commit):
    from billy_runtime import updates, release_policy, release_repository
    from dotenv import dotenv_values

    root = Path(root)
    prep.require(action in ("update", "rollback") and isinstance(commit, str)
                 and SHA.fullmatch(commit), "Explicit approved commit required")
    state, job = verify.native_snapshot(root)
    digest = prep.private_config(root)
    report = verify.verify(root, user, revision, templates, query)
    prep.require(report["runtime_healthy"], "Current runtime not verified")
    # Snapshot is tied to the immutable bootstrap checkout, not the selected
    # archived release. Require matching settings; other data freshness and
    # independent host/SD recovery are explicitly reviewed by the operator.
    manifest = backup.verify(root, snapshot, user, revision, os.getuid())
    prep.require(manifest["records"][".env"]["sha256"] == digest,
                 "Backup configuration differs from current settings")
    repository = release_repository.installation_repository(root)
    prep.require(repository.lower() == release_repository.DEFAULT_REPOSITORY.lower(),
                 "Approved fork required")
    origin = query(["git", "remote", "get-url", "origin"], cwd=root)
    release_repository.verify_origin(repository, origin)
    if action == "update":
        channel = release_policy.update_channel(dotenv_values(root / ".env"))
        prep.require(release_policy.allows_release(version, channel),
                     "Release is not eligible for configured channel")
        ref = "refs/tags/" + version
        advertised = query(["git", "ls-remote", "origin", ref, ref + "^{}"], cwd=root)
        prep.require(advertised is not None and
                     release_repository.advertised_commit(advertised, ref) == commit,
                     "Remote tag differs from approved commit")
    else:
        prep.require(version is None, "Rollback selects the native previous record")
        previous = (state or {}).get("previous")
        prep.require(target_commit(previous, revision) == commit,
                     "Previous release differs from approved commit")
        source, python = updates.resolve(previous, root)
        verify.selected_configuration(root, source, python)
    prep.require(verify.native_snapshot(root) == (state, job)
                 and prep.private_config(root) == digest, "Runtime changed during review")
    # The native queue serializes against other queue callers and the worker
    # rechecks approval constraints before preparation and activation.
    result = updates.queue(action, version, root, expected_commit=commit,
                           expected_selection=state or {}, expected_job=job or {},
                           expected_config_sha256=digest)
    work = result["job"]
    identity = work.get("id")
    prep.require(isinstance(identity, str) and JOB_ID.fullmatch(identity),
                 "Native submission identity unavailable")
    return {"job_id": identity, "action": action, "approved_commit": commit,
            "native_job_state": work["state"], "submitted": True,
            "operation_succeeded": False, "physical_acceptance": False}


def status(root, user, revision, templates, query, identity):
    from billy_runtime import updates

    root = Path(root)
    prep.require(isinstance(identity, str) and JOB_ID.fullmatch(identity),
                 "Exact native job ID required")
    verify.historical_installation(root, user, revision, templates)
    prep.owned_directory(updates.directory(root))
    work = verify.record_if_present(updates.directory(root) / "job.json")
    prep.require(work is not None and work.get("id") == identity
                 and work.get("action") in ("update", "rollback"),
                 "Requested job unavailable or superseded")
    approved = work.get("expected_commit")
    prep.require(isinstance(approved, str) and SHA.fullmatch(approved),
                 "Job lacks reviewed commit identity")
    state = work.get("state")
    terminal = state in ("complete", "failed", "rolled_back")
    prep.require(terminal or state in updates.BUSY, "Unknown native job state")
    result = {"job_id": identity, "action": work["action"], "approved_commit": approved,
              "native_job_state": state, "terminal": terminal, "operation_succeeded": False,
              "runtime_healthy": None, "selected_commit": None,
              "configuration_matches_approval": None, "physical_acceptance": False}
    if not terminal:
        return result
    # A terminal native failure is never converted into success by healthy
    # fallback software. Report terminal state even if runtime verification fails.
    try:
        report = verify.verify(root, user, revision, templates, query)
        selected, latest_job = verify.native_snapshot(root)
        prep.require(latest_job == work, "Native job changed during verification")
        result["runtime_healthy"] = report["runtime_healthy"]
        result["selected_commit"] = report["selected_commit"]
        result["configuration_matches_approval"] = (
            prep.private_config(root) == work.get("expected_config_sha256")
        )
        candidate = work.get("candidate")
        result["operation_succeeded"] = (
            state == "complete" and result["runtime_healthy"]
            and result["configuration_matches_approval"]
            and result["selected_commit"] == approved
            and isinstance(candidate, dict)
            and (selected or {}).get("current") == candidate
            and target_commit(candidate, revision) == approved
        )
    except (ValueError, KeyError, OSError, RuntimeError, TypeError, ImportError):
        # Unknown is not unhealthy or successful. Do not echo private diagnostics.
        result["verification_blocked"] = True
    return result
