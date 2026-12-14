"""Hardware-free, source-independent mixed PCM analysis (C05)."""
from dataclasses import dataclass
import os
import threading

import numpy as np
from scipy.signal import butter, sosfilt


def enabled():
    return os.getenv("MIXED_AUDIO_VISUALIZER_ENABLED", "false").lower() == "true"


@dataclass(frozen=True)
class MotionFrame:
    voice: np.ndarray
    tail: bool = False
    head: bool = False


class MotionAnalyzer:
    """42.7 ms Hann FFT, half overlap, stateful speech-band filtering."""

    def __init__(self, rate=48000):
        if rate not in (24000, 48000):
            raise ValueError("UAME requires 24 or 48 kHz")
        self.rate = rate
        self.window = rate * 2048 // 48000
        self.hop = self.window // 2
        self.hann = np.hanning(self.window)
        hz = np.fft.rfftfreq(self.window, 1 / rate)
        self.bass = (hz >= 40) & (hz < 120)
        self.body = (hz >= 120) & (hz < 300)
        self.sos = butter(4, (300, 3400), btype="band", fs=rate, output="sos")
        self.reset()

    def reset(self):
        self.pending = np.empty(0)
        self.zi = np.zeros((self.sos.shape[0], 2))
        self.bass_floor = self.body_floor = 0.003
        self.previous_bass = 0.0
        self.body_frames = self.position = 0
        self.last_tail = -self.rate
        self.last_head = -3 * self.rate

    def process(self, pcm):
        samples = np.asarray(pcm)
        if samples.ndim != 1 or samples.dtype != np.int16:
            raise ValueError("UAME expects mono int16 PCM")
        if not samples.size:
            return MotionFrame(samples.copy())
        voice, self.zi = sosfilt(self.sos, samples.astype(float), zi=self.zi)
        voice = np.clip(voice, -32768, 32767).astype(np.int16)
        self.pending = np.concatenate((self.pending, samples / 32768.0))
        tail = head = False
        while self.pending.size >= self.window:
            block = self.pending[:self.window]
            self.pending = self.pending[self.hop:]
            self.position += self.hop
            power = abs(np.fft.rfft(block * self.hann)) ** 2
            scale = 2 / self.hann.sum() ** 2
            bass = float(np.sqrt(power[self.bass].sum() * scale))
            body = float(np.sqrt(power[self.body].sum() * scale))
            audible = float(np.sqrt(np.mean(block ** 2))) >= 0.003
            if (audible and bass > max(0.012, 2 * self.bass_floor)
                    and bass > self.previous_bass * 1.35 + 0.003
                    and self.position - self.last_tail >= 0.35 * self.rate):
                tail = True
                self.last_tail = self.position
            if audible and body > max(0.014, 1.8 * self.body_floor) and body > 1.2 * bass:
                self.body_frames += 1
            else:
                self.body_frames = 0
            if self.body_frames >= 4 and self.position - self.last_head >= 3 * self.rate:
                head = True
                self.last_head = self.position
                self.body_frames = 0
            self.bass_floor = 0.97 * self.bass_floor + 0.03 * bass
            self.body_floor = 0.97 * self.body_floor + 0.03 * body
            self.previous_bass = bass
        return MotionFrame(voice, tail and not head, head)


class MotionSession:
    """One source generation. Closing serializes with the motion dispatch."""
    def __init__(self, rate):
        self.analyzer = MotionAnalyzer(rate)
        self.lock = threading.RLock()
        self.closed = False

    def dispatch(self, pcm, callback):
        with self.lock:
            if self.closed:
                return False
            callback(self.analyzer.process(pcm))
            return True

    def close(self):
        with self.lock:
            self.closed = True
