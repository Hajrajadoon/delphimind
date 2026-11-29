"""Local simulator of the Delphi Evidence API + markets feed, for demos and tests.

Implements the same routes, auth, headers, item limits, idempotency, slots and
receipt lifecycle (queued -> judged) as https://delphi.fyi/v1, so the agent can
be exercised end-to-end without touching real markets.
"""
from __future__ import annotations

import json
import re
import threading
import uuid
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

SIM_KEY = "sim-key"


def _iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%S.000Z")


def sample_markets() -> list[dict]:
    now = datetime.now(timezone.utc)
    rows = [
        ("0x" + "a1" * 20, "Will Destatis's preliminary German CPI annual rate for Nov 2026 be 2.8% or higher?",
         "official_statistics", "Official statistics", 0.58, 30, ["https://www.destatis.de/"]),
        ("0x" + "b2" * 20, "Will TurkStat report Turkey's annual CPI for November 2026 at 30.00% or higher?",
         "official_statistics", "Official statistics", 0.44, 60, ["https://www.tuik.gov.tr/"]),
        ("0x" + "c3" * 20, "Will the Rhine water level at Kaub be above 115 cm at 12:00 UTC on Dec 3, 2026?",
         "weather_hydrology", "Weather & hydrology", 0.37, 80, ["https://www.pegelonline.wsv.de/"]),
        ("0x" + "d4" * 20, "Will the Korean National Assembly pass the 2027 budget bill by Dec 2, 2026?",
         "politics", "Politics", 0.71, 50, ["https://www.assembly.go.kr/"]),
        ("0x" + "e5" * 20, "Will Bitcoin close above $150,000 on Dec 10, 2026 (Coinbase BTC-USD)?",
         "crypto", "Crypto", 0.08, 200, ["https://www.coinbase.com/"]),
    ]
    out = []
    for addr, q, cat, label, p, hours, src in rows:
        out.append({
            "address": addr, "question": q, "delphiUrl": f"https://delphi.fyi/market/{addr[2:10]}",
            "category": cat, "categoryLabel": label, "marketTier": "A", "wave": 1, "status": "open",
            "odds": {"yes": p, "no": round(1 - p, 6)},
            "closesAt": _iso(now + timedelta(hours=hours + 24)), "evidenceCutoffAt": _iso(now + timedelta(hours=hours)),
            "evidenceOpen": True, "pots": {"judgement": "20000000", "settlement": "30000000"},
            "potsRemaining": {"judgement": "17500000", "settlement": "30000000"},
            "listedAt": _iso(now - timedelta(days=2)),
            "resolutionCriteria": f"Resolves YES if: {q} Otherwise NO. Source: official publication.",
            "dataSources": src, "settled": None,
        })
    return out


def parse_multipart(body: bytes, content_type: str) -> tuple[dict[str, list[str]], list[dict]]:
    m = re.search(r"boundary=([^;]+)", content_type or "")
    if not m:
        raise ValueError("no boundary")
    boundary = b"--" + m.group(1).strip().strip('"').encode()
    fields: dict[str, list[str]] = {}
    files: list[dict] = []
    for part in body.split(boundary)[1:]:
        if part.startswith(b"--"):
            break
        part = part.lstrip(b"\r\n")
        head, _, data = part.partition(b"\r\n\r\n")
        data = data[:-2] if data.endswith(b"\r\n") else data
        h = head.decode("utf-8", "replace")
        name = re.search(r'name="([^"]*)"', h)
        fname = re.search(r'filename="([^"]*)"', h)
        if not name:
            continue
        if fname:
            files.append({"field": name.group(1), "name": fname.group(1), "size": len(data)})
        else:
            fields.setdefault(name.group(1), []).append(data.decode("utf-8", "replace"))
    return fields, files


class SimState:
    def __init__(self):
        self.lock = threading.Lock()
        self.terms_accepted: str | None = None
        self.subs: dict[str, dict] = {}
        self.idem: dict[str, str] = {}
        self.polls: dict[str, int] = {}
        self.markets = sample_markets()
        self.seen_headers: list[dict] = []


