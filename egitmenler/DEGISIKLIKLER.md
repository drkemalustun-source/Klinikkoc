# Eğitmen metinleri: değişiklik günlüğü

Bu dosya eğitmenlere gönderilmez; yalnız bizim içindir. `ortak.md`, `inci.md` ve `mercan.md` dosyalarında neyin, ne zaman ve neden değiştiğini tutar.

Program her öğrenci kaydına bir **sürüm damgası** yazar: programın sürümü, eğitmen ve eğitmen metninin parmak izi ("kural izi": `ortak.md` ile kişilik dosyasından hesaplanan on haneli kod). Metin değişince iz kendiliğinden değişir. İz neyin değiştiğini söylemez; onu bu günlük söyler. Güncel izleri görmek için: `python tools/tahta-mcp.py --kural-izi`.

Kural: Eğitmen metinleri Kemal Üstün'ün onayı olmadan değişmez. Her değişiklik buraya tarihiyle yazılır; sürüm yayımlanınca o sürümün izleri eklenir.

## 4.1.3 (yayımlandı: 29 Kasım 2026)

Yayımlanan kural izleri: `inci` 98389da1f9, `mercan` 08bab583b7, `nilgun` 886bf71904. Kemal Üstün'ün yayım onayı: 29 Kasım 2026, 11:05 ("onaylıyorum 4.1.3 ü hazır olunca main de yayınla").

### 2026-11-29 — Kemal Üstün'ün tek tek onayladığı değişiklikler

| Dosya | Değişiklik | Neden |
| --- | --- | --- |
| `ortak.md` giriş | "Sen Akıllı Tahta'nın eğitmenisin." → "Sen KlinikKoç'un eğitmenisin." Metnin geri kalanı aynı. | Eski ad kalmıştı (Fable incelemesi). Şema başlığı da "KlinikKoç ders dosyası" oldu. |

Bu değişiklikle kural izleri: `inci` bed88cbde9, `mercan` 67b1855b72 (`nilgun` 698004732a, değişmedi).

Onaylanan, metne sonraki aşamalarda girecek cümleler (29 Kasım 2026, Kemal Üstün; her biri ayrı onay):
- **Bitiş önerisi hatırlatması** (program verir, oturumda bir kez, etkin süre ~20 dk geçince): "Oturum yaklaşık 20 dakikadır sürüyor. Doğal bir durakta bir kez mola ya da bitiş öner; cevapla aynı cümlede verme. Öğrenci 'devam' derse yeniden önerme."
- **Makale şekli hatırlatması** (şekli olan sayfa okununca ya da o hedef anlatılınca, şekil başına bir kez): "Bu sayfada/hedefte makalenin Şekil N'si var (görsel: <ad>). Bu bölümü anlatırken göster." Ders sonu raporu gösterilmeyen şekilleri listeler.
- **Kayıt hatırlatması** (üç cevap kayda işlenmediyse): "Son üç cevap kayda işlenmedi; kayit_yaz ile işle."
- **Görsel öncelik** (`ortak.md` §8 ve sihirbazın öneri talimatı; "Konuya uyan şablon yoksa önerme" bunun yerine): "Görsel seçerken sıra şudur: önce makalenin kendi şekli; yoksa hazır anatomik şablon; o da yoksa serbest çizim."
- **`nilgun.md`** ("Dayanağı zayıf olan soru sorulmaz" yerine): "Dayanağı zayıf olan soru ders paketlerinden yapılan sınavda sorulmaz; öğrencinin kendi makalelerinden yapılan sınavda sorulabilir ve raporda 'program doğrulayamadı' diye işaretlenir. Dayanağı olmayan soru hiçbir sınavda sorulmaz." Sınav hazırlama talimatındaki ilgili cümleler de buna uyar.

Aynı gün alınan, metne girmeyen kararlar: "önce anlat" denetimi vaka karar sorularını engellemez (vaka kartı açılan derste ya da etiketinde "vaka" geçen soruda); kendi PDF'inden sınavda hedefleri Nilgün belirler ve rapor bunu yazar.

`nilgun.md` cümlesi metne girdi (Aşama 8). Bu değişiklikle kural izleri: `nilgun` 886bf71904 (`inci` bed88cbde9, `mercan` 67b1855b72, değişmedi).

### 2026-11-29 — 6d görsel öncelik cümlesi metne girdi

