"""FastAPI service: generate quizzes, grade answers, schedule reviews.

Run:
    uvicorn app.main:app --reload     # http://127.0.0.1:8000
"""

from __future__ import annotations

import logging
import uuid
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .config import get_settings
from .models import (
    AnswerResult,
    AnswerSubmission,
    DueCard,
    QuestionPublic,
    Quiz,
    QuizPublic,
    QuizRequest,
    StatsResponse,
)
from .question_generator import generate_questions
from .spaced_repetition import review
from .store import Store
from .uipath_client import UiPathGateway

logging.basicConfig(level=logging.INFO)

app = FastAPI(title="Trivia Study App", version="0.1.0")

STATIC_DIR = Path(__file__).parent / "static"

# Singletons. Constructed lazily-ish here so import stays cheap and testable.
gateway = UiPathGateway()
store = Store()


@app.get("/api/health")
def health() -> dict:
    s = get_settings()
    return {
        "status": "ok",
        "gateway": gateway.status,
        "default_index": s.default_index,
    }


@app.post("/api/quiz", response_model=QuizPublic)
def create_quiz(req: QuizRequest) -> QuizPublic:
    # Fall back to the configured default index when the client omits one.
    if req.index_name is None:
        req = req.model_copy(update={"index_name": get_settings().default_index})

    questions, grounded = generate_questions(req, gateway)
    if not questions:
        raise HTTPException(status_code=502, detail="Could not generate questions")

    quiz = Quiz(
        id=uuid.uuid4().hex[:12],
        topic=req.topic,
        difficulty=req.difficulty,
        grounded=grounded,
        questions=questions,
    )
    store.save_quiz(quiz)
    return QuizPublic.from_quiz(quiz)


@app.get("/api/quiz/{quiz_id}", response_model=QuizPublic)
def get_quiz(quiz_id: str) -> QuizPublic:
    quiz = store.get_quiz(quiz_id)
    if quiz is None:
        raise HTTPException(status_code=404, detail="Quiz not found")
    return QuizPublic.from_quiz(quiz)


@app.post("/api/quiz/{quiz_id}/answer", response_model=AnswerResult)
def answer_quiz(quiz_id: str, submission: AnswerSubmission) -> AnswerResult:
    quiz = store.get_quiz(quiz_id)
    if quiz is None:
        raise HTTPException(status_code=404, detail="Quiz not found")

    question = next((q for q in quiz.questions if q.id == submission.question_id), None)
    if question is None:
        raise HTTPException(status_code=404, detail="Question not in this quiz")
    if submission.choice_index >= len(question.choices):
        raise HTTPException(status_code=422, detail="choice_index out of range")

    correct = submission.choice_index == question.correct_index

    # Update spaced-repetition schedule for this question's fingerprint.
    state = review(store.get_review(question.id), correct)
    store.set_review(question.id, state)

    # Update quiz progress.
    quiz.answered += 1
    if correct:
        quiz.correct_count += 1
    quiz.current_index = min(quiz.current_index + 1, len(quiz.questions))
    quiz.completed = quiz.answered >= len(quiz.questions)
    store.save_quiz(quiz)

    next_q = None
    if not quiz.completed and quiz.current_index < len(quiz.questions):
        next_q = QuestionPublic.from_question(quiz.questions[quiz.current_index])

    return AnswerResult(
        correct=correct,
        correct_index=question.correct_index,
        explanation=question.explanation,
        score=f"{quiz.correct_count}/{quiz.answered}",
        completed=quiz.completed,
        next_question=next_q,
    )


@app.get("/api/stats", response_model=StatsResponse)
def stats() -> StatsResponse:
    reviews = store.all_reviews()
    due_cards: list[DueCard] = []
    for qid, state in reviews.items():
        if state.is_due():
            topic, prompt = store.label(qid)
            due_cards.append(
                DueCard(
                    question_id=qid,
                    topic=topic,
                    prompt=prompt,
                    due_at=state.due_at,
                    repetitions=state.repetitions,
                    interval_days=state.interval_days,
                )
            )
    due_cards.sort(key=lambda c: c.due_at)
    return StatsResponse(
        total_tracked=len(reviews),
        due_now=len(due_cards),
        due_cards=due_cards,
    )


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


# Serve the rest of the static assets (only index.html today).
if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
