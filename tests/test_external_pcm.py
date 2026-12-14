import threading
from unittest.mock import Mock

import numpy as np


def test_close_prevents_stale_callback_and_waits_for_inflight(isolated):
    permit = isolated.load("external_pcm").PlaybackPermit()
    entered = threading.Event()
    release = threading.Event()
    finished = threading.Event()

    def render():
        entered.set()
        assert release.wait(2)

    worker = threading.Thread(target=lambda: permit.dispatch(render))
    worker.start()
    assert entered.wait(2)
    closer = threading.Thread(target=lambda: (permit.close(), finished.set()))
    closer.start()
    try:
        assert not finished.wait(.05)
    finally:
        release.set()
        worker.join(2)
        closer.join(2)
    assert finished.is_set()
    late = Mock()
    assert not permit.dispatch(late)
    late.assert_not_called()


def test_selective_retirement_preserves_new_source_and_queue_accounting(isolated):
    q = isolated.load("playback_queue").PlaybackQueue()
    old, new = object(), object()
    first = ("external_pcm", b"old", None, None, old)
    second = ("external_pcm", b"new", None, None, new)
    q.put(first)
    assert q.get() == first  # in flight, not removed by retirement
    q.put(first)
    q.put(second)
    q.put(b"native")
    assert q.discard_external(old) == 1
    assert q.unfinished_tasks == 3
    q.task_done()
    assert q.get() == second
    q.task_done()
    assert q.get() == b"native"
    q.task_done()
    assert q.unfinished_tasks == 0


def test_worker_drops_retired_pcm_even_with_uame_disabled(audio_module, isolated):
    a = audio_module
    permits = isolated.load("external_pcm")
    old, new = permits.PlaybackPermit(), permits.PlaybackPermit()
    old.close()
    stale, current = Mock(), Mock()
    payload = np.zeros(480, dtype=np.int16).tobytes()
    a.playback_queue.put(("external_pcm", payload, stale, None, old))
    a.playback_queue.put(("external_pcm", payload, current, None, new))
    a.playback_queue.put(None)
    a.playback_worker(40)
    assert a.test_stream.write.call_count == 1
    stale.feed_render.assert_not_called()
    current.feed_render.assert_called_once()
    assert a.playback_queue.unfinished_tasks == 0
