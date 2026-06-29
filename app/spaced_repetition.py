"""SM-2-lite spaced-repetition scheduler.

A pragmatic subset of the classic SuperMemo-2 algorithm: each card tracks an
ease factor, a repetition count, and an interval in days. A binary
correct/incorrect outcome is mapped to an SM-2 quality score before updating.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

MIN_EASE = 1.3


def _now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class ReviewState:
    repetitions: int = 0
    interval_days: int = 0
    ease: float = 2.5
    due_at: datetime = field(default_factory=_now)
    last_reviewed: datetime | None = None

    def is_due(self, now: datetime | None = None) -> bool:
        return (now or _now()) >= self.due_at


def review(state: ReviewState, correct: bool, *, now: datetime | None = None) -> ReviewState:
    """Return an updated ReviewState after a correct/incorrect answer.

    Quality mapping: correct -> 5, incorrect -> 2 (a lapse). Quality < 3 resets
    the repetition streak and re-queues the card for the same day.
    """
    now = now or _now()
    quality = 5 if correct else 2

    if quality < 3:
        state.repetitions = 0
        state.interval_days = 0
        state.due_at = now  # re-show in this session / today
    else:
        if state.repetitions == 0:
            state.interval_days = 1
        elif state.repetitions == 1:
            state.interval_days = 6
        else:
            state.interval_days = max(1, round(state.interval_days * state.ease))
        state.repetitions += 1
        state.due_at = now + timedelta(days=state.interval_days)

    # Standard SM-2 ease update, floored at MIN_EASE.
    state.ease = max(
        MIN_EASE,
        state.ease + (0.1 - (5 - quality) * (0.08 + (5 - quality) * 0.02)),
    )
    state.last_reviewed = now
    return state
