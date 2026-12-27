# Prior art review

First pass: 2026-12-27 (session 1). Second pass: 2026-12-27 (session 3), which added meta-router, Smart-Suggest,
SkillRet and SkillRouter and corrected the conclusion. Everything below was read from the cited source on that
date. Items we could not verify are marked **unverified**. This file feeds the README "Comparison" section.

## 1. Claude Code's own behaviour (code.claude.com/docs/en/skills, /hooks, read 2026-12-27)

**Listing**
- "The listing always contains every skill name." When the budget is exceeded, Claude Code "drops descriptions
  starting with the skills you invoke least". Skills never leave the list; their descriptions do.
- Budget: "The budget scales at 1% of the model's context window." Each entry (`description` + `when_to_use`)
  is "capped at 1,536 characters regardless of budget". The controls are `skillListingBudgetFraction` and
  `SLASH_COMMAND_TOOL_CHAR_BUDGET`. The defaults (`0.01` and `1536`) come from a summary of the
  settings-reference page and are **unverified verbatim**.

**Hiding a skill: the user's claims, checked**
- `disable-model-invocation: true`: "To keep Claude from invoking it through the Skill tool, set
  `disable-model-invocation: true`." "This removes the skill from Claude's context entirely." Claude Code blocks
  the call unless the user typed `/name`. **Confirmed:** this blocks model invocation, so it cannot be used for a
  library that the model loads.
- `skillOverrides` (in settings, not frontmatter) takes these values:
  - `"on"`: name and description listed.
  - `"name-only"`: name only. **Confirmed:** the name stays in the listing.
  - `"user-invocable-only"`: hidden from Claude, still in the `/` menu.
  - `"off"`: hidden everywhere. "Invoking a hidden skill by its full name returns the `skillOverrides` error."
  - "Skills from plugins installed from a marketplace aren't affected by `skillOverrides`."
- Consequence: the only way to hide a skill from the listing and still let the model load it is to keep it
  **outside Claude Code's skill directories**. We agree with the separate-folder decision.

**What a skill gets only through the Skill tool or `/name`, and so loses when loaded with `Read`**
(from the docs; that a `Read` loses each item is our inference, to be tested in phase 0)

| Feature | Docs | Effect of a `Read` load |
|---|---|---|
| `allowed-tools` | tools usable "without asking permission once this skill is invoked" | no grant; the user gets permission prompts |
| `model`, `effort` | model / effort for the turn | ignored |
| `context: fork`, `agent`, `background` | run in a forked subagent | runs inline in the main context |
| `hooks` | skill-scoped hooks | not registered |
| `$ARGUMENTS`, `$0..$N`, named `arguments` | substitution on invocation | placeholders stay literal |
| `${CLAUDE_SKILL_DIR}`, `${CLAUDE_PROJECT_DIR}`, `${CLAUDE_SESSION_ID}`, `${CLAUDE_EFFORT}` | substituted | stay literal; relative script paths break unless we give the absolute directory |
| `` !`command` `` | "runs shell commands before the skill content is sent to Claude" | not run (safer, but the skill gets no live data) |
| `paths`, `shell` | file-based activation; shell for injected commands | no effect |
| Compaction | invoked skills are re-attached after compaction ("first 5,000 tokens of each", "combined budget of 25,000 tokens") | a `Read` result is summarised like any other tool output; the skill can be lost after compaction |
| Usage ranking, `/name` | the native listing orders by invocation | not counted |

**Live reload:** "Claude Code watches skill directories for file changes" (personal, project, `--add-dir`).
`/reload-skills` exists. This allows a third mode, **dynamic mount** (see PLAN §3.6). Whether a skill mounted
during `UserPromptSubmit` is visible in the same turn is **unknown**.

**Hooks:** `UserPromptSubmit` receives `prompt`, `session_id`, `transcript_path` and `cwd`. It returns
`hookSpecificOutput.additionalContext` (or stdout). That text is injected as a system reminder and stays in the
transcript. The cap is 10,000 characters, the default timeout is 30 s, and on timeout the output is discarded.
`SessionStart` matchers: `startup|resume|clear|compact|fork`.

**Pricing (platform.claude.com/docs/en/about-claude/pricing, 2026-12-27):** cache multipliers differ by model.
For example, Claude Fable 5.2 charges $8/MTok base input, $10 for 5-minute cache writes (1.25×), $16 for 1-hour
writes (2×) and $0.20 for cache hits (0.025×). Session cost calculations therefore take the multipliers from a
per-model table.

## 2. Projects

### 2.1 meta-router (github.com/dmmdea/meta-router): the closest to our design
- Go and Apache-2.0. Last commit 2026-12-20 (v0.44.1); 260 commits, 1 star, 1 maintainer. Runs natively on
  Windows. Needs a local embedding server: llama.cpp `llama-server` with `embeddinggemma-300M-Q8_0`.
- **It already does our core idea:** a `UserPromptSubmit` hook injects top-k=3 skills, with descriptions cut
  to 140 runes, without any tool call. A `SessionStart` hook refreshes the index incrementally by hash.
