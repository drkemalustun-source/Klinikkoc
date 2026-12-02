/* KlinikKoç hibrit deneme: ana ekranın (ana.html) çerçeve köprüsü.
 *
 * Ana ekran, tahtanın üstünde bir çerçevede (iframe) açılır. Çerçevenin kendi bağlayıcı erişimi yoktur:
 * fetch ve ders görselleri üst sayfanın köprüsünden (hibrit/kopru.js, window.parent.KKH) geçer.
 * "Tahtayı aç" bağlantıları ana ekranı kapatır; seçim yapıldıysa Claude seçilen konularla derse başlar.
 */
(function () {
  'use strict';
  const U = window.parent && window.parent !== window ? window.parent.KKH : null;
  if (!U) return;
  window.fetch = (girdi, secenek) => U.fetch(girdi, secenek).then(async (y) => {
    // Seçim kaydedilince Claude'a gidecek cümle saklanır ("Tahtayı aç" ile gönderilir).
    const url = typeof girdi === 'string' ? girdi : (girdi && girdi.url) || '';
    if (/\/api\/ana\/secim/.test(url) && y.ok) {
      try { const v = await y.clone().json(); U.bekleyenCumle = v.claude_cumlesi || null; } catch (e) { /* yok */ }
    }
    return y;
  });
  document.addEventListener('DOMContentLoaded', () => U.gozle(document));
  document.addEventListener('click', (e) => {
    const a = e.target.closest && e.target.closest('a[href]');
    if (!a) return;
    const h = a.getAttribute('href');
    if (/^(canli\.html|index\.html)/.test(h)) { e.preventDefault(); U.anaKapat(true); }
    else if (/^ana\.html/.test(h)) { e.preventDefault(); location.reload(); }
  }, true);
})();
