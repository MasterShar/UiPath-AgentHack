import json

from app.models import QuizRequest
from app.question_generator import _extract_json, generate_questions


class FakeGateway:
    """Stand-in for UiPathGateway with scripted chat/search behaviour."""

    def __init__(self, available=True, chat_return="", search_return=None, raise_chat=None):
        self.available = available
        self._chat_return = chat_return
        self._search_return = search_return or []
        self._raise_chat = raise_chat
        self.last_user_prompt = None

    def search(self, index_name, query, k=5):
        return list(self._search_return)

    def chat(self, system, user, **kw):
        self.last_user_prompt = user
        if self._raise_chat:
            raise self._raise_chat
        return self._chat_return


def _valid_payload(n):
    return json.dumps({
        "questions": [
            {
                "prompt": f"What is fact {i}?",
                "choices": ["right", "wrong1", "wrong2"],
                "correct_index": 0,
                "explanation": "because",
            }
            for i in range(n)
        ]
    })


def test_extract_json_handles_code_fences():
    raw = "```json\n{\"questions\": []}\n```"
    assert _extract_json(raw) == {"questions": []}


def test_extract_json_handles_surrounding_prose():
    raw = "Sure! Here you go: {\"questions\": [1]} hope that helps"
    assert _extract_json(raw) == {"questions": [1]}


def test_generate_from_llm():
    gw = FakeGateway(chat_return=_valid_payload(3))
    req = QuizRequest(topic="Python", num_questions=3)
    questions, grounded = generate_questions(req, gw)
    assert len(questions) == 3
    assert grounded is False
    assert all(q.topic == "Python" for q in questions)
    assert questions[0].correct_index == 0


def test_grounded_when_context_present():
    gw = FakeGateway(chat_return=_valid_payload(2), search_return=["a chunk of notes"])
    req = QuizRequest(topic="X", num_questions=2, index_name="notes")
    questions, grounded = generate_questions(req, gw)
    assert grounded is True
    assert "STUDY MATERIAL" in gw.last_user_prompt
    assert questions[0].source is not None


def test_offline_falls_back():
    gw = FakeGateway(available=False)
    req = QuizRequest(topic="History", num_questions=4)
    questions, grounded = generate_questions(req, gw)
    assert len(questions) == 4
    assert grounded is False
    assert questions[0].correct_index == 0  # sample bank: first choice correct


def test_bad_json_falls_back():
    gw = FakeGateway(chat_return="not json at all")
    req = QuizRequest(topic="Z", num_questions=2)
    questions, _ = generate_questions(req, gw)
    assert len(questions) == 2  # fallback bank kicked in


def test_chat_exception_falls_back():
    gw = FakeGateway(raise_chat=RuntimeError("boom"))
    req = QuizRequest(topic="Z", num_questions=2)
    questions, _ = generate_questions(req, gw)
    assert len(questions) == 2


def test_respects_num_questions_cap():
    gw = FakeGateway(chat_return=_valid_payload(10))
    req = QuizRequest(topic="Q", num_questions=3)
    questions, _ = generate_questions(req, gw)
    assert len(questions) == 3
