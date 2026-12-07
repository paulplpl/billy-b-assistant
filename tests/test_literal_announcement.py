"""Native literal SAY lifecycle with synthetic PCM and no hardware or provider."""
import asyncio
import sys
import threading
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest


@pytest.fixture
def say_runtime(isolated, monkeypatch):
    config = isolated.config
    config.REALTIME_AI_PROVIDER = "openai"
    events = []
    button = SimpleNamespace(
        begin_literal_announcement=Mock(side_effect=lambda: events.append("stop-old") or True),
        announcement_cancelled=Mock(return_value=False),
        announcement_displaced=Mock(return_value=False),
        finish_literal_announcement=Mock(side_effect=lambda: events.append("release")),
        request_session_start=Mock(),
    )
    queue = SimpleNamespace(
        wait=AsyncMock(side_effect=lambda **kwargs: events.append("drain") or True),
        put=Mock(side_effect=lambda item: events.append("enqueue")),
    )
    audio = SimpleNamespace(
        playback_queue=queue, PlaybackError=RuntimeError,
        _media_admission_lock=threading.Lock(), clear_pending_motion=Mock(),
        stop_playback=Mock(side_effect=lambda: events.append("flush")),
        ensure_playback_worker_started=Mock(), playback_done_event=Mock(),
        begin_aec_playback_generation=Mock(return_value=7),
    )
    provider = SimpleNamespace(generate_audio_clip=AsyncMock(return_value=b"\x00\x00"))
    stop = Mock(side_effect=lambda: events.append("stop-motors"))
    modules = {
        "audio": audio, "button": button,
        "bluetooth": SimpleNamespace(mode=SimpleNamespace(active=lambda: False)),
        "movements": SimpleNamespace(stop_all_motors=stop),
        "persona_manager": SimpleNamespace(persona_manager=SimpleNamespace(get_current_persona_voice=lambda: "test")),
        "providers.realtime": SimpleNamespace(voice_provider_registry=SimpleNamespace(get_provider=lambda name: provider)),
        "mqtt": SimpleNamespace(mqtt_publish=Mock()),
    }
    for name, module in modules.items():
        monkeypatch.setitem(sys.modules, "isolated_core." + name, module)
        if "." not in name:
            monkeypatch.setattr(isolated.package, name, module, raising=False)
    say = isolated.load("say").say
    return SimpleNamespace(say=say, button=button, audio=audio, provider=provider,
                           stop=stop, queue=queue, events=events)


def test_literal_drains_previous_audio_and_holds_owner_until_complete(say_runtime):
    r = say_runtime
    asyncio.run(r.say("Test", interactive=False))
    assert r.events == ["stop-old", "drain", "stop-motors", "enqueue", "drain",
                        "flush", "stop-motors", "drain", "stop-motors", "release"]
    r.queue.put.assert_called_once_with(("announcement", b"\x00\x00", 7))
    r.button.request_session_start.assert_not_called()
    assert r.provider.generate_audio_clip.call_args.kwargs["strict_literal"] is True


def test_literal_does_not_play_if_old_session_cannot_stop(say_runtime):
    r = say_runtime
    r.button.begin_literal_announcement.side_effect = None
    r.button.begin_literal_announcement.return_value = False
    asyncio.run(r.say("Test"))
    r.queue.put.assert_not_called()
    r.provider.generate_audio_clip.assert_not_awaited()
    r.button.finish_literal_announcement.assert_not_called()


def test_literal_failure_releases_ownership(say_runtime):
    r = say_runtime
    r.provider.generate_audio_clip.side_effect = RuntimeError("provider failure")
    with pytest.raises(RuntimeError, match="provider failure"):
        asyncio.run(r.say("Test"))
    r.queue.put.assert_not_called()
    r.button.finish_literal_announcement.assert_called_once()
    r.stop.assert_called()


