"""End-to-end API tests. Run fully offline: with no UIPATH_* credentials the
gateway is unavailable and the generator serves its deterministic fallback bank,
whose first choice is always correct — so we can script answers deterministically.
"""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health():
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    assert "gateway" in r.json()


def test_create_quiz_and_hide_answers():
    r = client.post("/api/quiz", json={"topic": "Geography", "num_questions": 3})
    assert r.status_code == 200
    data = r.json()
    assert data["num_questions"] == 3
    assert len(data["questions"]) == 3
    # answers must not leak to the client
    q = data["questions"][0]
    assert "correct_index" not in q
    assert "id" in q and "choices" in q


def test_full_quiz_flow_all_correct():
    r = client.post("/api/quiz", json={"topic": "Science", "num_questions": 2})
    quiz = r.json()
    qid = quiz["id"]

    results = []
    for q in quiz["questions"]:
        ans = client.post(
            f"/api/quiz/{qid}/answer",
            json={"question_id": q["id"], "choice_index": 0},  # fallback: 0 is correct
        )
        assert ans.status_code == 200
        results.append(ans.json())

    assert results[0]["correct"] is True
    assert results[-1]["completed"] is True
    assert results[-1]["score"] == "2/2"


def test_wrong_answer_reports_correct_index():
    r = client.post("/api/quiz", json={"topic": "Math", "num_questions": 1})
    quiz = r.json()
    q = quiz["questions"][0]
    ans = client.post(
        f"/api/quiz/{quiz['id']}/answer",
        json={"question_id": q["id"], "choice_index": 1},  # wrong
    ).json()
    assert ans["correct"] is False
    assert ans["correct_index"] == 0
    assert ans["completed"] is True


def test_unknown_quiz_404():
    r = client.post(
        "/api/quiz/nope/answer", json={"question_id": "x", "choice_index": 0}
    )
    assert r.status_code == 404


def test_stats_lists_due_after_wrong_answer():
    r = client.post("/api/quiz", json={"topic": "DueTopic", "num_questions": 1})
    quiz = r.json()
    q = quiz["questions"][0]
    client.post(
        f"/api/quiz/{quiz['id']}/answer",
        json={"question_id": q["id"], "choice_index": 1},  # wrong -> due now
    )
    stats = client.get("/api/stats").json()
    assert stats["due_now"] >= 1
    assert any(c["question_id"] == q["id"] for c in stats["due_cards"])


def test_index_served():
    r = client.get("/")
    assert r.status_code == 200
    assert "Trivia Study App" in r.text
