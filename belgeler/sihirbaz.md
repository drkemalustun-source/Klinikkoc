# Ders hazırlama sihirbazı

Sihirbaz, öğretmenin bir dersi dosya yazmadan, ekrandan adım adım tanımlamasını sağlar. **Sihirbaz önerir,
öğretmen onaylar**: onaylanmayan hiçbir şey derse girmez. Sonunda iki zip paketi çıkar.

Açmak için: KlinikKoç'u başlatın, ana sayfanın altındaki **Öğretmen: ders hazırlama sihirbazı** bağlantısına
basın (ya da `http://localhost:8810/sihirbaz.html`). Sayfa yalnız bu bilgisayardaki KlinikKoç sunucusuyla çalışır.

## Adımlar

1. **Ders kartı**: başlık, süre, düzey (Lisans/Uzmanlık), eğitmen (İnci lisans, Mercan uzmanlık).
2. **Makaleler**: DOI'leri ya da kaynakçayı yapıştırın. Künye, özet ve açık erişim bilgisi Crossref ve
   OpenAlex'ten gelir. İnternet yoksa makale yine eklenir; sonra **Eksik künyeleri yeniden sor**.
   Bir makale "ana kaynak" yapılabilir. Pakete makalenin kendisi değil, yalnız künyesi girer
   (bkz. [makaleler.md](makaleler.md)).
3. **Ders notu ve vakalar**: Word (.docx), PDF, .txt ya da .md not bırakın; başlıklarından (Word'de
   Başlık 1/Başlık 2 biçemi) bölümlere ayrılır. Eski .doc biçimi okunmaz, Word'de .docx olarak kaydedin.
   Vaka kartı (.json) ya da kart ve görsellerinin zip'i bırakılabilir ([vaka-karti.md](vaka-karti.md)).
4. **Sorular ve eğitimde dikkat edilecekler**: eğitmenin uyacağı notlar, bilinen yanılgılar, kendi sorularınız.
5. **Öneriler ve onay**:
   - **Hızlı öneriler (internetsiz)**: not başlıklarından hedef taslakları, fiilden Bloom düzeyi, notta geçen
     terimler, hedef başına bir açık uçlu soru. Kaba bir başlangıçtır.
   - **Claude'un önerileri**: Claude masaüstünde canlı tahta kuruluysa *"… dersi için sihirbaz önerilerini
     hazırla"* yazın. Claude notu ve makale özetlerini okur (`sihirbaz_oku`), hedef, Bloom, terim, seçmeli/açık
     soru, örnek cevap, rubrik ve yanılgı önerir (`sihirbaz_oner`). Öneriler sayfaya gelir.
   - Her öneriyi **düzeltip kabul edin** ya da **silin**.
6. **Denetle ve paketle**: eksikler kırmızı, dikkat edilecekler sarı görünür. Kırmızı kalmayınca **Paketle**.

## Paylaşım kademeleri

Her not, vaka ve soru için bir kademe seçilir:

| Kademe | Açık paket (`<ders>-acik.zip`) | Fakülte paketi (`<ders>-fakulte.zip`) | Bu bilgisayar |
|---|---|---|---|
| Herkese açık (CC BY) | var | var | var |
| Yalnız fakülte | yok | var | var |
| Hiç paylaşılmaz | yok | yok | var |

- Fakülte paketi `ozel-<ders>` adıyla kurulur ve açık depoya hiç girmez; vakaları `ozel-` önekini alır.
- Pakette olmayan not bölümleri için eğitmene "bu kısmı bu pakette okuyamıyorum" demesi söylenir.
- Paketlerken ders bu bilgisayara bütün kademeleriyle (`lessons/ozel-<ders>`) kurulur; canlı tahtada hemen
  denenebilir.
- **Elle eklenen dosyalar yalnız bu bilgisayarda kalır** (Kemal, 29 Kasım 2026: "Yalnız benim bilgisayarımda
  kalsın"). Kurulu derse elle konan `ders.json` (ör. Claude Code ile yazılmış ders) ve sihirbazın üretmediği yan
  dosyaları (`ders.js`, `kaynak-dizini.*`, `vaka-paketi.*`, görseller) yeniden kurulumda silinmez; ama kopya
  denetiminden geçmedikleri için **hiçbir pakete** (açık, fakülte) ve dolayısıyla hiçbir öğrenci arşivine girmez. 9. adım
  ve Paketle sonucu bunları şu cümleyle listeler: "Elle eklenen dosyalar yalnız bu bilgisayarda kalır; paylaşmak için
  sihirbazda 'taslağa al' deyin." (4.1.2 bunları kurulu dersten de siliyordu; 4.1.3'ün ilk taslağı fakülte paketine
  koyuyordu, yayından önce geri alındı.)

