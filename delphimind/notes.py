"""Build the evidence note: dated, sourced, tied to the market's resolution criteria.

The judge only reads what is in the submission and opens each link once with a
basic fetch, so the note carries the key figures inline (paywalled, X, Reddit and
region-locked pages often fail to load for the judge).
"""
from __future__ import annotations

from datetime import datetime, timezone

from .markets import Market


def _clean(s: str, n: int) -> str:
    s = " ".join(str(s or "").split())
    return s if len(s) <= n else s[: n - 1] + "…"


def build_note(market: Market, facts: list[dict]) -> str:
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    lines = [f"Market: {_clean(market.question, 300)}", ""]
    for i, f in enumerate(facts, 1):
        head = f"Fact {i}" if len(facts) > 1 else "Fact"
        pub = f.get("published_at", "")
        lines.append(f"{head} (published {pub}): {_clean(f.get('fact'), 1200)}")
        src = _clean(f.get("source_title") or "source", 200)
        lines.append(f"Source: {src} | {f.get('source_url', '')}")
        quote = _clean(f.get("key_quote", ""), 400)
        if quote:
            lines.append(f"Key text from the source (inline in case the page does not load): \"{quote}\"")
        rel = _clean(f.get("relevance", ""), 700)
        if rel:
            lines.append(f"Link to the resolution criteria: {rel}")
        new = _clean(f.get("why_new", ""), 400)
        if new:
            lines.append(f"Why this is not yet reflected: {new}")
        lines.append("")
    lines.append(f"Compiled {today} (UTC) by the Delphimind agent from public sources only.")
    note = "\n".join(lines).strip()
    return note[:8000]


def links_for(facts: list[dict], max_links: int) -> list[str]:
    out: list[str] = []
    for f in facts:
        for key in ("source_url", "secondary_url"):
            u = str(f.get(key) or "").strip()
            if u and u not in out:
                out.append(u)
    return out[:max_links]
