# Çalışma günlüğü

## 2026-12-27: Oturum 1: Araştırma ve tasarım

**Yapılanlar**
- Mevcut projeler incelendi: SkillRoute, claude-skills-mcp, skill-router-mcp, skill-agent-gateway, PreBrief,
  Vercel eklentisi ve diğerleri. Notlar `docs/RESEARCH.md` dosyasında.
- Claude Code'un hook ve skill belgeleri okundu: `UserPromptSubmit` ile `additionalContext` ekleme
  (10.000 karakter sınırı, 30 sn varsayılan zaman aşımı) ve skill listeleme bütçesi.
- Tasarım ve yol haritası taslağı `docs/PLAN.md` dosyasına yazıldı. `CLAUDE.md` oluşturuldu.

**Bulgular**
- SkillRoute araç çağrısına dayanıyor. Yerel embedding, Türkçe desteği, yayınlanmış benchmark ve
  "skill gerekmiyor" çıktısı yok. Farkımız gerçek; en güçlü farkımız ölçülmüş benchmark.
- Claude Code skill adlarını her zaman listede tutuyor, bütçe aşılınca açıklamaları düşürüyor.
- Token kazancı için skill'lerin yerel listeden çıkarılması gerekiyor (library modu).
- Risk: modelin hook ile eklenen bağlamı görmezden gelmesi (PreBrief'in gözlemi). Uçtan uca ölçülecek.

**Henüz ölçülmedi:** hiçbir performans sayısı yok.

**Sonraki adım:** Kullanıcı PLAN.md §6'daki soruları yanıtlayıp planı onaylarsa Aşama 0 keşif denemelerine
başlanacak: Windows'ta hook soğuk başlatma süresi, enjeksiyona uyum, yükleme yolu ve embedding modeli seçimi.

## 2026-12-27: Oturum 3: İkinci araştırma turu, plan v2

**Yapılanlar**
- meta-router, Smart-Suggest, SkillRet ve SkillRouter incelendi. Kullanıcının `disable-model-invocation` ve
  `name-only` iddiaları belgeden doğrulandı. `RESEARCH.md` ve `PLAN.md` (v2) yeniden yazıldı.

**Bulgular**
- Hook + yerel embedding + eşik artık fark değil, çünkü meta-router bunu yapıyor.
- Benimseme kanıtı zayıf. meta-router kayıtlarında önerilerin %2,1'i izlenmiş. SkillRet'in uçtan uca
  deneyinde Pass@1 değişmemiş.
- SkillRet katalog olarak kullanılacak (Apache-2.0 + MIT/Apache skill'ler). Veri indirilecek, depoya kopyalanmayacak.

**Not:** `claude/project-thread-dyx98l` dalı (gece CI işi) henüz `main`'e birleştirilmedi. O dal da `PLAN.md`
ve `GUNLUK.md` dosyalarına ekleme yapıyor; birleştirirken çakışma çıkar.

**Sonraki adım:** Kullanıcı plan v2'yi onaylarsa Aşama 0 başlayacak. 90 `claude -p` çağrısı ayrıca onaya sunulacak.

## 2026-12-27: Oturum 4: Aşama 0, ölçümler ve 15 çağrılık deneme turu

**Kapı ölçütleri** deneyden önce commit'lendi (`6807a2d`).

**Hook başlatma süresi** (Windows 11, i7-13700H, Microsoft Store Python 3.10; 30 tekrar, p50 / p95 ms)
- `python -c pass`: 26–34 / 36. Store takma adının tam yoluyla 61 ms. venv yönlendiricisiyle 77 / 80.
- Ek olarak `import numpy`: 169 / 178. numpy yüklemesi tek başına yaklaşık 80 ms.
- numpy ile süreç içi hook iskeleti (10.000 × 384 vektör): 172–182 / 176–189.
- Yalnızca stdlib kullanan istemci + yerel daemon: 99 / 125. `node -e ''`: 34 / 37.
- **Sonuç:** her mesajda yeni bir Python süreci açıldığında hook'un toplam süresi bu makinede 50 ms'nin altına
  inmiyor. Yönlendirme hesabı daemon içinde yapılırsa ayrıca ölçülecek. Hook istemcisi Node ile ya da native
  yazılırsa süre düşebilir; native ölçülmedi.

**Embedding adayları** (CPU, tek istek, onnxruntime 1.23; kısa = yaklaşık 8 kelime, uzun = yaklaşık 170 kelime)

| Model | Lisans | Yükleme | RSS | Kısa p50/p95 | Uzun p50/p95 |
|---|---|---|---|---|---|
| potion-multilingual-128M (statik) | MIT | 5,3 s | 1.685 MB | 0,03 / 0,05 ms | 0,23 / 0,32 ms |
| multilingual-e5-small fp32 | MIT | 1,3 s | 768 MB | 5,1 / 6,7 ms | 30 / 35 ms |
| paraphrase-multilingual-MiniLM-L12 | Apache-2.0 | 1,3 s | 771 MB | 4,3 / 5,2 ms | 30 / 35 ms |
| harrier-oss-v1-270m int8 | MIT | 1,2 s | 242 MB | 117 / 123 ms | 202 / 205 ms |
| embeddinggemma-300m int8 | Gemma (OSI değil) | 1,4 s | 1.284 MB | 116 / 119 ms | 232 / 244 ms |
| bge-small-en-v1.5 (yalnızca İngilizce) | MIT | 0,4 s | 205 MB | 4,2 / 4,7 ms | 26 / 28 ms |

- Türkçe sağlama testi (5 TR isteği × doğru ve yanlış İngilizce açıklama): İngilizce bge 4/5, diğerleri 5/5.
  Çok kolay bir test; **kalite ölçümü değildir**. Kalite SkillRet ile ölçülecek.
- harrier ve gemma CPU'da her mesaj için yavaş. Bu modellerin int8 sürümünün neden yavaş olduğu incelenmedi.
- Her model her mesajda yeniden yüklenemez (en az 0,4–5 s), bu yüzden **daemon şart**.

**Deneme turu** (5 istek × 3 koşul = 15 çağrı, kapıya katılmaz; model `claude-opus-5-5`)
- Başarı: A 0/5, B 2/5, C 4/5. Skill aracı hiç çağrılmadı; tüm yüklemeler `Read` ile yapıldı.
- CLI'nın bildirdiği API karşılığı maliyet $1,63. Toplam 126 bin önbelleğe yazılan, 489 bin önbellekten
  okunan ve 26 bin çıktı token'ı.
- **Düzenek sorunları (kapıdan önce düzeltilmeli):**
  1. Proje skill'leri **hiç yüklenmedi**: debug kaydında `Loaded 0 unique skills ... project: 0`, listede
     yalnızca yerleşik skill'ler var. Bu yüzden A koşulu yerel liste taban çizgisi olarak geçersiz. B'de model
     skill'i adından bulup `Read` ile okudu. Olası nedenler: `--restricted` ya da klasör güveni. Doğrulanmadı.
  2. Kullanıcının home klasörü bir git deposu ve test klasörü onun içindeydi. Claude Code home klasörünün git
     durumunu, yani başka projelerin ve dosyaların adlarını, test oturumlarının bağlamına ekledi. Dosya araçları
     `--restricted` sayesinde dışarı çıkamadı (doğrulandı).
  3. Alt süreçler bu oturumun `CLAUDE_CODE_*` ortam değişkenlerini devraldı.
  4. `--restricted` ile model sık sık "shell yok" dedi. p5'te (git) hook olsa da skill yüklenmedi. Kısıtlı
     ortam benimsemeyi aşağı çekebilir.
- Ham çıktılar depoya eklenmedi, çünkü özel dosya adları içeriyorlar. Yalnızca özet tablo
  `experiments/phase0/results/pilot_summary.json` dosyasında.

**Sonraki adım:** Kullanıcıya kota sorulacak ve durulacak. Düzeneği düzeltmek için bir tanı denemesi
(birkaç çağrı) ve kapı deneyi ayrıca onaya sunulacak.

## 2026-12-27: Oturum 5: Düzenek düzeltmesi ve çağrısız ölçümler

**Karar (kullanıcı):** 90 çağrılık deney onaylanmadı. Tanı için en fazla 3 `claude -p` çağrısı onaylandı. Her
turdan önce ve sonra kullanıcıya `/usage` değeri sorulacak.

**Düzenek** (PLAN §5.0, "Sapma 1"; karar ölçütleri değişmedi)
- Test projeleri `C:\rms-phase0` altında; her biri kendi git deposunda, commit'li ve temiz.
- Alt süreçler `CLAUDE_CODE_*`, `CLAUDECODE`, `CLAUDE_PID` ve `CLAUDE_EFFORT` olmadan başlatılıyor.
- `--setting-sources project`; üç koşulda araçlar ve izinler aynı. Library C projesinin içinde.
- Skill kopyalarında frontmatter yalnızca ad ve açıklamaya indirildi (400 skill'in 73'ünde riskli alan vardı).
  `` !`komut` `` satırları silindi (4 skill). Katalog yeniden örneklendi (seed aynı, uygun havuz 8.440 skill).
- Tanı betiği `run_diag.py` hazır; **çalıştırılmadı** (önce `/usage` sorulacak).

**multilingual-e5-small int8** (CPU, tek istek)

| Sürüm | Disk | RSS | Yükleme | Kısa p50/p95 | Uzun p50/p95 | fp32'ye göre ilk-1 uyumu / ilk-5 örtüşmesi |
|---|---|---|---|---|---|---|
| fp32 | 470 MB | 768 MB | 1,8 s | 5,5 / 7,0 ms | 39 / 43 ms | 1,00 / 1,00 |
| int8 (HF, avx512_vnni) | 118 MB | 432 MB | 1,2 s | 4,4 / 5,7 ms | 23 / 25 ms | 0,90 / 0,88 |
| int8 (kendi dinamik nicemlemem) | 118 MB | 430 MB | 1,3 s | 3,2 / 4,6 ms | 21 / 24 ms | 0,67 / 0,75 |

- Uyum ölçümü 30 kısa TR/EN istek ve 400 skill'lik bir katalogla yapıldı; kalite ölçümü değil, nicemlemenin ne
  kadar sıralama değiştirdiğinin göstergesi. Kendi dinamik nicemlemem sıralamayı belirgin biçimde değiştiriyor.

**Gerçek servise bağlanan hook istemcisi** (servis: e5 int8 HF + 10.000 × 384 float32 indeks; 60 istek)
- Servisteki hesap (gömme + skor + ilk 5): p50 3,7 ms, p95 4,7 ms. float16 indeksle 21 / 30 ms çıktı,
  çünkü numpy float16 matris çarpımında BLAS kullanmıyor. Bu yüzden indeks float32 tutulmalı.
- **Node istemcisi, uçtan uca: p50 57 ms, p95 63 ms.** Boş `node` açılışı 35 / 37 ms; geri kalan yaklaşık 20 ms
  stdin, yerel soket ve çıktı.
- Python stdlib istemcisi, uçtan uca: p50 86 ms, p95 96 ms.
- Sonuç: 50 ms hedefini yalnızca hesap kısmı tutuyor. Hook'un toplam süresi Node ile bile yaklaşık 60 ms.
  Native istemci ölçülmedi.

**PLAN düzeltmesi:** "ayrı bir sunucu kurmadan" iddiası kaldırıldı. Servis gerekiyor; ilk hook çağrısında
kendiliğinden başlayıp boşta kapanacak.

**Sonraki adım:** Kullanıcıdan `/usage` değeri alınacak, ardından en fazla 3 tanı çağrısı yapılacak. Yeni deneme
turu ve 90 çağrı için ayrı onay istenecek.

## 2026-12-27: Oturum 6: Temizlik, push taraması, 3 tanı çağrısı

**`/usage` (haftalık):** tanıdan önce %61; sonrası kullanıcıya soruldu.

**Temizlik:** `experiments/phase0/__pycache__` git'ten çıkarıldı ve `.gitignore` eklendi. Push öncesi tarama
betiği `tools/prepush_scan.py` ve yerel `pre-push` hook'u eklendi; kural CLAUDE.md'de. Tarama, daha önce
gönderilmiş `c0992f1` commit'indeki `.pyc` dosyasında yerel bir kullanıcı yolu buldu. Kullanıcının
talimatıyla geçmiş yeniden yazılmadı.

**Tanı çağrıları** (`C:\rms-phase0`, temiz ortam; özetler `experiments/phase0/results/diag_*.json`)

| | Yalıtım | Katalog skill'i listede | Diğer | Bütçe uyarısı |
|---|---|---|---|---|
| (a) | `--restricted` | **0 / 400** (`project: 0`) | 18 yerleşik skill, yalnızca yerleşik eklentiler, MCP yok | yok |
| (b) | `--setting-sources project` | **400 / 400** (`user: 0`) | aynı 18 yerleşik skill, aynı yerleşik eklentiler, MCP yok | `414 skills, 99676 chars > 30000 budget — descriptions will be truncated` |
| (c) | (b) + liste yoklaması | 400 / 400 | aynı | aynı |

- `--restricted` proje skill'lerini yüklemiyor; deneme turundaki A koşulunun geçersizliği bundandı.
  `--setting-sources project` ile kişisel skill, kişisel eklenti, hook ya da MCP sızıntısı görülmedi
  (`system/init`). Yerleşik `cc-plugin-*` eklentileri ve 18 yerleşik skill iki modda da var.
- **(c) bulgusu:** bu bütçede açıklamalar seçici olarak düşürülmüyor, **hepsi kısaltılıyor**. Alfabeye yayılmış
  12 skill'in hepsinde listede açıklamanın yalnızca ilk 21–34 karakteri vardı; 21 karakterlik tek açıklama tam
  çıktı. Bu ölçüm modelin kendi bağlamını aktarmasına dayanıyor, yani dolaylı.
  - Sonuç: 400 skill'de "açıklama var / açıklama düştü" katmanları oluşmuyor. Ön kayıttaki katman tasarımı
    kapıdan önce kullanıcıyla yeniden konuşulmalı.
- 3 çağrının CLI'nın bildirdiği API karşılığı maliyeti $0,27.

**PLAN notları:** kapı istekleri komut gerektirmeyen görevlerden seçilecek (Bash kapalı olduğu için sınırlama
olarak yazıldı). Library'nin gerçek kurulumda proje dışında olacağı ve bunun okuma izni gerektirdiği yazıldı;
çözüm dar bir `Read(...)` izin kuralı, bunun için ayrı bir 2 çağrılık deneme planlandı.

**Sonraki adım:** kullanıcıdan tanı sonrası `/usage` değeri alınacak. Katman tasarımı, library izni denemesi
(2 çağrı), yeni deneme turu ve kapı deneyi (90 çağrı) için onay beklenecek.

## 2026-12-27 — Oturum 7: Sapma 2, okuma izni denemesi, ikinci deneme turu, kapı hazırlığı

**Kullanım:** kullanıcının bildirdiği haftalık `/usage` turdan önce %62. Turdan sonraki değer soruldu.

**Sapma 2** (`bf915d2`): katman ayrımı bırakıldı; 400 skill, tek koşul "açıklamalar kısaltılmış".

**Okuma izni denemesi** (2 çağrı; özet `experiments/phase0/results/perm_summary.json`)
- Library `C:\rms-phase0\library`, iki projenin de dışında. İstek Türkçe, hedef `logseq-outline`.
- Kural olmadan: okuma reddedildi (`permission_denials` 1), skill yüklenmedi.
- `Read(//c/rms-phase0/library/**)` kuralıyla: okuma izin istenmeden yapıldı, skill yüklendi.
- Kural çalıştığı için C koşulunda library proje dışına alındı (PLAN §5.0 Sapma 3). Kural izinler eşit kalsın
  diye A, B ve C'nin hepsinde var.
- CLI'nın bildirdiği API karşılığı maliyet $0,12.

**İkinci deneme turu** (3 istek × 3 koşul = 9 çağrı; kapıya katılmadı; özet `results/pilot2_summary.json`)

| İstek | Hedef | A | B | C |
|---|---|---|---|---|
| q1 (tr) | citation-format | Skill aracı ✔ | Skill aracı ✔ | yüklenmedi ✘ (cevabı doğrudan verdi) |
| q2 (en) | pre-mortem | Skill aracı ✔ | Skill aracı ✔ | Read, library ✔ |
| q3 (tr) | inclusive-names | Skill aracı ✔ | Skill aracı ✔ | Read, library ✔ |

- Her çağrıda: A ve B'de 400/400 katalog skill'i listede, C'de 0; kişisel skill (`user: 0`), kişisel eklenti,
  MCP sunucusu ya da bilinmeyen skill yok. Hook çıktısı B ve C'nin hepsinde debug kaydında ayrıştırıldı
  (`Hook UserPromptSubmit ... success` ve öneri metni); A'da hook yok. İzin reddi yok.
- Bu üç istekte A zaten 3/3; kısaltılmış açıklamalara rağmen yerel liste yetti. Kapıda tavan etkisi riski var
  (ön kayıttaki A ≥ %70 bildirimi bunun için).
- 9 çağrının CLI'nın bildirdiği API karşılığı maliyeti $1,37 (model `claude-opus-5-5`).

**Kapı hazırlığı (çalıştırılmadı)**
- `experiments/phase0/gate_prompts.json`: 30 istek (15 Türkçe, 15 İngilizce), her biri farklı bir hedef skill,
  komut gerektirmiyor. Claude yazdı; kullanıcının 50 isteğinden ayrı.
- `check_prompts.py`: istek skill adını ya da açıklamasından herhangi bir 3 kelimelik diziyi içermiyor;
  hedefler katalogda ve deneme turlarıyla çakışmıyor. Sonuç: geçti.
- `analyse_gate.py`: ön kayıttaki istatistik (kesin McNemar, Holm, Newcombe yöntem 10 %97,5, +15 puan,
  üç sonuç, tavan bildirimi). `tests/test_analyse_gate.py`: 9 test geçti (pytest, sentetik veri).
- `run_calls.py` (genel çalıştırıcı, plan `perm`/`pilot2`/`gate`), `check_runs.py` (çağrı başı kontroller).
- `gate_manifest.json`: katalog adlarının ve kapı dosyalarının SHA-256 özetleri.

**Sonraki adım:** kullanıcıdan turdan sonraki `/usage` değeri alınacak. Kapı deneyi (90 çağrı), yanlış öneri
yoklaması ve dinamik bağlama denemesi için onay beklenecek.

## 2026-12-27 — Oturum 8: Anasayfa temizliği (yalnızca not) ve ölçek yoklaması

**Kullanım:** 11 çağrılık turdan (okuma izni ve ikinci deneme) sonra haftalık `/usage` %63 (önce %62).
Ölçek yoklamasından sonraki değer soruldu.

**Başka bir iş:** kullanıcının başka bir deposunda geçmiş temizliği yapıldı. Bu depoyla ilgisi yok; ayrıntı
burada tutulmuyor.

**Ölçek yoklaması** (keşif; kapıya katılmaz; PLAN §5.0'a çağrılardan önce yazıldı, `f458a84`)
- Katalog: SkillRet train havuzundan 3.000 skill (tohum 20261227; 400'lük katalog bunun alt kümesi). 548 skill'in
  frontmatter'ı temizlendi, 37'sinden `` !` `` satırları silindi.
- İstekler: `experiments/phase0/scale_prompts.json`, 8 istek (4 Türkçe, 4 İngilizce), 4'ü zor (katalogda
  TF-IDF benzerliği ≥ 0,70 olan bir eş var). `check_prompts.py`'den geçti.
- Yalnızca A (hook yok), 8 çağrı. Çalıştırıcı `run_scale.py`, özet `check_scale.py` (kapı dosyalarına dokunulmadı).

| İstek | Tür | Hedef | Sonuç |
|---|---|---|---|
| s1 (tr) | zor | feature-flags | skill yok, doğrudan cevap |
| s2 (tr) | zor | visual-regression-testing | skill yok, projede dosya aradı, genel cevap |
| s3 (tr) | normal | brand-archetype-selection | Skill aracı ✔ |
| s4 (tr) | normal | awareness-analyzer | Skill aracı ✔ |
| s5 (en) | zor | cold-email-sequence-generator | Skill aracı ✔ |
| s6 (en) | zor | stride-analysis-patterns | skill yok; boş projede kod aradı, analizi yazmadı |
| s7 (en) | normal | cucumber-gherkin | Skill aracı ✔ |
| s8 (en) | normal | pricing-strategy | Skill aracı ✔ |

- A: **5/8** (Wilson %95 GA %31–%86). Yanlış ya da benzer skill hiçbir çağrıda yüklenmedi.
- Liste: 3.014 skill kayıtlı (2.994 katalog + yerleşikler; 6 skill YAML hatasıyla yok sayıldı). Uyarı:
  `3014 skills, 720870 chars > 30000 budget`. Kaç açıklamanın kaldığı debug kaydında yok.
- İlk isteğin bağlamı ~40.800 token. Katalogsuz taban çizgisi (tanı (a), 14.414 token) çıkarılınca listenin
  payı **~26.000 token** (tahmin; 400 skill'de ~9.200). 3.014 adın kendisi 47.800 karakter; yani bu boyutta
  liste neredeyse yalnızca adlardan oluşuyor ve adlar bütçeye tabi değil gibi görünüyor (çıkarım).
- Bağlam penceresi 1.000.000, model `claude-opus-5-5`. Maliyet (CLI, API karşılığı) $2,78, çağrı başına $0,31–$0,42.

**200 bin token'lık pencerede bütçe** (belgeden hesap, çağrı yok)
- Belge: bütçe bağlam penceresinin %1'i; ayrıca 8.000 karakterlik bir "fallback" var (yalnızca sayfa özetinden,
  birebir doğrulanmadı). Karakter/token dönüşümü belgede yok.
- Gözlenen: 1M pencerede bütçe 30.000 karakter. %1 = 10.000 token olduğuna göre Claude Code ~3 karakter/token
  kullanıyor (çıkarım).
- 200K pencerede: %1 = 2.000 token ≈ **6.000 karakter**, yani bütçe 5 kat küçülür. 8.000 karakterlik değer bir
  alt sınırsa bütçe 8.000 karakter olur (3,75 kat küçülme). Hangisinin geçerli olduğu ölçülmedi.
- Etki: 400 skill'de açıklama başına ~15–20 karakter kalır; 3.000 skill'de açıklamalara pratikte yer kalmaz.
  Bizim deneylerimiz (1M pencere) yerel liste için cömert durum.

**Öneri:** kurala göre A ≤ 5 → kapı 3.000 skill'de planlanmalı (Sapma 4 olarak, onaydan sonra). Tahmini
API karşılığı maliyet 90 çağrı için: 3.000'de ~$24 (A ve B ~$0,35, C ~$0,11 çağrı başına), 400'de ~$14.

**Sonraki adım:** kullanıcıdan `/usage` değeri ve kapı boyutu kararı alınacak.

## 2026-12-27 — Oturum 9: Sapma 4 ve kapının birinci aşaması (yalnızca C)

**Kullanım:** ölçek yoklamasından sonra haftalık `/usage` %64 (önce %63). C turundan sonraki değer soruldu.

**Sapma 4** (`fcdc8e9`, çağrılardan önce): katalog 3.000 skill; B çıkarıldı; tek karşılaştırma C – A (McNemar,
bakış başına α = 0,025, Holm yok). n = 30'da anlamlılık için en az 7-0 uyumsuz çift (+23,3 puan) gerekir.
Yeni 30 istek: 15 normal (en yakın komşu kosinüsü < 0,30) ve 15 zor (≥ 0,50), dil dengeli, boş projede
yanıtlanabilir, kabul edilen ikizler önceden listelendi. `similarity.py` eklendi; `check_prompts.py` sınıfı,
ikizleri ve dengeyi de denetliyor (geçti); analiz testleri 10/10 geçti; manifest güncellendi. Ara durma kuralı:
C ≤ 18/30 ise dur.

**Aşama 1: C, 30 çağrı** (`results/gate_C_summary.json`)

| | Başarı | Kaçan |
|---|---|---|
| Normal (15) | 14 | g11 (thinking-bounded-rationality) |
| Zor (15) | 11 | g17 sql-optimization, g20 async-python-patterns, g21 mermaid-diagram-generator, g26 go-concurrency-patterns |
| Toplam | **25/30** | |

- Başarıların hepsi library'den `Read` ile; izin reddi yok. Zor hedeflerde 2 başarı kabul edilen ikizle geldi:
  g16 yalnızca `rest-api-design`'ı okudu; g24 hedefi ve iki ikizi birlikte okudu. Yanlış skill yüklenmedi.
- Kaçan 5 çağrının hepsi tek turda, hiçbir dosya okumadan doğrudan cevap verdi.
- g29'da model ayrıca yerleşik `claude-api` skill'ini çağırmayı denedi; çağrı izin nedeniyle reddedildi (başarıyı
  etkilemedi).
- Her çağrıda: C'de katalog skill'i listelenmedi. Görünen tek eşleşme `debug`: katalogda bu adda bir skill var ve
  aynı adlı yerleşik skill ile çakışıyor; sızıntı değil, hedef de değil. Kişisel skill, eklenti, MCP yok; hook
  çıktısı 30 çağrının hepsinde ayrıştırıldı.
- Ara durma kuralı: 25 > 18, **A'ya geçilebilir**. A turu (30 çağrı) için kullanıcı onayı bekleniyor.
- Maliyet (CLI, API karşılığı) **$3,89** (sınır $5), çağrı başına $0,05–$0,24.
- Uyarılar: öneriler elle doğru verildi ve hedef her zaman ilk sıradaydı (üst sınır); zor hedefler bilerek
  çoğaltıldı (toplam oran gerçek kullanımı temsil etmez); ölçülen şey yükleme, cevap kalitesi değil.

**Sonraki adım:** kullanıcıdan `/usage` değeri ve A turu (30 çağrı) için onay alınacak.

## 2026-12-27 — Oturum 10: kapının ikinci aşaması (A) ve ön kayıtlı karar

**Kullanım:** C turundan sonra haftalık `/usage` %66 (önce %64). A turundan sonraki değer soruldu.

**Başlamadan doğrulama:** manifestteki 9 dosyanın özeti, katalog adlarının özeti ve kurulu katalog eşleşti.
C turunun 30 çağrısı `claude-opus-5-5` ve Claude Code 2.1.358 ile yapılmıştı; A turu da aynı sürümle yapıldı.
İlk çağrıdan sonra: debug kaydında 3.000 proje skill'i yüklendi, listeye 3.014 skill gönderildi; `init` olayında
2.994 katalog skill'i (6'sı Sapma 4'te kaydedilen YAML hatası). Kişisel skill, eklenti, MCP yok.

**A, 30 çağrı** (`results/gate_A_summary.json`): 6 parti hâlinde çalıştırıldı; partiler `gate_prompts.json`'ın
değiştirilmemiş alt kümeleriydi. Teknik hata yok, tekrar çalıştırılan çağrı yok. Maliyet (CLI, API karşılığı)
$9,46 (sınır $13).

**Ön kayıtlı karar (bakış 1): DEVAM.**
- A 6/30 (%20), C 25/30 (%83,3). Uyumsuz çiftler 19-0. Fark +63,3 puan, %97,5 GA [+36,9; +77,7], p = 3,8 × 10⁻⁶.
- Normal: A 3/15, C 14/15. Zor: A 3/15, C 11/15.
- Uyumsuz çiftler (C başardı, A başaramadı): g01, g02, g03, g04, g05, g06, g08, g09, g12, g13, g15 (normal);
  g16, g19, g22, g24, g25, g27, g28, g29 (zor). A'nın başardığı ama C'nin kaçırdığı istek yok.
- İkisi de başaramadı: g11 (normal); g17, g20, g21, g26 (zor).
- A'da başarısız 24 çağrının 21'i tek turda doğrudan cevap verdi; 3'ü boş projede dosya aradı (g24, g28) ya da
  yerleşik `claude-api` skill'ini çağırmayı denedi ve izin reddi aldı (g29). A'da yanlış skill yüklenmedi.

**Keşif amaçlı (ön kayıtlı değil)** (`results/gate_exploratory_costs.json`)

| Çağrı başına | A | C |
|---|---|---|
| İlk isteğin bağlamı (token, ortalama) | 40.808 | 15.684 |
| Tüm isteklerin girdi token'ı (ortalama) | 55.778 | 34.657 |
| Önbelleğe yazılan token (ortalama) | 31.063 | 7.591 |
| Çıktı token'ı (ortalama) | 3.100 | 3.180 |
| Tur sayısı (ortalama) | 1,6 | 2,2 |
| Süre (s, ortanca) | 30,5 | 28,7 |
| Maliyet ($, toplam 30 çağrı) | 9,46 | 3,89 |

- İlk istekte ~25.000 token fark, 3.000 skill'lik listenin bağlamda tuttuğu yer. C'de skill'i okumak bir tur
  ekliyor ama süre benzer.
- Her çağrı yeni bir oturum; maliyet farkının çoğu önbelleğe yazmadan. Gerçek oturumda liste ilk turdan sonra
  önbellekten okunur, yani fark daha küçük olur. 20 turluk oturum hesabı Aşama 2'nin işi.

**Uyarılar:** öneriler elle doğru verildi ve hedef ilk sıradaydı (üst sınır); zor hedefler bilerek çoğaltıldı;
ölçülen şey yükleme, cevap kalitesi değil; tek model, tek sürüm, 1M bağlam penceresi.

**Sonraki adım:** kullanıcıdan `/usage` değeri alınacak. Kapı geçildi; sonraki aşamalar (gerçek yönlendiricinin
öneri doğruluğu, yanlış öneri yoklaması, oturum token hesabı) kullanıcıyla konuşulacak.

## 2026-12-28 — Oturum 11: Aşama 1 (MVP) başladı, dal `phase1-mvp`

**Kullanım:** A turundan sonra haftalık `/usage` %68 (önce %66). Bu oturumda `claude -p` çağrısı yok.

- PLAN'a sınırlama eklendi: hook'suz oran yoklamada 5/8, kapıda 6/30; olası nedenler tahmin olarak yazıldı.
- MVP: `src/route_my_skills/` (SKILL.md ayrıştırıcı, Türkçe uyumlu belirteçleyici, BM25F, disk indeksi,
  `rms index` / `rms route`), `pyproject.toml`, 31 pytest testi geçti. Yalnızca stdlib.
- 3.000 skill'lik test kataloğu 0,97 s'de indekslendi; ayrıştırıcı bozuk frontmatter'lı **6 skill'i bildirdi**,
  Claude Code'un yok saydığı 6 skill'in aynısı (5'i geçersiz `\'` kaçışı, 1'i kapanmamış tırnak).
- **SkillRet BM25 yeniden üretimi** (eval havuzu, kullanıcı onayıyla yalnızca bu iş için, yöntem başına bir kez,
  ayarsız; `experiments/phase1/results/skillret_eval_bm25.json`): makalenin ayarı (bm25s varsayılanları,
  `stopwords="en"`, belge = `ad | açıklama | SKILL.md`) ile 9 sayının 9'u da makaleyle birebir aynı çıktı
  (NDCG@10 51,69, Recall@10 59,41).
- Aynı veride bizim BM25F'imiz (ad ×3 + açıklama, gövde yok, varsayılan ayar): NDCG@10 **64,83**, Recall@10
  **71,95**, Recall@5 65,45. 4.392 istek 44 s'de (saf Python). Gövdeyi dışarıda bırakmanın etkisi bu sayıda
  karışık; gövde deneyi ayrıca yapılacak (PLAN §4.4). Bu sonuçla ayar yapılmayacak.

**Sonraki adım:** kullanıcının onayıyla 5. madde (e5-small int8 + RRF, train havuzunda karşılaştırma).

## 2026-12-28 — Oturum 12: hibrit karşılaştırması, kısa TR/EN seti, CI

**Kullanım:** bir önceki turdan sonra haftalık `/usage` %68. Bu oturumda da `claude -p` çağrısı yok.
Eval havuzuna dokunulmadı; bütün ölçümler train havuzunda.

**Kod notları**
- `BM25F` artık alan uzunluğu toplamlarını eklerken biriktiriyor; ortalama her sorguda yeniden hesaplanmıyor.
- Aynı adlı skill'ler artık belgedeki önceliğe göre çözülüyor (kurumsal > kişisel > proje; diğer klasörlerde önce
  verilen kazanır) ve gölgede kalanlar `rms index` çıktısında bildiriliyor. Kaynak:
  code.claude.com/docs/en/skills, "Resolve skills that share a name" (28.12.2026). İç içe proje skill'leri,
  eklenti ad alanları (`eklenti:skill`) ve `--add-dir` ön ekleri henüz modellenmedi.

**Üç yöntem, SkillRet train havuzu, 2.000 istek** (tohum 20261228; `results/compare_train_2000.json`)

| Yöntem | R@1 | R@3 | R@5 | MRR | gecikme p50 | p95 |
|---|---|---|---|---|---|---|
| BM25F | 31,17 | 43,55 | 48,16 | 63,14 | 13,7 ms | 22,9 ms |
| e5-small int8 | 17,87 | 25,29 | 29,10 | 38,23 | 12,4 ms | 17,6 ms |
| RRF hibrit | 28,33 | 39,03 | 44,06 | 58,34 | 26,5 ms | 39,2 ms |

Eşleştirilmiş farklar (%95 önyükleme aralığı, 10.000 yeniden örnekleme): hibrit − BM25F R@5 **−4,10
[−5,42; −2,77]**; e5 − BM25F R@5 −19,06 [−20,68; −17,42]. Yani hibrit BM25F'in **altında** ve aralık sıfırı
içermiyor.

**Kısa TR/EN seti** (`experiments/phase1/short_en_tr.json`, `results/compare_short_en_tr.json`)
- 100 istek, train havuzundan tek hedefli sorgulardan seçildi (tohum 20261229), 2.000'lik örnekle çakışmıyor.
  **Set sentetiktir:** kısa İngilizce hâlleri de Türkçe çevirileri de Claude yazdı; çeviri anadil konuşucusu
  işi değil. Her istek en çok 25 kelime ve hedefin adını içermiyor.

| | BM25F R@5 | e5 R@5 | hibrit R@5 | hibrit − BM25F R@5 (%95 GA) |
|---|---|---|---|---|
| İngilizce | 49 | 26 | 43 | −6,0 [−13,0; +1,0] |
| Türkçe | 18 | 5 | 20 | +2,0 [−5,0; +9,0] |

- **Karar (ön kurala göre): embedding eklenmiyor.** Hibrit İngilizcede BM25F'i geçmiyor (fark negatif),
  Türkçede de anlamlı biçimde geçmiyor (aralık sıfırı içeriyor). Çok dilli e5 Türkçe açığını kapatmadı.
- **Ayrı ve önemli bulgu:** katalog İngilizce olduğu için Türkçe istekler her üç yöntemde de çok daha kötü
  (R@5: 18 / 5 / 20, İngilizcede 49 / 26 / 43). Türkçe desteği için başka bir yol gerekiyor; bu, sonraki
  aşamanın konusu.
- Niceleme suçlu değil: int8 ile fp32, 2.200 skill'lik bir alt kümede neredeyse aynı (R@5 39,17'ye 39,58).

**Kapı isteklerinde gerçek yönlendirici** (`results/gate_prompts_retrieval.json`; yalnızca değerlendirme, ayar yok)

| Yöntem | EN hedef | TR hedef | Toplam hedef | EN hedef ya da ikiz | TR hedef ya da ikiz | Toplam hedef ya da ikiz |
|---|---|---|---|---|---|---|
| BM25F | 6/15 | 0/15 | **6/30** | 6/15 | 1/15 | **7/30** |
| e5 | 5/15 | 1/15 | 6/30 | 6/15 | 1/15 | 7/30 |
| hibrit | 6/15 | 1/15 | 7/30 | 7/15 | 2/15 | 9/30 |

"İkiz", kapıda önceden kabul edilen eşdeğer skill'dir. **Düzeltme:** bu tablonun ilk hâlinde EN ve TR sütunları
yalnızca hedefi, toplam sütunu ise hedef ya da ikizi sayıyordu; bu yüzden satırlar toplanmıyordu. Sonuç dosyası
değişmedi.

Kapıdaki 25/30'luk benimseme oranı elle doğru verilen önerilerle elde edilmişti. Gerçek yönlendirici (BM25F) bu
isteklerde hedefi 30'da 6 kez, hedef ya da kabul edilen ikizini 30'da 7 kez ilk 3'e koyabiliyor. **Darboğaz
benimseme değil, getirme.**

**CI ve paketleme:** `.github/workflows/tests.yml` testleri Linux ve Windows'ta, Python 3.10 ve 3.13 ile
çalıştırıyor ve `rms index` / `rms route` için küçük bir uçtan uca adım içeriyor. Embedding bağımlılıkları
`[embeddings]` ek grubunda; temel sürüm yalnızca stdlib.

**Sonraki adım:** PR gözden geçirilecek. Türkçe getirme açığı ve gövde indeksleme deneyi sonraki aşamanın konusu.

## 2026-12-28 — Oturum 13 (bulut, gece): PR 4 birleşti, getirme deneyleri

- PR 4 (`phase1-mvp`) Linux ve Windows CI'ı yeşilken `main`'e birleştirildi. Kapı tablosu düzeltildi: BM25F hedefi
  30'da 6, hedef ya da ikizini 30'da 7 kez ilk 3'e koyuyor. Windows'ta yönlendirilmiş çıktının eski kod sayfasında
  çökmesi de düzeltildi.
- Kurallar gerçek veri görülmeden sabitlendi (`experiments/phase2/fields.py` başlığı): ayar 1.000 ayrı train isteğinde;
  rapor Aşama 1'in 2.000 isteğinde ve kısa TR/EN setinde; R@5 farkının %95 aralığı en az bir rapor setinde sıfırın
  üstündeyse ve hiçbirinde altında değilse değişiklik kabul. Eval havuzuna dokunulmadı, `claude -p` çağrısı yok.
- Çeviri: `Helsinki-NLP/opus-tatoeba-en-tr` (Apache-2.0, revizyon `7178cf6`), CTranslate2 int8, 4 çekirdekte 10.123 skill
  4 dakika. Model makine çevirisi kalitesinde; bazı teknik terimler yanlış ("prompt" → "hızlı").

**Önceden planlanan deneyler, R@5 ve BM25F'e göre eşleştirilmiş fark (%95 GA)** (`results/fields_run.json`)

| Yöntem | train 2.000 | kısa EN | kısa TR | Karar |
|---|---|---|---|---|
| BM25F | 48,16 | 49 | 18 | |
| istekte her kelimeyi bir kez say | 49,28; +1,12 [0,36; 1,93] | 49; 0 | 19; +1 [0; 3] | eklenir |
| tam gövde alanı, ağırlık 0,1 | 65,43; **+17,27** [15,78; 18,79] | 72; **+23** [15; 31] | 32; **+14** [6; 22] | eklenir |
| Türkçe çeviri alanı, her istekte | 36,30; **−11,86** [−13,18; −10,53] | 41; −8 [−15; −2] | 30; +12 [5; 19] | eklenmez |
| gövde + bir kez say | 66,34; +18,18 [16,68; 19,68] | 72; +23 [15; 31] | 33; +15 [7; 23] | |

- Kod ve veri satırlarını silme kuralı ayar setinde hiçbir şey değiştirmedi (49,88'e 49,88), elendi.
- Gövde + bir kez say ile R@10 / R@20: train 70,70 / 74,35, kısa EN 79 / 84, kısa TR 40 / 42. Tek satırlık (80 karakter
  açıklama) 10 aday yaklaşık 246, 20 aday 492 token (karakter/4 tahmini); ikisi de 600'lük bütçeye sığıyor.
- **Yanlılık:** SkillRet istekleri gövdeden üretildi, kısa set de onlardan yazıldı. Gövdenin kazancı bu setlerde
  büyük olasılıkla şişkin.
- **Hız:** gövde alanı saf Python'da p95 351 ms. Terim ağırlıkları önceden hesaplanıp numpy ile toplanınca p95 0,4 ms;
  skorlar 2×10⁻⁷ göreli hatayla aynı. İstek işleme ve puanlama süresidir, süreç başlatma dahil değil.

**Sonuçları gördükten sonra tasarlanan ek deneme** (`results/followup_run.json`; kanıt değeri daha düşük)
- Türkçe alan yalnızca Türkçe görünen isteklerde arandı. Dil kuralı 100 Türkçe isteğin 100'ünü tanıdı, 2.100 İngilizce
  isteğin hiçbirini Türkçe sanmadı, yani İngilizce sonuçlar değişmedi.
- Kısa TR R@5: 33'ten 40'a, +7 [0; 14]. Önceden yazılan "aralık sıfırın üstünde" koşulu sağlanmadı: **eklenmedi**,
  daha büyük bir Türkçe setle yeniden denenmeli.

**Kapının 30 isteği, son ayarla bir kez** (`results/gate_final.json`; hedef / hedef ya da kabul edilen ikiz)

| Yöntem | EN ilk 3 | TR ilk 3 | Toplam ilk 3 | Toplam ilk 10 | Toplam ilk 20 |
|---|---|---|---|---|---|
| BM25F | 6 / 6 | 0 / 1 | 6 / 7 | 8 / 9 | 11 / 14 |
| gövde + bir kez say | 7 / 10 | 2 / 3 | 9 / 13 | 14 / 16 | 19 / 20 |

Kazanç var ama gerçek yönlendirici hâlâ isteklerin yarısından fazlasında doğru skill'i ilk 3'e koyamıyor. Kabul edilen
değişiklikler yalnızca deney kodunda; `src/` değişmedi.

**Sonraki adım (kullanıcı kararı):** gövde alanını, bir kez saymayı ve numpy ile hızlı aramayı yönlendiriciye eklemek.
Sonra daha büyük bir Türkçe setle Türkçe alanı ve ilk 10 adayla modelin doğru skill'i seçip seçmediğini ölçmek.

## 2026-12-28 — Oturum 14 (bulut): gövde araması yönlendiricide

- Kullanıcı onayıyla PR 5 birleşti; gövde alanı (ağırlık 0,1) ve istekte her kelimeyi bir kez sayma `src/`'ye girdi.
- İndeks artık tek bir SQLite dosyası (`index.db`, sürüm 2). Terim skorları indekslerken hesaplanıyor; istek anında
  yalnızca istekteki kelimelerin satırları okunuyor. **numpy gerekmedi**, çekirdek yalnızca stdlib. Eski indeks açılırsa
  `rms index`'i yeniden çalıştırma uyarısı çıkıyor.
- **Doğrulama** (`experiments/phase3/results/check_router.json`; ayar yok): diske yazılıp açılan gerçek indeks, deneyin
  sayılarını birebir verdi (train R@5 66,34; kısa EN 72; kısa TR 33) ve kapının 30 isteğinde hedef sırası 30/30 aynı.
- **Hız** (bulut, Linux, 10.123 skill): yönlendirme p50 4,7 ms, p95 7,0 ms. İndeksleme 15,6 s, dosya 40 MB.
  3.000 skill'lik gerçek SKILL.md klasöründe `rms route` komutunun tamamı (Python'un açılışı dahil, 30 çağrı) p50 41 ms,
  p95 42 ms. Hook bu yolla servis olmadan çalışabilir; karar için Windows'ta ölçülmeli.
- Eski `bm25f.py` JSON kayıt biçimi kaldırıldı. Deneylerin alan ayarı ve skor formülü değişmedi.

**Sonraki adım:** daha büyük bir Türkçe setle "yalnızca Türkçe isteklerde çeviri alanı" denemesi; ayrıca modele 10 aday
verildiğinde doğru skill'i seçip seçmediğinin ölçümü (`claude -p` gerektirir, kullanıcı onayıyla).

## 2026-12-28 — Oturum 15 (Windows): hook öncesi süre ölçümü, sınır aşıldı

- Dal `phase3-hook`. Kullanıcı koşulu: `rms route` Windows'ta p95 < 150 ms ise servis yazılmadan hook'a geçilir, değilse
  durulur. **Sonuç: p95 309–357 ms, sınır aşıldı.** Hook yazılmadı; seçenek kararı kullanıcıda.
- Ölçüm (`experiments/phase3/measure_cli.py`, `results/route_windows.json`; Windows 11, 3.000 skill, 100'er çalıştırma,
  süreç başlatma dahil; ikinci tur, ilk turda p95 289–328 ms):

| Python | `rms route` p50 / p95 | boş açılış p50 / p95 |
|---|---|---|
| Microsoft Store 3.10 | 292 / 309 ms | 130 / 144 ms |
| venv 3.10 (`python -m`) | 323 / 339 ms | 170 / 179 ms |
| venv 3.10 (`rms.exe`) | 341 / 357 ms | |

- **Neden:** indeksi açma ve arama süreç içinde yalnızca p50 6,6, p95 10,2 ms. Gerisi Python'un açılışı ve modül yükleme
  (`dataclasses`, `argparse`, `pathlib`, `json`).
- **Tek seferlik yoklama** (50'şer çalıştırma, tek istek, prototip kod, depoda değil; p50 / p95):

| Yol | Süre |
|---|---|
| Store 3.10, en az import, `-I -S` | 154 / 171 ms |
| python.org 3.13, bugünkü `rms route` | 137 / 164 ms |
| python.org 3.13, en az import, `-S` | 75 / 88 ms |
| Node 22, `node:sqlite` ile doğrudan arama | 101 / 113 ms |

  3.13 kurulumu bu bilgisayarda bozuk (`python.exe` ile `Lib` ayrı klasörlerde); yalnızca `PYTHONHOME` verilerek ölçüldü.
- `rms index` varsayılan klasörlerde 0 skill buldu: `~/.claude/skills` altındakiler `synced/<kimlik>/<ad>` biçiminde iç içe,
  yönlendirici yalnızca bir düzey tarıyor.

**Sonraki adım (kullanıcı kararı):** hangi yolla hızlandırılacağı seçilecek; sonra hook, eşik, günlük ve kurulum.

## 2026-12-28 — Oturum 15, devam: hook'un ilk sürümü

- Kullanıcı kararı: hafif hook, Store Python'uyla; süre sınırı p95 200 ms (gerekçe PLAN §4.7). `claude -p` çağrısı yok.
- **Hook** (`hook.py`, başlatıcı `_hook_entry.py`, arama `search.py`): en fazla 5 aday, ad + kısa açıklama + yol. Hata,
  eksik ya da eski indeks ve 2 s aşımında boş çıktı ve çıkış kodu 0. "/" ile başlayan, boş ve `<task-notification>` ile
  başlayan mesajlarda sessiz. Girdi ve çıktı biçimi resmî belgeden doğrulandı.
- **Süre** (`results/hook_windows.json`, `hook_windows_long.json`; kurulan komutun kendisi, 3.000 skill'lik library'den
  2.994'ü indekslendi, 6'sının frontmatter'ı bozuk; 200'er çalıştırma):

| | p50 | p95 | en çok |
|---|---|---|---|
| kısa istekler (EN/TR) | 154,7 ms | **163,1 ms** | 174,7 ms |
| 13.446 karakterlik yapıştırma | 168,7 ms | 178,8 ms | 187,4 ms |
| Python'un boş açılışı (`-I -S`) | 91,7 ms | 98,1 ms | 102,0 ms |

  Uzun mesajda ilk hâli 200 ms'yi aşıyordu (261 ms, sonra p95 206 ms). İki değişiklikle düştü: 2.000 karakterden uzun
  mesajın yalnızca başı ve sonu aranıyor; bütün aramalar tek okuma kilidiyle yapılıyor. Günlük açıkken p95 168 ms
  (bu iki değişiklikten önce ölçüldü).
- **Token:** öneri metni p50 1.179, p95 1.258 karakter; yaklaşık 295 ve 315 token (karakter/4 tahmini, tokenizer yok).
- **Eşik: güvenilir bir eşik çıkmadı, eklenmedi** (`threshold.py`, `results/threshold.json`). Seçim yalnızca 1.000 train
  ayar isteğinde; kapı istekleri ve eval havuzu okunmadı. Önceden yazılan ölçüt: her rapor setinde doğru önerilerin
  en az %90'ı kalsın, "skill gerekmiyor" mesajlarının en az %50'si sussun. Ayarda seçilen sinyal `share` oldu.

| Sinyal (10.123 skill) | train kalan | kısa EN kalan | kısa TR kalan | EN susan | TR susan |
|---|---|---|---|---|---|
| en iyi skor | %94,4 | %40,3 | %15,2 | %100 | %100 |
| `share` (seçilen) | %95,8 | %100 | %0 | %0 | %86,7 |
| kelime başına skor | %95,8 | %100 | %84,8 | %0 | %40,0 |
| 1. ile 5. skorun oranı | %94,5 | %95,8 | %87,9 | %36,7 | %46,7 |

  Skor daha çok mesajın uzunluğunu ve dilini ölçüyor, skill gerekip gerekmediğini değil. 60 "skill gerekmiyor" mesajını Claude yazdı
  (sentetik). TR'de 30 mesajın 10'u eşik olmadan da sessiz. Örnek hata: "devam et" mesajına, içinde "et" geçen Fransızca
  skill'ler öneriliyor.
- **Kurulum:** `rms install` / `uninstall` (`--project` ya da `--user`, `--log` isteğe bağlı). Dosya önce yedekleniyor,
  diğer ayarlar korunuyor, bozuk JSON'a dokunulmuyor, Store Python'unda yalnızca uyarı. `C:\rms-phase0` altındaki geçici projede denendi;
  kaldırınca ayar dosyası ilk hâline döndü. `~/.claude` ayarlarına dokunulmadı.
- `rms index` 0 skill bulursa taranan klasörlerle birlikte uyarıyor. claude.ai'den eşitlenen skill'ler de taranıyor
  (bu bilgisayarda 15). Arama kodu ayrı modüle taşındı; `check_router.py` kalite sayılarını birebir verdi.
- **Denenmedi:** hook gerçek bir Claude Code oturumunda çalıştırılmadı; belgelenen girdiyle dışarıdan çalıştırıldı.

**Sonraki adım (kullanıcı kararı):** hook'u gerçek bir oturumda denemek; Türkçe getirmeyi ve "skill gerekmiyor"
ayrımını iyileştirmek (ör. takip mesajları için §3.5 kuralı).

## 2026-12-28 — Oturum 15, devam: gerçek oturum denemesinin hazırlığı

- **Susma kuralı:** bütün sözcükleri sabit TR+EN onay/devam listesinde olan mesajlarda hook boş dönüyor ("devam et",
  "OK, go ahead"). Uzunluğa bakılmıyor; "pdf oluştur" ve "ok pdf" öneri alıyor. Bu mesajlar günlüğe boş öneriyle
  yazılıyor, böylece "hook çalışmadı" ile "hook sustu" ayırt edilebiliyor.
- Hook `C:\rms-phase0\proj_hook` projesine `--log` ile kuruldu, library için `Read` izni aynı ayar dosyasında.
  Beş deneme mesajı ve beklenenler PLAN §4.8'de. Kurulan komutla dışarıdan denendi: ilk dördü öneri aldı, "devam et" boş döndü.
- Bu bir çalışma denemesi, isabet ölçümü değil. `claude -p` çağrısı yapılmadı.

**Sonraki adım:** kullanıcı denemeyi elle yapacak; sonra hook günlüğü ve oturum kaydı okunup raporlanacak.

## 2026-12-28 — Oturum 15, devam: gerçek oturum denemesinin sonucu

- Hook gerçek oturumda çalıştı: 6 gönderimin 6'sı günlükte, 5 öneri modele ulaştı, "devam et" boş döndü, hata yok.
- Model **hiçbir skill yüklemedi** (0 `Read`, 0 araç çağrısı), doğru önerilen iki istekte de. Yanlış önerileri de izlemedi.
  Çalışma denemesidir, oran çıkarılmaz. Ayrıntı ve olası nedenler PLAN §4.8'de.

**Sonraki adım (kullanıcı kararı):** öneri metninin kapıdaki yalın hâli ile bugünkü çekingen hâlini, aynı isteklerde ve
gerçek yönlendirici önerileriyle karşılaştırmak (`claude -p` gerektirir, çağrı sayısı ayrıca onaylanır).

## 2026-12-28 — Oturum 15, devam: öneri metni karşılaştırması

- Ön kayıt PLAN §4.9'da, çağrılardan önce commit'lendi (`febdff7`). 12 yeni istek × 2 metin, Opus 5.6, **24 `claude -p` çağrısı,
  1,59 dolar** (sınır 24 çağrı, 4 dolar).
- **Sonuç: belirsiz.** Doğru skill iki metinde de 8/8 açıldı, yanlış skill iki metinde de 0/12. Tavan etkisi: bu set metinleri ayırt
  edemiyor. Bugünkü çekingen metin kalıyor.
- Sapma 1: betik ilk çağrıda library dışındaki aramaların reddini hata sayıp durdu; koşul library okumasına daraltıldı.
- Library okuma izni ve önerinin tam bir kez ulaşması 24 çağrıda da doğrulandı (skill'ler 16 çağrıda okundu).

**Sonraki adım (kullanıcı kararı):** metinle uğraşmayı bırakıp getirmeye dönmek (Türkçe istekler ve hedefin ilk 5'e girmesi) öneriliyor.

## 2026-12-28 — Oturum 16 (bulut): PR 7 incelemesi ve düzeltmeler

- PR 7 açıldı, kod incelendi. Kullanıcı onayıyla beş düzeltme yapıldı; `claude -p` çağrısı yok.
- **Mesaj engelleme:** `_hook_entry.py` yoksa (depo taşınmış, başka dal açık, paket silinmiş) Python 2 koduyla çıkıyordu; bu kod
  mesajı engeller. Girdi artık dosyayı önce denetleyen bir `python -c` satırı. Eski girdiler `rms install` ile yenilenir.
- `rms index` göreli klasörü artık tam yola çeviriyor; önceden model başka projeden `SKILL.md` dosyasını bulamazdı.
- Ayar yedekleri indeksin yanındaki `settings-backups` klasörüne gidiyor; ayar dosyasının izinleri korunuyor.
- README: 8/8 sonucunun başarı oranı olmadığı ve az sayıda skill'de hook'un gerekmediği yazıldı.
- **Ölçülecek:** yeni başlatma satırıyla Windows süresi. README ve PLAN'daki 163 / 179 ms eski başlatmayla ölçüldü.

**Sonraki adım:** Windows'ta hook'u yeniden kurup `measure_hook.py` ile süreyi ölçmek; sonra birleştirme (kullanıcı onayıyla).

## 2026-12-28 — Oturum 17 (Windows): yeni başlatma satırıyla süre

- Library indeksi yeniden oluşturuldu (2.994 skill; 6'sının frontmatter'ı bozuk), hook `C:\rms-phase0\proj_hook` projesine yeni
  başlatma satırıyla, `--log` olmadan yeniden kuruldu.
- **Süre** (`measure_hook.py`, 200'er çalıştırma, aynı bilgisayar ve Store Python'u; istekler önceki ölçümle aynı, uzun yapıştırma
  README'nin o günkü 13.446 karakterlik hâli, commit `1f445fe`):

| | p50 | p95 | en çok | önceki p95 |
|---|---|---|---|---|
| kısa istekler | 140,9 ms | **154,9 ms** | 191,6 ms | 163,1 ms |
| uzun yapıştırma | 159,3 ms | 175,5 ms | 187,0 ms | 178,8 ms |
| Python'un boş açılışı (kısa istek turu) | 86,6 ms | 96,7 ms | 101,3 ms | 98,1 ms |

- 200 ms sınırının altında; yeni başlatma satırı ölçülebilir bir yavaşlama getirmedi. Fark bir hızlanma kanıtı sayılmaz: iki ölçüm
  ayrı zamanlarda yapıldı ve boş açılış da bu turda biraz daha hızlıydı.
- README'deki yeniden ölçüm notu silindi. `claude -p` çağrısı yok.

**Sonraki adım:** PR 7'nin birleştirilmesi (kullanıcı onayıyla).

## 2026-12-28 — Oturum 18 (Windows): İngilizce anahtar kelime denemesi

- PR 7 `main`'e birleşmişti. `search_skills` aracı yazılmadan önceki deneme (Adım 1); plan ve kural PLAN §4.10'da, çağrılardan önce
  commit'lendi (`f5e1d7a`). Eski sayılar çağrılardan önce birebir doğrulandı.
- 100 Türkçe istek için Opus 5.6'ya yalnızca Türkçe metin verildi, İngilizce anahtar kelime yazdırıldı. **4 `claude -p` çağrısı,
  0,20 dolar** (sınır 4 çağrı, 0,50 dolar); 100 satırın 100'ü geçerli.
- **Sonuç:** doğru skill ilk 5'te 33'ten **74**'e (+41 puan, %95 aralık [31; 51]; 42 kazanç, 1 kayıp), ilk 10'da 40'tan 85'e
  (+45 [35; 56]; 47 kazanç, 2 kayıp). İngilizce metin 72 / 79 veriyor. **Karar: devam.**
- Sınırlar: sentetik set, Türkçe metinler Claude'un çevirisi, istekler toplu verildi. Aracın gerçekten çağrılıp çağrılmayacağı
  ölçülmedi. Arama ayarları ve `src/` değişmedi, kapının 30 isteği kullanılmadı.

**Sonraki adım (kullanıcı kararı):** `search_skills` aracının tasarımı ve Claude'un onu kendiliğinden çağırıp çağırmadığını ölçen
küçük bir deneme.

## 2026-12-28 — Oturum 19 (Windows): search_skills aracının ilk sürümü

- `phase4-search-skills` dalı. Yeni: `src/route_my_skills/mcp_server.py` (stdio MCP sunucusu, tek araç `search_skills`),
  `_mcp_entry.py`, `rms mcp` komutu, `rms install --search` seçeneği ve hook'un Türkçe mesajlara eklediği tek cümlelik
  hatırlatma. `looks_turkish` kuralı değişmeden `src/route_my_skills/text.py` içine taşındı; `experiments/phase2/followup.py`
  artık oradan alıyor ve eski türetmeyi bir `assert` ile doğruluyor. Kararlar PLAN §4.11'de.
- **Ölçüm** (Store Python'u, 3.000 skill, 200'er çalıştırma): seçenek açıkken hook p95 **172 ms** (sınır 200 ms; aynı koşuda
  Python'un boş açılışı 105 ms, önceki koşuda 97 ms idi). Sunucunun açılışı p95 103 ms, açık sunucuda arama p95 **2,8 ms**,
  araç tanımı 807 karakter.
- **Testler:** 114 test geçti, 1'i atlandı (yalnızca POSIX izinleri). `tests/test_mcp.py` eklendi (9 test: gerçek alt süreçle protokol akışı, sürüm
  anlaşması, bozuk girdi, bilinmeyen araç, Türkçe sorgu, eksik ve bozuk indeks, sunucu açıkken indeksin yenilenmesi, uzun
  sorgu). Hook ve kurulum testlerine 7 test eklendi.
- `~/.claude.json` dosyasına dokunulmadı, `claude mcp add` komutu yalnızca ekrana yazılıyor. `claude -p` çağrısı yok.
  `main`'e birleştirme ve PR yok.

## 2026-12-28 — Oturum 20 (bulut): PR 8 incelemesi ve düzeltmeler

- `claude mcp add` komutu artık hangi klasörde çalıştırılacağını söylüyor; `--user` kurulumunda kapsam `user`.
- Bozuk UTF-8, yarım surrogate ya da çok derin JSON içeren bir satır sunucuyu kapatıyordu; artık hata cevabı dönüyor.
- `one_line` tek yerde (`text.py`). PLAN.md'de silinen "5. Yol haritası" başlığı geri kondu. `claude -p` çağrısı yok.
- Windows süreleri bu düzeltmelerden önce ölçüldü; yeniden ölçülmedi.

**Sonraki adım (kullanıcı kararı):** Claude'un aracı kendiliğinden çağırıp çağırmadığını ve ek token maliyetini ölçen
küçük bir canlı deneme.

## 2026-12-28 — Oturum 20 (Windows): search_skills canlı denemesi

- Plan ve karar kuralı PLAN §4.12'de, 16 istekle birlikte çağrılardan önce commit'lendi (`43a5db6`). İki sapma, ikisi de
  ölçüm betiğinde ve çağrılar sürerken kaydedildi (bak §4.12).
- **24 `claude -p` çağrısı, 2,35 dolar** (sınır 24 çağrı, 4 dolar). Model `claude-opus-5-6`, ayrı proje, izinler yalnızca
  library için `Read` ve `mcp__rms__search_skills`. Sunucu her çağrıda bağlandı, hook her çağrıda tam bir kez ulaştı.
- **Sonuç:** A'da (hedef hook'un ilk 5'inde değil) araç 8 isteğin **6'sında** çağrıldı; doğru skill ya da kabul edilen
  ikizi araçlı kolda **7**, araçsız kolda **2** istekte açıldı. B'de dördü de doğru açıldı, araç gerekmedi. C'de hiç araç
  çağrısı ve hiç skill açılması yok. **Karar: devam.**
- Araç çağrılmayan iki A isteğinde listede zaten bir ikiz vardı. Tek başarısızlık a7: `tailwind-conventions` arama
  sonucunda da çıkmadı, model `tailwind-4`'ü açtı.
- **Maliyet:** araçlı kol A'da yaklaşık %33 daha fazla girdi token'ı (istek başına ~12.500); çıktı token'ı aynı.
- Ham çıktılar depo dışında (`C:\rms-phase0\live-out`); özet `experiments/phase3/results/live.json`. `src/` değişmedi.

**Sonraki adım (kullanıcı kararı):** aracı belgelemek ve varsayılan olarak açmanın koşullarını tartışmak; a7 gibi
durumlar için aynı ailedeki skill'leri ayırt eden bir iyileştirme.

## 2026-12-28 — Oturum 21 (Windows): cevap kalitesi denemesi

- Yönlendirici `dc3b359` commit'inde sabitlendi (`C:/rms-phase0/rms-pin` worktree'si, kendi indeksi: 2.994 skill). Plan,
  26 istek, amaç ölçütleri ve betik çağrılardan önce commit'lendi ve push'landı (PLAN §4.13). Üç sapma ve 5 saatlik
  pencere duraklaması §4.13'te.
- **106 çağrı, 8,54 dolar** (sınır 10): 2 ölçüt + 52 cevap + 52 kör puanlama. Bozuk JSON ya da tekrar edilen cevap yok.
  Router kolunda hook her çağrıda tam bir kez ulaştı, MCP her seferinde bağlandı; none kolunda hook, MCP ve skill yok.
- **Sonuç: belirsiz.** S'nin 20 çiftinde router 8, none 7, eşit 5; işaret testi p = 1,0. **N'de zarar işareti var**
  (none 4, router 1): yönlendirici kolu gereksiz ekler yapıyor.
- Betimleyici: hedef skill router kolunda 20 istekten 12'sinde açıldı; skill açılan çiftlerde sonuç 6-6-3, yani skill'in
  açılması kazanmaya dönüşmedi. Ölçüt geçme 4,81'e karşı 4,77 (tavan etkisi). Girdi token'ı %76 fazla.
- Ham çıktılar depo dışında (`C:\rms-phase0\quality-out`); özet `experiments/phase4/results/quality.json`. `src/`
  değişmedi, README'ye dokunulmadı.

**Sonraki adım (kullanıcı kararı):** Bu sonuçla aracın ve hook'un varsayılan davranışını gözden geçirmek; N'deki zarar
işareti için önerinin "gerekmiyorsa yok say" tarafını güçlendirmeyi ya da eşiği yeniden denemeyi tartışmak.

## 2026-12-28 — Oturum 22 (bulut): benzer skill'ler arasından seçim

- `experiments/phase5/siblings.py`: kural doğrulamadan önce commit'lendi (`ef4c2a8`). Ayrıntı PLAN §4.14'te.
- **Kabul edildi:** yeni BM25F ağırlıkları (gövde 0,2, b 1,0, k1 0,8). Ayrılmış isteklerde kalabalık hedefler R@5 88,8 → 92,3,
  8 kelimeye kısaltılmış hâlinde 40,5 → 49,6. Kapının 30 isteğinde ilk 5 değişmedi (15), ilk 3 13'ten 10'a düştü.
- **Elendi:** ikizleri tek satırda toplama, yerel IDF, hafif ek atma. a7 (Tailwind) hâlâ bulunamıyor.
- **Bulgu:** SkillRet'in çok hedefli isteklerinde ilgisiz etiketler var; arama tek hedefli isteklerle ölçülmeli.
- Aşama 1 ve 2 betiklerinde k1 1,2'ye sabitlendi, böylece eski sayılar yeniden üretilebilir. Aşama 3 betikleri gönderilen
  ağırlıkları kullanır; eski sonuçları kendi commit'lerinde üretilir. PLAN'daki "5. Yol haritası" başlığı geri kondu.
- §4.13'ün 20 S isteğinde (kural önce commit'lendi, `7dc6036`) hedef ilk 5'te 11 → 11, ilk 3'te 7 → 9: birleştirme öneriliyor.
- 152 test geçti. `claude -p` çağrısı yok.

**Sonraki adım:** birleştirme (kullanıcı onayıyla), ardından Windows'ta `git pull`, `rms index` ve hook süresi ölçümü.

## 2026-12-29 — Oturum 23 (bulut, gece): hook ne zaman susmalı, ikinci deneme

- Kural ve betik ölçümden önce commit'lendi (`d4409e5`, PLAN §4.15). Dört yeni sinyal, eski dört sinyal ve hepsini birleştiren
  bir model denendi. Ayar yalnızca 1.000 train ayar isteğinde; kapı istekleri ve eval havuzu okunmadı. `claude -p` çağrısı yok.
- **Sonuç: ölçüt geçilmedi, `src/` değişmedi.** Seçilen `lead` doğru önerilerin en az %93,9'unu tuttu ama "skill gerekmiyor"
  mesajlarının EN'de %13–17'sini, TR'de %43–47'sini susturdu (kural %50). §4.13'ün skill gerekmeyen 6 isteğinin hiçbirini susturmadı.
- İki denemede de kelime eşleşmesinin skorları "skill gerekiyor mu" sorusunu yanıtlamadı. Aynı 60 sentetik mesajla üçüncü bir
  deneme yapılmamalı.
- **Not:** ölçüm PR 11'den önceki arama ağırlıklarıyla yapıldı (`c10c033`); yeni ağırlıklarla yeniden ölçülmedi.

**Sonraki adım (kullanıcı kararı):** gerçek mesaj toplamak (`rms install --log`, günlük yalnızca kullanıcının bilgisayarında
kalır) ve en iyi skor eşiğini yeni, önceden yazılmış bir kuralla onlarda sınamak.

## 2026-12-30 — Oturum 24 (bulut, gece): normal kurulumla karşılaştırma planı

- PLAN §4.16 yazıldı: yönlendirici ile aynı ~3.000 skill'in normal kurulumu, 30 yeni istek, ana ölçüt doğru skill'in açılması.
  Yalnızca plan; `claude -p` çağrısı yok, `src/` ve deney betikleri değişmedi.
- Tahmin eski çağrıların kayıtlı maliyetlerinden: cevaplar 14–17 dolar, kör puanlamayla 17–20 dolar, sınır 21 dolar.
  Native kolunun Opus 5.6'daki maliyeti ve başarısı ölçülmedi.

**Sonraki adım (kullanıcı kararı):** denemenin bu boyutta yapılıp yapılmayacağı. Onaylanırsa önce kota harcamayan hazırlık.

## 2026-12-30 — Oturum 25 (bulut): karşılaştırma denemesinin hazırlığı

- Kullanıcı denemeyi onayladı. 30 istek, kabul edilen ikizler, `experiments/phase7/native.py` ve testleri yazıldı; ön kayıt PLAN
  §4.16'da. `claude -p` çağrısı yok, `src/` değişmedi. Yönlendiricinin bu isteklerde ne bulduğuna bakılmadı.
- Kabul edilen ikizlerde benzerlik eşiği kapıdaki 0,50'den 0,25'e indi (gerekçe §4.16'da). Betik, kullanım penceresinin aynı
  çağrıyı birden çok kez kesmesine dayanıklı; `quality.py` bunu iki seferden sonra "başarısız" sayıyordu.

**Sonraki adım:** birleştirme, Windows'ta çağrısız kurulum, `/usage` değeri; sonra ilk 2 çağrı.

## 2026-12-31 — Oturum 26 (bulut, gece): 20 turluk oturumda token hesabı

- §4.5'in hesap kısmı yapıldı (PLAN §4.17, `experiments/phase8/`). Kural ve betik hesaptan önce commit'lendi (`3bbf8dd`); sonra
  yalnızca katalog dosyasını okuma hatası düzeltildi. Kayıtlı ölçümler ve güncel fiyatlar kullanıldı; `claude -p` çağrısı yok.
- **Sonuç (hesap, ölçülmüş oturum değil):** 1M pencerede hook, bağlamda 49–161 skill'den sonra normal listeden az yer tutuyor;
  önbellekli fiyatta sınır 52–1.125. 200k pencerede sınırlar 332–870 ve 368–1.497. Daha küçük kataloglarda kazanç yok.
- **Bulgu:** §4.13'ün tek turluk çiftlerinde `--search` kurulu hook 679–783 token ekledi; "öneri başına yaklaşık 300" yalnızca
  hook metninin tahmini. Ne kadarının her turda tekrarlandığı ölçülmedi.
- `src/`, README ve §4.16 değişmedi.

**Sonraki adım (kullanıcı kararı):** birleştirme. Sonra, ayrı onayla, tur başına eklenen token'ı iki turlu kısa bir oturumda ölçmek.

## 2027-01-01 — Oturum 27 (bulut, gece): paketleme denetimi

- `tools/check_package.py` yazıldı (PLAN §4.18): paketi derler, boş bir ortama başka paket olmadan kurar ve README adımlarını dener.
  Kural ve betik sonuçtan önce commit'lendi (`158554e`).
- **Sonuç:** Linux'ta Python 3.11, 3.12 ve 3.13'te hepsi geçti. Bilerek bozulan iki pakette betik hata verdi. CI'ya adım olarak eklendi.
- `src/` ve README değişmedi; hiçbir yere yayın yapılmadı, `claude -p` çağrısı yok.
- Denenmeyenler: macOS, PyPI'den kurulum, Claude Code'un içinden çalışan hook.

**Sonraki adım (kullanıcı kararı):** PyPI yayını ayrı onay ister. macOS'u CI'ya eklemek sıradaki küçük iş olabilir.

## 2027-01-01 — Oturum 28 (Windows): normal kurulumla karşılaştırma denemesi

- §4.16'nın 60 çağrısı 30 Aralık - 1 Ocak arasında küçük partilerle yapıldı (16,02 $, sınır 21). Üç sapma çağrılar sürerken, ilgili
  partiden önce plana yazıldı; istekler, ana ölçüt ve karar kuralı değişmedi.
- **Sonuç: yönlendirici daha iyi.** Doğru skill 30 istekte router 21, native 9 kez açıldı; ayrışan 12 çiftin hepsi router'dan
  yana, p = 0,0005. İlk isteğin bağlamı 16.426'ya karşı 41.033 token.
- Sınırlar: istekler açıklamalardan yazıldı, tek model, ~3.000 skill. Kör puanlama yapılmadı.

**Sonraki adım (kullanıcı kararı):** sonucu README'ye eklemek; router'ın açtıramadığı 9 isteğin nedenini çağrısız incelemek.

## 2027-01-01 — Oturum 29 (bulut): kaçan 9 isteğin incelemesi

- Öneriler çağrısız yeniden hesaplandı (PLAN §4.16'nın sonu, `experiments/phase7/misses.py`). `src/` değişmedi.
- **Sonuç:** 9 kaçan isteğin 6'sında doğru skill ilk 5'e giremedi (3'ü 6-12. sırada, 3'ü çok altta); 3'ünde önerildi ama Claude
  açmadı. Önerildiğinde 21'de 18 açıldı, yani darboğaz arama.
- Bilinmeyen: önerilen 3 skill'in neden açılmadığı; cevap metinleri depoda değil.

**Sonraki adım (kullanıcı kararı):** arama notunu İngilizce mesajlarda da göstermeyi yeni isteklerle sınamak.

## 2027-01-01 — Oturum 30 (bulut): İngilizce arama notu denemesinin planı

- PR 19 kullanıcının onayıyla birleştirildi. PLAN §4.19 yazıldı: 28 yeni İngilizce istek, en çok 48 çağrı, yaklaşık 7,3 dolar, sınır 9.
  İki erken durma kuralı var. Çağrı yok, `src/` değişmedi.

**Sonraki adım (kullanıcı kararı):** denemenin başlatılması. Onaylanırsa önce istekler ve betik (çağrısız), sonra küçük partiler.

## 2027-01-01 — Oturum 31 (bulut ve Windows): İngilizce arama notu denemesi

- PLAN §4.19 uygulandı: 48 çağrı, 6,73 dolar (sınır 9). `src/` değişmedi.
- **Sonuç: belirsiz, hook aynı kalıyor.** Doğru skill iki kolda da 20'de 10 açıldı (1-1, p = 1,0); arama 10'a karşı 11. Gereksiz arama 0/8.
- Claude arama yaptığında doğru skill neredeyse hep bulundu (21 aramanın 19'u). Kalan kayıpların çoğunda hiç aramadı.

**Sonraki adım (kullanıcı kararı):** §4.16'nın sonucunu README'ye eklemek. Bu 50 istek artık görüldü, ayar için kullanılmaz.

## 2027-01-01 — Oturum 32 (bulut): search_skills varsayılan açık

- Kullanıcının kararıyla `rms install` artık `search_skills` aracını da ekliyor (PLAN §4.20); `--no-search` kapatır, `--search` geçerli.
- Kurulum `claude mcp add` komutunu kendisi çalıştırıyor; olmazsa yalnızca hook kurulur ve komut yazdırılır. `rms uninstall` ikisini de kaldırır.
- Linux'ta gerçek Claude Code 2.1.358 ile boş bir ev klasöründe denendi. Ücretli çağrı yok.
- Kullanıcının Windows bilgisayarında da denendi, bütün adımlar geçti. Bulgu: aynı git deposundaki projeler aracı paylaşıyor; çıktı ve README
  artık bunu söylüyor.

**Sonraki adım (kullanıcı kararı):** PR'ın birleştirilmesi.

## 2027-01-02 — Oturum 33 (bulut, gece): macOS denetimi

- CI'ya `macos-latest` eklendi (PLAN §4.21, kural ilk koşudan önce yazıldı). Python 3.10 ve 3.13 ile 194 test ve paket denetimi ilk
  koşuda geçti. `src/` ve README değişmedi; `claude -p` çağrısı yok.
- Denenmeyenler: Intel Mac, Claude Code'un içinden çalışan hook ve macOS'ta hook süresi.

**Sonraki adım:** yayın hazırlığı (paket bilgileri, sürüm notu taslağı); PyPI'ye yayın ayrı onay ister.
