/* KlinikKoç hibrit deneme (poc/hibrit-uygulama): tahta sayfasının sunucu köprüsü.
 *
 * Canlı tahta (js/canli.js) normalde aynı bilgisayardaki tools/sunucu.py'ye /api/canli/... ve /api/duyu/...
 * istekleri atar. Claude artifact'ı olarak yayımlanınca sayfanın kendi ağ erişimi yoktur; bu dosya fetch'i
 * sarar ve o istekleri artifact'ın `mcp` yeteneğiyle KlinikKoç bağlayıcısının (tools/uzak_mcp.py) `kopru`
 * aracına iletir. canli.js değişmez.
 *
 * Yerelde yanıtlanan istekler:
 *   canli/soyle      Claude o an çalışmıyorsa söz sohbete yeni mesaj olarak gider (hibrit/sohbet.js);
 *                    çalışıyorsa sunucuya iletilir (bekleyen tahta/bekle çağrısı sözü hemen alır).
 *   canli/uyandirma  Claude masaüstünü uyandırma bu kipte yok.
 *   canli/kapat      yok sayılır.
 */
(function () {
  'use strict';
  const SUNUCU = 'KlinikKoç'; // claude.ai'deki bağlayıcının görünen adı (manifestteki ad)
  const H = (window.KKH = window.KKH || {});
  H.SUNUCU = SUNUCU;

  let mcpSoz = null;
  H.mcp = () => {
    if (!mcpSoz) mcpSoz = window.claude && window.claude.use ? window.claude.use('mcp') : Promise.resolve(null);
    return mcpSoz;
  };

  const b64e = (buf) => {
    const u = new Uint8Array(buf);
    let s = '';
    for (let i = 0; i < u.length; i += 0x8000) s += String.fromCharCode.apply(null, u.subarray(i, i + 0x8000));
    return btoa(s);
  };
  const b64d = (s) => {
    const ikili = atob(s);
    const u = new Uint8Array(ikili.length);
    for (let i = 0; i < ikili.length; i++) u[i] = ikili.charCodeAt(i);
    return u;
  };
  const jsonYanit = (durum, govde) => new Response(JSON.stringify(govde), {
    status: durum, headers: { 'Content-Type': 'application/json' } });

  // Bağlayıcı hata kodları (mcp.d.ts) → tahtada görünen kısa açıklama.
  const HATA = {
    server_not_connected: 'KlinikKoç bağlayıcısı bu Claude hesabında ekli değil.',
    needs_reauth: 'KlinikKoç bağlayıcısına yeniden bağlanmak gerekiyor (Claude ayarları › Bağlayıcılar).',
    not_granted: 'Bu uygulamanın KlinikKoç bağlayıcısını kullanmasına izin verilmedi.',
    server_unavailable: 'KlinikKoç sunucusuna ulaşılamıyor (sunucu ya da tünel kapalı olabilir).',
    blocked_by_policy: 'Kuruluş politikası bu aracı engelliyor.',
  };
  H.hataMetni = (e) => (e && HATA[e.code]) || ((e && (e.code || '') + ' ' + (e.message || '')).trim() || String(e));

  // Ham çağrı: { durum, tur, json | base64 } döner.
  H.kopru = async (yol, govde, secenek = {}) => {
    const mcp = await H.mcp();
    if (!mcp) throw { code: 'mcp_yok', message: 'Bu görünümde bağlayıcı kullanılamıyor (Claude uygulamasında açın).' };
    const girdi = { yol };
    if (secenek.ikili) { girdi.govde_base64 = secenek.ikili; girdi.tur = secenek.tur || 'application/octet-stream'; }
    else if (govde !== undefined) girdi.govde = govde;
    const s = await mcp.callTool(SUNUCU, 'kopru', girdi, secenek.signal ? { signal: secenek.signal } : undefined);
    return s.structuredContent || s.payload || {};
  };

  const uyu = (ms) => new Promise((r) => setTimeout(r, ms));
  const asil = window.fetch.bind(window);

  window.fetch = async function (girdi, secenek) {
    secenek = secenek || {};
    const url = typeof girdi === 'string' ? girdi : (girdi && girdi.url) || '';
    const m = /^(?:https?:\/\/[^/]+)?\/api\/((?:canli|duyu)\/.*)$/.exec(url);
    if (!m) return asil(girdi, secenek);
    const yol = m[1];
    const ad = yol.split('?')[0];

    let govde, ikili, tur;
    if (secenek.body != null) {
      if (typeof secenek.body === 'string') {
        try { govde = JSON.parse(secenek.body); } catch (e) { govde = { metin: secenek.body }; }
      } else {
        const blob = secenek.body instanceof Blob ? secenek.body : new Blob([secenek.body]);
        ikili = b64e(await blob.arrayBuffer());
        tur = (secenek.headers && (secenek.headers['Content-Type'] || secenek.headers['content-type'])) || blob.type;
      }
    }

    if (ad === 'canli/uyandirma') return jsonYanit(200, { acik: false, destek: false, t: '' });
    if (ad === 'canli/kapat') return jsonYanit(200, { durum: 'yok sayıldı' });
    if (ad === 'canli/soyle' && H.sozAl && govde && H.sozAl(govde)) {
      return jsonYanit(200, { tamam: true, claude_dinliyor: true });
    }

    try {
      const y = await H.kopru(yol, govde, { ikili, tur, signal: secenek.signal });
      if (y.base64 != null) {
        return new Response(new Blob([b64d(y.base64)], { type: y.tur || 'application/octet-stream' }),
          { status: y.durum || 200, headers: { 'Content-Type': y.tur || 'application/octet-stream' } });
      }
      return jsonYanit(y.durum || 200, y.json === undefined ? {} : y.json);
    } catch (e) {
      if (e && e.name === 'AbortError') throw e;
      if (e && e.code === 'cancelled') throw new DOMException('İptal', 'AbortError');
      H.sonHata = e;
      if (H.hataGoster) H.hataGoster(e);
      if (ad === 'canli/al' || ad === 'duyu/durum') await uyu(3000); // sayfa yoklaması hızla dönmesin
      return jsonYanit(502, { hata: H.hataMetni(e) });
    }
  };
})();
