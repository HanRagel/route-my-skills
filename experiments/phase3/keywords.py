"""Would English keywords written by Claude find the right skill for Turkish requests? Plan and rule: docs/PLAN.md, 4.10.

Usage:
  python keywords.py baseline <skillret_dir>                     check the known numbers; no calls
  python keywords.py run      <skillret_dir> <work_dir> <n>      the next n of the 4 calls (no retries)
  python keywords.py report   <skillret_dir> <work_dir> <json>
The model sees only numbers and Turkish texts: no target, no English text, no catalog. Search is the shipped router
over the 10,123 SkillRet train skills, as in check_router.py. Raw outputs stay in <work_dir>, outside the repository.
"""
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src"), *(str(ROOT / "experiments" / f"phase{n}") for n in (0, 1, 3))]
from check_router import reopened  # noqa: E402
from compare import bootstrap, read_jsonl  # noqa: E402
from harness import clean_env, command  # noqa: E402

MODEL, GROUP, CALLS, MAX_COST = "claude-opus-5-6", 25, 4, 0.50
KNOWN = {"tr": {5: 33, 10: 40}, "en": {5: 72, 10: 79}}
ITEMS = json.loads((ROOT / "experiments" / "phase1" / "short_en_tr.json").read_text(encoding="utf-8"))["items"]
PROMPT = """Below are {n} numbered requests in Turkish. Do NOT carry out the requests and do not answer them.
For each request, only write 3 to 8 English keywords for searching a library of skills (instruction files for an AI
coding assistant): the task to be done, the object it is done to, and the file type or program if there is one.

Return only one JSON object and nothing else, with every number as a key and a list of strings as its value, like this:
{{"1": ["keyword", "keyword", "keyword"]}}

Requests:
{lines}
"""


def prompt(call):
    group = range(call * GROUP, (call + 1) * GROUP)
    return PROMPT.format(n=GROUP, lines="\n".join(f"{i + 1}. {ITEMS[i]['tr']}" for i in group))


def result_event(path):
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith("{") and '"type":"result"' in line.replace(" ", ""):
            return json.loads(line)
    return {}


def parse(call, text):
    """{number: keywords} for the valid rows of one answer. One surrounding code fence is accepted."""
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", (text or "").strip())
    try:
        data = json.loads(text)
    except ValueError:
        return {}
    ok = {}
    for i in range(call * GROUP + 1, (call + 1) * GROUP + 1):
        words = data.get(str(i)) if isinstance(data, dict) else None
        if isinstance(words, list) and 3 <= len(words) <= 8 and all(isinstance(w, str) and w.strip() for w in words):
            ok[i] = words
    return ok


def calls(work):
    """[(call, result event)] of the calls made so far."""
    return [(c, result_event(work / f"call{c + 1}.jsonl")) for c in range(CALLS) if (work / f"call{c + 1}.jsonl").exists()]


def run(work, n):
    empty = work / "empty"
    empty.mkdir(parents=True, exist_ok=True)
    (work / "settings.json").write_text("{}", encoding="utf-8")
    for call in range(CALLS):
        out = work / f"call{call + 1}.jsonl"
        if out.exists() or n <= 0:
            continue
        costs = [r.get("total_cost_usd") or 0.0 for _, r in calls(work)]
        if costs and sum(costs) + max(costs) > MAX_COST:
            print(f"stopped: ${sum(costs):.3f} spent, the next call could pass ${MAX_COST}")
            return
        cmd = command(work / "settings.json", work / f"call{call + 1}.debug.log")
        cmd[2:2] = ["--model", MODEL, "--tools", ""]
        try:
            r = subprocess.run(cmd, cwd=empty, input=prompt(call).encode("utf-8"), capture_output=True, env=clean_env(), timeout=300)
            stdout, stderr = r.stdout, r.stderr
        except subprocess.TimeoutExpired as e:
            stdout, stderr = e.stdout or b"", b"timeout"
        out.write_bytes(stdout)
        (work / f"call{call + 1}.stderr.txt").write_bytes(stderr)
        res, n = result_event(out), n - 1
        cost = res.get("total_cost_usd") or 0.0
        print(json.dumps({"call": call + 1, "valid_rows": len(parse(call, res.get("result"))), "of": GROUP,
                          "is_error": res.get("is_error", True), "turns": res.get("num_turns"), "cost_usd": round(cost, 4),
                          "total_usd": round(sum(costs) + cost, 4), "models": list(res.get("modelUsage") or {})}), flush=True)