## Onay bekleyen içerik (4.1.3)

Üç tür içerik, öğretmen sihirbazda onaylamadan hiçbir pakete girmez:

- **Claude'un eklediği not.** Claude, öğretmenin gösterdiği bir dosyayı taslağa ekleyebilir (`sihirbaz_not_ekle`); kendi
  yazdığı metni not olarak ekleyemez. Not 3. adımda "Claude ekledi, öğretmen onayı bekliyor" diye görünür ve
  "Hiç paylaşılmaz" durumunda başlar. Öğretmen paylaşım kademesini seçip **Onayla** deyene kadar not pakete girmez,
  bu bilgisayardaki derse kurulmaz ve önerilere kaynak olmaz. Claude ayrıca boş bir taslak açabilir (`sihirbaz_taslak_ac`).
- **Serbest çizim.** Çizim öğesinin türü `sablon` (hazır anatomik şablon), `serbest` ya da `kavram` olabilir. Serbest
  çizim tam bir `draw` komutu taşır ve komut sözlüğünden geçer. 5. adımda küçük tahtada görünür; öğretmen
  **Önizledim, onayla** demeden pakete girmez. Çizim değişirse onay düşer. Görsel sırası: önce makalenin kendi şekli,
  yoksa hazır şablon, o da yoksa serbest çizim.
- **Kavramsal çizim.** `kavram` türü bir kavramsal şablon taşır (bugün yalnız `orman-grafigi`; anatomik şablon ya da
  bilinmeyen ad kabul edilmez). Verisi komut sözlüğündeki şemayla denetlenir; uyarısı olan çizim onaylanamaz.
  Kaynak gösterilen makale (`veri.kaynak.makale`) taslağın makale listesinde olmalıdır; kısa adını program yazar.
  Kaynağı olmayan grafik onaylanabilir, ama altında "Taslak: veriler kaynaktan doğrulanmadı" notuyla çizilir.
  5. adımda **＋ Orman grafiği ekle** bir kart açar: etki ölçüsü, çalışma tablosu (çalışma, etki, alt, üst, ağırlık),
  özet, yön yazıları ve kaynak (taslağın makalelerinden seçilir, sayfa). Grafik yazdıkça soldaki küçük tahtada
  çizilir; alan değişince kendiliğinden kaydedilir. Sayı 0,85 ya da 0.85 diye yazılabilir. Veri değişirse onay düşer.
- **Anlatım bölümü.** Canlı tahtada biten anlatımlar bu bilgisayarda bir günlüğe yazılır (veri klasörü,
  `anlatim-gunlugu/`; pakete girmez). Öğretmen Claude'a "bu anlatımı bölüm olarak kaydet" deyince (`anlatimi_kaydet`)
  seçilen anlatımlar bir **bölüm önerisine** çevrilir. Öneri 8. adımda küçük tahtada adım adım önizlenir; okunan
  metin düzeltilebilir, adım çıkarılabilir. Oynatıcının yapamadığı canlı tahta özellikleri (çizim canlandırması,
  işaretleme sorusu, etiket sürükleme, tabloda "?" hücresi, video bitince anlatım) o adımda "Yalnız canlı tahtada"
  diye gösterilir. Onaylanan bölüm taslağın `bolumler` listesine geçer; varsayılan kademesi "Yalnız fakülte"dir.

Paketle, onaylı bölümlerden dersin oynatıcı dosyasını (`ders.json`, `ders.js`) üretir; yeni şekil ya da alan kullanan
ders `gereken_surum` taşır. Onaylı bölüm yoksa `ders.json` üretilmez. Kaydedilen bölümün hazır sesi yoktur; oynatıcı
tarayıcının sesiyle okur. Bölümde makalenin metni ya da şeklin kendisi bulunmaz (yalnız görselin kimliği ve `kaynak`
komutu).

**Alıntı taşıyan bölüm ve çizim yalnız öğretmenin bilgisayarında kalır.** Makaleye yasal erişimi olan öğretmen,
makalenin metnini kendi bilgisayarındaki dersinde serbestçe kullanabilir; öğrenciye giden pakette ise telifli hiçbir
şey olmaz, yalnız "hazırlık" olur (künye, DOI, sayfa bağlantısı, şekil kesme tarifi). Bu yüzden bir bölümün ya da
serbest çizimin metni yayımlanmış makaleye benziyorsa, bu bilgisayardaki makale metninden, "Hiç paylaşılmaz" bir
nottan ya da onay bekleyen bir nottan alıntı taşıyorsa:

