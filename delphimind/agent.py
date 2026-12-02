"""The DelphiMind mining loop: preflight -> triage -> research -> shadow -> submit -> receipts."""
from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from . import guardrails
from .config import Config
from .evidence_api import TERMINAL_STATUSES, ApiError, EvidenceClient
from .ledger import Ledger, now_iso
from .linkcheck import check_url, verify_candidate_links
from .llm import Claude, Gemini, LLMError, extract_json
from .markets import Market, fetch_markets
from .notes import build_note, links_for
from .research import (SYSTEM, load_manual_candidates, mock_candidates, research_prompt,
                       self_search_research)
from .shadow import ShadowResult, evaluate
from .triage import Ranked, rank_markets


class StopCycle(Exception):
    """Stop submitting for now (terms, block, cap, rate limit)."""


@dataclass
class Plan:
    market: Market
    facts: list[dict]
    shadow: ShadowResult
    note: str
    links: list[str]
    files: list[str] = field(default_factory=list)

    @property
    def stance(self) -> str:
        return str(self.facts[0].get("direction", "")).lower()

    @property
    def key(self) -> str:
        basis = json.dumps([self.market.address, self.note, self.links, self.files], sort_keys=True)
        return hashlib.sha256(basis.encode()).hexdigest()[:32]


def say(msg: str) -> None:
    print(msg, flush=True)


