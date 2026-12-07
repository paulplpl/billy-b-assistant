"""Native literal SAY lifecycle with synthetic PCM and no hardware or provider."""
import asyncio
import sys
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
    r.queue.put.assert_called_once_with(("tts", b"\x00\x00", 7))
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
