"""Timestamped PCM ingress buffer for the optional Sendspin player.

No transport, GPIO, audio hardware, or dependency on aiosendspin. The producer
must convert server timestamps to the same monotonic clock used by pop_due.
The caller must clear this buffer on stream reset, ownership loss or disconnect.
"""
import heapq


class TimestampedPCMBuffer:
    def __init__(self, max_bytes=2 * 1024 * 1024, max_late_us=100_000):
        if max_bytes <= 0 or max_late_us < 0:
            raise ValueError("Invalid buffer bounds")
        self.max_bytes = max_bytes
        self.max_late_us = max_late_us
        self.clear()
        self.dropped = 0

    def clear(self):
        self._heap = []
        self._size = self._seq = 0

    @property
    def size(self):
        return self._size

    def push(self, timestamp_us, pcm, now_us):
        if not pcm or len(pcm) % 4:
            raise ValueError("Expected interleaved 48 kHz stereo s16 PCM")
        if timestamp_us < now_us - self.max_late_us or self._size + len(pcm) > self.max_bytes:
            self.dropped += 1
            return False
        self._seq += 1
        heapq.heappush(self._heap, (timestamp_us, self._seq, bytes(pcm)))
        self._size += len(pcm)
        return True

    def pop_due(self, now_us):
        while self._heap and self._heap[0][0] <= now_us:
            timestamp, _, pcm = heapq.heappop(self._heap)
            self._size -= len(pcm)
            if timestamp < now_us - self.max_late_us:
                self.dropped += 1
                continue
            return timestamp, pcm
        return None
