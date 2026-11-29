/* KlinikKoç · Ders hazırlama sihirbazı (öğretmen ekranı). Yerel sunucunun /api/sihirbaz/ isteklerini kullanır. */
(function () {
  'use strict';
  const $ = (s) => document.querySelector(s);
  const BLOOM_AD = { hatirla: 'Hatırla', anla: 'Anla', uygula: 'Uygula', cozumle: 'Çözümle', degerlendir: 'Değerlendir', olustur: 'Oluştur' };
  const TUR_AD = { hedefler: 'Hedef', terimler: 'Terim', sorular: 'Soru', yanilgilar: 'Yanılgı', onemli: 'Önemli nokta', cizimler: 'Çizim / animasyon', bolumler: 'Bölüm' };
  const A = (window.AT || {}).anatomi;   // hazır anatomik şablonlar (çizim adımı)
  let KADEME = {};
  let BLOOM = Object.keys(BLOOM_AD);
  let ders = new URLSearchParams(location.search).get('ders') || '';
  let T = null;
  // Tahtanın içinde (katman olarak) açıldıysa "Tahtaya dön" sayfayı değiştirmez, yalnızca katmanı kapatır.
  const GOMULU = window.parent !== window && new URLSearchParams(location.search).get('gomulu') === '1';
  document.addEventListener('DOMContentLoaded', () => {
    const don = $('#tahtayaDon');
    if (!don || !GOMULU) return;
    don.addEventListener('click', (e) => {
      e.preventDefault();
      window.parent.postMessage({ klinikkoc: 'tahtaya-don' }, location.origin);
    });
    const d = $('#derslereDon'); if (d) d.hidden = true;
    const k = $('#kilavuzBag'); if (k) k.target = '_blank';
    // Ana ekranın panelinde açıldıysa "Tahtaya dön" de gerekmez (üstte Canlı tahta düğmesi var).
    if (new URLSearchParams(location.search).get('kabuk') === 'ana') { don.hidden = true; if (k) k.hidden = true; }
  });
  try { localStorage.setItem('klinikkoc-ogretmen', '1'); } catch (e) { /* depolama kapalı */ }
  if (location.protocol === 'file:') {
    // Dosyaya çift tıklanarak açıldı: bu sayfa yerel sunucu olmadan çalışmaz.
    const u = document.createElement('div');
    u.className = 'dp-uyari';
    u.textContent = 'Bu sayfa KlinikKoç açıkken çalışır. Program klasöründeki BASLAT-Windows (Mac\'te BASLAT-Mac) dosyasına çift tıklayın ya da Claude\'a "ders paketi sayfasını aç" deyin.';
    document.addEventListener('DOMContentLoaded', () => document.querySelector('main').prepend(u));
    if (document.readyState !== 'loading') document.querySelector('main').prepend(u);
  }

  async function api(yol, govde, ham) {
    const sec = govde === undefined ? {} : { method: 'POST', body: ham ? govde : JSON.stringify(govde) };
    const y = await fetch('/api/sihirbaz/' + yol, sec);
    let v = {};
    try { v = await y.json(); } catch (e) { /* boş */ }
    if (!y.ok) throw Object.assign(new Error(v.hata || ('HTTP ' + y.status)), { kod: y.status });
    return v;
  }
  const el = (etiket, ozellik, ...cocuk) => {
    const e = document.createElement(etiket);
    for (const [k, v] of Object.entries(ozellik || {})) {
      if (k === 'class') e.className = v; else if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
      else if (v !== undefined && v !== null) e.setAttribute(k, v);
    }
    for (const c of cocuk.flat()) if (c !== null && c !== undefined) e.append(c.nodeType ? c : String(c));
    return e;
  };
  const mesaj = (hedef, metin, sinif) => { const m = $(hedef); m.innerHTML = ''; m.append(el('span', { class: sinif || '' }, metin)); };
  const hata = (hedef) => (e) => mesaj(hedef, e.message, 'kotu');
  const secim = (deger, secenekler, adlar) => {
    const s = el('select');
    for (const o of secenekler) s.append(el('option', { value: o }, (adlar && adlar[o]) || o));
    s.value = deger || secenekler[0];
    return s;
  };

  async function baslat() {
    const v = await api('liste').catch(() => null);
    if (!v) { mesaj('#genelMesaj', 'Yerel sunucuya ulaşılamadı. Bu sayfa KlinikKoç sunucusuyla açılmalı (tools/sunucu.py).', 'kotu'); return; }
    KADEME = v.kademeler; BLOOM = v.bloom;
    const ks = $('#kademeSec'); ks.innerHTML = '';
    for (const [k, ad] of Object.entries(KADEME)) ks.append(el('option', { value: k }, ad));
    const sec = $('#dersSec'); sec.innerHTML = '';
    if (!v.taslaklar.length) { sec.append(el('option', { value: '' }, 'Henüz taslak yok')); $('#yeniKutu').hidden = false; }
    const vk = $('#videoKademe'); vk.innerHTML = '';
    for (const [k, ad] of Object.entries(KADEME)) vk.append(el('option', { value: k }, ad));
    for (const t of v.taslaklar) sec.append(el('option', { value: t.ders }, `${t.baslik || t.ders}${t.paket ? ' · paketlendi ' + t.paket : ''}`));
    if (v.taslaklar.length && !v.taslaklar.some((t) => t.ders === ders)) ders = v.taslaklar[0].ders;
    sec.value = ders;
    if (ders) await yukle();
  }

  async function yukle() {
    try { T = await api('taslak?ders=' + encodeURIComponent(ders)); } catch (e) { return hata('#genelMesaj')(e); }
    $('#icerik').hidden = false; $('#gezin').hidden = false;
    const q = new URLSearchParams(location.search); q.set('ders', ders);
    history.replaceState(null, '', '?' + q);
    ciz();
    adimGit(adim);
  }

  function ciz() {
    document.querySelectorAll('[data-alan]').forEach((g) => { g.value = T[g.dataset.alan] ?? ''; });
    $('#claudeKomut').textContent = `"${T.baslik} dersi için sihirbaz önerilerini hazırla."`;
    kaynaklariCiz(); notlariCiz(); vakalariCiz(); gorselleriCiz(); listeCiz('dikkat', '#dikkatListe'); listeCiz('yanilgilar', '#yanilgiListe');
    listeCiz('onemli', '#onemliListe'); cizimleriCiz(); videolariCiz();
    sorulariCiz(); hedefleriCiz(); terimleriCiz(); onerileriCiz(); bolumleriCiz(); denetle(); adimlariCiz();
  }

  // ---------- Adımlar: yanda liste, sağda yalnız seçili adım (sayfa aşağı uzamaz) ----------
  let adim = Math.max(1, parseInt((location.hash || '').replace('#a', ''), 10) || 1);
  const ADIMLAR = [...document.querySelectorAll('#icerik > section')];
  function bekleyenOneri() { return Object.values((T && T.oneriler) || {}).reduce((n, v) => n + (Array.isArray(v) ? v.length : 0), 0); }
  function adimTamam(n) {
    if (!T) return false;
    return [!!T.baslik, T.kaynaklar.length > 0, T.notlar.length + T.vakalar.length > 0, T.hedefler.length > 0,
      (T.cizimler || []).length > 0, (T.videolar || []).length > 0, T.sorular.length > 0,
      T.hedefler.length > 0 && !bekleyenOneri(), !!T.son_paket][n - 1];
  }
  function adimlariCiz() {
    const ol = $('#adimlar'); ol.innerHTML = '';
    ADIMLAR.forEach((sec, i) => {
      const n = i + 1, tamam = adimTamam(n);
      const rozet = n === 8 && bekleyenOneri() ? el('span', { class: 'sh-rozet' }, String(bekleyenOneri())) : null;
      ol.append(el('li', {}, el('button', { type: 'button', class: (n === adim ? 'secili ' : '') + (tamam ? 'tamam' : ''), 'aria-current': n === adim ? 'step' : null,
        onclick: () => adimGit(n) }, el('span', { class: 'sh-kure' }, tamam && n !== adim ? '✓' : String(n)), el('span', {}, sec.dataset.adim, rozet))));
    });
  }
  function adimGit(n) {
    adim = Math.min(ADIMLAR.length, Math.max(1, n));
    ADIMLAR.forEach((sec, i) => { sec.hidden = i + 1 !== adim; });
    $('#geriDugme').disabled = adim === 1;
    $('#ileriDugme').hidden = adim === ADIMLAR.length;
    try { history.replaceState(null, '', location.search + '#a' + adim); } catch (e) { /* yok */ }
    $('#icerik').scrollTop = 0;
    adimlariCiz();
    if (adim === 9) denetle();
  }
  $('#geriDugme').addEventListener('click', () => adimGit(adim - 1));
  $('#ileriDugme').addEventListener('click', () => { if (document.activeElement && document.activeElement.blur) document.activeElement.blur(); adimGit(adim + 1); });
  $('#yeniAc').addEventListener('click', () => { $('#yeniKutu').hidden = !$('#yeniKutu').hidden; if (!$('#yeniKutu').hidden) $('#yeniBaslik').focus(); });
  $('#claudeKopyala').addEventListener('click', async (e) => {
    try { await navigator.clipboard.writeText($('#claudeKomut').textContent.replace(/^"|"$/g, '')); e.target.textContent = 'Kopyalandı ✓'; } catch (x) { /* elle kopyalanır */ }
  });

  // ---------- 1. Ders kartı ----------
  document.querySelectorAll('[data-alan]').forEach((g) => g.addEventListener('change', async () => {
    try { T = await api('kart', { ders, alanlar: { [g.dataset.alan]: g.value } }); denetle(); } catch (e) { hata('#genelMesaj')(e); }
  }));

  // ---------- 2. Makaleler ----------
  function kaynaklariCiz() {
    const ol = $('#kaynakListe'); ol.innerHTML = '';
    for (const k of T.kaynaklar) {
      const ust = el('div', { class: 'mk-ad' }, k.kisa || k.doi, k.rol === 'ana' ? el('span', { class: 'mk-rol' }, 'ana kaynak') : null);
      const oa = k.acik_erisim === true ? el('span', { class: 'mk-etiket hazir' }, 'açık erişim')
        : k.acik_erisim === false ? el('span', { class: 'mk-etiket denenmedi' }, 'abonelikli') : el('span', { class: 'mk-etiket denenmedi' }, '?');
      const li = el('li', {}, ust, oa, el('div', { class: 'mk-atif' }, k.atif || k.doi));
      if (k.uyari) li.append(el('div', { class: 'mk-not sh-uyari' }, k.uyari));
      if (k.ozet) li.append(el('details', { class: 'sh-bolumler mk-not' }, el('summary', {}, 'Özet'), el('p', { class: 'sh-ozet' }, k.ozet)));
      const islem = el('div', { class: 'mk-islem' });
      if (k.rol !== 'ana') islem.append(el('button', { class: 'btn small', onclick: () => degistir('ana', { ders, id: k.id }) }, 'Ana kaynak yap'));
      islem.append(el('button', { class: 'btn small ghost', onclick: () => sil('kaynaklar', k.id) }, 'Çıkar'));
      li.append(islem); ol.append(li);
    }
  }
  $('#doiDugme').addEventListener('click', async () => {
    const metin = $('#doiMetin').value.trim();
    if (!metin) return;
    mesaj('#doiMesaj', 'Künyeler getiriliyor…');
    try {
      const r = await api('doi', { ders, metin });
      const eksik = (r.kaynaklar || []).filter((k) => k.uyari).length;
      mesaj('#doiMesaj', `${r.eklenen} makale eklendi${r.zaten_vardi ? ', ' + r.zaten_vardi + ' tanesi zaten listedeydi' : ''}.`
        + (eksik ? ` ${eksik} makalenin künyesi alınamadı; internete bağlanınca "Eksik künyeleri yeniden sor"a basın.` : ''), eksik ? 'kotu' : 'iyi');
      $('#doiMetin').value = '';
      await yukle();
    } catch (e) { hata('#doiMesaj')(e); }
  });
  $('#kunyeDugme').addEventListener('click', () => degistir('kunye_yenile', { ders }, '#doiMesaj'));

  // ---------- 3. Notlar ve vakalar ----------
  function kademeSecimi(liste, oge) {
    const s = secim(oge.kademe, Object.keys(KADEME), KADEME);
    s.addEventListener('change', () => degistir('oge', { ders, liste, oge: { id: oge.id, kademe: s.value } }));
    return s;
  }
  function notlariCiz() {
    const ol = $('#notListe'); ol.innerHTML = '';
    for (const n of T.notlar) {
      const bol = el('details', { class: 'sh-bolumler mk-not' }, el('summary', {}, `${n.bolum_sayisi} bölüm, ${n.sozcuk} sözcük`),
        el('ol', {}, n.basliklar.map((b) => el('li', {}, b))));
      const li = el('li', { class: n.onay_bekliyor ? 'sh-bekleyen-not' : null }, el('div', { class: 'mk-ad' }, n.ad),
        n.onay_bekliyor ? null : kademeSecimi('notlar', n), bol,
        el('div', { class: 'mk-islem' }, el('button', { class: 'btn small ghost', onclick: () => sil('notlar', n.id) }, 'Çıkar')));
      if (n.onay_bekliyor) {
        // Claude'un aracıyla eklenen not: öğretmen onaylayıp paylaşım kademesini seçene kadar hiçbir pakete girmez.
        const ks = el('select', { 'aria-label': 'Paylaşım kademesi' }, el('option', { value: '' }, 'Paylaşım kademesini seçin…'));
        for (const [k, ad] of Object.entries(KADEME)) ks.append(el('option', { value: k }, ad));
        const onayla = el('button', { class: 'btn small primary', type: 'button', disabled: '' }, 'Onayla');
        ks.addEventListener('change', () => { onayla.disabled = !ks.value; });
        onayla.addEventListener('click', () => degistir('not_onayla', { ders, id: n.id, kademe: ks.value }, '#dosyaMesaj'));
        li.querySelector('.mk-ad').append(el('span', { class: 'sh-etiket sh-bekliyor' }, 'Claude ekledi, öğretmen onayı bekliyor'));
        li.append(el('div', { class: 'mk-not sh-onay-kutu' },
          el('p', {}, 'Bu notu Claude, gösterdiğiniz dosyadan ekledi. Şu an “Hiç paylaşılmaz” durumunda: siz onaylayıp paylaşım kademesini seçene kadar hiçbir pakete girmez, önerilere kaynak olmaz.'
            + (n.onerilen_kademe && KADEME[n.onerilen_kademe] ? ` Claude'a söylediğiniz kademe: ${KADEME[n.onerilen_kademe]}.` : '')),
          el('div', { class: 'sh-satir' }, ks, onayla)));
      } else if (n.ekleyen === 'claude') {
        li.querySelector('.mk-ad').append(el('span', { class: 'sh-etiket sh-onayli' }, 'Claude ekledi · onayladınız'));
      }
      if (n.yayin_izi) {
        // Yayımlanmış makaleye benzeyen not: metni pakete girmeden önce öğretmen paylaşma hakkını onaylar.
        const kutu = el('input', { type: 'checkbox' });
        kutu.checked = !!n.izinli;
        kutu.addEventListener('change', () => degistir('oge', { ders, liste: 'notlar', oge: { id: n.id, izinli: kutu.checked } }));
        li.append(el('div', { class: 'mk-not sh-hata' }, 'Yayımlanmış bir makaleye benziyor (' + n.yayin_izi.join(', ') +
          '). Abonelikli makalenin metni pakete giremez; makaleyi DOI ile Kaynaklar\'a ekleyin.'),
          el('label', { class: 'mk-ince' }, kutu, ' Paylaşma hakkım var (metin benim, açık lisanslı ya da yayıncı izni var)'));
      }
      ol.append(li);
    }
    if (!T.notlar.length) ol.append(el('li', { class: 'mk-ince' }, 'Henüz not yok.'));
  }
  function gorselleriCiz() {
    const ol = $('#gorselListe'); ol.innerHTML = '';
    for (const g of T.gorseller || []) {
      const m = g.makaleden || {};
      // Şeklin bağlı olduğu hedef (4.1.3): çizimlerdeki hedef seçiminin aynısı. Eğitmene o hedefi anlatırken şekli
      // göstermesi hatırlatılır; şeklin dosyası yine pakete girmez.
      const h = hedefSecimi(g.hedef, Infinity);
      h.setAttribute('aria-label', 'Şeklin bağlı olduğu hedef');
      h.addEventListener('change', () => degistir('oge', { ders, liste: 'gorseller', oge: { id: g.id, hedef: h.value } }));
      ol.append(el('li', { 'data-yerel': 'gorseller:' + g.id }, el('div', { class: 'mk-ad' }, (g.baslik || g.id) + (g.aciklama ? ' · ' + g.aciklama : '')),
        el('div', { class: 'mk-ince' }, `${m.kaynak}, sayfa ${m.sayfa}${m.bolge ? ', bölge ' + m.bolge.join(' ') : ', bütün sayfa'}`),
        // sh-hedef-genis: hedef başlığı olağan genişlikte kesilmeden okunsun (Kemal, 29 Kasım: "kutu genişlesin")
        el('div', { class: 'mk-islem sh-satir sh-hedef-genis' }, h, el('button', { class: 'btn small ghost', onclick: () => sil('gorseller', g.id) }, 'Çıkar'))));
    }
    if (!(T.gorseller || []).length) ol.append(el('li', { class: 'mk-ince' }, 'Henüz şekil yok.'));
  }
  function vakalariCiz() {
    const ol = $('#vakaListe'); ol.innerHTML = '';
    for (const v of T.vakalar) {
      const li = el('li', { 'data-yerel': 'vakalar:' + v.id }, el('div', { class: 'mk-ad' }, v.baslik, v.kurgusal ? el('span', { class: 'mk-rol' }, 'kurgusal') : null), kademeSecimi('vakalar', v));
      for (const h of v.hata || []) li.append(el('div', { class: 'mk-not sh-hata' }, h));
      for (const u of v.uyari || []) li.append(el('div', { class: 'mk-not sh-uyari' }, u));
      li.append(el('div', { class: 'mk-islem' }, el('button', { class: 'btn small ghost', onclick: () => sil('vakalar', v.id) }, 'Çıkar')));
      ol.append(li);
    }
    if (!T.vakalar.length) ol.append(el('li', { class: 'mk-ince' }, 'Henüz vaka yok.'));
  }
  async function dosyaGonder(dosya) {
    const kademe = $('#kademeSec').value;
    const vaka = /\.(json|zip)$/i.test(dosya.name);
    mesaj('#dosyaMesaj', `${dosya.name} okunuyor…`);
    try {
      const q = new URLSearchParams({ ders, ad: dosya.name, kademe });
      const r = await api((vaka ? 'vaka?' : 'not?') + q, dosya, true);
      mesaj('#dosyaMesaj', vaka ? `Vaka eklendi: ${r.baslik}${r.hata && r.hata.length ? ' (denetimde sorun var, aşağıya bakın)' : ''}.`
        : `Not eklendi: ${r.bolum_sayisi} bölüm, ${r.sozcuk} sözcük.`, 'iyi');
      await yukle();
    } catch (e) { mesaj('#dosyaMesaj', `${dosya.name}: ${e.message}`, 'kotu'); }
  }
  const birak = $('#dosyaBirak');
  birak.addEventListener('dragover', (e) => { e.preventDefault(); birak.classList.add('ustunde'); });
  birak.addEventListener('dragleave', () => birak.classList.remove('ustunde'));
  birak.addEventListener('drop', (e) => { e.preventDefault(); birak.classList.remove('ustunde'); [...e.dataTransfer.files].forEach(dosyaGonder); });
  $('#dosyaSec').addEventListener('change', (e) => { [...e.target.files].forEach(dosyaGonder); e.target.value = ''; });
  window.addEventListener('dragover', (e) => e.preventDefault());
  window.addEventListener('drop', (e) => e.preventDefault());

  // ---------- 4. Dikkat, yanılgılar, sorular ----------
  // enCok: seçenek yazısının en çok kaç karakteri gösterilir (dar kutularda 70). Geniş kutuda (makale şekli kartı)
  // Infinity verilir: hedef başlığı kesilmeden yazılır.
  function hedefSecimi(deger, enCok = 70) {
    const s = el('select', {}, el('option', { value: '' }, 'hedef seçin'));
    for (const h of T.hedefler) s.append(el('option', { value: h.id }, `${h.id} ${h.baslik}`.slice(0, enCok)));
    s.value = deger || '';
    return s;
  }
  function listeCiz(liste, hedef) {
    const ol = $(hedef); ol.innerHTML = '';
    for (const x of T[liste]) {
      const g = el('input', { value: x.metin || '' });
      g.addEventListener('change', () => degistir('oge', { ders, liste, oge: { id: x.id, metin: g.value } }));
      const satir = el('div', { class: 'sh-satir' }, g);
      if (liste === 'yanilgilar' || liste === 'onemli') {
        const h = hedefSecimi(x.hedef);
        h.addEventListener('change', () => degistir('oge', { ders, liste, oge: { id: x.id, hedef: h.value } }));
        satir.append(h);
      }
      satir.append(el('button', { class: 'btn small ghost', onclick: () => sil(liste, x.id) }, 'Sil'));
      ol.append(el('li', { 'data-yerel': liste + ':' + x.id }, satir));
    }
  }
  // Alıntı taşıyan içeriğin bildirimi (bölüm önizlemesinde ve liste ögesinin altında aynı görünüm). paket "yerel":
  // yalnız bu bilgisayarda kalır; "fakulte": tek alıntısı "Yalnız fakülte" bir nottan, açık pakete girmez (cümle
  // sunucudan gelir).
  function kisitBildirimi(y, sinif) {
    return el('p', { class: 'sh-uyari' + (sinif ? ' ' + sinif : ''), 'data-paket': y.paket || 'yerel' },
      y.paket === 'fakulte' ? null : el('strong', {}, 'Yalnız bu bilgisayarda: '), y.not,
      el('details', { class: 'sh-bolumler' }, el('summary', {}, 'Neden?'), el('ol', {}, (y.nedenler || []).map((u) => el('li', {}, u)))));
  }
  // Alıntı taşıyan önemli nokta, dikkat edilecek, yanılgı, soru, hedef, makale şekli ve vaka: ögenin altında bölümlerdeki
  // bildirimin aynısı; "Öğrenciye kısa açıklama"da kutunun altında. Bilgi denetimden gelir (yerel_kalanlar, fakulte_kalanlar); giriş kutuları yeniden çizilmez, yalnız bildirim eklenir
  // ya da kalkar.
  function yerelleriIsaretle(kisitli) {
    document.querySelectorAll('.sh-yerel-oge').forEach((e) => e.remove());
    for (const y of kisitli || []) {
      if (y.tur === 'aciklama') { $('[data-alan="aciklama_ogrenci"]').closest('label').after(kisitBildirimi(y, 'sh-yerel-oge sh-genis')); continue; }
      const li = [...document.querySelectorAll('li[data-yerel]')].find((e) => e.dataset.yerel === y.tur + ':' + y.id);
      if (li) li.append(kisitBildirimi(y, 'sh-yerel-oge'));
    }
  }
  function sorulariCiz() {
    const ol = $('#soruListe'); ol.innerHTML = '';
    for (const s of T.sorular) {
      const metin = el('input', { value: s.metin || '' });
      metin.addEventListener('change', () => degistir('oge', { ders, liste: 'sorular', oge: { id: s.id, metin: metin.value } }));
      const bl = secim(s.bloom || 'anla', BLOOM, BLOOM_AD);
      bl.addEventListener('change', () => degistir('oge', { ders, liste: 'sorular', oge: { id: s.id, bloom: bl.value } }));
      const hd = hedefSecimi(s.hedef);
      hd.addEventListener('change', () => degistir('oge', { ders, liste: 'sorular', oge: { id: s.id, hedef: hd.value } }));
      const li = el('li', { 'data-yerel': 'sorular:' + s.id }, el('div', { class: 'sh-satir' }, metin), el('div', { class: 'sh-satir' }, bl, hd, kademeSecimi('sorular', s),
        el('button', { class: 'btn small ghost', onclick: () => sil('sorular', s.id) }, 'Sil')));
      // Seçenekler: her satıra bir; doğrunun başına * konur. Açık uçlu soruda öğrenci takılınca gösterilir.
      const secMetin = el('textarea', { rows: 3, class: 'sh-secenek', placeholder: s.tur === 'secmeli'
        ? 'Seçenekler: her satıra bir, doğrunun başına * koyun'
        : 'Takılırsa gösterilecek seçenekler (isteğe bağlı): her satıra bir, doğrunun başına * koyun' });
      secMetin.value = (s.secenekler || []).map((x, i) => (i === s.dogru ? '* ' : '') + x).join('\n');
      secMetin.addEventListener('change', () => {
        const satirlar = secMetin.value.split('\n').map((x) => x.trim()).filter(Boolean);
        const dogru = satirlar.findIndex((x) => x.startsWith('*'));
        const secenekler = satirlar.map((x) => x.replace(/^\*\s*/, ''));
        degistir('oge', { ders, liste: 'sorular', oge: { id: s.id, secenekler, dogru: dogru < 0 ? null : dogru } });
      });
      li.append(el('div', { class: 'sh-gerekce' }, s.tur === 'secmeli' ? 'Seçmeli soru' : 'Açık uçlu: önce seçeneksiz sorulur'), secMetin);
      const ornek = el('textarea', { rows: 2, placeholder: 'Örnek cevap (açık uçlu soruda eğitmen buna göre geri bildirim verir)' });
      ornek.value = s.ornek_cevap || '';
      ornek.addEventListener('change', () => degistir('oge', { ders, liste: 'sorular', oge: { id: s.id, ornek_cevap: ornek.value } }));
      if (s.tur !== 'secmeli') li.append(ornek);
      ol.append(li);
    }
  }
  document.querySelectorAll('[data-ekle]').forEach((b) => b.addEventListener('click', async () => {
    const liste = b.dataset.ekle;
    const g = $('#' + liste + 'Yeni');
    if (!g.value.trim()) return;
    let oge = { metin: g.value.trim() };
    if (liste === 'hedefler') oge = { baslik: g.value.trim(), bloom: 'anla' };
    if (liste === 'terimler') oge = { terim: g.value.trim() };
    if (liste === 'sorular') Object.assign(oge, { tur: 'acik', bloom: 'anla', kademe: $('#kademeSec').value || 'fakulte' });
    await degistir('oge', { ders, liste, oge });
    g.value = '';
  }));

  // ---------- 5. Öneriler ----------
  function hedefleriCiz() {
    const ol = $('#hedefListe'); ol.innerHTML = '';
    for (const h of T.hedefler) {
      const b = el('input', { value: h.baslik || '' });
      b.addEventListener('change', () => degistir('oge', { ders, liste: 'hedefler', oge: { id: h.id, baslik: b.value } }));
      const bl = secim(h.bloom, BLOOM, BLOOM_AD);
      bl.addEventListener('change', () => degistir('oge', { ders, liste: 'hedefler', oge: { id: h.id, bloom: bl.value } }));
      ol.append(el('li', { 'data-yerel': 'hedefler:' + h.id }, el('div', { class: 'sh-satir' }, el('strong', {}, h.id), b, bl,
        el('button', { class: 'btn small ghost', onclick: () => sil('hedefler', h.id) }, 'Sil'))));
    }
    if (!T.hedefler.length) ol.append(el('li', { class: 'mk-ince' }, 'Henüz onaylı hedef yok.'));
  }
  function terimleriCiz() {
    const d = $('#terimListe'); d.innerHTML = '';
    for (const x of T.terimler) d.append(el('span', { class: 'sh-terim' }, x.terim, el('button', { title: 'Sil', onclick: () => sil('terimler', x.terim) }, '×')));
    if (!T.terimler.length) d.append(el('span', { class: 'mk-ince' }, 'Henüz onaylı terim yok.'));
  }
  function onerileriCiz() {
    const kutu = $('#oneriListe'); kutu.innerHTML = '';
    const o = T.oneriler || {};
    let sayi = 0;
    for (const tur of ['hedefler', 'onemli', 'cizimler', 'terimler', 'sorular', 'yanilgilar']) {
      for (const x of o[tur] || []) {
        sayi++;
        const kart = el('div', { class: 'sh-oneri' }, el('div', { class: 'sh-kim' }, `${TUR_AD[tur]} önerisi · ${x.kim === 'claude' ? 'Claude' : 'hızlı öneri'}`));
        const duz = {};
        if (tur === 'terimler') {
          const g = el('input', { value: x.terim }); duz.terim = () => g.value; kart.append(g);
        } else if (tur === 'cizimler') {
          const g = el('input', { value: x.baslik || '' }); duz.baslik = () => g.value;
          const tarif = el('textarea', { rows: 2 }); tarif.value = x.tarif || ''; duz.tarif = () => tarif.value;
          const bilinen = A && A.SABLONLAR[x.sablon];
          if (x.tur === 'serbest' || x.tur === 'kavram') {
            // Serbest çizim önerisi: küçük tahtada görünür. Kabul etmek onaylamak değildir; 5. adımda önizlenip onaylanır.
            const tahta = kucukTahta();
            tahta.ciz([x.komut]);
            kart.append(g, el('div', { class: 'sh-bolum-on' }, tahta.kap), el('div', { class: 'sh-gerekce' },
              (x.tur === 'kavram' ? 'Kavramsal çizim' : 'Serbest çizim') + ' · kabul ederseniz 5. adıma gelir; orada önizleyip onaylamadan pakete girmez.'), tarif);
            for (const u of x.uyarilar || []) kart.append(el('div', { class: 'sh-gerekce sh-hata' }, u));
          } else
          kart.append(g, el('div', { class: 'sh-gerekce' + (bilinen ? '' : ' sh-hata') },
            bilinen ? `Şablon: ${bilinen.ad || x.sablon} · ${x.varyant || bilinen.varyantlar[0]}${x.bitis ? ' → ' + x.bitis + ' (' + (x.sure_sn || 3) + ' sn canlandırma)' : ''}`
              : `Bilinmeyen şablon: ${x.sablon}. Kabul ederseniz 5. adımda şablonu siz seçin.`), tarif);
        } else {
          const g = el('input', { value: x.baslik || x.metin || '' });
          duz[tur === 'hedefler' ? 'baslik' : 'metin'] = () => g.value;
          const satir = el('div', { class: 'sh-satir' }, g);
          if (tur !== 'yanilgilar' && tur !== 'onemli') { const bl = secim(x.bloom || 'anla', BLOOM, BLOOM_AD); duz.bloom = () => bl.value; satir.append(bl); }
          kart.append(satir);
          if (x.secenekler) kart.append(el('ol', { class: 'mk-not', type: 'A' }, x.secenekler.map((s, i) => el('li', { class: i === x.dogru ? 'sh-tamam' : '' }, s))));
          if (x.ornek_cevap) kart.append(el('div', { class: 'sh-gerekce' }, 'Örnek cevap: ' + x.ornek_cevap));
        }
        if (x.gerekce) kart.append(el('div', { class: 'sh-gerekce' }, x.gerekce));
        kart.append(el('div', { class: 'mk-islem' },
          el('button', { class: 'btn small primary', onclick: () => {
            const d = {}; for (const [k, f] of Object.entries(duz)) d[k] = f();
            degistir('kabul', { ders, tur, oneri_id: x.oneri_id, duzeltme: d }, '#oneriMesaj');
          } }, 'Kabul et'),
          el('button', { class: 'btn small ghost', onclick: () => degistir('reddet', { ders, tur, oneri_id: x.oneri_id }, '#oneriMesaj') }, 'Sil')));
        kutu.append(kart);
      }
    }
    for (const x of o.bolumler || []) { sayi++; kutu.append(bolumKarti(x, true)); }
    if (!sayi) kutu.append(el('p', { class: 'mk-ince' }, 'Onay bekleyen öneri yok.'));
  }

  // ---------- Küçük tahta: canlı tahtanın aynısı, küçültülmüş (bölüm ve serbest çizim önizlemesi) ----------
  if (window.AT && !window.AT.lessonUrl) window.AT.lessonUrl = (lesson, rel) => (/^(https?:|data:|\/)/.test(rel) ? rel : (lesson._base || '') + rel);
  const TAHTA_EN = 960, TAHTA_BOY = 540;
  let tahtaNo = 0;
  function tahtaGorselleri() {
    // Makale şekilleri ders paketlenince bu bilgisayarda çizilir; o zamana kadar önizlemede yer tutucu görünür.
    const assets = {};
    for (const g of (T && T.gorseller) || []) assets[g.id] = { src: `gorseller/${g.id}.png`, caption: (g.baslik ? g.baslik + '. ' : '') + (g.aciklama || ''), alt: g.aciklama || g.id };
    for (const [k, v] of Object.entries(((T && T.ders_iskeleti) || {}).assets || {})) if (!assets[k]) assets[k] = v;
    return assets;
  }
  function kucukTahta() {
    const b = el('div', { class: 'board sh-tahta', 'data-layout': 'notes' }, el('div', { class: 'board-title' }),
      el('div', { class: 'board-body' }, el('div', { class: 'board-visual' }), el('div', { class: 'board-notes' })));
    const kap = el('div', { class: 'canli sh-tahta-kap', role: 'img', 'aria-label': 'Tahta önizlemesi' }, b);
    const olcek = () => { const w = kap.clientWidth; if (w) { b.style.transform = `scale(${w / TAHTA_EN})`; kap.style.height = Math.round(TAHTA_BOY * w / TAHTA_EN) + 'px'; } };
    if (window.ResizeObserver) new ResizeObserver(olcek).observe(kap);
    requestAnimationFrame(olcek);
    return { kap,
      // komut listelerini sırayla, baştan çizer (bir adımın önizlemesi = o adıma kadarki bütün komutlar)
      ciz(komutlar) {
        if (!window.AT || !window.AT.Board) { b.querySelector('.board-notes').textContent = 'Tahta yüklenemedi.'; return; }
        const assets = tahtaGorselleri();
        const tahta = new window.AT.Board(b, { assets, _base: `lessons/ozel-${ders}/` });
        for (const c of komutlar || []) {
          if (!c || typeof c.type !== 'string') continue;
          try {
            if (c.type === 'image' && !assets[c.asset]) tahta.run({ type: 'text', text: `[Görsel: ${c.asset}]` }, true);
            else if (c.type === 'video') tahta.run({ type: 'text', text: `[Video: ${c.caption || c.video || c.youtube || ''}]` }, true);
            else tahta.run(c, true);
          } catch (e) { /* çizilemeyen komut önizlemede atlanır; uyarısı kartta yazılıdır */ }
        }
        // Sayfada birden çok küçük tahta var; ok ucu tanımı (marker) hepsinde aynı kimliği taşır ve gizli bir adımdaki
        // tanım ötekilerin ok uçlarını söndürür. Her tahtanın tanımı kendine özgü kimlik alır.
        b.querySelectorAll('marker[id]').forEach((m) => {
          const eski = m.id, yeni = eski + '-' + (++tahtaNo);
          m.id = yeni;
          m.ownerSVGElement.querySelectorAll(`[marker-end="url(#${eski})"]`).forEach((n) => n.setAttribute('marker-end', `url(#${yeni})`));
        });
        b.querySelectorAll('img').forEach((im) => im.addEventListener('error', () => {
          im.replaceWith(el('p', { class: 'sh-gorsel-yok' }, 'Şekil bu bilgisayarda henüz çizilmedi (dersi paketleyince makalenin PDF\'inden çizilir).'));
        }, { once: true }));
      } };
  }

  // ---------- Anlatım bölümleri: öneri (önizle, düzelt, onayla / sil) ve onaylı bölüm (düzelt / sil) ----------
  function bolumKarti(b, oneri) {
    const adimlar = b.adimlar || [];
    const duz = {};        // adım kimliği → { say?, sil? } (öğretmenin önizlemedeki düzeltmeleri)
    const gorulen = new Set();
    let i = 0;
    const tahta = kucukTahta();
    const baslik = el('input', { value: b.baslik || '', 'aria-label': 'Bölümün başlığı' });
    const sayac = el('span', { class: 'sh-adim-sayac' });
    const metin = el('textarea', { rows: 4, 'aria-label': 'Bu adımda okunan metin' });
    const cikar = el('input', { type: 'checkbox' });
    const canliKutu = el('div', {});
    const durumYazi = el('span', { class: 'mk-ince' });
    const onayla = oneri ? el('button', { class: 'btn small primary', type: 'button' }, 'Önizledim, onayla') : null;
    const kaydet = oneri ? null : el('button', { class: 'btn small primary', type: 'button', disabled: '' }, 'Düzeltmeyi kaydet');
    const kd = secim(b.kademe || 'fakulte', Object.keys(KADEME), KADEME);
    const hd = hedefSecimi((b.hedefler || [])[0]);
    let hedefDegisti = false;
    hd.addEventListener('change', () => { hedefDegisti = true; degisti(); });
    const degisti = () => { if (kaydet) kaydet.disabled = false; };
    baslik.addEventListener('input', degisti); kd.addEventListener('change', degisti);
    const goster = (n) => {
      i = Math.min(adimlar.length - 1, Math.max(0, n));
      const a = adimlar[i] || {};
      gorulen.add(i);
      tahta.ciz(adimlar.slice(0, i + 1).flatMap((x) => x.board || []));
      sayac.textContent = `Adım ${i + 1} / ${adimlar.length}`;
      const d = duz[a.id] || {};
      metin.value = 'say' in d ? d.say : (a.say || '');
      cikar.checked = !!d.sil;
      canliKutu.replaceChildren(...((b.canli || {})[a.id] || []).map((x) => el('p', { class: 'sh-canli' }, el('strong', {}, 'Yalnız canlı tahtada: '), x)));
      if (onayla) {
        onayla.disabled = gorulen.size < adimlar.length;
        durumYazi.textContent = onayla.disabled ? `Onaylamak için bütün adımları önizleyin (${gorulen.size} / ${adimlar.length}).` : 'Bütün adımları gördünüz.';
      }
    };
    metin.addEventListener('input', () => { const a = adimlar[i]; if (a) { (duz[a.id] = duz[a.id] || {}).say = metin.value; degisti(); } });
    cikar.addEventListener('change', () => { const a = adimlar[i]; if (a) { (duz[a.id] = duz[a.id] || {}).sil = cikar.checked; degisti(); } });
    const alanlar = () => {
      const d = { baslik: baslik.value, kademe: kd.value, adimlar: Object.entries(duz).map(([id, v]) => Object.assign({ id }, v)) };
      if (hedefDegisti) d.hedefler = hd.value ? [hd.value] : [];
      return d;
    };
    const mesajYeri = oneri ? '#oneriMesaj' : '#bolumMesaj';
    if (onayla) onayla.addEventListener('click', () => degistir('bolum_kabul', { ders, oneri_id: b.oneri_id, duzeltme: alanlar() }, mesajYeri));
    if (kaydet) kaydet.addEventListener('click', () => degistir('bolum_guncelle', { ders, id: b.id, alanlar: alanlar() }, mesajYeri));
    const silDugme = el('button', { class: 'btn small ghost', type: 'button', onclick: () => {
      if (oneri) degistir('reddet', { ders, tur: 'bolumler', oneri_id: b.oneri_id }, mesajYeri);
      else if (confirm(`“${b.baslik}” bölümü taslaktan silinsin mi?`)) sil('bolumler', b.id);
    } }, 'Sil');
    const ust = oneri ? el('div', { class: 'sh-kim' }, 'Bölüm önerisi · Claude · canlı anlatımdan', el('span', { class: 'sh-etiket sh-bekliyor' }, 'onayınızı bekliyor'))
      : el('div', { class: 'sh-kim' }, `Bölüm ${b.id}` + (b.kaynak === 'ders.json' ? ' · ders.json\'dan alındı' : ' · canlı anlatımdan'),
        el('span', { class: 'sh-etiket sh-onayli' }, 'onaylı' + (b.onay && b.onay.tarih ? ' · ' + b.onay.tarih : '')));
    const kart = el('div', { class: 'sh-bolum' + (oneri ? ' sh-bolum-oneri' : '') }, ust, baslik,
      el('div', { class: 'sh-bolum-govde' },
        el('div', { class: 'sh-bolum-on' }, tahta.kap,
          el('div', { class: 'sh-adim-gezin' },
            el('button', { class: 'btn small', type: 'button', 'aria-label': 'Önceki adım', onclick: () => goster(i - 1) }, '‹'), sayac,
            el('button', { class: 'btn small', type: 'button', 'aria-label': 'Sonraki adım', onclick: () => goster(i + 1) }, '›'))),
        el('div', { class: 'sh-form' },
          el('label', {}, 'Bu adımda okunan metin (düzeltebilirsiniz)', metin),
          el('label', { class: 'sh-kutucuk' }, cikar, ' Bu adımı bölümden çıkar'),
          canliKutu,
          // Alıntı taşıyan bölüm onaylanabilir; yalnız bu bilgisayarda kalır, paketlere girmez.
          b.yerel ? kisitBildirimi(b.yerel) : null, b.yalniz_fakulte ? kisitBildirimi(b.yalniz_fakulte) : null,
          (b.uyarilar || []).length ? el('details', { class: 'sh-bolumler' }, el('summary', {}, `${b.uyarilar.length} çizim uyarısı`), el('ol', {}, b.uyarilar.map((u) => el('li', {}, u)))) : null)),
      el('div', { class: 'sh-satir' }, el('label', { class: 'sh-etiketli' }, 'Hedef ', hd), el('label', { class: 'sh-etiketli' }, 'Paylaşım ', kd)),
      el('div', { class: 'mk-islem' }, onayla || kaydet, silDugme, durumYazi));
    goster(0);
    return kart;
  }
  function bolumleriCiz() {
    const kutu = $('#bolumListe'); kutu.innerHTML = '';
    kutu.append(el('div', { class: 'mk-mesaj', id: 'bolumMesaj', 'aria-live': 'polite' }));
    for (const b of T.bolumler || []) kutu.append(bolumKarti(b, false));
    if (!(T.bolumler || []).length) kutu.append(el('p', { class: 'mk-ince' }, 'Henüz onaylı bölüm yok.'));
  }
  $('#kuralDugme').addEventListener('click', () => degistir('oner_kural', { ders }, '#oneriMesaj'));

  // ---------- 5. Çizim ve animasyonlar ----------
  const kareler = new WeakMap();
  function onizle(svg, c, canlandir) {
    if (!A || !A.SABLONLAR[c.sablon]) return;
    cancelAnimationFrame(kareler.get(svg) || 0);
    const cizim = (varyant, p) => { while (svg.firstChild) svg.removeChild(svg.firstChild);
      try { A.ciz(svg, { template: c.sablon, variant: varyant, labels: p ? [] : 'hepsi', p }, true); } catch (e) { /* şablon çizilemedi */ } };
    const bas = c.varyant || A.SABLONLAR[c.sablon].varyantlar[0];
    if (!canlandir || !c.bitis || c.bitis === bas) { cizim(canlandir && c.bitis ? c.bitis : bas); return; }
    const d0 = A.durum(c.sablon, bas), d1 = A.durum(c.sablon, c.bitis);
    if (!d0 || !d1) { cizim(c.bitis); return; }
    const t0 = performance.now(), sure = (c.sure_sn || 3) * 1000;
    const kare = (t) => {
      const k = Math.min(1, (t - t0) / sure), e = k < 0.5 ? 2 * k * k : 1 - Math.pow(-2 * k + 2, 2) / 2;
      if (k < 1) { cizim(c.bitis, A.araDurum(c.sablon, d0, d1, e)); kareler.set(svg, requestAnimationFrame(kare)); } else cizim(c.bitis);
    };
    cizim(bas);
    kareler.set(svg, requestAnimationFrame(kare));
  }
  // Kavramsal çizim (4.1.3, Aşama 7): orman grafiği. Öğretmen küçük bir tabloyu doldurur; grafik veriden çizilir
  // (js/kavram.js), koordinat yazılmaz. Yazdıkça soldaki küçük tahtada önizlenir, alan değişince taslağa yazılır;
  // "Önizledim, onayla" ile pakete girebilir duruma gelir (serbest çizimle aynı onay düzeni). Veri değişirse onay düşer.
  const OLCU_ADI = { RR: 'RR · göreli risk', OR: 'OR · odds oranı', HR: 'HR · hazard oranı', MD: 'MD · ortalama farkı', SMD: 'SMD · standart ortalama farkı' };
  const sayiGoster = (v) => (v === null || v === undefined ? '' : String(v).replace('.', ','));
  // "0,85" de "0.85" de sayıdır; sayıya çevrilemeyen yazı olduğu gibi kalır (denetim uyarır, satır çizilmez).
  const sayiOku = (yazi) => { const t = String(yazi).trim().replace(',', '.'); if (!t) return null; const n = Number(t); return Number.isFinite(n) ? n : String(yazi).trim(); };
  function ormanKarti(c) {
    const K = window.AT && window.AT.kavram;
    const veri0 = (c.komut && c.komut.veri && typeof c.komut.veri === 'object') ? c.komut.veri : {};
    const tahta = kucukTahta();
    const kucuk = (deger, etiket, yerTutucu) => el('input', { value: sayiGoster(deger), 'aria-label': etiket, placeholder: yerTutucu || '', inputmode: 'decimal' });
    const ad = el('input', { value: c.baslik || '', placeholder: 'Çizimin adı (ör. Orman grafiği: A ile B)' });
    const tarif = el('textarea', { rows: 2, placeholder: 'Eğitmen bu grafikte neyi göstersin? (isteğe bağlı)' });
    tarif.value = c.tarif || '';
    const hedef = hedefSecimi(c.hedef);
    const olculer = (K && K.OLCULER) || Object.keys(OLCU_ADI);
    const olcu = secim(olculer.includes(veri0.olcu) ? veri0.olcu : olculer[0], olculer, OLCU_ADI);
    const baslik = el('input', { value: veri0.baslik || '', placeholder: 'Grafiğin başlığı (isteğe bağlı)' });
    const sol = el('input', { value: veri0.sol_etiket || '', placeholder: 'ör. Deney lehine', 'aria-label': 'Çizginin solundaki yazı' });
    const sag = el('input', { value: veri0.sag_etiket || '', placeholder: 'ör. Kontrol lehine', 'aria-label': 'Çizginin sağındaki yazı' });
    const govde = el('tbody', {});
    const satirEkle = (x) => {
      const y = x || {};
      const tr = el('tr', {}, el('td', {}, el('input', { value: y.ad || '', 'aria-label': 'Çalışma', placeholder: 'ör. Yazar 2020' })),
        el('td', {}, kucuk(y.etki, 'Etki')), el('td', {}, kucuk(y.alt, 'Alt sınır')), el('td', {}, kucuk(y.ust, 'Üst sınır')), el('td', {}, kucuk(y.agirlik, 'Ağırlık')),
        el('td', {}, el('button', { class: 'btn small ghost', type: 'button', title: 'Satırı sil', 'aria-label': 'Satırı sil', onclick: () => { tr.remove(); degisti(true); } }, '×')));
      govde.append(tr);
    };
    const eski = Array.isArray(veri0.calismalar) ? veri0.calismalar.filter((x) => x && typeof x === 'object') : [];
    (eski.length ? eski : [null, null, null]).forEach(satirEkle);
    const oz0 = veri0.ozet && typeof veri0.ozet === 'object' ? veri0.ozet : {};
    const ozet = { etki: kucuk(oz0.etki, 'Özet etki', 'etki'), alt: kucuk(oz0.alt, 'Özet alt sınır', 'alt'), ust: kucuk(oz0.ust, 'Özet üst sınır', 'üst'),
      etiket: el('input', { value: oz0.etiket || '', placeholder: 'Özet', 'aria-label': 'Özet satırının adı' }) };
    const ky0 = veri0.kaynak && typeof veri0.kaynak === 'object' ? veri0.kaynak : {};
    const makaleler = (T.kaynaklar || []).filter((k) => k && k.id);
    const makale = el('select', { 'aria-label': 'Verinin kaynağı' }, el('option', { value: '' }, 'kaynak yok (taslak notu yazılır)'));
    for (const k of makaleler) makale.append(el('option', { value: k.id }, String(k.kisa || k.baslik || k.id).slice(0, 60)));
    if (ky0.makale && !makaleler.some((k) => String(k.id) === String(ky0.makale))) makale.append(el('option', { value: ky0.makale }, ky0.makale + ' (bu derste yok)'));
    makale.value = ky0.makale ? String(ky0.makale) : '';
    const sayfa = el('input', { type: 'number', min: 1, value: ky0.sayfa || '', placeholder: 'sayfa', 'aria-label': 'Makalenin sayfası' });

    const veriKur = () => {
      const v = {};
      for (const k of ['log_olcek', 'etkisizlik']) if (veri0[k] !== undefined && veri0[k] !== null) v[k] = veri0[k]; // ince ayarlar (Claude önerdiyse) korunur
      v.olcu = olcu.value;
      if (baslik.value.trim()) v.baslik = baslik.value.trim();
      v.calismalar = [];
      for (const tr of govde.children) {
        const g = [...tr.querySelectorAll('input')].map((i) => i.value);
        if (!g.some((x) => x.trim())) continue; // boş satır
        const x = { ad: g[0].trim(), etki: sayiOku(g[1]), alt: sayiOku(g[2]), ust: sayiOku(g[3]) };
        if (sayiOku(g[4]) !== null) x.agirlik = sayiOku(g[4]);
        v.calismalar.push(x);
      }
      if ([ozet.etki, ozet.alt, ozet.ust].some((i) => i.value.trim())) {
        v.ozet = { etki: sayiOku(ozet.etki.value), alt: sayiOku(ozet.alt.value), ust: sayiOku(ozet.ust.value) };
        if (ozet.etiket.value.trim()) v.ozet.etiket = ozet.etiket.value.trim();
      }
      if (sol.value.trim()) v.sol_etiket = sol.value.trim();
      if (sag.value.trim()) v.sag_etiket = sag.value.trim();
      if (makale.value) {
        v.kaynak = { makale: makale.value };
        if (sayfa.value.trim()) v.kaynak.sayfa = sayiOku(sayfa.value);
        const k = makaleler.find((m) => String(m.id) === makale.value);
        if (k) v.kaynak.ad = k.kisa || k.baslik || k.id; // önizleme için; kaydederken kısa adı program yazar
      }
      return v;
    };
    // Komutun öteki alanları (ör. Claude'un önerdiği title) korunur; yalnız veri tablodan yeniden kurulur.
    const komutKur = () => Object.assign({}, c.komut, { veri: veriKur() });
    // Sihirbazın öteki alanları gibi kendiliğinden kaydedilir (alan değişince), ama kart yeniden kurulmaz: tabloda
    // yazarken imleç yerinde kalır. Sunucunun cevabıyla yalnız durum bölümü (uyarılar, onay) yenilenir.
    const etiket = el('span', {});
    const durum = el('p', { class: 'mk-ince', 'aria-live': 'polite' });
    const uyariKutu = el('div', {});
    const kaynakNotu = el('p', { class: 'mk-ince' });
    const onay = el('button', { class: 'btn small primary', type: 'button', onclick: () => degistir('cizim_onayla', { ders, id: c.id }) }, 'Önizledim, onayla');
    const kart = el('div', { class: 'sh-cizim sh-kavram' });
    let kirli = false, sira = 0;
    const durumCiz = () => {
      const uyarilar = c.uyarilar || [];
      const bos = !((c.komut.veri || {}).calismalar || []).length;
      etiket.className = 'sh-etiket ' + (c.onay ? 'sh-onayli' : 'sh-bekliyor');
      etiket.textContent = c.onay ? 'onaylı' + (c.onay.tarih ? ' · ' + c.onay.tarih : '') : 'onayınızı bekliyor';
      kart.classList.toggle('sh-bolum-oneri', !c.onay);
      onay.hidden = !!c.onay;
      onay.disabled = kirli || uyarilar.length > 0;
      durum.textContent = kirli ? 'Kaydediliyor…'
        : c.onay ? 'Veriyi değiştirirseniz onay düşer; yeniden önizleyip onaylarsınız.'
          : bos ? 'Tabloyu doldurun; grafik yazdıkça soldaki küçük tahtada çizilir. Sayıları makaledeki gibi yazın (0,85 ya da 0.85).'
            : uyarilar.length ? 'Bu grafik denetimden geçmedi; aşağıdaki sorunları düzeltin.'
              : 'Grafiği soldaki küçük tahtada inceleyin. Onaylamadığınız çizim pakete girmez.';
      uyariKutu.replaceChildren(...(bos || kirli ? [] : uyarilar.map((u) => el('div', { class: 'sh-gerekce sh-hata' }, u))));
    };
    const onizle = () => {
      tahta.ciz([komutKur()]);
      kaynakNotu.textContent = makale.value && sayfa.value.trim() ? '' : `Kaynak ve sayfa seçilmezse grafiğin altına “${(K && K.TASLAK_YAZISI) || 'Taslak'}” yazılır.`;
    };
    const kaydet = async () => {
      const bu = ++sira;
      try {
        const r = await api('oge', { ders, liste: 'cizimler', oge: { id: c.id, baslik: ad.value, tarif: tarif.value, hedef: hedef.value, komut: komutKur() } });
        if (bu !== sira) return; // arkadan yeni bir kayıt gitti; onun cevabı geçerli
        if (r && r.ders === ders && r.kaynaklar) T = r;
        const guncel = (T.cizimler || []).find((x) => x.id === c.id);
        if (guncel) c = guncel;
        kirli = false;
        durumCiz();
        denetle();
      } catch (e) { if (bu === sira) { kirli = false; durumCiz(); hata('#genelMesaj')(e); } }
    };
    function degisti(hemenKaydet) { kirli = true; durumCiz(); onizle(); if (hemenKaydet) kaydet(); }
    const tablo = el('table', { class: 'sh-veri-tablo' }, el('thead', {}, el('tr', {}, ['Çalışma', 'Etki', 'Alt', 'Üst', 'Ağırlık', ''].map((b) => el('th', { scope: 'col' }, b)))), govde);
    const form = el('div', { class: 'sh-form' },
      el('div', { class: 'sh-kim' }, 'Kavramsal çizim · orman grafiği', etiket),
      ad,
      el('div', { class: 'sh-satir' }, el('label', {}, 'Etki ölçüsü ', olcu), el('label', {}, 'Grafiğin başlığı ', baslik)),
      tablo,
      el('div', { class: 'sh-satir' }, el('button', { class: 'btn small', type: 'button', onclick: () => satirEkle() }, '＋ Çalışma ekle')),
      el('div', { class: 'sh-satir sh-ozet-satir' }, el('span', { class: 'sh-ozet-ad' }, 'Özet (elmas)'), ozet.etiket, ozet.etki, ozet.alt, ozet.ust),
      el('div', { class: 'sh-satir' }, el('label', {}, 'Çizginin solu ', sol), el('label', {}, 'Çizginin sağı ', sag)),
      el('div', { class: 'sh-satir' }, el('label', {}, 'Verinin kaynağı ', makale), el('label', { class: 'sh-dar' }, 'Sayfa ', sayfa)),
      kaynakNotu, tarif, durum, uyariKutu,
      el('div', { class: 'sh-satir' }, hedef, onay, el('button', { class: 'btn small ghost', type: 'button', onclick: () => sil('cizimler', c.id) }, 'Sil')));
    form.addEventListener('input', () => degisti(false));   // yazarken: önizleme
    form.addEventListener('change', () => degisti(true));   // alan bitince: taslağa yazılır
    durumCiz();
    onizle();
    kart.append(el('div', { class: 'sh-cizim-sol' }, tahta.kap), form);
    return kart;
  }

  function cizimleriCiz() {
    const kutu = $('#cizimListe'); kutu.innerHTML = '';
    if (!A) { kutu.append(el('p', { class: 'sh-hata' }, 'Şablonlar yüklenemedi.')); return; }
    const sablonlar = Object.keys(A.SABLONLAR);
    for (const c of T.cizimler || []) {
      const kaydet = (alan) => degistir('oge', { ders, liste: 'cizimler', oge: Object.assign({ id: c.id }, alan) });
      if (c.tur === 'kavram' && c.komut && c.komut.template === 'orman-grafigi') { kutu.append(ormanKarti(c)); continue; }
      if (c.tur === 'serbest' || c.tur === 'kavram') {
        // Serbest (ya da kavramsal) çizim: canlı tahtadaki hâliyle önizlenir; öğretmen onaylamadan pakete girmez.
        const tahta = kucukTahta();
        tahta.ciz([c.komut]);
        const ad = el('input', { value: c.baslik || '', placeholder: 'Çizimin adı' });
        ad.addEventListener('change', () => kaydet({ baslik: ad.value }));
        const tr = el('textarea', { rows: 2, placeholder: 'Eğitmen bu çizimde neyi göstersin? (isteğe bağlı)' });
        tr.value = c.tarif || '';
        tr.addEventListener('change', () => kaydet({ tarif: tr.value }));
        const h = hedefSecimi(c.hedef);
        h.addEventListener('change', () => kaydet({ hedef: h.value }));
        const uyarili = (c.uyarilar || []).length > 0;
        const onay = c.onay ? null : el('button', { class: 'btn small primary', type: 'button', disabled: uyarili ? '' : null,
          onclick: () => degistir('cizim_onayla', { ders, id: c.id }) }, 'Önizledim, onayla');
        kutu.append(el('div', { class: 'sh-cizim' + (c.onay ? '' : ' sh-bolum-oneri') }, el('div', { class: 'sh-cizim-sol' }, tahta.kap),
          el('div', { class: 'sh-form' },
            el('div', { class: 'sh-kim' }, c.tur === 'kavram' ? 'Kavramsal çizim' : 'Serbest çizim (şablonsuz)',
              c.onay ? el('span', { class: 'sh-etiket sh-onayli' }, 'onaylı' + (c.onay.tarih ? ' · ' + c.onay.tarih : ''))
                : el('span', { class: 'sh-etiket sh-bekliyor' }, 'onayınızı bekliyor')),
            ad, tr,
            c.onay ? null : el('p', { class: 'mk-ince' }, uyarili ? 'Bu çizim denetimden geçmedi; onaylanamaz. Claude\'dan düzeltmesini isteyin ya da silin.'
              : 'Çizimi soldaki küçük tahtada inceleyin. Onaylamadığınız serbest çizim pakete girmez.'),
            (c.uyarilar || []).map((u) => el('div', { class: 'sh-gerekce sh-hata' }, u)),
            el('div', { class: 'sh-satir' }, h, onay, el('button', { class: 'btn small ghost', onclick: () => sil('cizimler', c.id) }, 'Sil')))));
        continue;
      }
      const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
      svg.setAttribute('viewBox', '0 0 160 90'); svg.setAttribute('class', 'sh-onizleme'); svg.setAttribute('role', 'img');
      svg.setAttribute('aria-label', c.baslik || c.sablon);
      const S = A.SABLONLAR[c.sablon];
      const varyantlar = S ? S.varyantlar : [];
      const baslik = el('input', { value: c.baslik || '', placeholder: 'Çizimin adı (ör. Periodontal cep oluşumu)' });
      baslik.addEventListener('change', () => kaydet({ baslik: baslik.value }));
      const sb = secim(c.sablon, sablonlar, Object.fromEntries(sablonlar.map((k) => [k, A.SABLONLAR[k].ad || k])));
      sb.addEventListener('change', () => kaydet({ sablon: sb.value, varyant: A.SABLONLAR[sb.value].varyantlar[0], bitis: '' }));
      const vr = secim(c.varyant || varyantlar[0], varyantlar.length ? varyantlar : ['']);
      vr.addEventListener('change', () => kaydet({ varyant: vr.value }));
      const bt = secim(c.bitis || '', [''].concat(varyantlar), { '': 'yok (durağan çizim)' });
      bt.addEventListener('change', () => kaydet({ bitis: bt.value }));
      const sure = el('input', { type: 'number', min: 1, max: 20, value: c.sure_sn || 3, 'aria-label': 'Geçiş süresi (saniye)' });
      sure.addEventListener('change', () => kaydet({ sure_sn: sure.value }));
      const tarif = el('textarea', { rows: 2, placeholder: c.bitis ? 'Animasyon tarifi: çizim akarken eğitmen ne söylesin?' : 'Eğitmen bu çizimde neyi göstersin? (isteğe bağlı)' });
      tarif.value = c.tarif || '';
      tarif.addEventListener('change', () => kaydet({ tarif: tarif.value }));
      const hd = hedefSecimi(c.hedef);
      hd.addEventListener('change', () => kaydet({ hedef: hd.value }));
      const oynat = el('button', { class: 'btn small', type: 'button', onclick: () => onizle(svg, c, true) }, c.bitis ? '▶ Canlandır' : '↻ Yeniden çiz');
      kutu.append(el('div', { class: 'sh-cizim' }, el('div', { class: 'sh-cizim-sol' }, svg, oynat),
        el('div', { class: 'sh-form' }, baslik,
          el('div', { class: 'sh-satir' }, el('label', {}, 'Şablon ', sb), el('label', {}, 'Başlangıç durumu ', vr)),
          el('div', { class: 'sh-satir' }, el('label', {}, 'Bitiş durumu (animasyon) ', bt), c.bitis ? el('label', { class: 'sh-dar' }, 'Süre (sn) ', sure) : null),
          tarif, el('div', { class: 'sh-satir' }, hd, el('button', { class: 'btn small ghost', onclick: () => sil('cizimler', c.id) }, 'Sil')))));
      onizle(svg, c, false);
    }
    if (!(T.cizimler || []).length) kutu.append(el('p', { class: 'mk-ince' }, 'Henüz çizim seçilmedi. Seçmezseniz eğitmen konuya uyan şablonu kendisi seçer.'));
  }
  $('#cizimEkle').addEventListener('click', () => {
    if (!A) return;
    const ilk = Object.keys(A.SABLONLAR)[0];
    degistir('oge', { ders, liste: 'cizimler', oge: { sablon: ilk, varyant: A.SABLONLAR[ilk].varyantlar[0], baslik: '' } });
  });

  $('#ormanEkle').addEventListener('click', () => degistir('oge', { ders, liste: 'cizimler',
    oge: { tur: 'kavram', baslik: 'Orman grafiği', komut: { type: 'draw', template: 'orman-grafigi', veri: { olcu: 'RR', calismalar: [] } } } }));

  // ---------- 6. Videolar ----------
  const ytKimlik = (a) => { const m = /(?:youtu\.be\/|youtube(?:-nocookie)?\.com\/(?:watch\?(?:.*&)?v=|embed\/|shorts\/|live\/))([A-Za-z0-9_-]{11})/.exec(a || ''); return m ? m[1] : null; };
  const sureYaz = (sn) => (sn === null || sn === undefined || sn === '') ? '' : `${Math.floor(sn / 60)}:${String(sn % 60).padStart(2, '0')}`;
  function videolariCiz() {
    const ol = $('#videoListe'); ol.innerHTML = '';
    for (const v of T.videolar || []) {
      const kaydet = (alan) => degistir('oge', { ders, liste: 'videolar', oge: Object.assign({ id: v.id }, alan) }, '#videoMesaj');
      const baslik = el('input', { value: v.baslik || '', placeholder: 'Videonun adı' });
      baslik.addEventListener('change', () => kaydet({ baslik: baslik.value }));
      const bas = el('input', { value: sureYaz(v.baslangic), placeholder: 'başlangıç 0:00', 'aria-label': 'Başlangıç' });
      bas.addEventListener('change', () => kaydet({ baslangic: bas.value }));
      const bit = el('input', { value: sureYaz(v.bitis), placeholder: 'bitiş', 'aria-label': 'Bitiş' });
      bit.addEventListener('change', () => kaydet({ bitis: bit.value }));
      const hd = hedefSecimi(v.hedef);
      hd.addEventListener('change', () => kaydet({ hedef: hd.value }));
      const yt = v.tur !== 'dosya';
      const li = el('li', {}, el('div', { class: 'mk-ad' }, yt ? 'YouTube' : 'Kendi videom', el('span', { class: 'mk-rol' }, yt ? 'internet ister' : `${((v.boyut || 0) / 1048576).toFixed(1)} MB`)),
        el('span', { class: 'mk-etiket ' + (yt ? 'calisiyor' : 'hazir') }, yt ? 'bağlantı' : 'dosya'),
        el('div', { class: 'mk-atif' }, yt ? el('a', { href: v.adres, target: '_blank', rel: 'noopener' }, v.adres) : v.dosya),
        el('div', { class: 'sh-satir mk-not' }, baslik), el('div', { class: 'sh-satir mk-not' }, el('span', { class: 'sh-dar' }, bas), el('span', { class: 'sh-dar' }, bit), hd,
          yt ? null : kademeSecimi('videolar', v), el('button', { class: 'btn small ghost', onclick: () => sil('videolar', v.id) }, 'Sil')));
      ol.append(li);
    }
    if (!(T.videolar || []).length) ol.append(el('li', { class: 'mk-ince' }, 'Henüz video yok.'));
  }
  $('#ytEkle').addEventListener('click', async () => {
    const adres = $('#ytAdres').value.trim();
    if (!ytKimlik(adres)) return mesaj('#videoMesaj', 'Bu bir YouTube bağlantısı değil. Videonun adresini tarayıcının adres çubuğundan kopyalayın.', 'kotu');
    await degistir('oge', { ders, liste: 'videolar', oge: { tur: 'youtube', adres, baslik: $('#ytBaslik').value.trim(), baslangic: $('#ytBas').value, bitis: $('#ytBit').value, kademe: 'acik' } }, '#videoMesaj');
    for (const k of ['#ytAdres', '#ytBaslik', '#ytBas', '#ytBit']) $(k).value = '';
  });
  async function videoGonder(dosya) {
    mesaj('#videoMesaj', `${dosya.name} kopyalanıyor…`);
    try {
      await api('video?' + new URLSearchParams({ ders, ad: dosya.name, kademe: $('#videoKademe').value || 'fakulte' }), dosya, true);
      mesaj('#videoMesaj', `${dosya.name} eklendi.`, 'iyi');
      await yukle();
    } catch (e) { mesaj('#videoMesaj', `${dosya.name}: ${e.message}`, 'kotu'); }
  }
  const vBirak = $('#videoBirak');
  vBirak.addEventListener('dragover', (e) => { e.preventDefault(); vBirak.classList.add('ustunde'); });
  vBirak.addEventListener('dragleave', () => vBirak.classList.remove('ustunde'));
  vBirak.addEventListener('drop', (e) => { e.preventDefault(); vBirak.classList.remove('ustunde'); [...e.dataTransfer.files].forEach(videoGonder); });
  $('#videoSec').addEventListener('change', (e) => { [...e.target.files].forEach(videoGonder); e.target.value = ''; });

  // ---------- 6. Denetle ve paketle ----------
  async function denetle() {
    const d = await api('denetle?ders=' + encodeURIComponent(ders)).catch(() => null);
    const k = $('#denetim'); k.innerHTML = '';
    yerelleriIsaretle(d ? [...(d.yerel_kalanlar || []), ...(d.fakulte_kalanlar || [])] : []);
    if (!d) return;
    if (!d.hatalar.length) k.append(el('p', { class: 'sh-tamam' }, 'Paketlemeye hazır.'));
    for (const h of d.hatalar) k.append(el('p', { class: 'sh-hata' }, '✗ ' + h));
    for (const u of d.uyarilar) k.append(el('p', { class: 'sh-uyari' }, '! ' + u));
    if (d.elle_ders_json) {
      // Kurulu derste elle yazılmış ders.json var: bir kez taslağa alınır; sonra bölümlerin tek kaynağı taslak olur.
      k.append(el('div', { class: 'sh-onay-kutu' },
        el('p', {}, 'Bu derste elle yazılmış bir oynatıcı dersi (ders.json) var. İsterseniz bir kez taslağa alın: bölümleri 8. adımda görünür, düzeltebilir ve canlı anlatımdan yeni bölüm ekleyebilirsiniz. Ondan sonra ders.json her paketlemede taslaktan üretilir (özgün dosyanın kopyası saklanır). Almazsanız ders.json yalnız bu bilgisayarda kalır, hiçbir pakete girmez.'),
        el('button', { class: 'btn small', type: 'button', onclick: () => {
          if (confirm('ders.json taslağa alınsın mı? Bu işlem bir kez yapılır.')) degistir('taslaga_al', { ders }, '#paketMesaj');
        } }, 'Taslağa al')));
    }
    iceAlinanGorseller(k, d.ice_alinan_gorseller);
    elleKalanlar(k, d.elle_kalanlar);
    $('#paketDugme').disabled = d.hatalar.length > 0;
  }
  // Taslağa alınan dersin görselleri: öğretmen her birini görüp onaylayana kadar hiçbir pakete girmez (Claude'un eklediği
  // not ve serbest çizimle aynı düzen). Makaleden kesildiği bilinen görsel onaylanamaz, yalnız bu bilgisayarda kalır.
  function iceAlinanGorseller(kap, liste) {
    if (!(liste || []).length) return;
    const ol = el('ol', { class: 'mk-liste sh-ice-gorseller' });
    for (const g of liste) {
      const ad = el('div', { class: 'mk-ad' }, g.id, el('span', { class: 'mk-rol' }, g.src));
      const li = el('li', { class: g.durum === 'bekliyor' ? 'sh-bekleyen-not sh-bolum-oneri' : null }, ad,
        el('img', { class: 'sh-ice-gorsel', src: `lessons/ozel-${ders}/${g.src}`, alt: g.id }));
      if (g.durum === 'bekliyor') {
        ad.append(el('span', { class: 'sh-etiket sh-bekliyor' }, 'onayınızı bekliyor'));
        li.append(el('div', { class: 'mk-not sh-onay-kutu' },
          el('p', {}, 'Bu görsel elle yazılmış dersten taslağa alındı. Siz görüp onaylayana kadar hiçbir pakete girmez; onaylarsanız yalnız fakülte paketine girer. Makaleden kesilmiş ya da paylaşma hakkınız olmayan bir görseli onaylamayın.'),
          el('div', { class: 'sh-satir' }, el('button', { class: 'btn small primary', type: 'button',
            onclick: () => degistir('gorsel_onayla', { ders, id: g.id }, '#paketMesaj') }, 'Önizledim, onayla'))));
      } else if (g.durum === 'onayli') {
        ad.append(el('span', { class: 'sh-etiket sh-onayli' }, 'onaylı' + (g.tarih ? ' · ' + g.tarih : '')));
      } else {
        ad.append(el('span', { class: 'sh-etiket sh-bekliyor' }, 'makaleden · yalnız bu bilgisayarda'));
        li.append(el('p', { class: 'mk-ince' }, 'Bu görsel makaleden kesilmiş; onaylanamaz, hiçbir pakete girmez.'));
      }
      ol.append(li);
    }
    kap.append(el('h3', {}, 'Taslağa alınan görseller'), ol);
  }
  // Kurulu derse elle eklenen dosyalar (elle yazılmış ders.json, yan dosyaları, görseller): bu bilgisayarda kalır,
  // hiçbir pakete girmez. Cümle sunucudan gelir (sihirbaz.ELLE_NOTU).
  function elleKalanlar(kap, e) {
    if (!e || !(e.dosyalar || []).length) return;
    kap.append(el('p', { class: 'sh-uyari' }, e.not), el('ul', {}, e.dosyalar.map((f) => el('li', {}, f))));
  }
  $('#paketDugme').addEventListener('click', async () => {
    mesaj('#paketMesaj', 'Paketleniyor…');
    try {
      const r = await api('paketle', { ders });
      const m = $('#paketMesaj'); m.innerHTML = '';
      for (const [ad, p] of Object.entries(r.paketler)) {
        const i = p.icerik;
        m.append(el('p', { class: 'iyi' }, `${ad === 'acik' ? 'Herkese açık' : 'Fakülte'} paketi: ${p.dosya} (${p.boyut_kb} KB) · `
          + `${i.hedef} hedef, ${i.makale} makale, ${i.not_sayfasi} not bölümü, ${i.vaka} vaka, ${i.soru} soru, `
          + `${i.onemli || 0} önemli nokta, ${i.cizim || 0} çizim, ${i.video || 0} video`));
      }
      if (r.kuruldu) m.append(el('p', {}, `Ders bu bilgisayara da kuruldu (${r.kuruldu}); canlı tahtada deneyebilirsiniz.`));
      if ((r.yerel_kalanlar || []).length) {
        m.append(el('p', { class: 'sh-uyari' }, `Paketlere girmeyen, yalnız bu bilgisayardaki derste kalan ${r.yerel_kalanlar.length} öge:`),
          el('ul', {}, r.yerel_kalanlar.map((u) => el('li', {}, u))));
      }
      if ((r.fakulte_kalanlar || []).length) {
        m.append(el('p', { class: 'sh-uyari' }, `Fakülte paketine giren, herkese açık pakete girmeyen ${r.fakulte_kalanlar.length} öge:`),
          el('ul', {}, r.fakulte_kalanlar.map((u) => el('li', {}, u))));
      }
      elleKalanlar(m, r.elle_kalanlar);
      for (const u of r.uyarilar || []) m.append(el('p', { class: 'sh-uyari' }, '! ' + u));
      T = await api('taslak?ders=' + encodeURIComponent(ders));
      adimlariCiz();
      if (window.KK) window.KK.degisti();
    } catch (e) { hata('#paketMesaj')(e); }
  });
  $('#paketKlasorDugme').addEventListener('click', () => api('klasor_ac', { ders }).catch(hata('#paketMesaj')));

  // ---------- ortak ----------
  async function degistir(yol, govde, mesajYeri) {
    try {
      const r = await api(yol, govde);
      if (r && r.ders === ders && r.kaynaklar) T = r; else T = await api('taslak?ders=' + encodeURIComponent(ders));
      if (mesajYeri) $(mesajYeri).innerHTML = '';
      ciz();
    } catch (e) { hata(mesajYeri || '#genelMesaj')(e); }
  }
  function sil(liste, id) { return degistir('sil', { ders, liste, id }); }

  $('#dersSec').addEventListener('change', (e) => { ders = e.target.value; adim = 1; yukle(); });
  $('#yeniBaslik').addEventListener('input', (e) => {
    const k = $('#yeniKimlik');
    if (!k.dataset.elle) k.value = e.target.value.toLocaleLowerCase('tr').replace(/[çğıöşü]/g, (c) => ({ ç: 'c', ğ: 'g', ı: 'i', ö: 'o', ş: 's', ü: 'u' }[c]))
      .replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 50);
  });
  $('#yeniKimlik').addEventListener('input', (e) => { e.target.dataset.elle = '1'; });
  $('#yeniDugme').addEventListener('click', async () => {
    try {
      const t = await api('yeni', { ders: $('#yeniKimlik').value.trim(), baslik: $('#yeniBaslik').value.trim() });
      ders = t.ders; $('#yeniKutu').hidden = true; adim = 1;
      $('#genelMesaj').replaceChildren();  // önceki denemenin kimlik uyarısı kalmasın (28 Kasım 2026 raporu)
      await baslat();
    } catch (e) { hata('#genelMesaj')(e); }
  });
  baslat();
}());
