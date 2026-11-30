"""Evidence research: category playbooks + Claude web search -> candidate facts.

The judge pays for facts the forecaster does not already know. The forecaster
does its own web research, so headline news is priced. DelphiMind hunts in the
places a generic search misses: leading indicators and sub-releases, primary
data portals, local-language press, official calendars and niche communities.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from .markets import Market

PLAYBOOKS: dict[str, list[str]] = {
    "statistic": [
        "Leading sub-releases published BEFORE the headline number (e.g. German state/Länder CPI before "
        "Destatis national flash; Istanbul ITO CPI before TurkStat; Tokyo CPI before national Japan CPI; "
        "regional PMIs/surveys before national).",
        "Component data already out: energy/fuel price indices, food prices, administered price changes, "
        "base effects from the same month last year, tax/VAT changes taking effect.",
        "Official nowcasts and central-bank staff projections; the statistics office release calendar "
        "and any methodology notes for this release.",
        "Consensus/survey of forecasters for this exact release from a dated source.",
    ],
    "weather": [
        "Latest official gauge/station readings from the primary data portal named in dataSources, with "
        "timestamps, and the trend over recent days.",
        "Official forecasts (national water/met agency, e.g. ELWIS/BfG for German waterways, DWD, NOAA, "
        "ECMWF-based outlooks) issued for the resolution date; upstream gauges and precipitation outlooks.",
    ],
    "hydro": [
        "Latest gauge readings with timestamps, upstream gauges and travel time, official water-level "
        "forecasts for the resolution date, precipitation/snowmelt outlooks.",
    ],
    "politic": [
        "Official legislative/parliamentary calendars, committee schedules, agenda items, and vote whip "
        "counts in the local language press (not just English wires).",
        "Statements from party leaders/negotiators dated within the last days; procedural deadlines in law.",
    ],
    "legislat": [
        "Plenary agendas, committee reports, procedural deadlines and local-language reporting on "
        "negotiations between parties.",
    ],
    "sport": [
        "Official injury reports, confirmed lineups, suspensions, travel/weather at venue, team press "
        "conferences in local media, betting-independent official stats.",
    ],
    "crypto": [
        "On-chain or exchange-published data, scheduled unlocks, upgrade/hard-fork dates, ETF flow "
        "filings, governance votes with deadlines.",
    ],
    "tech": [
        "Company event calendars, regulatory filings, developer changelogs/release notes, app store or "
        "registry listings, official status pages.",
    ],
    "econom": [
        "Primary releases and calendars from central banks / statistics offices, leading surveys, "
        "market-implied pricing from official exchange data, dated analyst consensus.",
    ],
}
AVOID = ("Do NOT report facts the forecaster already has: official forecasts or ranges already published by a "
         "central bank or government (judged 'duplicate'), last period's headline figure, consensus estimates, or "
         "major English headlines. Prefer component data, regional/sub-releases, local-language reports and "
         "primary data that a quick English search would miss.")

GENERIC = [
    "Primary sources named in the market's dataSources and their latest dated updates.",
    "Local-language and regional reporting the English-language web has not picked up.",
    "Scheduled catalysts before the resolution time (calendars, deadlines, releases).",
]


def playbook_for(market: Market) -> list[str]:
    cat = (market.category or "").lower() + " " + market.question.lower()
    tips: list[str] = []
    for key, items in PLAYBOOKS.items():
        if key in cat:
            tips += items
    if any(w in cat for w in ("cpi", "inflation", "gdp", "unemployment", "pmi")):
        tips += PLAYBOOKS["statistic"]
    if any(w in cat for w in ("water level", "gauge", "pegel", "temperature", "rain", "snow")):
        tips += PLAYBOOKS["weather"]
    seen, out = set(), []
    for t in tips + GENERIC:
        if t not in seen:
            seen.add(t)
            out.append(t)
    return out


SYSTEM = (
    "You are Delphimind, an evidence-mining research agent. You find public, dated, sourced FACTS that "
    "bear on a prediction market's resolution and that a competent forecaster doing a quick web search "
    "would most likely NOT already have. You never invent facts, URLs, dates or numbers. If you cannot "
    "verify something from a page you actually found, you leave it out. You report facts, not opinions."
)


def research_prompt(market: Market, *, lessons: list[dict], already: list[str], max_candidates: int = 4) -> str:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    tips = "\n".join(f"- {t}" for t in playbook_for(market))
    lesson_txt = "\n".join(f"- [{l.get('verdict')}] {l.get('reason')}" for l in lessons[-8:]) or "- (none yet)"
    already_txt = "\n".join(f"- {a}" for a in already[-10:]) or "- (none)"
    sources = "\n".join(f"- {s}" for s in market.data_sources) or "- (none listed)"
    return f"""Current time: {now}
