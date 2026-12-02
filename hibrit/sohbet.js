/* KlinikKoç hibrit deneme: tahtanın yanındaki Claude sohbeti.
 *
 * Claude masaüstü sohbetinin yerini tutar. Öğrencinin sözü (tahtadaki yazı kutusu ya da mikrofon, bkz. kopru.js
 * canli/soyle) bir `sample` çağrısı olur. Claude'a KlinikKoç bağlayıcısının araçları sayfa aracı olarak verilir;
 * her araç `mcp.callTool` ile sunucudaki Python'a (tools/uzak_mcp.py → tools/tahta-mcp.py) gider. Tahta komutları
 * sunucudaki kuyruktan kopru.js üzerinden bu sayfaya gelir, yani tahta, soru kartı ve bekleme eskisi gibi çalışır.
 *
 * `sample` belleksizdir: talimat, eğitmen kuralları (egitmen_hazirla sonucu) ve sohbet geçmişi her turda
 * yeniden gönderilir. Geçmişte araç sonuçlarının yalnız kısa özeti tutulur.
 */
(function () {
  'use strict';
  const H = (window.KKH = window.KKH || {});
  const SUNUCU = H.SUNUCU || 'KlinikKoç';
  const ARACLAR = JSON.parse(document.getElementById('kk-araclar').textContent);
  const DERS = ((document.getElementById('kk-ders') || {}).textContent || '').trim();
  H.ANA_SAYFA = ((document.getElementById('kk-ana') || {}).textContent || '').trim() || 'ana.html';
  const GECMIS_TUR = 40;          // talimat dışında en çok bu kadar tur saklanır
  const ARAC_SONUC_SINIRI = 30000; // sample aracı sonucu en çok 32 KB
  const OZET_SINIRI = 400;         // geçmişe yazılan araç sonucu özeti

  const HIBRIT_NOTU = [
    'UYGULAMA İÇİ KİP (KlinikKoç hibrit deneme):',
    '- Tahta öğrencinin önünde, bu sohbetle aynı pencerede açık. Oturum başında tahtayi_ac\'ı bir kez çağırman yeterli.',
    '- Öğrencinin her sözü (yazı ya da mikrofon) sana bu sohbette yeni mesaj olarak gelir. Turunu bitirince sayfa',
    '  öğrencinin sonraki sözünü getirir: turun sonunda söz beklemek için bekle/dinle çağırma. Bir anlatımın ya da',
    '  sorunun bitmesini beklemek için bekle(no) kullanabilirsin; öğrenci o arada konuşursa \'kullanici_konustu\' döner.',
    '- Bir turda en çok birkaç araç çağrısı yapabilirsin. Uzun anlatımı tek tahta çağrısında birkaç adım olarak gönder.',
    '- Yazdığın metin tahtanın yanındaki sohbet panelinde görünür; kısa tut. Sesli anlatım tahta aracıyla olur.',
    '- gorsel_bak ve tahta_durumu(goruntu) resim döndüremez: bu kipte kullanma.',
  ].join('\n');

  // ---------- Arayüz ----------
  const el = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  };
  const panel = el('aside', 'kkh-panel');
  panel.id = 'kkhPanel';
  panel.setAttribute('aria-label', 'Claude sohbeti');
  const baslik = el('header', 'kkh-baslik');
  baslik.append(el('strong', null, 'Claude'), el('span', 'kkh-durum', 'hazır'));
  const durumEl = baslik.querySelector('.kkh-durum');
  const liste = el('div', 'kkh-liste');
  liste.setAttribute('role', 'log');
  liste.setAttribute('aria-live', 'polite');
  const alt = el('div', 'kkh-alt');
  const basla = el('button', 'kkh-dugme kkh-ana kkh-basla', 'Derse başla');
  const dur = el('button', 'kkh-dugme kkh-dur', 'Durdur');
  dur.hidden = true;
  const yeni = el('button', 'kkh-dugme kkh-yeni', 'Yeni oturum');
  yeni.hidden = true;
  alt.append(basla, dur, yeni);
  const not = el('p', 'kkh-not', 'Claude\'a tahtanın altındaki yazı kutusundan ya da mikrofonla yazın.');
  panel.append(baslik, liste, not, alt);
  document.body.append(panel);
  document.body.classList.add('kkh-acik');

  function balon(kim, metin) {
    const b = el('div', 'kkh-balon kkh-' + kim);
    b.textContent = metin;
    liste.append(b);
    liste.scrollTop = liste.scrollHeight;
    return b;
  }
  function aracSatiri(metin) {
    const b = el('div', 'kkh-arac', metin);
    liste.append(b);
    liste.scrollTop = liste.scrollHeight;
    return b;
  }
  H.hataGoster = (e) => { durumEl.textContent = H.hataMetni(e); durumEl.classList.add('kkh-hata'); };
  const durum = (t) => { durumEl.textContent = t; durumEl.classList.remove('kkh-hata'); };

  // ---------- Durum ----------
  let talimat = null;      // tools/uzak_mcp.py talimat aracı
  let kurallar = '';        // son egitmen_hazirla sonucu: her turda gönderilir
  let turlar = [];          // [{role, content}] (talimat hariç)
  let mesgul = false;
  let ctl = null;
  let ileriye = false;      // Claude çalışırken söz sunucuya iletildi mi

  const SAMPLE_HATA = {
    not_granted: 'Bu uygulamanın Claude\'u kullanmasına izin verilmedi.',
    sampling_disabled: 'Bu hesapta uygulama içinden Claude kullanılamıyor.',
    rate_limited: 'Claude kullanım sınırına ulaşıldı; biraz sonra yeniden deneyin.',
    session_expired: 'Claude oturumu sona erdi; yeniden giriş yapın.',
    tools_unavailable: 'Bu görünüm sayfa araçlarını çalıştıramıyor.',
    prompt_too_large: 'Konuşma çok uzadı; "Yeni oturum" ile yeniden başlayın.',
    refused: 'Claude bu isteği yanıtlamadı.',
  };

  function metinCikar(r) {
    const parca = [];
    for (const c of (r && r.content) || []) {
      if (c.type === 'text') parca.push(c.text);
      else if (c.type === 'image') parca.push('[resim: bu kipte Claude\'a iletilemiyor]');
    }
    let t = parca.join('\n');
    if (!t && r && r.payload !== undefined) t = typeof r.payload === 'string' ? r.payload : JSON.stringify(r.payload);
    if (t.length > ARAC_SONUC_SINIRI) t = t.slice(0, ARAC_SONUC_SINIRI) + '\n…(kısaltıldı)';
    return t;
  }

  // sample araç açıklaması en çok 1 KB (UTF-8 bayt); Türkçe harfler 2 bayt tutar.
  function baytKes(metin, sinir) {
    const enc = new TextEncoder();
    if (enc.encode(metin).length <= sinir) return metin;
    let m = metin.slice(0, sinir);
    while (enc.encode(m + '…').length > sinir) m = m.slice(0, -20);
    return m + '…';
  }

  // sample araç şeması en çok 4 KB. Büyük şemalarda (tahta ~14 KB) iç açıklamalar şemadan çıkarılıp
  // talimat turuna "alan açıklamaları" olarak eklenir; şemanın yapısı (tipler, enum'lar) aynen kalır.
  const SEMA_SINIRI = 4000;
  // sample şeması en çok 8 kat iç içe olabilir (nesne ve dizi katları birlikte sayılır, güvenli tarafta kalınır).
  // Daha derindeki düğüm yalnız tipiyle kalır; ayrıntısı talimat turundaki alan açıklamalarında.
  const DERINLIK_SINIRI = 7;
  function derinlik(o) {
    if (!o || typeof o !== 'object') return 0;
    let d = 0;
    for (const v of Object.values(o)) d = Math.max(d, derinlik(v));
    return d + 1;
  }
  function derinlikKes(o, d) {
    if (!o || typeof o !== 'object') return o;
    if (Array.isArray(o)) return d + 1 >= DERINLIK_SINIRI ? [] : o.map((x) => derinlikKes(x, d + 1));
    if (d + 2 >= DERINLIK_SINIRI) return typeof o.type === 'string' ? { type: o.type } : {};
    const y = {};
    for (const [k, v] of Object.entries(o)) y[k] = derinlikKes(v, d + 1);
    return y;
  }
  const SEMA_NOTLARI = [];
  function semaKucult(ad, sema) {
    const enc = new TextEncoder();
    if (enc.encode(JSON.stringify(sema)).length <= SEMA_SINIRI && derinlik(sema) <= DERINLIK_SINIRI) return sema;
    const notlar = [];
    function gez(o, yol) {
      if (Array.isArray(o)) return o.map((x) => gez(x, yol));
      if (!o || typeof o !== 'object') return o;
      const y = {};
      for (const [k, v] of Object.entries(o)) {
        if ((k === 'description' || k === 'title' || k === 'examples') && typeof v !== 'object') {
          if (k === 'description') notlar.push('- ' + (yol || '(kök)') + ': ' + v);
          continue;
        }
        if (k === 'examples') continue;
        const altYol = k === 'properties' || k === 'items' || k === 'anyOf' || k === 'oneOf' ? yol : (yol ? yol + '.' + k : k);
        y[k] = gez(v, k === 'properties' ? yol : (k === 'items' ? yol + '[]' : altYol));
      }
      return y;
    }
    const kucuk = derinlikKes(gez(sema, ''), 0);
    SEMA_NOTLARI.push('### ' + ad + ' aracının alanları (şema kısaltıldı; alanları bu açıklamalara göre doldur)\n' + notlar.join('\n'));
    if (enc.encode(JSON.stringify(kucuk)).length > SEMA_SINIRI) return { type: 'object', additionalProperties: true };
    return kucuk;
  }
  const SEMALAR = Object.fromEntries(ARACLAR.map((a) => [a.name, semaKucult(a.name, a.inputSchema)]));
  for (const a of ARACLAR) {
    if (baytKes(a.description, 1000) !== a.description) SEMA_NOTLARI.push('### ' + a.name + ' aracının tam açıklaması\n' + a.description);
  }

  // Bir sample çağrısının alabileceği araç sayısı sınırlıdır: liste paketle.py'deki öncelik sırasıyla kısaltılır.
  let aracSiniri = null;
  async function aracSayisi(sample) {
    if (aracSiniri === null) {
      try { const l = await sample.limits(); aracSiniri = (l && l.tools && l.tools.maxCount) || ARACLAR.length; } catch (e) { aracSiniri = ARACLAR.length; }
      if (aracSiniri < ARACLAR.length) console.info('KlinikKoç: sample en çok ' + aracSiniri + ' araç alıyor; ' + (ARACLAR.length - aracSiniri) + ' araç verilmedi.');
    }
    return aracSiniri;
  }

  async function aracTanimlari(gunluk, sinir) {
    const mcp = await H.mcp();
    return ARACLAR.slice(0, sinir || ARACLAR.length).map((a) => ({
      name: a.name,
      description: baytKes(a.description, 1000),
      inputSchema: SEMALAR[a.name],
      async execute(girdi, ctx) {
        const satir = aracSatiri('⚙ ' + a.name + ' …');
        const t0 = performance.now();
        try {
          if (!mcp) throw { code: 'mcp_yok', message: 'bağlayıcı yok' };
          const r = await mcp.callTool(SUNUCU, a.name, girdi || {}, { signal: ctx.signal });
          const t = metinCikar(r);
          satir.textContent = '⚙ ' + a.name + ' · ' + ((performance.now() - t0) / 1000).toFixed(1) + ' sn';
          // Eğitmen (ya da sınavda Nilgün) kuralları her turda yeniden gönderilir: sample belleksizdir.
          if ((a.name === 'egitmen_hazirla' && !(girdi && girdi.yalniz_ogrenci)) || a.name === 'sinav_hazirla') kurallar = t;
          gunluk.push(a.name + '(' + JSON.stringify(girdi || {}).slice(0, 200) + ') → ' + t.slice(0, OZET_SINIRI));
          return t;
        } catch (e) {
          satir.textContent = '⚙ ' + a.name + ' · hata';
          satir.classList.add('kkh-hata');
          gunluk.push(a.name + ' → hata: ' + H.hataMetni(e));
          throw new Error(H.hataMetni(e));
        }
      },
    }));
  }

  async function talimatAl() {
    if (talimat) return talimat;
    const mcp = await H.mcp();
    if (!mcp) throw { code: 'mcp_yok', message: 'Bu görünümde bağlayıcı yok (uygulamayı Claude içinde açın).' };
    talimat = metinCikar(await mcp.callTool(SUNUCU, 'talimat', {}));
    return talimat;
  }

  function girdiKur() {
    let ilk = '[KlinikKoç eğitmen talimatı]\n' + talimat + '\n\n' + HIBRIT_NOTU;
    if (DERS) ilk += '\n\nBu uygulamada açık ders: ' + DERS;
    if (SEMA_NOTLARI.length) ilk += '\n\n' + SEMA_NOTLARI.join('\n\n');
    if (kurallar) ilk += '\n\n[Bu oturumda egitmen_hazirla\'nın döndürdüğü kurallar ve öğrenci bilgisi]\n' + kurallar;
    const son = turlar.slice(-GECMIS_TUR);
    while (son.length && son[0].role !== 'user') son.shift();
    return [{ role: 'user', content: ilk }].concat(son);
  }

  async function tur(metin) {
    mesgul = true;
    ileriye = false;
    dur.hidden = false;
    basla.hidden = true;
    durum('düşünüyor…');
    turlar.push({ role: 'user', content: metin });
    const cevap = balon('claude', 'Düşünüyor…');
    cevap.classList.add('kkh-bekliyor');
    const gunluk = [];
    ctl = new AbortController();
    let yazi = '';
    try {
      const sample = await claude.use('sample');
      if (!sample) throw { code: 'sample_yok', message: 'Bu görünümde Claude kullanılamıyor.' };
      await talimatAl();
      const sonuc = await sample(girdiKur(), {
        tools: await aracTanimlari(gunluk, await aracSayisi(sample)),
        signal: ctl.signal,
        onText: ({ text }) => { yazi = text; cevap.textContent = text; cevap.classList.remove('kkh-bekliyor'); },
      });
      yazi = sonuc.text;
      cevap.textContent = yazi;
      if (sonuc.truncated) aracSatiri('(yanıt sınıra takıldı, kısaldı)');
      durum('hazır');
    } catch (e) {
      yazi = (e && e.text) || yazi;
      cevap.textContent = yazi || '';
      if (!yazi) cevap.remove();
      if (e && e.code === 'cancelled') durum('durduruldu');
      else H.hataGoster({ code: e && e.code, message: (e && (SAMPLE_HATA[e.code] || e.message)) || String(e) });
    } finally {
      cevap.classList.remove('kkh-bekliyor');
      const ek = gunluk.length ? '\n\n[bu turdaki araç çağrıları]\n' + gunluk.join('\n') : '';
      if (yazi || ek) turlar.push({ role: 'assistant', content: (yazi || '(metin yok)') + ek });
      mesgul = false;
      ctl = null;
      dur.hidden = true;
      yeni.hidden = false;
    }
    // Claude çalışırken söylenip alınmamış sözler varsa sıradaki tur onlarla başlar.
    if (ileriye) {
      try {
        const y = await H.kopru('canli/birak', {});
        const kalan = y && y.json && y.json.metin;
        if (kalan) return tur(kalan);
      } catch (e) { /* sunucu yoksa yapılacak bir şey yok */ }
    }
  }

  // kopru.js canli/soyle: true → söz burada işlendi; false → sunucuya iletilsin.
  H.sozAl = (govde) => {
    const metin = String(govde.metin || '').trim();
    if (!metin) return true;
    balon('ogrenci', metin);
    if (mesgul) { ileriye = true; return false; }
    tur(metin);
    return true;
  };

  function perdeyiKapat() {
    // Tahtanın "sesin çalması için dokunun" perdesi açıksa aynı dokunuşla kapanır.
    const perde = document.getElementById('baslat');
    if (perde && !perde.hidden) { const d = document.getElementById('baslatPencere'); if (d) d.click(); }
  }
  basla.addEventListener('click', () => {
    perdeyiKapat();
    anaKapat(false);
    balon('ogrenci', 'Derse başlayalım.');
    tur('Öğrenci uygulamayı açtı ve derse başlamak istiyor' + (DERS ? ' (ders: ' + DERS + ')' : '') +
        '. Önce tahtayi_ac; ' + (DERS ? '' : 'hangi dersi seçtiğini calisma_secimi ile öğren (seçim yoksa dersler ile sor); ') +
        'sonra adını sorup egitmen_hazirla ile başla.');
  });

  // ---------- Ana ekran (ana.html, tahtanın üstünde çerçevede) ----------
  const katman = el('div', 'kkh-katman');
  katman.hidden = true;
  const cerceve = el('iframe', 'kkh-cerceve');
  cerceve.title = 'KlinikKoç ana ekranı';
  katman.append(cerceve);
  document.body.append(katman);
  const anaDugme = el('button', 'kkh-dugme kkh-ana-dugme', '⌂ Ana ekran');
  anaDugme.title = 'Ders seç, ders paketi ya da PDF ekle';
  baslik.append(anaDugme);
  function anaAc() {
    cerceve.src = (H.ANA_SAYFA || 'ana.html') + '#derslerim';
    katman.hidden = false;
    anaDugme.hidden = true;
  }
  function anaKapat(baslat) {
    katman.hidden = true;
    cerceve.src = 'about:blank'; // yeniden açılınca ana ekran baştan (açık pencere kalmaz, özet tazelenir)
    anaDugme.hidden = false;
    const cumle = H.bekleyenCumle;
    H.bekleyenCumle = null;
    if (baslat && cumle) {
      perdeyiKapat();
      balon('ogrenci', cumle);
      if (mesgul) { ileriye = true; H.kopru('canli/soyle', { metin: cumle }).catch(() => {}); }
      else tur(cumle + ' (Öğrenci ana ekranda seçti: önce tahtayi_ac ve calisma_secimi.)');
    }
  }
  H.anaKapat = anaKapat;
  anaDugme.addEventListener('click', anaAc);
  // canli.html'deki "⌂ Ana ekran" bağlantısı da çerçeveyi açar.
  document.addEventListener('click', (e) => {
    const a = e.target.closest && e.target.closest('a[href^="ana.html"]');
    if (a) { e.preventDefault(); anaAc(); }
  }, true);
  if (!DERS) anaAc();
  dur.addEventListener('click', () => {
    if (ctl) ctl.abort();
    H.kopru('canli/durum').catch(() => {});
  });
  yeni.addEventListener('click', () => {
    if (ctl) ctl.abort();
    turlar = [];
    kurallar = '';
    liste.textContent = '';
    yeni.hidden = true;
    basla.hidden = false;
    durum('hazır');
  });

  // Açılışta bağlayıcıyı yokla (izin istemez; listTools sormaz).
  (async () => {
    const mcp = await H.mcp();
    if (!mcp) { H.hataGoster({ code: 'mcp_yok', message: 'Bağlayıcı yok: uygulamayı Claude içinde açın.' }); return; }
    try {
      const l = await mcp.listTools(SUNUCU);
      const s = (l.servers || [])[0];
      if (!s) H.hataGoster({ code: 'server_not_connected' });
      else if (s.authStatus === 'needs_reauth') H.hataGoster({ code: 'needs_reauth' });
    } catch (e) { H.hataGoster(e); }
  })();
})();
