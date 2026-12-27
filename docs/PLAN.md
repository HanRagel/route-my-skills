# route-my-skills: Tasarım ve Yol Haritası

Durum: **taslak v2, onay bekliyor** (2026-12-27). Kaynaklar ve alıntılar `docs/RESEARCH.md` dosyasında.

## 0. Verilen kararlar
- Dil: **Python** (onaylandı).
- Library modu: skill'ler **ayrı bir klasörde** tutulacak (onaylandı).
- `claude -p` yalnızca küçük deneylerde kullanılacak. Her seferinde istek sayısı kullanıcıya söylenip **onay alınacak**.
- Kullanıcı **50 test isteği** yazacak. Bunlar kilitli son test setine girer ve ayar için kullanılmaz.

## 1. Durum değerlendirmesi: farkımız nerede kaldı?

İkinci araştırma turu ilk sonucu değiştirdi.
- **"Hook ile gecikmesiz öneri + yerel embedding + eşikli boş öneri" artık bizim farkımız değil.** meta-router
  bunu Windows dahil zaten yapıyor. Smart-Suggest BM25 ve kalibre eşiklerle yapıyor. Büyük ve açık bir
  benchmark da var: SkillRet.
- **Daha önemlisi, hook önerilerinin davranışı değiştirdiğine dair kanıt zayıf:**
  - meta-router'ın kendi kayıtlarında 659 önerinin 14'ü izlenmiş (%2,1).
  - SkillRet'in uçtan uca deneyinde hook ile ilk 3 skill'in gövdesi eklenmiş, doğruluk artmamış
    (%65,8 / %65,5).
  - Bu yüzden asıl darboğaz arama kalitesi değil, **modelin öneriyi kullanması** olabilir.

Hâlâ açık ve katkı yapabileceğimiz alanlar (ayrıntısı RESEARCH §3):
1. **Benimseme oranının ölçülmesi:** hook'lu ve hook'suz eşleştirilmiş deney, güven aralığıyla. Bunu kimse
   yayınlamadı.
2. **Oturum farkındalığı:** tekrar önermeme, kısa takip mesajları ve 20 turluk token muhasebesi. Hiçbir rakip yapmıyor.
3. **Bakım gerektirmeyen kurulum:** meta-router Go ve ayrı bir embedding sunucusu, Smart-Suggest ise skill başına
   8+ elle yazılmış örnek istiyor. Biz tek `pip install` hedefliyoruz, elle örnek yazmak gerekmeyecek.
4. **Türkçe ve çok dilli destek:** dört benchmark ve aracın hepsi yalnızca İngilizce.
5. **Library modu ve dinamik bağlama:** binlerce skill'de adlar bile listeye girmez. Dinamik bağlamada
   skill'in yerel özellikleri korunur.
6. **SkillRet üzerine benchmark eklentileri:** Türkçe, "skill gerekmiyor", çakışma, çok turlu ve kısa istek setleri.

**Açık konuşmak gerekirse:** Aşama 0 kapısını geçemezsek ürün farkı büyük ölçüde ortadan kalkar. Geriye
1 ve 6 numaralı katkılar kalır: ölçülmüş bir negatif sonuç ve benchmark. O durumda yön değişir (§5.1).

## 2. Katılmadığım ya da çekince koyduğum yerler
- **SkillRouter'ın 37–44 puanı bizim için bir üst sınır, beklenen değer değil.** Sayı ince ayar yapılmamış
  temel modellerden geliyor. Model yalnızca ad+açıklama ile eğitilince fark 14 puana, açıklama LLM ile
  iyileştirilince 7–21 puana iniyor. Ayrıca bu benchmark'larda istekler skill gövdesinden üretildiği için
  ölçüm gövdeyi kayırıyor. Deneyi yapacağız (§4.4), ama kullanıcı yazımı istekler üzerinde de bakacağız.
