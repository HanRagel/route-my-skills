# One e5-small variant in a fresh process: load time, RSS, latency, and embeddings of a fixed text set for agreement checks.
import sys, time, json, os, statistics
t0 = time.perf_counter()
import numpy as np, psutil, onnxruntime as ort
from tokenizers import Tokenizer
model_dir, onnx_file, out_npy, texts_json = sys.argv[1:5]
tok = Tokenizer.from_file(os.path.join(model_dir, "tokenizer.json")); tok.enable_truncation(512)
sess = ort.InferenceSession(onnx_file, providers=["CPUExecutionProvider"])
names = [i.name for i in sess.get_inputs()]
def enc(t):
    e = tok.encode(t); ids = np.array([e.ids], dtype=np.int64); am = np.ones_like(ids)
    feed = {"input_ids": ids, "attention_mask": am}
    if "token_type_ids" in names: feed["token_type_ids"] = np.zeros_like(ids)
    h = sess.run(None, feed)[0][0].mean(0); return h / np.linalg.norm(h)
enc("query: warm up")
load_s = time.perf_counter() - t0; rss = psutil.Process().memory_info().rss / 2**20
texts = json.load(open(texts_json, encoding="utf-8"))
short = ["query: " + q for q in texts["queries"]]
long = ["query: " + ("I am working on a data pipeline that ingests CSV files from several vendors, normalises the column names, deduplicates customer records and then writes everything to a Postgres warehouse. " * 6)] * 10
def lat(qs):
    ts = []
    for q in qs:
        t = time.perf_counter(); enc(q); ts.append((time.perf_counter() - t) * 1000)
    ts.sort(); return round(statistics.median(ts), 2), round(ts[max(0, int(0.95 * len(ts)) - 1)], 2)
s = lat(short); l = lat(long)
embs = np.stack([enc(t) for t in short] + [enc("passage: " + d) for d in texts["docs"]])
np.save(out_npy, embs)
print(json.dumps(dict(file=os.path.basename(onnx_file), disk_mb=round(os.path.getsize(onnx_file) / 1e6), load_s=round(load_s, 2), rss_mb=round(rss), short_p50_ms=s[0], short_p95_ms=s[1], long_p50_ms=l[0], long_p95_ms=l[1])))
