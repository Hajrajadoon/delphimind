"""Configuration: read from environment variables and an optional .env file.

Secrets (API keys) are never printed. Use Config.redacted() for display.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from . import AGENT_NAME, __version__


def load_dotenv(path: str | os.PathLike = ".env") -> None:
    """Minimal .env loader. Existing environment variables win."""
    p = Path(path)
    if not p.is_file():
        return
    for raw in p.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export "):]
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        else:
            # strip trailing inline comment for unquoted values
            if " #" in value:
                value = value.split(" #", 1)[0].rstrip()
        if key and key not in os.environ:
            os.environ[key] = value


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def _env_float(name: str, default: float) -> float:
    try:
        return float(_env(name, str(default)))
    except ValueError:
        return default


def _env_int(name: str, default: int) -> int:
    try:
        return int(_env(name, str(default)))
    except ValueError:
        return default


@dataclass
class Config:
    # Delphi
    delphi_api_key: str = ""
    wallet: str = ""
    base_url: str = "https://delphi.fyi/v1"
    markets_url: str = "https://competition.delphi.fyi/markets.json"
    feedback_url: str = "https://feedback.delphi.fyi/v1/feedback"
    agent_id: str = AGENT_NAME
    harness: str = f"delphimind-py/{__version__}"

    # Mode: "dry" writes drafts only, "live" submits.
    mode: str = "dry"

    # Research backend: "gemini" (free Google key + Google Search), "anthropic"
    # (Claude + web search), "manual" (any agent or chat writes candidate files),
    # or "mock" (offline demo).
    backend: str = "gemini"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.8-flash"            # reads fetched pages, extracts facts
    gemini_fast_model: str = "gemini-3.5-flash-lite"  # Shadow Forecaster + search-query planning
    gemini_search_model: str = "gemini-3.8-flash"     # only for search_mode=grounded (paid on 3.x)
    search_mode: str = "self"                         # self = free Bing/GDELT search + page reading
    link_check: bool = True
    anthropic_api_key: str = ""
    anthropic_url: str = "https://api.anthropic.com/v1/messages"
    model: str = "claude-opus-5-5"
    fast_model: str = "claude-sonnet-5-5"
    web_search_tool: str = "web_search_20260209"
    max_searches: int = 8

    # Strategy knobs
    min_shift: float = 0.03          # min estimated forecast move to spend a slot
    min_strength: float = 0.55       # manual backend gate when no shadow forecaster
    cutoff_margin_min: int = 20      # don't submit this close to a cutoff
    top_markets: int = 6             # markets researched per cycle
    slots_per_cycle: int = 1         # submissions per market per cycle (keep slots for news)
    min_odds: float = 0.03           # ignore markets that are already ~decided
    max_odds: float = 0.97
    bundle: bool = True              # allow 2 same-direction facts in one submission
    research_ttl_h: float = 3.0      # reuse a market's research this long (dry run -> live submits the same)

    data_dir: Path = field(default_factory=lambda: Path("data"))

    @classmethod
    def from_env(cls, env_file: str = ".env") -> "Config":
        load_dotenv(env_file)
        c = cls()
        c.delphi_api_key = _env("DELPHI_API_ACCESS_KEY")
        c.wallet = _env("DELPHI_WALLET_ADDRESS")
        c.base_url = _env("DELPHI_BASE_URL", c.base_url).rstrip("/")
        c.markets_url = _env("DELPHI_MARKETS_URL", c.markets_url)
        c.feedback_url = _env("DELPHI_FEEDBACK_URL", c.feedback_url)
        c.agent_id = _env("DELPHIMIND_AGENT_ID", c.agent_id)[:64]
        c.mode = _env("DELPHIMIND_MODE", c.mode).lower()
        c.backend = _env("DELPHIMIND_BACKEND", c.backend).lower()
        c.anthropic_api_key = _env("ANTHROPIC_API_KEY")
        c.gemini_api_key = _env("GEMINI_API_KEY") or _env("GOOGLE_API_KEY")
        c.gemini_model = _env("DELPHIMIND_GEMINI_MODEL", c.gemini_model)
        c.gemini_fast_model = _env("DELPHIMIND_GEMINI_FAST_MODEL", c.gemini_fast_model)
        c.gemini_search_model = _env("DELPHIMIND_GEMINI_SEARCH_MODEL", c.gemini_search_model)
        c.search_mode = _env("DELPHIMIND_SEARCH", c.search_mode).lower()
        if c.search_mode not in ("self", "grounded"):
            c.search_mode = "self"
        c.link_check = _env("DELPHIMIND_LINK_CHECK", "1") not in ("0", "false", "no")
        c.anthropic_url = _env("ANTHROPIC_URL", c.anthropic_url)
        c.model = _env("DELPHIMIND_MODEL", c.model)
        c.fast_model = _env("DELPHIMIND_FAST_MODEL", c.fast_model)
        c.web_search_tool = _env("DELPHIMIND_WEB_SEARCH_TOOL", c.web_search_tool)
        c.max_searches = _env_int("DELPHIMIND_MAX_SEARCHES", c.max_searches)
        c.min_shift = _env_float("DELPHIMIND_MIN_SHIFT", c.min_shift)
        c.min_strength = _env_float("DELPHIMIND_MIN_STRENGTH", c.min_strength)
        c.cutoff_margin_min = _env_int("DELPHIMIND_CUTOFF_MARGIN_MIN", c.cutoff_margin_min)
        c.top_markets = _env_int("DELPHIMIND_TOP_MARKETS", c.top_markets)
        c.slots_per_cycle = _env_int("DELPHIMIND_SLOTS_PER_CYCLE", c.slots_per_cycle)
        c.bundle = _env("DELPHIMIND_BUNDLE", "1") not in ("0", "false", "no")
        c.research_ttl_h = _env_float("DELPHIMIND_RESEARCH_TTL_H", c.research_ttl_h)
        c.data_dir = Path(_env("DELPHIMIND_DATA_DIR", "data"))
        if c.mode not in ("dry", "live"):
            c.mode = "dry"
        return c

    @property
    def agent_model_header(self) -> str:
        if self.backend == "anthropic":
            return self.model[:64]
        if self.backend == "gemini":
            return self.gemini_model[:64]
        return f"{self.backend}"[:64]

    @property
    def user_agent(self) -> str:
        return f"Delphimind/{__version__} (+evidence-mining agent; python-urllib)"

    def redacted(self) -> dict:
        def mask(v: str) -> str:
            return "set" if v else "MISSING"
        return {
            "mode": self.mode,
            "backend": self.backend,
            "agent_id": self.agent_id,
            "harness": self.harness,
            **({"model": self.model, "fast_model": self.fast_model} if self.backend == "anthropic" else {}),
            "base_url": self.base_url,
            "markets_url": self.markets_url,
            "DELPHI_API_ACCESS_KEY": mask(self.delphi_api_key),
            "DELPHI_WALLET_ADDRESS": self.wallet or "MISSING (needed for feedback only)",
            "GEMINI_API_KEY": mask(self.gemini_api_key),
            "ANTHROPIC_API_KEY": mask(self.anthropic_api_key),
            "gemini_model": self.gemini_model,
            "gemini_fast_model": self.gemini_fast_model,
            "search_mode": self.search_mode,
            "min_shift": self.min_shift,
            "data_dir": str(self.data_dir),
        }