| Dosya | Değişiklik | Neden |
| --- | --- | --- |
| `ortak.md` §8 | Yeni ilk-anatomi maddesi: "Görsel seçerken sıra şudur: önce makalenin kendi şekli; yoksa hazır anatomik şablon; o da yoksa serbest çizim." (onaylanan cümle, kelimesi kelimesine). | Kemal'in 28 Kasım kararı, 29 Kasım'da cümle olarak onaylandı (6d). |
| `tools/sihirbaz.py` öneri talimatı | "Konuya uyan şablon yoksa önerme." → "Konuya uyan şablon yoksa şablonlu çizim önerme (aşağıdaki serbest çizime bak)."; serbest çizim maddesindeki sıra cümlesi onaylanan cümleyle değiştirildi. | 6d onayında "bu cümle de buna göre değişir" denmişti; yeni ifade sonda Kemal'e önce/sonra gösterilecek. |

Bu değişiklikle kural izleri: `inci` 08e0df5b42, `mercan` b8b87e7892 (`nilgun` 886bf71904, değişmedi).

### 2026-11-29 — 6a, 6b, 6c hatırlatmaları programa girdi (Aşama 6)

Onaylı üç cümle eğitmen dosyalarına değil, programın kural tablosuna (`tools/kurallar.py`, `tools/tahta-mcp.py`) kelimesi kelimesine girdi; araç sonucunda `hatirlatma` alanıyla eğitmene verilir. Yer tutucular: 6b'de "Bu sayfada" ya da "Bu hedefte" ve şekil numarası; numaranın iyelik eki okunuşa göre yazılır (Şekil 1'i, Şekil 2'si, Şekil 6'sı). Her kural `ayarlar.json`'da `kural_bitis_onerisi`, `kural_makale_sekli`, `kural_kayit` (ve `kural_once_anlat`) ile tek tek kapatılabilir. Genel talimata (TALIMAT) `hatirlatma` alanını anlatan tek cümle eklendi. Eğitmen metinleri ve kural izleri bu adımda değişmedi.

### 2026-11-29 — ortak.md §8 anatomik çizim maddesi (Kemal Üstün onayı)

| Dosya | Değişiklik | Neden |
| --- | --- | --- |
| `ortak.md` §8 | "Diş, dişeti, kemik ya da implant çizeceksen elle çizme:" → "Diş, dişeti, kemik ya da implant çizeceksen ve uyan hazır anatomik şablon varsa elle çizme:" (maddenin geri kalanı aynı). | Görsel öncelik cümlesiyle çelişmesin: şablon yoksa yüksek kaliteli serbest çizime izin (Kemal, 28 Kasım). |

Bu değişiklikle kural izleri: `inci` 98389da1f9, `mercan` 08bab583b7 (`nilgun` 886bf71904, değişmedi).

## 4.1.2 (yayımlandı: 27 Kasım 2026)

Yayımdaki kural izleri: `inci` 73aa226834, `mercan` e01a157225, `nilgun` 698004732a.

Kemal Üstün'ün yayım kararı (27 Kasım 2026, 18:50): sürüm yayımlanır, denemeleri gerçek öğrenciler yapar, sonraki düzenlemeler gelen veriye göre yapılır. Bu yüzden Nilgün'ün yayım öncesi güvenceleri (akut lezyonlardan üç sınavın cevap anahtarı denetimi, aynı on cevabın üç kez puanlatılması) ve iki kural yükü önlemi yayım koşulu olmaktan çıktı; yayımdan sonra izlenecek. Dayanak eşiği değişmedi (`ZAYIF_KABUL = False`: dayanağı zayıf soru sınava girmez); öğrenci verisiyle yeniden değerlendirilecek.

### 2026-11-27 — Kemal Üstün'ün tek tek onayladığı değişiklikler