- Retrieval: EmbeddingGemma cosine by default. A BM25+embedding RRF hybrid exists but is opt-in, because the
  author measured covered-only recall@3 of **0.829 for embedding only versus 0.732 for the hybrid**. An optional
  bge-reranker-v2-m3 adds 2.1 s at p50. Indexed fields are `name`, `description` and `when_to_use`. **The body
  is not indexed.**
- Abstention: a `-min-cosine 0.55` gate with no published calibration. It stays silent for prompts under 6
  characters, when the embedder is down, or when the model is cold. Description-identical twins are collapsed.
- Not done: no de-duplication across turns, no special handling of short follow-ups, no multilingual claim,
  no token accounting.
- Evaluation: a 232-line gold set (the README says 236), English, built from the author's own installed skills.
  No CIs.
- **Key evidence (CHANGELOG 0.43.0, one workstation, 30 days):** 659 prompts were hinted and **14 hints were
  followed (2.1%)**. Short prompts did better: 13 of 278 under 600 bytes, against 1 of 381 longer ones. The
  author removed the lexical fallback because "206 shown, 3 followed".
- Gaps and risks: wide scope (it is also a multi-model orchestrator), and an earlier version sent an MCP OAuth
  token to a vendor endpoint (fixed in 0.42.3).

### 2.2 Smart-Suggest / BM25 routing (cc.bruniaux.com/guide/workflows/smart-suggest-routing/)
- Part of FlorianBruniaux/claude-code-ultimate-guide, `examples/hooks/bm25-routing`. Node 18+ with no
  dependencies. **CC BY-SA 4.0**, which is unusual for code; we will not reuse the code. Last updated 2026-10-28.
- A `UserPromptSubmit` hook runs BM25 (K1=1.2, B=0.3) over **hand-written example prompts for each skill**,
  both positive and negative. A per-skill threshold τ is chosen by F2. A skill is vetoed when its best negative
  match scores at least as high as its best positive one.
- A skill needs ≥ 8 positive and ≥ 2 negative examples to be eligible (the author recommends 12+ and 5+). Of
  155 skills, 36 had corpora and **31 became eligible**. Measured: global F1 0.728 (P 0.585, R 0.963).
- Output: at most 3 candidates and 500 characters, with the absolute path to each SKILL.md. Wording: "Use only
  if the intent matches." It is silent when nothing matches, and an explicit opt-out or an existing `/skill`
  stops it.
- Not done: no repeat suppression, no follow-up handling, no published latency or token numbers, Windows not
  mentioned, Claude Code supported only at project scope.
- **Limit:** it does not scale to thousands of third-party skills, because each skill needs hand-written
  examples.

### 2.3 SkillRet (arXiv 2605.05726 v3; huggingface.co/datasets/ThakiCloud/SKILLRET)
- A benchmark, not a product. **17,810 skills** crawled from claude-plugins.dev, filtered to MIT/Apache-2.0
  only. **Eval pool: 6,006 skills and 4,392 queries** (v1.1); training: 10,123 skills and 63,259 queries. The
  two pools are disjoint.
- Fields: `name`, `description`, `skill_md` (full body), `license`, `author`, `repo`, `source_url`, `raw_url`,
  and taxonomy fields.
- Queries are **all LLM-synthetic**: Claude Opus 4.6 wrote the eval queries in GAIA style, with a **median of
  170 words**, and expert annotators gave valid/invalid marks. The set is English only (skills with > 3%
  non-Latin characters were removed). It has **no no-skill queries**, and 54% of eval queries are multi-skill.
- Near-duplicates: functional equivalents in the eval pool were **merged** (e5-mistral nearest neighbours at
  cos ≥ 0.80, judged by GPT-5.5). So the benchmark deliberately does **not** test conflicts.
- Eval-pool results (v1.1):

  | Model | NDCG@10 | Recall@10 |
  |---|---|---|
  | BM25 | 51.69 | 59.41 |
  | bge-small-en-v1.5 (33M) | 54.51 | 60.01 |
  | e5-small-v2 | 44.66 | 51.59 |
  | Qwen3-Emb-0.6B | 61.94 | 67.87 |
  | harrier-oss-v1-0.6b | 70.26 | 76.16 |
  | SkillRet-Emb-0.6B (fine-tuned) | 81.12 | 87.74 |
  | SkillRet-Emb-8B | 86.44 | 93.25 |

  BM25 latency is 0.73 ms on CPU. The embedding latencies are measured on a B200 GPU, not CPU.
- **End-to-end (Terminal-Bench, 80 tasks, Claude Code with Opus 4.6):** a `UserPromptSubmit` hook injecting the
  top-3 skill bodies gave Pass@1 of **65.8%, against 65.5% with no skills**, at $0.78 versus $0.86 per trial.
  There was no accuracy gain.
- Licences:
  - Dataset card: "Apache-2.0 (benchmark metadata, queries, taxonomy) plus the source skill licenses (MIT or
    Apache-2.0)".
  - Code: the README says Apache-2.0, but `LICENSE` returned 404, so this is **unverified**.
  - The paper is CC BY 4.0.
  - The HF head is mutable; the authors recommend pinning revision `a050ad2`.
