"""Turn a topic (+ optional grounding material) into trivia questions.

Flow:
  1. If an index is given and the gateway is live, retrieve top-k context.
  2. Ask the LLM Gateway for strict-JSON multiple-choice questions.
  3. Parse + validate into ``Question`` objects.
  4. On any failure (offline, bad JSON, empty), fall back to a deterministic bank
     so the app always returns a usable quiz.

Extension point: free-text questions could be graded back through
``gateway.chat()`` instead of exact-match — see grade_free_text() stub below.
"""

from __future__ import annotations

import json
import logging
import re

from .models import Question, QuizRequest, fingerprint
from .uipath_client import GatewayUnavailable, UiPathGateway

logger = logging.getLogger("trivia.generator")

_SYSTEM = (
    "You are a meticulous trivia question writer for a study app. "
    "You write clear, unambiguous multiple-choice questions with exactly one "
    "correct answer. You always respond with valid JSON and nothing else."
)

_JSON_SCHEMA_HINT = """Respond with a JSON object of this exact shape:
{
  "questions": [
    {
      "prompt": "string - the question",
      "choices": ["string", "string", "string", "string"],
      "correct_index": 0,
      "explanation": "string - why the answer is correct (one sentence)"
    }
  ]
}
Rules:
- Exactly one correct choice; correct_index is its 0-based position.
- 3 to 5 choices per question. No duplicate choices.
- Do not number the choices. Do not add commentary outside the JSON."""


def _user_prompt(req: QuizRequest, context: list[str]) -> str:
    parts = [
        f"Write {req.num_questions} {req.difficulty}-difficulty multiple-choice "
        f"trivia questions about: {req.topic}.",
    ]
    if context:
        joined = "\n\n".join(f"[{i + 1}] {c}" for i, c in enumerate(context))
        parts.append(
            "Base the questions ONLY on the following study material. If the "
            "material does not cover something, do not invent it.\n\n"
            f"STUDY MATERIAL:\n{joined}"
        )
    parts.append(_JSON_SCHEMA_HINT)
    return "\n\n".join(parts)


def _extract_json(text: str) -> dict:
    """Pull a JSON object out of an LLM response, tolerating code fences."""
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
    if fence:
        text = fence.group(1).strip()
    # Fall back to the outermost brace pair.
    if not text.startswith("{"):
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1 and end > start:
            text = text[start : end + 1]
    return json.loads(text)


def _parse_questions(raw: str, req: QuizRequest, source: str | None) -> list[Question]:
    data = _extract_json(raw)
    items = data.get("questions", []) if isinstance(data, dict) else []
    out: list[Question] = []
    for item in items:
        try:
            prompt = str(item["prompt"]).strip()
            choices = [str(c).strip() for c in item["choices"] if str(c).strip()]
            correct = int(item["correct_index"])
            if len(choices) < 2 or not (0 <= correct < len(choices)):
                continue
            out.append(
                Question(
                    id=fingerprint(prompt),
                    prompt=prompt,
                    choices=choices,
                    correct_index=correct,
                    explanation=(str(item.get("explanation")).strip() or None)
                    if item.get("explanation")
                    else None,
                    topic=req.topic,
                    difficulty=req.difficulty,
                    source=source,
                )
            )
        except (KeyError, ValueError, TypeError) as exc:
            logger.debug("skipping malformed question: %s", exc)
            continue
    return out[: req.num_questions]


def _fallback_questions(req: QuizRequest) -> list[Question]:
    """Deterministic placeholder bank so the app works fully offline."""
    out: list[Question] = []
    for i in range(req.num_questions):
        n = i + 1
        prompt = f"[Sample] Question {n} about {req.topic} ({req.difficulty})"
        choices = [
            f"Correct fact about {req.topic} #{n}",
            f"Plausible-but-wrong option A #{n}",
            f"Plausible-but-wrong option B #{n}",
            f"Plausible-but-wrong option C #{n}",
        ]
        out.append(
            Question(
                id=fingerprint(prompt),
                prompt=prompt,
                choices=choices,
                correct_index=0,
                explanation=(
                    "Offline sample question — connect UiPath credentials to "
                    "generate real, grounded questions via the LLM Gateway."
                ),
                topic=req.topic,
                difficulty=req.difficulty,
                source=None,
            )
        )
    return out


def generate_questions(req: QuizRequest, gateway: UiPathGateway) -> tuple[list[Question], bool]:
    """Return (questions, grounded). ``grounded`` is True iff RAG context was used."""
    context: list[str] = []
    grounded = False
    if req.index_name and gateway.available:
        context = gateway.search(req.index_name, req.topic, k=5)
        grounded = bool(context)

    if gateway.available:
        source = (context[0][:200] + "…") if context else None
        try:
            raw = gateway.chat(_SYSTEM, _user_prompt(req, context))
            questions = _parse_questions(raw, req, source)
            if questions:
                return questions, grounded
            logger.warning("LLM returned no usable questions; using fallback")
        except GatewayUnavailable:
            logger.info("gateway unavailable mid-call; using fallback")
        except json.JSONDecodeError as exc:
            logger.warning("could not parse LLM JSON (%s); using fallback", exc)
        except Exception as exc:  # noqa: BLE001
            logger.warning("generation failed (%s); using fallback", exc)

    return _fallback_questions(req), False


def grade_free_text(gateway: UiPathGateway, question: str, expected: str,
                    answer: str) -> bool:  # pragma: no cover - extension point
    """Optional: grade a short free-text answer via the LLM Gateway.

    Not wired into the default multiple-choice loop, but kept here as the
    documented path for adding open-ended questions later.
    """
    if not gateway.available:
        return answer.strip().lower() == expected.strip().lower()
    verdict = gateway.chat(
        "You grade student answers. Reply with only 'YES' or 'NO'.",
        f"Question: {question}\nExpected: {expected}\nStudent: {answer}\n"
        "Is the student's answer correct?",
        max_tokens=3,
        temperature=0.0,
    )
    return verdict.strip().upper().startswith("YES")
