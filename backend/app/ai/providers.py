"""LLM provider abstraction. Ollama (local, free) or none. No paid API keys required."""
from __future__ import annotations

import json
import logging
import time

import httpx

from app.core.config import get_settings

log = logging.getLogger("insightiq.ai")


class LLMError(RuntimeError):
    pass


class Provider:
    name = "none"

    def available(self) -> bool:
        return False

    def status(self) -> dict:
        return {"provider": self.name, "available": False, "model": None, "models": []}

    def chat(self, system: str, user: str, json_mode: bool = False) -> str:
        raise LLMError("No AI provider configured")


class NoneProvider(Provider):
    pass


class OllamaProvider(Provider):
    name = "ollama"

    def __init__(self, url: str, model: str, timeout: float, num_ctx: int = 8192) -> None:
        self.url, self.model, self.timeout, self.num_ctx = url.rstrip("/"), model, timeout, num_ctx
        self._checked_at = 0.0
        self._ok = False
        self._models: list[str] = []

    def _probe(self) -> None:
        if time.monotonic() - self._checked_at < 30:
            return
        self._checked_at = time.monotonic()
        try:
            r = httpx.get(f"{self.url}/api/tags", timeout=2.0)
            r.raise_for_status()
            self._models = [m["name"] for m in r.json().get("models", [])]
            self._ok = any(m == self.model or m.split(":")[0] == self.model.split(":")[0] for m in self._models)
        except (httpx.HTTPError, ValueError, KeyError):
            self._ok, self._models = False, []

    def available(self) -> bool:
        self._probe()
        return self._ok

    def status(self) -> dict:
        self._probe()
        reason = None
        if not self._models and not self._ok:
            reason = f"Ollama not reachable at {self.url}"
        elif not self._ok:
            reason = f"Model '{self.model}' not pulled. Run: ollama pull {self.model}"
        return {"provider": self.name, "available": self._ok, "model": self.model, "models": self._models, "reason": reason}

    def chat(self, system: str, user: str, json_mode: bool = False) -> str:
        payload = {
            "model": self.model, "stream": False,
            "keep_alive": get_settings().ollama_keep_alive,  # free the model's RAM soon after use on small machines
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            # num_predict bounds generation: small models in JSON mode can otherwise emit whitespace forever, and
            # httpx's timeout only limits time *between* bytes, not the total request.
            "options": {"temperature": 0.1, "num_ctx": self.num_ctx, "num_predict": 600},
        }
        if json_mode:
            payload["format"] = "json"
        try:
            r = httpx.post(f"{self.url}/api/chat", json=payload, timeout=self.timeout)
            r.raise_for_status()
            data = r.json()
            if data.get("done_reason") == "length":
                raise LLMError("Model output was cut off (runaway generation)")
            return data["message"]["content"]
        except (httpx.HTTPError, KeyError, ValueError) as e:
            self._checked_at = 0.0
            raise LLMError(f"Ollama request failed: {e.__class__.__name__}") from None


_provider: Provider | None = None


def get_provider() -> Provider:
    global _provider
    if _provider is None:
        s = get_settings()
        _provider = OllamaProvider(s.ollama_url, s.ollama_model, s.ai_timeout_seconds, s.ollama_num_ctx) if s.ai_provider == "ollama" else NoneProvider()
    return _provider


def set_provider(p: Provider | None) -> None:
    """Testing hook."""
    global _provider
    _provider = p


def parse_json(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`")
        text = text[text.find("{"):]
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < 0:
        raise LLMError("Model did not return JSON")
    try:
        return json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        raise LLMError("Model returned malformed JSON") from None
