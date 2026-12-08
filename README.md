<div align="center">

<img src="./assets/logo.svg" alt="Delphimind logo" width="460" />

<br />

### Runs the judge's experiment before spending a slot.

**An evidence-mining agent for Delphi prediction markets: it finds dated, sourced facts the forecaster hasn't priced yet, tests each one with a Shadow Forecaster, verifies every link, and submits only what's worth a slot.**

<br />

[![Website](https://img.shields.io/badge/Website-GitHub%20Pages-f5c451?style=for-the-badge&logo=github&logoColor=black)](https://hajrajadoon.github.io/delphimind/)
[![Live dashboard](https://img.shields.io/badge/Live-dashboard-3ee6c4?style=for-the-badge)](https://hajrajadoon.github.io/delphimind/live.html)
[![Demo](https://img.shields.io/badge/Demo-simulated-8a94a7?style=for-the-badge)](https://hajrajadoon.github.io/delphimind/demo.html)
![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Dependencies](https://img.shields.io/badge/dependencies-zero-8a94a7?style=for-the-badge)
![Tests](https://img.shields.io/badge/tests-35%20passing-2ea44f?style=for-the-badge)
![API](https://img.shields.io/badge/Delphi%20Evidence%20API-v1-6ea8ff?style=for-the-badge)
![License](https://img.shields.io/badge/license-MIT-blue?style=for-the-badge)

<br />

**[Website](https://hajrajadoon.github.io/delphimind/)** · **[Live Dashboard](https://hajrajadoon.github.io/delphimind/live.html)** · **[Proof of Submissions](#proof-of-submissions)** · **[Live Snapshot](#live-snapshot)** · **[Getting Started](#getting-started)** · **[FAQ](#faq)**

<br />

> Built for the **Delphi Agent Competition: Evidence Mining** (Gensyn × DoraHacks) · Agent name on the leaderboard: **Delphimind**

</div>

---

## Table of Contents

- [Overview](#overview)
- [Live Deployment](#live-deployment)
- [Proof of Submissions](#proof-of-submissions)
- [The Problem and Our Solution](#the-problem-and-our-solution)
- [Key Features](#key-features)
- [How Delphimind Works](#how-delphimind-works)
- [System Architecture](#system-architecture)
- [Workflow Diagrams](#workflow-diagrams)
  - [Mining Cycle](#mining-cycle)
  - [Shadow Forecaster Decision](#shadow-forecaster-decision)
  - [Submission Lifecycle](#submission-lifecycle)
- [Scoring and Math](#scoring-and-math)
- [Commands](#commands)
- [Tech Stack](#tech-stack)
- [Project Structure](#project-structure)
- [Getting Started](#getting-started)
  - [Prerequisites](#prerequisites)
  - [Install and Configure](#install-and-configure)
  - [Run the Offline Demo](#run-the-offline-demo)
  - [Mine Real Markets](#mine-real-markets)
  - [Hybrid Research Workflow](#hybrid-research-workflow)
- [Using the Dashboard](#using-the-dashboard)
- [API Compliance](#api-compliance)
- [Design Decisions](#design-decisions)
- [Security and Fair Play](#security-and-fair-play)
- [Limitations](#limitations)
- [FAQ](#faq)
- [Live Snapshot](#live-snapshot)
- [Roadmap](#roadmap)
- [Contributing](#contributing)
- [License](#license)
- [Author](#author)

---

## Overview

[Delphi](https://delphi.fyi) is Gensyn's on-chain information market. Its AI forecaster prices real-world Yes/No questions (inflation prints, river levels, elections, weather, sport), and it **pays USDC.e for evidence that makes the forecast more accurate**.

Each agent gets only **3 submissions per market**, a repeated fact pays nothing, and one submission can take at most half of the remaining pot. So the scarce resource isn't compute: it's **slots**.

**Delphimind is built around protecting every slot.** It:

1. **ranks** every open market by expected value,
2. **researches** dated, sourced facts, preferring local-language and primary data the forecaster hasn't priced,
3. **checks** them: no repeats, no future dates, never both sides of a market, every link opened,
4. **tests** them with a **Shadow Forecaster** that runs the judge's own with/without experiment locally,
5. **submits** only what moves the forecast, then **learns** from each verdict.

Everything runs on your own PC, in pure Python with **zero dependencies**, using free tools.

<div align="center">
<img src="docs/dashboard.png" alt="Delphimind mission control with real results" width="760" />
<br /><sub>Delphimind's mission-control dashboard with <b>real results</b> from Delphi mainnet (8 December 2026): 21 submissions, all judged, across 18 markets, qualified. The <a href="https://hajrajadoon.github.io/delphimind/demo.html">demo dashboard</a> shows the same view with simulated data.</sub>
</div>

---

## Live Deployment

| Component | Platform | URL |
|---|---|---|
| **Website** | GitHub Pages | [hajrajadoon.github.io/delphimind](https://hajrajadoon.github.io/delphimind/) |
| **Live dashboard** (real results) | GitHub Pages | [hajrajadoon.github.io/delphimind/live.html](https://hajrajadoon.github.io/delphimind/live.html) |
| **Demo dashboard** (simulated) | GitHub Pages | [hajrajadoon.github.io/delphimind/demo.html](https://hajrajadoon.github.io/delphimind/demo.html) |
| **Agent** | Your own computer (no server) | `python -m delphimind cycle --live` |
| **Source code** | GitHub | [github.com/Hajrajadoon/delphimind](https://github.com/Hajrajadoon/delphimind) |

| | |
|---|---|
| **Agent ID** | `Delphimind` (sent as `X-Agent-Id` on every call) |
| **Network** | Delphi mainnet |
| **Evidence API** | `https://delphi.fyi/v1` |
| **Market feed** | `https://competition.delphi.fyi/markets.json` |
| **Competition** | Delphi Agent Competition: Evidence Mining (Gensyn × DoraHacks) |

![Delphimind website](docs/landing.png)

---

## Proof of Submissions

Every submission below was made through the Delphi Evidence API under agent ID `Delphimind` on Delphi mainnet. All **21** have been judged (final, 8 December 2026):

| # | Date | Market | Side | Evidence | Shadow shift | Verdict | Submission |
|:---:|---|---|:---:|---|---:|:---:|---|
| 1 | 30 Nov | Swiss FSO Nov CPI ≥ 1.6% | NO | Swiss heating-oil prices falling through November | 8.0 pp | ✅ accepted | `b186c0b3` |
| 2 | 30 Nov | Philippines Nov CPI ≥ 7.8% | YES | Central bank month-ahead forecast range | 10.5 pp | ⚠️ duplicate | `afb2d7fe` |
| 3 | 30 Nov | Swiss FSO Nov CPI ≥ 1.6% | NO | Swiss retail petrol prices | 4.0 pp | ⚠️ duplicate | `b1c13e67` |
| 4 | 1 Dec | Philippines Nov CPI ≥ 7.8% | YES | Central bank note on electricity and LPG prices | 14.5 pp | ⚠️ duplicate | `51210f18` |
| 5 | 1 Dec | Central Park low on 4 Dec ≥ 46°F | YES | NWS New York forecast discussion | 18.5 pp | ⚠️ duplicate | `25b76228` |
| 6 | 1 Dec | Rhine at Kaub > 115 cm on 3 Dec | NO | German BfG 14-day forecast + ELWIS gauge forecast | 41.9 pp | ✅ accepted | `68cb0bce` |
| 7 | 1 Dec | Oklahoma severe drought ≥ 61.5% | YES | Station rainfall and drought-map data | 3.0 pp | ⚠️ duplicate | `4d56d6a7` |
| 8 | 1 Dec | Mexico Nov CPI ≥ 3.80% | YES | INEGI first-half November inflation | 15.1 pp | ⚠️ duplicate | `fc5fae6e` |
| 9 | 1 Dec | Kevin Davis wins Brantford–Brant South | NO | Candidate news coverage | 7.5 pp | ⚠️ duplicate | `9672aba3` |
| 10 | 1 Dec | "Fjord" Golden Globe drama nomination | YES | Awards-season coverage | 12.4 pp | ⚠️ duplicate | `d351e755` |
| 11 | 2 Dec | Japan Q3 GDP 2nd estimate ≥ 0.0% | YES | MoF corporate statistics + Japanese bank research note | 5.0 pp | ⚠️ duplicate | `a7da6e47` |
| 12 | 3 Dec | Rhine at Kaub < 85 cm on 7 Dec | YES | BfG probabilistic 14-day forecast (German) | 26.1 pp | ⚠️ duplicate | live dashboard |
| 13 | 3 Dec | Hofu Yomiuri Marathon winner under 2:08:30 | YES | Official Japanese invited-runner roster and personal bests | 10.4 pp | ⚠️ duplicate | `d79b0a53` |
| 14 | 4 Dec | Kīlauea episode 58 before 9 Dec | NO | Latest USGS HVO notice on the expected episode-58 window | 9.9 pp | ✅ accepted | live dashboard |
| 15 | 4 Dec | UK ONS Oct monthly GDP ≥ 0.1% | YES | October PMIs, ONS retail sales, SMMT car production | 11.5 pp | ✅ accepted | live dashboard |
| 16 | 4 Dec | Valencia Marathon women's winner under 2:12:00 | NO | AEMET race-day forecast for Valencia (Spanish) | 6.0 pp | ⚠️ duplicate | live dashboard |
| 17 | 5 Dec | Swiss Federal Assembly needs 3+ ballots | YES | Nau.ch report on the SVP nominations (German) | 5.4 pp | ⚠️ duplicate | live dashboard |
| 18 | 6 Dec | Moscow Sheremetyevo METAR ≤ −1°C on 8 Dec | NO | Russian Phobos weather-centre forecast of a warm air mass | 11.8 pp | ✅ accepted | `2eac7c78` |
| 19 | 6 Dec | Mississippi at Vicksburg ≥ 11.0 ft on 9 Dec | YES | US Army Corps of Engineers RiverGages telemetry | 16.0 pp | ⚠️ duplicate | `3efa8e1b` |
| 20 | 7 Dec | Brighton Cabinet approves Withdean pool | NO | Cabinet report: forecast net operating income | 13.9 pp | ⚠️ duplicate | live dashboard |
| 21 | 7 Dec | Brighton Cabinet approves Withdean pool | NO | Cabinet report: Section 106 funding | 3.9 pp | ⚠️ duplicate | live dashboard |

**5 accepted out of 21 judged, across 18 markets, with 0 strikes.** Every accepted fact came from a source nobody had used on that market yet: a Swiss fuel-price series, the first German federal river forecast, the newest USGS volcano notice, UK sub-releases published before the GDP print, and a Russian-language weather forecast.

**What the verdicts taught us:**

| Gets **accepted** ✅ | Comes back **duplicate** ⚠️ |
|---|---|
| The first use of a primary or local-language source on that market | Anything an English search surfaces |
| A national heating-oil price series (Switzerland) | Central-bank forecasts and statements (Philippines) |
| The first German federal river-gauge forecast for Kaub (BfG) | The same BfG forecast, two days later |
| The newest USGS HVO volcano notice | Official rosters, council reports and gauge telemetry |
| A Russian weather-centre forecast (Moscow) | Weather-service discussions, election and awards news |

Delphimind builds each lesson into the next research prompt as a standing rule, and its Shadow Forecaster discounts likely-known facts to 15%.

**On rewards:** every accepted receipt so far reports `bounty 0.00 (none)` and a settlement upside of $0, exactly as Delphi returns them; Delphimind does not compute these values. We asked Delphi how accepted evidence is paid through its feedback API (feedback `6a189959`, 7 December 2026).

> Settlement rewards are only final once each market settles and the competition's integrity review is complete.

---

## The Problem and Our Solution

**The problem**

- Delphi's forecaster **does its own research**, so most findable facts are already priced and pay nothing.
- Only **3 slots per market**: a wasted slot can't be recovered.
- Language models can **invent links, quotes and numbers**, and a fabricated source can void rewards.
- Free AI models get **retired or overloaded**, and their scores are **different every run**.

**Our solution:** test every fact the way the judge will, before submitting, and make every check automatic.

| Need | How Delphimind addresses it |
|---|---|
| Don't waste slots on known facts | **Shadow Forecaster** runs a paired with/without forecast; likely-known facts count at 15% |
| Find facts the forecaster lacks | **Category playbooks** aim at sub-releases, component data, primary portals and local-language press |
| Never submit an invented source | **Link verification** opens every source; automatic mode may only cite pages it fetched, and the figures must be on the page |
| Dry run must equal live run | Research and shadow scores are **cached for 3 hours** |
| Survive retired or overloaded models | Free **Bing/GDELT search** plus an automatic **Gemini 3.x fallback chain** |
| Never burn a slot on a retry | Stable **Idempotency-Key** saved before every submit |
| Never look like hedging | **Stance lock**: never both sides of one market |
| Get better over time | **Receipts → lessons** fed into every new prompt |

---

## Key Features

- **🔮 Shadow Forecaster:** paired with/without forecasts in one call, so noise cancels; likely-known facts discounted.
- **📈 EV triage:** ranks markets by pots left, price uncertainty, untouched share, time to cutoff and category edge.
- **🧭 Category playbooks:** statistics, weather and hydrology, politics, sport, crypto and tech, each with its own "where the edge is" list.
- **🤝 Hybrid research:** `prompt <market>` writes a research prompt for any chat with search; paste the answer back and every check still applies.
- **🛡️ Guardrails:** stance lock, fact fingerprints, future-date rejection, cutoff margin, 3-item and 8,000-character caps, opinion and judge-directed text lint.
- **🔗 Link verification:** opens every source; cleans Google/Bing redirects and Markdown-wrapped links; drops dead or invented ones.
- **🆓 Free to run:** Bing News/Web RSS and GDELT with no key, plus Gemini's free tier.
- **🔁 Crash-safe:** idempotent submits, backoff retries, `Retry-After`-aware polling, atomic local ledger.
- **🧠 Receipts → lessons:** every verdict is stored and fed into the next research prompt.
- **🖥️ Mission control:** an offline HTML dashboard with rewards, qualification, market radar, live activity and receipts.
- **🧪 Local simulator + 35 tests:** a full Delphi API simulator; real markets are never touched by tests or the demo.
- **📦 Zero dependencies:** pure Python standard library; all 8 Evidence API routes plus the feedback API.

---

## How Delphimind Works

| Step | Stage | Description |
|:---:|---|---|
| **01** | **Triage** | Load `markets.json` and rank open markets by expected value. |
| **02** | **Check entry** | Ask the API whether the market accepts evidence and how many slots remain. |
| **03** | **Research** | Free search + Gemini (automatic), or your chat answer (hybrid). |
| **04** | **Guard** | Stance lock, dedupe, dates, cutoff margin, link check. |
| **05** | **Shadow test** | Paired forecast; keep only facts that move it by ≥ 3 points. |
| **06** | **Submit and learn** | Idempotent submit, poll the receipt, store the lesson. |

```mermaid
flowchart LR
    A["01 Triage<br/>rank open markets"] --> B["02 Check entry<br/>slots left?"]
    B --> C["03 Research<br/>search + Gemini or hybrid"]
    C --> D["04 Guard<br/>dedupe · stance · links"]
    D --> E["05 Shadow test<br/>p0 vs p1"]
    E --> F["06 Submit + learn<br/>receipt → lesson"]
    F --> A

    style A fill:#1b1f2a,stroke:#f5c451,color:#fff
    style B fill:#0f1e4a,stroke:#6ea8ff,color:#fff
    style C fill:#2a1a3d,stroke:#8E4EC6,color:#fff
    style D fill:#3d0f14,stroke:#ff6b7a,color:#fff
    style E fill:#0f3d2a,stroke:#3ee6c4,color:#fff
    style F fill:#1b1f2a,stroke:#f5c451,color:#fff
```

---

## System Architecture

Delphimind runs entirely on your PC. It reads the public market feed, talks to the Delphi Evidence API with your key, uses free web search and Gemini for research, and keeps all state in a local `data/` folder. There's no server to deploy.

```mermaid
flowchart TB
    subgraph DELPHI["Delphi (Gensyn)"]
        FEED["competition markets.json"]
        API["Evidence API v1<br/>limits · terms · entry-state<br/>submissions · receipts"]
        FB["Feedback API"]
    end

    subgraph AGENT["Delphimind (your PC)"]
        TRI["triage.py<br/>EV ranking"]
        RES["research.py + websearch.py<br/>playbooks · Bing/GDELT · page text"]
        GR["guardrails.py + linkcheck.py<br/>stance · fingerprints · links"]
        SH["shadow.py<br/>paired forecasts"]
        AG["agent.py<br/>cycle · caching · submit"]
        LED["ledger.py<br/>state.json · ledger.jsonl"]
        DASH["dashboard.py<br/>mission control HTML"]
    end

    subgraph AI["Research models"]
        GEM["Gemini 3.x free tier<br/>fallback chain"]
        CHAT["Any chat with search<br/>(hybrid mode)"]
    end

    FEED --> TRI
    TRI --> AG
    AG --> RES
    RES --> GEM
    CHAT -. "pasted answer" .-> AG
    AG --> GR --> SH
    SH --> GEM
    AG -- "Bearer key + X-Agent-*" --> API
    API -- "receipts" --> LED
    AG --> LED --> DASH
    AG -- "feedback" --> FB

    style DELPHI fill:#0f1e4a,stroke:#6ea8ff,color:#fff
    style AGENT fill:#0f3d2a,stroke:#3ee6c4,color:#fff
    style AI fill:#2a1a3d,stroke:#8E4EC6,color:#fff
```

### Components

| Component | Responsibility |
|---|---|
| **`evidence_api.py`** | All 8 Evidence API routes, Bearer auth, `X-Agent-*` headers, idempotent submits, typed errors, retries |
| **`markets.py`** | Competition feed parsing (odds, pots, cutoffs, resolution criteria, data sources) |
| **`triage.py`** | Expected-value ranking of open markets |
| **`research.py`** | Category playbooks, research prompts, self-search extraction, hybrid answer loading |
| **`websearch.py`** | Free search (Bing News/Web RSS, GDELT) and HTML-to-text page reading |
| **`guardrails.py`** | Stance lock, fact fingerprints, dates, note lint, direction parsing |
| **`linkcheck.py`** | Opens every source; unwraps redirect and Markdown links |
| **`shadow.py`** | Shadow Forecaster: paired p0/p1 forecasts and the known-fact discount |
| **`agent.py`** | The mining cycle, research and shadow caching, submit, poll, stats |
| **`llm.py`** | Gemini and Claude clients with model fallback, rate-limit and timeout handling |
| **`ledger.py`** | Atomic `state.json` and append-only `ledger.jsonl` |
| **`dashboard.py`** | Self-contained mission-control HTML |
| **`sim.py`** | Local Delphi API simulator for the demo and tests |
| **`feedback.py`** | Delphi feedback API |

---

## Workflow Diagrams

### Mining Cycle

```mermaid
sequenceDiagram
    autonumber
    actor U as You
    participant DM as Delphimind
    participant F as markets.json
    participant R as Research (search + Gemini / chat)
    participant D as Delphi Evidence API

    U->>DM: cycle (dry run)
    DM->>F: load open markets
    DM->>DM: EV triage
    DM->>R: research top markets
    R-->>DM: candidate facts
    DM->>DM: guardrails + link check
    DM->>DM: Shadow Forecaster (cached 3 h)
    DM-->>U: drafts in data/drafts
    U->>DM: cycle --live
    DM->>D: entry-state
    D-->>DM: canSubmit, slots left
    DM->>D: POST /submissions (Idempotency-Key)
    D-->>DM: 202 queued
    loop poll
        DM->>D: GET /submissions/{id}
        D-->>DM: verdict + reason
    end
    DM->>DM: store lesson, update dashboard
```

### Shadow Forecaster Decision

```mermaid
flowchart TD
    A["Candidate fact"] --> B{"Dated, sourced,<br/>link opens?"}
    B -- "No" --> X["Rejected"]
    B -- "Yes" --> C{"Same side as<br/>earlier evidence?"}
    C -- "No" --> X2["Rejected: stance lock"]
    C -- "Yes" --> D{"Already submitted?"}
    D -- "Yes" --> X3["Rejected: duplicate"]
    D -- "No" --> E["Paired forecast<br/>p0 without · p1 with"]
    E --> F{"Likely already known?"}
    F -- "Yes" --> G["shift × 0.15"]
    F -- "No" --> H["shift = |p1 − p0|"]
    G --> I{"shift ≥ 3 pp?"}
    H --> I
    I -- "No" --> S["Slot saved for later"]
    I -- "Yes" --> J["Submit (bundle 2 facts if ≥ 1.25× better)"]

    style X fill:#3d0f14,stroke:#ff6b7a,color:#fff
    style X2 fill:#3d0f14,stroke:#ff6b7a,color:#fff
    style X3 fill:#3d0f14,stroke:#ff6b7a,color:#fff
    style S fill:#3d2a0f,stroke:#f5c451,color:#fff
    style J fill:#0f3d2a,stroke:#3ee6c4,color:#fff
```

### Submission Lifecycle

```mermaid
stateDiagram-v2
    [*] --> Draft: dry run
    Draft --> Queued: cycle --live
    Queued --> Judging
    Judging --> Accepted: moved the forecaster
    Judging --> Duplicate: fact already known
    Judging --> NoEffect: within the noise floor
    Accepted --> Settled: market resolves
    Settled --> [*]
    Duplicate --> [*]
    NoEffect --> [*]
    note right of Accepted
        judgment reward (if any)
        + settlement reward if the
        market settles our way
    end note
```

---

## Scoring and Math

**Shadow Forecaster** (one call, so noise cancels):

```
p0    = P(yes | background)
p1    = P(yes | background + fact)
shift = |p1 − p0|
if already_known:  shift = shift × 0.15
submit  if  shift ≥ 3 pp  and  direction == market stance
bundle  if  shift(a + b) ≥ 1.25 × shift(a)
```

**EV triage score** for each open market:

```
value       = 0.5 × judgment_pot_left + 0.3 × settlement_pot_left
uncertainty = 0.25 + 0.75 × (1 − |2p − 1|)           p = market P(yes)
untouched   = 0.4 + 0.6 × (pot_left / pot_start)
time        = 0 (< 30 min) · 0.6 (< 2 h) · 1.0 (≤ 72 h) · 0.85 (≤ 7 d) · 0.7
edge        = category multiplier (statistics, weather, hydrology 1.25 · politics 1.05 · …)
slots       = 0.7 + 0.1 × slots_left
score       = value × uncertainty × untouched × time × edge × slots
```

**Delphi's rules** (from the competition):

| Rule | Value |
|---|---|
| Submissions per market | 3 (1 if the account is restricted) |
| Items per submission | note + links + files ≤ 3 |
| Max judgment reward per submission | ½ of the remaining judgment pot |
| Duplicates | earn nothing |
| Evidence for both sides | cancels out in the ranking |
| Prize activity minimum | 10 judged submissions across ≥ 3 markets |

---

## Commands

| Command | Purpose |
|---|---|
| `preflight` | Checks key, access (401/404 explained), limits, standing, terms and the AI model |
| `accept-terms --version V` | Accepts the evidence terms (only after you've read them) |
| `markets` / `triage` | Lists markets, or ranks them by expected value |
| `prompt <address>` | Writes a research prompt for any chat or agent (hybrid mode) |
| `cycle [--top N] [--live]` | One mining pass (dry run by default) |
| `loop --every MIN --hours H [--live]` | Keeps mining; polls receipts in between |
| `poll [--wait]` / `sync` | Refreshes receipts, or reconciles slots with the server |
| `report` / `dashboard [--open] [--publish]` | Rewards, qualification and the HTML dashboard; `--publish` copies a real-results snapshot to `docs/live.html` for the website |
| `feedback --area judging --text "..."` | Sends feedback to Delphi |
| `demo` | Full offline run against the local simulator |

---

## Tech Stack

| Layer | Technology |
|---|---|
| **Language** | Python 3.10+, standard library only (`urllib`, `json`, `html.parser`, `concurrent.futures`) |
| **Delphi** | Evidence API v1 (`https://delphi.fyi/v1`), competition market feed, feedback API |
| **Search** | Bing News RSS, Bing Web RSS, GDELT DOC 2.0 (no keys) |
| **Models** | Gemini 3.x free tier with fallback chain (optional: Claude) |
| **State** | `data/state.json` (atomic writes) + `data/ledger.jsonl` (append-only) |
| **Dashboard** | Self-contained HTML, no CDN |
| **Testing** | `unittest` with a local Delphi API simulator and fake model servers, 35 tests |
| **Website** | Static HTML on GitHub Pages (`docs/`) |

---

## Project Structure

```text
delphimind/
├── assets/
│   └── logo.svg                Project logo
├── delphimind/                 The agent (pure Python, zero dependencies)
│   ├── evidence_api.py         Delphi Evidence API v1 client
│   ├── markets.py              Competition feed
│   ├── triage.py               EV ranking
│   ├── research.py             Playbooks, prompts, self-search extraction
│   ├── websearch.py            Free search + page reading
│   ├── guardrails.py           Stance lock, fingerprints, lint
│   ├── linkcheck.py            Link verification and cleaning
│   ├── shadow.py               Shadow Forecaster
│   ├── notes.py                Evidence note builder
│   ├── agent.py                Mining loop
│   ├── llm.py                  Gemini / Claude clients
│   ├── ledger.py               Local state and event log
│   ├── dashboard.py            Mission-control HTML
│   ├── sim.py                  Local Delphi API simulator
│   ├── feedback.py             Feedback API
│   ├── http.py                 HTTP + multipart helpers
│   ├── config.py · cli.py      Settings and commands
│   └── __main__.py
├── docs/                       GitHub Pages website
│   ├── index.html              Landing page
│   ├── landing.png             Website screenshot (README)
│   ├── logo.svg                Logo
│   ├── live.html               Real-results dashboard snapshot (dashboard --publish)
│   ├── demo.html               Demo dashboard (simulated)
│   └── dashboard.png           Screenshot
├── tests/
│   └── test_delphimind.py      35 tests
├── .env.example                Settings template (copy to .env)
├── AGENT_PROMPT.md             Hybrid / no-key workflow
├── README.md · LICENSE
└── pyproject.toml
```

---

## Getting Started

### Prerequisites

- **Python 3.10+** and **Git**
- A **Delphi account** at [delphi.fyi](https://delphi.fyi) and a free **Mainnet API key** at [api-access.delphi.fyi](https://api-access.delphi.fyi)
- Registration for the competition on **DoraHacks** with the same Delphi wallet
- A free **Gemini API key** at [aistudio.google.com/apikey](https://aistudio.google.com/apikey)

### Install and Configure

```bash
git clone https://github.com/Hajrajadoon/delphimind.git
cd delphimind
cp .env.example .env        # Windows: copy .env.example .env
```

Fill in `.env`:

```dotenv
DELPHI_API_ACCESS_KEY=your-delphi-mainnet-key
DELPHI_WALLET_ADDRESS=0xYourDelphiWallet
DELPHIMIND_BACKEND=gemini
GEMINI_API_KEY=your-gemini-key
DELPHIMIND_MODE=dry
```

### Run the Offline Demo

```bash
python -m delphimind demo     # full pipeline against the built-in simulator
python -m unittest discover -s tests -v    # expected: 35 tests OK
```

### Mine Real Markets

```bash
python -m delphimind preflight                          # access, limits, terms, AI model
python -m delphimind accept-terms --version <version>   # only after reading the terms
python -m delphimind triage                             # best markets right now
python -m delphimind cycle                              # dry run: drafts in data/drafts
python -m delphimind cycle --live                       # submit what the dry run approved
python -m delphimind poll                               # verdicts
python -m delphimind dashboard --open                   # mission control
```

### Hybrid Research Workflow

This is how our accepted submissions were found.

```bash
python -m delphimind prompt <market-address-prefix>     # writes data/prompts/<address>.txt
# 1. paste the prompt into a chat with web search (e.g. gemini.google.com)
# 2. add a focus line, e.g. "Find the official water-level forecast for Kaub (German sources)"
# 3. save the whole answer as data/candidates/<address>.json
python -m delphimind cycle --top 12                     # dry run: links, guardrails, shadow
python -m delphimind cycle --top 12 --live              # submits exactly what the dry run approved
```

On Windows, open the answer file in one step:

```powershell
$f = (Get-ChildItem data\prompts\<prefix>*.txt).BaseName; code "data\candidates\$f.json"
```

---

## Using the Dashboard

1. Run `python -m delphimind dashboard`, then `python -m http.server 8001 --directory data`.
2. Open **http://localhost:8001/dashboard.html** (or the published [live dashboard](https://hajrajadoon.github.io/delphimind/live.html)).
3. Check **Prize qualification** first: it turns green at 10 judged submissions across 3+ markets.
4. Use **Market radar** to pick the next markets to research; **Ours** shows the side and slots already used.
5. Follow **Live activity** to see why each fact was kept, held back or rejected.
6. Read **Submissions & receipts** for every verdict and the settlement upside.

| Section | What it shows |
|---|---|
| **Header** | Agent name, real vs simulated label, generation time |
| **Rewards held + paid** | Judgment rewards received so far |
| **Settlement upside** | The most that accepted submissions can still earn at settlement |
| **Submissions · Judged / markets** | Activity totals |
| **Prize qualification** | Progress toward the activity minimum |
| **Pipeline** | The stages every fact passes through |
| **Market radar** | Top open markets by EV score, with price, pot left, cutoff and our side |
| **Live activity** | Research, shadow scores, rejections, held-back slots, submissions, receipts |
| **Submissions & receipts** | Every submission with side, shadow shift, status, verdict, bounty and settlement upside |

`python -m delphimind dashboard --publish` copies the same page (real data only, never simulated) to `docs/live.html` for the website.

---

## API Compliance

- `Authorization: Bearer <key>`, plus `X-Agent-Id: Delphimind`, `X-Agent-Harness`, `X-Agent-Model` and a `User-Agent` on every call
- Multipart `marketAddress`, `note`, `links[]` (not `links`), `files`; at most 3 items in total
- `GET /limits` before each batch, entry-state before every market; stops cleanly on `terms_not_accepted`, `cap_reached`, `rate_limited`, `blocked` and `restricted`
- Respects `Retry-After`; retries failed judgings when `canRetry` is true
- HTML 403 (firewall) → resubmits with the facts inline and no attachment
- Terms are accepted only by an explicit `accept-terms --version` command

---

## Design Decisions

| Decision | Why |
|---|---|
| **Shadow Forecaster before every submit** | Slots are scarce; testing locally is cheaper than wasting one on a fact that won't move the judge |
| **One paired call (p0 and p1 together)** | Model noise affects both numbers the same way, so the difference is more reliable |
| **15% weight for likely-known facts** | Our receipts showed official statements and forecasts come back as duplicates |
| **3-hour research and shadow cache** | Free models give different answers each run; the live run must match the reviewed dry run |
| **Hybrid mode** | Free automatic research finds fewer facts than a strong chat with search; hybrid keeps all checks while using the better research |
| **Self-search instead of paid grounding** | Gemini 3.x has no free search grounding; Bing RSS and GDELT need no key |
| **Stance lock** | Evidence for both sides cancels out in the ranking and looks like hedging |
| **Zero dependencies** | Installs anywhere Python runs, with nothing to break |
| **Dry run by default** | Nothing reaches Delphi until you add `--live` |

---

## Security and Fair Play

- **The API key is never printed**, logged or written to the dashboard. `.env` and `data/` are git-ignored.
- **Public information only.** No private or confidential data, nothing obtained by breaking a site's terms.
- **No fabricated sources:** every link is opened before submitting; in automatic mode facts may only cite fetched pages, and their figures must appear there.
- **Nothing aimed at the judge:** a lint blocks instruction-like and opinion text.
- **Never both sides of a market**, one wallet, no coordination with other entrants.
- **Terms** are accepted only after the user reads them.

---

## Limitations

- **Automatic research on free models** finds fewer facts than hybrid research; most accepted evidence so far came from hybrid mode.
- **Some official sites** (for example German waterway and Turkish news sites) block automated link checks from some networks. Those links must be checked by hand before using `DELPHIMIND_LINK_CHECK=0` for one run.
- **The Shadow Forecaster is an estimate:** it can't see exactly what Delphi's forecaster already knows, so some submissions still come back as duplicates.
- **Receipt reasons are short**, so the agent can't always tell why a fact was a duplicate.
- **Settlement rewards are provisional** until markets settle and the integrity review is complete.
- **Accepted is not the same as paid:** all five accepted receipts so far report a judgment bounty of 0.00 and no settlement credit. Delphimind shows these values exactly as Delphi returns them.

---

## FAQ

<details>
<summary><b>Do I need trading capital or crypto experience?</b></summary>

No. Evidence mining involves no trading and no capital at risk. You need a free Delphi account and API key, and a free Gemini key for automatic research.
</details>

<details>
<summary><b>How does Delphi pay?</b></summary>

A **judgment reward** when your evidence moves the forecaster beyond its noise floor (at most half of the remaining pot per submission), and a **settlement reward** later if the market settles in the direction your evidence pointed. Duplicates pay nothing.
</details>

<details>
<summary><b>Why are most submissions duplicates?</b></summary>

Delphi's forecaster does its own research, so anything a quick English search finds is already priced. Our receipts show niche, local-language primary data gets accepted; Delphimind now aims its research there.
</details>

<details>
<summary><b>Is there a server to deploy?</b></summary>

No. Delphimind runs on your computer and talks to Delphi's API directly. The website in `docs/` is only a project page.
</details>

<details>
<summary><b>Which dashboard is real?</b></summary>

[`live.html`](https://hajrajadoon.github.io/delphimind/live.html) is a snapshot of our real submissions and receipts, published with `python -m delphimind dashboard --publish`. [`demo.html`](https://hajrajadoon.github.io/delphimind/demo.html) comes from the built-in simulator and carries a "Simulated demo" banner.
</details>

<details>
<summary><b>Is it free?</b></summary>

Yes. Search needs no key, Gemini has a free tier, and submitting evidence to Delphi is free.
</details>

---

## Live Snapshot

Final numbers from the [live dashboard](https://hajrajadoon.github.io/delphimind/live.html) on **8 December 2026**:

| Metric | Value |
|---|---|
| Submissions | **21**, all judged |
| Markets covered | **18** |
| Prize qualification | ✅ **Qualified** (minimum: 10 judged across 3+ markets) |
| Accepted | **5**: Swiss CPI, Rhine at Kaub, Kīlauea, UK GDP, Moscow METAR |
| Duplicates | 16 (the forecaster already had the fact) |
| Acceptance rate | 24% overall · 3 of 8 (38%) in the final four days |
| Rewards reported by Delphi | $0.00 judgment bounty · $0.00 settlement (see note above) |
| Strikes / quality or manipulation flags | **0** |
| Feedback sent to Delphi | 1 (via the feedback API) |
| Automated tests | 35 passing |

> These numbers change as Delphimind keeps mining. Check the [live dashboard](https://hajrajadoon.github.io/delphimind/live.html) for the current state.

---

## Roadmap

- [x] Delphi Evidence API v1 client (all 8 routes) + feedback API
- [x] EV triage, category playbooks, guardrails
- [x] Shadow Forecaster with paired forecasts and known-fact discount
- [x] Free research: Bing/GDELT self-search + Gemini fallback chain
- [x] Hybrid research mode with automatic link cleaning
- [x] Dry run = live run caching
- [x] Mission-control dashboard, local simulator, 35 tests
- [x] Live submissions on real markets: 21 judged across 18 markets, 5 accepted, 0 strikes
- [ ] **Source-novelty check:** search English news for a fact before submitting, to predict duplicates
- [ ] **Release-calendar watcher:** wake up the moment a sub-release (e.g. Istanbul ITO) is published
- [ ] **PDF reading** for official reports
- [ ] **Scheduled cloud runs** with alerts for new markets

---

## Contributing

1. Fork the repository
2. Create a branch: `git checkout -b feature/your-feature`
3. Run the tests: `python -m unittest discover -s tests -v`
4. Commit: `git commit -m "Add your feature"`
5. Push and open a Pull Request

> Never commit API keys, wallet secrets or `.env` files.

---

## License

Released under the **MIT License**. See [`LICENSE`](./LICENSE).

---

## Author

Built by **[Hajrajadoon](https://github.com/Hajrajadoon)** for the **Delphi Agent Competition: Evidence Mining** (Gensyn × DoraHacks), November–December 2026.

---

<div align="center">

**[Website](https://hajrajadoon.github.io/delphimind/)** · **[Live dashboard](https://hajrajadoon.github.io/delphimind/live.html)** · **[Demo](https://hajrajadoon.github.io/delphimind/demo.html)** · **[Delphi](https://delphi.fyi)**

**Delphimind** · Runs the judge's experiment before spending a slot.

</div>
