"""Anthropic Messages API client (stdlib only) with server-side web search.

Handles pause_turn continuation, transient retries (429/5xx/529), and falls
back to the basic web search tool version if the configured one is rejected.
"""
from __future__ import annotations

import json
import re
import time

from .http import NetworkError, request

FALLBACK_SEARCH_TOOL = "web_search_20250305"


class LLMError(Exception):
    pass


class Claude:
    def __init__(self, api_key: str, *, url: str, model: str, fast_model: str, search_tool: str,
                 max_searches: int = 8, on_usage=None, sleep=time.sleep, timeout: float = 300.0):
        if not api_key:
            raise LLMError("ANTHROPIC_API_KEY is not set (needed for the 'anthropic' research backend)")
        self._key = api_key
        self.url = url
        self.model = model
        self.fast_model = fast_model
        self.search_tool = search_tool
        self.max_searches = max_searches
        self.on_usage = on_usage
        self._sleep = sleep
        self.timeout = timeout

    def __repr__(self) -> str:
        return f"Claude(model={self.model!r})"

    def _post(self, payload: dict) -> dict:
        headers = {"x-api-key": self._key, "anthropic-version": "2023-06-01",
                   "content-type": "application/json", "User-Agent": "Delphimind"}
        body = json.dumps(payload).encode()
        for attempt in range(1, 6):
            try:
                resp = request("POST", self.url, headers=headers, body=body, timeout=self.timeout)
            except NetworkError as e:
                if attempt == 5:
                    raise LLMError(str(e)) from e
                self._sleep(min(2 ** attempt, 30))
                continue
            data = resp.json() or {}
            if resp.status == 200:
                if self.on_usage and isinstance(data.get("usage"), dict):
                    self.on_usage(data["usage"])
                return data
            if resp.status in (429, 500, 502, 503, 504, 529) and attempt < 5:
                ra = resp.header("retry-after")
                try:
                    wait = float(ra) if ra else 2 ** attempt
                except ValueError:
                    wait = 2 ** attempt
                self._sleep(min(wait, 60))
                continue
            msg = (data.get("error") or {}).get("message") if isinstance(data, dict) else None
            raise LLMError(f"Anthropic API HTTP {resp.status}: {msg or resp.text[:300]}")
        raise LLMError("Anthropic API: retries exhausted")

    def ask(self, prompt: str, *, system: str = "", web: bool = False, fast: bool = False,
            max_tokens: int = 6000) -> str:
        """Send one user prompt; return the concatenated final text."""
        messages: list[dict] = [{"role": "user", "content": prompt}]
        payload: dict = {"model": self.fast_model if fast else self.model, "max_tokens": max_tokens,
                         "messages": messages}
        if system:
            payload["system"] = system
        if web:
            payload["tools"] = [{"type": self.search_tool, "name": "web_search", "max_uses": self.max_searches}]
        texts: list[str] = []
        for _ in range(8):  # pause_turn continuations
            try:
                data = self._post(payload)
            except LLMError as e:
                if web and self.search_tool != FALLBACK_SEARCH_TOOL and "HTTP 400" in str(e):
                    self.search_tool = FALLBACK_SEARCH_TOOL
                    payload["tools"] = [{"type": FALLBACK_SEARCH_TOOL, "name": "web_search",
                                         "max_uses": self.max_searches}]
                    continue
                raise
            content = data.get("content") or []
            texts += [b.get("text", "") for b in content if b.get("type") == "text"]
            if data.get("stop_reason") == "pause_turn":
                messages = messages + [{"role": "assistant", "content": content}]
                payload["messages"] = messages
                continue
            break
        return "".join(texts).strip()


