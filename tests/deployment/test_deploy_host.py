"""Systemd registration tests with a disposable fake host, never sudo."""
import os
from pathlib import Path
import shutil

import pytest

from tools import deploy_host as host


@pytest.fixture
def fake(tmp_path, monkeypatch):
    units = tmp_path / "units"
    units.mkdir()
    templates = {name: "[Unit]\nDescription=Synthetic " + name + "\n"
                 for name in host.UNITS}
    commands = []

    def query(args):
        return "not-found" if args[-2] == "LoadState" else "inactive"

    def root_dir(path):
        assert path.is_dir() and not path.is_symlink()

    def verify(path, expected):
        assert path.is_file() and not path.is_symlink()
        assert path.read_text() == expected
        assert path.stat().st_nlink == 1
        assert path.stat().st_mode & 0o777 == 0o644

    def run(*args):
        commands.append(tuple(map(str, args)))
        command = Path(args[0]).name
        if command == "mktemp":
            folder = units / ".billy-deploy-12345678"
            folder.mkdir(mode=0o700)
            return str(folder)
        if command == "chmod":
            Path(args[-1]).chmod(int(args[1], 8))
        elif command == "install":
            shutil.copyfile(args[-2], args[-1])
            Path(args[-1]).chmod(0o644)
        elif command == "ln":
            os.link(args[-2], args[-1])
        elif command == "unlink":
            Path(args[-1]).unlink()
        elif command == "rmdir":
            Path(args[-1]).rmdir()
        elif command == "systemctl":
            assert args[1:] == ("daemon-reload",)
        else:
            pytest.fail("Unexpected privileged command")
        return ""

    monkeypatch.setattr(host, "root_dir", root_dir)
    monkeypatch.setattr(host, "verify_unit_file", verify)
    return units, templates, query, run, commands


def test_register_all_disabled(fake):
    units, templates, query, run, commands = fake
    assert host.register(templates, query, unit_dir=units, run=run) == host.unit_hashes(templates)
    assert {p.name for p in units.iterdir()} == set(host.UNITS)
    assert commands[-1] == ("/usr/bin/systemctl", "daemon-reload")
    assert all("enable" not in c and "start" not in c for c in commands)
    for name, expected in templates.items():
        assert (units / name).read_text() == expected
    with pytest.raises(ValueError):
        host.register(templates, query, unit_dir=units, run=run)


@pytest.mark.parametrize("kind", ["file", "link", "dropin", "enablement", "legacy"])
def test_existing_artifact_never_replaced(fake, kind):
    units, templates, query, run, commands = fake
    name = host.UNITS[0]
    if kind == "file":
        (units / name).write_text("existing")
    elif kind == "link":
        (units / name).symlink_to(units / "absent")
    elif kind == "dropin":
        (units / (name + ".d")).mkdir()
    elif kind == "enablement":
        folder = units / "multi-user.target.wants"
        folder.mkdir()
        (folder / name).symlink_to(units / name)
    else:
        (units / host.LEGACY[0]).write_text("legacy")
    with pytest.raises(ValueError):
        host.register(templates, query, unit_dir=units, run=run)
    assert not commands


def test_competing_file_at_publication_not_overwritten(fake):
    units, templates, query, run, commands = fake
    second = host.UNITS[1]
    def race(*args):
        if Path(args[0]).name == "ln" and Path(args[-1]).name == second:
            (units / second).write_text("other owner")
        return run(*args)
    with pytest.raises(FileExistsError):
        host.register(templates, query, unit_dir=units, run=race)
    assert (units / second).read_text() == "other owner"
    assert (units / host.UNITS[0]).read_text() == templates[host.UNITS[0]]
    assert not (units / host.UNITS[2]).exists()
    assert not any(p.name.startswith(".billy-deploy-") for p in units.iterdir())
    assert not any(c[0].endswith("systemctl") for c in commands)


def test_reload_failure_retains_registered_files(fake):
    units, templates, query, run, commands = fake
    def fail(*args):
        if Path(args[0]).name == "systemctl":
            raise ValueError("synthetic reload failure")
        return run(*args)
    with pytest.raises(ValueError):
        host.register(templates, query, unit_dir=units, run=fail)
    assert {p.name for p in units.iterdir()} == set(host.UNITS)


def test_unobservable_unit_blocks(fake):
    units, templates, _, run, commands = fake
    with pytest.raises(ValueError):
        host.register(templates, lambda _: None, unit_dir=units, run=run)
    assert not commands


def test_native_stale_file_blocks(tmp_path, monkeypatch):
    artifact = tmp_path / "billy.conf"
    artifact.write_text("previous settings")
    monkeypatch.setattr(host, "bluetooth_paths",
                        lambda _: {artifact: "native-bluetooth"})
    with pytest.raises(ValueError):
        host.native_host_preflight("operator")
    assert artifact.read_text() == "previous settings"


def test_native_receipt_detects_drift(tmp_path, monkeypatch):
    artifact = tmp_path / "billy.conf"
    artifact.write_text("synthetic settings")
    monkeypatch.setattr(host, "bluetooth_paths",
                        lambda _: {artifact: "native-bluetooth"})
    before = host.native_host_receipt("operator")
    artifact.write_text("changed")
    assert host.native_host_receipt("operator") != before