MARKET (Yes/No): {market.question}
Current market probability of YES: {market.odds_yes:.1%}
Evidence cutoff: {market.cutoff_at.isoformat() if market.cutoff_at else 'n/a'}  | Closes: {market.closes_at.isoformat() if market.closes_at else 'n/a'}

RESOLUTION CRITERIA:
{market.resolution[:4000]}

OFFICIAL DATA SOURCES:
{sources}

WHERE THE EDGE USUALLY IS FOR THIS KIND OF MARKET:
{tips}

WHAT THE JUDGE SAID ABOUT OUR PAST SUBMISSIONS (learn from it):
{lesson_txt}
- Standing rule: {AVOID}

FACTS WE ALREADY SUBMITTED ON THIS MARKET (do not repeat):
{already_txt}

TASK
1. Search the web (use several targeted queries, including in the local language of the country concerned).
2. Collect up to {max_candidates} candidate facts that are: (a) published before now with a clear date,
   (b) from a page you actually opened, ideally a primary/official source, (c) directly relevant to how
   THIS market resolves, and (d) unlikely to be in the first page of an English web search for the question.
3. For each, say which way it points (yes/no) and estimate strength 0..1 = how much a careful forecaster
   should update. Prefer hard numbers and official schedules over commentary.
4. Also give your own independent probability of YES given everything you found.