def test_takeover_during_generation_does_not_flush_new_owner(say_runtime):
    r = say_runtime
    async def generate(**kwargs):
        r.button.announcement_cancelled.return_value = True
        r.button.announcement_displaced.return_value = True
        return b"\x00\x00"
    r.provider.generate_audio_clip.side_effect = generate
    asyncio.run(r.say("Test"))
    r.queue.put.assert_not_called()
    r.audio.stop_playback.assert_not_called()
    r.button.finish_literal_announcement.assert_called_once()


def test_interactive_say_uses_tracked_session(say_runtime):
    r = say_runtime
    asyncio.run(r.say("Test", interactive=True))
    r.button.request_session_start.assert_called_once_with(
        "mqtt-say", opening={"text": "Test", "kind": "literal", "interactive": True}
    )
    r.queue.put.assert_not_called()


def test_native_reservation_stops_old_session_and_blocks_new_owner():
    from conftest import definitions
    old_thread = Mock()
    old_thread.is_alive.return_value = True
    old_mic = SimpleNamespace(mic_running=True)
    start_lock = threading.Lock()
    start_lock.acquire()
    audio = SimpleNamespace(
        _media_admission_lock=threading.Lock(),
        announcement_active=threading.Event(), song_mode=False,
        stop_playback=Mock(),
    )
    def stop(source):
        assert audio.announcement_active.is_set()
        old_thread.is_alive.return_value = False
        old_mic.mic_running = False
        start_lock.release()
    namespace = dict(
        audio=audio, session_thread=old_thread,
        session_instance=SimpleNamespace(mic_manager=old_mic),
        _session_start_lock=start_lock, _shutdown_requested=threading.Event(),
        _announcement_cancel=threading.Event(), _announcement_displaced=threading.Event(),
        bluetooth_mode=SimpleNamespace(active=lambda: False),
        request_session_stop=Mock(side_effect=stop),
        _pause_wakeword_listener=Mock(), _resume_wakeword_listener=Mock(),
        resume_after_takeover=Mock(), stop_all_motors=Mock(), logger=Mock(),
    )
    ops = definitions("application/core/button.py", [
        "announcement_in_progress", "announcement_cancelled", "announcement_displaced",
        "begin_literal_announcement", "finish_literal_announcement",
    ], namespace)
    assert ops.begin_literal_announcement()
    namespace["request_session_stop"].assert_called_once_with("mqtt-announcement")
    assert start_lock.locked() and audio.announcement_active.is_set()
    assert not ops.begin_literal_announcement()
    ops.finish_literal_announcement()
    assert not start_lock.locked() and not audio.announcement_active.is_set()
    namespace["resume_after_takeover"].assert_called_once()


def test_native_reservation_fails_closed_when_session_thread_survives():
    from conftest import definitions
    audio = SimpleNamespace(
        _media_admission_lock=threading.Lock(),
        announcement_active=threading.Event(), song_mode=False,
        stop_playback=Mock(),
    )
    namespace = dict(
        audio=audio, session_thread=Mock(is_alive=lambda: True),
        session_instance=SimpleNamespace(mic_manager=SimpleNamespace(mic_running=True)),
        _session_start_lock=threading.Lock(), _shutdown_requested=threading.Event(),
        _announcement_cancel=threading.Event(), _announcement_displaced=threading.Event(),
        bluetooth_mode=SimpleNamespace(active=lambda: False),
        request_session_stop=Mock(), _pause_wakeword_listener=Mock(),
        _resume_wakeword_listener=Mock(), stop_all_motors=Mock(), logger=Mock(),
    )
    ops = definitions("application/core/button.py", [
        "announcement_in_progress", "announcement_cancelled", "begin_literal_announcement",
    ], namespace)
    assert not ops.begin_literal_announcement()
    assert not audio.announcement_active.is_set()
    audio.stop_playback.assert_not_called()
    namespace["_resume_wakeword_listener"].assert_not_called()