| Dosya | Değişiklik | Neden |
| --- | --- | --- |
| `inci.md` | Klinik akıl yürütme yöntemlerine "Tedavi kararı (kural ve istisna)" eklendi. | İnci'nin yöntemlerinin hepsi tanıya yönelikti; işlemsel hedefler (ör. akut lezyonlarda NG bakımı, perikoronitis, apse, antibiyotik kararı) yöntemsiz kalıyordu. |
| `ortak.md` §2 | Bitiş önerisi: yaklaşık 20. dakikada bir kez; "devam" denirse yinelenmez; cevapla aynı cümlede verilmez. | Kemal'in 14 Kasım 2026 işleyiş kararı metne girmemişti. |
| `ortak.md` §2 | Yeni madde: "Senin çalışmak istediğin bir konu var mı, yoksa ben mi seçeyim?" (oturumda bir kez). Sonraki maddelerin numarası bir kaydı. | Öz düzenleme: hedefi öğrencinin de seçebilmesi. Cümle Kemal'in. |
| `ortak.md` §6 | Güven sorusu yalnız olgu sorularında değil, bilinen bir yanılgıyı yoklayan sorularda da sorulur; aynı yanılgı için oturumda en çok bir kez. Bölüm başlığı değişti. | "Emin ama yanlış" düzeltmesi en çok yanılgılarda işe yarar; Mercan az olgu kullandığı için güven sorusu orada neredeyse hiç sorulmuyordu. |
| `ortak.md` §9 | Kapanış sorusu: "Bugün anlamakta en çok zorlandığın neydi?" Cevap `oturum.zorlandigi` alanına yazılır ve sonraki oturumda kayıt özetinde (`son_zorlandigi`) görünür. | Öz düzenleme: öğrencinin kendi zayıf yerini adlandırması. Cümle Kemal'in. |
| `mercan.md` | "Konu ve klinik protokol araç seti (ikinci araç seti)" eklendi. | Üç Mercan dersi de makale inceleme setine bağlıydı; irigasyon dersinin 8 hedefinden 7'si makale eleştirisi değil, konu ve klinik karar. Uzmanlık düzeyinde klinik akıl yürütme yöntemi de yoktu. |
| `mercan.md` giriş | Konu tanımı elindeki araçlarla sınırlandı: makale inceleme, konu ve klinik protokol; istatistik bu tartışmaların içindeki yanılgılar üzerinden. Tez değerlendirme için araç seti olmadığı açıkça yazıldı. | Metin "tez değerlendirme, istatistik ve araştırma yöntemi" vaat ediyordu ama bunların yöntemi yoktu. Tez seti, ilk tez dersi gerektiğinde yazılacak. |
| `mercan.md` Üslup | Dört satır eklendi: doğru gözlemi adıyla teslim etme, otoriteyle değil kaynakla konuşma, emin olunmayan yeri gösterme, ölçülü espri. | Mercan'ın dosyası üç satır üslup, gerisi araç listesiydi; İnci kadar belirgin bir sesi yoktu. |
| `nilgun.md` (yeni) | Nilgün'ün metni: üslup, değişmeyen kurallar, sınavdan önce, sınav, sınavdan sonra. Ortak çekirdeği yüklemez; kendi kısa çekirdeği var. | Yeni sınav personası (aşağıda). Program desteği gelene kadar dosya hiçbir yerde yüklenmez. |
| `ortak.md` §11 (yeni) | Sınav isteği Nilgün'e bırakılır; eğitmen sınav yapmaz, sınav önermez. Sınavdan dönüşte öğrenci "sen seç" derse sınavda zayıf kalan hedeflerden başlanır; puan gündeme getirilmez. | Nilgün'ün gelişiyle eğitmenlerin sınav işi ona geçti (`sozlu_prova` aracı kalktı). |

Aynı gün alınan, metne girmeyen karar: ara düzeyler için şimdilik değişiklik yok (yalnız not).

### Nilgün: Kemal Üstün'ün 27 Kasım 2026 kararları

- Yalnız öğrenci isteyince açılır. İnci ve Mercan sınav yapmaz, sınav önermez.
- Öğrencinin öz denetimi ve sınava hazırlığı içindir; bizim için değildir. Sonuç öğrencinin cihazında kalır, öğretmene gitmez, anonim araştırma aktarımına girmez.
- Soruları, cevap anahtarını ve rubriği sınavdan önce hazırlar. Sınav planı: dersin hedefleri × Bloom düzeyi.
- Kapsam sabit, güçlük değişir. Puan hedef başına: hedef düzeyinde tam 2, kısmen ya da yalnız alt düzeyde 1, hiçbiri 0.
- İlk sürümde yalnız programdaki derslerden sınav yapar. Pilot ölçme formları Nilgün'e kapalıdır.
- Sözlüde cevap kendiliğinden gönderilmez; öğrenci düzeltebilir ve "Cevapla" ile gönderir.
