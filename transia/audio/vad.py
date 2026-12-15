"""Cuts a continuous sound stream into short pieces, so subtitles follow a film without waiting for it to stop.

A piece ends at a pause; after ``soft_s`` seconds any short breath is enough; at ``max_s`` it is cut anyway (films with
music never go silent), at the quietest moment near the end, and what follows starts the next piece."""
from __future__ import annotations

from collections import deque

import numpy as np

from .capture import RATE


class Segmenter:
    """Feed it equal chunks; ``feed`` returns the PCM of a finished utterance, else None."""

    def __init__(self, silence_ms: int = 400, max_s: float = 5.0, min_speech_ms: int = 300, sensitivity: int = 2,
                 chunk_ms: int = 100, soft_s: float = 2.5):
        self.chunk_ms = chunk_ms
        self.silence = max(1, silence_ms // chunk_ms)
        self.max_chunks = max(1, int(max_s * 1000 / chunk_ms))
        self.soft_chunks = max(1, int(soft_s * 1000 / chunk_ms))
        self.min_speech = max(1, min_speech_ms // chunk_ms)
        # 1 = only clear, loud speech ... 3 = also quiet speech
        self.floor_min, self.ratio = {1: (600.0, 3.5), 2: (250.0, 2.5), 3: (90.0, 1.8)}.get(sensitivity, (250.0, 2.5))
        self.noise = 0.0
        self.reset()

    def reset(self) -> None:
        self._pre: deque = deque(maxlen=3)                    # keep the soft start of the first word
        self._buf: list[bytes] = []
        self._levels: list[float] = []
        self._voiced = self._quiet = 0

    def feed(self, chunk: bytes) -> bytes | None:
        samples = np.frombuffer(chunk[: len(chunk) // 2 * 2], np.int16).astype(np.float32)
        level = float(np.sqrt(np.mean(samples * samples))) if samples.size else 0.0
        loud = level > max(self.floor_min, self.noise * self.ratio)
        if not loud:                                          # follow the background slowly upwards, quickly downwards
            self.noise = level if level < self.noise else self.noise * 0.95 + level * 0.05
        if not self._buf:
            if not loud:
                self._pre.append(chunk)
                return None
            self._buf = [*self._pre, chunk]
            self._levels = [0.0] * len(self._pre) + [level]
            self._pre.clear()
            self._voiced, self._quiet = 1, 0
        else:
            self._buf.append(chunk)
            self._levels.append(level)
            if loud:
                self._voiced, self._quiet = self._voiced + 1, 0
            else:
                self._quiet += 1
        length = len(self._buf)
        breath = length >= self.soft_chunks and self._quiet >= 2       # ~200 ms is enough once the piece is long
        if self._quiet >= self.silence or breath:
            return self._take(length)
        if length >= self.max_chunks:
            # no pause at all: cut at the quietest moment of the last third, the rest begins the next piece
            start = max(1, length - max(1, self.max_chunks // 3))
            cut = min(range(start, length), key=lambda i: (self._levels[i], -i)) + 1
            return self._take(cut)
        return None

    def _take(self, cut: int) -> bytes | None:
        out, rest, levels, voiced = b"".join(self._buf[:cut]), self._buf[cut:], self._levels[cut:], self._voiced
        self.reset()
        if rest:
            self._buf, self._levels = rest, levels
            self._voiced = len(rest)
            voiced -= len(rest)
        return out if voiced >= self.min_speech else None


def seconds(pcm: bytes) -> float:
    return len(pcm) / 2 / RATE
