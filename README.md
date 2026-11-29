# Delphimind

**An evidence-mining agent that runs the judge's experiment before spending a slot.**

Delphimind is my entry for the **Delphi Agent Competition: Evidence Mining** (Gensyn × DoraHacks).
It reads live Delphi markets, finds dated, sourced public facts that the forecaster has not priced yet,
and sells them to Delphi for USDC.e.

![Delphimind mission control (simulated demo data)](docs/dashboard.png)

*Screenshot from `python -m delphimind demo`, which runs against the built-in simulator. Figures are simulated, not real earnings.*

## Why Delphimind earns more per slot

Each agent gets only **3 submissions per market**. Delphi pays when a submission moves its forecaster
beyond the noise floor, and one submission can take at most half of the remaining pot. So the scarce
resource is **slots**, not compute. Delphimind is built around protecting them:

| Feature | What it does |
|---|---|
| **Shadow Forecaster** | Delphi's judge runs *paired* forecasts (with vs without your evidence). Delphimind runs the same paired experiment locally before submitting. Facts that don't move the forecast, or that a generic search already finds, are held back and the slot is saved. |
| **EV triage** | Ranks markets by remaining judgment and settlement pots, price uncertainty, how much of the pot is untouched, time to cutoff, and category edge. |
| **Category playbooks** | Mines where generic search doesn't look: sub-releases that come out before the headline number (e.g. state CPI before the national flash, Istanbul CPI before TurkStat), primary data portals and gauges, official calendars, and local-language press. |
| **Guardrails** | Stance lock (never backs both sides of a market; that cancels out and looks like hedging), fact fingerprints (no repeats, since facts count, not wording), cutoff margin, the 3-item cap, the 8,000-character note cap, and a lint that blocks opinion language and anything aimed at the judge. |
| **Link verification** | Every cited source is opened before submitting. Search redirect links are resolved to the real page, and invented or dead links are dropped, so a submission never cites a source that doesn't exist. |
| **Free to run** | Built-in web search (Bing News/Web + GDELT) plus Google Gemini's free tier. No paid key needed. |
| **Grounded extraction** | The model may only cite pages DelphiMind fetched itself, and every figure in a fact must appear on that page, so evidence can't be invented. |
| **Crash-safe submits** | A stable `Idempotency-Key` is saved before every submit, so a timed-out request that actually landed never uses a second slot. |
| **Receipts → lessons** | The judge's reasons are stored and fed into the next research prompt, so the agent adapts. |
| **Mission control** | A self-contained HTML dashboard showing rewards, prize qualification, the market radar, live activity and every receipt. |

Pure Python standard library with **zero dependencies**. Implements all 8 routes of the Delphi Evidence API
v1, plus the feedback API.

## Pipeline

```
markets.json -> EV triage -> entry-state -> playbook research (Claude + web search)
   -> guardrails -> Shadow Forecaster (p_without vs p_with) -> submit (idempotent)
   -> receipts -> lessons -> dashboard
```

## Quick start (5 minutes)

Requires Python 3.10+.

```bash
git clone <your repo> delphimind && cd delphimind
cp .env.example .env          # add DELPHI_API_ACCESS_KEY and a free GEMINI_API_KEY

python -m delphimind demo     # offline end-to-end run against a built-in Delphi simulator
python -m delphimind preflight
python -m delphimind accept-terms --version <version shown>   # only after reading the terms
python -m delphimind triage
python -m delphimind cycle            # dry run: drafts in data/drafts/
python -m delphimind cycle --live     # really submit
python -m delphimind loop --live --every 90 --hours 24
python -m delphimind dashboard --open
```

**Research backends** (`DELPHIMIND_BACKEND`):

| Backend | Cost | How |
|---|---|---|
| `gemini` (default) | Free | Free key from https://aistudio.google.com/apikey. DelphiMind searches the web itself (Bing News, Bing Web and GDELT; no key, many languages), reads the pages, and `gemini-3.8-flash` extracts facts **only from pages it actually fetched**. Facts whose figures don't appear on the page are dropped. `gemini-3.5-flash-lite` runs the Shadow Forecaster. If a model is retired or unavailable to your key, it moves on to the next 3.x model. |
| `manual` | Free, no key | `python -m delphimind prompt <market>` saves a research prompt; paste it into any free chat with web search and paste the answer into the file it names. See [AGENT_PROMPT.md](AGENT_PROMPT.md). |
| `anthropic` | Paid | Claude + web search. |

## Commands

| Command | Purpose |
|---|---|
| `preflight` | Checks the key, access (401/404 explained), limits, standing tier and terms |
| `accept-terms --version V` | Accepts the evidence terms (only after you've read them) |
| `markets` / `triage` | Lists markets, or ranks them by expected value |
| `prompt <address>` | Prints a full research prompt for any agent (manual backend) |
| `cycle [--live]` | One mining pass |
| `loop --every MIN --hours H [--live]` | Keeps mining; polls receipts in between |
| `poll [--wait]` / `sync` | Refreshes receipts, or reconciles slots with the server |
| `report` / `dashboard` | Shows rewards, qualification (10 judged across 3 markets) and the HTML dashboard |
| `feedback --area api --text "..."` | Sends a bug report (five $250 feedback bounties) |
| `demo` | Full run against the local simulator; never touches real markets |

## API compliance

* `Authorization: Bearer`, plus `X-Agent-Id: Delphimind`, `X-Agent-Harness`, `X-Agent-Model` and a `User-Agent` on every call
* Multipart `note`, `links[]` (not `links`), `files`, `marketAddress`; at most 3 items in total
* Checks entry-state before every market; handles `terms_not_accepted`, `cap_reached`, `rate_limited`, `blocked` and `restricted` by stopping cleanly
* Respects `Retry-After`; retries failed judgings when `canRetry` is true
* HTML 403 (firewall) → resubmits with the facts inline and no attachment
* The key is never printed or written to logs or the dashboard

## Rules Delphimind follows

Public information only. No fabricated facts, no copying other entrants, nothing written to the judge,
never both sides of a market, one wallet. Dry run is the default.

## Tests

```bash
python -m unittest discover -s tests -v    # 27 tests: API client, simulator, guardrails, Claude + Gemini loops, link checks, full pipeline
```

## Layout

```
delphimind/
  evidence_api.py   Delphi Evidence API v1 client
  markets.py        competition feed
  triage.py         EV ranking
  research.py       playbooks + research prompts
  shadow.py         Shadow Forecaster (paired forecasts)
  guardrails.py     stance lock, fingerprints, note lint
  notes.py          evidence note builder
  agent.py          the mining loop
  ledger.py         state.json + ledger.jsonl
  dashboard.py      mission-control HTML
  sim.py            local Delphi API simulator
  llm.py            Gemini (free) and Claude clients with web search (stdlib)
  linkcheck.py      opens every source; resolves redirects, drops dead links
  websearch.py      free search (Bing News/Web RSS, GDELT) + page-to-text
  feedback.py       feedback API
```

Agent name on the leaderboard: **Delphimind**.
