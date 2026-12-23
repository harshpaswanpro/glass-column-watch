"""The fault detector. It compares each sensor now with the same sensor a while ago, using only past readings."""

from __future__ import annotations

import numpy as np


def _mean(total: np.ndarray, start: np.ndarray, end: np.ndarray) -> np.ndarray:
    return (total[end] - total[start]) / (end - start)[:, None]


def changes(value: np.ndarray, moved: np.ndarray, floor: np.ndarray, recent: int, before: int) -> np.ndarray:
    """Two columns per sensor: how far its level has shifted, and how much noisier it has become.

    "Now" is the last `recent` ticks. "A while ago" is the `before` ticks ahead of those. Nothing later than the tick itself is read.
    """
    n = len(value)
    end = np.arange(1, n + 1)
    cut = np.maximum(end - recent, 0)
    old_end = np.maximum(cut, 1)
    old_start = np.maximum(old_end - before, 0)
    zero = np.zeros((1, value.shape[1]))
    level = np.vstack([zero, np.cumsum(value, axis=0)])
    noise = np.vstack([zero, np.cumsum(np.log(moved + floor), axis=0)])
    shift = _mean(level, cut, end) - _mean(level, old_start, old_end)
    shift = np.sign(shift) * np.maximum(np.abs(shift) - floor / 2, 0)
    return np.hstack([shift, _mean(noise, cut, end) - _mean(noise, old_start, old_end)])


def usual_size(normal: np.ndarray, floor: np.ndarray) -> np.ndarray:
    """The change each column stays under 99% of the time in normal running."""
    least = np.concatenate([floor, np.full(len(floor), 0.1)])
    return np.maximum(np.quantile(np.abs(normal), 0.99, axis=0), least)


def score(sized: np.ndarray, agree: int) -> np.ndarray:
    """How large a change at least `agree` columns show together. With 2 or more, one odd reading alone is never enough."""
    return np.partition(np.abs(sized), -agree, axis=1)[:, -agree]


def alarms(scores: np.ndarray, limit: float, hold: int, warm_up: int) -> np.ndarray:
    """True while the score has stayed over the limit for `hold` ticks in a row."""
    over = scores > limit
    over[:warm_up] = False
    return np.convolve(over, np.ones(hold), "full")[: len(over)] >= hold


def spans(mask: np.ndarray) -> list[tuple[int, int]]:
    """Start and end (not included) of every stretch of True."""
    edge = np.flatnonzero(np.diff(np.concatenate([[0], mask.astype(int), [0]])))
    return [(int(a), int(b)) for a, b in zip(edge[::2], edge[1::2], strict=True)]
