from datetime import datetime, timedelta, timezone

from app.spaced_repetition import MIN_EASE, ReviewState, review


def test_first_correct_schedules_one_day():
    s = review(ReviewState(), correct=True)
    assert s.repetitions == 1
    assert s.interval_days == 1
    assert s.ease > 2.5  # quality 5 nudges ease up


def test_growing_intervals_on_streak():
    s = ReviewState()
    s = review(s, True)   # -> 1 day, reps 1
    s = review(s, True)   # -> 6 days, reps 2
    assert s.interval_days == 6
    s = review(s, True)   # -> 6 * ease, reps 3
    assert s.interval_days >= 6
    assert s.repetitions == 3


def test_incorrect_resets_and_requeues_today():
    s = ReviewState(repetitions=4, interval_days=30, ease=2.6)
    now = datetime.now(timezone.utc)
    s = review(s, False, now=now)
    assert s.repetitions == 0
    assert s.interval_days == 0
    assert s.is_due(now)            # due immediately again
    assert s.ease >= MIN_EASE


def test_ease_never_below_floor():
    s = ReviewState(ease=1.3)
    for _ in range(10):
        s = review(s, False)
    assert s.ease >= MIN_EASE


def test_is_due_future():
    future = datetime.now(timezone.utc) + timedelta(days=5)
    s = ReviewState(due_at=future)
    assert not s.is_due()
