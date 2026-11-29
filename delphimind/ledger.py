"""Persistent state (state.json) and an append-only event ledger (ledger.jsonl).

state.json is the agent's memory:
  markets[address] = {stance, submissions:[ids], fingerprints:[...], question}
  pending[candidate_hash] = {idempotency_key, market, ...}   # survives crashes
  submissions[id] = latest receipt
  baselines[address] = shadow-forecaster baseline cache
  lessons = [judge rationales worth learning from]
"""
from __future__ import annotations

import json
import os
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Ledger:
    def __init__(self, data_dir: Path):
        self.dir = Path(data_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        (self.dir / "drafts").mkdir(exist_ok=True)
        (self.dir / "candidates").mkdir(exist_ok=True)
        self.state_path = self.dir / "state.json"
        self.log_path = self.dir / "ledger.jsonl"
        self._lock = threading.Lock()
        self.state = self._load()

    def _load(self) -> dict:
        base = {"markets": {}, "pending": {}, "submissions": {}, "baselines": {}, "lessons": [],
                "usage": {"input_tokens": 0, "output_tokens": 0, "searches": 0}}
        if self.state_path.is_file():
            try:
                loaded = json.loads(self.state_path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    for k, v in base.items():
                        loaded.setdefault(k, v)
                    return loaded
            except ValueError:
                backup = self.state_path.with_suffix(".corrupt.json")
                self.state_path.replace(backup)
        return base

    def save(self) -> None:
        with self._lock:
            fd, tmp = tempfile.mkstemp(dir=self.dir, prefix=".state.", suffix=".tmp")
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(self.state, f, indent=2, sort_keys=True, default=str)
            os.replace(tmp, self.state_path)

    def event(self, kind: str, **data) -> None:
        rec = {"ts": now_iso(), "event": kind, **data}
        with self._lock, self.log_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, default=str) + "\n")

    def events(self) -> list[dict]:
        if not self.log_path.is_file():
            return []
        out = []
        for line in self.log_path.read_text(encoding="utf-8").splitlines():
            try:
                out.append(json.loads(line))
            except ValueError:
                continue
        return out

    # ------------------------------------------------------------ markets
    def market(self, address: str) -> dict:
        m = self.state["markets"].setdefault(address.lower(), {
            "stance": None, "submissions": [], "fingerprints": [], "question": ""})
        return m

    def slots_used(self, address: str) -> int:
        return len(self.market(address)["submissions"])

    def record_submission(self, address: str, sub: dict, stance: str, fingerprints: list[str],
                          extra: dict | None = None) -> None:
        m = self.market(address)
        sid = sub.get("id")
        if sid and sid not in m["submissions"]:
            m["submissions"].append(sid)
        if stance and not m.get("stance"):
            m["stance"] = stance
        for fp in fingerprints:
            if fp not in m["fingerprints"]:
                m["fingerprints"].append(fp)
        if sid:
            rec = dict(sub)
            rec["_market"] = address.lower()
            rec["_stance"] = stance
            if extra:
                rec["_meta"] = extra
            self.state["submissions"][sid] = rec
        self.save()

    def update_receipt(self, sub: dict) -> None:
        sid = sub.get("id")
        if not sid:
            return
        old = self.state["submissions"].get(sid, {})
        merged = {**old, **sub}
        self.state["submissions"][sid] = merged
        for mr in sub.get("markets") or []:
            reason = mr.get("reason")
            if reason and mr.get("verdict"):
                lesson = {"verdict": mr.get("verdict"), "reason": str(reason)[:400],
                          "bounty": (mr.get("bounty") or {}).get("amount"), "market": mr.get("marketAddress")}
                if lesson not in self.state["lessons"]:
                    self.state["lessons"].append(lesson)
                    self.state["lessons"] = self.state["lessons"][-40:]
        self.save()

    def add_usage(self, usage: dict) -> None:
        u = self.state["usage"]
        u["input_tokens"] += int(usage.get("input_tokens") or 0)
        u["output_tokens"] += int(usage.get("output_tokens") or 0)
        stu = usage.get("server_tool_use") or {}
        u["searches"] += int(stu.get("web_search_requests") or 0)
        self.save()
