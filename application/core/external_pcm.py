"""Generation-scoped output permission for shared external PCM producers."""
import threading


class PlaybackPermit:
    """One producer generation. Retire before releasing playback ownership.

    Closing waits for an already executing render callback to finish; no
    network operation is performed inside the lock. A queued block can
    never render after close returns, including with UAME disabled.
    """
    def __init__(self):
        self._lock = threading.Lock()
        self._closed = threading.Event()

    @property
    def closed(self):
        return self._closed.is_set()

    def dispatch(self, render):
        with self._lock:
            if self.closed:
                return False
            render()
            return True

    def close(self):
        self._closed.set()
        with self._lock:
            pass
