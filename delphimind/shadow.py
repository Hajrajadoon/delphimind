"""Shadow Forecaster: estimate the judge's paired forecast BEFORE spending a slot.

Delphi's judge runs paired forecasts (with vs without the submission) and pays
for the move. DelphiMind runs the same experiment locally: a forecaster that
only knows the 'generic search' baseline forecasts P(yes) without and with the
evidence in one call (paired, so noise cancels). Facts that do not move it, or
that it already knew, are kept back and the slot is saved.
"""
from __future__ import annotations

from dataclasses import dataclass

from .llm import Claude, extract_json
from .markets import Market


@dataclass
class ShadowResult:
    p_without: float
    p_with: float
    already_known: bool
    verifiable: bool
    rationale: str
    method: str

    @property
    def shift(self) -> float:
        if not self.verifiable:
            return 0.0
        raw = abs(self.p_with - self.p_without)
        # Small models over-use "already known"; discount instead of discarding. The real judge decides.
        return raw * 0.15 if self.already_known else raw

    @property
    def direction(self) -> str:
        return "yes" if self.p_with >= self.p_without else "no"


def _clip(x, lo=0.01, hi=0.99) -> float:
    try:
        return max(lo, min(hi, float(x)))
    except (TypeError, ValueError):
        return 0.5


def heuristic(market: Market, facts: list[dict]) -> ShadowResult:
    """Offline estimate: strength-weighted log-odds nudge, scaled by price uncertainty."""
    import math
    p0 = _clip(market.odds_yes)
    logit = math.log(p0 / (1 - p0))
    for f in facts:
        s = max(0.0, min(1.0, float(f.get("strength", 0) or 0)))
        sign = 1 if str(f.get("direction")).lower() == "yes" else -1
        logit += sign * 1.2 * s
    p1 = 1 / (1 + math.exp(-logit))
    return ShadowResult(p0, p1, False, True, "heuristic (strength-weighted log-odds)", "heuristic")


SHADOW_SYSTEM = (
    "You are a calibrated superforecaster acting as an impartial evaluator. You are given the background a "
    "forecaster already has, and one new evidence item. You report two probabilities and whether the "
    "evidence adds information beyond the background. You are skeptical of unverifiable or vague items."
)


def shadow_prompt(market: Market, baseline_summary: str, facts: list[dict]) -> str:
    ev = "\n\n".join(
        f"- ({f.get('published_at')}) {f.get('fact')}\n  Source: {f.get('source_title')} {f.get('source_url')}\n"
        f"  Quote: \"{f.get('key_quote', '')}\"\n  Relevance: {f.get('relevance', '')}" for f in facts)
    return f"""MARKET: {market.question}
RESOLUTION CRITERIA:
{market.resolution[:3000]}

Current market price P(yes) = {market.odds_yes:.3f}

BACKGROUND THE FORECASTER ALREADY HAS:
{baseline_summary or ('Only the market question, its resolution criteria, the current price above, and what a '
                      'quick English-language web search on the question would show (headline news, the '
                      'release calendar, last period value).')}

NEW EVIDENCE ITEM:
{ev}

Answer in a ```json block:
{{"p_without": <P(yes) using only the background>, "p_with": <P(yes) after adding the evidence>,
  "already_known": <true if a forecaster would already have this: headline news, official forecasts or
                    statements already published by a central bank, government or statistics office (e.g. a
                    central bank's month-ahead inflation forecast range), consensus estimates, last period's
                    headline figure. false for: component or regional sub-release data, local-language-only
                    reports, niche primary data (gauges, price indices, filings), or anything published in the
                    last ~24 hours>,
  "verifiable": <true if it is specific, dated and sourced>,
  "rationale": "<one sentence>"}}"""


def evaluate(claude: Claude | None, market: Market, baseline_summary: str, facts: list[dict]) -> ShadowResult:
    if claude is None:
        return heuristic(market, facts)
    try:
        text = claude.ask(shadow_prompt(market, baseline_summary, facts), system=SHADOW_SYSTEM,
                          fast=True, max_tokens=800)
        d = extract_json(text)
        return ShadowResult(_clip(d.get("p_without")), _clip(d.get("p_with")), bool(d.get("already_known")),
                            bool(d.get("verifiable", True)), str(d.get("rationale", ""))[:300], "llm-paired")
    except Exception as e:  # never let the evaluator crash a cycle
        r = heuristic(market, facts)
        r.rationale = f"heuristic fallback ({type(e).__name__})"
        return r
