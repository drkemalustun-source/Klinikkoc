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
 *
 * Ana ekran (ana.html, hibrit/cerceve.js ile çerçevede) /api/ana/... ve /api/makale/... isteklerini aynı yoldan
 * iletir. Ders dosyaları (lessons/...) artifact'a gömülmez, sunucudan gelir: göreli 'lessons/' fetch'leri ve
 * sayfadaki <img src="lessons/..."> öğeleri kopru'nun dosya/ yoluyla yüklenip blob adresine çevrilir.
 * Büyük gövdeler (ders paketi .zip, PDF) bağlayıcının girdi sınırına takılmasın diye parça parça gönderilir.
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
  const PARCA = 512 * 1024; // base64 ile ~700 KB: bağlayıcı girdisi 1 MiB'ın altında kalır

  // Büyük ikili gövde: parça parça gönderilir, son parçada sunucu isteği yapar.
  async function parcaliGonder(yol, blob, tur, signal) {
    const kimlik = 'p' + Date.now().toString(36) + Math.random().toString(36).slice(2, 8);
    const toplam = Math.max(1, Math.ceil(blob.size / PARCA));
    let y = null;
    for (let i = 0; i < toplam; i++) {
      const dilim = blob.slice(i * PARCA, (i + 1) * PARCA);
      const mcp = await H.mcp();
      if (H.yuklemeIlerleme) H.yuklemeIlerleme(i + 1, toplam);
      const s = await mcp.callTool(SUNUCU, 'kopru', { yol, govde_base64: b64e(await dilim.arrayBuffer()), tur,
        parca: { kimlik, sira: i, son: i === toplam - 1 } }, signal ? { signal } : undefined);
      y = s.structuredContent || s.payload || {};
    }
    return y;
  }

  // Sunucudaki ders dosyası → blob adresi (aynı dosya bir kez çekilir).
  const dosyaOnbellek = new Map();
  H.dosyaAdresi = (yol) => {
    yol = yol.replace(/^\.?\//, '');
    if (!dosyaOnbellek.has(yol)) {
      dosyaOnbellek.set(yol, H.kopru('dosya/' + yol).then((y) => {
        if (y.durum && y.durum >= 400) throw new Error('Dosya yok: ' + yol);
        const veri = y.base64 != null ? b64d(y.base64) : JSON.stringify(y.json);
        return URL.createObjectURL(new Blob([veri], { type: y.tur || 'application/octet-stream' }));
      }).catch((e) => { dosyaOnbellek.delete(yol); throw e; }));
    }
    return dosyaOnbellek.get(yol);
  };

  // <img>, <source>, <video poster> içinde 'lessons/...' ya da '/api/...' adresi görülünce sunucudan yüklenir.
  const SUNUCU_ADRESI = /^(?:\.\/)?(lessons\/[^?#]+)|^\/api\/((?:makale|canli|ana)\/.+)$/;
  function ogeyiCevir(o) {
    for (const ozellik of ['src', 'poster']) {
      const deger = o.getAttribute && o.getAttribute(ozellik);
      if (!deger || deger.startsWith('blob:') || o.dataset['kkh' + ozellik] === deger) continue;
      const m = SUNUCU_ADRESI.exec(deger);
      if (!m) continue;
      o.dataset['kkh' + ozellik] = deger;
      const soz = m[1] ? H.dosyaAdresi(decodeURIComponent(m[1])) : apiBlob(m[2]);
      soz.then((u) => { if (o.dataset['kkh' + ozellik] === deger) o.setAttribute(ozellik, u); })
        .catch((e) => console.warn('KlinikKoç dosyası yüklenemedi:', deger, e));
    }
  }
  async function apiBlob(yol) {
    const y = await H.kopru(yol);
    if (y.base64 == null) throw new Error((y.json && y.json.hata) || 'görsel değil');
    return URL.createObjectURL(new Blob([b64d(y.base64)], { type: y.tur }));
  }
  H.ogeleriCevir = (kok) => {
    if (kok.nodeType === 1 && /^(IMG|SOURCE|VIDEO|AUDIO)$/.test(kok.tagName)) ogeyiCevir(kok);
    if (kok.querySelectorAll) kok.querySelectorAll('img, source, video, audio').forEach(ogeyiCevir);
  };
  H.gozle = (belge) => {
    new MutationObserver((kayitlar) => {
      for (const k of kayitlar) {
        if (k.type === 'attributes') ogeyiCevir(k.target);
        else k.addedNodes.forEach((n) => H.ogeleriCevir(n));
      }
    }).observe(belge.documentElement, { subtree: true, childList: true, attributes: true, attributeFilter: ['src', 'poster'] });
    H.ogeleriCevir(belge.documentElement);
  };
  H.gozle(document);

  window.fetch = H.fetch = async function (girdi, secenek) {
    secenek = secenek || {};
    const url = typeof girdi === 'string' ? girdi : (girdi && girdi.url) || '';
    const dosya = /^(?:\.\/)?(lessons\/[^?#]+)/.exec(url);
    if (dosya) {
      try {
        const y = await H.kopru('dosya/' + decodeURIComponent(dosya[1]), undefined, { signal: secenek.signal });
        if (y.base64 != null) return new Response(new Blob([b64d(y.base64)], { type: y.tur }), { status: y.durum || 200, headers: { 'Content-Type': y.tur } });
        return jsonYanit(y.durum || 200, y.json === undefined ? {} : y.json);
      } catch (e) {
        if (e && e.code === 'cancelled') throw new DOMException('İptal', 'AbortError');
        return jsonYanit(502, { hata: H.hataMetni(e) });
      }
    }
    const m = /^(?:https?:\/\/[^/]+)?\/api\/((?:canli|duyu|ana|makale)\/.*)$/.exec(url);
    if (!m) return asil(girdi, secenek);
    const yol = m[1];
    const ad = yol.split('?')[0];

    let govde, ikili, tur, buyuk = null;
    if (secenek.body != null) {
      if (typeof secenek.body === 'string') {
        try { govde = JSON.parse(secenek.body); } catch (e) { govde = { metin: secenek.body }; }
      } else {
        const blob = secenek.body instanceof Blob ? secenek.body : new Blob([secenek.body]);
        tur = (secenek.headers && (secenek.headers['Content-Type'] || secenek.headers['content-type'])) || blob.type;
        if (blob.size > PARCA) buyuk = blob;
        else ikili = b64e(await blob.arrayBuffer());
      }
    }

    if (ad === 'canli/uyandirma') return jsonYanit(200, { acik: false, destek: false, t: '' });
    if (ad === 'canli/kapat') return jsonYanit(200, { durum: 'yok sayıldı' });
    if (ad === 'canli/soyle' && H.sozAl && govde && H.sozAl(govde)) {
      return jsonYanit(200, { tamam: true, claude_dinliyor: true });
    }

    try {
      const y = buyuk ? await parcaliGonder(yol, buyuk, tur || 'application/octet-stream', secenek.signal)
        : await H.kopru(yol, govde, { ikili, tur, signal: secenek.signal });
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
