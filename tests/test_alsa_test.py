"""Only mocked command execution; never open or play a real sound device."""
import importlib.util
from pathlib import Path
from unittest.mock import Mock

import pytest

PATH = Path(__file__).resolve().parents[1] / "tools" / "alsa_test.py"
spec = importlib.util.spec_from_file_location("alsa_test", PATH)
alsa = importlib.util.module_from_spec(spec)
spec.loader.exec_module(alsa)


def test_list_only(monkeypatch):
    run = Mock()
    monkeypatch.setattr(alsa, "run", run)
    monkeypatch.setattr(alsa.shutil, "which", lambda name: name)
    assert alsa.main(["--list"]) == 0
    assert [call.args[0] for call in run.call_args_list] == [
        ["aplay", "-l"], ["arecord", "-l"]]


def test_audio_test_uses_explicit_cards_and_private_temporary_recording(monkeypatch):
    run = Mock()
    monkeypatch.setattr(alsa, "run", run)
    monkeypatch.setattr(alsa, "confirm", Mock())
    alsa.exercise("UACDemoV10", "Audio")
    commands = [call.args[0] for call in run.call_args_list]
    assert [cmd[0] for cmd in commands] == ["amixer", "speaker-test", "arecord", "aplay"]
    assert commands[1][2] == "plughw:CARD=UACDemoV10,DEV=0"
    assert commands[2][2] == "plughw:CARD=Audio,DEV=0"
    assert commands[3][2] == commands[1][2]
    recording = Path(commands[2][-1])
    assert str(recording) == commands[3][-1]
    assert not recording.parent.exists()


def test_declining_first_prompt_does_not_play_or_record(monkeypatch):
    run = Mock()
    monkeypatch.setattr(alsa, "run", run)
    monkeypatch.setattr("builtins.input", lambda message: "n")
    with pytest.raises(RuntimeError):
        alsa.exercise("speaker", "mic")
    run.assert_called_once_with(["amixer", "-c", "speaker", "scontents"])


def test_invalid_card_is_rejected_before_any_command(monkeypatch):
    run = Mock()
    monkeypatch.setattr(alsa, "run", run)
    with pytest.raises(SystemExit) as error:
        alsa.main(["--speaker", "hw:0,0", "--mic", "Audio"])
    assert error.value.code == 2
    run.assert_not_called()
