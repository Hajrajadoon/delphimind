"""Market triage: rank open markets by expected bounty per research dollar.

Bounty grows with how far evidence moves the forecaster, and one submission can
take at most half of the *remaining* judgment pot. So the best targets are:
  * a large remaining judgment pot (little already mined),
  * a genuinely uncertain price (facts move 50/50 markets the most),
  * a near, concrete catalyst (dated data appears close to resolution),
  * categories where leading indicators / primary data exist (our edge).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from .markets import Market

# Multipliers reflect how often a mechanical, primary-source edge exists.
CATEGORY_EDGE = [
    ("statistic", 1.25),   # flash estimates, regional sub-releases, nowcasts
    ("weather", 1.25),     # gauges, model runs, official forecasts
    ("hydro", 1.25),
    ("environment", 1.15),
    ("econom", 1.15),
    ("macro", 1.15),
    ("politic", 1.05),     # legislative calendars, local-language press
    ("legislat", 1.1),
    ("sport", 1.0),        # injury reports, lineups
    ("crypto", 0.95),      # heavily watched, fast priced
    ("tech", 1.0),
]


def category_edge(cat: str) -> float:
    c = (cat or "").lower()
    for key, mult in CATEGORY_EDGE:
        if key in c:
            return mult
    return 1.0


def time_factor(hours: float) -> float:
    if hours <= 0.5:
        return 0.0
    if hours < 2:
        return 0.6
    if hours <= 72:
        return 1.0
    if hours <= 24 * 7:
        return 0.85
    return 0.7


@dataclass
class Ranked:
    market: Market
    score: float
    reasons: list[str]
    slots_left: int


def rank_markets(markets: list[Market], *, slots_used: dict[str, int], margin_min: int = 20,
                 min_odds: float = 0.03, max_odds: float = 0.97, per_market_slots: int = 3,
                 now: datetime | None = None) -> list[Ranked]:
    ranked: list[Ranked] = []
    for m in markets:
        if not m.is_submittable(margin_min, now):
            continue
        if not (min_odds <= m.odds_yes <= max_odds):
            continue
        left_slots = per_market_slots - slots_used.get(m.address, 0)
        if left_slots <= 0:
            continue
        p = m.odds_yes
        uncert = 1 - abs(2 * p - 1)
        u = 0.25 + 0.75 * uncert
        fresh = (m.left_judgement / m.pot_judgement) if m.pot_judgement > 0 else 1.0
        f = 0.4 + 0.6 * max(0.0, min(fresh, 1.0))
        hrs = m.hours_to_cutoff(now)
        t = time_factor(hrs)
        cat = category_edge(m.category)
        value = 0.5 * m.left_judgement + 0.3 * m.left_settlement
        slot_f = 0.7 + 0.1 * min(left_slots, 3)
        score = value * u * f * t * cat * slot_f
        reasons = [
            f"pot left ${m.left_judgement:.2f}+${m.left_settlement:.2f}",
            f"p(yes)={p:.2f} uncertainty={uncert:.2f}",
            f"untouched={fresh:.0%}",
            f"cutoff in {hrs:.1f}h",
            f"edge x{cat:.2f} ({m.category_label or m.category or 'n/a'})",
            f"slots left {left_slots}",
        ]
        ranked.append(Ranked(m, round(score, 4), reasons, left_slots))
    ranked.sort(key=lambda r: r.score, reverse=True)
    return ranked
