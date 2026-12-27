import subprocess, sys, time, statistics, json, os
import numpy as np
vec = os.path.abspath("vec10k.npy")
np.save(vec, (np.random.rand(10000, 384).astype(np.float16)))
venv_py = os.path.abspath("venv/Scripts/python.exe")
payload = json.dumps({"prompt": "pdf formunu doldur", "session_id": "x"}).encode()
cases = {
  "system python -I -c pass": ["python", "-I", "-c", "pass"],
  "venv python -I -S -c pass": [venv_py, "-I", "-S", "-c", "pass"],
  "venv python -I import json,sys": [venv_py, "-I", "-c", "import json,sys"],
  "venv python -I import numpy": [venv_py, "-I", "-c", "import numpy"],
  "hook skeleton (numpy, mmap 10k x 384, score)": [venv_py, "-I", os.path.abspath("scripts/hook_skeleton.py"), vec],
  "node -e ''": ["node", "-e", ""],
}
res = {}
for name, cmd in cases.items():
    ts = []
    for i in range(31):
        t = time.perf_counter()
        r = subprocess.run(cmd, input=payload, capture_output=True)
        ts.append((time.perf_counter() - t) * 1000)
        assert r.returncode == 0, r.stderr
    first, warm = ts[0], sorted(ts[1:])
    res[name] = dict(first_ms=round(first,1), p50_ms=round(statistics.median(warm),1), p95_ms=round(warm[int(0.95*len(warm))-1],1))
    print(f"{name:48s} first {first:7.1f}  p50 {res[name]['p50_ms']:7.1f}  p95 {res[name]['p95_ms']:7.1f} ms")
json.dump(res, open("startup_results.json","w"), indent=1)
