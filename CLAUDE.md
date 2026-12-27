# route-my-skills: proje kuralları

Claude Code ve Claude masaüstü için açık kaynak, yerel ve hızlı skill yönlendirici.
Yol haritası: `docs/PLAN.md` · Rakip analizi: `docs/RESEARCH.md` · Oturum günlüğü: `docs/GUNLUK.md`

## Oturum başında
1. `docs/GUNLUK.md` dosyasının son girdisini oku ve "Sonraki adım" kısmından devam et.
2. `docs/PLAN.md` dosyasında hangi aşamada olduğunu kontrol et.

## Oturum sonunda
`docs/GUNLUK.md` dosyasına tarihli bir girdi ekle: ne yapıldı, ölçülen sayılar, kararlar, sonraki adım.
PLAN.md'de değişen kararları güncelle.

## Kurallar
- **Önce ölçüm, sonra iyileştirme.** Sayı uydurma. Ölçülmemiş bir sonucu "ölçülecek" diye işaretle.
- **Kilitli test seti** (`data/queries/test*`) ayar ya da eşik seçimi için kullanılmaz. Ayar yalnızca `dev` ile yapılır.
- README İngilizce, ayrıca kısa bir Türkçe özet içerir. Kod, yorumlar ve değişken adları İngilizce. `docs/` içindeki
  planlama belgeleri Türkçe olabilir.
- Az bağımlılık. Hook yolunda yalnızca stdlib ve numpy kullanılır. Çalışma anında internet gerekmez.
- Windows, macOS ve Linux desteklenir. Yollar için `pathlib` kullan, shell'e özgü varsayımlardan kaçın.
- Katalog verisinde lisansa uy: yalnızca yeniden dağıtıma izin veren lisanslar; kaynak ve commit SHA'sını kaydet.
- Sırları (API anahtarı vb.) asla depoya yazma. Anahtarlar yalnızca ortam değişkeninden okunur.
- Testler pytest ile yazılır. Lisans MIT.

## Git
- Kimlik: `Gökhan Rauf Yangel <HanRagel@users.noreply.github.com>` (yerel repo config'inde ayarlı).
- Commit mesajlarına ve PR metinlerine `Co-Authored-By`, `Claude-Session` ya da "Generated with Claude Code" gibi
  imza satırları **eklenmez**. Claude Code'un varsayılan imzası da buna dahildir.
- Doğrudan `main` dalına gönderilebilir.
- **Depo public.** Her push'tan önce `python -I tools/prepush_scan.py` çalıştırılır. Betik gönderilecek
  değişiklikleri (metin ve ikili dosyalar ile commit mesajları) anahtar, parola, token, kişisel e-posta ve
  kullanıcı yolu (`C:\Users\<ad>`, `/home/<ad>`, `/Users/<ad>`) için tarar. Bir şey bulunursa **push yapılmaz**,
  kullanıcıya söylenir. Yerel `.git/hooks/pre-push` aynı betiği çalıştırır, ama elle çalıştırmanın yerini tutmaz.
- Ham deney çıktıları (stream-json, debug kayıtları), indirilen modeller ve veri setleri depoya girmez
  (`.gitignore`). Depoya yalnızca kişisel bilgi içermeyen özetler eklenir.
