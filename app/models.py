"""Pydantic schemas shared by the API and the generator."""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field, field_validator

Difficulty = Literal["easy", "medium", "hard"]


def _now() -> datetime:
    return datetime.now(timezone.utc)


def fingerprint(prompt: str) -> str:
    """Stable id for a question's *content*, so the same question shares one
    spaced-repetition schedule across quizzes."""
    return hashlib.sha256(prompt.strip().lower().encode("utf-8")).hexdigest()[:16]


class Question(BaseModel):
    id: str
    prompt: str
    choices: list[str] = Field(min_length=2, max_length=6)
    correct_index: int
    explanation: str | None = None
    topic: str
    difficulty: Difficulty = "medium"
    # Optional RAG provenance: a short snippet of the grounding source.
    source: str | None = None

    @field_validator("correct_index")
    @classmethod
    def _index_in_range(cls, v: int, info):
        choices = info.data.get("choices") or []
        if choices and not (0 <= v < len(choices)):
            raise ValueError("correct_index out of range for choices")
        return v


class QuizRequest(BaseModel):
    topic: str = Field(min_length=1, max_length=200)
    num_questions: int = Field(default=5, ge=1, le=50)
    difficulty: Difficulty = "medium"
    # Context Grounding index name to ground questions on (RAG). Optional.
    index_name: str | None = None


class Quiz(BaseModel):
    id: str
    topic: str
    difficulty: Difficulty
    grounded: bool
    questions: list[Question]
    current_index: int = 0
    correct_count: int = 0
    answered: int = 0
    completed: bool = False
    created_at: datetime = Field(default_factory=_now)


class AnswerSubmission(BaseModel):
    question_id: str
    choice_index: int = Field(ge=0)


class AnswerResult(BaseModel):
    correct: bool
    correct_index: int
    explanation: str | None
    score: str  # e.g. "3/5"
    completed: bool
    next_question: "QuestionPublic | None" = None


class DueCard(BaseModel):
    question_id: str
    topic: str
    prompt: str
    due_at: datetime
    repetitions: int
    interval_days: int


class StatsResponse(BaseModel):
    total_tracked: int
    due_now: int
    due_cards: list[DueCard]


# What the client sees: a quiz without leaking answers.
class QuestionPublic(BaseModel):
    id: str
    prompt: str
    choices: list[str]
    topic: str
    difficulty: Difficulty
    source: str | None = None

    @classmethod
    def from_question(cls, q: Question) -> "QuestionPublic":
        return cls(
            id=q.id,
            prompt=q.prompt,
            choices=q.choices,
            topic=q.topic,
            difficulty=q.difficulty,
            source=q.source,
        )


class QuizPublic(BaseModel):
    id: str
    topic: str
    difficulty: Difficulty
    grounded: bool
    num_questions: int
    questions: list[QuestionPublic]

    @classmethod
    def from_quiz(cls, quiz: Quiz) -> "QuizPublic":
        return cls(
            id=quiz.id,
            topic=quiz.topic,
            difficulty=quiz.difficulty,
            grounded=quiz.grounded,
            num_questions=len(quiz.questions),
            questions=[QuestionPublic.from_question(q) for q in quiz.questions],
        )


# Resolve the forward reference to QuestionPublic in AnswerResult.
AnswerResult.model_rebuild()
