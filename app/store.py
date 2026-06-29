"""In-memory persistence for quiz sessions and review schedules.

Small, thread-safe, single-tenant — enough for a hackathon demo. The surface is
intentionally tiny so it can later be backed by Redis or a UiPath Data Service.
"""

from __future__ import annotations

import threading
from datetime import datetime

from .models import Quiz
from .spaced_repetition import ReviewState


class Store:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._quizzes: dict[str, Quiz] = {}
        # keyed by question fingerprint (Question.id)
        self._reviews: dict[str, ReviewState] = {}
        # remember a human-readable label per fingerprint for the stats view
        self._labels: dict[str, tuple[str, str]] = {}  # id -> (topic, prompt)

    # ---- quizzes ----
    def save_quiz(self, quiz: Quiz) -> None:
        with self._lock:
            self._quizzes[quiz.id] = quiz
            for q in quiz.questions:
                self._labels.setdefault(q.id, (q.topic, q.prompt))

    def get_quiz(self, quiz_id: str) -> Quiz | None:
        with self._lock:
            return self._quizzes.get(quiz_id)

    # ---- review schedule ----
    def get_review(self, question_id: str) -> ReviewState:
        with self._lock:
            return self._reviews.get(question_id) or ReviewState()

    def set_review(self, question_id: str, state: ReviewState) -> None:
        with self._lock:
            self._reviews[question_id] = state

    def all_reviews(self) -> dict[str, ReviewState]:
        with self._lock:
            return dict(self._reviews)

    def label(self, question_id: str) -> tuple[str, str]:
        with self._lock:
            return self._labels.get(question_id, ("", ""))

    def due_count(self, now: datetime | None = None) -> int:
        with self._lock:
            return sum(1 for s in self._reviews.values() if s.is_due(now))
