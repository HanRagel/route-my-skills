import subprocess, json, sys, os
py = sys.executable; M = os.path.abspath("models")
runs = [("potion-multilingual-128M (static)", "minishlab__potion-multilingual-128M", "m2v"),
        ("multilingual-e5-small fp32", "intfloat__multilingual-e5-small", "e5"),
        ("paraphrase-multilingual-MiniLM-L12 fp32", "sentence-transformers__paraphrase-multilingual-MiniLM-L12-v2", "mean"),
        ("harrier-oss-v1-270m int8", "onnx-community__harrier-oss-v1-270m-ONNX", "harrier"),
        ("embeddinggemma-300m int8", "onnx-community__embeddinggemma-300m-ONNX", "gemma"),
        ("bge-small-en-v1.5 fp32 (EN only)", "BAAI__bge-small-en-v1.5", "cls")]
res = []
for name, d, kind in runs:
    r = subprocess.run([py, "-I", os.path.abspath("scripts/embed_one.py"), name, os.path.join(M, d), kind], capture_output=True, text=True)
    line = r.stdout.strip().splitlines()[-1] if r.returncode == 0 else json.dumps({"model": name, "error": r.stderr[-400:]})
    print(line); res.append(json.loads(line))
json.dump(res, open("embed_results.json", "w"), indent=1)