Return ONLY a JSON object in a ```json fenced block with this schema:
{{
  "p_yes": 0.0,
  "baseline_summary": "2-4 sentences: what a generic search would already tell a forecaster",
  "candidates": [
    {{
      "fact": "One or two sentences stating the dated fact with exact figures.",
      "published_at": "YYYY-MM-DD",
      "source_url": "https://...",
      "source_title": "Publisher - page title",
      "secondary_url": "optional second corroborating URL or empty string",
      "key_quote": "verbatim excerpt of at most 25 words from the source containing the key figure",
      "direction": "yes" or "no",
      "strength": 0.0,
      "relevance": "How this maps onto the resolution criteria (thresholds, dates, definitions).",
      "why_new": "Why a forecaster likely has not priced this (sub-release, local language, just published...)."
    }}
  ]
}}"""


def manual_prompt(market: Market, *, lessons: list[dict], already: list[str], out_path: Path) -> str:
    """A self-contained prompt any agent (Claude Code, etc.) can run, writing candidates to a file."""
    return (SYSTEM + "\n\n" + research_prompt(market, lessons=lessons, already=already)
            + f"\n\nWrite the JSON object (without the code fence) to the file: {out_path}\n"
            + f"Market address: {market.address}\n")


def mock_candidates(market: Market) -> dict:
    """Deterministic offline candidates for demos and tests (never submitted live)."""
    direction = "yes" if market.odds_yes < 0.5 else "no"
    return {
        "p_yes": round(min(0.95, max(0.05, market.odds_yes + (0.12 if direction == 'yes' else -0.12))), 3),
        "baseline_summary": "Generic search shows only the release calendar and prior month's value.",
        "candidates": [
            {
                "fact": f"A regional sub-release published 2026-11-27 showed the leading component moving "
                        f"{'above' if direction == 'yes' else 'below'} the threshold implied by this market "
                        f"(3.1 vs 2.8).",
                "published_at": "2026-11-27",
                "source_url": "https://example.org/regional-release-2026-11",
                "source_title": "Regional Statistics Office - November flash",
                "secondary_url": "",
                "key_quote": "The index rose 3.1 percent year on year in November.",
                "direction": direction,
                "strength": 0.7,
                "relevance": "Regional figures historically track the national headline within 0.2pp.",
                "why_new": "Published in the local language on a regional portal only.",
            },
            {
                "fact": "The statistics office calendar confirms the release time of 2026-11-30 08:00 UTC.",
                "published_at": "2026-11-20",
                "source_url": "https://example.org/release-calendar",
                "source_title": "Release calendar",
                "secondary_url": "",
                "key_quote": "Consumer prices, November 2026, 30 Nov 2026.",
                "direction": direction,
                "strength": 0.1,
                "relevance": "Confirms the resolution source publishes before close.",
                "why_new": "Low novelty: calendar is widely known.",
            },
        ],
    }


def load_manual_candidates(path: Path) -> dict:
    """Accepts clean JSON or a whole chat answer pasted as-is (```json fences, text around it)."""
    raw = Path(path).read_text(encoding="utf-8-sig")
    try:
        data = json.loads(raw)
    except ValueError:
        from .llm import extract_json
        data = extract_json(raw)
    if isinstance(data, list):
        data = {"candidates": data}
    if not isinstance(data, dict):
        raise ValueError(f"{path}: expected a JSON object with 'candidates'")
    data.setdefault("candidates", [])
    return data


# ---------------------------------------------------------------------------
# Self-search research (free): DelphiMind searches and reads pages itself, then
# a model extracts facts ONLY from those pages. Used for the Gemini backend.
# ---------------------------------------------------------------------------
import re as _re
import time as _time
import urllib.parse as _up

from . import websearch as _ws

LANG_HINTS = {
    "german": "de-DE", "germany": "de-DE", "destatis": "de-DE", "rhine": "de-DE", "kaub": "de-DE",
    "swiss": "de-CH", "switzerland": "de-CH", "turkey": "tr-TR", "turkstat": "tr-TR", "turkish": "tr-TR",
    "korea": "ko-KR", "korean": "ko-KR", "japan": "ja-JP", "japanese": "ja-JP", "france": "fr-FR",
    "french": "fr-FR", "spain": "es-ES", "spanish": "es-ES", "mexico": "es-MX", "brazil": "pt-BR",
    "italy": "it-IT", "philippine": "en-PH", "india": "en-IN", "china": "zh-CN", "chinese": "zh-CN",
    "argentina": "es-AR", "poland": "pl-PL", "netherlands": "nl-NL", "sweden": "sv-SE", "norway": "nb-NO",
    "indonesia": "id-ID", "vietnam": "vi-VN", "thailand": "th-TH", "russia": "ru-RU", "ukraine": "uk-UA",
    "canada": "en-CA", "australia": "en-AU", "uk ": "en-GB", "britain": "en-GB", "south africa": "en-ZA",
    "nigeria": "en-NG", "kenya": "en-KE", "pakistan": "en-PK", "egypt": "ar-EG", "saudi": "ar-SA",
}


def heuristic_queries(market: Market) -> list[dict]:
    q = market.question
    core = _re.sub(r"^(will|is|does|do|did|has|have|can|could|would|should)\s+", "", q.strip(), flags=_re.I)
    core = _re.sub(r"[?\"“”]", "", core)
    core = " ".join(core.split()[:14])
    low = q.lower()
    mkt = next((v for k, v in LANG_HINTS.items() if k in low), None)
    out = [{"q": core}, {"q": core + " latest"}]
    if mkt:
        out.append({"q": core, "mkt": mkt})
    for src in market.data_sources[:2]:
        host = _up.urlsplit(src).netloc.replace("www.", "")
        if host:
            out.append({"q": f"site:{host} " + " ".join(core.split()[:8])})
    return out


PLAN_SYSTEM = "You write web search queries for an evidence-mining research agent. Output JSON only."


def plan_prompt(market: Market) -> str:
    return f"""Market: {market.question}
