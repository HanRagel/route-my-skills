"""Translate skill names and descriptions to Turkish once, at indexing time, with a local model.

Usage: python translate_catalog.py <skills_jsonl_or_catalog_json> <ct2_model_dir> <out_json> [<limit>]
<ct2_model_dir>: a Marian en-tr model converted to CTranslate2 int8, with its source.spm and target.spm inside.
Needs: ctranslate2, sentencepiece. Output: {skill id or name: {"name": ..., "description": ...}}.
Descriptions are cut to 400 characters. The output is a cache: finished skills are not translated again.
"""
import json
import sys
import time
from pathlib import Path

MAX_CHARS = 400
BATCH = 256


def load(path):
    text = Path(path).read_text(encoding="utf-8")
    if str(path).endswith(".jsonl"):
        return [json.loads(l) for l in text.splitlines() if l.strip()]
    return json.loads(text)["skills"]


def main():
    import ctranslate2
    import sentencepiece as spm

    skills, model, out = load(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    skills = skills[:int(sys.argv[4])] if len(sys.argv) > 4 else skills
    src, tgt = (spm.SentencePieceProcessor(model_file=str(model / f"{s}.spm")) for s in ("source", "target"))
    tr = ctranslate2.Translator(str(model), device="cpu", compute_type="int8", intra_threads=4)

    def translate(texts):
        toks = [src.encode(t, out_type=str) + ["</s>"] for t in texts]
        res = tr.translate_batch(toks, beam_size=1, max_batch_size=4096, batch_type="tokens", max_decoding_length=200)
        return [tgt.decode(r.hypotheses[0]) for r in res]

    done = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}
    todo = [s for s in skills if s.get("id", s["name"]) not in done]
    t = time.perf_counter()
    for i in range(0, len(todo), BATCH):
        part = todo[i:i + BATCH]
        names = translate([s["name"].replace("-", " ") for s in part])
        descs = translate([" ".join((s.get("description") or "").split())[:MAX_CHARS] for s in part])
        done.update({s.get("id", s["name"]): {"name": n, "description": d} for s, n, d in zip(part, names, descs)})
        out.write_text(json.dumps(done, ensure_ascii=False), encoding="utf-8")
        print(f"{i + len(part)}/{len(todo)} in {time.perf_counter() - t:.0f}s", flush=True)


if __name__ == "__main__":
    main()
