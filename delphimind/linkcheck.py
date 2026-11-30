"""Open every cited source before submitting.

Language models (free ones especially) sometimes invent URLs. Submitting a
fabricated source can void rewards and remove the entry, so every link is
fetched first:
  * Google grounding redirect links are resolved to the real article URL
  * pages that load (2xx) pass; pages that block bots (401/403/429) pass with a
    warning, since the judge may not open them either and the note carries the facts
  * 404/410, DNS failures and dead hosts fail -> the candidate is dropped
"""
from __future__ import annotations

import urllib.error
import urllib.request

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0 Safari/537.36 Delphimind-linkcheck")
REDIRECT_HOSTS = ("vertexaisearch.cloud.google.com", "grounding-api-redirect")


def check_url(url: str, timeout: float = 20.0) -> tuple[bool, str, str]:
    """Return (ok, final_url, note)."""
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html,application/pdf,*/*"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            final = resp.geturl() or url
            resp.read(2048)
            return True, final, f"HTTP {resp.status}"
    except urllib.error.HTTPError as e:
        final = e.geturl() or url
        if e.code in (401, 402, 403, 405, 406, 429, 451, 503):
            return True, final, f"HTTP {e.code} (blocks automated fetch; facts must be inline in the note)"
        return False, final, f"HTTP {e.code}"
    except Exception as e:  # DNS, TLS, timeout, reset
        return False, url, f"{type(e).__name__}"


def unwrap(url: str) -> str:
    """google.com/url?q=<real>, bing apiclick ...&url=<real> -> real URL; strips stray brackets/quotes."""
    import urllib.parse as up
    u = str(url or "").strip()
    # Markdown link pasted from a chat answer: "url](url)" or "[title](url)"
    if "](" in u:
        left, right = u.split("](", 1)
        left = left.lstrip("[")
        u = left if left.startswith("http") else right
    u = u.strip("<>[]\"' ").lstrip("(")
    while u.endswith(")") and u.count("(") < u.count(")"):
        u = u[:-1]
    try:
        sp = up.urlsplit(u)
        q = up.parse_qs(sp.query)
        if ("google." in sp.netloc and sp.path == "/url") or "apiclick" in sp.path:
            real = (q.get("q") or q.get("url") or [""])[0]
            if real.startswith("http"):
                return real
    except ValueError:
        pass
    return u


def verify_candidate_links(cand: dict, checker=check_url) -> tuple[bool, list[str]]:
    """Resolve and verify source_url (required) and secondary_url (optional). Mutates cand."""
    notes: list[str] = []
    cand["source_url"] = unwrap(cand.get("source_url"))
    if cand.get("secondary_url"):
        cand["secondary_url"] = unwrap(cand.get("secondary_url"))
    src = str(cand.get("source_url") or "")
    ok, final, note = checker(src)
    if not ok:
        return False, [f"source_url failed: {note}"]
    if any(h in final for h in REDIRECT_HOSTS):
        return False, ["source_url is an unresolved search redirect"]
    if final != src:
        cand["source_url"] = final
        notes.append("resolved redirect")
    if "blocks" in note:
        notes.append(note)
        cand["_blocked_fetch"] = True
    sec = str(cand.get("secondary_url") or "")
    if sec:
        ok2, final2, note2 = checker(sec)
        if ok2 and not any(h in final2 for h in REDIRECT_HOSTS):
            cand["secondary_url"] = final2
        else:
            cand["secondary_url"] = ""
            notes.append(f"secondary_url dropped: {note2}")
    return True, notes
