import subprocess, time, statistics, os
for name, cmd in {"node -e ''": ["node", "-e", ""], "node require('net') only": ["node", "-e", "require('net')"]}.items():
    ts = []
    for i in range(31):
        t = time.perf_counter(); subprocess.run(cmd, capture_output=True); ts.append((time.perf_counter() - t) * 1000)
    w = sorted(ts[1:]); print(name, round(statistics.median(w), 1), round(w[28], 1))
