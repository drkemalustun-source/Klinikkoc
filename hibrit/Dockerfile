# KlinikKoç hibrit deneme: merkezi sunucu (tools/uzak_mcp.py + tools/sunucu.py + Pocket TTS).
# Derleme (depo kökünden):  docker compose -f hibrit/docker-compose.yml up --build
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    KLINIK_KOC_VERI=/veri \
    KLINIKKOC_UZAK_PORT=8820
WORKDIR /uygulama

# pypdf vb. isteğe bağlı paketler sunucu için şart değil; yalnız standart kitaplık + ses ortamı.
COPY . /uygulama

# Pocket TTS (Türkçe doğal ses) ayrı venv'de: CPU torch + pocket-tts-turkish (~1 GB). POCKET=0 ile atlanır;
# o zaman Piper ya da tarayıcı sesi (yedek) kullanılır.
ARG POCKET=1
RUN if [ "$POCKET" = "1" ]; then python tools/ses-uret.py --kur-pocket /usr/local/bin/python; fi

# Deneme dersi: ornek-dersler'deki ders lessons/ altına kurulur ve ders listesine (katalog) yazılır.
# lessons/ kalıcı birimdir (docker-compose.yml): uygulamadan eklenen ders paketleri yeniden başlatınca kalır.
ARG DERS=peri-implantitis-cerrahi
RUN mkdir -p lessons && cp -r "ornek-dersler/$DERS" "lessons/$DERS" \
 && python -c "import sys; sys.path.insert(0, 'tools'); import ders_paketi; ders_paketi.katalog_guncelle('$DERS', 'lessons/$DERS')"

EXPOSE 8820
VOLUME ["/veri"]
CMD ["python", "tools/uzak_mcp.py", "--adres", "0.0.0.0"]
