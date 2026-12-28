# route-my-skills

**Finding the right skill for Claude Code when thousands are installed: locally, without an extra model call.**

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Status: research](https://img.shields.io/badge/status-research%20phase-orange.svg)](#project-status)

[Türkçe özet](#türkçe-özet) · [Results so far](#results-so-far) · [Related work](#related-work) · [Roadmap](#roadmap)

> [!IMPORTANT]
> This project is in its research phase. **There is no release yet.** A first version of the Claude Code hook works
> ([try it](#try-the-hook)), but the router behind it does not find the right skill often enough yet, and it also makes
> suggestions for messages that need no skill.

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
    H --> R[Local router<br/>keyword search]
    L[(Skill library)] -->|incremental index| R
    R -->|a few names, summaries, paths| C[Claude Code]
    R -->|no good match| N[Adds nothing]
    C -->|reads the SKILL.md it needs| L
```

This is the planned design. So far the indexer and the router exist as commands (`rms index`, `rms route`); the hook
does not.

Finding the right skill is only half of the problem, because the model also has to *use* the suggestion. Published
evidence on that is weak (see [Related work](#related-work)), so we test it first.

## Project status

| Phase | Goal | Status |
|---|---|---|
| **0. Go / no-go** | Do suggestions change whether the model loads the right skill? | **Passed** on 2026-12-27 ([result](#does-the-model-use-the-suggestions)) |
| 1. MVP | Parser, index, keyword search (BM25F), CLI | Done on 2026-12-28 ([retrieval result](#does-the-router-find-the-right-skill)) |
| 2. Benchmark | Baselines, Turkish, no-skill, conflict and multi-turn sets | Planned |
| 3. Hook integration | Installer, session awareness, end-to-end measurement | First version: hook, installer and [timing](#is-a-local-hook-fast-enough); no session awareness |
| 4. MCP fallback | A single `search_skills` tool | Planned |
| 5. Release | Packages and documentation | Planned |

## Results so far

The decision rules were committed before the go/no-go runs, and every later change is recorded as a numbered
deviation in [`docs/PLAN.md`](docs/PLAN.md) (section 5.0, in Turkish).

### Does the model use the suggestions?

**Yes, when the suggestions are correct.** The go/no-go experiment compared two conditions on the same 30 requests,
with a 3,000-skill catalog. Success means that the correct skill, or an equivalent accepted in advance, was loaded.

| Condition | Normal targets | Near-duplicate targets | Total |
|---|---|---|---|
| Native listing, no hook | 3 / 15 | 3 / 15 | **6 / 30** (20%) |
| Library + hook suggestion | 14 / 15 | 11 / 15 | **25 / 30** (83%) |

The difference is **+63 percentage points** (97.5% CI +37 to +78; exact McNemar p = 3.8 × 10⁻⁶). In 19 requests only
the library condition succeeded, and in none did only the native listing succeed. The pre-registered outcome is **go**.

**What this result does not show:**

- **It is an upper bound, not the accuracy of a router.** Suggestions were written by hand, and the correct skill was
  always listed first. On the same 30 requests, our current router puts the correct skill in its top three for only
  9 (13 with the equivalents accepted in advance), and for 2 of the 15 Turkish ones (3 with equivalents).
- **The mix is artificial.** Half of the targets were chosen because they have near-duplicates, so the totals do not
  represent everyday use.
- **It measures loading, not answer quality.** In most misses, the model answered directly without loading a skill.
  Those answers may still have been good.
- **The scope is narrow.** It covers one model (`claude-opus-5-5`) with a 1M-token context window, one Claude Code
  version, one run per request, and only tasks that need no shell commands.
- **The native rate may depend on how requests are written.** In an earlier probe with the same catalog size but 8
  different requests, the native listing succeeded in 5 of 8, compared with 6 of 30 here.
- **Two things changed at once.** The library condition both adds a suggestion and removes the long listing. This
  experiment cannot separate the two effects.

As an exploratory observation that was not pre-registered, the first request used about 15,700 tokens of context with
the library and 40,800 with the native listing. Savings over a whole session have not been measured.

Data: [decision](experiments/phase0/results/gate_decision_look1.json) ·
[native runs](experiments/phase0/results/gate_A_summary.json) ·
[library runs](experiments/phase0/results/gate_C_summary.json) ·
[token use](experiments/phase0/results/gate_exploratory_costs.json) ·
[earlier probe](experiments/phase0/results/scale_summary.json)

### Does the router find the right skill?

**Better than before, but not often enough yet.** The router searches the name, description and full body of each skill
with BM25F, a keyword method. On 2,000 requests from the SkillRet train pool (10,123 skills), it finds 66.3% of the correct
skills in its top five. In an earlier test on names and descriptions only, adding `multilingual-e5-small` embeddings made
the result worse, not better (−4.1 points, 95% CI −5.4 to −2.8), so the router uses keywords only.

Turkish is the largest gap. On 100 short requests written in both languages, the top five contain the correct skill
for 72 in English and 33 in Turkish, because the catalog is in English. Claude wrote this set, so treat it as synthetic.

**Searching the skill bodies helped the most:**

| Setting | 2,000 requests, top 5 | Short English, top 5 | Short Turkish, top 5 | 30 go/no-go requests, top 3 |
|---|---|---|---|---|
| Name and description only (before) | 48.2% | 49% | 18% | 7 / 30 |
| Current router: skill body added, each request word counted once | **66.3%** | **72%** | **33%** | **13 / 30** |

The last column counts equivalents accepted in advance (6 and 9 without them). SkillRet requests were generated from the
skill bodies, so the gain on the first three sets is probably inflated.

Translating the catalog to Turkish with a local model helped Turkish requests but clearly hurt English ones. Searching
the translation only for Turkish requests looks promising (+7 points, 95% CI 0 to +14) but is not proven.

Routing takes 7.0 ms at p95 with 10,123 skills, on a Linux server and without the start of the process. It needs only
the Python standard library.

Data: [shipped router](experiments/phase3/results/check_router.json) · [body, Turkish and long-request experiments](experiments/phase2/results/fields_run.json) ·
[follow-up](experiments/phase2/results/followup_run.json) · [final 30 requests](experiments/phase2/results/gate_final.json) ·
[2,000 requests](experiments/phase1/results/compare_train_2000.json) ·
[short set](experiments/phase1/results/compare_short_en_tr.json) ·
[go/no-go requests](experiments/phase1/results/gate_prompts_retrieval.json)

### Can it stay silent when no skill is needed?

**Not yet.** We tried four simple score thresholds, tuned on SkillRet train requests only. By a rule fixed in advance, a
threshold had to keep at least 90% of the correct suggestions on every report set and silence at least half of 60
everyday messages such as "continue" or "run the tests again" (written by Claude, so synthetic). None did. The best
raw-score threshold silenced all 60, but also removed 60% of the correct suggestions for short English requests. So the
hook has no threshold, and its text tells the model that the list may be wrong and can be ignored.

Data: [threshold experiment](experiments/phase3/results/threshold.json)

### Is a local hook fast enough?

**The hook as installed**, timed from outside with the start of Python included: one Windows 11 laptop, about 3,000
skills, Python 3.10 from the Microsoft Store, 200 runs each.

| Message | p50 | p95 |
|---|---|---|
| Short request (about 150 characters) | 141 ms | **155 ms** |
| Long paste (13,000 characters) | 159 ms | 176 ms |
| Python alone, doing nothing | 87 ms | 97 ms |

Our limit for this version is 200 ms at p95. Most of the time is the start of Python, and a rough test with Python from
python.org took about half as long. A suggestion adds about 300 tokens to a message (p95 315, estimated as
characters / 4).

Data: [short requests](experiments/phase3/results/hook_windows.json) ·
[long paste](experiments/phase3/results/hook_windows_long.json) ·
[`rms route` for comparison](experiments/phase3/results/route_windows.json)

**An earlier prototype** used a local service and `multilingual-e5-small` embeddings (int8), with a synthetic index of
10,000 vectors and 60 requests on the same kind of laptop (i7-13700H, CPU only):

| Part | p50 | p95 |
|---|---|---|
| Routing work inside the local service (embed, score, top 5) | 3.7 ms | 4.7 ms |
| Whole hook with a Node client | 57 ms | 63 ms |
| Whole hook with a Python client | 86 ms | 96 ms |

The current hook needs neither a service nor embeddings.

Data: [`e2e_results_f32.json`](experiments/phase0/results/e2e_results_f32.json)

## Try the hook

```bash
python -m pip install -e .
rms index path/to/your/skill-library      # folders that hold <skill>/SKILL.md
rms install --project path/to/a/project   # or --user for all projects
rms uninstall --project path/to/a/project
```

- **What it changes:** one entry in the project's `.claude/settings.local.json` (or `~/.claude/settings.json` with
  `--user`). The old file is first copied to `settings-backups` next to the index, and other settings are kept. The entry
  holds paths of your computer, so do not commit it.
- **What it never does:** block a message. On an error, a missing index or package, or after 2 seconds, it adds nothing.
- **When it stays silent:** empty messages, messages that start with `/`, reports of background tasks, and messages made
  only of words from a short English and Turkish list, such as "ok, continue". Other short messages are searched.
- **Reading library skills:** Claude Code may ask before it reads files outside the project. The installer does not
  change permissions; you can allow your library folder with a `Read(...)` rule.
- **Log:** off by default. `rms install --log` writes requests, suggestions and times to a file next to the index, in
  plain text and only on your computer.
- **Experimental, off by default:** `rms install --search` adds a `search_skills` tool, so that Claude can search the
  library itself with its own English keywords. With the option on, the hook adds one sentence about the tool to
  messages that look Turkish, and the installer prints the `claude mcp add` command for the server; you run that
  command yourself. The server speaks MCP over stdin and stdout and needs no extra package. Why: English keywords
  written by Claude found the right skill in the top five for 74 of 100 Turkish requests, against 33 for the Turkish
  text ([section 4.10](docs/PLAN.md)). Whether Claude calls the tool when it would help is **not measured yet**, so the
  tool may be useless in practice.
- **Without folders,** `rms index` reads the folders Claude Code uses, including skills synced from claude.ai. Skills
  with `disable-model-invocation: true` are left out.

**When it is not worth it:** with a small set of skills, Claude Code already lists them all to the model, so the hook mostly
adds tokens. It is meant for libraries too large for that list.

**Known limits:** scheduled tasks and messages from other sessions also trigger the hook, and the documented input does
not mark them, so they get suggestions too. The hook does not remember what it suggested earlier in a session. In a first
live session with five different messages, the suggestions reached the model, but it opened none of the suggested
skills, even where the first one fitted. In a small follow-up (12 requests, 24 calls, too few to prove anything), it
opened the right skill in 8 of 8 requests that depended on house rules, and no wrong skill, with either of two wordings
of the suggestion. That is not a success rate: requests were chosen so that the right skill was already in the list, and
most of them named its special format ([design and result](docs/PLAN.md), section 4.9, in Turkish).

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

- a paired measurement of whether suggestions are actually used, with confidence intervals (first result above)
- Turkish as well as English
- session awareness: no repeated suggestions, and sensible handling of short follow-ups such as "continue"
- no service to run and no example prompts to write

The projects were reviewed on 2026-12-27. Details, sources and unverified items are in
[`docs/RESEARCH.md`](docs/RESEARCH.md). If something about your project is wrong or out of date, please open an issue.

## Roadmap

The next step is to improve Turkish retrieval. After that comes a benchmark against BM25,
embedding-only search, meta-router and SkillRoute. The full plan is in [`docs/PLAN.md`](docs/PLAN.md) (Turkish).

## Repository layout

| Path | Contents |
|---|---|
| [`docs/PLAN.md`](docs/PLAN.md) | Design, pre-registered decision rules and roadmap (Turkish) |
| [`docs/RESEARCH.md`](docs/RESEARCH.md) | Prior-art review with sources (English) |
| [`docs/GUNLUK.md`](docs/GUNLUK.md) | Work log with every measurement (Turkish) |
| [`experiments/phase0/`](experiments/phase0) | Experiment harness, prompts, analysis and result summaries |
| [`experiments/phase1/`](experiments/phase1) | Retrieval comparisons and results |
| [`experiments/phase2/`](experiments/phase2) | Retrieval experiments: skill body, Turkish translation, long requests |
| [`experiments/phase3/`](experiments/phase3) | The shipped router and hook: quality, speed and the threshold experiment |
| [`src/route_my_skills/`](src/route_my_skills) | The router: parser, index, search, command line, hook, installer and MCP server |
| [`tests/`](tests) | Tests for the router, the hook, the installer and the statistical analysis |

To run the tests:

```bash
git clone https://github.com/HanRagel/route-my-skills.git
cd route-my-skills
python -m pip install -e ".[dev]"
python -m pytest tests
```

## Türkçe özet

**route-my-skills**, Claude Code'da çok sayıda skill kurulu olduğunda doğru olanı bulmayı amaçlayan, yerel çalışan
bir yönlendirici projesidir. Skill'ler ayrı bir kütüphanede durur. Mesaj gönderildiğinde yerel bir hook uygun birkaç
skill'i bulup bağlama ekler, model de gerekeni okur.

**Proje araştırma aşamasında; henüz yayımlanmış bir sürüm yok.** Hook'un ilk sürümü çalışıyor
([kurulum](#try-the-hook)). İlk sorumuz şuydu: Model, kendisine önerilen
skill'i gerçekten kullanıyor mu?

- 3.000 skill'lik katalogda doğru skill, öneriyle 30 istekten 25'inde, önerisiz yerel listeyle 6'sında yüklendi.
  Deneyden önce yazılan ölçütlere göre karar: **devam**.
- Bu bir **üst sınır**: Öneriler elle doğru verildi, isteklerin yarısı bilerek zor seçildi. Ölçülen şey skill'in
  yüklenmesi, cevabın kalitesi değil. Deney tek modelle ve 1M token'lık bağlam penceresiyle yapıldı.
- Gerçek yönlendirici aynı 30 istekte doğru skill'i ilk üçe **9 kez** koyabildi (önceden kabul edilen
  eşdeğerlerle 13). Türkçe 15 istekte bu sayı yalnızca 2 (eşdeğerlerle 3). Şu anki öncelik bu.
- Hook'un tamamı, Python'un açılışı dahil, 3.000 skill'de p95 155 ms sürüyor (tek bir Windows bilgisayarda, Microsoft
  Store Python'uyla). Mesaj başına yaklaşık 300 token ekliyor.
- Türkçe istekler için Claude'un yazdığı İngilizce anahtar kelimeler, doğru skill'i 100 istekten 74'ünde ilk beşe
  koydu; Türkçe metnin kendisiyle bu sayı 33. Buna dayanarak Claude'un kütüphaneyi kendi arayabilmesi için deneysel bir
  `search_skills` aracı eklendi (`rms install --search`, varsayılan olarak kapalı). **Claude'un aracı gerçekten
  çağırıp çağırmadığı henüz ölçülmedi.**
- Skill gerekmeyen mesajları ayıracak güvenilir bir eşik bulunamadı. Hook bu mesajlarda da öneri verebiliyor.

Ayrıntılı plan [`docs/PLAN.md`](docs/PLAN.md), çalışma günlüğü [`docs/GUNLUK.md`](docs/GUNLUK.md) dosyasında.

## License

[MIT](LICENSE) © 2026 Gökhan Rauf Yangel

This is an independent project and is not affiliated with Anthropic. The full skill files from the SkillRet
dataset are not redistributed here. Quoted names and descriptions remain under their own MIT or Apache-2.0 licenses.