def ranks(index, pos, texts):
    """Rank of the target in the top ten for each text, or None. An empty text finds nothing."""
    out = []
    for item, text in zip(ITEMS, texts):
        got = [int(e["path"]) for e, _ in index.route(text, 10)] if text else []
        want = pos[item["query_id"]]
        out.append(next((i + 1 for i, d in enumerate(got) if d in want), None))
    return out


def recall(rank, k):
    return [int(r is not None and r <= k) for r in rank]


def main():
    mode, data = sys.argv[1], Path(sys.argv[2]) / "data"
    if mode == "run":
        run(Path(sys.argv[3]).resolve(), int(sys.argv[4]))
        return
    skills = read_jsonl(data / "skills" / "train.jsonl")
    at, pos = {s["id"]: i for i, s in enumerate(skills)}, {}
    for r in read_jsonl(data / "qrels" / "train.jsonl"):
        if r["skill_id"] in at and r.get("relevance", 1) > 0:
            pos.setdefault(r["query_id"], set()).add(at[r["skill_id"]])
    with tempfile.TemporaryDirectory() as tmp:
        index, _ = reopened(skills, tmp, "train.db")
        rank = {lang: ranks(index, pos, [i[lang] for i in ITEMS]) for lang in ("tr", "en")}
        found = {lang: {k: sum(recall(r, k)) for k in (5, 10)} for lang, r in rank.items()}
        print("skills", len(skills), "baseline", found, "as known:", found == KNOWN)
        if found != KNOWN or mode == "baseline":
            index.close()
            sys.exit(0 if found == KNOWN else 1)
        work, words = Path(sys.argv[3]), {}
        done = calls(work)
        for call, res in done:
            words.update(parse(call, res.get("result")))
        rank["keywords"] = ranks(index, pos, [" ".join(words.get(i + 1, [])) for i in range(len(ITEMS))])
        index.close()
    res = {"model": MODEL, "calls": len(done), "cost_usd": round(sum(r.get("total_cost_usd") or 0 for _, r in done), 4),
           "valid_rows": len(words), "skills": len(skills), "found": {
               name: {f"top{k}": sum(recall(r, k)) for k in (5, 10)} for name, r in rank.items()}, "keywords_vs_turkish": {}}
    for k in (5, 10):
        new, old = recall(rank["keywords"], k), recall(rank["tr"], k)
        res["keywords_vs_turkish"][f"top{k}"] = {
            "diff_points_95ci": [round(100 * v, 1) for v in bootstrap(new, old)],
            "won": sum(a > b for a, b in zip(new, old)), "lost": sum(a < b for a, b in zip(new, old))}
    diff, low, _ = res["keywords_vs_turkish"]["top5"]["diff_points_95ci"]
    res["decision"] = ("incomplete" if len(done) < CALLS else "go" if diff >= 20 and low > 10 else "stop" if diff < 10 else "unclear")
    res["rows"] = [{"n": i + 1, "query_id": item["query_id"], "target": item["target"], "keywords": words.get(i + 1),
                    "rank_tr": rank["tr"][i], "rank_en": rank["en"][i], "rank_keywords": rank["keywords"][i]}
                   for i, item in enumerate(ITEMS)]
    Path(sys.argv[4]).write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in res.items() if k != "rows"}, indent=1))


if __name__ == "__main__":
    main()
