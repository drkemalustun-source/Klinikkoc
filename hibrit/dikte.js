/* KlinikKoç hibrit deneme: mikrofonu artifact'ın `dictation` yeteneğine bağlar.
 *
 * Artifact çerçevesinde tarayıcının kendi tanıyıcısı (webkitSpeechRecognition) mikrofon izni alamaz ve Duyu
 * sunucuda ses kaydı ister. Claude uygulaması ise `dictation` ile konuşmayı yazıya çevirir (ses sayfaya
 * gelmez). Bu dosya js/canli.js'ten ÖNCE yüklenir ve window.SpeechRecognition'ı, `dictation` varsa onu
 * kullanan küçük bir eşdeğerle değiştirir; canli.js'in "Tarayıcı" dikte motoru değişmeden çalışır.
 * `dictation` yoksa (Safari, kuruluş dışı izleyici, ana pencere dışı) özgün tanıyıcıya düşer.
 *
 * canli.js'in kullandığı yüzey: lang, continuous, interimResults, maxAlternatives, start(), stop(), abort(),
 * onresult({resultIndex, results}), onerror({error}), onend().
 */
(function () {
  'use strict';
  const Ozgun = window.SpeechRecognition || window.webkitSpeechRecognition || null;
  let dikte = null; // claude.use('dictation') sonucu; start() tıklamadan senkron çağrılmalı
  if (window.claude && window.claude.use) {
    window.claude.use('dictation').then((d) => { dikte = d; }).catch(() => {});
  }

  // SpeechRecognitionResult benzeri: r.isFinal, r[0].transcript, r[0].confidence, r.length
  const sonuc = (metin, son) => { const r = [{ transcript: metin, confidence: 0 }]; r.isFinal = son; return r; };

  // dictation EndReason / ErrorCode → Web Speech error adı (canli.js mesajları bunlara göre)
  const HATA = {
    not_granted: 'not-allowed', unavailable: 'service-not-allowed', upstream_error: 'audio-capture',
    rate_limited: 'network', dismissed: 'aborted', stopped: 'aborted', no_gesture: 'not-allowed',
  };

  class DikteTanima {
    constructor() {
      this.lang = 'tr-TR';
      this.continuous = true;
      this.interimResults = true;
      this.maxAlternatives = 1;
      this.onresult = null;
      this.onerror = null;
      this.onend = null;
      this._ozgun = null;
      this._abone = [];
      this._sonlar = [];
      this._bitti = false;
    }

    _yay(ad, olay) { const f = this['on' + ad]; if (typeof f === 'function') { try { f.call(this, olay); } catch (e) { console.error(e); } } }

    _bitir() {
      if (this._bitti) return;
      this._bitti = true;
      for (const u of this._abone.splice(0)) { try { u(); } catch (e) { /* zaten kapalı */ } }
      this._yay('end', {});
    }

    _sonuclar(ara) {
      const l = this._sonlar.map((m) => sonuc(m, true));
      if (ara) l.push(sonuc(ara, false));
      return l;
    }

    start() {
      if (!dikte) return this._ozgunBaslat();
      const d = dikte;
      this._bitti = false;
      this._sonlar = [];
      this._abone.push(
        d.onPartial(({ text }) => {
          if (!text) return;
          this._yay('result', { resultIndex: this._sonlar.length, results: this._sonuclar(text) });
        }),
        d.onFinal(({ text }) => {
          const m = String(text || '').trim();
          if (!m) return;
          this._sonlar.push(m);
          this._yay('result', { resultIndex: this._sonlar.length - 1, results: this._sonuclar('') });
        }),
        d.onState(({ state, reason }) => {
          if (state !== 'idle') return;
          if (reason && reason !== 'stopped' && reason !== 'viewer_stopped' && reason !== 'hidden') {
            this._yay('error', { error: HATA[reason] || 'audio-capture' });
          }
          this._bitir();
        }),
      );
      // Tıklamadan senkron çağrılır (canli.js mikBtn tıklaması → rec.start()).
      d.start({ language: 'tr' }).catch((e) => {
        const kod = e && e.code;
        if (kod === 'unavailable') {
          // Türkçe sunulmuyorsa izleyicinin kendi diliyle bir kez daha denemek tıklama ister; bildir.
          this._yay('error', { error: 'service-not-allowed' });
        } else if (kod !== 'stopped') {
          this._yay('error', { error: HATA[kod] || 'audio-capture' });
        }
        this._bitir();
      });
    }

    stop() {
      if (this._ozgun) return this._ozgun.stop();
      if (dikte) dikte.stop().catch(() => {}).then(() => this._bitir());
      else this._bitir();
    }

    abort() {
      if (this._ozgun) return this._ozgun.abort();
      this.stop();
    }

    _ozgunBaslat() {
      if (!Ozgun) {
        this._yay('error', { error: 'audio-capture' });
        return this._bitir();
      }
      const r = new Ozgun();
      for (const k of ['lang', 'continuous', 'interimResults', 'maxAlternatives']) r[k] = this[k];
      r.onresult = (e) => this._yay('result', e);
      r.onerror = (e) => this._yay('error', e);
      r.onend = () => this._yay('end', {});
      this._ozgun = r;
      r.start();
    }
  }

  window.SpeechRecognition = DikteTanima;
  window.webkitSpeechRecognition = DikteTanima;
  window.KKH = window.KKH || {};
  window.KKH.dikteVar = () => !!dikte;
})();