- **SkillRet tek başına temsil edici değil.** İstekleri uzun (ortanca 170 kelime, GAIA tarzı), %54'ü çok
  skill'li, tamamen sentetik ve İngilizce. "Skill gerekmiyor" örneği yok. Benzer skill'ler bilerek
  birleştirilmiş, yani çakışma test etmiyor. Gerçek Claude Code mesajları genelde kısa. Bu yüzden SkillRet
  çekirdek olacak, ama kısa istek ve kullanıcı yazımı setleri ayrı raporlanacak.
- **Token kazancı varsaydığımızdan küçük olabilir.** Yerel listede açıklamalar bağlam penceresinin %1'iyle
  sınırlı, yani maliyet bir yerde düzleşiyor. Büyük kataloglarda maliyeti asıl adlar oluşturuyor, çünkü adlar
  her zaman listede. Varsayılan ayarlarda asıl kazanç token değil, kalite olabilir. §4.5'teki eğri bunu gösterecek.
- **30 istekle yalnızca büyük etkiler görülebilir.** 30 istekte eşleştirilmiş ikili sonuçlar ve McNemar testi,
  kabaca 20–25 puanlık bir farkı yakalayabilir. Kapı ölçütü buna göre konuldu (§5).
- **SkillRet kod lisansı doğrulanamadı.** `LICENSE` dosyası 404 veriyor; yalnızca README ve rozette Apache-2.0
  yazıyor. Veri lisansı veri kartında açık. Kodlarını kullanmayacağız, yalnızca veriyi indireceğiz.

## 3. Mimari

```
SKILL.md kaynakları ─► indexer ─► index/  (SQLite: meta + BM25 postings · vectors.npy · hash ile artımlı)
                                    ▲
mesaj ─► UserPromptSubmit hook ─► router ─► oturum filtresi ─► additionalContext (yalnızca YENİ öneriler)
             │  transcript_path              (tekrar yok, yüklenenler yok)
             └─ kısa mesajsa önceki mesajlar
PostToolUse (Skill / SKILL.md okuma) ─► oturum durumu + kullanım sayacı
SessionStart(compact) ─► oturum durumunu sıfırla
MCP search_skills (yedek) ─► router
```

### 3.1 Arama
- **Sözcüksel:** BM25F. Alanlar `name`, `description`, `when_to_use`, başlıklar ve tetikleyiciler; gövde ayrı
  deneyde (§4.4). Türkçeye duyarlı normalizasyon: `İ/ı` casefold, ASCII katlama ve önek kökleme.
