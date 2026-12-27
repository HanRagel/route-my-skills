import subprocess, time, statistics, json, sys, os
py = os.path.abspath("venv/Scripts/python.exe"); md = os.path.abspath("models/intfloat__multilingual-e5-small"); PORT = 47832
d = subprocess.Popen([py, "-I", os.path.abspath("scripts/daemon_e5.py"), md, md + "/onnx/model_qint8_avx512_vnni.onnx", str(PORT)], stdout=subprocess.PIPE, text=True)
assert d.stdout.readline().strip() == "ready"
qs = json.load(open("e5_texts.json", encoding="utf-8"))["queries"]
base_py = subprocess.run([py, "-c", "import sys; print(sys._base_executable)"], capture_output=True, text=True).stdout.strip()
cases = {"node client -> e5 int8 service": ["node", os.path.abspath("scripts/client.js"), str(PORT)],
         "python stdlib client -> e5 int8 service": [base_py, "-I", "-S", os.path.abspath("scripts/client_py.py"), str(PORT)]}
res = {}
for name, cmd in cases.items():
    ts, comp = [], []
    for i in range(61):
        q = qs[i % len(qs)]
        t = time.perf_counter(); r = subprocess.run(cmd, input=json.dumps({"prompt": q}, ensure_ascii=False).encode("utf-8"), capture_output=True)
        ts.append((time.perf_counter() - t) * 1000)
        out = json.loads(r.stdout); comp.append(json.loads(out["hookSpecificOutput"]["additionalContext"])["compute_ms"])
    w = sorted(ts[1:]); c = sorted(comp[1:])
    res[name] = dict(n=60, e2e_p50_ms=round(statistics.median(w), 1), e2e_p95_ms=round(w[56], 1), first_ms=round(ts[0], 1),
                     service_compute_p50_ms=round(statistics.median(c), 2), service_compute_p95_ms=round(c[56], 2))
    print(name, res[name])
d.kill(); json.dump(res, open("e2e_results_f32.json", "w"), indent=1)
