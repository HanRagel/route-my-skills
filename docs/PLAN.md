# route-my-skills: Tasarım ve Yol Haritası

Durum: **taslak, onay bekliyor** (2026-12-27). Araştırma notları için `docs/RESEARCH.md`.

## 1. Araştırmadan çıkan iki önemli düzeltme

1. **Claude Code skill'leri listeden düşürmüyor, açıklamalarını düşürüyor.** Resmî belgelere göre her skill'in
   adı her zaman listede kalıyor. Bütçe aşılınca en az kullanılan skill'lerin açıklaması siliniyor. Sonuç
   pratikte aynı: model, açıklaması olmayan skill'i neredeyse hiç seçmiyor. Yine de README'de doğru anlatmalıyız.
2. **Tek başına yönlendirici token kazandırmaz.** Skill'ler Claude Code'un yerel listesinde kaldıkça, hook ile
   eklenen öneriler maliyete eklenir. Kazanç ancak skill'ler yerel listeden çıkarıldığında oluşur.
   Bu yüzden iki çalışma modu öneriyorum (bkz. 3.6).

## 2. Farkımız (rakip analizinin özeti)

SkillRoute bizim fikrimizin yarısını yapıyor: hibrit sıralama, MCP, belirsizlikte soru sorma. Fakat şu
farklar gerçek:

| | SkillRoute | route-my-skills (hedef) |
|---|---|---|
| Tetikleme | Modelin araç çağırması gerekiyor (router skill + MCP) | `UserPromptSubmit` hook'u her mesajda, ek tur olmadan |
| Anlamsal arama | Uzaktan (Astra DB) ya da hiç yok | Yerel, internetsiz, çok dilli embedding |
| Türkçe | Yok | Birinci sınıf: TR/EN normalizasyon, test seti |
| "Skill gerekmiyor" | Yok (yalnızca netleştirme sorusu) | Açık boş öneri, yanlış-öneri oranı ölçülüyor |
| Çakışma çözümü | Yalnızca görselleştirme (Atlas) | İndekslemede kümeleme ve seçim kuralı |
| Ölçüm | Yayınlanmış sayı yok | Açık benchmark: Recall@k, MRR, p95, token, bellek |

Hook ile enjeksiyon tek başına yeni değil; Vercel eklentisi bunu kural tabanlı yapıyor. **Asıl ve savunulabilir
fark ölçülmüş, tekrar üretilebilir benchmark ve bunu geçen genel amaçlı hibrit yönlendirici.** Bu benchmark,
SkillRoute dahil başka yönlendiricileri de taban çizgisi olarak çalıştırabilecek. Projenin kalıcı değeri büyük
olasılıkla burada.

**En büyük risk:** PreBrief'in yazarı, modelin `UserPromptSubmit` ile eklenen bağlamı görmezden geldiğini
raporluyor. Bu yüzden retrieval recall yetmez, "önerilen skill gerçekten kullanıldı mı?" oranını uçtan uca
ölçeceğiz (aşama 3). Öneri metninin biçimi de deney konusu olacak.

## 3. Mimari

```
  SKILL.md kaynakları ──► indexer ──► index/ (SQLite meta + BM25 postings, vectors.npy)
  (~/.claude/skills, proje,             ▲ içerik hash'i ile artımlı güncelleme
   eklentiler, yerel kütüphane)         │
                                        │
  kullanıcı mesajı ──► UserPromptSubmit hook ──► router ──► additionalContext (≤600 token)
                                                   │
                     MCP search_skills (yedek) ────┘
```

### 3.1 Dil: Python 3.10+
- Değerlendirme ekosistemi (numpy, grafikler), hafif embedding seçenekleri ve resmî MCP Python SDK'sı var.
- Risk: Windows'ta Python süreç başlatma süresi (~40–80 ms). Önlem olarak hook yolu yalnızca stdlib ve
  numpy yükleyecek, indeks mmap ile açılacak. Ölçüm hedefi aşarsa küçük bir yerel daemon (localhost soketi)
  açılacak, hook ince istemci olarak çalışacak ve daemon kapalıysa süreç içinde yönlendirmeye düşecek.
