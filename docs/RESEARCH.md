# Prior art review (2026-12-27)

Sources were read on 2026-12-27. Anything we could not verify is marked as such.
This file feeds the "Comparison" section of the README.

## Claude Code's own behaviour (official docs, code.claude.com/docs/en/skills, /hooks)

- Every skill's **name** is always listed. When the listing budget runs out, **descriptions** are dropped,
  starting with the least-invoked skills. Skills do not disappear from the list entirely, but a skill
  listed without its description is in practice almost never chosen.
  (This corrects our initial assumption that "skills over the budget silently fall off the list".)
- Budget: 1% of the context window by default. `skillListingBudgetFraction`, `SLASH_COMMAND_TOOL_CHAR_BUDGET`,
  `skillListingMaxDescChars` (default 1,536 characters per entry), and `skillOverrides: "name-only"`.
  The setting names come from the skills page and have not yet been checked against the settings reference.
- `disable-model-invocation: true` takes a skill out of the listing; the user can still run it with `/name`.
  Whether the model can still call it through the Skill tool is **unclear**; the docs contradict each other.
  We test it in phase 0.
- Duplicate names: enterprise > personal > project; plugin skills are namespaced (`plugin:skill`).
- `UserPromptSubmit` hook: reads `prompt` from stdin JSON. Returns `hookSpecificOutput.additionalContext`
  or plain stdout, which is injected as a system reminder. The limit is **10,000 characters** (output over
  that is written to a file and only a preview is injected). Default timeout is 30 s, and if it times out the
  output is discarded. On Windows it runs under Git Bash or PowerShell; with exec form (`args`) no shell is needed.
- Plugins can ship hooks in `hooks/hooks.json`, using `${CLAUDE_PLUGIN_ROOT}` and `${CLAUDE_PLUGIN_DATA}`.

Consequence: hook-based injection is officially supported and roughly 600 tokens (about 2.4k characters)
fits easily under the limit. **Saving tokens, however, also requires taking skills out of Claude Code's
native listing**; otherwise the router only adds to the cost. See PLAN.md, "library mode".

## SkillRoute (jestatsio/skillroute, formerly erichare/skillroute). The closest competitor

- Python, standard library only, MIT, v0.6.0 (2026-09-30), Beta, about 42 stars. The repo has moved
  (PyPI shows a provenance warning).
- Retrieval: local token matching (default), SQLite FTS5 (BM25), and remote vector search through Astra DB.
  These are blended with weights `lexical/semantic/repo_context/graph`, with a grid-search tuner.
  **No local embedding model is named**, and there is no reranker.
- Integration: an MCP server (`skillroute.route/search/inspect_skill`, `npx @skillroute/mcp-server` →
  `uvx skillroute`) plus a "router skill" that tells the model to "ask SkillRoute first". There is a
  `SessionStart` hook mode, but its behaviour is undocumented. **We found no per-message automatic
  injection through `UserPromptSubmit`.**
- Uncertainty: `confidence_floor` and `clarification_gap` lead to a clarifying question. The confidence
  score is not calibrated. There is no explicit "no skill needed" output.
- Evaluation: a golden-routes JSON and a tuner score (pass rate + MRR + clarification). **No recall, latency
  or token figures are published.** A demo with 712 skills exists, but it is not a benchmark.
- Strengths: Skill Atlas (graph UI), multiple harness support (Codex and others), spec validator,
  lockfile against "rug-pull" attacks.
- Gaps: depends on a tool call, no measured recall, no multilingual or Turkish support, conflict detection
  appears only in the UI, Windows support not stated (the installer is bash).

## Others

| Project | Retrieval | Integration | Auto-injection | Benchmark | Status |
|---|---|---|---|---|---|
| K-Dense-AI/claude-skills-mcp | sentence-transformers vectors | MCP (`find_helpful_skills`) | No | None | Apache-2.0, README says it is **no longer maintained** |
| mrphu3074/skill-router-mcp | LLM (FunctionGemma through Ollama) | MCP (Rust) | No, the model retries 3 times | None | MIT, 3 commits |
| YanShawn/skill-agent-gateway | Keyword (CN/EN) | MCP, 6 tools | No | None | MIT, 3 commits |
| ivanenev/skills-server | — | — | — | — | GitHub 404, could not be checked |
| skill-coordinator (cyberclash) | — | npx | — | — | npm 403, could not be checked |
| skilljit | — | — | — | — | Could not be checked |
| Skillier.ai | Unknown | "One skill that routes your AI to the right skills" | Probably skill/tool based | None | Commercial, very little information |
| PreBrief (cdelgado70, dev.to) | bge-small + FAISS, sections | VSCode popup → added to the prompt | Yes, but triggered by the user | Latency only (~80 ms) | **Note: the author says the model ignored context injected through `UserPromptSubmit`** |
| Vercel plugin (jamesyong-42 study) | Hand-written keyword rules | `UserPromptSubmit` + `PreToolUse` hooks | Yes, injects the full skill body | None | Rule-based; does not generalise |
| Response Awareness (substack) | ChromaDB + sentence-transformers | Hook + CLI | Partial | None | Paid and closed |

## Conclusion: is our difference real?

Mostly yes, with two caveats:
1. **Hook-based injection is not new on its own.** The Vercel plugin and Response Awareness do it. What is
   new is hook + general-purpose hybrid retrieval + measured recall + abstention, all together.
2. **The real differentiator is the open, reproducible benchmark.** None of the projects we reviewed
   (SkillRoute included) publishes recall, latency or token figures. A public dataset and leaderboard of
   1,000+ real skills and 500+ labelled requests, which can also run SkillRoute as a baseline, would be
   valuable even on its own.
3. The risk that **the model ignores the injection** (PreBrief's observation) is the critical unknown.
   Retrieval recall is not enough; we also have to measure "was the suggested skill actually used?"
   end to end.
