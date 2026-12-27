"""Per-call record for the exploratory scale probe (PLAN §5.0).

Usage: python -I check_scale.py <work_dir> <prompts_json> <out_dir> <summary_out_json> [<baseline_first_request_tokens>]
Records: target loaded, other skills loaded (near-duplicate or not), skills registered, names and descriptions
in the listing as far as the debug log tells, budget warning, first-request context size and an estimate of the
listing's tokens (first request minus a no-catalog baseline), context window and model.
"""
import json, re, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_runs import events  # noqa: E402


def main():
    work, out = Path(sys.argv[1]), Path(sys.argv[3])
    data = json.load(open(sys.argv[2], encoding="utf-8"))
    near = data.get("near_duplicates", {})
    base = int(sys.argv[5]) if len(sys.argv) > 5 else None
    catalog = {p.name for p in (work / "proj_native" / ".claude" / "skills").iterdir()}
    rows = []
    for p in data["prompts"]:
        jl = out / f"{p['id']}_A.jsonl"
        if not jl.exists():
            continue
        evs = list(events(jl))
        dtext = jl.with_suffix(".debug.log").read_text(encoding="utf-8", errors="replace")
        init = next(e for e in evs if e.get("type") == "system" and e.get("subtype") == "init")
        res = next(e for e in evs if e.get("type") == "result")
        first = next(e for e in evs if e.get("type") == "assistant")["message"]["usage"]
        first_total = first.get("input_tokens", 0) + first.get("cache_creation_input_tokens", 0) + first.get("cache_read_input_tokens", 0)
        loads = []
        for e in evs:
            if e.get("type") != "assistant":
                continue
            for b in e["message"].get("content", []):
                if b.get("type") == "tool_use" and b["name"] == "Skill":
                    loads.append(("Skill", str(b["input"].get("skill"))))
                elif b.get("type") == "tool_use" and b["name"] == "Read" and str(b["input"].get("file_path", "")).replace("\\", "/").lower().endswith("/skill.md"):
                    loads.append(("Read", str(b["input"]["file_path"]).replace("\\", "/").split("/")[-2]))
        others = [s for _, s in loads if s != p["target"]]
        warn = re.search(r"Skill listing over budget: (\d+) skills, (\d+) chars > (\d+) budget", dtext)
        mu = next(iter(res["modelUsage"].values()))
        rows.append({
            "id": p["id"], "lang": p["lang"], "kind": p["kind"], "target": p["target"],
            "target_loaded": p["target"] in [s for _, s in loads],
            "load_via": [v for v, s in loads if s == p["target"]],
            "wrong_loaded": others, "wrong_is_near_duplicate": [s in near.get(p["target"], []) for s in others],
            "skills_registered": len(init.get("skills") or []),
            "catalog_registered": sum(1 for s in init.get("skills") or [] if s in catalog),
            "listing_names": "all (docs: the listing always contains every skill name)",
            "listing_descriptions": "truncated/dropped, count not logged" if warn else "all",
            "budget_warning": warn.group(0) if warn else None,
            "first_request_context_tokens": first_total,
            "listing_tokens_estimate": first_total - base if base else None,
            "context_window": mu.get("contextWindow"), "model": init.get("model"),
            "num_turns": res.get("num_turns"), "cost_usd": res.get("total_cost_usd"),
            "yaml_parse_failures": dtext.count("failed to parse and was ignored"),
        })
    json.dump(rows, open(sys.argv[4], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for r in rows:
        print(r["id"], r["kind"], r["target"], "| hit:", r["target_loaded"], r["load_via"], "| other:", r["wrong_loaded"], r["wrong_is_near_duplicate"],
              "| ctx", r["first_request_context_tokens"], "list~", r["listing_tokens_estimate"], "| turns", r["num_turns"], "| $", round(r["cost_usd"], 3))
    print("total $", round(sum(r["cost_usd"] for r in rows), 2), "| hits", sum(r["target_loaded"] for r in rows), "/", len(rows))
    print("registered", {r["skills_registered"] for r in rows}, "catalog", {r["catalog_registered"] for r in rows}, "window", {r["context_window"] for r in rows}, "model", {r["model"] for r in rows})
    print("warning", {r["budget_warning"] for r in rows})


if __name__ == "__main__":
    main()
