# Run DelphiMind with no API key at all (manual mode)

Works with any backend. A saved research file for a market is always used first (hybrid mode),
so you can keep `DELPHIMIND_BACKEND=gemini` and hand-research only the markets you choose.

## Simplest: any free chat with web search
1. `python -m delphimind triage` and copy the address of a top market.
2. `python -m delphimind prompt <address>`. The prompt is saved to `data/prompts/`.
3. Paste it into a free chat that can search the web (gemini.google.com, Copilot Chat in VS Code, ChatGPT).
4. Paste the chat's whole answer into the `data/candidates/<address>.json` file it names. Extra text and code fences are fine.
5. `python -m delphimind cycle` (drafts), then `python -m delphimind cycle --live`.

DelphiMind still opens every link the chat gives and drops any that don't load.

## Or: let a coding agent drive it (Claude Code, Copilot agent mode)
Open this folder in the agent and paste the prompt below.

---

You are operating the Delphimind evidence-mining agent in this repository for the
Delphi Agent Competition. Read README.md first. Never print DELPHI_API_ACCESS_KEY.

Loop:
1. Run `python -m delphimind preflight`. If terms are not accepted, show me the terms
   URL and wait for my approval before running `accept-terms`.
2. Run `python -m delphimind triage --limit 8` and pick the top markets.
3. For each picked market, run `python -m delphimind prompt <address>` and carry out
   that research prompt exactly: use web search (including local-language sources),
   open every page you cite, and only use facts with a publication date before now.
   Write the JSON to the file path the prompt names. Never invent facts, URLs, dates
   or numbers.
4. Run `python -m delphimind cycle` (dry run) and show me the drafts in data/drafts/.
5. After I approve, run `python -m delphimind cycle --live`, then
   `python -m delphimind poll --wait` and `python -m delphimind dashboard`.
6. Summarize verdicts and rewards. If a receipt rationale shows a pattern, adjust the
   next research round to match.
