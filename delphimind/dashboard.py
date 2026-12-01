"""Self-contained HTML mission-control dashboard (no CDN, works offline)."""
from __future__ import annotations

import html
import json
from datetime import datetime, timezone
from pathlib import Path

from .markets import Market
from .triage import rank_markets

TEMPLATE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Delphimind · Mission Control</title>
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns=%27http://www.w3.org/2000/svg%27 viewBox=%270 0 64 64%27%3E%3Ccircle cx=%2732%27 cy=%2732%27 r=%2728%27 fill=%27none%27 stroke=%27%233ee6c4%27 stroke-width=%274%27/%3E%3Ccircle cx=%2732%27 cy=%2732%27 r=%278%27 fill=%27%23f5c451%27/%3E%3C/svg%3E">
<style>
:root{--bg:#07090f;--panel:#0e1320;--line:#1c2438;--ink:#e8ecf5;--mute:#8a94ad;--gold:#f5c451;--teal:#3ee6c4;--red:#ff6b7a;--blue:#6ea8ff}
*{box-sizing:border-box}body{margin:0;background:radial-gradient(1200px 600px at 80% -10%,#1a1f3a 0,transparent 60%),var(--bg);color:var(--ink);font:14px/1.5 ui-sans-serif,system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
header{display:flex;align-items:center;gap:16px;padding:28px 36px 8px}
.logo{width:44px;height:44px}
h1{font-size:26px;margin:0;letter-spacing:.5px}h1 span{color:var(--gold)}
.sub{color:var(--mute);font-size:13px}
.wrap{padding:12px 36px 48px;display:grid;gap:18px}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:14px}
.card{background:linear-gradient(180deg,#111829,#0c111d);border:1px solid var(--line);border-radius:14px;padding:16px 18px}
.k{color:var(--mute);font-size:12px;text-transform:uppercase;letter-spacing:.8px}
.v{font-size:28px;font-weight:700;margin-top:4px;font-variant-numeric:tabular-nums}
.v.gold{color:var(--gold)}.v.teal{color:var(--teal)}
.bar{height:8px;background:#1a2236;border-radius:6px;overflow:hidden;margin-top:10px}.bar i{display:block;height:100%;background:linear-gradient(90deg,var(--teal),var(--gold))}
.grid2{display:grid;grid-template-columns:1.4fr 1fr;gap:18px}@media(max-width:1000px){.grid2{grid-template-columns:1fr}}
h2{font-size:15px;margin:0 0 12px;color:#cfd6e8;letter-spacing:.4px}
table{width:100%;border-collapse:collapse;font-size:13px}th{color:var(--mute);font-weight:500;text-align:left;padding:8px 6px;border-bottom:1px solid var(--line)}
td{padding:9px 6px;border-bottom:1px solid #141b2b;vertical-align:top}
.q{max-width:420px}.pill{display:inline-block;padding:2px 8px;border-radius:999px;font-size:11px;font-weight:600}
.yes{background:#0f3b33;color:var(--teal)}.no{background:#3b1520;color:var(--red)}.neutral{background:#1d2540;color:var(--blue)}
.odds{position:relative;width:110px;height:8px;background:#3b1520;border-radius:6px;display:inline-block;vertical-align:middle}.odds b{position:absolute;left:0;top:0;bottom:0;background:var(--teal);border-radius:6px}
.score{display:inline-block;height:8px;background:linear-gradient(90deg,var(--blue),var(--gold));border-radius:6px;vertical-align:middle}
.tl{max-height:520px;overflow:auto}.ev{display:flex;gap:10px;padding:7px 0;border-bottom:1px dashed #182036;font-size:12.5px}
.ev .t{color:var(--mute);min-width:118px;font-variant-numeric:tabular-nums}.ev .e{font-weight:600;min-width:104px}
.e.submitted{color:var(--gold)}.e.receipt{color:var(--teal)}.e.shadow{color:var(--blue)}.e.held_back,.e.candidate_rejected,.e.note_rejected{color:var(--mute)}.e.submit_error,.e.research_error{color:var(--red)}
.flow{display:flex;flex-wrap:wrap;gap:8px;align-items:center;color:var(--mute);font-size:12.5px}.flow span{border:1px solid var(--line);padding:6px 10px;border-radius:9px;background:#0b1020;color:var(--ink)}
footer{color:var(--mute);font-size:12px;padding:0 36px 30px}
.muted{color:var(--mute)}
</style></head><body>
<header>
<svg class="logo" viewBox="0 0 64 64"><defs><linearGradient id="g" x1="0" x2="1"><stop offset="0" stop-color="#3ee6c4"/><stop offset="1" stop-color="#f5c451"/></linearGradient></defs>
<circle cx="32" cy="32" r="29" fill="none" stroke="url(#g)" stroke-width="3"/><path d="M12 32c6-10 14-15 20-15s14 5 20 15c-6 10-14 15-20 15s-14-5-20-15z" fill="none" stroke="url(#g)" stroke-width="3"/><circle cx="32" cy="32" r="7" fill="url(#g)"/></svg>
<div><h1>Delphi<span>mind</span></h1><div class="sub">Evidence-mining agent · Delphi Agent Competition · __LABEL__ · generated __GENERATED__</div></div>
</header>
<div class="wrap">
<div id="simbanner" style="display:none;border:1px solid #f5c451;background:#2a2210;color:#f5c451;border-radius:12px;padding:12px 16px;font-weight:600">
SIMULATED DEMO: markets, submissions and rewards on this page come from DelphiMind's built-in Delphi simulator, not from real Delphi markets.</div>
<div class="kpis" id="kpis"></div>
<div class="card"><h2>Pipeline</h2><div class="flow">
<span>markets.json</span>→<span>EV triage</span>→<span>category playbook research</span>→<span>guardrails (stance lock · dedupe · cutoff)</span>→<span>Shadow Forecaster (paired p_without / p_with)</span>→<span>submit · idempotent</span>→<span>receipts → lessons</span></div></div>
<div class="grid2">
<div class="card"><h2>Market radar: where the next dollar is</h2><table id="radar"><thead><tr><th>Market</th><th>P(yes)</th><th>Pot left</th><th>Cutoff</th><th>Score</th><th>Ours</th></tr></thead><tbody></tbody></table></div>
<div class="card"><h2>Live activity</h2><div class="tl" id="tl"></div></div>
</div>
<div class="card"><h2>Submissions &amp; receipts</h2><table id="subs"><thead><tr><th>When</th><th>Market</th><th>Side</th><th>Shadow shift</th><th>Status</th><th>Verdict</th><th>Bounty</th><th>Settlement up to</th></tr></thead><tbody></tbody></table></div>
</div>
<footer>Public information only · never both sides of a market · facts, not opinions. Delphimind __VERSION__</footer>
<script>
const D = __DATA__;
const $ = s => document.querySelector(s);
if (D.simulated) { $('#simbanner').style.display = 'block'; document.title = 'Delphimind · SIMULATED DEMO'; }
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const usd = v => '$' + (Number(v)||0).toFixed(2);
const s = D.stats;
const kp = [
 ['Rewards held + paid', usd(s.held_usdc + s.paid_usdc), 'gold'],
 ['Settlement upside', usd(s.settlement_up_to_usdc), 'teal'],
 ['Submissions', s.submissions, ''],
 ['Judged / markets', s.judged + ' / ' + s.judged_markets, ''],
];
$('#kpis').innerHTML = kp.map(([k,v,c]) => `<div class="card"><div class="k">${k}</div><div class="v ${c}">${v}</div></div>`).join('') +
 `<div class="card"><div class="k">Prize qualification</div><div class="v ${s.qualified?'teal':''}">${s.qualified?'Qualified':'In progress'}</div>
 <div class="bar"><i style="width:${Math.min(100, (Math.min(s.judged,10)/10*70 + Math.min(s.judged_markets,3)/3*30))}%"></i></div>
 <div class="muted" style="font-size:12px;margin-top:6px">${Math.min(s.judged,10)}/10 judged · ${Math.min(s.judged_markets,3)}/3 markets</div></div>`;
const maxScore = Math.max(1e-9, ...D.radar.map(r => r.score));
$('#radar tbody').innerHTML = D.radar.map(r => `<tr><td class="q">${esc(r.q)}<div class="muted" style="font-size:11px">${esc(r.cat)}</div></td>
 <td><span class="odds"><b style="width:${(r.p*100).toFixed(0)}%"></b></span> ${(r.p*100).toFixed(0)}%</td>
 <td>${usd(r.pot)}</td><td>${esc(r.cutoff)}</td>
 <td><span class="score" style="width:${(r.score/maxScore*80).toFixed(0)}px"></span></td>
 <td>${r.stance?`<span class="pill ${r.stance}">${r.stance.toUpperCase()}</span>`:''} ${r.used?r.used+'/3':''}</td></tr>`).join('') || '<tr><td colspan=6 class="muted">No open markets in snapshot.</td></tr>';
$('#tl').innerHTML = D.events.map(e => `<div class="ev"><div class="t">${esc(e.ts.replace('T',' ').slice(0,16))}</div><div class="e ${esc(e.event)}">${esc(e.event)}</div><div>${esc(e.text)}</div></div>`).join('') || '<div class="muted">No activity yet.</div>';
$('#subs tbody').innerHTML = D.subs.map(x => `<tr><td>${esc((x.createdAt||'').replace('T',' ').slice(0,16))}</td><td class="q">${esc(x.q)}</td>
 <td>${x.stance?`<span class="pill ${x.stance}">${x.stance.toUpperCase()}</span>`:''}</td><td>${x.shift!=null?(x.shift*100).toFixed(1)+' pp':''}</td>
 <td><span class="pill neutral">${esc(x.status)}</span></td><td>${esc(x.verdict||'')}<div class="muted" style="font-size:11px">${esc(x.reason||'')}</div></td>
 <td>${usd(x.bounty)} <span class="muted">${esc(x.bstate||'')}</span></td><td>${usd(x.settle)}</td></tr>`).join('') || '<tr><td colspan=8 class="muted">No submissions yet.</td></tr>';
</script></body></html>"""


def _usdc(v) -> float:
    try:
        return int(str(v)) / 1e6
    except (TypeError, ValueError):
        return 0.0


def _event_text(e: dict) -> str:
    k = e.get("event")
    q = e.get("market", "")
    if k == "submitted":
        return f"{str(e.get('stance','')).upper()} · shift {e.get('shift')} · {e.get('status')} · {q[:12]}"
    if k == "receipt":
        return f"{e.get('verdict')} · bounty {_usdc(e.get('bounty')):.2f} ({e.get('bounty_state')}) · {e.get('reason','')[:90]}"
    if k == "shadow":
        return f"{e.get('p_without')}→{e.get('p_with')} shift {e.get('shift')} · {str(e.get('fact',''))[:80]}"
    if k == "cycle":
        return f"researched {e.get('researched')} · plans {e.get('plans')} · submitted {e.get('submitted')} · drafts {e.get('drafts')}"
    if k == "research":
        return f"{e.get('candidates')} candidates · p_yes {e.get('p_yes')} · {q[:12]}"
    if k == "held_back":
        return f"slot saved: shift {e.get('shift')} {e.get('reason', '')}"
    if k in ("candidate_rejected", "note_rejected"):
        return f"{'; '.join(e.get('errors') or [])[:110]}"
    rest = {kk: vv for kk, vv in e.items() if kk not in ("ts", "event")}
    return json.dumps(rest, default=str)[:140]


def render(agent, out: Path | None = None, label: str = "") -> Path:
    from . import __version__
    led = agent.ledger
    out = out or (agent.cfg.data_dir / "dashboard.html")
    markets: list[Market] = []
    snap = agent.cfg.data_dir / "markets_snapshot.json"
    if snap.is_file():
        try:
            markets = [Market.from_json(d) for d in json.loads(snap.read_text(encoding="utf-8"))]
        except ValueError:
            markets = []
    qmap = {m.address: m.question for m in markets}
    used = {a: len(v.get("submissions", [])) for a, v in led.state["markets"].items()}
    ranked = rank_markets(markets, slots_used=used, margin_min=agent.cfg.cutoff_margin_min, per_market_slots=99)
    radar = [{"q": r.market.short(110), "cat": r.market.category_label, "p": r.market.odds_yes,
              "pot": r.market.left_judgement, "score": r.score,
              "cutoff": (r.market.cutoff_at.strftime("%b %d %H:%M") if r.market.cutoff_at else ""),
              "stance": led.state["markets"].get(r.market.address, {}).get("stance"),
              "used": used.get(r.market.address, 0)} for r in ranked[:14]]
    subs = []
    for sid, s in led.state["submissions"].items():
        mr = (s.get("markets") or [{}])[0] or {}
        addr = s.get("_market") or str(mr.get("marketAddress", "")).lower()
        meta = s.get("_meta") or {}
        subs.append({"createdAt": s.get("createdAt", ""), "q": qmap.get(addr) or meta.get("question") or addr,
                     "stance": s.get("_stance"), "shift": meta.get("shadow_shift"), "status": s.get("status"),
                     "verdict": mr.get("verdict"), "reason": str(mr.get("reason") or "")[:140],
                     "bounty": _usdc((mr.get("bounty") or {}).get("amount")),
                     "bstate": (mr.get("bounty") or {}).get("state"), "settle": _usdc(mr.get("settlementUpTo"))})
    subs.sort(key=lambda x: x["createdAt"], reverse=True)
    events = [{"ts": e.get("ts", ""), "event": e.get("event", ""), "text": _event_text(e)}
              for e in led.events()[-80:]][::-1]
    data = {"stats": agent.stats(), "radar": radar, "subs": subs, "events": events,
            "simulated": bool(led.state.get("simulated"))}
    payload = json.dumps(data, default=str).replace("</", "<\\/")
    gen = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    if not label:
        label = "SIMULATED DEMO" if data["simulated"] else "real results"
    page = (TEMPLATE.replace("__DATA__", payload).replace("__GENERATED__", html.escape(gen))
            .replace("__LABEL__", html.escape(label))
            .replace("__VERSION__", html.escape(__version__)))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8")
    return out