class Gemini:
    """Google Gemini API (free tier) with Google Search grounding.

    Free key: https://aistudio.google.com/apikey . gemini-2.5-flash includes free
    search grounding (about 500 requests/day, shared with Flash-Lite).
    Same .ask() interface as Claude so the agent can use either.
    """

    BASE = "https://generativelanguage.googleapis.com/v1beta/models"

    # Models tried in order when one is unavailable to the key (retired, no free quota, not found).
    CHAIN = ["gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]

    def __init__(self, api_key: str, *, model: str = "gemini-3.8-flash", search_model: str | None = None,
                 fast_model: str | None = None, base_url: str = BASE, on_usage=None, sleep=time.sleep,
                 timeout: float = 90.0, log=None):
        if not api_key:
            raise LLMError("GEMINI_API_KEY is not set (free key: https://aistudio.google.com/apikey)")
        self._key = api_key
        self.model = model                         # research / fact extraction
        self.fast_model = fast_model or model      # Shadow Forecaster + query planning
        self.search_model = search_model or model  # only used with Google Search grounding
        self.base_url = base_url.rstrip("/")
        self.on_usage = on_usage
        self._sleep = sleep
        self.timeout = timeout
        self._log = log or (lambda msg: None)
        self._dead: set[str] = set()
        self.last_sources: list[dict] = []

    def __repr__(self) -> str:
        return f"Gemini(model={self.model!r}, fast_model={self.fast_model!r})"

    def _fallback(self, role: str, status: int, msg: str) -> bool:
        """Mark the role's model unavailable and switch to the next one in CHAIN. True if switched."""
        attr = {"search": "search_model", "fast": "fast_model", "main": "model"}[role]
        current = getattr(self, attr)
        self._dead.add(current)
        nxt = next((m for m in [self.model, self.fast_model] + self.CHAIN if m not in self._dead), None)
        if not nxt:
            return False
        self._log(f"Gemini: {current} not usable with this key (HTTP {status}: {msg[:110]}); switching to {nxt}")
        for a in ("model", "fast_model", "search_model"):
            if getattr(self, a) in self._dead:
                setattr(self, a, nxt)
        return True

    def ask(self, prompt: str, *, system: str = "", web: bool = False, fast: bool = False,
            max_tokens: int = 6000) -> str:
        role = "search" if web else ("fast" if fast else "main")
        payload: dict = {"contents": [{"role": "user", "parts": [{"text": prompt}]}],
                         "generationConfig": {"maxOutputTokens": max(max_tokens, 2048) + 8000, "temperature": 0.4}}
        if system:
            payload["systemInstruction"] = {"parts": [{"text": system}]}
        if web:
            payload["tools"] = [{"google_search": {}}]
        headers = {"x-goog-api-key": self._key, "Content-Type": "application/json", "User-Agent": "Delphimind"}
        body = json.dumps(payload).encode()
        attempt = 0
        while True:
            attempt += 1
            model = self.search_model if web else (self.fast_model if fast else self.model)
            url = f"{self.base_url}/{model}:generateContent"
            try:
                resp = request("POST", url, headers=headers, body=body, timeout=self.timeout)
            except NetworkError as e:
                # A timeout usually means the model is overloaded: try the next model at once.
                if self._fallback(role, 0, f"no answer within {self.timeout:.0f}s"):
                    attempt = 0
                    continue
                if attempt >= 3:
                    raise LLMError(str(e)) from e
                self._sleep(min(2 ** attempt, 30))
                continue
            data = resp.json() or {}
            if resp.status == 200:
                break
            err = data.get("error") or {} if isinstance(data, dict) else {}
            msg = str(err.get("message") or resp.text[:300])
            low = msg.lower()
            # Model not available to this key / no free grounding on this model -> free-safe model.
            access = resp.status in (400, 403, 404) and ("model" in low or "not found" in low or
                                                         "not supported" in low or "ground" in low or
                                                         "search" in low or "permission" in low)
            no_free_quota = resp.status == 429 and "limit: 0" in low   # model has no free quota on this key
            if (access or no_free_quota) and self._fallback(role, resp.status, msg):
                continue
            # Overloaded model (503 twice in a row): switch to the next model instead of waiting it out.
            if resp.status in (503, 529) and attempt >= 2 and self._fallback(role, resp.status, "overloaded"):
                attempt = 0
                continue
            if resp.status in (429, 500, 502, 503, 504) and attempt < 6:
                if resp.status == 429 and ("per day" in low or "perday" in low):
                    raise LLMError("Gemini free daily quota used up; it resets at midnight Pacific time")
                wait = min(2 ** attempt * 5, 60)
                for d in (err.get("details") or []):
                    rd = str(d.get("retryDelay") or "")
                    if rd.endswith("s"):
                        try:
                            wait = float(rd[:-1]) + 1
                        except ValueError:
                            pass
                wait = min(wait, 90)
                self._log(f"Gemini {'rate limit' if resp.status == 429 else 'busy'} (HTTP {resp.status}); "
                          f"waiting {wait:.0f}s then retrying ({attempt}/5)")
                self._sleep(wait)
                continue
            raise LLMError(f"Gemini API HTTP {resp.status} ({model}): {msg}")
        if self.on_usage and isinstance(data.get("usageMetadata"), dict):
            um = data["usageMetadata"]
            self.on_usage({"input_tokens": um.get("promptTokenCount", 0),
                           "output_tokens": um.get("candidatesTokenCount", 0),
                           "server_tool_use": {"web_search_requests": 1 if web else 0}})
        cands = data.get("candidates") or []
        if not cands:
            reason = (data.get("promptFeedback") or {}).get("blockReason")
            raise LLMError(f"Gemini returned no candidates ({reason or 'empty'})")
        c0 = cands[0]
        parts = (c0.get("content") or {}).get("parts") or []
        text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
        gm = c0.get("groundingMetadata") or {}
        self.last_sources = [{"uri": (ch.get("web") or {}).get("uri", ""), "title": (ch.get("web") or {}).get("title", "")}
                             for ch in gm.get("groundingChunks") or [] if ch.get("web")]
        return text.strip()


def extract_json(text: str):
    """Pull the last JSON object out of model text (fenced or bare)."""
    if not text:
        raise ValueError("empty model output")
    fenced = re.findall(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S)
    for chunk in reversed(fenced):
        try:
            return json.loads(chunk)
        except ValueError:
            continue
    # bare: scan for balanced braces from each '{', prefer the largest valid object
    best = None
    for start in [i for i, ch in enumerate(text) if ch == "{"]:
        depth, in_str, esc = 0, False, False
        for j in range(start, len(text)):
            ch = text[j]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
                continue
            if ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    try:
                        obj = json.loads(text[start:j + 1])
                        if best is None or (j + 1 - start) > best[0]:
                            best = (j + 1 - start, obj)
                    except ValueError:
                        pass
                    break
        if best and best[0] > len(text) * 0.5:
            break
    if best is None:
        raise ValueError("no JSON object found in model output")
    return best[1]
