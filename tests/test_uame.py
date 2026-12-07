import numpy as np
import pytest


def tone(rate, frequency, seconds, gain=0.35):
    return (gain * 32767 * np.sin(2 * np.pi * frequency *
            np.arange(int(rate * seconds)) / rate)).astype(np.int16)


@pytest.mark.parametrize("rate", [24000, 48000])
def test_mixed_bands_and_silence(isolated, rate):
    m = isolated.load("uame")
    a = m.MotionAnalyzer(rate)
    zero = a.process(np.zeros(rate // 4, dtype=np.int16))
    assert not zero.tail and not zero.head
    low = a.process(tone(rate, 75, .25))
    assert low.tail and not low.head
    a.reset()
    body = a.process(tone(rate, 200, .25))
    assert body.head and not body.tail
    a.reset()
    vocal = a.process(tone(rate, 1000, .25))
    assert not vocal.tail and not vocal.head
    assert np.sqrt(np.mean(vocal.voice.astype(float)**2)) > 5000


def test_session_close_blocks_stale_motion(isolated):
    m = isolated.load("uame")
    session = m.MotionSession(48000)
    seen = []
    assert session.dispatch(tone(48000, 75, .1), seen.append)
    session.close()
    assert not session.dispatch(tone(48000, 75, .1), seen.append)
    assert len(seen) == 1


def test_disabled_by_default(isolated, monkeypatch):
    m = isolated.load("uame")
    monkeypatch.delenv("MIXED_AUDIO_VISUALIZER_ENABLED", raising=False)
    assert not m.enabled()
    monkeypatch.setenv("MIXED_AUDIO_VISUALIZER_ENABLED", "true")
    assert m.enabled()
