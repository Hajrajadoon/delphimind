"""Competition market feed (https://competition.delphi.fyi/markets.json)."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from .http import request


def parse_ts(value) -> datetime | None:
    if not value or not isinstance(value, str):
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _usdc(v) -> float:
    try:
        return int(str(v)) / 1e6
    except (TypeError, ValueError):
        return 0.0


@dataclass
class Market:
    address: str
    question: str
    category: str = ""
    category_label: str = ""
    tier: str = ""
    status: str = ""
    odds_yes: float = 0.5
    closes_at: datetime | None = None
    cutoff_at: datetime | None = None
    evidence_open: bool = False
    pot_judgement: float = 0.0
    pot_settlement: float = 0.0
    left_judgement: float = 0.0
    left_settlement: float = 0.0
    listed_at: datetime | None = None
    resolution: str = ""
    data_sources: list[str] = field(default_factory=list)
    url: str = ""
    settled: object = None
    raw: dict = field(default_factory=dict, repr=False)

    @classmethod
    def from_json(cls, d: dict) -> "Market":
        odds = d.get("odds") or {}
        pots = d.get("pots") or {}
        left = d.get("potsRemaining") or {}
        try:
            oy = float(odds.get("yes", 0.5))
        except (TypeError, ValueError):
            oy = 0.5
        return cls(
            address=str(d.get("address") or d.get("id") or "").lower(),
            question=str(d.get("question") or ""),
            category=str(d.get("category") or ""),
            category_label=str(d.get("categoryLabel") or d.get("category") or ""),
            tier=str(d.get("marketTier") or ""),
            status=str(d.get("status") or ""),
            odds_yes=oy,
            closes_at=parse_ts(d.get("closesAt")),
            cutoff_at=parse_ts(d.get("evidenceCutoffAt")),
            evidence_open=bool(d.get("evidenceOpen")),
            pot_judgement=_usdc(pots.get("judgement")),
            pot_settlement=_usdc(pots.get("settlement")),
            left_judgement=_usdc(left.get("judgement")),
            left_settlement=_usdc(left.get("settlement")),
            listed_at=parse_ts(d.get("listedAt")),
            resolution=str(d.get("resolutionCriteria") or ""),
            data_sources=[str(s) for s in (d.get("dataSources") or [])],
            url=str(d.get("delphiUrl") or ""),
            settled=d.get("settled"),
            raw=d,
        )

    def hours_to_cutoff(self, now: datetime | None = None) -> float:
        if not self.cutoff_at:
            return float("inf")
        return ((self.cutoff_at - (now or utcnow())).total_seconds()) / 3600.0

    def is_submittable(self, margin_min: int = 20, now: datetime | None = None) -> bool:
        if not self.evidence_open or self.status not in ("open", ""):
            return False
        return self.hours_to_cutoff(now) * 60 > margin_min

    def short(self, n: int = 80) -> str:
        return self.question if len(self.question) <= n else self.question[: n - 1] + "…"


def fetch_markets(url: str, user_agent: str, timeout: float = 30.0) -> list[Market]:
    """Load markets from an http(s) URL or a local file path."""
    if url.startswith(("http://", "https://")):
        resp = request("GET", url, headers={"User-Agent": user_agent, "Accept": "application/json"},
                       timeout=timeout)
        if resp.status != 200:
            raise RuntimeError(f"markets feed returned HTTP {resp.status}")
        data = resp.json()
    else:
        data = json.loads(Path(url).read_text(encoding="utf-8"))
    if isinstance(data, dict):
        data = data.get("markets") or data.get("items") or []
    return [Market.from_json(d) for d in data if isinstance(d, dict)]
