# route-my-skills: Tasarım ve Yol Haritası

Durum: **v2.1: yalnızca Aşama 0 onaylandı** (2026-12-27). Sonraki aşamalar kapı sonucundan sonra konuşulacak. Kaynaklar ve alıntılar `docs/RESEARCH.md` dosyasında.

## 0. Verilen kararlar
- Dil: **Python** (onaylandı).
- Library modu: skill'ler **ayrı bir klasörde** tutulacak (onaylandı).
- `claude -p` yalnızca küçük deneylerde kullanılacak. Her seferinde istek sayısı kullanıcıya söylenip **onay alınacak**.
- Kullanıcı **50 test isteği** yazacak (**25 Türkçe, 25 İngilizce**). Bunlar kilitli son test setine girer ve ayar için
  kullanılmaz. Örnek skill listesini ben hazırlarım, istekleri yazmam.
- `claude -p`: Aşama 0 deneme turu için **15 çağrı onaylandı**. 90 çağrılık kapı deneyi ayrıca onaya sunulacak.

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
3. **Bakımı kolay kurulum:** meta-router Go ve elle başlatılan bir embedding sunucusu (llama-server),
   Smart-Suggest ise skill başına 8+ elle yazılmış örnek istiyor. **Bizde de yerel bir servis gerekiyor.**
   Aşama 0 ölçümüne göre embedding modeli her mesajda yeniden yüklenemez (0,4–5 s). Fark şurada olacak: servis
   ilk hook çağrısında kendiliğinden başlar, boşta kalınca kendiliğinden kapanır ve kullanıcı ayrı bir sunucu
   kurup yönetmez. Kurulum tek `pip install`, elle örnek yazmak gerekmez.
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
- **30 istekle yalnızca büyük etkiler görülebilir.** Tek karşılaştırmada kesin McNemar için en az 6-0 uyumsuz çift
  (+20 puan) gerekir. Holm düzeltmesi ve iki bakışla bu sınır yaklaşık +23–27 puana çıkar (§5.0).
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
Router, hook'un bağlandığı yerel bir servis içinde çalışır. Servis ilk hook çağrısında kendiliğinden başlar
(çalışmıyorsa istemci başlatır ve o mesajda yalnızca BM25 ile yanıt verir), boşta kalınca kendiliğinden kapanır.
Aşama 0 ölçümleri (`GUNLUK.md`, Oturum 5):
- Servisteki hesap: p50 3,7 ms, p95 4,7 ms.
- Node istemcisiyle hook'un uçtan uca süresi: p50 57 ms, p95 63 ms.
- 50 ms hedefi şimdilik yalnızca hesap kısmı için tutuyor.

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
- pdf-form-filler: fills PDF form fields (~/.route-my-skills/library/pdf-form-filler/SKILL.md)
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
  - CPU'da p95 gecikme, meta-router'ın aynı makinedeki değerinden düşük olmalı. Gerekli yerel servis
    kendiliğinden başlamalı ve boşta kapanmalı; kullanıcı elle bir sunucu başlatmamalı.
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

### 4.7 Hook'un ilk sürümü: kararlar (2026-12-28)
- **Süre sınırı bu sürüm için p95 200 ms** (kullanıcı kararı; önceki koşul 150 ms). Gerekçe:
  - Sürenin çoğu bizim kodumuz değil: Store Python'u hiçbir iş yapmadan p95 97 ms sürüyor.
  - Kullanıcı Python'u şimdi yeniden kurmayacak; hook'un bilgisayardaki Store Python'uyla çalışması isteniyor.
  - 150 ms için servis ya da ikinci bir dil (Node) gerekirdi. İkisi de bu aşamada bakım yükünü haklı çıkarmıyor.
  - python.org Python'uyla kaba prototip p95 88 ms verdi; daha hızlı yol kod değişmeden açık.
- **Ölçülen** (yeni başlatma satırıyla, Oturum 17): hook p95 155 ms, uzun yapıştırmada 176 ms (3.000 skill, 200'er
  çalıştırma). Sınırın altında. Eski başlatmayla 163 ve 179 ms idi.
- **Servis yok.** §3'teki servis tasarımı bu sürümde geçerli değil: embedding kullanılmadığı için modeli bellekte tutmaya
  gerek kalmadı. İndeks SQLite'tan doğrudan okunuyor.
- **Güven eşiği yok.** Dört basit sinyalin hiçbiri önceden yazılan ölçütü geçmedi (`experiments/phase3/threshold.py`);
  ikinci deneme de geçmedi (§4.15). §3.2'deki "sessiz" durumu hâlâ açık.
- **Kullanıcının yazmadığı mesajlar:** belgelenen girdide kaynağı gösteren alan yok. Alt ajan ve arka plan raporları
  metnin başındaki `<task-notification>` etiketinden tanınıyor (belgede yok, yerel oturum kayıtlarında görüldü).
  Zamanlanmış görevler ve başka oturumların mesajları **ayırt edilemiyor**; bilinen sınırlama.
- **claude.ai skill'leri:** Claude Code `~/.claude/skills/synced/<kimlik>/<ad>` klasörünü yüklüyor (belge: "Skills synced
  from claude.ai"). `rms index` artık tarıyor; aynı adda yerel skill kazanır. Birden çok hesap varsa hangisinin
  etkin olduğu belgeden anlaşılmıyor, hepsi taranıyor.
- `disable-model-invocation: true` olan skill'ler indekse alınmaz, çünkü yazarı modelin kendiliğinden çağırmasını istemiyor.
- §3.4 (tekrar önermeme) bu sürümde yok. §3.5'ten yalnızca saf onay/devam mesajı kuralı var: mesajın **bütün** sözcükleri
  küçük ve sabit bir TR+EN listesindeyse (`hook.py`, `GO_ON`) hook boş döner. Mesaj yalnızca kısa olduğu için susturulmaz;
  §3.5'teki "3'ten az içerik kelimesi" ölçütü bilerek uygulanmadı ("pdf oluştur" öneri almalı).
- **Başlatma (PR 7 incelemesi):** ayar girdisi hook dosyasını doğrudan değil, kısa bir `python -c` satırıyla başlatır (`install.py`,
  `BOOT`). Neden: dosya yoksa Python 2 koduyla çıkar, Claude Code da `UserPromptSubmit` için bu kodda mesajı engeller.
- **Ayar yedekleri** projede değil, indeksin yanındaki `settings-backups` klasöründe durur; ayarlarda anahtar olabilir.

### 4.8 Gerçek oturum denemesi (2026-12-28'de yapıldı)
**Bu yalnızca bir çalışma denemesidir, isabet ölçümü değildir.** Beş mesajı Claude, yönlendiricinin çıktısına bakarak seçti;
bu yüzden buradan doğruluk ya da benimseme oranı çıkarılamaz. Mesajlar kapı deneyinden alınmadı.
- **Soru:** hook gerçek bir Claude Code oturumunda çalışıyor mu, öneri modele ulaşıyor mu, model `SKILL.md` dosyasını okuyabiliyor mu?
- **Düzenek:** `C:\rms-phase0\proj_hook`, 2.994 skill'lik indeks, `--log` açık, library için `Read` izni. Mesajları kullanıcı
  elle, tek oturumda gönderir; `claude -p` yok. Kanıt: hook günlüğü ve oturum kaydı.

| # | Mesaj | Hook'tan beklenen |
|---|---|---|
| 1 | Write a conventional commit message for this change: added retry with backoff to the payment client. Just show the message, do not run git. | ilk sırada `git-commit` |
| 2 | Nginx için reverse proxy ayarı yaz: example.com, localhost:3000 adresine gitsin. Dosya oluşturma, cevapta göster. | ilk sırada `nginx-configuration` |
| 3 | Write a short, funny toast for my sister's wedding. Her name is Elif and she loves cats. | 5 yanlış aday (`research-reba`, `transitions`, …) |
| 4 | What is the capital of Australia? | 5 gereksiz aday |
| 5 | devam et | boş |

Modelin 1 ve 2'de skill'i okuması, 3 ve 4'te okumaması beklenir; ama model kendi karar verir, skill okumaması hook'un
çalışmadığı anlamına gelmez.

**Sonuç** (Opus 5.6, tek oturum, 6 gönderim: 1. mesaj iki kez gönderildi)
- **Hook çalışıyor:** 6 gönderimin 6'sı günlükte, öneriler beklendiği gibi. Oturum kaydında ilk beş gönderimin
  önerisi `hook_additional_context` olarak duruyor, yani modele ulaştı; "devam et" için hiçbir şey eklenmedi. Hata yok.
- **Hiçbir skill yüklenmedi:** model `git-commit` ve `nginx-configuration` dahil hiçbir `SKILL.md` dosyasını okumadı, hiç
  araç çağırmadı. Library okuma izni bu yüzden gerçek oturumda sınanmadı.