- Gecikmeyi iki ayrı sayı olarak raporlayacağız: **yönlendirme hesabı** (hedef p95 < 50 ms) ve **hook'un uçtan
  uca süresi** (süreç başlatma dahil). İkincisini gizlemeyeceğiz.

### 3.2 İndekslenen alanlar
`name`, `description`, `when_to_use`, tetikleyiciler (açıklamadaki "Use when…", "Triggers on…" kalıpları),
başlıklar, `paths` glob'ları ve dosya uzantıları, kaynak (proje, kişisel, eklenti, kütüphane) ve eklenti adı.
Alanlar BM25F ile ayrı ağırlık alır.

### 3.3 Arama
- **Sözcüksel:** BM25F. Normalizasyon Türkçeye duyarlı: `İ/ı` doğru casefold, `ş→s` gibi ASCII katlama, kısa
  önek kökleme (Türkçe ekler için 5 karakter önek basit ama etkili; ölçülecek).
- **Anlamsal:** yerel çok dilli model, iki aday. (a) model2vec `potion-multilingual-128M`: statik, torch
  gerektirmez, sorgu başına < 1 ms, fakat disk ve bellek ayak izi büyük. (b) `multilingual-e5-small` ONNX:
  daha isabetli, sorgu başına ~10–30 ms, onnxruntime bağımlılığı getirir. Aşama 0'da ölçüp seçeceğiz.
- **Birleştirme:** RRF, ardından hafif bir yeniden sıralayıcı (lojistik regresyon, model çağrısı yok).
  Özellikleri BM25 ve kosinüs skorları, alan eşleşmeleri, mesajda ya da `cwd`'de geçen dosya uzantısı, kullanım
  geçmişi ve kaynak güveni. Yalnızca dev bölümünde eğitilecek.
- 10.000 skill × 384 boyut float16 yaklaşık 7,5 MB eder. Kaba kuvvet kosinüs birkaç ms sürer; ANN gerekmiyor.

### 3.4 Güven ve boş öneri
Skor ve ilk iki aday arasındaki fark (margin) dev setinde kalibre edilir. Üç durum var:
- **Yüksek güven:** ilk 3 aday, her biri tek satırlık özet ve yoluyla.
- **Düşük güven:** 6–8 aday, yalnızca adlar ve tek satırlık özetler, ayrıca "`search_skills` aracını kullanabilirsin" notu.
- **Skill gerekmiyor:** hiçbir şey eklenmez (0 token). Bu durumdaki yanlış öneri oranı ayrıca raporlanır.

