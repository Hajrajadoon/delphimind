"""Free web search + page reading, no API key needed.

Engines (public feeds, no key):
  * Bing News RSS  - recent news, any language/market (mkt=de-DE, tr-TR, ...)
  * Bing Web RSS   - general web results (official statistics pages, calendars)
  * GDELT DOC 2.0  - global news index in 65+ languages (best effort)
Plus the market's own dataSources pages.

Pages are fetched and reduced to plain text so a model can read them. The model
may only cite URLs that were actually fetched here, so it cannot invent sources.
"""
from __future__ import annotations

import json
import re
import time
import urllib.parse
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser

from .http import NetworkError, request

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0 Safari/537.36")

BING_NEWS = "https://www.bing.com/news/search"
BING_WEB = "https://www.bing.com/search"
GDELT = "https://api.gdeltproject.org/api/v2/doc/doc"


@dataclass
class Hit:
    url: str
    title: str = ""
    snippet: str = ""
    published: str = ""      # YYYY-MM-DD when known
    source: str = ""
    engine: str = ""
    text: str = ""
    status: str = ""
    extra: dict = field(default_factory=dict)


def _unwrap_bing(link: str) -> str:
    """Bing news links are apiclick.aspx?...&url=<real url>."""
    try:
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(link).query)
    except ValueError:
        return link
    real = (q.get("url") or [""])[0]
    return real or link


def _rfc822_day(s: str) -> str:
    try:
        return parsedate_to_datetime(s).strftime("%Y-%m-%d")
    except (TypeError, ValueError, IndexError):
        return ""


def _get(url: str, timeout: float = 10.0):
    return request("GET", url, headers={"User-Agent": UA, "Accept": "*/*",
                                        "Accept-Language": "en-US,en;q=0.8"}, timeout=timeout)


def parse_rss(xml_text: str, engine: str) -> list[Hit]:
    hits: list[Hit] = []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return hits
    for item in root.iter("item"):
        def t(tag):
            el = item.find(tag)
            return (el.text or "").strip() if el is not None and el.text else ""
        link = _unwrap_bing(t("link"))
        if not link.startswith("http"):
            continue
        src = ""
        for child in item:
            if child.tag.endswith("Source"):
                src = (child.text or "").strip()
        hits.append(Hit(url=link, title=t("title"), snippet=re.sub(r"<[^>]+>", "", t("description"))[:400],
                        published=_rfc822_day(t("pubDate")), source=src, engine=engine))
    return hits


def bing_news(query: str, mkt: str | None = None, base: str = BING_NEWS) -> list[Hit]:
    params = {"q": query, "format": "rss"}
    if mkt:
        params["mkt"] = mkt
    try:
        r = _get(base + "?" + urllib.parse.urlencode(params))
    except NetworkError:
        return []
    return parse_rss(r.text, "bing-news") if r.status == 200 else []


def bing_web(query: str, mkt: str | None = None, base: str = BING_WEB) -> list[Hit]:
    params = {"q": query, "format": "rss"}
    if mkt:
        params["mkt"] = mkt
    try:
        r = _get(base + "?" + urllib.parse.urlencode(params))
    except NetworkError:
        return []
    return parse_rss(r.text, "bing-web") if r.status == 200 else []


def gdelt(query: str, timespan: str = "21d", base: str = GDELT, n: int = 15) -> list[Hit]:
    words = [w for w in re.findall(r"\w+", query) if len(w) >= 3]
    if not words:
        return []
    params = {"query": " ".join(words[:8]), "mode": "artlist", "format": "json", "maxrecords": str(n),
              "timespan": timespan, "sort": "datedesc"}
    try:
        r = _get(base + "?" + urllib.parse.urlencode(params))
    except NetworkError:
        return []
    if r.status != 200:
        return []
    try:
        data = json.loads(r.text)
    except ValueError:
        return []  # GDELT answers plain-text errors with 200
    out = []
    for a in data.get("articles") or []:
        sd = str(a.get("seendate") or "")
        day = f"{sd[0:4]}-{sd[4:6]}-{sd[6:8]}" if len(sd) >= 8 and sd[:8].isdigit() else ""
        if a.get("url"):
            out.append(Hit(url=a["url"], title=a.get("title", ""), published=day, source=a.get("domain", ""),
                           engine="gdelt", extra={"language": a.get("language", "")}))
    return out


