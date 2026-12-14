"""DEP-05 audit must not read private payloads or mutate observed host state."""
from pathlib import Path
from types import SimpleNamespace

import pytest

from tools import dep05_host_audit as audit


def test_inventory_records_links_without_following(tmp_path):
    tree = tmp_path / "tree"
    tree.mkdir()
    (tree / "private.conf").write_text("synthetic-secret")
    external = tmp_path / "external"
    external.mkdir()
    (external / "not-observed").write_text("secret")
    (tree / "link").symlink_to(external, target_is_directory=True)
    result = audit.inventory([tree, tree / "link/not-observed"])
    assert result["entries"][str(tree / "link")]["state"] == "symlink"
    assert result["entries"][str(tree / "link/not-observed")]["state"] == "symlink_ancestor"
    assert str(external / "not-observed") not in result["entries"]
    assert "synthetic-secret" not in repr(result)
    assert result["gaps"]


def test_bounded_inventory_reports_truncation(tmp_path):
    for i in range(4):
        (tmp_path / str(i)).touch()
    result = audit.inventory([tmp_path], limit=2)
    assert len(result["entries"]) == 2
    assert result["gaps"][0]["reason"] == "entry_limit"


def test_collect_is_observation_not_approval(tmp_path, monkeypatch):
    root = tmp_path / "app"
    root.mkdir()
    (root / ".env").write_text("API_KEY=synthetic-secret")
    (root / "state").mkdir()
    (root / "state/software").mkdir()
    (root / "state/software/job.json").write_text("private-payload")
    monkeypatch.setattr(audit.os, "getuid", lambda: 1000)
    monkeypatch.setattr(audit.pwd, "getpwnam", lambda user:
                        SimpleNamespace(pw_uid=1000, pw_dir=str(tmp_path)))
    monkeypatch.setattr(audit.deploy, "host_manifest", lambda *a:
                        [(tmp_path / "host", "inventory-review")])
    monkeypatch.setattr(audit, "EXTRA_HOST", ())
    monkeypatch.setattr(audit.deploy.canary_preflight, "os_codename", lambda: "trixie")
    calls = []
    def query(args, **kw):
        calls.append(args)
        if args[:2] == ["git", "rev-parse"]:
            return "a" * 40
        if args[:2] == ["git", "remote"]:
            return "https://synthetic-secret@example.invalid/repo"
        if args[:2] == ["git", "status"]:
            return "?? private-payload"
        return None
    before = (root / ".env").read_bytes()
    report = audit.collect(root, "operator", query=query)
    assert report["checkout"] == {"head": "a" * 40, "fork_origin": False, "clean": False}
    assert report["observations"]["packages"] == {"available": False, "value": None}
    assert not report["cleanup_authorized"] and not report["backup_verified"]
    assert "synthetic-secret" not in repr(report) and "private-payload" not in repr(report)
    assert (root / ".env").read_bytes() == before
    assert all(args[0] in {"git", "systemctl", "loginctl", "dpkg-query",
                           "apt-mark", "lsblk"} for args in calls)
    assert not any(set(args) & {"start", "stop", "enable", "disable", "Environment", "ExecStart"}
                   for args in calls)


def test_reject_root_account(tmp_path, monkeypatch):
    monkeypatch.setattr(audit.pwd, "getpwnam", lambda user:
                        SimpleNamespace(pw_uid=0, pw_dir=str(tmp_path)))
    with pytest.raises(ValueError, match="non-root"):
        audit.collect(tmp_path, "root")