Resolution criteria (excerpt): {market.resolution[:1500]}
Official data sources: {', '.join(market.data_sources) or 'none'}

Write 6 short web search queries (3-8 words each) that would find DATED, recent facts bearing on how this
market resolves: leading indicators and sub-releases published before the headline number, official
calendars, primary data pages, and local-language news. At least 2 queries must be in the local language of
the country concerned (if not English), with a Bing market code (e.g. de-DE, tr-TR, ko-KR, ja-JP, es-MX).

Return ONLY: {{"queries": [{{"q": "...", "mkt": "en-US"}}, ...]}}"""


STOP = set("will the a an of in on at to for by be is are or and with from its it this that than as per "
           "report reported show shows higher lower more less above below release released".split())


def market_keywords(market: Market) -> list[str]:
    words = _re.findall(r"[A-Za-z\u00C0-\u024F]{3,}|\d+(?:[.,]\d+)?", market.question)
    return [w.lower() for w in words if w.lower() not in STOP]


def focus_excerpt(text: str, keywords: list[str], limit: int = 1800) -> str:
    """Pick the lines of a page most likely to hold the fact: keyword overlap + figures + dates."""
    if not text or len(text) <= limit:
        return text or ""
    lines = [ln.strip() for ln in text.split("\n") if len(ln.strip()) > 25]
    kw = set(keywords)

    def score(ln: str) -> float:
        low = ln.lower()
        sc = sum(1.0 for k in kw if k in low)
        sc += 0.8 * min(3, len(_re.findall(r"\d+(?:[.,]\d+)?\s?%", ln)))
        sc += 0.5 if _re.search(r"\b(20\d\d|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)", low) else 0
        return sc
    ranked = sorted(range(len(lines)), key=lambda i: score(lines[i]), reverse=True)
    picked, total = set(), 0
    for i in ranked:
        if score(lines[i]) <= 0 or total >= limit:
            break
        picked.add(i)
        total += len(lines[i]) + 1
    if not picked:
        return text[:limit]
    return "\n".join(lines[i] for i in sorted(picked))[:limit]


def sources_block(hits: list, keywords: list[str] | None = None) -> str:
    out = []
    for i, h in enumerate(hits, 1):
        body = focus_excerpt(h.text, keywords or []) if h.text else h.snippet
        title = h.title or ("Official data source for this market" if h.engine == "datasource" else "")
        out.append(f"[S{i}] URL: {h.url}\nTitle: {title}\nPublished: {h.published or 'unknown'}\n"
                   f"Excerpt:\n{(body or '')[:1800]}\n")
    return "\n".join(out)


def extraction_prompt(market: Market, hits: list, *, lessons: list[dict], already: list[str],
                      max_candidates: int = 4) -> str:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lesson_txt = "\n".join(f"- [{l.get('verdict')}] {l.get('reason')}" for l in lessons[-8:]) or "- (none yet)"
    already_txt = "\n".join(f"- {a}" for a in already[-10:]) or "- (none)"
    tips = "\n".join(f"- {t}" for t in playbook_for(market))
    return f"""Current time: {now}
MARKET (Yes/No): {market.question}
Current market probability of YES: {market.odds_yes:.1%}
Evidence cutoff: {market.cutoff_at.isoformat() if market.cutoff_at else 'n/a'}

RESOLUTION CRITERIA:
{market.resolution[:3500]}

WHERE THE EDGE USUALLY IS:
{tips}

JUDGE FEEDBACK ON OUR PAST SUBMISSIONS:
{lesson_txt}
- Standing rule: {AVOID}