- Only part of the paper was read verbatim. The parts that came from a summary, including its own Limitations
  section, are **unverified**.

### 2.4 SkillRouter (arXiv 2603.22455 v5)
- Retrieve and rerank: a fine-tuned 0.6B bi-encoder (top-20) followed by a 0.6B listwise cross-encoder. Pool of
  about 80K skills. The core benchmark has **only 75 queries** (SkillsBench), mostly multi-skill. A further 256
  queries were LLM-generated. No code or data release was found.
- Results (average Hit@1): BM25 .314, BGE-Large .600, SR-Emb-0.6B .653, full SR pipeline **.740**. Latency is
  p50 496 ms / p95 871 ms **on GPU** (encoder alone: 19.8 ms).
- **Body-hiding claim, checked:** "removing body text causes 37–44pp drops". Table 11 (Hit@1, name+description
  vs name+description+body prefix):

  | Model | Without body | With body | Drop |
  |---|---|---|---|
  | Qwen3-Emb-0.6B | .187 | .560 | 37.3pp |
  | Qwen3-Emb-8B | .253 | .640 | 38.7pp |
  | Qwen3 0.6B pipeline | .267 | .640 | 37.3pp |
  | Qwen3 8B pipeline | .240 | .680 | 44.0pp |

  **Caveats** (where we partly disagree with how the figure is usually quoted):
  - These are zero-shot base models. When the encoder is trained on name+description only, the gap is **14.0pp**.
  - When an LLM writes a better description from the body ("Oracle-ND"), the gap shrinks to 7–21pp.
  - Queries in these benchmarks are generated from skill bodies, which favours body indexing.
  - So 37–44pp is an upper bound for our setting, not an expected value. We will measure it ourselves (PLAN §4.4).
- Downstream (75 tasks): no skills 14.89%, gold skills 32.67%, SR top-1 27.56%.

### 2.5 From the first pass (unchanged)

| Project | Retrieval | Integration | Auto-injection | Benchmark | Status |
|---|---|---|---|---|---|
| SkillRoute (jestatsio) | token / FTS5 BM25 / remote Astra vectors, weighted blend | MCP + "router skill"; `SessionStart` hook (undocumented behaviour) | No per-prompt injection found | None published | MIT, v0.6.0, Beta |
| K-Dense-AI/claude-skills-mcp | sentence-transformers | MCP | No | None | **Unmaintained** |
| mrphu3074/skill-router-mcp | LLM (FunctionGemma via Ollama) | MCP | No | None | MIT, 3 commits |
| YanShawn/skill-agent-gateway | keyword CN/EN | MCP | No | None | MIT, 3 commits |
| PreBrief (dev.to) | bge-small + FAISS | VSCode popup | User-triggered | latency only | The author reports the model ignored `UserPromptSubmit` context |
| Vercel plugin | hand-written keyword rules | hooks | Yes (full body) | None | rule-based |
| Skillier.ai, skilljit, skill-coordinator, ivanenev/skills-server | — | — | — | — | could not be verified |

## 3. Conclusion (rewritten)

**What is no longer our difference:**
- Hook injection with no extra turn: meta-router, Smart-Suggest, the Vercel plugin and SkillRet's
  experiment all do it.
- Local embedding: meta-router.
- Gated abstention: meta-router (cosine gate) and Smart-Suggest (calibrated per-skill thresholds and vetoes).
- A large public benchmark: SkillRet (6k-skill eval pool, MIT/Apache skills, full bodies).
- Our original "hook + hybrid search + measured recall" pitch is therefore **not** distinctive. We say so
  plainly in the README.

**The more important finding:** the evidence that hook hints change behaviour is weak.
- meta-router: 2.1% of hints were followed.
- SkillRet: top-3 skill bodies through a hook gave no Pass@1 gain on Terminal-Bench (65.8% vs 65.5%).
- PreBrief: the author says the hook context was ignored.

Retrieval quality is not the bottleneck that has been shown; **adoption is**. Hence the phase 0 go/no-go gate.

**What is still open, and where we can contribute:**
1. **Measured adoption.** A paired experiment on whether the suggested skill is actually loaded, with and
   without the hook, and which wording works. Nobody has published this with CIs.
2. **Session-aware routing.** No repeated suggestions, short follow-ups, and token accounting over a whole
   session. None of the projects above does any of this.
3. **No-curation, self-managing install.** meta-router needs Go plus an embedding server the user runs;
   Smart-Suggest needs 8+ hand-written examples per skill. We also need a local service, because the
   embedding model cannot be reloaded on every prompt (0.4–5 s, phase 0). Ours starts on the first hook call
   and stops when idle, so there is no server to set up. The aim is a single pip install with nothing to curate.
4. **Turkish and multilingual support.** All four benchmarks and tools are English-only.
5. **Library mode and dynamic mount.** Large catalogs without names in the listing. Dynamic mount would keep
   the native skill features that a `Read` load loses.
6. **Benchmark extensions on top of SkillRet:** Turkish, no-skill, conflicts, multi-turn and short prompts.

If the phase 0 gate fails, items 1 and 6 still stand as a published negative result and benchmark. In that
case the product direction changes (PLAN §5.1).
