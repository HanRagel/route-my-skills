# Routing service for the measurement: embeds the prompt with e5-small int8, scores a 10k x 384 float16 index,
# returns the top 5. One request per connection: the client sends JSON and half-closes.
import json, os, socket, sys, time
import numpy as np, onnxruntime as ort
from tokenizers import Tokenizer
md, onnx_file, port = sys.argv[1], sys.argv[2], int(sys.argv[3])
tok = Tokenizer.from_file(os.path.join(md, "tokenizer.json")); tok.enable_truncation(512)
sess = ort.InferenceSession(onnx_file, providers=["CPUExecutionProvider"])
rng = np.random.default_rng(0); idx = rng.standard_normal((10000, 384)).astype(np.float32)
idx = (idx / np.linalg.norm(idx, axis=1, keepdims=True)).astype(np.float32)
def embed(t):
    e = tok.encode("query: " + t); ids = np.array([e.ids], dtype=np.int64); am = np.ones_like(ids)
    h = sess.run(None, {"input_ids": ids, "attention_mask": am, "token_type_ids": np.zeros_like(ids)})[0][0].mean(0)
    return (h / np.linalg.norm(h)).astype(np.float32)
embed("warm up")
srv = socket.socket(); srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); srv.bind(("127.0.0.1", port)); srv.listen(16)
print("ready", flush=True)
while True:
    c, _ = srv.accept(); buf = b""
    while True:
        chunk = c.recv(65536)
        if not chunk: break
        buf += chunk
    t = time.perf_counter(); prompt = json.loads(buf.decode("utf-8")).get("prompt", "")
    s = idx @ embed(prompt); top = np.argpartition(-s, 5)[:5]
    c.sendall(json.dumps({"top": top.tolist(), "compute_ms": round((time.perf_counter() - t) * 1000, 2)}).encode()); c.close()