FACTS WE ALREADY SUBMITTED (do not repeat):
{already_txt}

SOURCES (the ONLY material you may use; each was fetched just now):
{sources_block(hits, market_keywords(market))}

TASK: From the SOURCES above only, extract up to {max_candidates} dated facts that bear on how this market
resolves. Report every relevant dated fact you find, even if it seems well known: a separate step judges
novelty. Return an empty list only if no source contains any relevant dated fact. Rules:
- Use only facts that appear in a source excerpt. Never use outside knowledge, never invent numbers.
- "source_id" must be the [S#] label and "source_url" must be that source's URL copied exactly.
- "published_at" is the source's publication date (YYYY-MM-DD); if unknown, use a date stated in the text.
- "key_quote" must be copied verbatim from that source's excerpt (max 25 words).
- Prefer hard numbers, official releases and schedules over commentary. Skip anything undated.
- direction: exactly "yes" or "no" (lowercase), the outcome the fact supports. strength 0..1: how much a
  careful forecaster should update on it.

Return ONLY a JSON object in a ```json block:
{{"p_yes": 0.0, "baseline_summary": "2-3 sentences of what is widely known",
  "candidates": [{{"source_id": "S1", "source_url": "...", "source_title": "...", "published_at": "YYYY-MM-DD",
    "fact": "...", "key_quote": "...", "direction": "yes", "strength": 0.0,
    "relevance": "...", "why_new": "..."}}]}}"""


def _norm(u: str) -> str:
    return _re.sub(r"^https?://(www\.)?", "", (u or "").split("#")[0]).rstrip("/").lower()


def self_search_research(llm, market: Market, *, lessons: list[dict], already: list[str], log=print,
                         max_pages: int = 8, pause: float = 0.6, engines: dict | None = None,
                         dump_dir=None) -> dict:
    eng = {"news": _ws.bing_news, "web": _ws.bing_web, "gdelt": _ws.gdelt, "fetch": _ws.fetch}
    eng.update(engines or {})
    # 1) queries
    from concurrent.futures import ThreadPoolExecutor
    t0 = _time.monotonic()
    log("  [1/4] planning search queries...")
    queries: list[dict] = []
    try:
        from .llm import extract_json
        plan = extract_json(llm.ask(plan_prompt(market), system=PLAN_SYSTEM, fast=True, max_tokens=800))
        queries = [q for q in plan.get("queries", []) if isinstance(q, dict) and str(q.get("q", "")).strip()]
    except Exception as e:
        log(f"        query planning fell back to heuristics ({type(e).__name__})")
    queries = (queries + heuristic_queries(market))[:8]
    # 2) search (parallel, short timeouts)
    log(f"  [2/4] searching the web ({len(queries)} queries, Bing News/Web + GDELT)...")
    jobs = []
    for i, q in enumerate(queries):
        text, mkt = str(q.get("q"))[:200], q.get("mkt") or None
        jobs.append((eng["news"], (text, mkt)))
        jobs.append((eng["web"], (text, mkt)))
        if i < 2:
            jobs.append((eng["gdelt"], (text,)))

    def run(job):
        fn, args = job
        try:
            return fn(*args) or []
        except Exception:
            return []
    hits = []
    with ThreadPoolExecutor(max_workers=4) as ex:
        for res in ex.map(run, jobs):
            hits += res
            if pause:
                _time.sleep(pause / 4)
    for src in market.data_sources:
        hits.append(_ws.Hit(url=src, title="", engine="datasource"))
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    official = [_up.urlsplit(s).netloc.replace("www.", "") for s in market.data_sources]
    ranked = _ws.rank_hits(hits, today, official)
    # 3) read pages (parallel)
    log(f"  [3/4] reading top pages from {len(ranked)} results...")

    def get(h):
        try:
            return eng["fetch"](h)
        except Exception:
            return h
    read = []
    with ThreadPoolExecutor(max_workers=6) as ex:
        for h in ex.map(get, ranked[: max_pages * 2]):
            if len(read) < max_pages and (len(h.text) >= 200 or (h.snippet and h.published)):
                read.append(h)
    log(f"        read {len(read)} pages ({_time.monotonic() - t0:.0f}s so far)")
    if not read:
        return {"candidates": [], "baseline_summary": "", "note": "no readable sources found"}
    log(f"  [4/4] extracting dated facts with {getattr(llm, 'model', 'the model')} (up to ~90s)...")
    # 4) extract facts from those pages only
    from .llm import extract_json
    data = extract_json(llm.ask(extraction_prompt(market, read, lessons=lessons, already=already),
                                system=SYSTEM, max_tokens=6000))
    by_id = {f"S{i}": h for i, h in enumerate(read, 1)}
    by_url = {_norm(h.url): h for h in read}
    kept, dropped = [], {"source not among fetched pages": 0, "figures not found on the page": 0}
    raw = [c for c in (data.get("candidates") or []) if isinstance(c, dict)]
    for c in raw:
        h = by_id.get(str(c.get("source_id", "")).strip("[] ")) or by_url.get(_norm(c.get("source_url", "")))
        if not h:
            dropped["source not among fetched pages"] += 1  # could be invented: drop
            continue
        c["source_url"] = h.url
        if not c.get("source_title"):
            c["source_title"] = h.title or _up.urlsplit(h.url).netloc
        if not c.get("published_at") and h.published:
            c["published_at"] = h.published
        page = (h.text or h.snippet or "").lower()
        quote = str(c.get("key_quote", ""))
        if quote and page and quote[:40].lower() not in page:
            c["key_quote"] = ""  # unverifiable quote: drop the quote, keep the fact
        # Every figure in the fact must appear on the page (years and day numbers don't count).
        nums = [n for n in _re.findall(r"\d+(?:[.,]\d+)?", str(c.get("fact", "")))
                if not _re.fullmatch(r"(19|20)\d\d", n) and not (n.isdigit() and int(n) <= 31)]
        if nums and page:
            page_n = page.replace(",", ".")
            found = sum(1 for n in nums if n.replace(",", ".") in page_n)
            if found < max(1, (len(nums) + 1) // 2):
                dropped["figures not found on the page"] += 1
                continue
        kept.append(c)
    try:  # research log: what was read and what the model proposed, for debugging and tuning
        from pathlib import Path as _P
        d = _P(dump_dir) if dump_dir else None
        if d:
            d.mkdir(parents=True, exist_ok=True)
            with (d / f"{market.address}.txt").open("w", encoding="utf-8") as f:
                f.write(f"MARKET: {market.question}\nTIME: {datetime.now(timezone.utc).isoformat()}\n\n")
                f.write("QUERIES:\n" + "\n".join(f"- {q.get('q')} [{q.get('mkt') or ''}]" for q in queries))
                f.write("\n\nPAGES READ:\n" + sources_block(read, market_keywords(market)))
                f.write("\n\nMODEL PROPOSED:\n" + json.dumps(raw, indent=2, ensure_ascii=False))
                f.write("\n\nDROPPED: " + json.dumps(dropped))
    except OSError:
        pass
    log(f"        Gemini proposed {len(raw)} fact(s); kept {len(kept)}"
        + "".join(f"; {v} dropped ({k})" for k, v in dropped.items() if v))
    # The extraction model has read these exact pages, so its own summary would contain every fact.
    # Keep it for reference only; the Shadow Forecaster gets a clean baseline instead.
    data["context_summary"] = data.get("baseline_summary", "")
    data["baseline_summary"] = ""
    try:
        py = float(data.get("p_yes"))
        data["p_yes"] = round(py / 100, 4) if py > 1 else py
    except (TypeError, ValueError):
        data["p_yes"] = None
    data["candidates"] = kept
    return data
