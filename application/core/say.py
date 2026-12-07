from typing import Literal


def _strip_outer_quotes(text: str) -> str:
    s = text.strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in ('"', "'"):
        inner = s[1:-1].strip()
        if inner:
            return inner
    return s


def _classify_kind(text: str) -> tuple[Literal["prompt", "literal", "raw"], str]:
    s = text.strip()
    if s.startswith("{{") and s.endswith("}}"):
        return "prompt", s[2:-2].strip()
    return "literal", _strip_outer_quotes(s)


async def say(text: str, *, interactive: bool | None = None):
    # 🔁 Lazy import to avoid: session -> mqtt -> say -> session
    import asyncio

    from . import audio, button
    from .logger import logger
    from .movements import stop_all_motors
    from .bluetooth import mode as bluetooth_mode
    from .config import CHUNK_MS, REALTIME_AI_PROVIDER, TEXT_ONLY_MODE
    from .persona_manager import persona_manager
    from .providers.realtime import voice_provider_registry

    if bluetooth_mode.active():
        # Both branches below reach the audio hardware: the literal fast path
        # puts a clip straight onto the playback queue a call is rendering
        # through, and the conversational path opens the microphone a call is
        # holding. This is the entry point furthest from core.button, and the
        # easiest to forget.
        from .logger import logger

        logger.info("Ignoring SAY: Bluetooth audio owns the speaker and mic.", "🔕")
        return

    if REALTIME_AI_PROVIDER == "home-assistant":
        # Billy has no voice of its own here; Home Assistant speaks through
        # the assist_satellite.announce action instead.
        from .logger import logger

        logger.info(
            "Ignoring SAY: with Home Assistant as voice provider, use "
            "assist_satellite.announce.",
            "🔕",
        )
        return

    kind, cleaned = _classify_kind(text)

    # Literal MQTT "say" should default to one-shot announcement unless
    # explicitly forced interactive.
    if interactive is None and kind == "literal":
        interactive = False
    if kind == "literal" and interactive is False:
        from .logger import logger

        logger.info("SAY mode: direct literal TTS (no conversational session).", "🗣️")
    else:
        from .logger import logger

        logger.info(
            f"SAY mode: conversational session (kind={kind}, interactive={interactive}).",
            "🗣️",
        )

    # The literal path uses the existing output worker without ever opening
    # an AI conversation or microphone. Hold native session admission until
    # the final PCM write is accounted for, not merely until it is queued.
    if kind == "literal" and interactive is False:
        if TEXT_ONLY_MODE:
            logger.info("Ignoring literal SAY in text-only mode.")
            return
        if not await asyncio.to_thread(button.begin_literal_announcement):
            logger.info("Ignoring literal SAY: audio path is busy.")
            return
        try:
            await audio.playback_queue.wait(timeout=3.0, cancelled=button.announcement_cancelled)
            with audio._media_admission_lock:
                if button.announcement_cancelled():
                    return
                stop_all_motors()
                audio.clear_pending_motion()
                audio.ensure_playback_worker_started(CHUNK_MS)
                audio.playback_done_event.set()
            provider = voice_provider_registry.get_provider(REALTIME_AI_PROVIDER)
            voice = persona_manager.get_current_persona_voice()
            clip = await asyncio.wait_for(
                provider.generate_audio_clip(
                    prompt=cleaned,
                    voice=voice,
                    instructions=(
                        "Speak the provided text exactly as written, with no added words "
                        "before or after."
                    ),
                    strict_literal=True,
                ),
                timeout=30.0,
            )
            if not isinstance(clip, bytes) or not clip or len(clip) % 2:
                raise ValueError("Literal SAY did not return valid mono int16 PCM")
            from .mqtt import mqtt_publish

            with audio._media_admission_lock:
                if button.announcement_cancelled():
                    return
                mqtt_publish("billy/state", "speaking")
                generation = audio.begin_aec_playback_generation()
                audio.playback_queue.put(("announcement", clip, generation))
            await audio.playback_queue.wait(cancelled=button.announcement_cancelled)
        finally:
            try:
                # A displaced announcement must never flush its successor's
                # PCM or stop its motors. The BT takeover owns that cleanup.
                with audio._media_admission_lock:
                    displaced = button.announcement_displaced()
                    if not displaced:
                        audio.stop_playback()
                        stop_all_motors()
                if not displaced:
                    try:
                        await audio.playback_queue.wait(
                            timeout=3.0, cancelled=button.announcement_displaced
                        )
                    except (TimeoutError, audio.PlaybackError):
                        logger.warning("Announcement output did not drain cleanly.")
                    with audio._media_admission_lock:
                        if not button.announcement_displaced():
                            stop_all_motors()
            finally:
                button.finish_literal_announcement()
        return

    # Interactive requests use the tracked native session path, so later
    # literal announcements can stop them just like button/MQTT Listen sessions.
    button.request_session_start(
        "mqtt-say",
        opening={"text": cleaned, "kind": kind, "interactive": interactive},
    )
