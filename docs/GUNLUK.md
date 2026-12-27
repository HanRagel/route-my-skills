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
