# route-my-skills

**A local hook that suggests the right skill to Claude Code when your library is too large to list.**

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Status: experimental](https://img.shields.io/badge/status-experimental-orange.svg)](#project-status)

[Türkçe özet](#türkçe-özet) · [Install](#install) · [How it works](#how-it-works) · [Results](#results) · [Limits](#known-limits) · [Related work](#related-work)

> [!IMPORTANT]
> This is an experiment, not a finished product, and there is no packaged release. You can install it from source and
> try it. With about 3,000 skills, Claude opened the right skill more often than with a normal install, 21 against 9 of
> 30 requests ([result](#1-is-it-better-than-installing-the-skills-normally)). But **we could not show that the answers get
> better** ([result](#2-are-the-answers-better)). It still misses the right skill often, and it also makes suggestions for
> messages that need no skill.

## What it does

Claude Code lists every installed skill to the model so that it can pick one. That stops working well when a library
grows to thousands of skills:

- **The list takes up context.** With 3,000 skills, we estimate that it used about 26,000 tokens.
- **Descriptions no longer fit.** In the same setup, Claude Code reported 720,870 characters against a budget of 30,000.

route-my-skills keeps the library outside Claude Code's skill folders. When you send a message, it searches the library on
your computer and adds up to five matching skills to the context. Claude reads the one it needs, or ignores the list.

The search is a keyword search written with the Python standard library: no model call, no server for you to run and no other
packages.

**Is it for you?** Probably not if you have a small set of skills. Claude Code already lists those, and the hook adds
about 300 tokens per message. By our calculation, it uses more tokens than the list if you have only a few dozen skills
([details](#known-limits)).

## Install

You need Python 3.10 or newer and a folder that holds your skills as `<skill>/SKILL.md`. Keep that folder outside
`.claude/skills`, otherwise Claude Code lists the skills as well.

```bash
git clone https://github.com/HanRagel/route-my-skills.git
cd route-my-skills
python -m pip install .

rms index path/to/skill-library              # build the index; run it again when your skills change
rms route "fill in this PDF form"            # optional: see what would be suggested
rms install --project path/to/your/project   # or --user for all projects
```

Claude Code may ask before it reads files outside your project. To allow only your library, add a rule to your settings,
for example `"permissions": {"allow": ["Read(~/skill-library/**)"]}`. The installer does not change permissions.

To remove the hook and the [search tool](#the-search-tool), run `rms uninstall --project path/to/your/project` (or `--user`).

<details>
<summary><b>What the installer changes, and when the hook stays silent</b></summary>

- **Settings:** it adds one entry to the project's `.claude/settings.local.json`, or to `~/.claude/settings.json` with
  `--user`. Other settings are kept, and the old file is first copied to `settings-backups` next to the index. The entry
  holds paths of your computer, so do not commit it. The [search tool](#the-search-tool) is added separately, through
  Claude Code's own command.
- **Errors:** the hook never blocks a message. On an error, a missing index, or after 2 seconds, it adds nothing.
- **Silent for:** empty messages, messages that start with `/`, reports of background tasks, and messages made only of
  words such as "ok, continue" or "devam et".
- **Log:** off by default. `rms install --log` writes requests, suggestions and times in plain text to a file next to
  the index, only on your computer.
- **Without folders,** `rms index` reads the folders that Claude Code uses, including skills synced from claude.ai. Claude
  Code still lists those skills itself.
- Skills with `disable-model-invocation: true` are left out of the index.

</details>

### The search tool

The skill descriptions we tested are in English, so a Turkish message shares few words with them. The installer therefore
also gives Claude a `search_skills` tool, so that it can search the library with its own English keywords, and the hook
mentions the tool in messages that look Turkish.

- **How it is added:** the installer runs `claude mcp add`, which registers a local MCP server called `rms` for that project,
  or for all projects with `--user`. Claude Code starts the server itself.
- **Projects inside one git repository share the server:** they search the same index, and uninstalling one removes the tool
  for all of them. Run `rms install` again in the others.
- **If the `claude` command is not found,** or a server of yours is already called `rms`, only the hook is installed, and the
  installer prints the command to run yourself.
- **Permission:** Claude Code asks before it first uses the tool. To allow it, add
  `"permissions": {"allow": ["mcp__rms__search_skills"]}` to your settings.
- **To leave it out,** or to remove it later, run the install command with `--no-search`.
- **Installed an earlier version?** Running `rms install` again now adds the tool, unless you give `--no-search`. `--search`
  still works.

## How it works

```mermaid
flowchart TD
    L[(Skill library)] -->|rms index| I[(Local index)]
    P[Your message] --> H[Hook]
    H -->|keyword search| I
    H -->|up to 5 names, summaries, paths| C[Claude]
    C -->|a skill fits| S[Reads its SKILL.md]
    C -->|none fits| A[Answers directly]
    C -.->|search_skills<br/>with English keywords| I
```

The index covers the name, description and full text of each skill, and ranks them with BM25F, a keyword ranking method.

## Results

The first five experiments below had their decision rules committed before the runs, and changes to the setup are
recorded in [`docs/PLAN.md`](docs/PLAN.md) (Turkish). **Read them as early signals:** the sets are small, Claude wrote most
of the requests, and except in experiment 2 we measured which skill was found or opened, not how good the answer was.

### 1. Is it better than installing the skills normally?

**Yes, at opening the right skill in a library of about 3,000.** 30 new requests, 15 in Turkish and 15 in English, each run
once per setup with Opus 5.6. Both setups had the same skills: with the router, outside Claude Code's folders; in the normal
install, in `.claude/skills`. The router ran with the `search_skills` tool, which the installer adds by default, and with
permission to use it already given.

| | Router | Normal install |
|---|---|---|
| Right skill or accepted equivalent opened | **21 / 30** | 9 / 30 |
| Turkish requests | 11 / 15 | 4 / 15 |
| English requests | 10 / 15 | 5 / 15 |
| Only a wrong library skill opened | 0 / 30 | 2 / 30 |
| Context of the first request (mean) | about 16,000 tokens | about 41,000 tokens |

In all 12 requests where the two differed, the router was the one that opened the right skill (exact McNemar p = 0.0005).

- **Answer quality was not compared in this trial.** Opening the right skill does not have to mean a better answer.
- **The requests were written from the skills' names and descriptions,** which may favour a keyword search.
- **It is one model, one run per setup and one library size.** It says nothing about small sets of skills.
- **The normal install had no usage history.** Claude Code keeps the descriptions of the skills you use most, so regular
  use could give it better results.
- **The router still missed 9 of 30.** In 6 of them, the right skill was not among the five suggestions; in 3, it was
  suggested but Claude did not open it.

Data: [trial](experiments/phase7/results/native.json) · [the 9 misses](experiments/phase7/results/misses.json) · design and
details in [`docs/PLAN.md`](docs/PLAN.md), section 4.16 (Turkish)

### 2. Are the answers better?

**We could not show that they are.** 26 requests, each answered once with the router and once without, Opus 5.6. A blind
scorer, also Opus 5.6, compared each pair twice with the order swapped; a win needed the same choice both times.

| Better answer | With the router | Without | Tie |
|---|---|---|---|
| A skill in the library fits the request (20) | 8 | 7 | 5 |
| No skill needed (6) | 1 | 4 | 1 |

- **Where a skill fits, the result is unclear** (sign test p = 1.0). Opening a skill did not lead to more wins either: 6 won,
  6 lost and 3 tied. With 20 pairs, only a large difference, roughly 15 to 5, could have shown up.
- **Where no skill is needed, there is a sign of harm** by the rule we set in advance (at least 3 more wins without the
  router). According to the scorer, the router's answers tended to add things nobody asked for.
- **It cost more:** 76% more input tokens over all 26 requests.
- **"Without" means Claude with no skill library at all.** The test does not say whether the answers are better or
  worse than with the same 3,000 skills installed in the normal way.
- The score is one model's preference, not the satisfaction of real users.
- The search settings have changed since this trial, and it has not been repeated.

Data: [quality trial](experiments/phase4/results/quality.json) · design and details in [`docs/PLAN.md`](docs/PLAN.md),
section 4.13 (Turkish)

### 3. Does Claude use a correct suggestion?

**Yes, far more often than without the hook.** 30 requests, 3,000 skills, Opus 5.5:

| | Right skill opened |
|---|---|
| Claude Code's own list, no hook | 6 / 30 (20%) |
| Library with suggestions | **25 / 30** (83%) |

The difference is +63 points (97.5% CI +37 to +78). **This is an upper bound:** the suggestions were written by hand, with
the right skill always first. On the same requests, the real search puts it in the five suggestions for only 15 of 30,
and in the first three for 10, counting equivalents accepted in advance. The library setup also removes the long list, and the experiment cannot separate that
from the effect of the suggestion. In an earlier probe with other requests, Claude Code's own list did better (5 of 8).

Data: [decision](experiments/phase0/results/gate_decision_look1.json) ·
[no hook](experiments/phase0/results/gate_A_summary.json) · [with suggestions](experiments/phase0/results/gate_C_summary.json) ·
[probe](experiments/phase0/results/scale_summary.json) · [real search](experiments/phase5/results/gate.json)

### 4. Do English keywords help with Turkish requests?

**Yes, in this test.** 100 short requests, 10,123 skills:

| Searched text | Right skill in the top 5 |
|---|---|
| Turkish request | 33 / 100 |
| English keywords that Claude wrote from the Turkish request | **74 / 100** |
| The same request in English | 72 / 100 |

The Turkish requests were translated from English, so real ones may be harder. The search settings have changed since
this trial; with the current ones the three rows give 36, 78 and 81.

Data: [keyword trial](experiments/phase3/results/keywords.json)

### 5. Does Claude call the search tool when it should?

**Mostly, in a small trial.** 16 Turkish requests, one run each, Opus 5.6:

| | With the tool | Without |
|---|---|---|
| Hook missed the target (8): tool called | 6 / 8 | – |
| Hook missed the target (8): right skill or accepted equivalent opened | **7 / 8** | 2 / 8 |
| Hook missed the target (8): a wrong skill opened | 1 / 8 | 0 / 8 |
| Target already suggested (4), or no skill needed (4): needless calls | 0 / 8 | – |

In the two requests without a call, the list already held an equivalent. Where the hook had missed, the runs with the
tool used about 33% more input tokens.

Data: [live trial](experiments/phase3/results/live.json)

### 6. How good and how fast is the search?

| Test | Result |
|---|---|
| Right skill in the top 5, 4,000 SkillRet requests with one right skill, 9,168 skills | 93.7% |
| The same requests cut to 8 random words | 54.7% |
| Right skills found in the top 5, 2,000 mixed SkillRet requests, 10,123 skills | 66.9% |
| Whole hook, about 3,000 skills, one Windows 11 laptop, 200 runs, search tool not installed | 141 ms median, 155 ms p95 |
| The same with the search tool, which is now the default ([`docs/PLAN.md`](docs/PLAN.md), section 4.11) | 172 ms p95 |
| Tokens added per message by the suggestions (estimate) | about 300 |

SkillRet requests were generated from the skill texts, which probably inflates these numbers. In the mixed set, many
requests have two or three listed skills, and some of those do not fit the request. More than half of the
hook's time is the start of Python (Microsoft Store version). Adding `multilingual-e5-small` embeddings made an earlier version worse
(−4.1 points), so the router uses keywords only.

Data: [one right skill](experiments/phase5/results/siblings.json) · [mixed](experiments/phase5/results/router.json) · [hook timing](experiments/phase3/results/hook_windows.json) ·
[embeddings](experiments/phase1/results/compare_train_2000.json)

## Known limits

- **It cannot tell when no skill is needed.** None of the four score thresholds we tried was reliable
  ([data](experiments/phase3/results/threshold.json)), so most messages get suggestions. The text tells Claude that
  the list may be wrong and can be ignored.
- **No measured gain in answer quality,** and a sign of harm when no skill is needed ([result](#2-are-the-answers-better)).
- **It can use more tokens with few skills.** Suggestions add up over a session, while Claude Code's list keeps the same size.
  We calculated, but did not measure, a 20-turn session: the router carries less context only above roughly 50 to 160 skills
  with a 1M-token window, and 330 to 870 with a 200k window
  ([data](experiments/phase8/results/session_tokens.json), [`docs/PLAN.md`](docs/PLAN.md), section 4.17).
- **The search tool adds tokens too.** In one-turn trials with the tool, a message had about 680 to 780 more input tokens in
  total. We have not measured how much of that repeats in every turn; the calculation above covers both cases.
- **A good suggestion can be ignored.** In a first live session, Claude opened none of the suggested skills, even
  where one fitted. A [later comparison](experiments/phase3/results/wording.json) of two wordings found no difference.
- **Skills loaded this way lose some features,** because Claude reads the file instead of invoking the skill. Examples
  are `allowed-tools`, `$ARGUMENTS` and `/name` ([list](docs/RESEARCH.md)).
- **It has no session memory,** so it can suggest the same skill again. Scheduled tasks and messages from other sessions
  also trigger the hook.

## Project status

| Phase | Status |
|---|---|
| 0. Go / no-go experiment | Passed |
| 1. Index, search and command line | Done |
| 2. Benchmark with baselines and Turkish, no-skill and multi-turn sets | Partly done |
| 3. Hook and installer | First version works; no session memory |
| 4. `search_skills` tool | First version works; added by default |
| 5. Packaged release | Planned |

Open questions include how to avoid harm when no skill is needed, answer quality compared with the same skills installed
normally, measured token use over a whole session, and a direct comparison with meta-router and SkillRoute. The full plan is in [`docs/PLAN.md`](docs/PLAN.md) (Turkish).

## Related work

Suggesting skills through a hook is not a new idea, and neither is local embedding search. These projects came
first and are worth a look:

| Project | Approach | How it differs from this project |
|---|---|---|
| [meta-router](https://github.com/dmmdea/meta-router) | Hook with local embeddings and a confidence gate. **The closest to this project, and it works today.** | Uses an embedding server that you run yourself |
| [Smart-Suggest](https://cc.bruniaux.com/guide/workflows/smart-suggest-routing/) | Hook with BM25 and a calibrated threshold per skill | Needs at least 8 positive and 2 negative example prompts for each skill |
| SkillRoute (jestatsio) | Keyword, full-text and remote vector search through MCP | The model has to call a tool |
| [claude-skills-mcp](https://github.com/K-Dense-AI/claude-skills-mcp) | Embedding search through MCP | The model has to call a tool |
| [SkillRet](https://arxiv.org/abs/2605.05726) | Large open benchmark for skill retrieval | A benchmark, in English; our catalog comes from [its dataset](https://huggingface.co/datasets/ThakiCloud/SKILLRET) |
| [SkillRouter](https://arxiv.org/abs/2603.22455) | Research on retrieval and reranking over about 80,000 skills | Fine-tuned models, with latency reported on a GPU |

Two published observations are the reason for phase 0. meta-router's changelog reported that 14 of 659 hinted prompts
were followed on one workstation. In SkillRet's end-to-end test, adding the top three skills through a hook
left the pass rate about the same (65.8% against 65.5%).

The projects were reviewed on 2026-12-27. Details, sources and unverified items are in
[`docs/RESEARCH.md`](docs/RESEARCH.md). If something about your project is wrong or out of date, please open an issue.

## Repository layout

| Path | Contents |
|---|---|
| [`src/route_my_skills/`](src/route_my_skills) | Parser, index, search, command line, hook, installer and MCP server |
| [`tests/`](tests) | Tests; run `python -m pip install -e ".[dev]"`, then `python -m pytest tests` |
| [`experiments/`](experiments) | Scripts and result summaries for every phase |
| [`docs/PLAN.md`](docs/PLAN.md) | Design, decision rules and results (Turkish) |
| [`docs/RESEARCH.md`](docs/RESEARCH.md) | Prior-art review with sources (English) |
| [`docs/GUNLUK.md`](docs/GUNLUK.md) | Work log (Turkish) |

## Türkçe özet

**route-my-skills**, skill kütüphanesi Claude Code'un listesine sığmayacak kadar büyüdüğünde doğru skill'i öneren yerel
bir araçtır. Mesaj gönderdiğinde bir hook kütüphanede anahtar kelime araması yapar ve en fazla beş skill'i bağlama ekler.
Claude uygun olanı okur, hiçbiri uymuyorsa listeyi yok sayar. Model çağrısı, sunucu ya da ek paket gerekmez.

**Proje deneysel, paketlenmiş bir sürümü yok.** Kaynaktan [kurup deneyebilirsin](#install). Az sayıda skill kullanıyorsan
büyük olasılıkla ihtiyacın yok: Claude Code onları zaten listeler, hook ise mesaj başına yaklaşık 300 token ekler.
Hesabımıza göre birkaç düzine skill'de hook, listeden daha fazla token harcar.

| Soru | Sonuç |
|---|---|
| Skill'leri normal kurmaktan iyi mi? | **Doğru skill'i açtırmada evet.** Yaklaşık 3.000 skill'de doğru skill ya da eşdeğeri 30 istekten 21'inde açıldı, normal kurulumda 9'unda. İlk isteğin bağlamı yaklaşık 16 bin token, normal kurulumda 41 bin. Bu denemede `search_skills` açıktı ve cevap kalitesi karşılaştırılmadı. |
| Cevaplar daha iyi oluyor mu? | **Gösteremedik.** Uygun bir skill'in olduğu 20 istekte araçla 8, araçsız 7 cevap daha iyi bulundu, 5'i eşit. Skill gerekmeyen 6 istekte araçsız cevaplar 4'e 1 öndeydi; bu bir zarar işareti. Araç %76 daha fazla girdi token'ı harcadı. |
| Claude doğru öneriyi kullanıyor mu? | Doğru skill 30 istekten 25'inde açıldı, hook olmadan 6'sında. Öneriler elle doğru verildiği için bu bir üst sınır. |
| İngilizce anahtar kelimeler Türkçe isteklere yardım ediyor mu? | Doğru skill 100 istekten 74'ünde ilk beşe girdi, Türkçe metinle 33'ünde. |
| Claude, `search_skills` aracını gerektiğinde çağırıyor mu? | Hook'un kaçırdığı 8 istekte aracı 6 kez çağırdı. Doğru skill ya da eşdeğeri araçla 7, araçsız 2 istekte açıldı. Diğer 8 istekte gereksiz çağrı olmadı. |
| Hook ne kadar sürüyor? | 3.000 skill'de p95 155 ms, arama aracı kuruluyken 172 ms (tek bir Windows bilgisayarda). |

**Sınırlar:** Denemeler küçük, isteklerin çoğunu ve cevap puanlarını Claude yazdı. Normal kurulumla karşılaştırma tek modelle
ve tek kütüphane boyutuyla yapıldı; istekler skill'lerin ad ve açıklamalarından yazıldığı için kelime aramasını kayırabilir.
Cevap kalitesi yalnızca hiç skill kütüphanesi olmayan Claude ile karşılaştırıldı. Cevapların normal kuruluma göre daha iyi
olup olmadığı bilinmiyor.
Hook, skill gerekmeyen mesajları ayırt edemiyor ve onlara da öneri ekleyebiliyor. `search_skills` aracı artık
varsayılan olarak kuruluyor; istemeyen `rms install` komutuna `--no-search` ekleyebilir. Claude Code aracı ilk kullanımda sorar.

## License

[MIT](LICENSE) © 2026 Gökhan Rauf Yangel

This is an independent project and is not affiliated with Anthropic. The full skill files from the SkillRet
dataset are not redistributed here. Quoted names and descriptions remain under their own MIT or Apache-2.0 licenses.
