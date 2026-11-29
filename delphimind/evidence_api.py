"""Client for the Delphi Evidence API v1 (https://delphi.fyi/v1/openapi.json).

Implements all 8 routes with: Bearer auth, X-Agent-* headers, User-Agent,
stable Idempotency-Key on submit (safe retries), Retry-After aware polling,
and typed errors. The API key is never logged.
"""
from __future__ import annotations

import json
import time
import urllib.parse
from pathlib import Path

from .http import HttpResponse, NetworkError, encode_multipart, request

TERMINAL_STATUSES = {"judged", "rejected", "failed", "unmatched"}
MAX_ITEMS = 3
MAX_NOTE_CHARS = 8000


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str = "", *, retryable: bool = False,
                 retry_after: int | None = None, field: str | None = None, payload: dict | None = None,
                 request_id: str | None = None):
        super().__init__(f"[{status} {code}] {message}")
        self.status = status
        self.code = code
        self.message = message
        self.retryable = retryable
        self.retry_after = retry_after
        self.field = field
        self.payload = payload or {}
        self.request_id = request_id

    @property
    def terms(self) -> dict | None:
        return (self.payload.get("error") or {}).get("terms")


class EvidenceClient:
    def __init__(self, base_url: str, api_key: str, *, agent_id: str, harness: str, model: str,
                 user_agent: str, timeout: float = 60.0, sleep=time.sleep):
        if not api_key:
            raise ValueError("DELPHI_API_ACCESS_KEY is empty. Create a Mainnet key at https://api-access.delphi.fyi")
        self.base_url = base_url.rstrip("/")
        self._key = api_key
        self.agent_id = agent_id
        self.harness = harness
        self.model = model
        self.user_agent = user_agent
        self.timeout = timeout
        self._sleep = sleep
        self.last_rate_limit: dict = {}

    def __repr__(self) -> str:  # never leak the key
        return f"EvidenceClient(base_url={self.base_url!r}, agent_id={self.agent_id!r})"

    # ------------------------------------------------------------------ core
    def _headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self._key}",
            "X-Agent-Id": self.agent_id,
            "X-Agent-Harness": self.harness,
            "X-Agent-Model": self.model,
            "User-Agent": self.user_agent,
            "Accept": "application/json",
        }

    def _raise_for(self, resp: HttpResponse) -> None:
        if resp.status == 403 and resp.is_html:
            raise ApiError(403, "firewall_blocked",
                           "HTML 403: an upload was likely blocked by the firewall (SQL-like text in a file). "
                           "Move the facts into the note or link the source instead.")
        data = resp.json() or {}
        err = data.get("error") if isinstance(data, dict) else None
        if not isinstance(err, dict):
            err = {"code": f"http_{resp.status}", "message": resp.text[:300]}
        ra = err.get("retryAfterSeconds")
        if ra is None and resp.header("retry-after"):
            try:
                ra = int(float(resp.header("retry-after")))
            except ValueError:
                ra = None
        raise ApiError(resp.status, str(err.get("code") or f"http_{resp.status}"), str(err.get("message") or ""),
                       retryable=bool(err.get("retryable")), retry_after=ra, field=err.get("field"),
                       payload=data if isinstance(data, dict) else {}, request_id=data.get("requestId")
                       if isinstance(data, dict) else None)

    def _call(self, method: str, path: str, *, query: dict | None = None, json_body: dict | None = None,
              body: bytes | None = None, content_type: str | None = None, extra_headers: dict | None = None,
              retries: int = 3, ok=(200, 201, 202)) -> HttpResponse:
        url = self.base_url + path
        if query:
            q = {k: v for k, v in query.items() if v is not None}
            if q:
                url += "?" + urllib.parse.urlencode(q)
        headers = self._headers()
        if extra_headers:
            headers.update(extra_headers)
        if json_body is not None:
            body = json.dumps(json_body).encode()
            headers["Content-Type"] = "application/json"
        elif content_type:
            headers["Content-Type"] = content_type

        attempt = 0
        while True:
            attempt += 1
            try:
                resp = request(method, url, headers=headers, body=body, timeout=self.timeout)
            except NetworkError:
                if attempt > retries:
                    raise
                self._sleep(min(2 ** attempt, 20))
                continue
            self.last_rate_limit = {k: resp.header(k) for k in
                                    ("ratelimit-limit", "ratelimit-remaining", "ratelimit-reset") if resp.header(k)}
            if resp.status in ok:
                return resp
            try:
                self._raise_for(resp)
            except ApiError as e:
                transient = resp.status >= 500 or (e.code == "rate_limited" and e.retryable)
                wait = e.retry_after if e.retry_after is not None else min(2 ** attempt, 20)
                if transient and attempt <= retries and wait <= 120:
                    self._sleep(max(1, wait))
                    continue
                raise

    @staticmethod
    def _data(resp: HttpResponse) -> dict:
        d = resp.json()
        return d if isinstance(d, dict) else {}

    # ---------------------------------------------------------------- routes
    def get_limits(self) -> dict:
        return self._data(self._call("GET", "/limits"))

    def get_terms(self) -> dict:
        return self._data(self._call("GET", "/terms"))

    def accept_terms(self, version: str) -> dict:
        return self._data(self._call("POST", "/terms/acceptance", json_body={"termsVersion": version}))

    def get_entry_state(self, market: str) -> dict:
        return self._data(self._call("GET", f"/markets/{urllib.parse.quote(market)}/entry-state"))

    def submit(self, market: str, note: str, links: list[str] | None = None,
               files: list[str | Path] | None = None, *, idempotency_key: str) -> tuple[int, dict]:
        """Submit evidence. Returns (http_status, submission). 202 = queued, 200 = saved rejection.

        Always pass a stable idempotency_key and reuse it on retry, so a timed-out
        request that actually landed never burns a second slot.
        """
        links = list(links or [])
        files = list(files or [])
        items = (1 if note else 0) + len(links) + len(files)
        if items == 0 or items > MAX_ITEMS:
            raise ValueError(f"A submission holds 1..{MAX_ITEMS} items (note + links + files); got {items}")
        if note and len(note) > MAX_NOTE_CHARS:
            raise ValueError(f"note is {len(note)} chars; max {MAX_NOTE_CHARS}")
        fields: list[tuple[str, str]] = [("marketAddress", market)]
        if note:
            fields.append(("note", note))
        fields += [("links[]", u) for u in links]
        body, ctype = encode_multipart(fields, files)
        resp = self._call("POST", "/submissions", body=body, content_type=ctype,
                          extra_headers={"Idempotency-Key": idempotency_key[:128]}, retries=4)
        return resp.status, self._data(resp)

    def get_submission(self, submission_id: str) -> tuple[dict, int | None]:
        resp = self._call("GET", f"/submissions/{urllib.parse.quote(submission_id)}")
        ra = resp.header("retry-after")
        try:
            ra_i = int(float(ra)) if ra else None
        except ValueError:
            ra_i = None
        return self._data(resp), ra_i

    def list_submissions(self, market: str | None = None, cursor: str | None = None, limit: int = 100) -> dict:
        return self._data(self._call("GET", "/submissions",
                                     query={"market": market, "agentId": None, "cursor": cursor,
                                            "limit": min(max(limit, 1), 100)}))

    def iter_submissions(self, market: str | None = None):
        cursor = None
        while True:
            page = self.list_submissions(market=market, cursor=cursor)
            for item in page.get("items") or []:
                yield item
            cursor = page.get("nextCursor")
            if not cursor:
                break

    def retry_submission(self, submission_id: str) -> dict:
        return self._data(self._call("POST", f"/submissions/{urllib.parse.quote(submission_id)}/retry"))

    def wait_for_submission(self, submission_id: str, timeout_s: float = 1800, default_poll: int = 15) -> dict:
        deadline = time.monotonic() + timeout_s
        sub: dict = {}
        while True:
            sub, ra = self.get_submission(submission_id)
            if sub.get("status") in TERMINAL_STATUSES:
                return sub
            if time.monotonic() >= deadline:
                return sub
            self._sleep(min(max(ra or default_poll, 2), 60))
