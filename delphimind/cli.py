"""Command line interface: python -m delphimind <command>"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from pathlib import Path

from . import AGENT_NAME, __version__
from .agent import Agent
from .config import Config
from .evidence_api import ApiError
from .research import manual_prompt

BANNER = f"""
  ____       _       _     _           _           _
 |  _ \\  ___| |_ __ | |__ (_)_ __ ___ (_)_ __   __| |
 | | | |/ _ \\ | '_ \\| '_ \\| | '_ ` _ \\| | '_ \\ / _` |
 | |_| |  __/ | |_) | | | | | | | | | | | | | | (_| |
 |____/ \\___|_| .__/|_| |_|_|_| |_| |_|_|_| |_|\\__,_|
              |_|   evidence-mining agent v{__version__}
"""


def _pp(obj) -> None:
    print(json.dumps(obj, indent=2, default=str))


def _find_market(agent: Agent, ref: str):
    if not agent.markets:
        agent.load_markets()
    ref = ref.lower()
    hits = [m for m in agent.markets if m.address.startswith(ref) or m.address == ref]
    if len(hits) != 1:
        raise SystemExit(f"market '{ref}' matched {len(hits)} markets; give more of the address")
    return hits[0]


def cmd_preflight(agent: Agent, a) -> int:
    print(BANNER)
    _pp(agent.preflight())
    return 0


def cmd_accept_terms(agent: Agent, a) -> int:
    if not agent.client:
        print("DELPHI_API_ACCESS_KEY missing")
        return 2
    t = agent.client.get_terms()
    if t.get("acceptedAt"):
        print(f"Terms v{t.get('version')} already accepted at {t.get('acceptedAt')}")
        return 0
    if a.version != t.get("version"):
        print(f"Current terms are v{t.get('version')} at {t.get('url')}\n"
              f"Read them, then run: python -m delphimind accept-terms --version {t.get('version')}")
        return 1
    _pp(agent.client.accept_terms(a.version))
    return 0


def cmd_markets(agent: Agent, a) -> int:
    ms = agent.load_markets()
    for m in sorted(ms, key=lambda m: m.cutoff_at.timestamp() if m.cutoff_at else 9e18):
        flag = "OPEN " if m.evidence_open else "closed"
        print(f"{flag} {m.address[:12]} p={m.odds_yes:5.1%} pot=${m.left_judgement:6.2f} "
              f"cutoff={m.cutoff_at:%m-%d %H:%M}  {m.short(70)}" if m.cutoff_at else f"{flag} {m.address[:12]} {m.short(70)}")
    print(f"\n{len(ms)} markets, {sum(1 for m in ms if m.evidence_open)} open for evidence")
    return 0


def cmd_triage(agent: Agent, a) -> int:
    ranked = agent.triage()
    for i, r in enumerate(ranked[: a.limit], 1):
        print(f"{i:2}. [{r.score:8.3f}] {r.market.address[:12]} {r.market.short(80)}\n      " + " | ".join(r.reasons))
    if not ranked:
        print("No eligible open markets right now.")
    return 0


def cmd_prompt(agent: Agent, a) -> int:
    m = _find_market(agent, a.market)
    out = agent.cfg.data_dir / "candidates" / f"{m.address}.json"
    already = [s.get("_meta", {}).get("facts_summary", "") for s in agent.ledger.state["submissions"].values()
               if s.get("_market") == m.address]
    text = manual_prompt(m, lessons=agent.ledger.state["lessons"], already=[x for x in already if x], out_path=out)
    pdir = agent.cfg.data_dir / "prompts"
    pdir.mkdir(parents=True, exist_ok=True)
    pfile = pdir / f"{m.address}.txt"
    pfile.write_text(text, encoding="utf-8")
    print(text)
    print("\n" + "=" * 70)
    print(f"Prompt saved to: {pfile.resolve()}")
    print("1) Paste it into a free chat with web search (gemini.google.com recommended, or Copilot/ChatGPT).")
    print(f"2) Paste the whole answer into: {out.resolve()}")
    print("   (code fences and extra text are fine; DelphiMind extracts the JSON)")
    print("3) Run: python -m delphimind cycle   (works with any backend; your saved research is used first)")
    return 0


def cmd_cycle(agent: Agent, a) -> int:
    if a.live:
        agent.cfg.mode = "live"
    _pp(agent.cycle(top=a.top, only=a.market or None))
    from .dashboard import render
    print(f"dashboard: {render(agent)}")
    return 0


def cmd_loop(agent: Agent, a) -> int:
    if a.live:
        agent.cfg.mode = "live"
    from .dashboard import render
    end = time.time() + a.hours * 3600
    while time.time() < end:
        try:
            _pp(agent.cycle(top=a.top))
        except ApiError as e:
            print(f"cycle error: {e}")
        except Exception as e:  # keep mining; the ledger has details
            print(f"cycle crashed: {type(e).__name__}: {e}")
            agent.ledger.event("cycle_crash", error=f"{type(e).__name__}: {e}")
        render(agent)
        nxt = min(end, time.time() + a.every * 60)
        while time.time() < nxt:
            time.sleep(min(60, max(1, nxt - time.time())))
            try:
                agent.poll()
            except Exception:
                pass
    return 0


def cmd_poll(agent: Agent, a) -> int:
    subs = agent.poll(wait=a.wait)
    for s in subs:
        for mr in s.get("markets") or []:
            b = mr.get("bounty") or {}
            print(f"{s.get('id')} {s.get('status'):8} verdict={mr.get('verdict')} bounty={b.get('amount')} "
                  f"({b.get('state')}) settle<= {mr.get('settlementUpTo')}\n   {mr.get('reason')}")
    print(f"{len(subs)} receipts updated")
    return 0


def cmd_sync(agent: Agent, a) -> int:
    print(f"synced {agent.sync_from_server()} new submission ids from the server")
    return 0


def cmd_report(agent: Agent, a) -> int:
    _pp(agent.stats())
    return 0


def cmd_dashboard(agent: Agent, a) -> int:
    from .dashboard import render
    if not (agent.cfg.data_dir / "markets_snapshot.json").is_file():
        try:
            agent.load_markets()
        except Exception as e:
            print(f"(could not load markets: {type(e).__name__})")
    p = render(agent)
    print(f"dashboard written: {p.resolve()}")
    if a.publish:
        if agent.ledger.state.get("simulated"):
            print("not publishing: this data folder holds SIMULATED demo data")
        else:
            docs = Path("docs")
            docs.mkdir(exist_ok=True)
            live = render(agent, docs / "live.html", label="live results snapshot")
            print(f"published real dashboard for the website: {live.resolve()}")
            print("commit and push docs/live.html to update the public site")
    if a.open:
        import webbrowser
        webbrowser.open(p.resolve().as_uri())
    return 0


def cmd_feedback(agent: Agent, a) -> int:
    from .feedback import send_feedback
    _pp(send_feedback(agent.cfg, area=a.area, text=a.text, title=a.title or "", market_id=a.market or "",
                      submission_id=a.submission or ""))
    return 0


def cmd_demo(agent_unused, a) -> int:
    """Full offline run against the local simulator: nothing touches real Delphi."""
    from . import sim
    from .dashboard import render
    print(BANNER)
    srv, state, url = sim.start()
    data_dir = Path(a.data_dir) if a.data_dir else Path(tempfile.mkdtemp(prefix="delphimind-demo-"))
    cfg = Config(delphi_api_key=sim.SIM_KEY, base_url=url + "/v1", markets_url=url + "/markets.json",
                 mode="live", backend="mock", data_dir=data_dir, min_shift=0.03)
    agent = Agent.build(cfg)
    agent.ledger.state["simulated"] = True
    agent.ledger.save()
    print(f"simulator at {url} | data in {data_dir}")
    _pp(agent.preflight())
    t = agent.client.get_terms()
    agent.client.accept_terms(t["version"])
    for i in range(2):
        print(f"\n=== cycle {i + 1} ===")
        _pp(agent.cycle(top=5))
    agent.poll(wait=True)
    _pp(agent.stats())
    p = render(agent)
    print(f"\ndashboard: {p.resolve()}")
    srv.shutdown()
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="delphimind", description=f"{AGENT_NAME} evidence-mining agent")
    ap.add_argument("--env", default=".env", help="path to .env file")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("preflight", help="check key, access, limits, terms")
    p = sub.add_parser("accept-terms", help="accept the current evidence terms (after reading them)")
    p.add_argument("--version", default="")
    sub.add_parser("markets", help="list competition markets")
    p = sub.add_parser("triage", help="rank open markets by expected value")
    p.add_argument("--limit", type=int, default=15)
    p = sub.add_parser("prompt", help="print a research prompt for any agent (manual backend)")
    p.add_argument("market", help="market address (prefix ok)")
    p = sub.add_parser("cycle", help="one mining cycle")
    p.add_argument("--top", type=int, default=None)
    p.add_argument("--market", action="append", default=[],
                   help="only these markets (address prefix); repeat for several")
    p.add_argument("--live", action="store_true", help="really submit (default: dry-run drafts)")
    p = sub.add_parser("loop", help="mine on a schedule")
    p.add_argument("--every", type=float, default=90, help="minutes between cycles")
    p.add_argument("--hours", type=float, default=24)
    p.add_argument("--top", type=int, default=None)
    p.add_argument("--live", action="store_true")
    p = sub.add_parser("poll", help="refresh receipts")
    p.add_argument("--wait", action="store_true")
    sub.add_parser("sync", help="pull submission list from the server")
    sub.add_parser("report", help="rewards and qualification stats")
    p = sub.add_parser("dashboard", help="write data/dashboard.html")
    p.add_argument("--open", action="store_true")
    p.add_argument("--publish", action="store_true", help="also copy the real dashboard to docs/live.html")
    p = sub.add_parser("feedback", help="send feedback (bug reports can win $250)")
    p.add_argument("--area", required=True, choices=["api", "keys", "markets", "judging", "rewards", "docs",
                                                     "site", "other"])
    p.add_argument("--text", required=True)
    p.add_argument("--title")
    p.add_argument("--market")
    p.add_argument("--submission")
    p = sub.add_parser("demo", help="offline end-to-end demo against a local simulator")
    p.add_argument("--data-dir", default="")
    a = ap.parse_args(argv)

    if a.cmd == "demo":
        return cmd_demo(None, a)
    cfg = Config.from_env(a.env)
    agent = Agent.build(cfg)
    handler = {
        "preflight": cmd_preflight, "accept-terms": cmd_accept_terms, "markets": cmd_markets,
        "triage": cmd_triage, "prompt": cmd_prompt, "cycle": cmd_cycle, "loop": cmd_loop, "poll": cmd_poll,
        "sync": cmd_sync, "report": cmd_report, "dashboard": cmd_dashboard, "feedback": cmd_feedback,
    }[a.cmd]
    try:
        return handler(agent, a)
    except ApiError as e:
        print(f"Delphi API error {e.status} {e.code}: {e.message}")
        return 1
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