class Agent:
    def __init__(self, cfg: Config, *, client: EvidenceClient | None = None, claude: Claude | None = None,
                 ledger: Ledger | None = None):
        self.cfg = cfg
        self.ledger = ledger or Ledger(cfg.data_dir)
        self.client = client
        self.claude = claude
        self.markets: list[Market] = []
        self.stopped_reason: str | None = None
        self.link_checker = check_url
        self.search_engines: dict | None = None  # tests inject fake search engines here

    # ------------------------------------------------------------ factory
    @classmethod
    def build(cls, cfg: Config) -> "Agent":
        ledger = Ledger(cfg.data_dir)
        client = None
        if cfg.delphi_api_key:
            client = EvidenceClient(cfg.base_url, cfg.delphi_api_key, agent_id=cfg.agent_id,
                                    harness=cfg.harness, model=cfg.agent_model_header, user_agent=cfg.user_agent)
        claude = None
        if cfg.backend == "anthropic" and cfg.anthropic_api_key:
            claude = Claude(cfg.anthropic_api_key, url=cfg.anthropic_url, model=cfg.model,
                            fast_model=cfg.fast_model, search_tool=cfg.web_search_tool,
                            max_searches=cfg.max_searches, on_usage=ledger.add_usage)
        elif cfg.backend == "gemini" and cfg.gemini_api_key:
            claude = Gemini(cfg.gemini_api_key, model=cfg.gemini_model, fast_model=cfg.gemini_fast_model,
                            search_model=cfg.gemini_search_model,
                            on_usage=ledger.add_usage, log=lambda msg: (say("  " + msg),
                                                                         ledger.event("ai_note", msg=msg)))
        return cls(cfg, client=client, claude=claude, ledger=ledger)

    # ---------------------------------------------------------- preflight
    def check_ai(self) -> str:
        if self.cfg.backend in ("mock", "manual"):
            return f"not needed ({self.cfg.backend} backend)"
        if not self.claude:
            return "MISSING key for the research backend"
        try:
            self.claude.ask("Reply with the single word OK.", fast=True, max_tokens=50)
            return f"ok (research: {self.claude.model}, shadow: {self.claude.fast_model})"
        except LLMError as e:
            return f"error: {e}"

    def preflight(self) -> dict:
        out: dict = {"config": self.cfg.redacted(), "ai": self.check_ai()}
        if not self.client:
            out["access"] = "no DELPHI_API_ACCESS_KEY: create a Mainnet key at https://api-access.delphi.fyi"
            return out
        try:
            limits = self.client.get_limits()
            out["limits"] = limits
            out["access"] = "ok"
        except ApiError as e:
            if e.status == 401 or "no_delphi_account" in (e.message + e.code):
                out["access"] = ("key rejected (401/no_delphi_account): sign in once at https://delphi.fyi, wait a "
                                 "minute and retry; see https://competition.delphi.fyi/key-recovery.md")
            elif e.status == 404:
                out["access"] = ("no evidence access yet (404): register on DoraHacks with your Delphi wallet and "
                                 "allow up to 15 minutes")
            else:
                out["access"] = f"error {e.status} {e.code}: {e.message}"
            return out
        try:
            terms = self.client.get_terms()
            out["terms"] = {"version": terms.get("version"), "url": terms.get("url"),
                            "acceptedAt": terms.get("acceptedAt")}
        except ApiError as e:
            out["terms"] = f"error {e.code}"
        standing = (out.get("limits") or {}).get("standing") or {}
        if standing.get("tier") == "restricted":
            out["warning"] = f"account restricted: {standing.get('restrictedReasons')}"
        return out

    # ----------------------------------------------------------- markets
    def load_markets(self) -> list[Market]:
        self.markets = fetch_markets(self.cfg.markets_url, self.cfg.user_agent)
        snap = self.cfg.data_dir / "markets_snapshot.json"
        snap.write_text(json.dumps([m.raw for m in self.markets], default=str), encoding="utf-8")
        for m in self.markets:
            self.ledger.market(m.address)["question"] = m.question
        self.ledger.save()
        return self.markets

    def slots_used_map(self) -> dict[str, int]:
        return {a: len(v.get("submissions", [])) for a, v in self.ledger.state["markets"].items()}

    def triage(self) -> list[Ranked]:
        if not self.markets:
            self.load_markets()
        per_market = 3
        if self.client:
            try:
                lim = self.client.get_limits()
                per_market = int((lim.get("standing") or {}).get("submissionsPerMarket")
                                 or lim.get("submissionsPerMarket") or 3)
            except ApiError:
                pass
        return rank_markets(self.markets, slots_used=self.slots_used_map(), margin_min=self.cfg.cutoff_margin_min,
                            min_odds=self.cfg.min_odds, max_odds=self.cfg.max_odds, per_market_slots=per_market)

    def sync_from_server(self) -> int:
        """Reconcile local memory with the server's submission list (source of truth for slots)."""
        if not self.client:
            return 0
        n = 0
        for item in self.client.iter_submissions():
            sid = item.get("id")
            for mr in item.get("markets") or []:
                addr = str(mr.get("marketAddress") or "").lower()
                if not addr:
                    continue
                m = self.ledger.market(addr)
                if sid and sid not in m["submissions"]:
                    m["submissions"].append(sid)
                    n += 1
            if sid:
                self.ledger.update_receipt(item)
        self.ledger.save()
        return n

    # ---------------------------------------------------------- research
    def research(self, market: Market) -> dict:
        mstate = self.ledger.market(market.address)
        already = [s.get("_meta", {}).get("facts_summary", "") for sid, s in self.ledger.state["submissions"].items()
                   if s.get("_market") == market.address]
        already = [a for a in already if a]
        backend = self.cfg.backend
        manual_file = self.cfg.data_dir / "candidates" / f"{market.address}.json"
        if backend not in ("mock", "manual") and manual_file.is_file():
            # Hybrid: a research answer you saved by hand (e.g. from gemini.google.com) is used first.
            say(f"  using your saved research: {manual_file}")
            backend = "manual"
        cache = self.cfg.data_dir / "research_cache" / f"{market.address}.json"
        if backend in ("anthropic", "gemini") and cache.is_file() and self.cfg.research_ttl_h > 0:
            import time as _t
            age_h = (_t.time() - cache.stat().st_mtime) / 3600
            if age_h < self.cfg.research_ttl_h:
                try:
                    cached = json.loads(cache.read_text(encoding="utf-8"))
                    say(f"  reusing research from {age_h * 60:.0f} min ago (same facts as your last dry run)")
                    backend = "cache"
                except ValueError:
                    cached = None
        if backend == "cache":
            data = cached
        elif backend == "mock":
            data = mock_candidates(market)
        elif backend == "manual":
            path = self.cfg.data_dir / "candidates" / f"{market.address}.json"
            if not path.is_file():
                return {"candidates": [], "note": f"no manual candidates file at {path}"}
            data = load_manual_candidates(path)
        else:
            if not self.claude:
                need = "GEMINI_API_KEY (free: https://aistudio.google.com/apikey)" if backend == "gemini" \
                    else "ANTHROPIC_API_KEY"
                raise RuntimeError(f"{backend} backend needs {need} (or set DELPHIMIND_BACKEND=manual)")
            if backend == "gemini" and self.cfg.search_mode == "self":
                data = self_search_research(self.claude, market, lessons=self.ledger.state["lessons"],
                                            already=already, log=say, engines=self.search_engines,
                                            dump_dir=self.cfg.data_dir / "research")
            else:
                text = self.claude.ask(research_prompt(market, lessons=self.ledger.state["lessons"],
                                                       already=already), system=SYSTEM, web=True, max_tokens=8000)
                data = extract_json(text)
        cands = [c for c in (data.get("candidates") or []) if isinstance(c, dict)]
        data["candidates"] = cands
        if backend in ("anthropic", "gemini"):
            try:
                cache.parent.mkdir(parents=True, exist_ok=True)
                cache.write_text(json.dumps(data, ensure_ascii=False, default=str), encoding="utf-8")
            except OSError:
                pass
        self.ledger.state["baselines"][market.address] = {
            "at": now_iso(), "p_yes": data.get("p_yes"), "summary": data.get("baseline_summary", "")}
        self.ledger.save()
        self.ledger.event("research", market=market.address, backend=backend, candidates=len(cands),
                          p_yes=data.get("p_yes"), stance=mstate.get("stance"))
        return data

    # -------------------------------------------------------------- plan
    def plan(self, market: Market, research: dict, slots_left: int) -> list[Plan]:
        mstate = self.ledger.market(market.address)
        stance = mstate.get("stance")
        valid: list[dict] = []
        for c in research.get("candidates", []):
            chk = guardrails.check_candidate(c, stance=stance, known_fingerprints=mstate["fingerprints"])
            if chk.ok:
                c["direction"] = str(c["direction"]).lower()
                valid.append(c)
            else:
                self.ledger.event("candidate_rejected", market=market.address, errors=chk.errors,
                                  fact=str(c.get("fact", ""))[:160])
                say(f"        rejected: {'; '.join(chk.errors)} | {str(c.get('fact', ''))[:80]}")
        if self.cfg.link_check and self.cfg.backend != "mock":
            checked = []
            for c in valid:
                ok, notes = verify_candidate_links(c, self.link_checker)
                if ok:
                    checked.append(c)
                    if notes:
                        self.ledger.event("link_note", market=market.address, notes=notes)
                else:
                    self.ledger.event("candidate_rejected", market=market.address, errors=notes,
                                      fact=str(c.get("fact", ""))[:160])
                    say(f"        rejected: {'; '.join(notes)} | {str(c.get('source_url', ''))[:90]}")
            valid = checked
        if not valid:
            return []
        if not stance:
            # Lock the side that the strongest evidence supports; never hedge.
            weight = {"yes": 0.0, "no": 0.0}
            for c in valid:
                weight[c["direction"]] += float(c.get("strength", 0) or 0)
            stance = max(weight, key=weight.get)
            valid = [c for c in valid if c["direction"] == stance]
        valid.sort(key=lambda c: float(c.get("strength", 0) or 0), reverse=True)

        baseline = (self.ledger.state["baselines"].get(market.address) or {}).get("summary", "")
        evaluator = self.claude if self.cfg.backend in ("anthropic", "gemini") else None
        scache = self.ledger.state.setdefault("shadow_cache", {})

        def evaluate_cached(facts: list[dict]) -> ShadowResult:
            """Same facts -> same score for research_ttl_h hours, so a live run repeats the dry-run decision."""
            import time as _t
            key = market.address + "|" + "|".join(
                guardrails.fact_fingerprint(f.get("fact", ""), f.get("source_url", "")) for f in facts)
            hit = scache.get(key)
            if hit and (_t.time() - hit.get("t", 0)) < self.cfg.research_ttl_h * 3600:
                return ShadowResult(hit["p_without"], hit["p_with"], hit["known"], hit["verifiable"],
                                    hit.get("rationale", ""), hit.get("method", "") + " (cached)")
            r = evaluate(evaluator, market, baseline, facts)
            scache[key] = {"t": _t.time(), "p_without": r.p_without, "p_with": r.p_with, "known": r.already_known,
                           "verifiable": r.verifiable, "rationale": r.rationale, "method": r.method}
            if len(scache) > 400:
                for k in sorted(scache, key=lambda k: scache[k].get("t", 0))[:100]:
                    scache.pop(k, None)
            self.ledger.save()
            return r
        scored: list[tuple[float, dict, ShadowResult]] = []
        for c in valid[:4]:
            r = evaluate_cached([c])
            self.ledger.event("shadow", market=market.address, shift=round(r.shift, 4), method=r.method,
                              p_without=round(r.p_without, 3), p_with=round(r.p_with, 3), known=r.already_known,
                              fact=str(c.get("fact", ""))[:160])
            why = ("likely already known, counted at 15%" if r.already_known else "unverifiable" if not r.verifiable else
                   "points the other way" if r.shift > 0 and r.direction != c["direction"] else "")
            say(f"        shadow: {r.p_without:.2f}->{r.p_with:.2f} (shift {r.shift * 100:.1f} pp){' - ' + why if why else ''}"
                f" | {str(c.get('fact', ''))[:90]}")
            if r.shift > 0 and r.direction == c["direction"]:
                scored.append((r.shift, c, r))
        scored.sort(key=lambda t: t[0], reverse=True)

        plans: list[Plan] = []
        used: set[int] = set()
        budget = min(slots_left, self.cfg.slots_per_cycle)
        for i, (shift, c, r) in enumerate(scored):
            if len(plans) >= budget:
                break
            if i in used:
                continue
            facts, res = [c], r
            if self.cfg.bundle and i + 1 < len(scored) and (i + 1) not in used:
                c2 = scored[i + 1][1]
                rb = evaluate_cached([c, c2])
                # Bundle only if it clearly beats the single fact (else keep c2 for a later slot).
                if rb.shift >= shift * 1.25 and rb.direction == c["direction"]:
                    facts, res = [c, c2], rb
                    used.add(i + 1)
            if res.shift < self.cfg.min_shift:
                self.ledger.event("held_back", market=market.address, shift=round(res.shift, 4),
                                  reason=f"below min_shift {self.cfg.min_shift}")
                continue
            used.add(i)
            note = build_note(market, facts)
            lint = guardrails.lint_note(note)
            if not lint.ok:
                self.ledger.event("note_rejected", market=market.address, errors=lint.errors)
                continue
            links = links_for(facts, max_links=2)
            files = [str(f) for fact in facts for f in (fact.get("files") or [])][: 3 - 1 - len(links)]
            plans.append(Plan(market, facts, res, note, links, files))
        return plans

    # ------------------------------------------------------------ submit
    def submit(self, plan: Plan) -> dict | None:
        addr = plan.market.address
        fps = [guardrails.fact_fingerprint(f.get("fact", ""), f.get("source_url", "")) for f in plan.facts]
        if self.cfg.mode != "live" or not self.client:
            ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
            draft = {"market": addr, "question": plan.market.question, "note": plan.note, "links": plan.links,
                     "files": plan.files, "stance": plan.stance, "shadow_shift": round(plan.shadow.shift, 4),
                     "shadow": plan.shadow.__dict__}
            p = self.cfg.data_dir / "drafts" / f"{ts}_{addr[:10]}.json"
            p.write_text(json.dumps(draft, indent=2), encoding="utf-8")
            self.ledger.event("draft", market=addr, path=str(p), shift=round(plan.shadow.shift, 4),
                              stance=plan.stance)
            say(f"  [dry-run] draft written: {p}")
            return None

        # Live: entry-state is the authority on whether we may submit right now.
        es = self.client.get_entry_state(addr)
        if not es.get("canSubmit"):
            reason = es.get("reason")
            self.ledger.event("entry_blocked", market=addr, reason=reason)
            if reason in ("blocked", "terms_not_accepted", "rate_limited"):
                raise StopCycle(f"entry-state: {reason}")
            return None
        pending = self.ledger.state["pending"].setdefault(plan.key, {
            "idempotency_key": f"dm-{uuid.uuid4().hex}", "market": addr, "created": now_iso()})
        self.ledger.save()
        try:
            status, sub = self.client.submit(addr, plan.note, plan.links, plan.files,
                                             idempotency_key=pending["idempotency_key"])
        except ApiError as e:
            self.ledger.event("submit_error", market=addr, status=e.status, code=e.code, message=e.message)
            if e.code in ("terms_not_accepted", "forbidden", "cap_reached", "rate_limited", "unauthorized"):
                raise StopCycle(f"{e.code}: {e.message}")
            if e.code == "firewall_blocked" and plan.files:
                say("  firewall blocked an attachment; resubmitting with facts inline and no files")
                plan.files = []
                self.ledger.state["pending"].pop(plan.key, None)
                return self.submit(plan)
            return None
        self.ledger.state["pending"].pop(plan.key, None)
        meta = {"shadow_shift": round(plan.shadow.shift, 4), "p_without": plan.shadow.p_without,
                "p_with": plan.shadow.p_with, "facts_summary": " | ".join(str(f.get('fact'))[:140] for f in plan.facts),
                "links": plan.links, "http_status": status, "question": plan.market.question}
        self.ledger.record_submission(addr, sub, plan.stance, fps, meta)
        self.ledger.event("submitted", market=addr, id=sub.get("id"), status=sub.get("status"), http=status,
                          code=sub.get("code"), stance=plan.stance, shift=meta["shadow_shift"])
        say(f"  submitted {sub.get('id')} -> {sub.get('status')} {sub.get('code') or ''}")
        return sub

    # ----------------------------------------------------------- receipts
    def poll(self, wait: bool = False) -> list[dict]:
        if not self.client:
            return []
        updated = []
        for sid, rec in list(self.ledger.state["submissions"].items()):
            states = [((m.get("bounty") or {}).get("state")) for m in rec.get("markets") or []]
            final = rec.get("status") in TERMINAL_STATUSES and "held" not in states
            if final:
                continue
            try:
                sub = (self.client.wait_for_submission(sid, timeout_s=900) if wait
                       else self.client.get_submission(sid)[0])
            except ApiError as e:
                self.ledger.event("poll_error", id=sid, code=e.code)
                continue
            if rec.get("status") == "failed" or sub.get("status") == "failed":
                if sub.get("canRetry"):
                    try:
                        self.client.retry_submission(sid)
                        self.ledger.event("retried", id=sid)
                    except ApiError as e:
                        self.ledger.event("retry_error", id=sid, code=e.code)
            def sig(r):
                return [(m.get("status"), m.get("verdict"), (m.get("bounty") or {}).get("state"),
                         (m.get("bounty") or {}).get("amount")) for m in r.get("markets") or []]
            changed = sig(rec) != sig(sub) or rec.get("status") != sub.get("status")
            self.ledger.update_receipt(sub)
            updated.append(sub)
            if not changed:
                continue
            for mr in sub.get("markets") or []:
                if not mr.get("verdict"):
                    continue  # still queued/judging: nothing to report yet
                self.ledger.event("receipt", id=sid, market=mr.get("marketAddress"), status=sub.get("status"),
                                  verdict=mr.get("verdict"), bounty=(mr.get("bounty") or {}).get("amount"),
                                  bounty_state=(mr.get("bounty") or {}).get("state"),
                                  settlement_up_to=mr.get("settlementUpTo"), reason=str(mr.get("reason"))[:300])
        return updated

    # -------------------------------------------------------------- cycle
    def cycle(self, top: int | None = None, only: list[str] | None = None) -> dict:
        top = top or self.cfg.top_markets
        summary = {"researched": 0, "plans": 0, "submitted": 0, "drafts": 0, "stopped": None}
        say(f"DelphiMind cycle | mode={self.cfg.mode} backend={self.cfg.backend}")
        if self.client and self.cfg.mode == "live":
            terms = self.client.get_terms()
            if not terms.get("acceptedAt"):
                summary["stopped"] = (f"terms v{terms.get('version')} not accepted. Read {terms.get('url')} and "
                                      f"run: python -m delphimind accept-terms --version {terms.get('version')}")
                say("  " + summary["stopped"])
                return summary
            try:
                self.sync_from_server()
            except ApiError as e:
                say(f"  (sync skipped: {e.code})")
        self.load_markets()
        ranked = self.triage()
        chosen = ranked[:top]
        # Markets you researched by hand (data/candidates/<address>.json) are always included.
        cand_dir = self.cfg.data_dir / "candidates"
        saved = {p.stem.lower() for p in cand_dir.glob("*.json")} if cand_dir.is_dir() else set()
        extra = [r for r in ranked[top:] if r.market.address in saved]
        if only:
            pref = [o.lower() for o in only]
            chosen = [r for r in ranked if any(r.market.address.startswith(x) for x in pref)]
            extra = []
        say(f"  {len(self.markets)} markets, {len(ranked)} open & eligible; researching "
            + (f"{len(chosen)} chosen market(s)" if only else f"top {min(top, len(ranked))}")
            + (f" + {len(extra)} with your saved research" if extra else ""))
        for r in chosen + extra:
            m = r.market
            slots_left = r.slots_left
            if self.client and self.cfg.mode == "live":
                try:
                    es = self.client.get_entry_state(m.address)
                except ApiError as e:
                    say(f"  skip {m.short(60)}: entry-state {e.code}")
                    continue
                if not es.get("canSubmit"):
                    say(f"  skip {m.short(60)}: {es.get('reason')}")
                    if es.get("reason") in ("blocked", "terms_not_accepted", "rate_limited"):
                        summary["stopped"] = es.get("reason")
                        break
                    continue
                slots_left = min(slots_left, int(es.get("remainingOnMarket", slots_left)))
                if slots_left <= 0:
                    continue
            say(f"\n> {m.short(90)}\n  score={r.score} | " + " | ".join(r.reasons))
            try:
                res = self.research(m)
            except Exception as e:
                say(f"  research failed: {type(e).__name__}: {e}")
                self.ledger.event("research_error", market=m.address, error=f"{type(e).__name__}: {e}")
                if isinstance(e, LLMError) and "quota" in str(e).lower():
                    summary["stopped"] = str(e)
                    break
                continue
            summary["researched"] += 1
            plans = self.plan(m, res, slots_left)
            summary["plans"] += len(plans)
            if not plans:
                if not res.get("candidates"):
                    say("  no usable dated facts found this time; slot saved for later")
                else:
                    say(f"  no fact moved the forecast by {self.cfg.min_shift * 100:.0f}+ pp; slot saved for later")
            for p in plans:
                say(f"  plan: stance={p.stance.upper()} shadow shift={p.shadow.shift:.3f} "
                    f"({p.shadow.p_without:.2f}->{p.shadow.p_with:.2f}) links={len(p.links)}")
                try:
                    sub = self.submit(p)
                except StopCycle as e:
                    summary["stopped"] = str(e)
                    say(f"  STOP: {e}")
                    break
                if sub:
                    summary["submitted"] += 1
                elif self.cfg.mode != "live":
                    summary["drafts"] += 1
            if summary["stopped"]:
                break
        self.poll()
        self.ledger.event("cycle", **summary)
        return summary

    # ------------------------------------------------------------- stats
    def stats(self) -> dict:
        subs = self.ledger.state["submissions"]
        judged_markets: set[str] = set()
        judged = 0
        held = paid = voided = settle_up = 0.0
        verdicts: dict[str, int] = {}
        for s in subs.values():
            for mr in s.get("markets") or []:
                v = mr.get("verdict")
                if v:
                    verdicts[v] = verdicts.get(v, 0) + 1
                    if v != "manipulation":
                        judged += 1
                        judged_markets.add(str(mr.get("marketAddress")).lower())
                b = mr.get("bounty") or {}
                amt = _usdc(b.get("amount"))
                if b.get("state") == "held":
                    held += amt
                elif b.get("state") == "paid":
                    paid += amt
                elif b.get("state") == "voided":
                    voided += amt
                settle_up += _usdc(mr.get("settlementUpTo"))
        return {"submissions": len(subs), "judged": judged, "judged_markets": len(judged_markets),
                "qualified": judged >= 10 and len(judged_markets) >= 3, "held_usdc": round(held, 4),
                "paid_usdc": round(paid, 4), "voided_usdc": round(voided, 4),
                "settlement_up_to_usdc": round(settle_up, 4), "verdicts": verdicts,
                "usage": self.ledger.state.get("usage", {})}


def _usdc(v) -> float:
    try:
        return int(str(v)) / 1e6
    except (TypeError, ValueError):
        return 0.0