### 3.5 Çakışmalar ve her zaman açık skill'ler
- İndeksleme sırasında aynı ad ya da çok benzer embedding (eşik ölçülecek) aynı kümeye girer. Kümeden bir
  temsilci seçilir: önce `paths` ve uzantı eşleşmesiyle özgüllük, sonra kaynak önceliği (proje > kişisel >
  eklenti > kütüphane, Claude Code'un kendi önceliğine uygun), sonra kullanıcının güven listesi, sonra
  kullanım sayısı. Diğer üyeler "alternatifler" olarak tek satırda gösterilir.
- `always_on` listesindeki skill'ler indeksin dışında tutulur. Bunlar yerel listede bırakılır ya da
  `SessionStart` ile bir kez eklenir, her turda tekrar eklenmez.

### 3.6 Çalışma modları
- **assist:** Skill'ler Claude Code'da kurulu kalır. Hook yalnızca "bu mesaj için en uygun skill'ler" ipucunu
  ekler. Seçim doğruluğunu artırır, token kazandırmaz. Küçük kataloglar (< ~50 skill) içindir.
- **library:** Skill'ler router'ın kütüphane klasöründe durur ya da `disable-model-invocation` /
  `skillOverrides: name-only` ile yerel listeden çıkarılır. Hook ad, tek satırlık özet ve `SKILL.md` yolunu
  ekler, model skill'i yükler. Hangi yükleme yolunun güvenilir çalıştığını (Skill aracı mı, `Read` mi) aşama 0
  belirleyecek. Skill yerel listede olsa da model içeriğini okumak için zaten bir araç çağırır, bu yüzden ek
  tur oluşmaz.

### 3.7 Kullanım geçmişi
`PostToolUse` hook'u Skill aracı çağrılarını ve `SKILL.md` okumalarını yerel bir sayaca yazar. Bu sayaç
sıralamaya hafif bir öncel (prior) olarak girer. Veri yalnızca yerelde kalır.

## 4. Değerlendirme

- **Katalog:** yeniden dağıtıma izin veren lisanslı depolar (MIT, Apache-2.0, CC-BY). Dahil edilecek her
  skill'in lisansı ayrı ayrı kontrol edilecek; örneğin anthropics/skills içindeki belge skill'leri açık lisanslı
  değil, bu yüzden dışarıda kalacak. Depoya yalnızca metadata ve kaynak commit SHA'sı girer, atıf
  `data/catalog/SOURCES.md` dosyasında tutulur. 1.000 gerçek ve tekilleştirilmiş skill'e ulaşamazsak gerçek
  sayıyı yazacağız. 10.000 ölçeği yalnızca gecikme ve bellek için sentetik "dolgu" skill'lerle test edilecek,
  recall iddiası için kullanılmayacak.
- **İstek seti:** ≥ 500 etiketli istek. Dağılım hedefi: doğrudan, başka sözcüklerle anlatım, zor (birbirine
  benzeyen skill'ler), ~%20 "skill gerekmiyor", ~%20 Türkçe. Çakışan skill'ler için birden fazla kabul edilebilir
  etiket olabilir. Bölmeler: `dev` (ayar için) ve **kilitli `test`** (yalnızca rapor için).
  - Yanlılık riski: istekleri ben (Claude) yazarsam sistem kendi yazdığı dile uyar. Bunu azaltmak için senden
    50–100 elle yazılmış istek isteyeceğim ve sonuçları "insan yazımı" ve "sentetik" olarak ayrı raporlayacağım.
- **Taban çizgileri:** BM25, yalnızca embedding, hibrit, hibrit + yeniden sıralama, SkillRoute (`pip install
  skillroute`, CLI ile). "Tüm liste" taban çizgisinde model tüm listeyi görüp seçer. Bu bir LLM çağrısı
  gerektiriyor; küçük bir örneklemle `claude -p` (senin aboneliğin) ya da API anahtarıyla çalıştırılacak.
  Anahtar yalnızca ortam değişkeninden okunacak.
- **Metrikler:** Recall@1/3/5, MRR, abstention için precision ve recall, yanlış öneri oranı, p50 ve p95 gecikme
  (hesap ve uçtan uca ayrı), tur başına token, RSS bellek, indeksleme süresi. Token sayımı için Anthropic
  `count_tokens` kullanılacak. Anahtar yoksa karakter/4 yaklaşık değeri kullanılacak ve öyle etiketlenecek.
- **Uçtan uca deney:** 50–100 istekle `claude -p --output-format stream-json` çalıştırılıp doğru skill'in
  yüklenip yüklenmediğine bakılacak. Yerel liste, assist ve library modları karşılaştırılacak.
- **Tek komut:** `python -m route_my_skills.bench` sonuçları `results/*.json` ve grafiklere yazar.

## 5. Aşamalı yol haritası (her aşamada önce ölçüm, sonra iyileştirme)

| Aşama | İçerik | Çıkış ölçütü |
|---|---|---|
| **0. Keşif denemeleri** | Windows'ta hook soğuk başlatma süresi. Enjeksiyonun modelce dikkate alınması (10 istekle hızlı deneme). `disable-model-invocation` ve yükleme yolu davranışı. Embedding modeli seçimi. | Ölçülmüş sayılar `GUNLUK.md`'de, mod ve model kararları verilmiş |
| **1. MVP** | Paket iskeleti, SKILL.md ayrıştırıcı, artımlı indeks, BM25F + embedding + RRF, `rms index` ve `rms route "..."` CLI, pytest | Yerel skill'lerle çalışıyor, testler geçiyor |
| **2. Benchmark** | Katalog toplayıcı (lisans filtreli), istek seti, koşucu, taban çizgileri, rapor ve grafikler. Ardından iyileştirmeler: yeniden sıralayıcı, kalibrasyon, çakışma kümeleri. | Kilitli test setinde tüm metrikler raporlanmış |
| **3. Hook entegrasyonu** | `rms install` (Windows, macOS, Linux), assist ve library modları, `always_on`, kullanım sayacı, uçtan uca deney | Uçtan uca "doğru skill yüklendi" oranı ölçülmüş |
| **4. MCP yedeği** | Tek araç: `search_skills(query, k)`, stdio | Claude Code ve masaüstünde çalışıyor |
| **5. Yayın** | README (EN + TR özet), mimari şeması, tablo ve grafikler, sınırlamalar, karşılaştırma. CI (GitHub Actions: Windows, macOS, Linux). MIT. Paketleme (PyPI ve Claude Code eklenti pazarı). Depo public. | Temiz bir makinede tek komutla kurulum doğrulanmış |

## 6. Senin kararını bekleyen konular
1. Python seçimi uygun mu?
2. Library modu (skill'leri yerel listeden çıkarmak) kabul edilebilir mi? Token kazancı yalnızca bu modda var.
3. "Tüm liste" taban çizgisi ve uçtan uca deney için `claude -p` ile aboneliğini kullanabilir miyim (kota
   harcar), yoksa bir API anahtarı mı sağlarsın?
4. 50–100 isteği elle yazmaya vaktin olur mu?

## Dürüstlük notu
Recall@5 ≥ %99 hedefi, birbirine çok benzeyen skill'lerin bulunduğu 1.000+ skill'lik bir katalogda iddialı.
Hedef tutmazsa gerçek sayıyı ve hata analizini yayınlayacağız.

## 7. Otomasyon (GitHub Actions)

Actions, GitHub'ın kendi sunucularında çalışır: bilgisayar kapalıyken de işler ve Claude token'ı harcamaz.

| İş | Durum | Ne bekliyor |
|---|---|---|
| Kaynak depoları izleme (`upstream-snapshot.yml`) | Kuruldu, her gece 01:17 (İstanbul) | — |
| Testler | Henüz yok | Aşama 1: paket iskeleti ve ilk pytest testleri |
| Benchmark | Henüz yok | Aşama 2: tek komutluk koşucu, katalog ve istek seti |

- İzleme sonucu `main` dalına değil `upstream-data` dalına yazılır. Yalnızca `SKILL.md` yolları, içerik
  hash'leri, commit SHA'sı ve lisans dosyalarının yolları tutulur; skill metni kopyalanmaz. Katalog toplayıcı
  hangi skill'in değiştiğini buradan okuyabilir. İzlenen depolar `.github/upstream-sources.txt` dosyasındadır.
- **Kota:** GitHub Free, private depolar için ayda 12 $ kullanım içerir. Linux dakikası 0,006 $ (≈ 2.000 dakika),
  Windows 0,010 $, macOS 0,062 $. Bu yüzden testler her push'ta yalnızca Linux'ta, Windows ve macOS'ta ise
  seyrek (ör. haftalık) çalışmalı. Public depolarda standart sunucular ücretsizdir.
  Kaynak: https://docs.github.com/en/billing/concepts/product-billing/github-actions (2026-12-27).
