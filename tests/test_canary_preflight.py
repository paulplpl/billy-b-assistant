"""Hardware-free tests for the read-only canary preparation gate."""
import importlib.util
from pathlib import Path

PATH = Path(__file__).resolve().parents[1] / "tools" / "canary_preflight.py"
spec = importlib.util.spec_from_file_location("canary_preflight", PATH)
preflight = importlib.util.module_from_spec(spec)
spec.loader.exec_module(preflight)


def inputs():
    return dict(system="Linux", machine="aarch64", codename="trixie",
                python=(3, 13, 5), free_bytes=5 * 1024**3, uid=1000,
                commands={name: True for name in
                          preflight.REQUIRED_COMMANDS + preflight.BT_COMMANDS},
                bluetooth=True, legacy={"mpc": False, "mpd": False},
                loopback=False)


def test_legacy_audio_is_not_required_and_not_removed():
    kwargs = inputs()
    assert preflight.assess(**kwargs)["ready_for_preparation"]
    kwargs.update(legacy={"mpc": True, "mpd": True}, loopback=True)
    result = preflight.assess(**kwargs)
    assert result["ready_for_preparation"]
    assert sum(row["status"] == "WARN" for row in result["checks"]) == 3


def test_old_os_python_and_low_disk_block():
    kwargs = inputs()
    kwargs.update(codename="bookworm", python=(3, 11, 9), free_bytes=1024**3)
    result = preflight.assess(**kwargs)
    assert not result["ready_for_preparation"]
    assert {row["check"] for row in result["checks"] if row["status"] == "BLOCK"} == {
        "distribution", "python", "free_space"}


def test_bluetooth_prerequisites_optional():
    kwargs = inputs()
    kwargs["commands"]["pw-cat"] = False
    assert not preflight.assess(**kwargs)["ready_for_preparation"]
    kwargs["bluetooth"] = False
    assert preflight.assess(**kwargs)["ready_for_preparation"]


def test_wrong_arch_and_root_block():
    kwargs = inputs()
    kwargs.update(machine="x86_64", uid=0)
    assert not preflight.assess(**kwargs)["ready_for_preparation"]


def test_ffmpeg_absence_is_not_a_preparation_blocker():
    kwargs = inputs()
    kwargs["commands"]["ffmpeg"] = False
    result = preflight.assess(**kwargs)
    assert result["ready_for_preparation"]
    check = next(row for row in result["checks"] if row["check"] == "optional:ffmpeg")
    assert check["status"] == "PASS"
    assert "prepare audio on server" in check["detail"]