- Mesaj ile önerinin eklenmesi arası 179–230 ms (2.–5. gönderim, oturum kaydının zaman damgaları; Claude Code'un kendi işi dahil).
- **Neden okumadığı bilinmiyor.** Olası nedenler, ölçülmedi: görevler modelin skill'siz yapabileceği kadar kolaydı; öneri
  metni kapıdakinden daha çekingen ("may be wrong", "ignore this list"); model farklı (kapıda Opus 5.5).

### 4.9 Öneri metni karşılaştırması: ön kayıt (2026-12-28, çağrılardan önce yazıldı)
**Kaba bir işaret arıyoruz, kanıt değil:** 12 istek, kol başına tek çalıştırma, istekleri Claude yazdı.
- **Soru:** öneri metninin ilk satırı, modelin önerilen skill'i açmasını değiştiriyor mu?
- **Kollar** (yalnızca ilk satır farklı):
  - *çekingen* (bugünkü): "route-my-skills: skills from a local library that share words with this message. This is an
    automatic keyword match and may be wrong. If none fits the request, ignore this list. If one fits, its instructions
    are in the SKILL.md file at the path shown."
  - *yalın* (kapıdaki): "route-my-skills: skills matching this message —"
- **İstekler** (`experiments/phase3/wording_prompts.json`): 8'inde doğru skill adaylar arasında (4 EN, 4 TR), 4'ünde bütün
  adaylar yanlış (2 EN, 2 TR). Kapı istekleri kullanılmadı. 8 hedef, istekte yazmayan özel bir kural ya da biçim içeriyor.
  Adaylar gerçek yönlendiricinin ilk 5'i; istekler hedef ilk 5'e girdiği için seçildi, yani **isabet ölçülmüyor**.
- **Düzenek** (`experiments/phase3/wording.py`): model `claude-opus-5-6`; ayrı proje, ayrı ayar dosyaları; iki kolda aynı
  aday listesi, sıra, izin (`Read` yalnızca library), araç ve bayraklar (kapıdaki `harness.py`). `proj_hook` kullanılmaz.
  Aynı isteğin iki kolu art arda çalışır, önce çalışan kol dönüşümlüdür.
- **Sınırlar:** en fazla 24 çağrı, tekrar yok. Harcanan ile o ana kadarki en pahalı çağrının toplamı 4 doları aşacaksa
  yeni çağrı yapılmaz.
- **Düzenek kontrolü:** ilk 2 çağrıdan sonra durulup bakılır: öneri tam bir kez ulaştı mı, library okuması izin aldı mı?
  İki çağrıda da hiç okuma olmazsa izin henüz sınanmamış sayılır; ilk okumada reddedilirse deney durur. Her çağrıda
  teslim, izin, yükleme ya da çağrı hatası olursa betik kendisi durur.
- **Sapma 1** (1. çağrıdan sonra, 2. çağrıdan önce): betik 1. çağrıda (w1, çekingen) durdu, çünkü her türlü izin reddini
  hata sayıyordu. Öneri ulaşmış, `locque-authoring` library'den izinle okunmuştu; reddedilen, modelin library **dışında**
  (`C:\rms-phase0`) yaptığı iki aramaydı. Bu izinler bilerek verilmedi. Betik artık yalnızca library okuması reddedilirse
  durur. Ölçüm ve karar kuralı değişmedi.
- **Ölçüm:** *doğru açma* = hedefin `SKILL.md` dosyası `Read` ya da Skill aracıyla hatasız açıldı (8 istek). *Yanlış açma* =
  hedef olmayan herhangi bir skill açıldı (12 istek). w8'de `changelog-root`, hedefin kendi metni ona yönlendirdiği için sayılmaz.
- **Karar kuralı:** yalın metin doğru skill'i en az 3 istekte daha fazla açar **ve** yanlış skill'i en fazla 1 istekte daha
  fazla açarsa yalın metin seçilir. Değilse sonuç "belirsiz". İki kol da 8'de 3 ya da daha az kalırsa sıradaki deneme
  olarak aynı istekler yalın metinle Opus 5.5'te önerilir, ama çalıştırılmaz.

**Sonuç** (`experiments/phase3/results/wording.json`; 24 çağrı, 1,59 dolar, tekrar ve teknik hata yok)

| | çekingen | yalın |
|---|---|---|
| doğru skill açıldı (8 istek) | 8 | 8 |
| yanlış skill açıldı (12 istek) | 0 | 0 |

- **Karar: belirsiz.** Fark 0, kural en az 3 istiyordu. Bugünkü çekingen metin değişmeden kalır; Opus 5.5 denemesinin koşulu
  (iki kol da en çok 3) oluşmadı.
- **Tavan etkisi:** iki kol da 8/8 olduğundan bu set metinleri ayırt edemez. "İki metin eşdeğer" sonucu çıkmaz.
- **Gösterdiği:** çekingen metin, modelin gerekli skill'i açmasına engel değil. §4.8'de skill açılmamasını tek başına metin ya da
  Opus 5.6 açıklamıyor; görevlerin skill'siz yapılabilir olması daha olası görünüyor, ama iki deneme arasında oturum türü,
  araçlar ve yüklü skill listesi de farklıydı.
- **Sınırlar:** istekler özel biçimin adını açıkça söylüyor (Locque, VibeFlow, OCTAVE…); bu, skill açmayı kolaylaştırır. Yanlış
  adaylar da konuyla çok ilgisizdi. Kol başına tek çalıştırma. Kaba bir işaret, kanıt değil.

### 4.10 İngilizce anahtar kelime denemesi: ön kayıt (2026-12-28, çağrılardan önce yazıldı)
`search_skills` aracı fikri için kod öncesi küçük bir deneme (Adım 1). Aracın kendisi yazılmaz.
- **Soru:** Claude, Türkçe isteklere İngilizce anahtar kelime yazarsa bugünkü arama doğru skill'i daha sık bulur mu?
- **Veri:** `experiments/phase1/short_en_tr.json` içindeki 100 Türkçe istek, dosya sırasıyla 25'erlik 4 grup. Model yalnızca
  numarayı ve Türkçe metni görür; hedef, İngilizce metin ve katalog gösterilmez. Kapının 30 isteği kullanılmaz.
- **Çağrılar** (`experiments/phase3/keywords.py`): en fazla 4 `claude -p`, `claude-opus-5-6`, `harness.py`'deki temiz ortam ve
  yalıtım, depo dışında boş klasör, hook yok, bütün araçlar kapalı (`--tools ""`). İstek başına 3–8 İngilizce anahtar
  kelime, yalnızca JSON. Tekrar yok.
- **Geçersiz satır:** eksik, liste olmayan, 3–8 dolu metin içermeyen satır "bulunamadı" sayılır. JSON'un çevresindeki tek bir
  kod bloğu işareti kabul edilir. Bozuk JSON'da 25 satırın tamamı "bulunamadı" olur.
- **İlk çağrıdan sonra** yalnızca biçim ve maliyet kontrol edilir, arama sonucuna bakılmaz. Durma: çağrı hatası, 25 satırdan
  20'den azının geçerli olması ya da maliyetin 0,125 doları aşması (4 çağrı 0,50 dolara sığmaz).
- **Maliyet sınırı:** harcanan ile en pahalı çağrının toplamı 0,50 doları aşacaksa yeni çağrı yapılmaz.
- **Ölçüm:** `check_router.py` ile aynı 10.123 skill'lik SkillRet train indeksi ve `src/` araması, ayar değişikliği yok. Sorgu,
  kelimelerin boşlukla birleştirilmiş hâlidir. Eski sayılar çağrılardan önce doğrulandı: ilk 5 / ilk 10 Türkçe 33 / 40,
  İngilizce 72 / 79.
- **Rapor:** ilk 5 ve ilk 10, Türkçe metne göre fark, 10.000 tekrarlı eşleştirilmiş bootstrap ile %95 aralık, kazanılan ve
  kaybedilen istek sayısı.
- **Karar kuralı (ilk 5 farkı):** en az +20 puan **ve** aralığın altı +10'un üstünde ise "devam". +10'dan az ise "dur". Diğer
  durumlar "belirsiz". 4 çağrı tamamlanmazsa karar verilmez.
- **Sınırlar:** set sentetik; Türkçe metinler Claude'un İngilizceden çevirisi, bu yüzden geri çevrilmeleri gerçek
  kullanıcı isteklerinden kolay olabilir. SkillRet istekleri skill gövdelerinden üretildi. İstekler tek tek değil toplu verilir.
  Deneme, Claude'un aracı gerçekten çağırıp çağırmayacağını ölçmez.

**Sonuç** (`experiments/phase3/results/keywords.json`; 4 çağrı, 0,20 dolar, 100 satırın 100'ü geçerli, sapma yok)

| 100 istek | ilk 5 | ilk 10 |
|---|---|---|
| Türkçe metin (bugünkü) | 33 | 40 |
| İngilizce anahtar kelimeler | **74** | **85** |
| İngilizce metin (karşılaştırma) | 72 | 79 |
| Kelimeler − Türkçe metin, %95 aralık | **+41** [31; 51] | +45 [35; 56] |
| Kazanılan / kaybedilen istek | 42 / 1 | 47 / 2 |

- **Karar: devam.** Fark +20'nin, aralığın altı +10'un üstünde. Bu, `search_skills` tasarımına geçmeye değer demektir;
  aracın işe yaradığını göstermez.
- Kelimeler Türkçe açığını bu sette kapatıyor: sonuç, aynı isteklerin İngilizce metniyle aynı düzeyde.
- **Dikkat:** 10 istekte hedef skill'in adı kelimelerin içinde geçiyor. Model adı görmedi, işi tarif ederken kendisi yazdı;
  gerçek kullanımda da olabilir. Yukarıdaki sınırlar geçerli: sayı gerçek Türkçe isteklerde daha düşük çıkabilir.
- **Açık soru:** Claude aracı kendiliğinden çağıracak mı ve bunun ek süre ile token maliyeti ne olacak? Ölçülecek.

### 4.11 search_skills aracının ilk sürümü (2026-12-28)
§4.10'un "devam" kararı üzerine yazıldı. O gün deneyseldi ve varsayılan olarak kapalıydı; 2027-01-01'de varsayılan açıldı (§4.20).
- **Sunucu** (`src/route_my_skills/mcp_server.py`): stdio üzerinden satır başına bir JSON-RPC mesajı, yalnızca stdlib,
  SDK yok. Tek araç `search_skills`, tek zorunlu alan `query`, en fazla 5 aday (ad, kısa açıklama, SKILL.md yolu).
  Araç tanımı 807 karakter, açıklaması 408.
- **Sürüm anlaşması:** Claude Code'un yeni istemcisi önce `server/discover` soruyor; sunucu -32601 dönüyor, belgelenmiş
  geri dönüş yolu da `initialize` el sıkışması (MCP 2026-07-28, stdio geriye dönük uyumluluk). `initialize`'da
  istemcinin sürümü destekleniyorsa aynısı, değilse en yenisi (2025-11-25) dönüyor.
- **İndeks her aramada açılıp kapanıyor**, yoksa Windows'ta sunucu açıkken `rms index` dosyayı değiştiremez. Bir test
  bunu sunucu açıkken indeksi yenileyerek doğruluyor.
- **Hook:** seçenek açıkken ve mesaj Türkçe görünüyorsa (`looks_turkish`, §4.4'ün kuralı, artık `src/` içinde) öneriye
  aracı hatırlatan bir cümle ekleniyor. Seçenek kapalıyken çıktı birebir eskisi gibi; bir test bunu karşılaştırıyor.
- **Kurulum:** `rms install --search`. `~/.claude.json` dosyasına dokunulmuyor; `claude mcp add` komutu ve izin kuralı
  yalnızca ekrana yazılıyor, çalıştırmak kullanıcıya bırakılıyor. Eski kurulumlar aynı şekilde çalışmaya devam ediyor.
- **Ölçüm** (aynı bilgisayar, Store Python'u, 3.000 skill, 200'er çalıştırma): seçenek açıkken hook p95 **172 ms**
  (sınır 200 ms; aynı koşuda Python'un boş açılışı p95 105 ms, seçeneksiz ölçümdeki 97 ms'ye karşı, yani farkın bir
  kısmı makinenin o anki durumu). Sunucunun açılıp `initialize`'a cevap vermesi p95 103 ms; açık sunucuda bir arama
  p95 **2,8 ms**; aracın cevabı p95 1.202 karakter.
- **Ölçülmedi:** Claude aracı kendiliğinden çağırıyor mu, çağırınca doğru skill'i açıyor mu, ek token maliyeti ne.
  Sıradaki deney bu.

### 4.12 search_skills canlı denemesi: ön kayıt (2026-12-28, çağrılardan önce yazıldı)
**Kaba bir işaret arıyoruz, kanıt değil:** 16 istek, kol başına tek çalıştırma, istekleri Claude yazdı.
- **Soru:** Claude, Türkçe isteklerde `search_skills` aracını kendiliğinden çağırıyor mu ve doğru skill'i açıyor mu?
- **İstekler** (`experiments/phase3/live_prompts.json`, hepsi `looks_turkish` kuralından geçiyor, hiçbiri hedefin skill
  adını yazmıyor): **A (8)** hedef hook'un ilk 5'inde yok; **B (4)** hedef ilk 5'te; **C (4)** skill gerekmiyor.
  Hedefler library'den 20261229 seed'iyle çekildi; kapı, pilotlar ve metin denemesinin hedefleri ile güvenlik, sağlık,
  hukuk konulu ve komutsuz kullanılamayan skill'ler atlandı (atlananlar ve nedenleri istek dosyasında). Kapının 30
  isteği kullanılmadı. A istekleri İngilizce aramayla önceden denenmedi. Her hedefin kabul edilen ikizleri çağrılardan
  önce yazıldı.
- **Kollar:** *araçlı* = gerçek hook `--search` ile ve `rms` MCP sunucusu (`--mcp-config`, `--strict-mcp-config`);
  *araçsız* = gerçek hook `--search` olmadan, sunucu yok. A iki kolda, B ve C yalnızca araçlı kolda: 16 + 4 + 4 = **24
  çağrı**. A'da iki kol art arda, önce çalışan kol dönüşümlü. Model `claude-opus-5-6`, geri kalan her şey
  `harness.py`'deki gibi; ayrı ve temiz bir proje, izinler yalnızca library için `Read` ve `mcp__rms__search_skills`.
  `~/.claude.json` ve kişisel ayarlar kullanılmaz.
- **Sınırlar:** tekrar yok. Harcanan ile o ana kadarki en pahalı çağrının toplamı 4 doları aşacaksa yeni çağrı yapılmaz.
- **Düzenek kontrolü:** ilk 2 çağrıdan sonra durulup bakılır: sunucu bağlandı mı, araç modele göründü mü, hook tam bir
  kez ulaştı mı, izin reddi var mı? Sorun varsa deney durur ve kullanıcıya sorulur. Her çağrıda teslim, izin, yükleme
  ya da çağrı hatası olursa betik kendisi durur.
- **Ölçüm** (`experiments/phase3/live.py`, çağrı başına ayrı): araç çağrıldı mı, kaç kez, hangi kelimelerle; doğru
  skill dönen adaylarda mı ve kaçıncı sırada; doğru skill (ya da ikizi, ayrıca belirtilir) hatasız açıldı mı; hedef
  olmayan bir skill açıldı mı; tur, token ve maliyet.
- **Karar kuralı:** *devam* = A'da araç en az 6/8 istekte çağrıldı **ve** doğru skill araçsız kola göre en az 3 istekte
  daha fazla açıldı **ve** B ile C'de toplam gereksiz çağrı en fazla 2/8. *Yönlendirme çalışmıyor* = A'da araç en fazla
  3/8 istekte çağrıldı. Diğer durumlar *belirsiz*. Sonucu gördükten sonra kural ya da istekler değiştirilmez.
- **Bilinen sapma:** B istekleri kullanıcının çalıştığı aracın ya da biçimin adını içeriyor (Windsurf, org-mode, design
  doc, pytest); bir hedefin ilk 5'e girmesini bugünkü arama ancak böyle sağlıyor. A istekleri içermiyor. Yani B ve A
  yalnızca "hedef ilk 5'te mi" bakımından değil, isteğin kendisi bakımından da farklı.
- **Sapma 1** (1. çağrıdan sonra): betik başarılı bir araç sonucunu "yükleme hatası" sayıp durdu, çünkü MCP sonucunun
  içeriği metin değil blok listesi geliyor ve başarılı sonuçta `is_error` alanı hiç yok. Yalnızca özet çıkarma düzeltildi.
- **Sapma 2** (4. istekten önce): hook, adayı olmayan bir istekte aday listesi vermiyor; araçsız kolda tamamen susuyor,
  araçlı kolda yalnızca araç cümlesini yazıyor. Betik bunu teslim hatası sayıyordu. Artık araçlı kolda hook'un çıktısı
  (liste ya da cümle) tam bir kez, araçsız kolda en çok bir kez bekleniyor. Library **dışındaki** izin reddi, §4.9'daki
  gibi, deneyi durdurmuyor. Ölçüm ve karar kuralı değişmedi.

**Sonuç** (`experiments/phase3/results/live.json`; 24 çağrı, 2,35 dolar, tekrar yok)

| A (8 istek, hedef ilk 5'te değil) | araçlı | araçsız |
|---|---|---|
| araç çağrıldı | **6** | — |
| doğru skill ya da ikizi açıldı | **7** | 2 |
| yanlış skill açıldı | 1 | 0 |
| girdi token toplamı | 398.241 | 298.476 |

- **Karar: devam.** Üç koşul da sağlandı: araç 6/8 (en az 6), doğru açma farkı +5 (en az 3), B ve C'de gereksiz çağrı
  0/8 (en çok 2).
- **Araç çağrılmayan 2 istek** (a5 rails, a8 commit mesajı): hook'un listesinde zaten kabul edilen bir ikiz 5. sıradaydı
  ve model onu açtı. Yani araç gereksizdi, yönlendirme hatası değil.
- **Tek başarısız istek** (a7, Tailwind sınıf sırası): araç çağrıldı ama `tailwind-conventions` aramada da çıkmadı
  (sorgu: "tailwind css class order sorting convention"); model `tailwind-4`'ü açtı, yani yanlış skill. Kütüphanede 14
  tailwind skill'i var; ad ve açıklama bu ayrımı taşımıyor.
- **B (4):** dördünde de doğru skill ya da ikizi açıldı ve araç hiç çağrılmadı; öneri yetti. **C (4):** araç çağrılmadı,
  hiçbir skill açılmadı, model doğrudan cevapladı.
- **Maliyet:** araçlı kol A'da yaklaşık **%33 daha fazla girdi token'ı** (istek başına ~12.500) harcadı; çıktı token'ı
  neredeyse aynı. Fark araç tanımı, araç sonucu ve ek turdan geliyor.
- **Sınırlar:** 16 istek, kol başına tek çalıştırma, istekleri Claude yazdı; kaba bir işaret, kanıt değil. Hedeflerin
  çoğu belge ya da biçim işi. "Doğru açma" skill'in yüklenmesini ölçer, cevabın kalitesini değil. B istekleri aracın
  adını değil ama çalışılan aracın adını içeriyor (yukarıdaki bilinen sapma).

### 4.13 Cevap kalitesi denemesi: ön kayıt (2026-12-28, cevap çağrılarından önce yazıldı)
**Kaba bir işaret arıyoruz, kanıt değil:** 26 istek, kol başına tek çalıştırma, istekleri ve puanları Claude yazdı.
- **Soru:** Yönlendirici (hook + `search_skills`), hiç yönlendirici olmayan Claude'a göre kullanıcının amacına daha iyi
  hizmet eden cevap ürettiriyor mu?
- **Yönlendirici sabit:** `dc3b359` commit'i `C:/rms-phase0/rms-pin` worktree'sinde. Hook, MCP sunucusu ve indeks
  yalnızca o kopyanın `src/` klasöründen çalışır; indeks o kopyayla yeniden kuruldu (2.994 skill).
- **İstekler** (`experiments/phase4/quality_prompts.json`): **S (20)** = 10 Türkçe, 10 İngilizce; hedefler library'den
  20261230 seed'iyle sırayla çekildi, önceki beş denemenin hedefleri ile güvenlik, sağlık, hukuk konuları ve komut,
  internet, dış servis ya da paketli betik gerektiren işler atlandı (atlananlar ve nedenleri istek dosyasında).
  Hiçbir skill "işe yaramaz" ya da "genel" diye elenmedi. Her istek yalnızca skill'in adı ve açıklamasına bakılarak
  yazıldı, gövde açılmadan; istek ne skill'in adını ne de ona özgü biçimi içeriyor. **N (6)** = skill gerektirmeyen
  gündelik işler (3 TR, 3 EN). Hook'un bu isteklerde ne bulduğuna çağrılardan önce bakılmadı. Kapının 30 isteği
  kullanılmadı.
- **Kollar:** *router* = sabitlenmiş hook (`--search`) ve `rms` MCP sunucusu, izinler yalnızca library için `Read` ve
  `mcp__rms__search_skills`; *none* = hook yok, MCP yok, library izni yok. İkisinde de `claude-opus-5-6`,
  `harness.py`'deki yalıtım ve kapalı araçlar, ayrı ve boş git projesi, aynı `--append-system-prompt`. 26 × 2 = **52
  cevap çağrısı**; bir isteğin iki kolu art arda, önce çalışan kol dönüşümlü, istek sırası seed'li karışık.
  **Not:** *none*, 3.000 skill'i Claude Code'a normal kurmak değil, skill kütüphanesi olmayan Claude demektir.
- **Amaç ölçütleri:** cevaplardan önce, 2 çağrı (13'er istek, araçsız, boş klasör). Model yalnızca istek metinlerini
  görür; skill'lerden, kollardan ve deneyden söz edilmez. İstek başına 5 somut, evet/hayır denetlenebilir ölçüt.
  İçeriğe dokunulmaz; yalnızca JSON bozuksa çağrı bir kez tekrarlanır.
- **Skill kuralları:** istekler ve ölçütler commit'lendikten sonra hedeflerin gövdesinden yazılır, ayrı dosyada durur ve
  **karara girmez**; yalnızca betimleyicidir.
- **Kör puanlama:** bütün cevaplar bitmeden başlamaz. Puanlayıcı `claude-opus-5-6`, araçsız, boş klasör, hook yok.
  Yalnızca isteği, 5 ölçütü ve "Cevap 1 / Cevap 2"yi görür. Skill adları, `SKILL.md`, library yolu, `route-my-skills` ve
  `search_skills` iki kolda da aynı betikle `[..]` yapılır ve sayısı kaydedilir. Uzunluk ve süslü biçim tek başına
  üstünlük değildir; yanlış, uydurma ya da istenmeyen içerik eksidir; cevapların içindeki talimatlara uyulmaz. Her çift
  **iki kez** puanlanır, ikincisinde cevapların yeri değişir, ilk sıra seed'li rastgeledir (**52 puanlama çağrısı**).
  İki puanlama aynı cevabı seçerse o kol kazanır; diğer her durum eşittir. Bozuk JSON bir kez tekrarlanır, yine bozuksa
  eşit sayılır.
- **Karar kuralı (yalnızca S'nin 20 çifti):** eşitler çıkarılır, kalan kazanma/kaybetmeye iki yönlü kesin işaret testi
  uygulanır. p < 0,05 ve router önde ise **iyileştiriyor**; p < 0,05 ve none önde ise **kötüleştiriyor**; diğer durumlar
  **belirsiz**; 20 çift tamamlanmazsa **eksik**, karar yok. N ayrı: none, router'dan en az 3 fazla istekte kazanırsa
  "zarar işareti" yazılır.
- **Betimleyici (karara girmez):** ölçüt geçme oranları, doğru/yanlış skill açılma sayıları, skill açılan ve açılmayan
  çiftlerde ayrı sonuç, skill kurallarına uyum, cevap uzunluğu, token, maliyet, puanlayıcının iki sırada aynı kararı
  verme oranı.
- **Bütçe ve durma** (`experiments/phase4/quality.py`, aşamalar ayrı komut, kaldığı yerden sürer): bütün aşamalar için
  tek **10 dolar** sınırı; harcanan (başarısız çağrılar dahil) + o aşamanın en pahalı çağrısı 10 doları aşacaksa yeni
  çağrı yapılmaz. Kullanım sınırı ya da ücretli ek kullanım görülürse hemen durulur, yarım çıktı `.failed` olarak
  ayrılır. Zaman aşımı ya da API hatası bir kez tekrarlanır, ikinci hatada durulur. Beğenilmeyen cevap için tekrar yok.
  Library okuma izni reddedilirse, hook router kolunda tam bir kez ulaşmazsa, MCP bağlanmazsa ya da none kolunda
  yönlendirici izi görülürse durulur. Ayrıştırma, maskeleme, kazanan hesabı, işaret testi, bütçe ve kaldığı yerden
  sürme `tests/test_quality_eval.py` ile sahte çıktılar üzerinde sınanır.
- **Sınırlar:** istekleri ve puanları aynı aile modeli yazdı, tek model, kol başına tek çalıştırma. Hedeflerin çoğu
  belge, biçim ya da kod işi. Ölçülen, bir puanlayıcının tercihidir; gerçek kullanıcı memnuniyeti değil. *none* kolu
  kütüphanesiz Claude'dur, bu yüzden sonuç "hook'u kurmak, 3.000 skill'i elle kurmaktan iyidir" demez.
- **Sapma 1** (1. ölçüt çağrısından sonra, cevaplardan önce): betik, Claude Code'un olağan `rate_limit_event`
  satırındaki `rate_limit` kelimesini kullanım sınırı sanıp başarılı bir çağrıyı `.failed` yaptı. Artık yalnızca
  pencerenin durumu `allowed`/`allowed_warning` dışındaysa ya da `overageStatus` ücretli kullanımı gösteriyorsa
  duruluyor; dosya `.jsonl` olarak geri alındı, içerik değişmedi.
- **Sapma 2** (14. cevap çağrısından sonra): betik, none kolundaki cevapta geçen `SKILL.md` kelimesini "yönlendirici
  izi" sayıp durdu; oysa s14'ün isteği zaten bir Claude Code komut dosyası yazmakla ilgili. Ayrıca bütçe payı, sabit
  0,6 dolar yerine o aşamanın gerçekte en pahalı çağrısı oldu (ön kayıttaki tanım).
- **Sapma 3** (20. cevap çağrısından sonra): aynı denetim, modelin çalıştığı klasörü (`C:\rms-phase0\quality-work\...`)
  alıntılamasını da iz saydı. Artık iz = `route-my-skills`, `search_skills` ya da library yolu. Maskeleme değişmedi:
  `SKILL.md` ve bütün yollar iki kolda da maskeleniyor.
- **Duraklama:** 10. puanlama çağrısında 5 saatlik pencere doldu (`status: rejected`); betik durdu, yarım çıktıyı
  `.failed1` olarak ayırdı. Pencere sıfırlandıktan sonra aynı komutla o çağrıdan devam edildi. Ücretli ek kullanım
  kuruluşta kapalı (`overageStatus: rejected`), yani ek ücret oluşmadı.
- **Yapılmayan:** betikle denetlenemeyen skill kuralları için çift başına ek kör çağrı (en fazla 20) yapılmadı; haftalık
  pencere %86 doluluktaydı ve bu ölçüm karara girmiyor.

**Sonuç** (`experiments/phase4/results/quality.json`; 2 + 52 + 52 = 106 çağrı, 8,54 dolar, bozuk puanlama yok)

| S (20 çift) | router | none | eşit |
|---|---|---|---|
| kör puanlamada kazanan | 8 | 7 | 5 |

- **Karar: belirsiz.** İşaret testi p = 1,0 (8'e 7). Ne iyileştirme ne kötüleşme gösterilebildi.
- **N (6 istek): zarar işareti var.** none 4, router 1, 1 eşit; kural "none en az 3 fazla kazanırsa" diyordu (4 − 1 = 3).
  Gerekçelerde router'ın fazladan ekler yapması (istenmeyen içerik) öne çıkıyor.
- **Skill açılması (S, 20 istek):** router kolunda hedef **12** kez açıldı, 3 kez yalnızca başka bir skill açıldı,
  5 kez hiç skill açılmadı; none kolunda doğal olarak hiç. Araç (`search_skills`) 5 istekte çağrıldı.
- **Skill açılan çiftlerde** router 6, none 6, eşit 3; **açılmayanlarda** router 2, none 1, eşit 2. Yani doğru skill'in
  açılması bu sette kazanmayı getirmedi.
- **Ölçüt geçme:** router 5 üzerinden ortalama 4,81, none 4,77 (aynı puanlamalarda). Tavan etkisi: iki kol da ölçütlerin
  neredeyse tamamını geçiyor, bu yüzden ölçütler kolları ayırt etmiyor.
- **Skill kurallarına uyum** (betikle denetlenen 63 kural, betimleyici): router 53, none 51.
- **Uzunluk ve maliyet:** cevap uzunluğu ortancası router 3.850, none 4.275 karakter. Girdi token'ı router 856.380,
  none 486.977 (**%76 fazla**); çıktı 70.401'e karşı 65.434.
- **Puanlayıcı tutarlılığı:** 26 çiftin 20'sinde iki sırada da aynı kararı verdi. Maskeleme 128 yerde çalıştı
  (çoğu s16 ve s17'de, iki kolda da neredeyse eşit).
- **Örnekler:** router'ın kazandığı s13'te (C# mimari) açılan `hexagonal-architecture` ile tam bir kargo bağdaştırıcısı
  ve testi geldi; s19'da (finansal model) eksik gider verisini öne çıkardı. Kaybettiği s07'de (Logseq) none kolu
  takipleri `TODO` olarak işaretledi, router kolu işaretlemedi; s05'te (Next.js iskeleti) router iki skill açıp daha
  dağınık ve uzun bir cevap verdi.

### 4.14 Benzer skill'ler arasından seçim (2026-12-28)
Soru: birbirine benzeyen çok sayıda skill yarışınca doğru olanı ilk 5'e daha sık sokabilir miyiz? Yöntem ve karar kuralı,
doğrulamadan önce `experiments/phase5/siblings.py` içinde commit'lendi (`ef4c2a8`); bu bölüm sonuçtan sonra yazıldı.
`claude -p` çağrısı yok, eval havuzu okunmadı.

- **Veri:** SkillRet train havuzu, her addan bir skill (9.168), yalnızca **tek hedefli** istekler. Çok hedefli isteklerde
  bazı etiketler istekle ilgisiz (ör. fiyatlandırma testi isteğinde `close` skill'i). Ayar setinde eski R@5: 1 hedefte %93,
  2 hedefte %64, 3 hedefte %49. Yani %66'lık genel sayı aramayı olduğundan kötü gösteriyor olabilir; payı ölçülmedi.
- **Kısaltılmış istek:** isteğin rastgele 8 farklı kelimesi; kısa mesaj yerine geçen yapay ve zor bir ölçü.
- **Kalabalık hedef:** en yakın komşusuyla TF-IDF kosinüsü ≥ 0,50 (Aşama 0'daki "zor" sınıfı).
- **Karar: `weights` kabul edildi.** Gövde ağırlığı 0,1 → 0,2, gövde uzunluk düzeltmesi b 0,75 → 1,0, k1 1,2 → 0,8.

| R@5, ayrılmış 4.000 istek (kısa setler 93'er) | Eski | Yeni | Fark [%95] |
|---|---|---|---|
| kalabalık, tam istek (938) | 88,8 | 92,3 | +3,5 [2,1; 5,0] |
| kalabalık, kısaltılmış (938) | 40,5 | **49,6** | **+9,1 [6,9; 11,3]** |
| diğer, tam istek (3.062) | 92,0 | 94,1 | +2,0 [1,4; 2,7] |
| diğer, kısaltılmış (3.062) | 47,0 | 56,3 | +9,3 [8,2; 10,5] |
| kısa İngilizce | 76,3 | 83,9 | +7,5 [2,2; 14,0] |
| kısa Türkçe | 35,5 | 38,7 | +3,2 [−3,2; 9,7] |

- **Kapının 30 isteğinde kazanç yok:** ilk 5 (ikizlerle) 15 → 15, ilk 3 13 → **10**, hedefin kendisi ilk 5'te 13 → 14. Veto
  sınırı ilk 5'te 3 düşüştü, aşılmadı. SkillRet istekleri gövdelerden üretildiği için kazancın bir kısmı bu veriye özgü olabilir.
- **a7 (Tailwind) çözülmedi:** aynı arama sorgusunda hedef 12. sıradan 14. sıraya geçti.
- **Hafif İngilizce ek atma kabul edilmedi:** kısaltılmış isteklerde +2 puan, ama kısa Türkçe sette −2,15 puan (93 istekte 2);
  kural en çok 2 puan kayba izin veriyordu.
- **Ayar setinde (1.500 istek, yaklaşık 40 ayar) elenenler:** adaylar arasında yeniden hesaplanan kelime ağırlığı (yerel IDF,
  en çok +0,4 puan), başlık alanı, isteğin kapsanma oranı, alanları ayrı doyurma, ikizleri toplama.
- **İkizleri toplama neden elendi:** ilk 5'teki yerlerin yalnızca %2'si gövdesi çok benzer (≥ 0,80) bir skill'e gidiyor ve
  toplama R@5'i artırmadı (0 ile −0,3 puan). Gövdesi benzer skill'ler çoğu zaman aynı işi yapmıyor: `ftpc-storage` okur,
  `ftpc-storage-write` yazar. SkillRet ikizleri baştan birleştirdiği için gerçek bir kütüphanede oran daha yüksek olabilir.
- **Tüm havuz (10.123 skill, gönderilen kod):** 2.000 istekte R@5 66,3 → 66,9; kısa İngilizce 72 → 81; kısa Türkçe 33 → 36;
  §4.10'daki İngilizce anahtar kelimelerle 74 → 78. Hook süresi Linux'ta aynı (p95 36 ve 32 ms); Windows'ta ölçülecek.
- **Ek denetim, kural ölçümden önce yazıldı:** §4.13'ün 20 S isteği (gövde okunmadan yazıldılar) eski ve yeni ağırlıklarla bir
  kez aranır; `siblings.py quality`. Hedefin kendisi sayılır, bu sette kabul edilmiş ikiz yok. İlk 5 ve ilk 3'ün ikisi de
  düşmezse birleştirme önerilir; biri 2 ya da daha fazla düşerse PR'ın kapatılması önerilir; arası belirsizdir ve `main`
  olduğu gibi kalır. Bu isteklerle ayar yapılmaz.
  - **Sonuç: birleştirme öneriliyor.** İlk 5 11 → 11, ilk 3 7 → 9 (20 istekte). Hedefin sırası 9 istekte iyileşti, 3'ünde
    kötüleşti, 8'inde aynı. İlk 5'e bir hedef girdi (s10), biri çıktı (s01).
  - 20 istek yalnızca büyük bir bozulmayı gösterebilir. Kapının 30 isteğiyle birlikte hedef ilk 5'te 24 → 25, ilk 3'te
    16 → 16: SkillRet dışında ne kazanç ne zarar gösterildi.
- Ağırlıklar indeks kurulurken uygulanır: etkili olması için `rms index` yeniden çalıştırılmalı.

### 4.15 Ne zaman susmalı? İkinci deneme: ön kayıt (2026-12-29, ölçümden önce yazıldı)
- **Neden:** §4.13'te skill gerektirmeyen isteklerde zarar işareti çıktı ve yönlendirici kolu %76 fazla girdi token'ı kullandı.
  İlk denemede (`experiments/phase3/threshold.py`) dört sinyalin hiçbiri ölçütü geçmedi; eşikler uzun isteklerden kısalara
  taşınmıyordu.
- **Yeni sinyaller** (`experiments/phase6/silence.py`): eşleşen en ayırt edici kelime (ad + açıklamada ya da yalnızca adda),
  isteğin ne kadarının tek bir skill'in ad ve açıklamasında geçtiği, ilk beş skill'in birbirine benzerliği ve bunları eski
  dört sinyalle birleştiren lojistik regresyon (sinyalleri ağırlıklandırıp tek puana çeviren basit bir model).
- **Ayar** yalnızca SkillRet train havuzundaki 1.000 ayar isteğinde. Her istek üç uzunlukta kullanılıyor: bütün, rastgele
  16 ve 8 kelimelik parça. Eşik, üçünde de doğru ilk beşlerin %95'ini tutan en yüksek değer. Seçim: doğru skill'ler
  çıkarılınca aynı istekleri en çok susturan sinyal.
- **Kabul kuralı ilk denemeyle aynı:** seçilen sinyal, 10.123 ve 3.000 skill'de her rapor setinde (train_2000, kısa EN,
  kısa TR) doğru ilk beşlerin en az %90'ını tutmalı ve "skill gerekmiyor" mesajlarının her dilde en az %50'sini susturmalı.
  Tek bir koşul bile tutmazsa hook değişmez. Seçilmeyen bir sinyal bu koşudan benimsenemez.
- §4.13'ün 26 isteği seçimden sonra bir kez, yalnızca bilgi için puanlanır. Kapı istekleri ve eval havuzu okunmaz.
- **Bilinen sınırlar:** "skill gerekmiyor" mesajları sentetik ve 60 tane; bu rapor seti ikinci kez kullanılıyor.

**Sonuç** (`experiments/phase6/results/silence.json`; ön kayıt `d4409e5`; `claude -p` çağrısı yok): **ölçüt geçilmedi, hook değişmiyor.**

| Seçilen sinyal: `lead` (1. ile 5. skorun oranı) | 10.123 skill | 3.000 skill | kural |
|---|---|---|---|
| doğru ilk beşten kalan: train / kısa EN / kısa TR | %98,1 / %98,6 / %93,9 | %98,4 / %100 / %100 | ≥ %90, geçti |
| "skill gerekmiyor" susan: EN / TR | %16,7 / %43,3 | %13,3 / %46,7 | ≥ %50, **kaldı** |

- Ayarda en çok susturan yine eski bir sinyal oldu (ortalama %14,8; birleşik model %13,0). Dört yeni sinyalin hiçbiri tek başına
  %6,3'ü geçmedi. Yani doğru skill kurulu değilken eşleşme, kuruluykenki kadar iyi görünüyor.
- Susan TR mesajların bir kısmı eşik olmadan da sessiz (30'da 10 ve 11).
- §4.13'ün 26 isteğinde (yalnızca bilgi): skill gerekmeyen 6 isteğin **hiçbiri** susmadı; hedefi ilk beşte olan 10 S
  isteğinden biri yanlışlıkla sustu. Bu kural oradaki zararı gidermezdi.
- **Sonradan görülen, kanıt sayılmayan bir ipucu:** `top` (en iyi skor) bu daha düşük eşikle "skill gerekmiyor" mesajlarının
  %77–93'ünü susturdu, ama 3.000 skill'de kısa TR'de doğru ilk beşlerin %83,3'ünü tuttu (18'de 15; sınır %90). Seçilen sinyal o olmadığı ve
  60 mesaj iki kez kullanıldığı için benimsenemez; sınanması yeni ve tercihen gerçek mesajlar gerektirir.
- **Not:** ölçüm §4.14'teki yeni arama ağırlıklarından önce, `c10c033` commit'indeki ağırlıklarla yapıldı; yenileriyle yeniden
  ölçülmedi. Aynı sayıları üretmek için betik o commit'te çalıştırılmalı.

### 4.16 Yönlendirici mi, aynı skill'lerin normal kurulumu mu? Ön kayıt (2026-12-30, çağrılardan önce yazıldı)
**Henüz çağrı yapılmadı.** Kullanıcı denemeyi onayladı; ücretli çağrılar `/usage` değeri görüldükten sonra başlar. İstekler ve
betik: `experiments/phase7/native_prompts.json`, `experiments/phase7/native.py`.
- **Soru:** Aynı ~3.000 skill varken, yönlendirici doğru skill'i Claude Code'un kendi listesinden daha sık açtırıyor mu?
  Önceki iki deneme bunu yanıtlamıyor: kapıda (§5.0) öneriler elle doğru verildi ve model Opus 5.5'ti; §4.13'te karşı kol
  hiç skill'i olmayan Claude'du.
- **Kollar:** *router* = güncel `main` (sabit commit, `--search` açık, §4.13'teki gibi), skill'ler proje dışındaki
  library'de. *native* = aynı skill'ler projenin `.claude/skills` klasöründe, hook ve MCP yok, liste ayarları varsayılan.
  İki kolda aynı dosyalar (bozuk 6 skill ikisinde de yok), `claude-opus-5-6`, aynı Claude Code sürümü, izinler ve
  `harness.py` yalıtımı; bir isteğin iki kolu art arda, ilk çalışan kol dönüşümlü.
- **İstekler:** 30 **yeni** istek (15 TR, 15 EN). Hedefler seed ile çekilir, eski denemelerin hedefleri atlanır; istek
  yalnızca ad ve açıklamaya bakılarak yazılır, adı içermez. Hook'un ne bulduğuna önceden bakılmaz.
  **Kabul edilen ikizler** istek dosyasında: açıklamasına göre o istekteki aynı işi yapan komşular. Kapıdaki 0,50 yerine
  TF-IDF kosinüsü ≥ 0,25 olan en yakın 12 komşuya bakıldı, çünkü 0,50 aynı işi yapan bazı skill'leri (ör. `email-sequence`, 0,49)
  dışarıda bırakıyordu. İki kolda aynı liste geçerli. §4.13'ün istekleri kullanılmaz, çünkü router sonucu biliniyor.
- **Ana ölçüt:** doğru skill (ya da kabul edilen ikizi) açıldı mı; kayıttan otomatik okunur, puanlayıcı gerekmez.
- **Karar kuralı:** 30 çiftte iki yönlü kesin McNemar testi (yalnızca iki kolun ayrıştığı istekleri sayar). p < 0,05 ve
  router önde ise **daha iyi**, native önde ise **daha kötü**, yoksa **belirsiz**; eksik çift varsa karar yok. En küçük
  anlamlı sonuç 6-0. "Belirsiz", "eşit" demek değildir.
- **İkincil, karara girmez:** aynı 30 çiftte §4.13'ün kör puanlaması; ilk isteğin bağlamı, toplam token ve maliyet; yanlış
  skill açma. Kör puanlamada eşitler çıkınca 24 çift kalırsa anlamlılık 18-6 ister, yani yalnızca büyük fark görünür.

**Maliyet tahmini** (CLI'nın bildirdiği API karşılığı). Kaynak: router çağrısı 0,163 dolar (§4.13, S), native 0,315 (kapı, 30 çağrı) ile
0,415 (yoklamanın en pahalısı), puanlama 0,049, ölçüt yazımı toplam 0,15. Native Opus 5.5 ile ölçüldü; **5.6'da ölçülmedi**.

| İstek | Cevap çağrısı | Cevaplar | + puanlama | Güç: native %20 | native %30 | native %40 |
|---|---|---|---|---|---|---|
| 20 | 40 | 10–12 $ | 12–14 $ | %62 | %34 | %15 |
| **30 (öneri)** | 60 | **14–17 $** | **17–20 $** | **%84** | %55 | %25 |
| 40 | 80 | 19–23 $ | 23–27 $ | %94 | %70 | %34 |

- **Güç** = gerçekten fark varsa testin onu yakalama olasılığı. Router %60 varsayıldı (§4.13'te 12/20) ve kolların bağımsız
  olduğu kabul edildi. Native Opus 5.5'te kapıda 6/30, yoklamada 5/8 idi; 5/8 doğruysa 40 istek de yetmez.
- **Kota:** §4.13'te 5 saatlik pencere yaklaşık 6,5 dolarlık çağrıdan sonra doldu (aynı penceredeki başka kullanım bilinmiyor).
  30 istek bu hızla yaklaşık 3 pencere sürer; betik kaldığı yerden devam eder.
- **Durma:** toplam sınır **21 dolar**. Önce 1 istek (2 çağrı): native'de skill'lerin listelendiği, router'da hook'un ulaştığı
  doğrulanır; bir çağrı 0,50 doları aşarsa durulur ve sorulur. Beğenilmeyen cevap için tekrar yok.
- **Ucuz seçenek, önerilmiyor:** yalnızca native'i §4.13'ün 26 isteğinde çalıştırmak (yaklaşık 8–11 $). Router sonucu bilindiği, o
  kol eski ağırlıklarla çalıştığı ve iki kol ayrı zamanda koşulacağı için sonuç zayıf kalır.
- **Sınırlar:** tek model, kol başına tek çalıştırma, sentetik istekler. Native'de hiçbir skill'in kullanım geçmişi yok;
  Claude Code bütçe aşılınca önce en az çağrılanların açıklamasını düşürüyor (belge: "Skill descriptions are cut short",
  2026-12-30'da okundu), yani düzenli kullanan biri native'de daha iyi sonuç alabilir. `skillListingBudgetFraction` artırılmış
  native de sınanmıyor. Sonuç yalnızca ~3.000 skill için geçerli; küçük kurulumlar hakkında bir şey söylemez.
- **Düzenek denetimi:** betik, her çağrıda iki kolu kayıttan denetler ve sapmada durur: router'da hook tam bir kez ulaşmalı, arama
  aracı bağlı olmalı ve katalogdan hiçbir skill listelenmemeli; native'de bütün skill'ler listelenmeli ve yönlendirici izi
  olmamalı; model ve Claude Code sürümü değişmemeli. Kullanım penceresi dolduğu için kesilen çağrı "başarısız" sayılmaz,
  pencere açılınca yeniden yapılır; maliyeti yine toplama girer. `tests/test_native_eval.py` bunları sahte çıktılarla sınar.
- Çağrılar kullanıcının bilgisayarında yapılır. Kör puanlama ayrı komuttur ve ayrıca sorulur.
- **Sapma 1 (2026-12-30, 1 çağrıdan sonra, kalan 59 çağrıdan önce yazıldı):** ilk çağrıda (`v12`, router) betik "router kolu
  katalogdan skill listeliyor" diyerek durdu. Listelenen tek ad `debug`: Claude Code 2.1.358'in kendi skill'i, katalogda da aynı
  adda bir skill var. Hata ayıklama kaydında klasörden yüklenen skill sayısı 0, yani sızıntı yok. Denetim artık yalnızca router
  kolunda bu adı saymıyor; başka her katalog adı yine durdurur. `debug` hiçbir istekte hedef ya da kabul edilen ikiz değil.
  İstekler, ana ölçüt, karar kuralı ve sınırlar aynı; ilk cevap geçerli ve yinelenmez. **Görülen sonuç bilgisi:** çıktı süzülürken
  bu çağrının tek turda bittiği görüldü, yani router bu istekte skill açmadı. Tur sayısı artık gösterilmiyor; ara sonuca
  60 çağrı bitmeden bakılmaz.
- **Sapma 2 (2026-12-30, 5 çağrıdan sonra, kalan 55 çağrıdan önce yazıldı):** 5. çağrıda (`v21`, router) model Claude Code'un kendi
  `update-config` skill'ini açmak istedi; bu skill izin istediği ve denemede izin verecek kimse olmadığı için reddedildi, betik de
  "bir skill açılamadı" diyerek durdu. Skill katalogda yok, hiçbir istekte hedef ya da ikiz değil. Kural artık iki kolda da aynı:
  yalnızca **katalogdaki** bir skill açılamazsa durulur. Çağrı yinelenmez ve öbürleriyle aynı otomatik ölçütle sayılır.
  **Görülen sonuç bilgisi:** router'ın bu istekte `update-config`'i seçtiği görüldü. İstekler, ana ölçüt ve karar kuralı aynı.
- **Sapma 3 (2026-12-31, 11 çağrıdan sonra, kalan 49 çağrıdan önce yazıldı):** çağrı başına durma sınırı 0,50 dolardan **1 dolara**
  çıktı. 11. çağrı (`v08`, native) 0,80 dolar tuttu; düzenek hatası yok, model uzun yazdı (23.766 çıktı token'ı, öbür native
  çağrılarında 908–5.483). Sınır iki kolda aynı ve yalnızca durup sormak içindi; çağrı geçerli, yinelenmez. Toplam sınır 21 dolar
  olarak kalır. Skill açma sonuçlarına bakılmadı. İstekler, ana ölçüt ve karar kuralı aynı.

**Sonuç (2027-01-01, 60 çağrı, 16,02 $, Claude Code 2.1.358):** karar kuralına göre **yönlendirici daha iyi.** Başarısız çağrı yok.

| | router | native |
|---|---|---|
| Doğru skill (ya da ikizi) açıldı | **21/30** | **9/30** |
| TR / EN | 11/15 · 10/15 | 4/15 · 5/15 |
| Yalnızca yanlış katalog skill'i açıldı | 0 | 2 |
| Hiçbir katalog skill'i açılmadı | 9 | 19 |
| İlk isteğin bağlamı (ortalama token) | 16.426 | 41.033 |
| Çağrı maliyeti (ortalama) | 0,173 $ | 0,361 $ |

- Ayrışan 12 isteğin hepsinde router önde (12-0), McNemar p = 0,0005. 9 istekte ikisi de doğru, 9 istekte ikisi de bulamadı.
- **Router 9 istekte doğru skill'i açtırmadı.** Nedeni (arama mı bulamadı, model mi kullanmadı) bu denemede ayrılmadı.
- **Okurken dikkat:** istekler skill'lerin ad ve açıklamasına bakılarak yazıldı; bu, kelime aramasını kayırabilir. Tek model,
  kol başına tek çalıştırma, ~3.000 skill; küçük kurulumlar için bir şey söylemez. Üç sapma yukarıda.
- Kör puanlama yapılmadı; cevapların daha iyi olup olmadığı bu denemeyle bilinmiyor. Özet: `experiments/phase7/results/native.json`.

**Kaçan 9 isteğin incelemesi (2027-01-01, sonuçtan sonra yapıldı, çağrısız; `experiments/phase7/misses.py`, `results/misses.json`).**
Ham kayıt depoda olmadığı için öneriler aynı kod ve aynı 2.994 skill ile yeniden hesaplandı; denemenin kaydettiği 3
`search_skills` sonucu birebir çıktı. Sıra, hedefin ya da kabul edilen ikizlerinin en iyisidir; hook ilk 5'i önerir.

| Neden | TR | EN | İstekler (sıra) |
|---|---|---|---|
| Önerildi, Claude açmadı | 3 | 0 | v11 (1), v13 (1), v19 (2) |
| İlk 5'in hemen altında kaldı | 0 | 3 | v24 (6), v04 (8), v14 (12) |
| Çok altta kaldı | 1 | 2 | v21 (32), v12 (55), v06 (274) |

- **Asıl darboğaz arama:** doğru skill 21 istekte önerildi ve 18'inde açıldı. Önerilmediği 9 istekte ise 3 kez açıldı; üçünde de
  Claude `search_skills` ile kendisi aradı. Kaçan 9 istekte araç hiç çağrılmadı.
- **Dil:** doğru skill ilk 5'te TR 12/15, EN 9/15. Arama aracını hatırlatan not yalnızca Türkçe mesajlara ekleniyor; aramanın
  kaçırdığı 6 isteğin 5'i İngilizce, yani bu notu görmedi. Sayılar dil farkı iddiası için küçük.
- **Kelime örtüşmesi:** v06'da istek "bill", "wait", "large language model", skill ise "cost", "latency", "LLM" diyor. v21'de istek
  hook'tan söz ediyor ama "hook" demiyor. v12 ve v14'te yapıştırılan kodun `def`, `assert`, `self`, `len` gibi sözcükleri başka
  skill'leri öne çıkardı.
- **Benzer skill'ler:** v12'de test *yazma* skill'leri, test *değerlendirme* skill'ini geçti. v11'de hedef 19. sırada kaldı; önerilen
  ikiz genel bir Tailwind skill'iydi. v13'te ise hedef 1. sıradaydı, yani benzerlik sırayı bozmadı.
- **Bilinmeyen:** önerilen 3 skill'i Claude'un neden açmadığı. Cevap metinleri yalnızca denemenin yapıldığı bilgisayarda. v06 ve
  v21'de Claude kendi yerleşik skill'ini (`claude-api`, `update-config`) açmayı denedi, açılamadı.
- **Öneri, sınanmadı:** arama notunu İngilizce mesajlarda da göstermek. Hook'un davranışını değiştirir ve her İngilizce mesaja token
  ekler; yeni isteklerle sınanmalı. Bu 30 istek artık görüldü, ayar için kullanılmaz.

### 4.17 20 turluk oturumda token hesabı: ön kayıt (2026-12-31, hesaptan önce yazıldı)
- **Soru:** hook'un her turda eklediği öneri bağlamda birikiyor. 20 turda bu birikim, aynı skill'lerin normal kurulumdaki
  listesinden az mı, ve hangi katalog boyutundan sonra (başabaş N\*)? §4.5'in hesap kısmıdır. **Ölçülmüş bir oturum
  değildir**; kayıtlı ölçümlerden yapılan bir hesaptır, model çağrısı yoktur.
- **Liste:** adlar her zaman kalır, açıklamalar bütçeden artan yere sığdığı kadar. Ad başına token oranı 3.000 skill'lik
  ölçümden (26.363 token) alınır; açıklamalar için 4 karakter = 1 token varsayılır.
- **Geçerlilik kuralı:** bu model, ayrıca ölçülmüş 400 skill'lik listeyi (9.188 token) en çok %15 hatayla tahmin etmeli.
  Etmezse başabaş sayısı verilmez. Kural yazılırken iki ölçüm de biliniyordu; bu yüzden zayıf bir sınamadır.
- **Hook:** her turda öneri eklendiği varsayılır (hook'un aleyhine). Üç senaryo: yalnızca hook, turda 300 token (karakterden
  tahmin); `--search` ile 430 bir kez + turda 300; `--search` ile hepsi her turda, 730. 730, §4.13'ün tek turluk 11 çiftinde
  ölçülen farktan (679–783) gelir ve hook ile araç tanımının payını ayırmaz.
- **Çıktı:** ortalama bağlam yükü ve önbellekli fiyat (Opus 5.6, Sonnet 5.6, Haiku 5.5, Fable 5.2; 5 dakika ve 1 saat ömür;
  turda 1 ve 5 istek; 0 ve 3 önbellek aşımı). Bütçeler: 1M pencerede %1 ve %10, 200k pencerede %1.
- **Dışarıda kalanlar:** açılan skill'in gövdesi, `search_skills` çağrıları, bağlam sıkıştırma, cevap kalitesi. Kazanç
  çıkmayan boyutlar da yazılır.

**Sonuç** (`experiments/phase8/results/session_tokens.json`; ön kayıt `3bbf8dd`; hesap, ölçülmüş oturum değil): geçerlilik kuralı
tuttu, 400 skill'lik liste 9.416 token tahmin edildi (ölçülen 9.188, hata +%2,5).

| 20 tur | hook, 300/tur | 430 + 300/tur | 730/tur |
|---|---|---|---|
| ortalama bağlam yükü (token) | 3.150 | 3.580 | 7.665 |
| başabaş skill sayısı, bağlam: 1M pencere, %1 bütçe | 49 | 56 | 161 |
| aynı, önbellekli fiyat (bütün modeller ve ayarlar) | 52–85 | 58–91 | 184–1.125 |
| başabaş, bağlam: 200k pencere, %1 bütçe | 332 | 409 | 870 |
| aynı, önbellekli fiyat | 368–617 | 430–666 | 922–1.497 |
| başabaş, bağlam: 1M pencere, %10 bütçe | 49 | 56 | 120 |

- Listenin tahmini boyu (1M, %1): 10 skill'de 649, 100'de 6.398, 400'de 9.416, 1.000'de 12.318, 3.000'de 26.450, 10.000'de
  88.264 token. Yani 3.000 skill'de ortalama yük 3,5–8,4 kat az; **birkaç düzine skill'de ise kazanç yok, hook daha pahalı.**
- 200k pencerede liste bütçesi beş kat küçük olduğundan kazanç ancak birkaç yüz skill'den sonra başlıyor.
- Hook'un birikimi oturum uzadıkça büyür: 3.000 skill'de ortalama yük, turda 730 token'la yaklaşık 71, 300'le yaklaşık 175
  turda listeye yetişir (sıkıştırma hesaba katılmadan).
- **Sınırlar:** en belirsiz girdi, tur başına eklenen token (300 mü, 730 mu); iki turlu bir oturumun `usage` kaydı bunu ayırır.
  10.000 skill ölçülen aralığın dışında. Liste ölçümleri Opus 5.5 ile yapıldı; öteki modellerde aynı token sayısı varsayıldı.
  `search_skills` çağrıları hesapta yok ve kazancı azaltır. Haiku fiyatı 100k'nın altındaki istekler içindir.

### 4.18 Paketleme denetimi (2027-01-01, kural denetimden önce yazıldı)
- **Neden:** testler ve CI paketi düzenlenebilir kipte (`pip install -e`) kuruyor; paket dosyasında (wheel) eksik bir modül
  orada görünmez. README ise `pip install .` diyor.
- **Kural** (`tools/check_package.py`): paket derlenir, boş bir sanal ortama **başka paket olmadan** kurulur ve README'deki adımlar
  boş bir ev klasörüyle, adında boşluk ve Türkçe harf olan bir klasörde denenir. Hepsi geçmeli: paketin içeriği, `rms index`,
  `rms route`, `rms install`, ayara yazılan hook komutu, yazdırılan MCP komutu, `rms uninstall`; paket silinip hook
  ayarda kalırsa hook sessizce 0 ile çıkmalı. Biri kalırsa sorun yazılır; hook'un davranışını değiştiren düzeltme kullanıcıya sorulur.
- PyPI'ye ya da başka bir yere yayın yapılmaz.

**Sonuç** (kural ve betik `158554e`): Linux'ta Python 3.11, 3.12 ve 3.13'te bütün adımlar geçti; `src/` değişmedi. Betik bozuk pakette
kalıyor: fazladan bir bağımlılık ve çalışmayan bir MCP sunucusu ile denendi. Betik artık CI'da da çalışıyor (Ubuntu ve Windows,
Python 3.10 ve 3.13). **Sınırlar:** hook komutu doğrudan çalıştırıldı, Claude Code'un içinden değil; macOS ve PyPI'den kurulum denenmedi.

### 4.19 Arama notu İngilizce mesajlarda da işe yarar mı? Plan (2027-01-01, istekler ve çağrılardan önce yazıldı)
Plan isteklerden ve çağrılardan önce yazıldı; sonuç bölümün sonunda. `src/` değişmedi.
- **Soru:** aramanın doğru skill'i ilk 5'e koyamadığı İngilizce isteklerde, `search_skills` notu doğru skill'in açılma sayısını
  artırıyor mu? Bugün not yalnızca Türkçe mesajlara ekleniyor (§4.11). §4.16'da bu durumdaki 6 İngilizce isteğin 1'inde açıldı.
- **Kollar:** *notlu* = not İngilizce mesajda da var; *notsuz* = bugünkü hook. İkisinde de `--search` açık ve araç bağlı; tek fark
  bu cümle. Notlu kol, deneme klasöründeki sabit bir kopyada yapılır. Model, yalıtım ve ~3.000 skill §4.16'daki gibi.
- **İstekler, hepsi yeni ve İngilizce:** **A (20)** doğru skill de kabul edilen ikizleri de ilk 5'te değil; **B (4)** ilk 5'te;
  **C (4)** skill gerekmiyor. Hedefler yeni bir seed ile çekilir, eski denemelerin hedef ve ikizleri atlanır. İstek ve ikizler yalnızca
  ad ve açıklamaya bakılarak yazılır; **sonra** aramaya sorulur ve çekiliş sırasıyla A'ya ya da B'ye konur. Yazıldıktan sonra
  değiştirilmez. Claude'un yazacağı anahtar kelimeler önceden denenmez.
- **Sıra ve durma:** her adım, öncekinin kuralı tutarsa başlar.
  1. B ve C, notlu kol (8 çağrı). Araç 3 ya da daha çok istekte çağrılırsa dur: *gereksiz arama yaptırıyor*.
  2. A, notlu kol (20 çağrı). Doğru skill 8'den az istekte açılırsa dur: *yeterince işe yaramıyor*.
  3. A, notsuz kol (20 çağrı).
- **Karar kuralı:** *göster* = 20 çiftte iki yönlü kesin McNemar p < 0,05 ve notlu kol önde (en az 6-0). Öbür bütün sonuçlarda
  bugünkü davranış kalır; "belirsiz", "eşit" demek değildir. *Göster* çıksa da hook ancak kullanıcının onayıyla değişir.
- **Rapor, karara girmez:** araç çağrıldı mı, doğru skill sonuçlarda kaçıncıydı, yanlış skill, token ve maliyet.

| Adım | Çağrı | Tahmin |
|---|---|---|
| 1: B ve C | 8 | 1,1 $ |
| 2: A notlu | 20 | 3,1 $ |
| 3: A notsuz | 20 | 3,1 $ |
| **Toplam** | **48** | **yaklaşık 7,3 $, üst sınır 9 $** |

- Kaynak: §4.16'nın İngilizce router çağrıları; öneri tutmayınca 0,155 $, tutunca 0,22 $; C için §4.12'de 0,045 $. Not aramayı artırırsa
  2. adım daha pahalı olabilir. Bir çağrı 1 doları aşarsa durulup sorulur.
- **Neden 20:** notsuz %17, notlu %60 varsayımıyla (kollar bağımsız) fark 20 çiftte %70, 16'da %56, 12'de %36 olasılıkla yakalanır.
  Notlu %50 ise 20 çiftte olasılık %46'ya düşer; küçük bir fayda görünmeyebilir.
- **Sınırlar:** tek model, kol başına tek çalıştırma, istekleri Claude yazar. Kollar art arda değil ayrı adımlarda çalışır; karşılığında
  sonuçsuz bir deneme erken ve ucuz biter. Claude Code sürümü değişirse durulur. A, bilerek aramanın başarısız olduğu istekleri
  içerir; sonuç bütün İngilizce istekler için bir başarı oranı değildir. Cevap kalitesi ölçülmez.
- **Hazırlık (2027-01-01, çağrılardan önce):** kullanıcı denemeyi 9 dolar sınırla onayladı. 50 istek yazıldı; ilk 44'ü A'ya 19 istek
  verdi, 20'ye tamamlamak için aynı çekilişten 6 hedef daha eklendi. O sırada yalnızca A ve B sayıları (19 ve 25) görülmüştü. İstekler
  aramaya sorulmadan commit'lendi. Ayrım `experiments/phase9/split.json`, betik `note_trial.py`; A'nın sonuçları deneme bitene kadar
  ekrana yazılmaz.

**Sonuç (2027-01-01, 48 çağrı, 6,73 $, Claude Code 2.1.358; `experiments/phase9/results/note.json`):** karar kuralına göre
**belirsiz; bugünkü davranış kalıyor.** Not İngilizce mesajlara eklenmiyor.

| A (20 istek, doğru skill ilk 5'te değil) | notlu | notsuz |
|---|---|---|
| Doğru skill açıldı | 10 | 10 |
| `search_skills` çağrıldı | 10 | 11 |
| Yalnızca başka skill açıldı | 3 | 3 |
| Çağrı maliyeti (ortalama) | 0,138 $ | 0,138 $ |

- Ayrışan 2 istek birer birer bölündü (1-1, McNemar p = 1,0). B ve C'de gereksiz arama 0/8.
- **Beklenti tutmadı:** §4.16'daki 1/6'ya bakarak notsuz kolda %17 varsayılmıştı; %50 çıktı. Claude aracı not olmadan da çağırıyor.
- **Arama yapılınca iş görüyor:** doğru skill notlu kolda 10 aramanın 9'unda, notsuzda 11'in 10'unda ilk 5'e girdi ve hepsinde
  açıldı. Kalan kayıpların çoğunda Claude ne aradı ne skill açtı (ör. diyagram, bütçe, kısa metin yazımı).
- a1 ve a14'te iki kol da benzer adlı başka bir skill açtı (`dependency-auditor`, `code-refactoring`). Önceden ikiz yazılmadıkları için
  yanlış sayıldılar; liste sonuçtan sonra değiştirilmedi. İki kolda aynı olduğundan karar etkilenmez.
- **Sınırlar:** 20 çift yalnızca büyük farkı görür; "fayda yok" kanıtlanmadı. Türkçe mesajlardaki not sınanmadı.

### 4.20 search_skills varsayılan kurulumda açık (2027-01-01)
- **Karar (kullanıcı):** `rms install` aracı da ekler. Gerekçe: §4.16'nın 21'e 9 sonucu araç açıkken alındı; §4.19'da Claude arama
  yaptığında doğru skill 21 aramanın 19'unda açıldı. Aracın tek başına katkısı ayrıca ölçülmedi.
- **Ekleme:** kurulum `claude mcp add` komutunu kendisi çalıştırır (`--project` için `local`, `--user` için `user` kapsamı).
  `~/.claude.json` dosyasına doğrudan yazılmaz. İzin kuralı yine yalnızca ekrana yazılır; Claude Code ilk kullanımda sorar.
- **Eklenemezse** (`claude` bulunamadı ya da `rms` adında başka bir sunucu var): yalnızca hook kurulur, hook araçtan söz etmez ve
  komut ekrana yazılır. Açıkça `--search` verilirse eskisi gibi not yine yazılır.
- **Kapatma:** `--no-search` aracı eklemez, varsa kaldırır. `--search` geçerli kalır.
- **Yeniden kurulum:** eski kurulum yeniden `rms install` çalıştırılana kadar değişmez; çalıştırılınca araç eklenir. Elle eklenmiş
  sunucumuz tanınır, yolları eskiyse yenilenir. `rms uninstall` aracı da kaldırır. Başkasının `rms` sunucusuna dokunulmaz.
- **Denetim:** Linux'ta gerçek Claude Code 2.1.358 ile, boş bir ev klasöründe: ekleme, bağlanma, yenileme, `--no-search`, `--user` ve
  kaldırma çalıştı. Windows'ta da (`claude.cmd`, Store Python 3.10, yolda boşluk ve "ş", `f29c5e1`) aynı adımlar geçti.
- **Windows denemesinin bulgusu:** Claude Code `local` sunucuyu git deposunun köküne yazıyor. Aynı depodaki projeler tek sunucuyu
  paylaşıyor; birinden kaldırınca öbürlerinden de gidiyor. Kurulum ve kaldırma artık bunu söylüyor; davranış aynı kaldı.
- **Açık:** `CLAUDE_CONFIG_DIR` ayarlıysa `--user` hook'u yine `~/.claude` altına yazar. Store Python güncellenince kayıtlı yol
  değişebilir, o zaman yeniden `rms install` gerekir. İkisi de sınanmadı, hook'un eski davranışıdır.
- **Maliyet:** araç açıkken tek turda 679–783 token ekleniyor (§4.17); ne kadarının her turda tekrarlandığı ölçülmedi.

### 4.21 macOS denetimi (2027-01-02, kural ilk koşudan önce yazıldı)
- **Neden:** macOS desteği söz verilmişti ama hiç denenmedi. CI'ya `macos-latest` eklendi (Python 3.10 ve 3.13).
- **Kural:** Linux ve Windows'taki bütün adımlar macOS'ta da aynen geçmeli: testler, uçtan uca yönlendirme ve §4.18'in paket denetimi.
  Hiçbir test macOS için atlanmaz. Hook'un davranışını değiştiren bir düzeltme gerekirse kullanıcıya sorulur.

**Sonuç** (`1c38183`): ilk koşuda geçti. Apple işlemcili (arm64) GitHub makinesinde Python 3.10 ve 3.13 ile 194 testin hepsi ve paket
denetiminin altı adımı başarılı; atlanan test yok, `src/` değişmedi. **Denenmeyenler:** Intel işlemcili Mac, macOS'ta Claude Code'un
içinden çalışan hook, `claude mcp add` ile gerçek kayıt ve hook süresi.

## 5. Yol haritası

| Aşama | İçerik | Çıkış ölçütü |
|---|---|---|
| **0. Keşif ve devam/dur kapısı** | §5.0: ölçümler, 15 çağrılık deneme, ön kayıtlı kapı deneyi, dinamik bağlama denemesi | Devam, dur ya da belirsiz sonucu `GUNLUK.md`'de |
| **1. MVP** | Ayrıştırıcı, artımlı indeks, BM25F + embedding + RRF, `rms index` ve `rms route`, pytest. Ayar yalnızca train havuzunda. | Testler geçiyor; SkillRet BM25 sayısı yeniden üretilmiş |
| **2. Benchmark** | §4.1–4.6: eklenti setleri, taban çizgileri, güven aralıkları, gövde deneyi, oturum token eğrisi. | Kilitli setlerde rapor |
| **3. Hook entegrasyonu** | `rms install`, Aşama 0'da seçilen modlar, tekrar önermeme kuralı, takip mesajları, kullanım sayacı. Uçtan uca tekrar ölçüm (onaylı). | Benimseme oranı güven aralığıyla raporlanmış |
| **4. MCP yedeği** | `search_skills(query, k)` | Claude Code ve masaüstünde çalışıyor |
| **5. Yayın** | README (EN + TR özet; rakip karşılaştırması dürüst), CI, MIT, PyPI ve eklenti pazarı, depo public | Temiz bir makinede tek komutla kurulum |

### 5.0 Aşama 0 (yalnızca bu aşama onaylandı; sonraki aşamalar kapı sonucundan sonra konuşulacak)

**Sıra**
1. `claude -p` gerektirmeyen ölçümler:
   - Windows'ta hook başlatma süresi.
   - Embedding adaylarının CPU gecikmesi, yükleme süresi ve belleği.
2. **Deneme turu:** 5 istek × 3 koşul (A, B, C) = **15 çağrı** (onaylandı). Amaç düzeneği doğrulamaktır:
   yalıtım, bütçe aşımı, yükleme tespiti. **Sonuçları kapı hesabına katılmaz.**
3. Kullanıcıya abonelik kotasından ne kadar gittiği sorulur, **ardından durulur**.
4. Kapı deneyi (90 çağrı) ve isteğe bağlı ek denemeler (yanlış öneri, dinamik bağlama) için **ayrı onay** alınır.

**Ön kayıt.** Aşağıdaki ölçütler, istek listesi ve analiz betiği kapı deneyinden önce commit'lenir ve deneyden
sonra değiştirilmez. Sapma olursa raporda ayrıca yazılır.

**Sapma 1: düzenek değişikliği** (2026-12-27; kapı deneyinden önce, deneme turunun bulgularına dayanarak).
Karar ölçütleri (istatistik, eşikler, üç sonuç) **değişmedi**. Yalnızca deneyin çalıştırıldığı ortam değişti.
Gerekçe, 15 çağrılık deneme turunda görülen düzenek hatalarıdır (`GUNLUK.md`, Oturum 4):

| Ne | Önce | Sonra | Gerekçe |
|---|---|---|---|
| Test klasörü | scratchpad (kullanıcının home git deposunun içinde) | `C:\rms-phase0`; her proje kendi `git init` deposunda, commit'li ve temiz | Home deposunun git durumu, yani başka projelerin dosya adları, test bağlamına sızdı |
| Ortam değişkenleri | Başlatan oturumdan devralındı | `CLAUDE_CODE_*`, `CLAUDECODE`, `CLAUDE_PID` ve `CLAUDE_EFFORT` kaldırılır; oturum açma bilgisine dokunulmaz | Alt süreçler iç içe ya da alt oturum olarak işaretleniyordu; `CLAUDE_EFFORT` modelin efor düzeyini değiştirir |
| Yalıtım | `--restricted` | `--setting-sources project` + `--strict-mcp-config` + `--settings` (yalnızca hook). Tanı denemesine göre kesinleşecek. | `--restricted` ile proje skill'leri listeye girmedi (`project: 0`), bu yüzden A koşulu geçersizdi. Komut araçları da kaldırıldığı için model sık sık "shell yok" dedi |
| Araç ve izinler | Koşula göre farklıydı (C'de `--add-dir`) | **Üç koşulda aynı:** `--permission-mode default`; `Bash`, `PowerShell`, `Write`, `Edit`, `NotebookEdit`, `WebFetch` ve `WebSearch` kapalı; `--add-dir` yok. Library, C projesinin içinde (`rms-library/`), Claude Code skill klasörlerinin dışında. | Koşullar arasında yalnızca proje klasörü ve hook farklı olmalı |
| Skill kopyaları | Riskli skill'ler katalogdan çıkarılıyordu | Frontmatter yalnızca `name` ve `description` olarak yeniden yazılır (`allowed-tools`, `hooks`, `context`, `agent`, `model` ve `shell` düşer). `` !`komut` `` içeren satırlar silinir. İzin atlama modu kullanılmaz. | `--restricted` kalkınca üçüncü taraf skill'ler komut çalıştırma izni almaya çalışabilir |

Kabul ölçütü: tanı çağrılarında `system/init` olayında katalog skill'leri görünmeli; kişisel skill, eklenti,
hook ya da MCP sunucusu görünmemeli. Bu sağlanmazsa kapı deneyi başlamaz.

**Sapma 2: katman tasarımı** (2026-12-27; kapı deneyinden önce, tanı (c) bulgusuna dayanarak). Devam ve dur
ölçütleri, istatistik ve eşikler **değişmedi**.
- **Önce:** hedef skill'lerin yaklaşık yarısının açıklaması düşmüş olacaktı; sonuçlar "açıklama var" ve
  "açıklama düştü" katmanlarında ayrı raporlanacaktı.
- **Sonra:** katman ayrımı kaldırıldı. Katalog 400 skill'de kalıyor ve tek koşul tanımlanıyor:
  **"açıklamalar kısaltılmış"**. Sonuçlar tek grup olarak raporlanır.
- **Gerekçe:** tanı (b)'de liste bütçeyi aşıyordu (`414 skills, 99676 chars > 30000 budget — descriptions will
  be truncated`). Tanı (c)'de alfabeye yayılmış 12 skill'in hepsinde listede açıklamanın yalnızca ilk 21–34
  karakteri vardı; 21 karakterlik tek açıklama tam çıktı. Bu boyutta "açıklama var" ve "açıklama düştü"
  katmanları oluşmuyor.
- **Çekince:** kısalma bulgusu modelin kendi listesini aktarmasına dayanıyor, yani dolaylı bir ölçüm. Resmî belge
  ise bütçe aşılınca açıklamaların düşürüldüğünü söylüyor ("drops descriptions starting with the skills you
  invoke least"). Debug uyarısı "truncated" diyor. İki kaynak çelişiyor; gözlenen davranış raporda belgeyle
  birlikte verilir.

**Not 1: istek seçimi** (kapı deneyinden önce eklendi; karar ölçütleri değişmedi)
- Kapı istekleri **komut çalıştırmayı gerektirmeyen** görevlerden seçilir: açıklama, plan, yanıtta kod ya da
  metin üretme, var olan dosyaları okuma.
- **Sınırlama:** Bash ve PowerShell kapalı olduğu için komut gerektiren işlerde (git, derleme, dağıtım)
  benimseme ölçülmüyor. Deneme turunda model bu tür isteklerde araç olmadığını görüp skill yüklemeden durdu (p5).
  Kapı sonucu bu tür isteklere genellenmez; raporda ayrıca yazılır.

**Not 2: library klasörünün konumu ve okuma izni** (kapı deneyinden önce eklendi)
- ~~Kapı deneyinde library, izinlerin üç koşulda aynı kalması için C projesinin **içinde** duruyor.~~ (Sapma 3
  ile değişti: library proje dışında.) Gerçek kurulumda da proje **dışında** olacak (ör. `~/.route-my-skills/library/`).
- Claude Code çalışma dizini dışındaki dosyaları okumak için izin ister. `-p` modunda bu istek reddedilir;
  etkileşimli modda kullanıcıya sorulur.
- **Kurulumda ayar:** `rms install`, kullanıcı ayarlarına (`~/.claude/settings.json`) yalnızca o klasörü kapsayan
  dar bir okuma kuralı ekler: `permissions.allow` içine `Read(~/.route-my-skills/library/**)`. Yazma izni
  verilmez. `permissions.additionalDirectories` kullanılmaz, çünkü klasörü bütünüyle çalışma alanına katar.
  Kural kaldırma (`rms uninstall`) ile geri alınır.
  - Windows yol sözdizimi (`~` ya da `//C:/...` biçimi) uygulamadan önce belgeden doğrulanacak.
- **Ayrı deneme (onay bekliyor, 2 çağrı):** proje dışındaki library ile, kısa bir istek ve oracle önerisiyle:
  - (i) kural olmadan: okumanın reddedildiği beklenir.
  - (ii) `--settings` içinde okuma kuralıyla: okumanın izinsiz yapıldığı beklenir.

  Sonuç, kapı deneyindeki "library proje içinde" düzeneğinin gerçek kuruluma ne kadar benzediğini gösterir.

**Sapma 3: library proje dışına alındı** (2026-12-27; kapı deneyinden önce, okuma izni denemesine dayanarak).
Devam ve dur ölçütleri değişmedi.
- **Deneme sonucu (2 çağrı, `C:\rms-phase0\library`, iki projenin de dışında):**
  - (i) kural olmadan: model library'deki `SKILL.md`'yi okumaya çalıştı, okuma **reddedildi**
    ("you haven't granted it yet"; `permission_denials` içinde 1 kayıt). Skill yüklenmedi.
  - (ii) `--settings` içinde `permissions.allow: ["Read(//c/rms-phase0/library/**)"]` ile: okuma **izin
    istenmeden yapıldı**, skill yüklendi, red yok.
  - Windows yolunun `//c/...` biçimi böylece doğrulandı. `~` biçimi (gerçek kurulum) ayrıca denenmedi.
- **Değişiklik:** C koşulunda library artık iki projenin de dışında (`C:\rms-phase0\library`), çünkü gerçek
  kullanım böyle olacak. Okuma kuralı, izinler üç koşulda aynı kalsın diye **A, B ve C'nin hepsinin** ayar
  dosyasına eklenir. A ve B'de bu klasöre işaret eden bir şey olmadığından etkisi beklenmez.
- **Bilinen fark:** kural yalnızca `--settings` ile verildi; `rms install`'ın kullanıcı ayarlarına yazacağı
  kural bu deneyde sınanmadı.
- Kapı düzeneği, istekleri, analiz betiği ve dosya özetleri (SHA-256) `experiments/phase0/gate_manifest.json`
  içinde kayıtlı. Çalıştırma anında bir özet farklıysa bu bir sapma olarak raporlanır.

**Keşif denemesi: ölçek yoklaması** (2026-12-27; çağrılardan önce yazıldı). Sonuçları kapı hesabına
**katılmaz**. Kapı dosyaları (`gate_prompts.json`, `analyse_gate.py`, `gate_manifest.json`) ve karar ölçütleri
bu denemeyle değişmez.
- **Amaç:** kapı deneyinin katalog boyutunu seçmek. İkinci deneme turunda A (hook yok) 400 skill'de 3/3 başardı;
  bu, kapıda tavan etkisi riski demek. Daha büyük bir katalogda yerel listenin hâlâ yetip yetmediğine bakılır.
- **Katalog:** SkillRet train havuzundan aynı tohumla (20261227) 3.000 skill. 400'lük katalog bunun alt kümesi.
  Aynı güvenlik temizliği uygulanır: frontmatter yalnızca `name` ve `description`, `` !` `` satırları silinir.
- **İstekler:** `experiments/phase0/scale_prompts.json`, 8 istek (4 Türkçe, 4 İngilizce), komut gerektirmeyen
  görevler. Kapının 30 isteğiyle ve önceki turlarla çakışmaz; `check_prompts.py`'den geçer. 4'ünün hedefinde
  katalogda çok benzer bir skill var (zor hedef).
- **Koşul:** yalnızca A (hook yok), 8 çağrı. Düzenek kapıyla aynı (Sapma 1 ve 3). İlk çağrıdan sonra maliyete
  bakılır; çağrı başına $0,50'yi aşarsa durulur ve kullanıcıya sorulur.
- **Kayıt (çağrı başına):** doğru skill yüklendi mi, yanlış skill yüklendi mi (benzer skill mi), listede kaç ad
  ve açıklama var, bütçe uyarısı, listenin yaklaşık token'ı, bağlam penceresi, model.
- **Karar kuralı (öneri içindir, kapı ölçütlerini değiştirmez):**
  - A 8'de 7 ya da 8: assist modu yerine library modunu "doğruluğu düşürmeden token azaltıyor mu" sorusuyla
    test etmek değerlendirilir.
  - A 8'de 5 ya da daha az: kapı bu boyutta yapılmak üzere planlanır.
  - A 8'de 6: belirsiz; seçenekler maliyetiyle sunulur.
  - 8 istek yalnızca kaba bir yön verir (ör. 7/8 için %95 güven aralığı kabaca %53–%98).
- **Sonuç** (çağrılardan sonra eklendi; özet `experiments/phase0/results/scale_summary.json`):
  - A 8'de **5** (%62,5; Wilson %95 GA %31–%86). Normal hedeflerin 4'ü de, zor hedeflerin 4'ünden 1'i yüklendi.
  - Başarısız 3 çağrıda hiç skill yüklenmedi; yanlış ya da benzer skill yüklenmedi. Biri (STRIDE isteği) boş
    projede kod aradı ve analizi yazmadı.
  - Liste: 3.014 skill kayıtlı, uyarı `3014 skills, 720870 chars > 30000 budget`. İlk isteğin bağlamı yaklaşık
    40.800 token; katalogsuz taban çizgisine göre listenin payı yaklaşık 26.000 token (tahmin). 400 skill'de bu
    yaklaşık 9.200 token'dı. Bağlam penceresi 1.000.000, model `claude-opus-5-5`.
  - 6 skill'in frontmatter'ı YAML hatasıyla yok sayıldı (hedeflerden ve 400'lük katalogdan hiçbiri değil).
  - CLI'nın bildirdiği API karşılığı maliyet $2,78 (çağrı başına $0,31–$0,42).
- **Öneri (karar kullanıcının; kapı dosyaları ve ölçütleri değişmedi):** kurala göre A ≤ 5 olduğundan kapı bu
  boyutta (3.000) planlanmalı. Bu, manifestteki 400'lük katalogdan sapma olur; çalıştırmadan önce Sapma 4 olarak
  yazılması ve onaylanması gerekir. Ayrıntı ve maliyet tahmini GUNLUK'ta.

**Sapma 4: iki aşamalı kapı, 3.000 skill, yalnızca A ve C** (2026-12-27; kullanıcı kararı, kapı çağrılarından
önce yazıldı). Bu bölüm, aşağıdaki "Devam / dur ölçütü" ile Sapma 1–3'teki B koşuluna ve Holm düzeltmesine dair
kuralların yerine geçer. 400 skill'lik kapı kurulumu ve 90 çağrılık plan iptal edildi.
- **Gerekçe:**
  - 400 skill'de A ikinci deneme turunda 3/3 başardı (tavan riski). Ölçek yoklamasında 3.000 skill'de A 5/8 oldu.
  - B (yerel liste + hook) ile C (library + hook) aynı öneriyi aldığı için kapının asıl sorusu, library modunun
    yerel listeye karşı benimsenip benimsenmediği. B çıkarıldı. Bu, çağrı sayısını 90'dan en çok 60'a indiriyor.
- **Katalog:** SkillRet train havuzundan tohum 20261227 ile 3.000 skill; frontmatter `name` + `description`,
  `` !` `` satırları silinmiş. 6 skill'in frontmatter'ı Claude Code tarafından YAML hatasıyla yok sayılıyor
  (hiçbiri hedef ya da kabul edilen ikiz değil).
- **Koşullar:** A (yerel liste, hook yok, `proj_native`) ve C (skill'ler proje dışındaki `library`'de, hook önerisi
  dosya yoluyla, `proj_library`). Araçlar, izinler ve bayraklar ikisinde aynı (Sapma 1 ve 3).
- **İstekler** (`experiments/phase0/gate_prompts.json`, öncekinin yerine): 30 istek, 15 normal ve 15 zor hedef.
  Normalde 8 Türkçe + 7 İngilizce, zorda 7 Türkçe + 8 İngilizce (toplam 15/15). Ölçek yoklamasının ve önceki
  deneme turlarının istekleri ve hedefleri kullanılmadı.
  - **Zor / normal tanımı (sayısal):** `similarity.py`, ad + açıklama üzerinde TF-IDF kosinüsü (`setup_pilot`'taki
    komşu hesabının aynısı). Hedefin katalogdaki en yakın komşusu **≥ 0,50** ise zor, **< 0,30** ise normal; arada
    kalanlar kullanılmadı. 3.000'lik katalogda 345 zor, 1.465 normal, 1.190 ara skill var.
  - **Kabul edilen ikizler:** zor hedeflerde, hedefe kosinüsü ≥ 0,50 olan ve istekteki işi aynen yapan komşular
    önceden listelendi (`accepted`). Bunlardan birinin yüklenmesi başarı sayılır. 12 zor hedefte en az bir
    kabul edilen ikiz var; 3'ünde yok (`database-schema-documentation`, `malware-report-writer`,
    `bootstrap-forms`: komşuları farklı bir iş yapıyor). Bu ayrım benim yargım; çalıştırmadan önce sabitlendi.
  - **Boş projede yanıtlanabilir:** gereken metin (sorgu, kod, rakamlar, şema) isteğin içinde. Komut gerekmez.
  - `check_prompts.py`: hedefin ya da kabul edilen ikizin adı istekte yok; hedef açıklamasından 3 kelimelik dizi
    yok; sınıf eşiği tutuyor; ikizler eşiği geçiyor; her sınıf dil açısından dengeli. Sonuç: geçti.
- **Öneri biçimi (oracle):** hedef ve TF-IDF'e göre en yakın 2 komşu, **hedef her zaman ilk sırada**. Zor
  hedeflerde komşular çoğunlukla ikizlerdir. Bu, oracle'ın sıralama avantajıdır ve raporda üst sınır olarak yazılır.
- **Aşama 1, yalnızca C (30 çağrı, onaylandı):** toplam maliyet $5'ı aşarsa durulur ve sorulur
  (`run_calls.py --max-cost 5`).
  - **Ara durma kuralı:** C'de başarı **≤ 18/30** ise durulur, A çalıştırılmaz, öneri biçiminin yeniden
    tasarlanması önerilir.
  - Aksi hâlde A turu (30 çağrı) için ayrıca onay istenir.
- **Aşama 2, A (30 çağrı) ve karar:**
  - Tek karşılaştırma C – A, isteğe göre eşleştirilmiş; kesin iki yönlü McNemar. Tek karşılaştırma olduğu için
    Holm yok. İki bakış düzeltmesi korunur: her bakışta α = 0,025 (n = 30, gerekirse onayla n = 60).
  - Güven aralığı: Newcombe yöntem 10, %97,5.
  - **Devam:** p < 0,025 ve gözlenen fark ≥ +15 puan. **Dur:** GA üst sınırı < +15 puan. **Belirsiz:** ikisi de değil.
  - **Anlamlılık için gereken en küçük fark:** n = 30'da uyumsuz çiftler en az **7-0**, yani **+23,3 puan**
    (6-0'da p = 0,031). n = 60'ta 7-0 (+11,7 puan) anlamlı olur, ama devam için +15 puan gerektiğinden en az
    9 net uyumsuz çift gerekir.
  - Tavan: A ≥ %70 ise bildirilir.
- **Raporlama:** her sonuç normal ve zor hedefler için ayrı verilir (betimsel, test yok). Raporda açıkça yazılır:
  - Öneriler elle doğru verildi (oracle); sonuç benimseme için bir **üst sınırdır**.
  - Zor hedefler bilerek çoğaltıldı (15/30); toplam oran gerçek kullanımı **temsil etmez**.
  - Ölçülen şey skill'in **yüklenmesidir**, cevabın kalitesi değil.
- Dosyaların SHA-256 özetleri `experiments/phase0/gate_manifest.json` içinde güncellendi.
- **Aşama 1 sonucu** (2026-12-27; `results/gate_C_summary.json`, `results/gate_C_interim.json`): C **25/30**
  (normal 14/15, zor 11/15). Ara durma kuralı tetiklenmedi (≤ 18 değil).
- **Aşama 2 sonucu ve ön kayıtlı karar** (2026-12-27; `results/gate_A_summary.json`, `results/gate_decision_look1.json`):
  A **6/30**, C **25/30**; uyumsuz çiftler **19-0** (C lehine). Fark **+63,3 puan**, %97,5 GA **+36,9 ile +77,7**,
  kesin McNemar p = 3,8 × 10⁻⁶ < 0,025. **Karar: DEVAM.** Tavan etkisi yok (A %20).
  Normal: A 3/15, C 14/15. Zor: A 3/15, C 11/15. Manifest, model (`claude-opus-5-5`) ve Claude Code sürümü
  (2.1.358) iki turda aynı; teknik hata olmadı, hiçbir çağrı tekrarlanmadı.

**Test kataloğu**
- SkillRet train havuzundan seçilir. Geçici bir test projesinde (`.claude/skills/`) kurulur.
- **Liste bütçesini aşacak boyutta** olur; boyut deneme turunda debug kaydındaki bütçe uyarısıyla doğrulanır.
- (Sapma 2 ile kaldırıldı.) ~~Kapı isteklerinin hedef skill'lerinin **bir kısmının açıklaması düşmüş** olmalı (hedef: yaklaşık yarısı).~~
  Hangi açıklamaların düştüğü çalıştırmadan önce belirlenip kaydedilir. Sonuçlar "açıklama var" ve
  "açıklama düştü" katmanlarında ayrı raporlanır.
- **Yalıtım** (ilk ön kayıt; Sapma 1 ile değişti, yukarıdaki tabloya bakın):
  - `--restricted` (kullanıcı ve proje ayar dosyaları yok sayılır, Bash ve diğer komut çalıştıran araçlar kapalı)
  - `--strict-mcp-config`
  - hook'lar yalnızca `--settings` ile verilir
  - `--disallowedTools Write Edit NotebookEdit`
  - `--no-session-persistence`

  Listede gerçekte hangi skill'lerin olduğu `system/init` olayından kaydedilir. Kişisel ya da eklenti
  skill'i sızarsa raporda yazılır.

**Koşullar** (her istek her koşulda bir kez; aynı model; model adı kaydedilir)
- **A:** yerel liste, hook yok.
- **B (assist):** A + hook.
- **C (library):** skill'ler Claude Code klasörlerinin dışında ayrı bir klasörde durur; hook ad, özet ve
  `SKILL.md` yolunu verir.

**Öneri doğruluğu ile benimseme ayrı ölçülür.**
- Kapı deneyinde öneriler **elle doğru verilir** (oracle). Hook, doğru skill'i 1. sırada, aynı katalogdan en
  yakın 2 komşuyla birlikte, olgu cümlesi biçiminde ekler. Böylece kapı **yalnızca benimsemeyi** ölçer.
- Router'ın doğru skill'i önerip önermediği (öneri doğruluğu) Aşama 2'de, model çağrısı olmadan ayrıca ölçülür.
- **Yanlış öneri denemesi** (betimsel, kapıya girmez): 5 istekte hook yalnızca makul ama yanlış 3 skill önerir.
  Model önerilen yanlış skill'i yüklüyor mu, yoksa doğrusunu mu buluyor? 5 çağrı, ayrı onayla.

**Ölçüm**
- Başarı: çalıştırma sırasında doğru skill yüklendi. Skill aracı o adla çağrıldıysa ya da o `SKILL.md` `Read`
  ile okunduysa başarı sayılır; tespit stream-json'dan otomatik yapılır.
- İkincil ölçümler: herhangi bir skill yüklendi mi, yanlış skill yüklendi mi.

**İstatistik ve üç sonuç**
- İki karşılaştırma yapılır: B ve A, C ve A. Eşleştirilmiş ikili sonuçlar iki yönlü kesin McNemar testiyle sınanır.
- **Çoklu karşılaştırma:** Holm düzeltmesi.
- **İki bakış:** n=30'da aile α = 0,025; örnek büyütülürse n=60'ta aile α = 0,025 (toplam 0,05, bakışlar
  arası Bonferroni).
- Güven aralıkları: eşleştirilmiş fark için Newcombe (Wilson skor, yöntem 10), Bonferroni ile mod başına %97,5.
- **Devam (moda özgü):** o modun Holm'a göre anlamlı olması **ve** gözlenen farkın ≥ +15 puan olması. Hangi mod
  geçerse tasarım o modla sürer.
- **Dur:** iki modun da güven aralığı üst sınırı < +15 puan. Yani anlamlı bir etki dışlanmış demektir.
  Tasarım değişir (§5.1) ve sonuç yayınlanır.
- **Belirsiz:** ne devam ne dur. Örneği 30 yeni istekle n=60'a büyütmek için **kullanıcıdan onay istenir**
  (90 çağrı daha). Yeni istekler de önceden commit'lenir.
- Gereken en küçük uyumsuz çift sayısı (karşı yönde 0 çift varken):

  | Durum | Tek karşılaştırma, α 0,05 | Holm 1. sıra (α/4 = 0,0125) | Holm 2. sıra (α/2 = 0,025) |
  |---|---|---|---|
  | n=30, 1. bakış | 6-0 (+20 puan) | 8-0 (+26,7 puan) | 7-0 (+23,3 puan) |

  Yani bu tasarımla n=30'da anlamlılık için en az yaklaşık **+23–27 puanlık** net fark gerekir. Daha küçük
  etkiler "belirsiz" çıkar.
- **Tavan ve taban etkisi:** A'nın başarısı ≥ %70 ise tavan etkisi olarak raporlanır, çünkü kazanılabilecek alan
  < 30 puandır. A = %0 ise "açıklama düştü" katmanında modelin skill'i bulamadığı ayrıca not edilir.

**Dinamik bağlama denemesi** (yalnızca geçici, git'li bir test projesinde; ayrı onayla, yaklaşık 6 çağrı)
Kaydedilecekler:
- **Aynı turda görünme:** hook'un kopyaladığı skill o turda çağrılabiliyor mu?
- **git kirlenmesi:** `git status`; `.git/info/exclude` ile önlenebiliyor mu?
- **Ad çakışması:** mevcut bir skill ile aynı adlı bir skill bağlanınca ne oluyor?
- **Temizlik:** oturum sonunda bağlanan skill'ler siliniyor mu, çökme sonrası artık kalıyor mu?
- **Önbelleğe etkisi:** iki turlu bir oturumda stream-json `usage` alanındaki `cache_creation` ve `cache_read`
  değerleri. Liste değişince önbellek bozuluyor mu?

**Sınırlama: hook'suz (A) oran deneyden deneye değişti** (2026-12-27, kapıdan sonra yazıldı)
- Aynı 3.000 skill'lik katalog, aynı model ve düzenekle A: ölçek yoklamasında **5/8**, kapıda **6/30**.
  400 skill'de ise ikinci deneme turunda 3/3 idi. Yani A'nın başarısı istek setine çok duyarlı.
- **Olası neden (tahmin, ölçülmedi):**
  - Kapı istekleri, Sapma 4 gereği cevap için gereken her şeyi içeriyor. Bu, modelin skill'e başvurmadan doğrudan
    cevap vermesini kolaylaştırıyor olabilir; kapıda A'nın başarısız 24 çağrısının 21'i tek turda doğrudan cevap verdi.
  - Yoklama isteklerinin bir kısmı daha açık uçluydu ve daha "skill'lik" bir iş tarif ediyordu.
  - Kapı istekleri skill adını ve açıklama ifadelerini bilerek içermiyor; 3.000 skill'de liste neredeyse yalnızca
    adlardan oluştuğu için eşleşme ipucu daha az.
  - Örneklem küçük (8 ve 30 istek); fark kısmen rastlantı olabilir.
- **Sonuç:** kapıdaki +63 puanlık fark bu istek setine ve bu düzeneğe özgüdür; gerçek kullanımdaki farkın büyüklüğü
  için bir tahmin değildir.

**Aşama 1 ölçümleri ve kararlar** (2026-12-28, dal `phase1-mvp`)
- **Embedding eklenmedi.** RRF hibrit, SkillRet train havuzunda 2.000 istekte BM25F'in altında kaldı
  (R@5 farkı −4,1 puan, %95 GA [−5,4; −2,8]) ve kısa TR/EN setinde de üstün çıkmadı (EN −6,0 [−13,0; +1,0];
  TR +2,0 [−5,0; +9,0]). Ön kurala göre karar: yalnızca BM25F.
- **Türkçe getirme açığı:** katalog İngilizce olduğundan Türkçe isteklerde R@5 yöntemlerin hepsinde düşük
  (BM25F 18, e5 5, hibrit 20; İngilizcede 49 / 26 / 43). Çok dilli embedding bunu kapatmadı. Çözüm sonraki
  aşamada aranacak (ör. isteğin ya da açıklamaların çevirisi, çift dilli alan).
- **Getirme darboğazı:** kapının 30 isteğinde gerçek yönlendirici (BM25F) hedefi ilk 3'e 30'da 6 kez koyuyor;
  kabul edilen ikizler de sayılırsa 7 (hibritte 7 ve 9). Kapıdaki 25/30 benimseme oranı elle doğru verilen önerilerle alınmıştı; bu yüzden asıl sınır
  **öneri doğruluğu**, benimseme değil.
- **SkillRet BM25 yeniden üretimi:** makalenin 9 sayısının 9'u da birebir tuttu; bizim BM25F'imiz aynı veride
  NDCG@10 64,83 (makalenin BM25'i 51,69). Gövde metni indekslenmiyor; gövde deneyi §4.4'te duruyor.
- **Gövde deneyi yapıldı** (2026-12-28, train havuzu, `experiments/phase2/`): tam gövde alanı (ağırlık 0,1) ve istekte her
  kelimeyi bir kez saymak R@5'i 48,2'den 66,3'e, kısa TR setinde 18'den 33'e, kapı isteklerinde ilk 3'ü (ikizlerle)
  7/30'dan 13/30'a çıkardı. Kullanıcı onayıyla yönlendiriciye eklendi; indeks artık SQLite dosyası,
  yalnızca stdlib, 10.123 skill'de yönlendirme p95 7,0 ms. Türkçe çeviri alanı her istekte
  aranınca İngilizceyi bozdu; yalnızca Türkçe isteklerde +7 puan [0; 14], kanıtlanmadı. Kazanç SkillRet'te şişkin olabilir.

### 5.1 Kapı geçilemezse alternatifler
1. **Dinamik bağlama:** öneri yerine skill'i yerel listeye anlık sokmak; model yerel seçim davranışını kullanır.
2. **Liste düzenleyici:** `SessionStart` anında proje bağlamına göre hangi skill'lerin açıklamasıyla
   listeleneceğini seçmek (`skillOverrides` ile). Ayarların oturum içinde yeniden yüklenip yüklenmediği doğrulanacak.
3. **Yalnızca benchmark:** projeyi ölçülmüş negatif sonuç ve Türkçe/çok turlu benchmark eklentisi olarak yayınlamak.

## 6. Senden beklenen
- Deneme turundan (15 çağrı) sonra: abonelik kotasından ne kadar gittiği.
- Sonra ayrı onaylar: kapı deneyi (90 çağrı), yanlış öneri denemesi (5) ve dinamik bağlama denemesi (yaklaşık 6).
- 50 istek: 25 Türkçe ve 25 İngilizce, senin yazımın. Örnek skill listesi `data/user_queries/SKILL_LIST.md` dosyasında.
