#!/bin/bash
# KlinikKoç kurulumu (macOS). Finder'da çift tıklayın.
# İlk açılışta macOS "geliştiricisi doğrulanamadı" derse: dosyaya sağ tıklayın → Aç → Aç.
cd "$(dirname "$0")" || exit 1
echo "KlinikKoç kurulumu (Mac)"
echo

# Uygun Python (3.10-3.14): bilgisayardakini seçer, yoksa KlinikKoç'un kendi Python'unu indirir (tools/python-bul.sh).
PY="$(bash tools/python-bul.sh)"
if [ -z "$PY" ]; then
  echo "Uygun Python bulunamadı ve indirilemedi."
  echo "python.org/downloads adresinden macOS için Python 3.12'yi kurun, sonra bu dosyayı yeniden çalıştırın."
  echo "(Terminal 'geliştirici araçlarını kurmak ister misiniz?' diye sorarsa 'Yükle' de olur.)"
  read -r -p "Kapatmak için Enter'a basın..." _
  exit 1
fi
mkdir -p .python
echo "$PY" > .python/secilen.txt
echo "Kullanılan Python: $PY"
echo

echo "1/3 Piper ses paketleri denetleniyor (zaten kuruluysa hızlı geçer)..."
if ! "$PY" tools/ses-uret.py --kur; then
  echo "Ses paketleri kurulamadı. Ders yine çalışır; ses için tarayıcı sesi kullanılır."
  echo "Hata 'SSL: CERTIFICATE_VERIFY_FAILED' ise: Uygulamalar → Python 3.x klasöründeki"
  echo "'Install Certificates.command' dosyasına çift tıklayıp bu kurulumu yeniden çalıştırın."
fi
"$PY" tools/makale_bulucu.py --kur
echo
echo "Anlam araması kuruluyor (yaklaşık 120 MB, bir kez; Türkçe soruyla İngilizce makalede arama için)..."
"$PY" tools/bilgi_bankasi.py --kur-anlam || echo "Anlam araması kurulamadı; arama yine çalışır (sözcük araması + Türkçe–İngilizce terim eşlemesi)."
echo
echo "2/3 Claude masaüstü uygulamasına KlinikKoç araçları ekleniyor..."
"$PY" tools/tahta-mcp.py --kur
echo
echo "3/3 Doğal Türkçe kadın sesi (Pocket, isteğe bağlı)"
if "$PY" tools/ses-uret.py --pocket-durum; then
  "$PY" tools/ses-uret.py --dene-pocket
else
  echo "Doğal Türkçe kadın sesi için yaklaşık 1 GB indirilecek (bir kez)."
  read -r -p "Kurulsun mu? (E/H) " cevap
  case "$cevap" in
    [EeYy]*)
      if "$PY" tools/ses-uret.py --kur-pocket; then
        "$PY" tools/ses-uret.py --dene-pocket
      else
        echo "Doğal ses kurulamadı; tahta daha basit bir yedek sesle konuşacak."
      fi ;;
    *) echo "Doğal ses kurulmadı; tahta daha basit bir yedek sesle konuşacak. Sonra kurmak için KUR-Mac'i yeniden çalıştırın." ;;
  esac
fi
echo
"$PY" tools/tahta-mcp.py --dene
echo
echo "Eski sürüm klasörleri aranıyor (onayınız olmadan hiçbir şey silinmez)..."
"$PY" tools/eski_surumler.py --sor
echo
echo "Bitti. Claude uygulamasını tamamen kapatın (üst menüde Claude → Quit Claude ya da Cmd+Q) ve yeniden açın."
echo "Ayarlar › Geliştirici ekranında klinik-koc \"Çalışıyor\" görünmeli."
read -r -p "Kapatmak için Enter'a basın..." _
