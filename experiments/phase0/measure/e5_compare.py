import json, subprocess, sys, os, numpy as np
py = sys.executable; md = os.path.abspath("models/intfloat__multilingual-e5-small")
cat = json.load(open("catalog400_v2.json", encoding="utf-8"))["skills"]
docs = [s["name"].replace("-", " ") + ": " + s["description"] for s in cat[:400]]
queries = ["fill in this pdf form", "bu pdf formunu doldur", "write unit tests for my api", "excel tablosundaki verileri grafiğe dök",
           "review my pull request", "commit mesajı yaz", "convert docx to markdown", "bir sunum hazırla", "deploy to kubernetes",
           "SQL sorgusunu optimize et", "set up realtime chat with pub/sub", "Docker imajlarımı güvenli hale getir", "translate my app strings",
           "analyse this csv and plot trends", "bir REST API için dokümantasyon yaz", "refactor this React component", "kubernetes pod loglarını incele",
           "write a changelog entry", "veritabanı şemasını tasarla", "generate a privacy policy", "make a landing page", "e-posta kampanyası taslağı yaz",
           "find security vulnerabilities in my code", "set up CI with GitHub Actions", "bir makine öğrenmesi modelini değerlendir",
           "summarise this research paper", "create a terraform module", "mobil uygulama için push bildirimi ekle", "optimise images for the web", "write a cover letter"]
json.dump({"queries": queries, "docs": docs}, open("e5_texts.json", "w", encoding="utf-8"), ensure_ascii=False)
variants = {"fp32": f"{md}/onnx/model.onnx", "int8_avx512_vnni (HF)": f"{md}/onnx/model_qint8_avx512_vnni.onnx", "int8_dynamic (own)": f"{md}/onnx_dyn/model_int8.onnx"}
res, E = {}, {}
for k, f in variants.items():
    out = f"e5_{k.split()[0]}.npy"
    r = subprocess.run([py, "-I", os.path.abspath("scripts/e5_variant.py"), md, f, out, "e5_texts.json"], capture_output=True, text=True)
    if r.returncode: print(k, "ERROR", r.stderr[-300:]); continue
    res[k] = json.loads(r.stdout.strip().splitlines()[-1]); E[k] = np.load(out)
nq = len(queries); base = E["fp32"]
def top5(e): return np.argsort(-(e[:nq] @ e[nq:].T), axis=1)[:, :5]
bt = top5(base)
for k, e in E.items():
    cos = float(np.mean(np.sum(e * base, axis=1)))
    t = top5(e); top1 = float(np.mean(t[:, 0] == bt[:, 0])); ov = float(np.mean([len(set(a) & set(b)) / 5 for a, b in zip(t, bt)]))
    res[k].update(mean_cos_vs_fp32=round(cos, 4), top1_agree_vs_fp32=round(top1, 3), top5_overlap_vs_fp32=round(ov, 3))
    print(k, json.dumps(res[k]))
json.dump(res, open("e5_int8_results.json", "w"), indent=1)
