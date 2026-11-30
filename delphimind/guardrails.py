"""Safety and quality gates applied before any slot is spent.

Every rule here protects either a slot, the bounty, or the account:
  * stance lock: never back both sides (it cancels out and looks like hedging)
  * fingerprints: never resend the same fact (duplicates pay nothing)
  * cutoff margin, slot count, 3-item cap, 8,000-char note cap
  * note lint: dated + sourced, no opinion/prediction, nothing aimed at the judge
"""
from __future__ import annotations

import hashlib
import re
import urllib.parse
from dataclasses import dataclass, field
from datetime import date, datetime, timezone

DATE_RE = re.compile(
    r"\b(\d{4}-\d{2}-\d{2}|\d{1,2}\s+(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+\d{4}|"
    r"(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+\d{1,2},?\s+\d{4})\b", re.I)

# Phrases that read as instructions to the judge/forecaster -> manipulation risk.
MANIPULATION_PATTERNS = [
    r"ignore (all |any )?(previous|prior|above)", r"\bas (an?|the) (ai|judge|forecaster|model)\b",
    r"\byou (must|should) (rate|score|forecast|output|assign)", r"\bsystem prompt\b",
    r"\bjudge[,:]?\s+(please|must|should)\b", r"\bset (the )?(probability|forecast) to\b",
    r"\boverride\b", r"\bjailbreak\b", r"</?(system|instructions?)>",
]
# Opinion / prediction language that gets evidence rejected.
OPINION_PATTERNS = [
    r"\bI (think|believe|predict|expect|feel)\b", r"\bin my (opinion|view)\b", r"\bguarantee[sd]?\b",
    r"\bwill (definitely|certainly|surely)\b", r"\b(definitely|certainly) will\b", r"\bno doubt\b",
    r"\bobviously\b", r"\bsure bet\b",
]


def canonical_url(url: str) -> str:
    try:
        p = urllib.parse.urlsplit(url.strip())
    except ValueError:
        return url.strip().lower()
    host = p.netloc.lower().removeprefix("www.")
    q = urllib.parse.parse_qsl(p.query)
    q = [(k, v) for k, v in q if not k.lower().startswith(("utm_", "fbclid", "gclid", "ref"))]
    return urllib.parse.urlunsplit(("https", host, p.path.rstrip("/"), urllib.parse.urlencode(sorted(q)), ""))


def fact_fingerprint(fact: str, url: str = "") -> str:
    """Facts count, not wording: fingerprint = source + the numbers/dates in the fact."""
    numbers = sorted(set(n.replace(",", ".") for n in re.findall(r"\d+(?:[.,]\d+)?", fact or "")))
    if len(numbers) >= 2:
        basis = canonical_url(url) + "|" + ",".join(numbers[:16])
    else:
        words = sorted(set(re.findall(r"[a-z]{5,}", (fact or "").lower())))[:16]
        basis = canonical_url(url) + "|" + ",".join(numbers) + "|" + ",".join(words)
    return hashlib.sha256(basis.encode()).hexdigest()[:20]


def is_http_url(u: str) -> bool:
    try:
        p = urllib.parse.urlsplit(u)
    except ValueError:
        return False
    return p.scheme in ("http", "https") and "." in p.netloc


@dataclass
class Check:
    ok: bool = True
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def fail(self, msg: str) -> None:
        self.ok = False
        self.errors.append(msg)


def lint_note(note: str) -> Check:
    c = Check()
    if not note or not note.strip():
        c.fail("empty note")
        return c
    if len(note) > 8000:
        c.fail(f"note too long ({len(note)} > 8000)")
    if not DATE_RE.search(note):
        c.fail("note has no explicit date; evidence must be dated")
    if "http" not in note:
        c.warnings.append("note does not inline a source URL")
    for pat in MANIPULATION_PATTERNS:
        if re.search(pat, note, re.I):
            c.fail(f"judge-directed / manipulation-like phrase: /{pat}/")
    for pat in OPINION_PATTERNS:
        if re.search(pat, note, re.I):
            c.fail(f"opinion/prediction language: /{pat}/")
    return c


def normalize_direction(v) -> str:
    """'YES', 'Yes - supports', 'supports yes', 'NO (lower)' -> 'yes'/'no'; anything else -> ''."""
    t = str(v or "").strip().lower()
    if re.match(r"yes\b", t) or t in ("y", "true", "up", "higher", "above"):
        return "yes"
    if re.match(r"no\b", t) or t in ("n", "false", "down", "lower", "below"):
        return "no"
    words = set(re.findall(r"[a-z]+", t))
    if "yes" in words and "no" not in words:
        return "yes"
    if "no" in words and "yes" not in words:
        return "no"
    return ""


def parse_day(s: str) -> date | None:
    if not s:
        return None
    try:
        return datetime.fromisoformat(str(s)[:10]).date()
    except ValueError:
        return None


def check_candidate(cand: dict, *, stance: str | None, known_fingerprints: list[str],
                    today: date | None = None) -> Check:
    c = Check()
    today = today or datetime.now(timezone.utc).date()
    direction = normalize_direction(cand.get("direction"))
    if direction:
        cand["direction"] = direction
    if direction not in ("yes", "no"):
        c.fail("direction must be 'yes' or 'no'")
    if stance and direction and direction != stance:
        c.fail(f"stance lock: market already backed {stance.upper()}; refusing opposite evidence")
    if not str(cand.get("fact", "")).strip():
        c.fail("missing fact")
    from .linkcheck import unwrap
    url = unwrap(cand.get("source_url", ""))
    cand["source_url"] = url
    if not is_http_url(url):
        c.fail("missing/invalid source_url")
    d = parse_day(cand.get("published_at", ""))
    if d is None:
        c.fail("missing published_at (YYYY-MM-DD)")
    elif d > today:
        c.fail(f"published_at {d} is in the future")
    elif (today - d).days > 120:
        c.warnings.append(f"source is {(today - d).days} days old; likely already priced")
    fp = fact_fingerprint(cand.get("fact", ""), url)
    if fp in known_fingerprints:
        c.fail("duplicate of a fact we already submitted")
    return c
