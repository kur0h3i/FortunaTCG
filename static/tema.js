/* Tema (Sistema / Oscuro / Claro) y acento del juego. Se carga en <head>, antes del CSS, para que la primera pintura
   ya salga con el tema y el color del juego correctos (sin parpadeo). Archivo propio: la CSP no admite scripts en línea. */
(function () {
  'use strict';
  var K = 'fortuna.tema', de = document.documentElement;
  function lee(k) { try { return window.localStorage.getItem(k); } catch (e) { return null; } }   // modo privado: se ignora
  function pon(t) { if (t === 'dark' || t === 'light') de.setAttribute('data-theme', t); else de.removeAttribute('data-theme'); }
  pon(lee(K));
  var m = /^#\/?(mtg|pokemon|riftbound)\b/.exec(location.hash || '');
  de.setAttribute('data-juego', m ? m[1] : location.hash.length > 2 ? 'mtg' : lee('fortuna.juego') || 'mtg');
  window.FortunaTema = {
    actual: function () { return de.getAttribute('data-theme') || ''; },   // '' = el del sistema
    poner: function (t) { pon(t); try { if (t === 'dark' || t === 'light') window.localStorage.setItem(K, t); else window.localStorage.removeItem(K); } catch (e) { /* sin almacenamiento: dura hasta recargar */ } }
  };
})();
