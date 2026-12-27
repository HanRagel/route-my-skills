# route-my-skills

**Finding the right skill for Claude Code when thousands are installed: locally, without an extra model call.**

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Status: research](https://img.shields.io/badge/status-research%20phase-orange.svg)](#project-status)

[Türkçe özet](#türkçe-özet) · [Results so far](#results-so-far) · [Related work](#related-work) · [Roadmap](#roadmap)

> [!IMPORTANT]
> This project is in its research phase. **There is nothing to install yet.** The repository currently holds the
> design, the prior-art review, and the experiments that decide whether the router is worth building.

## The problem

Claude Code lists every installed skill to the model so that it can pick one. That works well for a handful of
skills, and less well for a large library:

- **The listing grows with the library.** With 3,000 skills installed, we estimate that it took about 26,000 tokens
  of context.
- **Descriptions get squeezed.** The listing has a character budget. In the same setup, Claude Code reported
  720,870 characters against a budget of 30,000, so most of the text that explains when to use a skill cannot fit.
- **Similar skills compete.** Large libraries contain near-duplicates, and the model has to tell them apart from
  names and shortened descriptions.

## The idea

Keep the library outside Claude Code's skill folders. When you send a message, a local hook searches the library
and adds a few matching skills, with their file paths, to the context. The model then reads the one it needs.

```mermaid
flowchart LR
    P[Your message] --> H[UserPromptSubmit hook]
    H --> R[Local router<br/>keyword + embedding search]
    L[(Skill library)] -->|incremental index| R
    R -->|a few names, summaries, paths| C[Claude Code]
    R -->|no good match| N[Adds nothing]
    C -->|reads the SKILL.md it needs| L
```

This is the planned design. So far only the experiment harness and latency prototypes exist.

Finding the right skill is only half of the problem, because the model also has to *use* the suggestion. Published
evidence on that is weak (see [Related work](#related-work)), so we test it first.

## Project status

| Phase | Goal | Status |
|---|---|---|
| **0. Go / no-go** | Do suggestions change which skill the model loads? | **In progress** |
| 1. MVP | Parser, incremental index, hybrid search, CLI | Depends on phase 0 |
| 2. Benchmark | Baselines, Turkish, no-skill, conflict and multi-turn sets | Depends on phase 0 |
| 3. Hook integration | Installer, session awareness, end-to-end measurement | Depends on phase 0 |
| 4. MCP fallback | A single `search_skills` tool | Depends on phase 0 |
| 5. Release | Packages and documentation | Depends on phase 0 |

## Results so far

The decision rules were committed before the go/no-go runs, and every later change is recorded as a numbered
deviation in [`docs/PLAN.md`](docs/PLAN.md) (section 5.0, in Turkish).

### Does the model use the suggestions?

The go/no-go experiment compares two conditions on the same 30 requests, with a 3,000-skill catalog. Success means
that the correct skill, or an equivalent accepted in advance, was loaded.

| Condition | Normal targets | Near-duplicate targets | Total |
|---|---|---|---|
| Library + hook suggestion | 14 / 15 | 11 / 15 | **25 / 30** |
| Native listing, no hook | pending | pending | **pending** |

<!-- GATE-RESULT: when stage 2 is finished, fill in the row above and add the paired difference, its confidence
     interval, the McNemar p-value and the go / stop / inconclusive outcome here. -->

**There is no comparative result yet, so these numbers do not show that the hook helps.** Please read them with
these limits in mind:

- **It is an upper bound.** Suggestions were written by hand, and the correct skill was always listed first. A real
  router will sometimes be wrong.
- **The mix is artificial.** Half of the targets were chosen because they have near-duplicates, so the total does not
  represent everyday use.
- **It measures loading, not answer quality.** In all five misses, the model answered directly without reading any
  skill.
- **The scope is narrow.** It covers one model (`claude-opus-5-5`), one run per request, and only tasks that need no
  shell commands.

An earlier exploratory probe ran the native listing on 8 *different* requests with the same catalog size, and the
correct skill loaded in 5 (95% CI 31–86%). It was used to choose the catalog size and cannot be compared with the
table above.

Data: [`gate_C_summary.json`](experiments/phase0/results/gate_C_summary.json) ·
[`scale_summary.json`](experiments/phase0/results/scale_summary.json)

### Is a local hook fast enough?

Measured on one Windows 11 laptop (i7-13700H, CPU only) with `multilingual-e5-small` (int8), a synthetic index of
10,000 vectors, and 60 requests:

| Part | p50 | p95 |
|---|---|---|
| Routing work inside the local service (embed, score, top 5) | 3.7 ms | 4.7 ms |
| Whole hook with a Node client | 57 ms | 63 ms |
| Whole hook with a Python client | 86 ms | 96 ms |

Most of the time goes to starting the client process, not to searching. This prototype uses embeddings only;
retrieval quality has not been measured yet.

Data: [`e2e_results_f32.json`](experiments/phase0/results/e2e_results_f32.json)

## Related work

Suggesting skills through a hook is not a new idea, and neither is local embedding search. These projects came
first and are worth a look:

| Project | Approach | How it differs from this plan |
|---|---|---|
| [meta-router](https://github.com/dmmdea/meta-router) | Hook with local embeddings and a confidence gate. **The closest to this design, and it works today.** | Uses an embedding server that you run yourself |
| [Smart-Suggest](https://cc.bruniaux.com/guide/workflows/smart-suggest-routing/) | Hook with BM25 and a calibrated threshold per skill | Needs at least 8 positive and 2 negative example prompts for each skill |
| SkillRoute (jestatsio) | Keyword, full-text and remote vector search through MCP | The model has to call a tool |
| [claude-skills-mcp](https://github.com/K-Dense-AI/claude-skills-mcp) | Embedding search through MCP | The model has to call a tool |
| [SkillRet](https://arxiv.org/abs/2605.05726) | Large open benchmark for skill retrieval | A benchmark, in English; our catalog comes from [its dataset](https://huggingface.co/datasets/ThakiCloud/SKILLRET) |
| [SkillRouter](https://arxiv.org/abs/2603.22455) | Research on retrieval and reranking over about 80,000 skills | Fine-tuned models, with latency reported on a GPU |

Two published observations are the reason for phase 0. meta-router's changelog reported that 14 of 659 hinted prompts
were followed on one workstation. In SkillRet's end-to-end test, adding the top three skills through a hook
left the pass rate about the same (65.8% against 65.5%).

What we hope to add:

- a paired measurement of whether suggestions are actually used, with confidence intervals
- Turkish as well as English
- session awareness: no repeated suggestions, and sensible handling of short follow-ups such as "continue"
- a local service that starts and stops by itself, with no example prompts to write

The projects were reviewed on 2026-12-27. Details, sources and unverified items are in
[`docs/RESEARCH.md`](docs/RESEARCH.md). If something about your project is wrong or out of date, please open an issue.

## Roadmap

If phase 0 succeeds, the next step is the MVP, followed by a benchmark against BM25, embedding-only search,
meta-router and SkillRoute. If it fails, the negative result and the benchmark extensions will still be published,
and the design will change. The full plan is in [`docs/PLAN.md`](docs/PLAN.md) (Turkish).

## Repository layout

| Path | Contents |
|---|---|
| [`docs/PLAN.md`](docs/PLAN.md) | Design, pre-registered decision rules and roadmap (Turkish) |
| [`docs/RESEARCH.md`](docs/RESEARCH.md) | Prior-art review with sources (English) |
| [`docs/GUNLUK.md`](docs/GUNLUK.md) | Work log with every measurement (Turkish) |
| [`experiments/phase0/`](experiments/phase0) | Experiment harness, prompts, analysis and result summaries |
| [`tests/`](tests) | Tests for the statistical analysis |

To check the analysis code, which uses only the Python standard library:

```bash
git clone https://github.com/HanRagel/route-my-skills.git
cd route-my-skills
python -m pip install pytest
python -m pytest tests
```

## Türkçe özet

**route-my-skills**, Claude Code'da çok sayıda skill kurulu olduğunda doğru olanı bulmayı amaçlayan, yerel çalışan
bir yönlendirici projesidir. Skill'ler ayrı bir kütüphanede durur. Mesaj gönderildiğinde yerel bir hook uygun birkaç
skill'i bulup bağlama ekler, model de gerekeni okur.

**Proje araştırma aşamasında ve henüz kurulabilir bir sürüm yok.** Önce şu soruya yanıt arıyoruz: Model, kendisine
önerilen skill'i gerçekten kullanıyor mu?

- 3.000 skill'lik katalogda, öneriler elle doğru verildiğinde doğru skill 30 istekten 25'inde yüklendi.
- Önerisiz karşılaştırma turu henüz sonuçlanmadı. Bu yüzden önerinin fayda sağladığını **şimdilik söyleyemeyiz**.
- Yerel servisteki arama hesabı p95 4,7 ms, Node istemcisiyle hook'un tamamı p95 63 ms sürüyor (tek bir Windows
  bilgisayarda ölçüldü).

Ayrıntılı plan [`docs/PLAN.md`](docs/PLAN.md), çalışma günlüğü [`docs/GUNLUK.md`](docs/GUNLUK.md) dosyasında.

## License

[MIT](LICENSE) © 2026 Gökhan Rauf Yangel

This is an independent project and is not affiliated with Anthropic. The full skill files from the SkillRet
dataset are not redistributed here. Quoted names and descriptions remain under their own MIT or Apache-2.0 licenses.
