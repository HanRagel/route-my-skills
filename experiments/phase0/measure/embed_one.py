# Measures one model in a fresh process: load time, RSS, per-query latency, and a tiny TR/EN sanity check.
import sys, time, json, os, statistics
t0 = time.perf_counter()
import numpy as np, psutil
name, path, kind = sys.argv[1], sys.argv[2], sys.argv[3]
QP = {"e5": "query: ", "harrier": "Instruct: Given a user request, retrieve the agent skill that can handle it\nQuery: ", "gemma": "task: search result | query: "}.get(kind, "")
DP = {"e5": "passage: ", "gemma": "title: none | text: "}.get(kind, "")
if kind == "m2v":
    from model2vec import StaticModel
    m = StaticModel.from_pretrained(path)
    enc = lambda texts: m.encode(texts)
else:
    import onnxruntime as ort
    from tokenizers import Tokenizer
    tok = Tokenizer.from_file(os.path.join(path, "tokenizer.json"))
    tok.enable_truncation(512)
    onnx_dir = os.path.join(path, "onnx")
    f = [x for x in os.listdir(onnx_dir) if x.endswith(".onnx")][0]
    sess = ort.InferenceSession(os.path.join(onnx_dir, f), providers=["CPUExecutionProvider"])
    in_names = [i.name for i in sess.get_inputs()]; out_names = [o.name for o in sess.get_outputs()]
    def enc(texts):
        outs = []
        for t in texts:  # batch 1, as in a hook
            e = tok.encode(t); ids = np.array([e.ids], dtype=np.int64); am = np.ones_like(ids)
            feed = {"input_ids": ids, "attention_mask": am}
            if "token_type_ids" in in_names: feed["token_type_ids"] = np.zeros_like(ids)
            if "position_ids" in in_names: feed["position_ids"] = np.arange(ids.shape[1], dtype=np.int64)[None]
            res = dict(zip(out_names, sess.run(None, feed)))
            if "sentence_embedding" in res: v = res["sentence_embedding"][0]
            else:
                h = res.get("last_hidden_state", list(res.values())[0])[0]
                v = h[-1] if kind == "harrier" else (h[0] if kind == "cls" else h.mean(0))
            outs.append(v / np.linalg.norm(v))
        return np.stack(outs)
enc(["warm up"])
load_s = time.perf_counter() - t0
rss = psutil.Process().memory_info().rss / 2**20
short = ["fill in this pdf form", "bu pdf formunu doldur", "write unit tests for my api", "excel tablosundaki verileri grafiğe dök",
         "review my pull request", "commit mesajı yaz", "convert docx to markdown", "bir sunum hazırla", "deploy to kubernetes", "SQL sorgusunu optimize et"] * 3
long = [("I am working on a data pipeline that ingests CSV files from several vendors, normalises the column names, "
         "deduplicates customer records and then writes everything to a Postgres warehouse. " * 6)] * 10
def lat(qs):
    ts = []
    for q in qs:
        t = time.perf_counter(); enc([QP + q]); ts.append((time.perf_counter() - t) * 1000)
    ts.sort(); return round(statistics.median(ts), 2), round(ts[int(0.95 * len(ts)) - 1], 2)
s50, s95 = lat(short); l50, l95 = lat(long)
# Sanity only: does a Turkish request land nearer its English skill than a distractor?
pairs = [("bu pdf formunu doldur", "Fill in PDF form fields programmatically", "Generate unit tests for Python code"),
         ("excel tablosundaki verileri grafiğe dök", "Create charts from spreadsheet data", "Write git commit messages"),
         ("commit mesajı yaz", "Write clear git commit messages", "Convert Word documents to Markdown"),
         ("bir sunum hazırla", "Create PowerPoint presentation slides", "Optimise SQL queries"),
         ("SQL sorgusunu optimize et", "Optimise slow SQL queries", "Create PowerPoint presentation slides")]
ok = 0
for q, pos, neg in pairs:
    qv = enc([QP + q])[0]; pv, nv = enc([DP + pos, DP + neg])
    ok += float(qv @ pv) > float(qv @ nv)
print(json.dumps(dict(model=name, load_s=round(load_s, 2), rss_mb=round(rss), short_p50_ms=s50, short_p95_ms=s95,
                      long_p50_ms=l50, long_p95_ms=l95, tr_sanity=f"{ok}/5")))
