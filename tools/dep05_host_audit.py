#!/usr/bin/env python3
"""DEP-05 read-only inventory. Private local evidence, never cleanup authority.

Run as the existing service user using a separately reviewed checkout.
No sudo, networking, service changes, file-content dump or hardware access.
Unavailable observations remain explicit review gates.
"""
import argparse
import json
import os
from pathlib import Path
import platform
import pwd
import re
import shutil
import sys
import time

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools import deploy, deploy_host

LIMIT = 5000
EXTRA_HOST = (
    "/etc/systemd/user", "/etc/systemd/journald.conf", "/etc/sudoers",
    "/etc/dbus-1/system.conf", "/etc/dnsmasq.d", "/etc/cron.daily",
    "/etc/cron.hourly", "/etc/cron.weekly", "/etc/cron.monthly",
    "/etc/crontab", "/etc/apt/sources.list", "/etc/apt/preferences",
    "/etc/apt/apt.conf.d", "/etc/ssh", "/boot/firmware",
    "/etc/alsa", "/var/spool/cron/crontabs",
)


def inventory(paths, *, limit=LIMIT):
    """Bounded metadata walk; never descend into a symlink or read file bytes."""
    entries, gaps = {}, []
    pending = sorted(set(paths), key=str, reverse=True)
    while pending:
        if len(entries) >= limit:
            gaps.append({"reason": "entry_limit", "remaining_paths": len(pending)})
            break
        path = pending.pop()
        if str(path) in entries:
            continue
        try:
            if path.parent.resolve() != path.parent:
                entries[str(path)] = {"state": "symlink_ancestor"}
                gaps.append({"path": str(path), "reason": "symlink_ancestor"})
                continue
        except OSError:
            entries[str(path)] = {"state": "unreadable"}
            gaps.append({"path": str(path), "reason": "ancestor_unreadable"})
            continue
        info = deploy.metadata(path)
        entries[str(path)] = info
        if info["state"] == "unreadable":
            gaps.append({"path": str(path), "reason": "unreadable"})
        if info["state"] == "directory":
            try:
                pending.extend(sorted(path.iterdir(), key=str, reverse=True))
            except OSError:
                gaps.append({"path": str(path), "reason": "listing_unavailable"})
    return {"entries": entries, "gaps": gaps}


def observe(query, args, **kw):
    value = query(args, **kw)
    return {"available": value is not None, "value": value}


def collect(root, user, *, query=deploy.query, walk=inventory):
    root = Path(root)
    if root != root.resolve() or not root.is_absolute() or len(root.parts) < 3:
        raise ValueError("Canonical existing root required")
    account = pwd.getpwnam(user)
    if account.pw_uid == 0 or account.pw_uid != os.getuid() or not root.is_dir():
        raise ValueError("Run as the existing non-root service user")
    home = Path(account.pw_dir)
    paths = deploy.host_manifest(home, user)
    known = {str(p): classification for p, classification in paths}
    extra = [Path(p) for p in EXTRA_HOST] + [
        home / ".local/bin", home / ".config/autostart",
        home / ".config/alsa", home / ".config/systemd",
    ]
    files = walk([p for p, _ in paths] + extra)
    # Exact known paths are only audit candidates, not proven ownership.
    files["expected_candidates"] = known
    properties = ("LoadState", "ActiveState", "SubState", "UnitFileState",
                  "FragmentPath", "DropInPaths", "User", "WorkingDirectory",
                  "MainPID", "NRestarts", "NeedDaemonReload")
    units = {
        name: {prop: observe(query, ["systemctl", "show", name, "-p", prop, "--value"])
               for prop in properties}
        for name in deploy_host.UNITS + deploy_host.LEGACY
    }
    # Do not print ExecStart, Environment, command lines, logs, raw sudo policy,
    # network names or remote URLs. Compare launchers locally in DEP-05 review.
    listings = {}
    for name, args in {
        "system_unit_files": ["systemctl", "list-unit-files", "--no-legend", "--no-pager"],
        "user_unit_files": ["systemctl", "--user", "list-unit-files", "--no-legend", "--no-pager"],
        "system_timers": ["systemctl", "list-timers", "--all", "--no-legend", "--no-pager"],
        "user_timers": ["systemctl", "--user", "list-timers", "--all", "--no-legend", "--no-pager"],
        "linger": ["loginctl", "show-user", user, "-p", "Linger", "--value"],
        "packages": ["dpkg-query", "-W", "-f=${binary:Package}\\t${Version}\\t${db:Status-Abbrev}\\n"],
        "manual_packages": ["apt-mark", "showmanual"],
        "block_devices": ["lsblk", "-b", "-o", "NAME,TYPE,SIZE,FSTYPE,MOUNTPOINTS"],
    }.items():
        listings[name] = observe(query, args)
    head = query(["git", "rev-parse", "HEAD"], cwd=root)
    origin = query(["git", "remote", "get-url", "origin"], cwd=root)
    dirty = query(["git", "status", "--porcelain", "--untracked-files=normal"], cwd=root)
    # Root-level and explicit state metadata only; no traversal of personal
    # profiles, .git, venv, backup or release archives.
    local = {}
    for path in sorted(root.iterdir()):
        local[path.name] = deploy.metadata(path)
    for name in ("state/software", "state/recovery", "state/deployment",
                 "state/last_song.json"):
        path = root / name
        local[name] = (deploy.metadata(path) if path.parent.resolve() == path.parent
                       else {"state": "symlink_ancestor"})
    return {
        "schema": 1, "phase": "DEP-05a", "observed_at_unix": time.time(),
        "root": str(root), "user": user, "uid": account.pw_uid,
        "platform": {"system": platform.system(), "machine": platform.machine(),
                     "python": platform.python_version(),
                     "codename": deploy.canary_preflight.os_codename(),
                     "free_bytes": shutil.disk_usage(root).free},
        "checkout": {"head": head if head and re.fullmatch("[a-f0-9]{40}", head) else None,
                     "fork_origin": None if origin is None else origin in deploy.ORIGINS,
                     "clean": None if dirty is None else dirty == ""},
        "host_files": files, "units": units, "observations": listings,
        "installation_metadata": local,
        "review_required": ["actual unit launchers/drop-ins and package ownership",
                            "sudo and privileged native helper policy",
                            "network profiles, SSH and local recovery access",
                            "audio calibration, boot/pinmux and private data",
                            "independent recovery copy and restore test",
                            "per-artifact disposition and owner approval"],
        "cleanup_authorized": False, "backup_verified": False,
        "physical_acceptance": False,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--user", required=True)
    args = parser.parse_args(argv)
    try:
        report = collect(args.root, args.user)
    except (ValueError, OSError, KeyError, RuntimeError):
        print("Host inventory blocked; inspect locally. No cleanup authorized.", file=sys.stderr)
        return 1
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0  # Collection only; missing/unknown observations remain open.


if __name__ == "__main__":
    raise SystemExit(main())