- bölüm ya da çizim **onaylanabilir** ve bu bilgisayara kurulan derste durur (canlı tahtada ve oynatıcıda kullanılır);
- **hiçbir pakete girmez** (açık, fakülte); öğrencinin kurduğu derste ve onun arşivinde bulunmaz;
- önizlemede "Yalnız bu bilgisayarda: Bu bölümde makaleden alıntı var; yalnız sizin bilgisayarınızda kullanılır,
  paketlere girmez." bildirimi ve nedeni görünür; 9. adımda ve Paketle sonucunda pakete girmeyenler listelenir.

Pakete girmesi için metni kendi sözlerinizle yazın (ya da alıntı bir nottansa bölümün kademesini notunkiyle aynı yapın).

**"Yalnız fakülte" nottan alıntı: içerik notun kademesini alır.** Öğretmenin kendi notu, seçtiği kademeyi taşır. Tek
alıntısı "Yalnız fakülte" bir nottan olan içerik (açık bölüm, açık soru, çizim, önemli nokta, dikkat edilecek, yanılgı)
**fakülte paketine ve bu bilgisayardaki derse girer, açık pakete girmez**. Bildirimi: "Bu öge 'Yalnız fakülte'
notunuzdan alıntı; herkese açık pakete girmez." Birden çok kaynaktan alıntı varsa en kapalısı geçerlidir: aynı cümle
makalenin metninde ya da "Hiç paylaşılmaz" bir notta da geçiyorsa içerik yalnız bu bilgisayarda kalır. Paketle sonucu
iki listeyi ayrı gösterir: hiçbir pakete girmeyenler ve yalnız açık pakete girmeyenler.