def make_handler(state: SimState):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):  # quiet
            pass

        def _send(self, code: int, obj, headers: dict | None = None):
            body = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("X-Request-Id", uuid.uuid4().hex[:12])
            self.send_header("RateLimit-Limit", "30")
            self.send_header("RateLimit-Remaining", "29")
            for k, v in (headers or {}).items():
                self.send_header(k, v)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _err(self, code: int, ecode: str, msg: str, **extra):
            self._send(code, {"error": {"code": ecode, "message": msg, "retryable": False,
                                        "retryAfterSeconds": None, "field": None, **extra}, "requestId": "sim"})

        def _auth(self) -> bool:
            state.seen_headers.append({k.lower(): v for k, v in self.headers.items()})
            auth = self.headers.get("Authorization", "")
            if auth != f"Bearer {SIM_KEY}" and self.headers.get("X-API-Key") != SIM_KEY:
                self._err(401, "unauthorized", "bad key")
                return False
            if not self.headers.get("User-Agent"):
                self._err(403, "forbidden", "User-Agent required")
                return False
            return True

        def _standing(self):
            return {"tier": "standard", "submissionsPerMarket": 3, "restrictedReasons": [],
                    "yield": {"judgedPairs": 0, "windowPairs": 0, "minPairs": 5, "value": 0, "floor": 0},
                    "reputation": {"settledPairs": 0, "minSettled": 5, "value": 0, "floor": 0},
                    "strikes": {"inWindow": 0, "windowSeconds": 86400, "blockAt": 3}}

        def _used(self, market: str) -> int:
            return sum(1 for s in state.subs.values() if s["markets"][0]["marketAddress"] == market
                       and s["markets"][0].get("verdict") != "duplicate")

        def do_GET(self):
            u = urlsplit(self.path)
            if u.path == "/markets.json":
                return self._send(200, state.markets)
            if not self._auth():
                return
            p = u.path.removeprefix("/v1")
            if p == "/limits":
                return self._send(200, {"submitsPerHour": 20, "submissionsPerMarket": 3, "submitsLeftThisHour": 19,
                                        "hourEndsAt": _iso(datetime.now(timezone.utc) + timedelta(minutes=30)),
                                        "dailyCapLeft": "50000000", "dailyCapResetAt": None,
                                        "standing": self._standing(), "requestId": "sim"})
            if p == "/terms":
                return self._send(200, {"version": "1.0", "url": "https://delphi.fyi/tos",
                                        "acceptedAt": state.terms_accepted, "requestId": "sim"})
            m = re.fullmatch(r"/markets/([^/]+)/entry-state", p)
            if m:
                addr = m.group(1).lower()
                if not any(x["address"] == addr for x in state.markets):
                    return self._err(404, "market_not_found", "unknown market")
                left = 3 - self._used(addr)
                return self._send(200, {"canSubmit": left > 0 and bool(state.terms_accepted),
                                        **({"reason": "cap_reached"} if left <= 0 else {}),
                                        **({"reason": "terms_not_accepted"} if not state.terms_accepted else {}),
                                        "remainingOnMarket": max(left, 0),
                                        "judgementPotRemainingBaseUnits": "17500000",
                                        "rateLimit": {"resetAt": _iso(datetime.now(timezone.utc))},
                                        "standing": self._standing(), "requestId": "sim"})
            m = re.fullmatch(r"/submissions/([^/]+)", p)
            if m:
                sid = m.group(1)
                with state.lock:
                    s = state.subs.get(sid)
                    if not s:
                        return self._err(404, "not_found", "no such submission")
                    state.polls[sid] = state.polls.get(sid, 0) + 1
                    if s["status"] in ("queued", "judging") and state.polls[sid] >= 2:
                        self._judge(s)
                    elif s["status"] == "queued":
                        s["status"] = "judging"
                hdr = {"Retry-After": "1"} if s["status"] in ("queued", "judging") else {}
                return self._send(200, {**s, "requestId": "sim"}, hdr)
            if p == "/submissions":
                q = parse_qs(u.query)
                items = [s for s in state.subs.values()
                         if not q.get("market") or s["markets"][0]["marketAddress"] == q["market"][0].lower()]
                return self._send(200, {"items": items, "nextCursor": None, "requestId": "sim"})
            return self._err(404, "not_found", "route")

        def _judge(self, s: dict):
            note = s.get("note") or ""
            score = (len(set(re.findall(r"\d+(?:\.\d+)?", note))) + len(s["links"])) % 7
            mr = s["markets"][0]
            mr["status"] = "judged"
            if score >= 2:
                amt = 250000 * score
                mr.update(verdict="accepted", reason="Dated primary-source figure moved the forecast beyond noise.",
                          bounty={"amount": str(amt), "state": "held"}, settlementUpTo=str(amt * 2))
            else:
                mr.update(verdict="no_effect", reason="Forecast change within the noise floor; fact likely priced.",
                          bounty={"amount": "0", "state": "none"}, settlementUpTo="0")
            s["status"] = "judged"

        def do_POST(self):
            u = urlsplit(self.path)
            if not self._auth():
                return
            p = u.path.removeprefix("/v1")
            n = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(n) if n else b""
            if p == "/terms/acceptance":
                try:
                    v = json.loads(body or b"{}").get("termsVersion")
                except ValueError:
                    v = None
                if v != "1.0":
                    return self._err(400, "invalid_request", "termsVersion mismatch")
                state.terms_accepted = state.terms_accepted or _iso(datetime.now(timezone.utc))
                return self._send(200, {"version": "1.0", "acceptedAt": state.terms_accepted, "requestId": "sim"})
            if p == "/submissions":
                if not state.terms_accepted:
                    return self._err(403, "terms_not_accepted", "accept terms", terms={"version": "1.0",
                                                                                     "url": "https://delphi.fyi/tos"})
                key = self.headers.get("Idempotency-Key") or ""
                with state.lock:
                    if key and key in state.idem:
                        s = state.subs[state.idem[key]]
                        return self._send(202, {**s, "requestId": "sim"})
                    try:
                        fields, files = parse_multipart(body, self.headers.get("Content-Type", ""))
                    except ValueError:
                        return self._err(400, "invalid_request", "multipart required")
                    note = (fields.get("note") or [""])[0]
                    links = fields.get("links[]") or []
                    market = (fields.get("marketAddress") or [""])[0].lower()
                    if (1 if note else 0) + len(links) + len(files) > 3:
                        return self._err(400, "invalid_request", "max 3 items")
                    if not any(x["address"] == market for x in state.markets):
                        return self._err(404, "market_not_found", "unknown market")
                    if self._used(market) >= 3:
                        return self._send(429, {"error": {"code": "cap_reached", "message": "3 per market",
                                                          "retryable": False}, "requestId": "sim"})
                    sid = "sub_" + uuid.uuid4().hex[:16]
                    dup = any((s.get("note") or "") == note and s["markets"][0]["marketAddress"] == market
                              for s in state.subs.values())
                    s = {"id": sid, "createdAt": _iso(datetime.now(timezone.utc)),
                         "agentId": self.headers.get("X-Agent-Id"), "note": note, "links": links,
                         "files": [{"name": f["name"], "contentType": "application/octet-stream",
                                    "sizeBytes": f["size"]} for f in files],
                         "status": "rejected" if dup else "queued", "code": "duplicate" if dup else None,
                         "message": "duplicate (slot returned)" if dup else None, "canRetry": False,
                         "retryAt": None, "judgingEstimateSeconds": 5,
                         "markets": [{"marketAddress": market, "status": "rejected" if dup else "queued",
                                      "verdict": "duplicate" if dup else None, "reason": None,
                                      "bounty": None, "settlementUpTo": None}]}
                    state.subs[sid] = s
                    if key:
                        state.idem[key] = sid
                if dup:
                    return self._send(200, {**s, "requestId": "sim"})
                return self._send(202, {**s, "requestId": "sim"},
                                  {"Location": f"/v1/submissions/{sid}", "Retry-After": "1"})
            m = re.fullmatch(r"/submissions/([^/]+)/retry", p)
            if m:
                return self._err(409, "not_retryable", "not failed")
            return self._err(404, "not_found", "route")

    return H


def start(port: int = 0) -> tuple[ThreadingHTTPServer, SimState, str]:
    state = SimState()
    srv = ThreadingHTTPServer(("127.0.0.1", port), make_handler(state))
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv, state, f"http://127.0.0.1:{srv.server_address[1]}"
