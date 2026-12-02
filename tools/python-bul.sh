#!/bin/bash
# KUR-Mac'in Python seçimi (KUR-Windows'taki :python_bul'un Mac karşılığı). Seçilen Python'un tam yolunu yazar;
# bulamaz ve indiremezse hiçbir şey yazmaz (çıkış kodu 1).
#
# Neden (2 Aralık 2026): Mac'te "python3" çoğu zaman Homebrew'un en yeni Python'udur (bugün 3.15). Ses (Piper),
# anlam araması ve dikte paketlerinin 3.15 sürümü henüz yok; KUR bunları kuramıyordu. macOS'un kendi python3'ü 3.9:
# dikte (Duyu) modelinin kodu 3.10 ister. Aralık Windows'taki gibi 3.10–3.14.
# Sıra: python3 (uygunsa; eski kurulumlar bununla kayıtlı, bugünkü davranış), python3.14 … python3.10 (Homebrew ve
# python.org yerleri dahil), daha önce indirilen (.python), en son KlinikKoç'un kendi Python'unu (uv 0.9.0, 3.12)
# programın .python klasörüne indirmek (~40 MB, bir kez; bilgisayarın ayarlarına dokunmaz).
# Deneme için KLINIK_KOC_YEREL_PYTHON_YOK=1 bilgisayardaki Python'ları yok sayar (indirme yolu sınanır).
cd "$(dirname "$0")/.." || exit 1
KOK="$(pwd)"

uygun() {  # $1: Python yolu
  "$1" -c "import sys; sys.exit(0 if (3, 10) <= sys.version_info[:2] <= (3, 14) else 1)" </dev/null >/dev/null 2>&1
}

yaz() {
  "$1" -c "import sys; print(sys.executable)" </dev/null 2>/dev/null
  exit 0
}

if [ -z "$KLINIK_KOC_YEREL_PYTHON_YOK" ]; then
  if command -v python3 >/dev/null 2>&1 && uygun python3; then yaz python3; fi
  for v in 14 13 12 11 10; do
    for aday in "python3.$v" "/opt/homebrew/bin/python3.$v" "/usr/local/bin/python3.$v" \
                "/Library/Frameworks/Python.framework/Versions/3.$v/bin/python3"; do
      if command -v "$aday" >/dev/null 2>&1 && uygun "$aday"; then yaz "$aday"; fi
    done
  done
fi

for aday in "$KOK"/.python/cpython-3.12*/bin/python3; do
  if [ -x "$aday" ] && uygun "$aday"; then yaz "$aday"; fi
done

case "$(uname -m)" in
  arm64|aarch64) mimari=aarch64 ;;
  *) mimari=x86_64 ;;
esac
case "$(uname -s)" in
  Darwin) sistem=apple-darwin ;;
  *) sistem=unknown-linux-gnu ;;
esac
{
  echo "Bu bilgisayarda uygun Python (3.10-3.14) yok. KlinikKoç'un kendi Python'u indiriliyor"
  echo "(yaklaşık 40 MB, bir kez; yalnız KlinikKoç klasörüne kurulur, bilgisayarın ayarlarına dokunmaz)..."
} >&2
gecici="$(mktemp -d)" || exit 1
url="https://github.com/astral-sh/uv/releases/download/0.9.0/uv-$mimari-$sistem.tar.gz"
if ! curl -fsSL -o "$gecici/uv.tar.gz" "$url" || ! tar -xzf "$gecici/uv.tar.gz" -C "$gecici"; then
  echo "İndirilemedi: $url" >&2
  exit 1
fi
uv="$(find "$gecici" -type f -name uv | head -1)"
if [ -z "$uv" ] || ! "$uv" python install 3.12 --install-dir "$KOK/.python" --no-bin >&2; then
  echo "Python kurulamadı." >&2
  exit 1
fi
for aday in "$KOK"/.python/cpython-3.12*/bin/python3; do
  if [ -x "$aday" ] && uygun "$aday"; then yaz "$aday"; fi
done
exit 1