- **Anlamsal:** CPU'da çalışan küçük bir çok dilli model.
  - SkillRet verisi küçük İngilizce modellerin BM25'i ancak geçtiğini gösteriyor: bge-small 54,5'e karşı
    BM25 51,7 NDCG@10. e5-small ise BM25'in altında kalıyor.
  - Bu yüzden hibrit birleştirme şart, ve model seçimi Aşama 0'da CPU gecikmesiyle birlikte yapılacak.
  - Adaylar: EmbeddingGemma-300M (meta-router'ın modeli; lisansı kontrol edilecek), multilingual-e5-small,
    harrier-oss-v1-270m (çok dillilik ve lisans kontrol edilecek), model2vec potion-multilingual.
- **Birleştirme:** RRF, ardından hafif bir doğrusal yeniden sıralayıcı. Model çağrısı yok.
- meta-router'ın bulgusunu (yalnızca embedding, hibritten 10 puan iyi) **kendi verimizde test edeceğiz**, kabul etmeyeceğiz.

### 3.2 Güven ve boş öneri
Dev setinde kalibre edilen skor ve marjla üç durum: yüksek güven, düşük güven, sessiz. "Skill gerekmiyor"
durumunda 0 token eklenir.

### 3.3 Öneri metni: olgu cümlesi, emir değil
```
route-my-skills: skills matching this message —
- pdf-form-filler: fills PDF form fields (C:\Users\...\library\pdf-form-filler\SKILL.md)
- pdf-extract: extracts text and tables from PDFs (…\SKILL.md)
```
"Use …" ya da "You must …" gibi emir kipi kullanılmayacak. Kısa ve doğrulanabilir bir olgu verilecek: skill'in
adı, ne yaptığı ve yolu.

### 3.4 Oturum içi tekrar önermeme kuralı
- Durum `session_id` başına tutulur (eklenti veri klasöründe): önerilen skill'ler ve tur numarası, yüklenen skill'ler.
- **Kural 1:** Bu oturumda önerilmiş ya da yüklenmiş bir skill tekrar eklenmez.
- **Kural 2:** En iyi aday zaten bağlamdaysa hiçbir şey eklenmez; daha zayıf adaylar da eklenmez.
- **Kural 3:** Sıkıştırma (compaction) sonrası durum sıfırlanır, çünkü eski öneriler özetlenip kaybolmuş olabilir.
  Tetikleyici `SessionStart` olayının `compact` eşleştiricisidir.

### 3.5 Kısa ve takip mesajları ("devam et", "evet", "aynısını CSV için yap")
- **Düşük bilgi tespiti:** durak kelimeler çıkarıldıktan sonra 3'ten az içerik kelimesi kalması ya da TR/EN
  devam sözlüğü ("devam", "tamam", "evet", "continue", "go on" …).
- **Saf devam/onay mesajı:** arama yapılmaz, sessiz kalınır. Gereken skill büyük olasılıkla zaten bağlamda.
- **Eksiltili istek** ("aynısını CSV için yap"): sorgu, şimdiki mesaj ile `transcript_path`'teki son 2 kullanıcı
  mesajından ağırlıklı olarak kurulur (1,0 / 0,5 / 0,25). Dosyanın yalnızca sonu okunur; süresi ölçülecek.
- **Konu değişimi:** şimdiki mesaj tek başına yüksek güven veriyorsa geçmiş kullanılmaz.
- Test seti için §4.2'ye bakın.

### 3.6 Çalışma modları
- **assist:** skill'ler Claude Code klasörlerinde kalır, hook ipucu verir. Token kazandırmaz.
- **library:** skill'ler ayrı bir klasörde durur (ör. `~/.route-my-skills/library/`). Claude Code klasörlerinde
  olmadıkları için listede hiç görünmezler. Hook ad, özet ve `SKILL.md` yolunu verir, model `Read` ile yükler.
  `disable-model-invocation` modelin çağrısını engellediği, `name-only` ise adı listede bıraktığı için bu
  ikisi kullanılmaz (doğrulandı, RESEARCH §1).
  - **`Read` ile yüklemede kaybolan özellikler** (RESEARCH §1 tablosu):
    - `allowed-tools` izinleri
    - `model` ve `effort`
    - `context: fork`, `agent` ve `background`
    - skill'e özgü `hooks`
    - `$ARGUMENTS` ve argüman değişkenleri
    - `${CLAUDE_SKILL_DIR}` gibi değişkenler (göreli script yolları bozulur)
    - `` !`komut` `` ile dinamik bağlam
    - `paths`, `shell`
    - sıkıştırma sonrası yeniden eklenme
    - `/name` ile çağrı ve kullanım istatistiği
  - Kısmi önlemler: öneriye skill klasörünün mutlak yolu eklenir. Bu özelliklerden birini kullanan skill
    işaretlenir ve dinamik bağlamaya yönlendirilir.
- **dinamik bağlama (yeni öneri, deneysel):** Claude Code skill klasörlerini izliyor ve değişiklikleri oturum
  içinde alıyor. Hook seçilen skill'i proje `.claude/skills/` klasörüne kopyalar. Windows'ta symlink yönetici
  izni istediği için kopya ya da junction kullanılır. Böylece skill yerel olarak çağrılır ve tüm özellikleri korunur.
  - Bilinmeyenler (Aşama 0): aynı turda görünüyor mu, liste değişince prompt önbelleği bozuluyor mu, oturum
    sonunda nasıl temizlenecek?
- `always_on`: indeks dışında kalır, yerel listede ya da `SessionStart` ile bir kez eklenir.

### 3.7 Çakışmalar
Aynı ad ya da işlev ikizi (embedding eşiği dev setinde seçilir) aynı kümeye girer. Temsilci seçim sırası:
`paths`/uzantı özgüllüğü > kaynak önceliği (proje > kişisel > eklenti > kütüphane) > kullanıcının güven
listesi > kullanım sayısı. Diğer üyeler tek satırda "alternatifler" olarak gösterilir.

## 4. Değerlendirme

### 4.1 Katalog: SkillRet (sıfırdan katalog kurulmayacak)
- Gerekçe: 17.810 MIT/Apache skill tam gövdeleriyle hazır. Diğer oturumun sayımı da kendi dört depomuzdan
  ancak 925 `SKILL.md` çıktığını, bunların büyük kısmının şablon olduğunu gösterdi
  (dal `claude/project-thread-dyx98l`).
- Lisans: veri kartına göre metadata ve istekler Apache-2.0, skill'ler ise her kayıtta belirtilen MIT ya da
  Apache-2.0. **Veriyi depoya kopyalamayacağız.** Benchmark çalışırken HF'den sabitlenmiş revizyon `a050ad2`
  indirilecek, atıf `data/SOURCES.md` dosyasında olacak. Kendi eklentilerimiz yalnızca istek metni ve
  SkillRet skill kimliklerini içerecek.
- Bölmeler: **ayar ve Aşama 0 için yalnızca train havuzu** (10.123 skill) kullanılacak. Eval havuzu
  (6.006 skill, 4.392 istek) yalnızca rapor için.

### 4.2 Eklenecek test setleri
Hepsi `dev` ve kilitli `test` olarak bölünecek; kaynağına göre etiketlenecek: sentetik, çeviri, insan.
| Set | Hedef boyut | Nasıl |
|---|---|---|
| Kısa istek | ~400 | SkillRet isteklerinin ≤ 25 kelimelik yeniden yazımı. Gerçek mesaj uzunluğunu yansıtır. |
| Türkçe | ~400 | Bir kısmı kısa setin çevirisi ("çeviri" etiketli), bir kısmı doğrudan Türkçe yazım |
| Skill gerekmiyor | ~300 | Genel kod soruları, sohbet, küçük düzenlemeler. İki kez gözden geçirilecek, tartışmalı örnekler ayrı raporlanacak. 6.000 skill'lik bir katalogda "hiçbiri uygun değil" etiketi zor bir etiket. |
| Çakışma | ~200 | SkillRet'in birleştirdiği işlev ikizleri, train ve kapsam dışı havuzdan kataloğa geri eklenecek. İstekler doğru varyantı ayırt eden ayrıntı içerecek (dosya türü, framework). |
| Çok turlu | ~60 oturum × 3–5 tur | Devam, onay, eksiltili istek ve konu değişimi. Hangi turda sessiz kalınması gerektiği etiketli. |
| Kullanıcı yazımı | 50 | Senin yazacağın istekler. **Yalnızca son raporda** kullanılır. Kaç tanesinin Türkçe olacağı sana kalmış. |

### 4.3 Taban çizgileri ve hedefler (mutlak %99 hedefi kaldırıldı)
- **Taban çizgileri:**
  - BM25 (SkillRet'in BM25 sayısını ±1 puan içinde yeniden üretmek doğrulama adımıdır)
  - yalnızca embedding
  - hibrit
  - hibrit + yeniden sıralama
  - **meta-router**: kendi ikili dosyası ve EmbeddingGemma ile aynı makinede çalıştırılacak. Kurulamazsa
    algoritması yeniden uygulanacak ve "meta-router eşdeğeri" diye etiketlenecek.
  - SkillRoute
  - "tüm liste": küçük örneklem, `claude -p`, onaylı.
- **Hedefler** (eval havuzu ve eklenti setleri):
  - Hit@5 ve Recall@5'te **BM25'ten en az +5 puan**, %95 eşleştirilmiş bootstrap güven aralığının alt
    sınırı > 0.
  - İngilizcede **meta-router'a karşı geride kalmamak**: farkın güven aralığı alt sınırı ≥ −2 puan.
  - Türkçede **meta-router'dan üstün olmak**: alt sınır > 0.
  - "Skill gerekmiyor" setinde yanlış öneri oranı, aynı recall düzeyinde meta-router'dan düşük olmalı. Bu
    yüzden precision–recall eğrileri raporlanacak.
  - CPU'da p95 gecikme, meta-router'ın aynı makinedeki değerinden düşük olmalı ve ayrı bir sunucu gerektirmemeli.
- **İstatistik:**
  - 10.000 tekrarlı eşleştirilmiş bootstrap; çok turlu sette oturum düzeyinde küme bootstrap.
  - Tekil oranlar için Wilson aralığı, eşleştirilmiş ikili sonuçlar için kesin McNemar.
  - Mutlak sayılar da her zaman raporlanacak.

### 4.4 Gövde indeksleme deneyi (ayrı)
- Varyantlar:
  - F0: ad + açıklama
  - F1: F0 + `when_to_use`, başlıklar ve tetikleyiciler
  - F2: F1 + gövdenin ilk 2.000 karakteri
  - F3: gövde parçaları, en yüksek benzerlik
- Her varyant BM25 ve embedding için ayrı denenecek.
- Ölçümler: Recall@k, indeks boyutu, indeksleme süresi, sorgu gecikmesi.
- **Yanlılık kontrolü:** etki hem SkillRet isteklerinde (gövdeden üretilmiş) hem kullanıcı yazımı ve Türkçe
  isteklerde ayrı raporlanacak.

### 4.5 Token: 20 turluk oturum toplamı
- Eklenen öneriler transkriptte kalıyor, yani her sonraki istekte yeniden gönderiliyor. Bu yüzden
  karşılaştırma tur başına değil, **oturum toplamı** üzerinden yapılacak.
- **Bağlam doluluğu, T = 20 tur:**
  - `Router(T) = Σ_t eklenen_t + always_on`. Tekrar önermeme kuralıyla yalnızca yeni öneriler sayılır.
  - `Native(N) = adlar(N) + min(açıklamalar(N), bütçe)`. Bütçe bağlam penceresinin %1'i.
- **Faturalanan maliyet:**
  - Önbellek yazma ve okuma çarpanları dahil edilecek. Bu çarpanlar modele göre değişiyor; örneğin Fable 5.2'de
    yazma 1,25×, okuma 0,025× (RESEARCH §1).
  - Hesap model başına bir tablodan yapılacak; önbellek süresi (TTL) aşımı bir parametre olacak.
- Ölçüm yöntemi:
  - `Native` için oluşturulan liste `count_tokens` ile sayılacak, `/context` ile de karşılaştırılacak.
  - `Router` için çok turlu oturumlar tekrar oynatılacak.
- **Çıktı:** N = 10 … 10.000 için iki eğri ve **başabaş katalog boyutu N\***. Varsayılan bütçede ve artırılmış
  bütçede ayrı gösterilecek. Kazanç yoksa bu da yazılacak.

### 4.6 Diğer metrikler ve tek komut
- MRR, p50/p95 gecikme (hesap ve hook'un toplam süresi ayrı), RSS bellek, indeksleme süresi, 10.000 skill
  ölçeğinde bellek ve gecikme.
- Tek komut: `python -m route_my_skills.bench`. Çıktılar `results/*.json` ve grafikler.

## 5. Yol haritası

| Aşama | İçerik | Çıkış ölçütü |
|---|---|---|
| **0. Keşif ve devam/dur kapısı** | (a) Windows'ta hook soğuk başlatma süresi ve aday embedding modellerinin CPU gecikmesi. (b) `Read` ve dinamik bağlama davranışı. (c) **Benimseme deneyi** (aşağıda). | Kapı sonucu `GUNLUK.md`'de; mod ve model kararı verilmiş |
| **1. MVP** | Ayrıştırıcı, artımlı indeks, BM25F + embedding + RRF, `rms index` ve `rms route`, pytest. Ayar yalnızca train havuzunda. | Testler geçiyor; SkillRet BM25 sayısı yeniden üretilmiş |
| **2. Benchmark** | §4.1–4.6: eklenti setleri, taban çizgileri, güven aralıkları, gövde deneyi, oturum token eğrisi. | Kilitli setlerde rapor |
| **3. Hook entegrasyonu** | `rms install`, Aşama 0'da seçilen modlar, tekrar önermeme kuralı, takip mesajları, kullanım sayacı. Uçtan uca tekrar ölçüm (onaylı). | Benimseme oranı güven aralığıyla raporlanmış |
| **4. MCP yedeği** | `search_skills(query, k)` | Claude Code ve masaüstünde çalışıyor |
| **5. Yayın** | README (EN + TR özet; rakip karşılaştırması dürüst), CI, MIT, PyPI ve eklenti pazarı, depo public | Temiz bir makinede tek komutla kurulum |

**Aşama 0 benimseme deneyi**
- Katalog: SkillRet train havuzundan 300 skill, geçici bir test projesine kurulur. Bu boyutta listeleme bütçesi
  aşılır, yani gerçekçi bir baskı durumudur.
  - Kişisel skill'lerin karışmaması için yalıtım yöntemi önce doğrulanacak.
- İstekler: train havuzundaki skill'lerden türetilmiş **30 kısa istek**. Senin 50 isteğine dokunulmaz.
- Koşullar, her istek her koşulda bir kez:
  - A: yerel liste, hook yok
  - B: A + assist hook
  - C: library + hook
  - Toplam **90 `claude -p` çağrısı**. Başlamadan önce bu sayıyı sana söyleyip onay alacağım.
- Ölçüm: doğru skill yüklendi mi? Yani Skill aracı çağrıldı ya da doğru `SKILL.md` okundu mu
  (stream-json'dan otomatik çıkarılır).
- **Devam ölçütü:** B ile A arasındaki fark **≥ +15 puan ve tek yönlü kesin McNemar p < 0,05** olmalı.
  C, A'dan kötü olmamalı.
- **Dur ölçütü:** B − A < +15 puan ya da anlamlı değil → tasarım değişir (§5.1). Sonuç ne olursa olsun yayınlanır.

### 5.1 Kapı geçilemezse alternatifler
1. **Dinamik bağlama:** öneri yerine skill'i yerel listeye anlık sokmak; model yerel seçim davranışını kullanır.
2. **Liste düzenleyici:** `SessionStart` anında proje bağlamına göre hangi skill'lerin açıklamasıyla
   listeleneceğini seçmek (`skillOverrides` ile). Ayarların oturum içinde yeniden yüklenip yüklenmediği doğrulanacak.
3. **Yalnızca benchmark:** projeyi ölçülmüş negatif sonuç ve Türkçe/çok turlu benchmark eklentisi olarak yayınlamak.

## 6. Senden beklenen
- Bu taslağın onayı.
- 50 isteğin kaçının Türkçe olacağı. İsteklerin hangi skill'ler için yazılacağını sana eval havuzundan bir
  örnek liste olarak ben vereceğim.
- Aşama 0'daki 90 çağrılık deney için onay: yalnızca o aşamaya gelince sorulacak.

## 7. Otomasyon (GitHub Actions)
- `upstream-snapshot.yml` her gece 01:17'de (İstanbul) dört skill deposundaki `SKILL.md` değişikliklerini
  `upstream-data` dalına yazar. Skill metni kopyalanmaz. Benchmark kataloğu bu veri değil, SkillRet'tir (§4.1).
- Test workflow'u Aşama 1'de, benchmark workflow'u Aşama 2'de, çalıştıracak kod oluşunca eklenecek.
