import subprocess, time, statistics, os, json, sys
base = sys.argv[1]; site = os.path.abspath("venv/Lib/site-packages"); vec = os.path.abspath("vec10k.npy")
env = dict(os.environ, PYTHONPATH=site)
d = subprocess.Popen([os.path.abspath("venv/Scripts/python.exe"), "-I", os.path.abspath("scripts/daemon.py"), vec]); time.sleep(3)
payload = b'{"prompt":"pdf formunu doldur"}'
cases = {
 "base python + numpy via PYTHONPATH, hook skeleton": ([base, os.path.abspath("scripts/hook_skeleton.py"), vec], env),
 "base python -I -S stdlib client -> daemon": ([base, "-I", "-S", os.path.abspath("scripts/client.py")], None),
}
out = {}
for name, (cmd, e) in cases.items():
    ts = []
    for i in range(31):
        t = time.perf_counter(); r = subprocess.run(cmd, input=payload, capture_output=True, env=e); ts.append((time.perf_counter()-t)*1000)
        assert r.returncode == 0, r.stderr
    w = sorted(ts[1:]); out[name] = dict(first_ms=round(ts[0],1), p50_ms=round(statistics.median(w),1), p95_ms=round(w[28],1))
    print(f"{name:55s} first {ts[0]:6.1f} p50 {out[name]['p50_ms']:6.1f} p95 {out[name]['p95_ms']:6.1f} ms")
d.kill()
json.dump(out, open("startup_results2.json","w"), indent=1)