class _TextExtractor(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "nav", "footer", "header", "form", "iframe"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.skip = 0
        self.title = ""
        self._in_title = False
        self.meta: dict[str, str] = {}

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip += 1
        if tag == "title":
            self._in_title = True
        if tag == "meta":
            a = {k.lower(): (v or "") for k, v in attrs}
            key = (a.get("property") or a.get("name") or a.get("itemprop") or "").lower()
            if key and a.get("content"):
                self.meta[key] = a["content"]
        if tag in ("p", "br", "div", "li", "tr", "h1", "h2", "h3", "h4", "td", "th"):
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.skip:
            self.skip -= 1
        if tag == "title":
            self._in_title = False

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif not self.skip:
            self.parts.append(data)


DATE_META = ("article:published_time", "datepublished", "date", "dc.date", "publishdate", "pubdate",
             "og:updated_time", "article:modified_time", "datemodified", "dcterms.date")


def html_to_text(html: str) -> tuple[str, str, str]:
    """Return (title, published YYYY-MM-DD or '', text)."""
    p = _TextExtractor()
    try:
        p.feed(html)
    except Exception:  # malformed HTML: keep what we have
        pass
    text = re.sub(r"[ \t\r\f\v]+", " ", "".join(p.parts))
    text = re.sub(r"\n\s*\n+", "\n", text).strip()
    pub = ""
    for k in DATE_META:
        v = p.meta.get(k, "")
        m = re.match(r"(\d{4}-\d{2}-\d{2})", v)
        if m:
            pub = m.group(1)
            break
    return p.title.strip(), pub, text


def fetch(hit: Hit, max_chars: int = 3500, timeout: float = 10.0) -> Hit:
    try:
        r = _get(hit.url, timeout=timeout)
    except NetworkError as e:
        hit.status = f"error {type(e).__name__}"
        return hit
    hit.status = f"HTTP {r.status}"
    if r.status != 200:
        return hit
    ctype = (r.header("content-type") or "").lower()
    if "pdf" in ctype or hit.url.lower().endswith(".pdf"):
        hit.text = ""  # no PDF parser in the standard library; title/snippet still usable
        hit.status += " pdf"
        return hit
    if "html" not in ctype and "xml" not in ctype and "text" not in ctype and "json" not in ctype:
        return hit
    title, pub, text = html_to_text(r.text) if "html" in ctype or "<html" in r.text[:500].lower() \
        else ("", "", r.text)
    hit.title = hit.title or title
    hit.published = hit.published or pub
    hit.text = text[:max_chars]
    return hit


OFFICIAL_HINTS = (".gov", ".gob", ".gouv", ".go.", "stat", "bank", "bund", "admin.ch", "europa.eu",
                  "imf.org", "oecd.org", "who.int", "noaa", "wsv.de", "drought.gov", "unl.edu", "psa.gov")


def rank_hits(hits: list[Hit], today: str, official_domains: list[str]) -> list[Hit]:
    def score(h: Hit) -> float:
        s = 0.0
        host = urllib.parse.urlsplit(h.url).netloc.lower()
        if any(d and d in host for d in official_domains):
            s += 3
        if any(k in host for k in OFFICIAL_HINTS):
            s += 1.5
        if h.published:
            try:
                age = (time.mktime(time.strptime(today, "%Y-%m-%d")) -
                       time.mktime(time.strptime(h.published, "%Y-%m-%d"))) / 86400
                s += 2 if age <= 3 else 1.2 if age <= 10 else 0.5 if age <= 30 else -0.5
            except ValueError:
                pass
        if h.engine == "gdelt" and h.extra.get("language", "").lower() not in ("", "english"):
            s += 0.5  # local-language coverage is the edge
        return s
    seen, uniq = set(), []
    for h in hits:
        key = re.sub(r"^https?://(www\.)?", "", h.url.split("#")[0]).rstrip("/")
        if key in seen:
            continue
        seen.add(key)
        uniq.append(h)
    return sorted(uniq, key=score, reverse=True)
