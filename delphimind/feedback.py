"""Feedback API (https://feedback.delphi.fyi) - five $250 bounties for useful feedback."""
from __future__ import annotations

import json
import re

from .config import Config
from .http import request

AREAS = ("api", "keys", "markets", "judging", "rewards", "docs", "site", "other")


def send_feedback(cfg: Config, *, area: str, text: str, title: str = "", market_id: str = "",
                  submission_id: str = "") -> dict:
    if area not in AREAS:
        raise ValueError(f"area must be one of {AREAS}")
    if not re.fullmatch(r"0x[0-9a-fA-F]{40}", cfg.wallet or ""):
        raise ValueError("DELPHI_WALLET_ADDRESS must be the 0x… wallet shown as 'Issued to wallet' on the API keys page")
    if not cfg.delphi_api_key:
        raise ValueError("DELPHI_API_ACCESS_KEY is not set")
    text = text.strip()
    if not 1 <= len(text) <= 4000:
        raise ValueError("text must be 1..4000 characters")
    body: dict = {"wallet": cfg.wallet, "area": area, "text": text,
                  "topic": "agent-competition-evidence-mining"}
    if title:
        body["title"] = title[:120]
    if market_id:
        body["marketId"] = market_id
    if submission_id:
        body["submissionId"] = submission_id[:64]
    resp = request("POST", cfg.feedback_url, headers={
        "x-api-key": cfg.delphi_api_key, "Content-Type": "application/json", "User-Agent": cfg.user_agent,
        "X-Agent-Id": cfg.agent_id, "X-Agent-Harness": cfg.harness, "X-Agent-Model": cfg.agent_model_header,
    }, body=json.dumps(body).encode(), timeout=30)
    data = resp.json() or {}
    if resp.status != 201:
        raise RuntimeError(f"feedback HTTP {resp.status}: {json.dumps(data)[:300] or resp.text[:300]}")
    return data
