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

## 2026-12-27: Oturum 2: Gece veri çekme otomasyonu

- `upstream-snapshot.yml` eklendi (PLAN.md §7).
- Dört depoda toplam 925 `SKILL.md` ölçüldü; ComposioHQ'daki 768 tanesi aynı şablon açıklamayı kullanıyor.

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