Aynı kural öğretmenin yazdığı (ya da Claude'un önerip öğretmenin kabul ettiği) liste ögelerine de uygulanır: **önemli
noktalar, dikkat edilecekler, yanılgılar, sorular** (metin, seçenekler, örnek cevap, rubrik, gerekçe) ve **şablon
çiziminin başlığı ile tarifi**. Alıntı taşıyan öge bu bilgisayardaki derste kalır; makale metninden ya da paylaşılmayan
nottan alıntı taşıyorsa hiçbir pakete girmez, dersin geri kalanı olağan biçimde paketlenir. Bildirim ögenin altında
("Yalnız bu bilgisayarda: Bu önemli noktada … alıntı var …" ve "Neden?"), 9. adımda ve Paketle sonucunda görünür. Önemli
nokta, dikkat edilecek ve yanılgının kademesi yoktur; her pakete girdikleri için "Herkese açık" gibi denetlenirler:
"Yalnız fakülte" bir nottan aynen alınan önemli nokta fakülte paketine girer, açık pakete girmez. Sorunun kademesi
notunkiyle aynıysa soru olağan biçimde pakete girer.

Denetim şu alanlara da uygulanır:

- **Makale şeklinin başlığı ve açıklaması** (alt yazı makaleden aynen alınabilir) ve **hedef metni.** Bunlar paketten
  çıkarılamaz (şekli bölümler, hedefi bölümler, sorular ve vakalar kimliğiyle gösterir): öge pakette kalır, alıntı
  taşıyan yazısının yerinde giremediği pakette "(metin öğretmenin bilgisayarında)" yazar. Bu bilgisayardaki derste yazı
  olduğu gibi durur.
- **Öğrenciye kısa açıklama:** giremediği pakete yazılmaz.
- **Vaka kartının yazıları:** vakanın kendi kademesi vardır (soru gibi); alıntı taşıyan vaka, alıntı yaptığı kaynağın
  gidebildiği pakete girer.

**Vaka kartının gösterdiği yanılgı ve bölüm.** Vaka kartı dersin bir yanılgısını (`yanilgi`) ya da bölümünü
(`takilirsa.bolum`) kimliğiyle gösterebilir. O yanılgı bir pakete girmiyorsa pakette kimliği ve hedefiyle kalır, metninin
yerinde "(metin öğretmenin bilgisayarında)" yazar; o bölüm pakete girmiyorsa paketteki kart kopyasından yalnız
`takilirsa.bolum` çıkarılır. Böylece öğrencinin bilgisayarında vaka denetimi geçer. Öğretmenin kendi kartı ve bu
bilgisayardaki ders değişmez. Hiçbir vakanın göstermediği, pakete girmeyen yanılgı pakette hiç bulunmaz.

Denetimden geçmeyen alanlar: terimler (tek sözcük ya da kısa söz), video başlığı ve dersin başlığı (kısa adlar; 10
sözcüklük bir alıntı beklenmez, makalenin başlığı ise künyedir), makalenin künyesi.

Alıntı denetimi (kopya denetimi) şöyle çalışır:

- Öğrenciye görünen ya da okunan her yazıya bakılır: okunan metin, tahta yazıları, şekil ve kutu yazıları, maddeler,
  tablo hücreleri, başlıklar, grafik etiketleri, anatomik şablonun etiket yazıları (`labels[].text`) ve **kaynak etiketi** (📄 düğmesinin yazısı). Yazılar okuma sırasıyla
  birleştirilir; şekillere ya da maddelere bölünmüş bir cümle birleşince yine bulunur.
- Bölüm adımlarının öteki alanları (kimlik, `basis`, ...) ve bölümün hedef listesi de `ders.json`'a aynen girer;
  her yazısı tek başına aranır (ör. taslağa alınan elle yazılmış dersin `basis` alanında not cümlesi).
- Karşılaştırmadan önce iki taraf da aynı biçime indirilir: Unicode NFKC (ayrışık harfler birleşir, ﬁ/ﬂ gibi bağlı
  harfler açılır), yumuşak tire ve sıfır genişlikli karakterler silinir, Türkçe I/İ/ı/i tek harfe iner ve büyük-küçük
  harf farkı kalkar; noktalama ve boşluk sayılmaz. Tümü büyük harfle (Türkçe kuralıyla ya da değil) yazılmış alıntı da
  yakalanır.
- **Aynen alıntı:** art arda 10 sözcük kaynakla aynıysa.
- **Parçalı alıntı:** bir adımda, en az 5 sözcüklük aynı parçaların toplamı 20 sözcüğe ulaşıyorsa (sırası
  karıştırılmış ya da araya başka yazı girmiş alıntı). Sayılar ve iki harfli kısaltmalar toplamda sayılmaz.
- Makalenin künyesi (kısa adı, başlığı, atfı) alıntı sayılmaz; pakette zaten vardır.
- Kaynak etiketi kısa bir künyedir (ör. "Su ve ark. 2010, s. 8"): **en çok 120 karakter**. Kısa künye her pakete
  girer. Daha uzun etiketli bölüm de yalnız bu bilgisayarda kalır.
- **Ögelere bölünmüş alıntı (yalnız uyarı):** denetim her ögeyi tek başına yapar. Paketle ayrıca her pakete giren
  bütün yazıya (hedefler, önemli noktalar, dikkat edilecekler, yanılgılar, sorular, çizimler, şekil yazıları, bölümler,
  vakalar, üst bilgi) birlikte bakar: bir kaynağın (makale metni ya da o paketten daha kapalı bir not) en az 5
  sözcüklük aynı parçaları ögeler boyunca toplam **40 sözcüğe** ulaşırsa Paketle sonucunda uyarı çıkar ve ögeler
  listelenir ("… birden çok ögeye bölünmüş bir alıntı olabilir …"). Paketleme durmaz. Toplamda parçaların bütün
  sözcükleri sayılır; aynı yazı iki dosyada (ör. hedef hem `egitmen.json`'da hem `ders.json`'da) bir kez sayılır.
- **Sınırı:** program yalnız aynen (ya da parçalara bölünmüş) kopyayı yakalar. Başka sözcüklerle yeniden yazılmış ya
  da çevrilmiş bir alıntıyı yakalamaz; önizlemede metni okumak öğretmenin işidir.

Derste **elle yazılmış bir `ders.json`** varsa 9. adımda "Taslağa al" görünür. Bir kez yapılır: bölümler taslağa
geçer, özgün dosyanın kopyası taslak klasöründe saklanır, sonraki paketlemelerde `ders.json` taslaktan üretilir.
Taslağa alınan dersin bölümleri "Yalnız fakülte" kademesinde gelir ve öteki bölümler gibi kopya denetiminden geçer;
üst bilgisi (künye, hedefler, yanılgılar, yazarlar, dilimler, ses bildirimi, görsel tanımları) **yalnız fakülte
paketine** ve bu bilgisayardaki derse girer. Üst bilgi de kopya denetiminden geçer ("Yalnız fakülte" içerik gibi):
makale metninden, "Hiç paylaşılmaz" ya da onay bekleyen nottan alıntı taşıyan yazısının yerinde fakülte paketinde
"(metin öğretmenin bilgisayarında)" yazar (üst bilgi çıkarılmaz; bölümler hedeflere ve görsellere bağlıdır); bu
bilgisayardaki derste yazı olduğu gibi durur. Öğrenciye okunmayan yapı alanlarındaki yazılar da (kimlik, düzey, ses
bildiriminin yolu...) tek tek aranır.

**Taslağa alınan görseller** (son denetim, 29 Kasım 2026): elle yazılmış dersin görsel dosyaları (ör. `assets/fig2.jpg`)
kopya denetiminden geçemez; makaleden kesilmiş bir şekil olabilir. Bu yüzden 9. adımda "Taslağa alınan görseller"
listesinde her biri "onayınızı bekliyor" diye görünür (Claude'un eklediği not ve serbest çizimle aynı düzen). Öğretmen
görseli görüp **Önizledim, onayla** diyene kadar görsel hiçbir pakete girmez; onu gösteren bölüm de yalnız bu
bilgisayarda kalır ("Bu bölümde onayınızı bekleyen bir görsel var (…); görseli 9. adımda onaylayana kadar yalnız sizin
bilgisayarınızda kullanılır, paketlere girmez."). Onaylanan görsel yalnız fakülte paketine girer. Onay dosyanın
özetine bağlıdır: dosya değişirse onay düşer. Makaleden kesildiği bilinen görsel (tanımında `makaleden` var, Paketle'nin
makaleden çizdiği dosya ya da taslaktaki bir makale şekliyle aynı kimlik) "makaleden · yalnız bu bilgisayarda" diye
görünür, onaylanamaz ve hiçbir pakete girmez; makale şekliyle aynı kimliği taşıyorsa pakete sihirbazın (makaleden)
tanımı girer. Onayı yalnız öğretmen verir (Claude'un araç süreci veremez).

Açık paketin `ders.json`'ı yalnız sihirbazın kendi alanlarından (başlık, düzey, süre, sihirbazdaki hedefler, makale şekilleri) ve
kademesi "Herkese açık" olan onaylı bölümlerden kurulur. Taslağa alınmış bir bölümü öğretmen 8. adımda tek tek
"Herkese açık" yapabilir; bölüm elle yazılmış dersin hedefine ya da elle eklenmiş görseline bağlıysa denetim durdurur.
Taslağa alınmayan elle yazılmış ders bu bilgisayarda olduğu gibi kalır; hiçbir pakete girmez. Taslağı olmayan derslerde (betikle üretilenler, "Kendi makalelerim")
anlatım bölüm olarak kaydedilemez.

Claude yeniden öneri gönderdiğinde ya da "Hızlı öneriler"e basıldığında bekleyen öneriler silinmez; yenileri sona eklenir.

## Makaleden şekli hedefe bağlama (4.1.3)

3. adımdaki "Makaleden şekiller" listesinde her şeklin yanında bir hedef seçimi vardır (çizimlerdeki seçimin aynısı).
Şekli bir hedefe bağlarsanız eğitmen o hedefi anlatırken program ona şekli göstermesini hatırlatır; ders sonu raporu
gösterilmeyen şekilleri listeler. Seçim isteğe bağlıdır. Pakete yine yalnız şeklin yeri girer; şekil her öğrencinin
kendi PDF'inden çizilir.

## Nerede durur?

- Taslaklar: KlinikKoç veri klasöründe `sihirbaz/<ders>/` (taslak, notların bölümleri, vakalar).
- Paketler: `Belgeler\KlinikKoç Ders Paketleri\`.

Öğrenci paketi **Makaleler ve ders paketleri** sayfasından yükler.

## Komut satırı

```
python tools/sihirbaz.py --liste
python tools/sihirbaz.py --yeni akut-lezyonlar --baslik "Akut periodontal lezyonlar"
python tools/sihirbaz.py --doi akut-lezyonlar 10.1111/jcpe.12946
python tools/sihirbaz.py --not akut-lezyonlar not.docx --kademe fakulte
python tools/sihirbaz.py --oner akut-lezyonlar
python tools/sihirbaz.py --denetle akut-lezyonlar
python tools/sihirbaz.py --paketle akut-lezyonlar
```
