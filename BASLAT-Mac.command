#!/bin/bash
# KlinikKoç'u açar: yerel sunucuyu başlatır ve ana sayfayı tarayıcıda gösterir. Finder'da çift tıklayın.
# Ders paketi eklemek, makaleler ve öğretmen sihirbazı bu sunucuyla çalışır.
cd "$(dirname "$0")" || exit 1
# KUR'un seçtiği Python (gerekirse KlinikKoç'un kendi indirdiği) varsa o kullanılır.
PY=python3
if [ -f .python/secilen.txt ]; then
  secilen="$(head -1 .python/secilen.txt)"
  if [ -x "$secilen" ]; then PY="$secilen"; fi
fi
if ! command -v "$PY" >/dev/null 2>&1; then
  echo "Python bulunamadı. Önce KUR-Mac dosyasını çalıştırın."
  read -r -p "Kapatmak için Enter'a basın..." _
  exit 1
fi
echo "KlinikKoç açılıyor. Bu pencere açık kaldıkça KlinikKoç çalışır; işiniz bitince pencereyi kapatın."
"$PY" tools/sunucu.py --sayfa ana.html
