"""Thin wrapper over the UiPath Automation Cloud SDK.

Exposes exactly what the trivia app needs — ``chat()`` (LLM Gateway) and
``search()`` (Context Grounding / RAG) — and **degrades gracefully** when the
SDK or credentials are unavailable: ``available`` becomes ``False`` and callers
fall back to offline behaviour. This is what lets the app and the test-suite run
anywhere without touching cloud.uipath.com.
"""

from __future__ import annotations

import logging

from .config import Settings, get_settings

logger = logging.getLogger("trivia.uipath")


class UiPathGateway:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self._sdk = None
        self._chat_models = None
        self.available = False
        self._init_reason = "not initialised"
        self._try_init()

    def _try_init(self) -> None:
        if not self.settings.has_credentials:
            self._init_reason = "missing UIPATH_URL / UIPATH_ACCESS_TOKEN"
            logger.info("UiPath gateway offline: %s", self._init_reason)
            return
        try:
            from uipath.platform import UiPath  # type: ignore
            from uipath.platform.chat import ChatModels  # type: ignore
        except ModuleNotFoundError:
            self._init_reason = "uipath SDK not installed"
            logger.info("UiPath gateway offline: %s", self._init_reason)
            return
        try:
            self._sdk = UiPath()  # reads UIPATH_URL + UIPATH_ACCESS_TOKEN
            self._chat_models = ChatModels
            self.available = True
            self._init_reason = "ok"
            logger.info("UiPath gateway connected to %s", self.settings.uipath_url)
        except Exception as exc:  # noqa: BLE001 - never crash app startup
            self._init_reason = f"{type(exc).__name__}: {exc}"
            logger.warning("UiPath gateway init failed: %s", self._init_reason)

    @property
    def status(self) -> dict:
        return {
            "available": self.available,
            "reason": self._init_reason,
            "model": self.settings.model,
            "url": self.settings.uipath_url,
        }

    def _resolve_model(self) -> object:
        """Map the configured model name to a ChatModels enum member if one
        matches; otherwise pass the raw string through (the SDK accepts both)."""
        name = self.settings.model
        if self._chat_models is None:
            return name
        attr = name.replace("-", "_").replace(".", "_")
        return getattr(self._chat_models, attr, name)

    def chat(self, system: str, user: str, *, max_tokens: int = 1500,
             temperature: float = 0.4) -> str:
        """Single-turn chat completion through the LLM Gateway. Returns text."""
        if not self.available or self._sdk is None:
            raise GatewayUnavailable(self._init_reason)
        resp = self._sdk.llm.chat_completions(
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            model=self._resolve_model(),
            max_tokens=max_tokens,
            temperature=temperature,
        )
        return resp.choices[0].message.content or ""

    def search(self, index_name: str, query: str, k: int = 5) -> list[str]:
        """Top-k Context Grounding snippets for ``query``. Empty list on any
        failure — RAG is best-effort and must never break generation."""
        if not self.available or self._sdk is None:
            return []
        try:
            hits = self._sdk.context_grounding.search(
                name=index_name, query=query, number_of_results=k
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("Context Grounding search failed: %s", exc)
            return []
        snippets: list[str] = []
        for hit in _as_list(hits):
            text = getattr(hit, "content", None) or str(hit)
            text = " ".join(text.split())
            if text:
                snippets.append(text[:800])
        return snippets


class GatewayUnavailable(RuntimeError):
    """Raised when an LLM call is attempted but the gateway is offline."""


def _as_list(result) -> list:
    if result is None:
        return []
    if isinstance(result, list):
        return result
    for attr in ("items", "value", "data"):
        if hasattr(result, attr):
            return list(getattr(result, attr))
    try:
        return list(result)
    except TypeError:
        return [result]
