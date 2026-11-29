"""Birkaç modülün paylaştığı küçük sabitler ve kurallar: tek yerde dursun, kopyalar birbirinden ayrılmasın.

  - Bloom düzeyleri ve hedef durumlarının adları.
  - Ders kimliği kuralları (hangi ad ders klasörü, paket ya da sihirbaz taslağı olabilir).

Yalnız Python'un kendi kitaplığını kullanır ve projenin başka hiçbir modülüne bağlı değildir.
"""
import re

# ---------- Bloom düzeyleri (sıra anlamlıdır: düşükten yükseğe) ----------
# Tarayıcı kopyaları: js/karne.js, js/app.js, js/sihirbaz.js (eşitliği tools/testler/test_kopukluk.py denetler).
BLOOM = ("hatirla", "anla", "uygula", "cozumle", "degerlendir", "olustur")

# Hedefin öğrenci kaydındaki durumu → okunur adı.
DURUM_AD = {"ele_alinmadi": "ele alınmadı", "destekle_yapti": "destekle yaptı", "bagimsiz_yapti": "bağımsız yaptı",
            "tekrar_gerekli": "tekrar gerekli", "devam_ediyor": "devam ediyor"}

# ---------- Ders kimliği ----------
# Tek kural, üç basamak. Her basamak bir öncekinden dardır; hangi basamağın nerede geçerli olduğu burada yazılıdır.
#
#   1. yol_guvenli_mi      Kurulu dersin klasör adı olarak güvenli mi (klasörden dışarı çıkamaz)? Eğitmen araçları
#                          (tahta-mcp.py) kurulu dersi bununla açar: lessons/ altına elle konmuş, adı kurala uymayan
#                          eski bir ders de açılmaya devam eder.
#   2. ders_kimligi_mi     Ders kimliği: harf, rakam, tire, alt çizgi; en çok 81 karakter. Ders paketi, makale
#                          klasörü, makale durumu, arşiv ve değerlendirme bununla çalışır.
#   3. taslak_kimligi_mi   Sihirbazda açılan yeni dersin kimliği: yalnız küçük harf, rakam, tire; 2–61 karakter;
#                          "ozel-" ile başlamaz (bu ön eki Paketle kendisi ekler) ve ayrılmış bir ad değildir.
#
# "ozel-" ön eki: sihirbaz taslağı <ders> adıyla saklanır; bu bilgisayara ve fakülte paketine ozel-<ders> olarak
# kurulur (açık pakette <ders>). "ozel-" ile başlayan dersler hiçbir zaman açık depoya girmez (.gitignore).
DERS_KIMLIGI_KALIBI = r"[A-Za-z0-9][A-Za-z0-9_-]{0,80}"
TASLAK_KIMLIGI_KALIBI = r"[a-z0-9][a-z0-9-]{1,60}"
OZEL_ONEKI = "ozel-"
AYRILMIS_KIMLIKLER = ("tanitim",)  # programın kendi sayfası; ders paketi ya da taslak bu adı alamaz


def yol_guvenli_mi(ders):
    return bool(ders) and not any(c in ders for c in "/\\.") and not ders.startswith("_")


def ders_kimligi_mi(ders):
    return bool(ders) and re.fullmatch(DERS_KIMLIGI_KALIBI, ders) is not None


def taslak_kimligi_mi(ders):
    return bool(ders) and re.fullmatch(TASLAK_KIMLIGI_KALIBI, ders) is not None \
        and not ders.startswith(OZEL_ONEKI) and ders not in AYRILMIS_KIMLIKLER


def ozel_kimlik(taslak):
    """Sihirbaz taslağının bu bilgisayara ve fakülte paketine kurulduğu ders kimliği."""
    return OZEL_ONEKI + taslak


def taslak_adayi(ders):
    """Kurulu bir dersin sihirbaz taslağı varsa hangi adla saklanır ("ozel-" ön eki soyulur)."""
    return ders[len(OZEL_ONEKI):] if (ders or "").startswith(OZEL_ONEKI) else ders
