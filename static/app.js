(function () {
'use strict';
/* Fortuna. Toda la interfaz se construye con h() y textContent: ningún dato (nombres de carta, errores de
   GatheRs o Scryfall, títulos) se interpreta como HTML. Sin build. Los datos salen de /api. */
var COLN = { W: 'Blanco', U: 'Azul', B: 'Negro', R: 'Rojo', G: 'Verde' };
var SETN = { FIN: 'Final Fantasy', FCA: 'Final Fantasy (reimpresiones)', MSH: 'Marvel Super Heroes', NEO: 'Kamigawa: Neon Dynasty', BRO: "The Brothers' War" };
var EST = {
  construible: { l: 'Construible', ic: 'check' }, casi: { l: 'Casi', ic: 'half' }, bloqueado: { l: 'Bloqueado', ic: 'block' },
  inconsistente: { l: 'Inconsistente', ic: 'warn' }, construido: { l: 'Construido', ic: 'built' }
};
var EST_ORDER = ['construible', 'casi', 'bloqueado', 'inconsistente', 'construido'];
var ORD = { construible: 0, casi: 1, bloqueado: 3, inconsistente: 2, construido: 4 };
var BAS = ['Plains', 'Island', 'Swamp', 'Mountain', 'Forest'];

/* ---------- utilidades DOM ---------- */
var PROPS = { checked: 1, disabled: 1, hidden: 1, open: 1, value: 1, selected: 1, indeterminate: 1 };
function add(e, k) {
  if (k == null || k === false) return;
  if (Array.isArray(k)) { k.forEach(function (x) { add(e, x); }); return; }
  e.appendChild(k.nodeType ? k : document.createTextNode(String(k)));
}
function h(tag, a) {
  var e = document.createElement(tag);
  if (a) Object.keys(a).forEach(function (key) {
    var v = a[key]; if (v == null || v === false) return;
    if (key === 'class') e.className = v;
    else if (key === 'style') Object.assign(e.style, v); // CSSOM: la CSP no admite style="" en línea
    else if (key.slice(0, 2) === 'on') e.addEventListener(key.slice(2), v);
    else if (PROPS[key]) e[key] = v;
    else e.setAttribute(key, v === true ? '' : v);
  });
  for (var i = 2; i < arguments.length; i++) add(e, arguments[i]);
  return e;
}
var SVGNS = 'http://www.w3.org/2000/svg';
var IC = {
  check: ['M20 12a8 8 0 1 1-16 0 8 8 0 0 1 16 0z', 'M8.6 12.2l2.4 2.4 4.5-5'],
  built: ['M20 12a8 8 0 1 1-16 0 8 8 0 0 1 16 0z', 'M8.6 12.2l2.4 2.4 4.5-5'],
  half: ['M20 12a8 8 0 1 1-16 0 8 8 0 0 1 16 0z', 'M12 4a8 8 0 0 1 0 16z'],
  sun: ['M16 12a4 4 0 1 1-8 0 4 4 0 0 1 8 0z', 'M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M5.3 18.7l1.4-1.4M17.3 6.7l1.4-1.4'],
  moon: ['M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z'],
  block: ['M20 12a8 8 0 1 1-16 0 8 8 0 0 1 16 0z', 'M6.4 6.4l11.2 11.2'],
  warn: ['M12 4l9 16H3z', 'M12 10v4', 'M12 17v.4'],
  star: ['M12 3.2l2.7 5.6 6.1.8-4.5 4.2 1.1 6.1L12 17l-5.4 2.9 1.1-6.1-4.5-4.2 6.1-.8z'],
  copy: ['M8 8h12v12H8z', 'M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2'],
  sync: ['M20 11a8 8 0 0 0-14.5-4.5L4 8', 'M4 4v4h4', 'M4 13a8 8 0 0 0 14.5 4.5L20 16', 'M20 20v-4h-4'],
  search: ['M11 4a7 7 0 1 1 0 14 7 7 0 0 1 0-14z', 'M16.5 16.5L21 21'],
  upload: ['M12 16V4', 'M7 9l5-5 5 5', 'M4 16v4h16v-4'],
  x: ['M6 6l12 12', 'M18 6L6 18'],
  info: ['M20 12a8 8 0 1 1-16 0 8 8 0 0 1 16 0z', 'M12 11v5', 'M12 8v.4'],
  back: ['M15 5l-7 7 7 7'],
  spark: ['M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z'],
  deck: ['M5 6h10v14H5z', 'M9 4h10v14'],
  box: ['M4 8l8-4 8 4v8l-8 4-8-4z', 'M4 8l8 4 8-4', 'M12 12v8'],
  pack: ['M5 9h14v11H5z', 'M4 5h16v4H4z', 'M10 13h4'],
  plus: ['M12 5v14', 'M5 12h14'],
  stop: ['M7 7h10v10H7z'],
  grid: ['M4 4h7v7H4z', 'M13 4h7v7h-7z', 'M4 13h7v7H4z', 'M13 13h7v7h-7z'],
  trash: ['M5 7h14', 'M10 7V4h4v3', 'M7 7l1 13h8l1-13', 'M10 11v6', 'M14 11v6'],
  minus: ['M5 12h14'],
  heart: ['M12 20s-7-4.5-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.5-7 10-7 10z'],
  download: ['M12 4v12', 'M7 11l5 5 5-5', 'M4 20h16'],
  list: ['M9 6h11', 'M9 12h11', 'M9 18h11', 'M4.5 6h.01', 'M4.5 12h.01', 'M4.5 18h.01'],
  print: ['M7 9V4h10v5', 'M7 17H5v-7h14v7h-2', 'M7 14h10v6H7z'],
  move: ['M4 12h14', 'M14 7l5 5-5 5'],
  edit: ['M4 20h4L19 9l-4-4L4 16z', 'M13 7l4 4'],
  bug: ['M9 7a3 3 0 0 1 6 0', 'M8 9h8v6a4 4 0 0 1-8 0z', 'M12 11v8', 'M4 12h4M16 12h4M5 7l3 2M19 7l-3 2M5 18l3-2M19 18l-3-2'],
  more: ['M6.5 12a1.5 1.5 0 1 1-3 0 1.5 1.5 0 0 1 3 0z', 'M13.5 12a1.5 1.5 0 1 1-3 0 1.5 1.5 0 0 1 3 0z', 'M20.5 12a1.5 1.5 0 1 1-3 0 1.5 1.5 0 0 1 3 0z'],
  /* emblemas de la rejilla de categorías: geometría propia, uno por formato (Magic) u origen (Riftbound) */
  'f-std': ['M12 3l7.8 4.5v9L12 21l-7.8-4.5v-9z', 'M12 8.5l3 1.75v3.5L12 15.5l-3-1.75v-3.5z'],
  'f-pio': ['M12 3.5l8.5 16h-17z', 'M7.6 14h8.8', 'M12 9.5v4.5'],
  'f-his': ['M6.5 4h11', 'M6.5 20h11', 'M8 4l4 8 4-8', 'M8 20l4-8 4 8'],
  'f-tim': ['M12 12C9.5 7.5 2.5 7.5 2.5 12S9.5 16.5 12 12s9.5-4.5 9.5 0-7 4.5-9.5 0z'],
  'f-mod': ['M12 3l9 9-9 9-9-9z', 'M12 8l4 4-4 4-4-4z'],
  'f-leg': ['M4 8.5L12 4l8 4.5z', 'M6.5 11v6.5', 'M10 11v6.5', 'M14 11v6.5', 'M17.5 11v6.5', 'M4 20h16'],
  'f-vin': ['M6.5 4h11L21 9l-9 11L3 9z', 'M3 9h18', 'M12 20L8.5 9l1.5-5', 'M12 20l3.5-11L14 4'],
  'f-pau': ['M12 4a8 8 0 1 1 0 16 8 8 0 0 1 0-16z', 'M12 9a3 3 0 1 1 0 6 3 3 0 0 1 0-6z'],
  'f-bra': ['M12 3l7 3v6c0 4.5-3 7.5-7 9-4-1.5-7-4.5-7-9V6z', 'M12 9l3 3-3 3-3-3z'],
  'f-com': ['M4 19h16', 'M4.5 16L3 7.5l5 3.5 4-6.5 4 6.5 5-3.5-1.5 8.5z'],
  'f-oat': ['M4 20L13.5 10.5', 'M17 3l1.2 2.8L21 7l-2.8 1.2L17 11l-1.2-2.8L13 7l2.8-1.2z'],
  'f-otro': ['M12 4a8 8 0 1 1 0 16 8 8 0 0 1 0-16z', 'M8 12h.01', 'M12 12h.01', 'M16 12h.01']
};
function ic(name, cls) {
  var s = document.createElementNS(SVGNS, 'svg');
  s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('aria-hidden', 'true'); s.setAttribute('class', 'ic ' + (cls || '') + ' ic-' + name);
  IC[name].forEach(function (d) { var p = document.createElementNS(SVGNS, 'path'); p.setAttribute('d', d); s.appendChild(p); });
  return s;
}
/* R5: las colecciones de GatheRs se llaman por su slug («col-fin»); se enseña el set («Final Fantasy (FIN)») y el slug queda en title */
function nomCol(n) { var m = /^col-([a-z0-9]+)$/i.exec(n || ''); if (!m) return n; var c = m[1].toUpperCase(); return SETN[c] ? SETN[c] + ' (' + c + ')' : c; }
function plural(n, a, b) { return n + ' ' + (n === 1 ? a : b); }
function tierOf(q) { return q == null ? '–' : q >= 92 ? 'S' : q >= 85 ? 'A' : q >= 75 ? 'B' : 'C'; }
function bar(pct) { return h('i', { style: { width: Math.max(0, Math.min(100, pct)) + '%' } }); }
function fecha(iso) {
  if (!iso) return '';
  var d = new Date(iso); if (isNaN(d)) return '';
  var m = Math.round((Date.now() - d.getTime()) / 60000);
  var rel = m < 1 ? 'hace un momento' : m < 60 ? 'hace ' + m + ' min' : m < 1440 ? 'hace ' + Math.round(m / 60) + ' h' : 'hace ' + Math.round(m / 1440) + ' d';
  return d.toLocaleString('es-ES', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }) + ' (' + rel + ')';
}

function fechaDia(iso) { var d = new Date(String(iso) + 'T12:00:00'); return isNaN(d) ? '' : d.toLocaleDateString('es-ES', { day: 'numeric', month: 'short', year: 'numeric' }); }   // «2026-11-25», sin hora

/* ---------- errores recientes, para «Reportar un fallo»: solo en memoria, 10 como mucho, texto corto y sin cuerpos de respuesta ---------- */
var ERRS = [];
function anotaErr(t) { ERRS.push(new Date().toISOString().slice(11, 19) + ' ' + String(t).slice(0, 200)); if (ERRS.length > 10) ERRS.shift(); }
window.addEventListener('error', function (ev) { anotaErr('Error: ' + (ev.message || 'sin mensaje') + (ev.lineno ? ' (línea ' + ev.lineno + ')' : '')); });
window.addEventListener('unhandledrejection', function (ev) { var r = ev.reason; anotaErr('Promesa rechazada: ' + (r && r.message ? r.message : String(r))); });
function rutaApi(path) { return path.split('?')[0].split('/').slice(0, 3).join('/') + (path.split('?')[0].split('/').length > 3 ? '/…' : ''); }   // «/api/mazos/…»: sin ids ni consulta

/* ---------- API ---------- */
function api(path, o) {
  var m = (o && o.method) || 'GET';
  return fetch(path, o).then(function (r) {
    if (!r.ok) anotaErr(m + ' ' + rutaApi(path) + ' → ' + r.status);
    return r.json().catch(function () { return null; }).then(function (data) { return { ok: r.ok, status: r.status, data: data }; });
  }, function () { anotaErr(m + ' ' + rutaApi(path) + ' → sin conexión'); return { ok: false, status: 0, data: { error: 'No se pudo contactar con el servidor de Fortuna.' } }; });
}
function post(path, body) { return api(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}) }); }
function errText(r) {   // qué falló, en frases; «detail» es lo que da FastAPI (422 de validación, 404 de ruta)
  var d = r.data || {}, det = typeof d.detail === 'string' ? d.detail : Array.isArray(d.detail) ? 'datos no válidos (' + d.detail.map(function (x) { return x.msg; }).join('; ') + ')' : null;
  if (r.status === 0) return 'No hay conexión con Fortuna: revisa la red o que el servidor esté encendido. Tus datos siguen guardados en el servidor.';
  if (d.error) return d.error;
  if (det && r.status < 500) return det;
  if (r.status >= 500) return 'Fortuna falló al leer o guardar los datos (error ' + r.status + '). Tus datos están a salvo: prueba otra vez.';
  return 'Error ' + r.status;
}

/* ---------- estado ---------- */
var S = { filt: { est: 'todos', tier: {}, fav: false, sort: 'estado', q: '' }, cat: null, inv: { q: '', mode: 'todas', lim: 30 },
  gen: { fmt: 'mod', cache: false, err: null }, busy: false, csvErr: null, msg: null, juego: 'mtg' };
var D = { list: null, estado: null, juegos: null, config: null };
/* si /api/juegos falla, Magic como siempre */
var MAGIC = { clave: 'mtg', nombre: 'Magic', acabados: ['normal', 'foil', 'etched'], moneda: 'EUR', imagenes: true, mazos: true, precons: true, generador: true, filtros: true };
var poll = null;

/* ---------- componentes ---------- */
function pips(c) {
  var cs = (c || '').split('');
  if (!cs.length) return h('span', { class: 'pips', role: 'img', 'aria-label': 'Incoloro' }, h('span', { class: 'pip pip-C' }, '·'));
  return h('span', { class: 'pips', role: 'img', 'aria-label': cs.map(function (x) { return COLN[x]; }).join(' y ') },
    cs.map(function (x) { return h('span', { class: 'pip pip-' + x, 'aria-hidden': 'true' }, x); }));
}
function badge(e, big) { var x = EST[e]; return h('span', { class: 'badge b-' + e + (big ? ' big' : '') }, ic(x.ic), x.l); }
function tag(txt, cls, icon) { return h('span', { class: 'tag ' + (cls || '') }, icon ? ic(icon) : null, txt); }
function btn(txt, o) {
  o = o || {};
  return h(o.href ? 'a' : 'button', { class: 'btn ' + (o.cls || ''), type: o.href ? null : 'button', href: o.href, onclick: o.on, disabled: o.disabled, 'aria-pressed': o.pressed, 'data-key': o.key },
    o.icon ? ic(o.icon) : null, txt);
}
function banner(kind, title, body, actions) {
  return h('div', { class: 'banner ' + kind, role: kind === 'error' ? 'alert' : 'status' }, ic(kind === 'info' ? 'info' : 'warn'),
    h('div', { class: 'bn-t' }, h('strong', null, title), body ? h('p', null, body) : null, actions ? h('div', { class: 'acts' }, actions) : null));
}
function empty(title, body, actions, icon) {
  return h('div', { class: 'empty' }, ic(icon || 'box', 'big'), h('h3', null, title), h('p', null, body), actions ? h('div', { class: 'acts' }, actions) : null);
}
var toastT;
function toast(msg, label, fn) {
  var t = document.getElementById('toast'); t.textContent = '';
  t.appendChild(h('span', null, msg));
  if (label) t.appendChild(h('button', { class: 'toast-btn', type: 'button', onclick: function () { t.hidden = true; fn(); } }, label));
  t.dataset.ruta = location.hash;   // se cierra al cambiar de pantalla (hashchange)
  t.hidden = false; clearTimeout(toastT); toastT = setTimeout(function () { t.hidden = true; }, label ? 7000 : 3600);
}
/* tema: un botón pequeño que cicla Sistema -> Oscuro -> Claro; en escritorio solo el icono (al pie de la barra), en móvil una fila en «Más» */
var TEMAS = [['', 'Sistema', 'half'], ['dark', 'Oscuro', 'moon'], ['light', 'Claro', 'sun']];
function temaBtn(T) {
  var b = h('button', { type: 'button', class: 'tema-b', 'data-key': 'tema' });
  function pinta() {
    var i = Math.max(0, TEMAS.map(function (t) { return t[0]; }).indexOf(T.actual())), t = TEMAS[i], sig = TEMAS[(i + 1) % TEMAS.length];
    b.textContent = ''; b.appendChild(ic(t[2])); b.appendChild(h('span', { class: 'tema-t' }, 'Tema: ' + t[1]));
    b.setAttribute('aria-label', 'Tema: ' + t[1] + '. Cambiar a ' + sig[1]); b.title = 'Tema: ' + t[1] + ' (pulsa para ' + sig[1].toLowerCase() + ')';
    return sig;
  }
  pinta();
  b.addEventListener('click', function () { var i = TEMAS.map(function (t) { return t[0]; }).indexOf(T.actual()); T.poner(TEMAS[(Math.max(0, i) + 1) % TEMAS.length][0]); pinta(); announce(b.getAttribute('aria-label').split('.')[0]); });
  return b;
}
function announce(msg) { document.getElementById('live').textContent = msg; }
function fail(r) { return banner('error', r.status === 0 ? 'Sin conexión con Fortuna' : 'No se pudo cargar esta pantalla', errText(r), [btn('Reintentar', { icon: 'sync', key: 'reintentar', on: function () { again(); } })]); }

/* ---------- rutas: #/<juego>/<vista>/<id>?…; las de antes (#/mazos…) son de Magic y se reescriben ---------- */
var JUEGOS_RUTA = ['mtg', 'pokemon', 'riftbound'], VISTAS = ['mazos', 'posibles', 'inventario', 'coleccion', 'generar', 'precons', 'tier'];
function ultimoJuego(j) {   // localStorage puede no existir o fallar (modo privado): se ignora
  try { if (j === undefined) return window.localStorage.getItem('fortuna.juego'); window.localStorage.setItem('fortuna.juego', j); } catch (e) { return null; }
  return null;
}
function juegoDe(clave) { return (D.juegos || [MAGIC]).filter(function (x) { return x.clave === clave; })[0] || null; }
function juegoAct() { return juegoDe(S.juego) || MAGIC; }
function vistaDe(J, v) { return v === 'coleccion' || (v === 'precons' ? J.precons : v === 'generar' ? J.generador : v === 'inventario' || v === 'tier' ? J.clave === 'mtg' : J.mazos); }   // inventario y tier: de Magic
function aMazos(v, id) { return '#/' + S.juego + '/' + v + (id ? '/' + encodeURIComponent(id) : ''); }   // mazos y posibles del juego actual
function route() {
  var raw = (location.hash || '').replace(/^#\/?/, '').split('?'), p = raw[0] ? raw[0].split('/') : [], q = raw[1] || '';
  var j = JUEGOS_RUTA.indexOf(p[0]) >= 0 ? p.shift() : p.length ? 'mtg' : ultimoJuego();
  if (!juegoDe(j)) j = 'mtg';
  var v = p[0] || (juegoDe(j).mazos ? 'mazos' : 'coleccion');
  if (VISTAS.indexOf(v) < 0 || !vistaDe(juegoDe(j), v)) { v = juegoDe(j).mazos ? 'mazos' : 'coleccion'; p = [v]; q = ''; }
  p[0] = v;
  if ((v === 'mazos' || v === 'posibles') && !p[1] && /(^|&)f=/.test(q)) {   // enlaces de antes (?f=mod): la categoría del formato
    var qs = new URLSearchParams(q), c = catDe({ fmt: qs.get('f'), o: '' }, j); qs.delete('f'); q = qs.toString();
    if (c) p[1] = slugDe(c, j);
  }
  var canon = '#/' + j + '/' + p.join('/') + (q ? '?' + q : '');
  if (location.hash !== canon) history.replaceState(null, '', canon);
  return { j: j, v: v, id: p[1] ? decodeURIComponent(p[1]) : null, q: new URLSearchParams(q) };
}
var main = document.getElementById('main');
function loadFilt(q) {
  var f = S.filt; f.q = q.get('q') || ''; f.est = q.get('est') || 'todos'; f.fav = q.get('fav') === '1'; f.sort = q.get('o') || 'estado';
  f.tier = {}; (q.get('tier') || '').split('').forEach(function (t) { if ('SABC'.indexOf(t) >= 0) f.tier[t] = 1; });
}
function saveFilt() {
  var f = S.filt, q = new URLSearchParams();
  if (f.q) q.set('q', f.q);
  if (f.est !== 'todos') q.set('est', f.est);
  if (f.fav) q.set('fav', '1');
  if (f.sort !== 'estado') q.set('o', f.sort);
  if (Object.keys(f.tier).length) q.set('tier', Object.keys(f.tier).join(''));
  var s = q.toString(); history.replaceState(null, '', aMazos(S.vista === 'posibles' ? 'posibles' : 'mazos', S.cat ? slugDe(S.cat) : null) + (s ? '?' + s : ''));
}
function stopPoll() { if (poll) { clearInterval(poll); poll = null; } }

function render(opts) {
  if (!D.juegos) return api('/api/juegos').then(function (x) { D.juegos = x.ok && x.data.juegos.length ? x.data.juegos : [MAGIC]; return render(opts); });
  opts = opts || {}; stopPoll();
  var r = route();
  S.juego = r.j; ultimoJuego(r.j); document.documentElement.setAttribute('data-juego', r.j);   // --game-accent (app.css)
  var cm = juegoDe('mtg'); if (cm && cm.formatos) { FMT = {}; Object.keys(cm.formatos).forEach(function (k) { if (k !== 'otro') FMT[k] = cm.formatos[k]; }); }
  S.vista = r.v; S.cat = (r.v === 'mazos' || r.v === 'posibles') && r.id ? catSlug(r.id) : null;
  if ((r.v === 'mazos' || r.v === 'posibles') && (!r.id || S.cat)) loadFilt(r.q); if (S.filt.est !== 'todos' && estVista().indexOf(S.filt.est) < 0) S.filt.est = 'todos';
  var ae = document.activeElement, key = ae && ae.dataset ? ae.dataset.key : null, scrollY = window.scrollY, seq = ++renderSeq;
  main.setAttribute('aria-busy', 'true');
  var skel = null;
  if (!D.estado) api('/api/estado').then(function (x) { if (x.ok && !D.estado) { D.estado = x.data; if (chromeBuilt) chrome(route()); } });   // el chip no espera a una vista que lea el estado
  if (!opts.keep) {   // al navegar: la nav marca ya el destino y, si tarda, un esqueleto con el título nuevo en vez de la pantalla anterior
    chrome(r);
    skel = setTimeout(function () {
      if (seq !== renderSeq) return;
      var rej = (r.v === 'mazos' || r.v === 'posibles') && !r.id;   // la rejilla de categorías: tarjetas en vez de filas
      main.textContent = ''; main.appendChild(h('div', { class: 'page skel-page', 'aria-hidden': 'true' }, h('div', { class: 'pagehead' }, h('h1', null, TITULOS[r.v])),
        rej ? h('div', { class: 'catgrid' }, [0, 1, 2, 3].map(function () { return h('div', { class: 'skel catskel' }); })) : [h('div', { class: 'skel' }), h('div', { class: 'skel' }), h('div', { class: 'skel' })]));
    }, 300);
  }
  var view = r.v === 'mazos' || r.v === 'posibles' ? viewMazos(r) : r.v === 'inventario' ? viewInv() : r.v === 'coleccion' ? window.FortunaVistas.coleccion(r) : r.v === 'precons' ? viewPrecons(r) : r.v === 'tier' ? viewTier(r.id) : viewGen();
  return view.then(function (res) {
    clearTimeout(skel);
    if (seq !== renderSeq) return;   // ya se pidió otra pantalla: esta llega tarde
    main.textContent = ''; main.appendChild(res.el); main.setAttribute('aria-busy', 'false');
    chrome(r); document.title = res.title + ' · Fortuna';
    if (opts.keep) {
      window.scrollTo(0, scrollY);
      var back = key ? document.querySelector('[data-key="' + key.replace(/"/g, '') + '"]') : null;
      if (back) back.focus({ preventScroll: true });
    } else {
      window.scrollTo(0, 0);
      var hd = main.querySelector('h1'); if (hd) { hd.setAttribute('tabindex', '-1'); hd.focus({ preventScroll: true }); }
    }
    if (res.after) res.after();
  });
}
var renderSeq = 0, TITULOS = { mazos: 'Mis mazos', posibles: 'Posibles mazos', coleccion: 'Colección', precons: 'Precons', generar: 'Generar', inventario: 'Inventario', tier: 'Tier' };
function again() { return render({ keep: true }); }
window.addEventListener('hashchange', function () {   // cambiar de pantalla cierra el toast de otra ruta y el diálogo abierto
  var t = document.getElementById('toast'), d = document.getElementById('dlg'); if (t.dataset.ruta !== location.hash) t.hidden = true; if (d.open) d.close(); render();
});

/* ---------- cabecera / navegación ---------- */
var chromeBuilt = false;
function navMas(abrir) {   // menú «Más» de la barra inferior: se cierra con Esc, tocando fuera o al navegar (chrome() lo rehace)
  var p = document.getElementById('nav-mas'), t = document.querySelector('[data-key=nav-mas]'); if (!p || !t) return;
  p.classList.toggle('open', abrir); t.setAttribute('aria-expanded', String(abrir));
}
document.addEventListener('click', function (ev) { if (!ev.target.closest('.navmas')) navMas(false); });
document.addEventListener('keydown', function (ev) {   // «/» abre el buscador de cartas si no se está escribiendo ni hay un diálogo abierto
  var a = ev.target, escribe = a && (/^(INPUT|SELECT|TEXTAREA)$/.test(a.tagName) || a.isContentEditable);
  if (ev.key === '/' && !ev.ctrlKey && !ev.metaKey && !ev.altKey && !escribe && !document.getElementById('dlg').open && chromeBuilt) { ev.preventDefault(); window.FortunaVistas.buscar(); }
});
document.addEventListener('keydown', function (ev) {
  var p = document.getElementById('nav-mas');
  if (ev.key === 'Escape' && p && p.classList.contains('open')) { navMas(false); document.querySelector('[data-key=nav-mas]').focus(); }
});
function chrome(r) {
  var top = document.getElementById('top');
  var J = juegoAct(), links = [['mazos', 'Mis mazos', 'deck'], ['posibles', 'Posibles mazos', 'grid'], ['coleccion', 'Colección', 'box'], ['precons', 'Precons', 'pack'], ['generar', 'Generar', 'spark']]
    .filter(function (l) { return vistaDe(J, l[0]); });
  if (!chromeBuilt) {
    chromeBuilt = true;
    top.appendChild(h('a', { class: 'brand', id: 'brand', href: '#/' + S.juego + '/' }, h('img', { class: 'brand-mark', src: '/static/favicon.svg', alt: '', width: '32', height: '32' }), h('span', { class: 'brand-name' }, 'Fortuna')));
    if (D.juegos.length > 1) top.appendChild(h('div', { class: 'tcg', id: 'tcg' }));
    top.appendChild(h('button', { type: 'button', class: 'bq-b', 'data-key': 'buscar', 'aria-keyshortcuts': '/', 'aria-label': 'Buscar cartas (atajo: /)',
      onclick: function () { window.FortunaVistas.buscar(); } }, ic('search'), h('span', { class: 'bq-bt' }, 'Buscar cartas'), h('kbd', { class: 'bq-k', 'aria-hidden': 'true' }, '/')));
    top.appendChild(h('nav', { class: 'nav', 'aria-label': 'Principal', id: 'nav' }));
    top.appendChild(h('a', { class: 'sync-chip', id: 'chip', href: '#/mtg/inventario', 'data-key': 'chip' }));
  }
  var brand = document.getElementById('brand'); brand.href = '#/' + S.juego + '/'; brand.setAttribute('aria-label', 'Fortuna, ir al inicio de ' + J.nombre);
  var tcg = document.getElementById('tcg');
  if (tcg) {   // selector de TCG: botones segmentados; en móvil, un <select> (lo decide el CSS)
    tcg.textContent = '';
    tcg.appendChild(h('div', { class: 'seg tcg-seg', role: 'group', 'aria-label': 'Juego' }, D.juegos.map(function (x) {
      return h('a', { class: 'segb', href: '#/' + x.clave + '/', 'aria-current': x.clave === S.juego ? 'true' : null, 'data-key': 'tcg-' + x.clave }, x.nombre);
    })));
    tcg.appendChild(h('label', { class: 'tcg-sel' }, h('span', { class: 'sr' }, 'Juego'), h('select', { 'data-key': 'tcg-sel', onchange: function (ev) { location.hash = '#/' + ev.target.value + '/'; } },
      D.juegos.map(function (x) { return h('option', { value: x.clave, selected: x.clave === S.juego }, x.nombre); }))));
  }
  var nav = document.getElementById('nav'); nav.textContent = '';
  var enlace = function (l) { return h('a', { href: '#/' + S.juego + '/' + l[0], 'aria-current': r.v === l[0] || (l[0] === 'coleccion' && r.v === 'inventario') ? 'page' : null, 'data-key': 'nav-' + l[0] }, ic(l[2]), h('span', null, l[1])); };
  links.filter(function (l) { return l[0] !== 'precons'; }).forEach(function (l) { nav.appendChild(enlace(l)); });
  // en móvil, Precons y el tema van tras «Más» (4 destinos + Más); en escritorio el CSS lo enseña todo en la barra lateral
  var T = window.FortunaTema, panel = h('div', { id: 'nav-mas', class: 'navmas-p' }, links.filter(function (l) { return l[0] === 'precons'; }).map(enlace),
    h('button', { type: 'button', class: 'tema-b rep-b', 'data-key': 'reportar', 'aria-label': 'Reportar un fallo', title: 'Reportar un fallo', onclick: function () { navMas(false); abrirReporte(); } },
      ic('bug'), h('span', { class: 'tema-t' }, 'Reportar un fallo')),
    T ? temaBtn(T) : null);
  var tog = h('button', { type: 'button', class: 'navmas-t' + (r.v === 'precons' ? ' act' : ''), 'aria-expanded': 'false', 'aria-controls': 'nav-mas', 'data-key': 'nav-mas',
    onclick: function () { navMas(!panel.classList.contains('open')); } }, ic('more'), h('span', null, 'Más'));
  nav.appendChild(h('div', { class: 'navmas' }, tog, panel));
  var e = D.estado, chip = document.getElementById('chip'), mtg = S.juego === 'mtg'; chip.textContent = '';
  var n = e ? (e.copias_juego ? e.copias_juego[S.juego] || 0 : e.copias) : 0;
  var down = mtg && e && e.fallo_actual, ok = mtg && e && e.sincronizacion, propia = n && (!ok || e.fuente === 'propia');
  chip.className = 'sync-chip ' + (S.busy ? 'busy' : down || !(ok || propia) ? 'down' : 'ok');
  chip.href = propia || !mtg ? '#/' + S.juego + '/coleccion' : '#/mtg/inventario';
  chip.appendChild(ic(S.busy ? 'sync' : down || !(ok || propia) ? 'warn' : 'check'));
  var fuente = ok && ok.fuente === 'csv' ? 'CSV' : 'GatheRs';
  chip.appendChild(h('span', { class: 'sc-t' }, h('b', null, S.busy && mtg ? 'Sincronizando…' : down ? fuente + ' no responde' : propia ? 'Colección' : !ok ? (mtg ? 'Sin inventario' : 'Sin cartas') : fuente),
    h('small', null, S.busy && mtg ? 'leyendo colecciones' : propia ? plural(n, 'copia', 'copias') : ok ? (down ? 'datos de ' : '') + fecha(ok.fin) : mtg ? 'añade cartas o importa un CSV' : 'añade cartas en Colección')));
}

/* =====================================================================
   VISTA 1 · MAZOS
   ===================================================================== */
function loadList() {
  return Promise.all([api('/api/mazos?juego=' + S.juego), api('/api/estado')]).then(function (rs) {
    if (rs[0].ok) D.list = rs[0].data;
    if (rs[1].ok) D.estado = rs[1].data;
    return rs;
  });
}
function temaDe(d) { return d.o === 'manual' && d.th === 'Plan de mazo' && planEtq(d) !== 'Plan de mazo' ? '' : d.th || ''; }
/* lo que es un plan: «Plan de mazo» o «Copia de precon» mientras no está construido; construido, nada */
function planEtq(d) { return d.o !== 'manual' || d.built ? null : d.copia && d.copia.precon ? 'Copia de precon' : 'Plan de mazo'; }
/* un mazo renombrado (vistas: registro.nombre_origen) dice de dónde sale */
function origenDe(d) { return d.origen_t ? (d.o === 'precon' ? 'Precon: ' : 'Nombre original: ') + d.origen_t : ''; }
function esMio(d) { return d.estado === 'construido' || d.estado === 'inconsistente'; }
function estVista() { return EST_ORDER.filter(function (e) { return (e === 'construido' || e === 'inconsistente') === (S.vista !== 'posibles'); }); }
function saved() { return D.list.mazos.filter(function (d) { return d.guardado && esMio(d) === (S.vista !== 'posibles'); }); }
/* ---------- categorías: en Magic, el formato de verdad (d.fmt); en Riftbound, de dónde sale el mazo ---------- */
var CAT_RB = [['precon', 'Precons', 'pack', 'Los que vienen de un precon'], ['manual', 'Planes', 'edit', 'Montados a mano con «Nuevo mazo»'],
  ['generado', 'Generados', 'spark', 'Propuestas de Generar que guardaste'], ['otro', 'Otros', 'f-otro', '']];
var MANDO = ['com', 'bra', 'oat'];
function sinTildes(t) { return String(t || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase(); }
function cats(j) {   // [[clave, nombre, icono, nota]] en el orden de la rejilla
  j = j || S.juego;
  if (j !== 'mtg') return CAT_RB;
  var F = (juegoDe('mtg') || {}).formatos || Object.assign({}, FMT, { otro: 'Otro' }), R = (juegoDe('mtg') || {}).reglas || {};
  return Object.keys(F).map(function (k) { var x = R[k]; return [k, k === 'otro' ? 'Otro formato' : F[k], IC['f-' + k] ? 'f-' + k : 'deck', x ? (x[1] ? x[0] : x[0] + '+') + ' cartas · ' + (x[2] === 1 ? 'singleton' : 'hasta ' + x[2] + ' copias') : 'Sin reglas de formato']; });
}
function catDe(d, j) {
  if ((j || S.juego) === 'mtg') { var k = d.fmt || d.f; return cats('mtg').some(function (c) { return c[0] === k; }) ? k : 'otro'; }
  return ['precon', 'manual', 'generado'].indexOf(d.o) >= 0 ? d.o : 'otro';
}
function catNombre(k) { if (k === 'todos') return 'Todos'; var c = cats().filter(function (x) { return x[0] === k; })[0]; return c ? c[1] : k; }
function slugDe(k, j) { if (k === 'todos') return 'todos'; var c = cats(j).filter(function (x) { return x[0] === k; })[0]; return c ? sinTildes(c[1]).split(' ')[0] : k; }
function catSlug(slug) { if (slug === 'todos') return 'todos'; var c = cats().filter(function (x) { return slugDe(x[0]) === slug; })[0]; return c ? c[0] : null; }
function enCat(d, k) { return k === 'todos' || catDe(d) === k || porLegal(d, k); }
function ultimaCat(v, k) {   // la última categoría visitada de cada vista: atajo en la rejilla
  var clave = 'fortuna.cat.' + S.juego + '.' + v;
  try { if (k === undefined) return window.localStorage.getItem(clave); window.localStorage.setItem(clave, k); } catch (e) { return null; }
  return null;
}
function volverA(d) {   // la lista de la categoría del mazo, en la vista donde sale
  var v = esMio(d) ? 'mazos' : 'posibles', k = catDe(d);
  return h('a', { class: 'back', href: aMazos(v, slugDe(k)), 'data-key': 'back' }, ic('back'), catNombre(k));
}
function listDecks() {
  var f = S.filt, q = sinTildes(f.q);
  var out = saved().filter(function (d) {
    if (!enCat(d, S.cat)) return false;
    if (q && sinTildes(d.t + ' ' + (d.cmd || '') + ' ' + (d.th || '')).indexOf(q) < 0) return false;
    if (f.est !== 'todos' && d.estado !== f.est) return false;
    var tiers = Object.keys(f.tier); if (tiers.length && tiers.indexOf(tierOf(d.q)) < 0) return false;
    if (f.fav && !d.fav) return false;
    return true;
  });
  return out.sort(function (a, b) {
    if (f.sort === 'indice') return (b.q || 0) - (a.q || 0);
    if (f.sort === 'nombre') return a.t.localeCompare(b.t, 'es');
    return ORD[a.estado] - ORD[b.estado] || (b.q || 0) - (a.q || 0);
  });
}
/* con el filtro de formato puesto, un mazo de otro formato sale si todas sus cartas son legales en él (vistas._legal_en) */
function porLegal(d, k) { k = k || S.cat; return S.juego === 'mtg' && !!k && k !== 'todos' && catDe(d) !== k && (d.legal || []).indexOf(k) >= 0; }
function refreshList() { saveFilt(); again(); }
function cuentaCat() {   // estados de los mazos de esta categoría (los contadores y el filtro de estado)
  var c = {}; saved().filter(function (d) { return enCat(d, S.cat); }).forEach(function (d) { c[d.estado] = (c[d.estado] || 0) + 1; }); return c;
}
function filterBar() {
  var f = S.filt, cnt = cuentaCat();
  var wrap = h('div', { class: 'filters', role: 'group', 'aria-label': 'Filtros de mazos', id: 'filters' });
  if (S.juego === 'mtg') wrap.appendChild(h('div', { class: 'fgroup' }, h('span', { class: 'flab', id: 'fl-Tier' }, 'Nivel'),
    h('div', { class: 'seg', role: 'group', 'aria-labelledby': 'fl-Tier' }, ['S', 'A', 'B', 'C'].map(function (t) {
      return h('button', { type: 'button', class: 'segb', 'aria-pressed': String(!!f.tier[t]), 'data-key': 'f-tier' + t, onclick: function () { if (f.tier[t]) delete f.tier[t]; else f.tier[t] = 1; refreshList(); } }, t);
    }))));
  wrap.appendChild(h('div', { class: 'fgroup' }, h('span', { class: 'flab', id: 'fl-Fav' }, 'Favoritos'),
    h('div', { class: 'seg', role: 'group', 'aria-labelledby': 'fl-Fav' }, h('button', { type: 'button', class: 'segb', 'aria-pressed': String(f.fav), 'data-key': 'f-fav', onclick: function () { f.fav = !f.fav; refreshList(); } }, ic('star'), 'Solo favoritos'))));
  var estOpts = [['todos', 'Todos', null]].concat(estVista().map(function (e) { return [e, EST[e].l, cnt[e] || 0]; }));
  wrap.appendChild(h('div', { class: 'fgroup fest' }, h('span', { class: 'flab', id: 'fl-Estado' }, 'Estado'),
    h('div', { class: 'seg wrapseg', role: 'group', 'aria-labelledby': 'fl-Estado' }, estOpts.map(function (o) {
      return h('button', { type: 'button', class: 'segb st-' + o[0], 'aria-pressed': String(f.est === o[0]), 'data-key': 'f-est' + o[0], onclick: function () { f.est = o[0]; refreshList(); } },
        o[0] !== 'todos' ? ic(EST[o[0]].ic) : null, o[1], o[2] != null ? h('span', { class: 'cnt' }, o[2]) : null);
    }))));
  return wrap;
}
function anyFilter() { var f = S.filt; return !!f.q || f.est !== 'todos' || Object.keys(f.tier).length || f.fav; }
function resetFilters() { var f = S.filt; f.q = ''; f.est = 'todos'; f.tier = {}; f.fav = false; refreshList(); }
function summaryTiles() {
  var cnt = cuentaCat(), f = S.filt;
  return h('div', { class: 'tiles', role: 'group', 'aria-label': 'Resumen por estado: pulsa para filtrar' }, estVista().map(function (e) {
    return h('button', { type: 'button', class: 'tile st-' + e, 'aria-pressed': String(f.est === e), 'data-key': 'tile-' + e, onclick: function () { f.est = f.est === e ? 'todos' : e; refreshList(); } },
      h('span', { class: 'tile-n' }, cnt[e] || 0), h('span', { class: 'tile-l' }, ic(EST[e].ic), EST[e].l));
  }));
}
function fmtName(f, fmt) { return f === 'mod' ? 'Modern' : f === 'com' ? 'Commander' : f === 'std' && S.juego === 'riftbound' ? 'Riftbound' : fmt && FMT[fmt] ? FMT[fmt] : 'Otro formato'; }
/* poder y bracket sugerido en la fila (vistas.lista, fortuna/poder.py): la misma estimación que el panel de la ficha */
function poderFila(p) {
  if (!p || p.bracket == null) return null;
  var sin = !p.con_combos;
  return h('span', { class: 'tier', 'data-key': 'poder-fila' }, h('span', { 'aria-hidden': 'true' }, p.poder + '/100 · ' + p.etiqueta + ' · Bracket ' + p.bracket + ' est.'),
    sin ? h('span', { class: 'ast', 'aria-hidden': 'true', title: 'Sin datos de combos: el bracket puede ser mayor. Descárgalos en Inventario > Datos de las cartas.' }, '*') : null,
    h('span', { class: 'sr' }, 'Poder ' + p.poder + ' de 100, ' + p.etiqueta + ', bracket sugerido ' + p.bracket + ', estimación' + (sin ? ', sin datos de combos' : '')));
}
/* tier estimado (fortuna/meta.py) de los mazos de 60 cartas: «T3 · 41/100» (tier · poder) */
function tierFila(t) {
  if (!t) return null;
  return h('span', { class: 'tier', 'data-key': 'tier-fila' }, h('span', { 'aria-hidden': 'true' }, 'T' + t.tier + ' · ' + t.poder + '/100'),
    t.con_meta ? null : h('span', { class: 'ast', 'aria-hidden': 'true', title: 'Sin datos del meta: solo Tiers 4 a 6. Descárgalos en Inventario > Datos de las cartas.' }, '*'),
    h('span', { class: 'sr' }, 'Tier ' + t.tier + ' estimado, poder ' + t.poder + ' de 100' + (t.con_meta ? '' : ', sin datos del meta')));
}
function deckRow(d) {
  var e = d.estado, n = d.nfalta;
  var detail = e === 'casi' || e === 'bloqueado' ? 'Faltan ' + plural(n, 'carta distinta', 'cartas distintas') :
    e === 'inconsistente' ? 'Faltan copias en ' + plural(n, 'carta', 'cartas') : !d.total ? 'Plan vacío' : e === 'construible' ? 'Todas las cartas libres' : 'Usa ' + plural(d.total, 'carta tuya', 'cartas tuyas');
  var pct = d.total ? Math.round(100 * d.ok / d.total) : 0;
  var titulo = h('span', { class: 'rtop' }, S.juego === 'riftbound' ? null : pips(d.c), h('span', { class: 'rt', translate: 'no' }, d.t)),
    sub = h('span', { class: 'rs' }, [fmtName(d.f, d.fmt), porLegal(d) ? 'Legal en ' + catNombre(S.cat) : '', origenDe(d), temaDe(d), d.f === 'com' && d.cr != null ? d.cr + ' criaturas' : ''].filter(Boolean).join(' · '));
  var link = h('a', { class: 'pick' + (d.img ? ' withimg' : ''), href: aMazos('mazos', d.id), 'data-key': 'deck-' + d.id },
    d.img ? h('span', { class: 'rhead' }, h('span', { class: 'rimg' }, miniRb(d.img)), h('span', { class: 'rtxt' }, titulo, sub)) : [titulo, sub],
    h('span', { class: 'rflags' }, poderFila(d.poder), tierFila(d.tier), d.auto ? h('span', { class: 'tier' }, 'Guía automática') : null, planEtq(d) ? h('span', { class: 'tier' }, planEtq(d)) : null),
    badge(e), h('span', { class: 'rdet' }, detail),
    h('span', { class: 'rbar', role: 'img', 'aria-label': pct + ' % de las cartas disponibles' }, bar(pct)),
    h('span', { class: 'rpct' }, d.ok + '/' + d.total),
    d.q == null ? null : h('span', { class: 'rq2' }, h('b', null, (d.qe ? '≈' : '') + d.q), h('small', null, 'índice')));
  var fav = h('button', { class: 'star', type: 'button', 'aria-pressed': String(d.fav), 'aria-label': 'Favorito: ' + d.t, 'data-key': 'star-' + d.id,
    onclick: function () { post('/api/mazos/' + encodeURIComponent(d.id) + '/favorito', { valor: !d.fav }).then(again); } }, ic('star'));
  var tl = d.tier ? h('a', { class: 'tier-lnk', href: '#/mtg/tier/' + encodeURIComponent(d.id), 'data-key': 'tier-lnk-' + d.id, title: 'Ver la página del tier', 'aria-label': 'Página del tier de ' + d.t }, 'Tier') : null;
  return h('li', { class: 'item st-' + e }, h('div', { class: 'row' }, link, tl ? h('div', { class: 'rside' }, fav, tl) : fav));
}
/* rejilla de categorías (Mis mazos y Posibles empiezan aquí): una tarjeta por formato (Magic) u origen (Riftbound) con mazos */
function catCard(c, todos) {
  var k = c[0], ds = todos.filter(function (d) { return catDe(d) === k; });
  var extra = todos.filter(function (d) { return porLegal(d, k); }).length;
  var built = D.list.mazos.filter(function (d) { return d.guardado && d.built && catDe(d) === k; }).length;
  var est = {}; ds.forEach(function (d) { est[d.estado] = (est[d.estado] || 0) + 1; });
  var ests = estVista().filter(function (e) { return est[e]; }), txt = ests.map(function (e) { return est[e] + ' ' + EST[e].l.toLowerCase() + (est[e] > 1 && e !== 'casi' ? 's' : ''); }).join(' · ');
  var cuenta = plural(ds.length, 'mazo', 'mazos') + (extra ? ' · +' + extra + ' jugables' : '');
  return h('li', null, h('a', { class: 'catcard', href: aMazos(S.vista, slugDe(k)), 'data-key': 'cat-' + slugDe(k),
      'aria-label': [catNombre(k) + ': ' + cuenta, txt].filter(Boolean).join('. ') },   // el resto de la tarjeta es visual
    h('span', { class: 'cat-hud', 'aria-hidden': 'true' }, h('i', { class: 'cat-scan' }), ic(c[2], 'cat-logo')),
    h('span', { class: 'cat-txt' },
      h('span', { class: 'cat-n' }, catNombre(k)),
      h('span', { class: 'cat-c' }, h('b', null, ds.length), ' ' + (ds.length === 1 ? 'mazo' : 'mazos') + (extra ? ' · +' + extra + ' jugables' : '')),
      S.vista === 'posibles' ? h('span', { class: 'cat-s' }, plural(built, 'construido', 'construidos') + ' en Mis mazos') : null,   // en Mis mazos ya lo dice el estado
      ds.length ? h('span', { class: 'cat-bar' }, ests.map(function (e) { return h('i', { class: 'st-' + e, style: { flexGrow: est[e] } }); })) : null,
      txt ? h('span', { class: 'cat-e' }, txt) : null)));
}
function buscaMazos() {   // salta la jerarquía: busca por nombre en todas las categorías
  var inp = h('input', { class: 'inp', type: 'search', id: 'mz-q', name: 'q', value: S.filt.q, 'data-key': 'mz-q', autocomplete: 'off', placeholder: S.cat ? 'Buscar en ' + catNombre(S.cat) : 'Buscar un mazo por nombre, comandante o tema' });
  var go = S.cat ? 'Buscar' : 'Buscar en todos';
  return h('form', { class: 'searchrow', role: 'search', 'aria-label': 'Buscar mazos', onsubmit: function (ev) {
    ev.preventDefault(); var q = inp.value.trim();
    if (S.cat) { S.filt.q = q; refreshList(); } else location.hash = aMazos(S.vista, 'todos') + (q ? '?q=' + encodeURIComponent(q) : '');
  } }, ic('search', 'sicon'), h('label', { for: 'mz-q', class: 'sr' }, 'Buscar mazos'), inp, h('button', { class: 'btn mz-go', type: 'submit', 'data-key': 'mz-go', 'aria-label': go }, ic('search'), h('span', { class: 'mz-gt' }, go)), S.cat && S.filt.q ? btn('Borrar', { cls: 'link', key: 'mz-qx', on: function () { S.filt.q = ''; refreshList(); } }) : null);
}
function viewMazos(r) {
  if (r.id && !S.cat) return viewFicha(r.id);
  return loadList().then(function (rs) {
    var pos = S.vista === 'posibles', titulo = pos ? 'Posibles mazos' : 'Mis mazos', cat = S.cat, mtg = S.juego === 'mtg';
    var wrapEl = h('div', { class: 'page page-mazos' + (cat ? '' : ' page-cats') });
    if (!rs[0].ok) { wrapEl.appendChild(h('h1', null, titulo)); wrapEl.appendChild(fail(rs[0])); return { el: wrapEl, title: 'Mazos' }; }
    var e = D.estado;
    var nuevo = conConstructor() ? btn('Nuevo mazo', { cls: 'primary', icon: 'plus', key: 'nuevo-mazo', on: function () { openNuevo(); } }) : null;
    var nota = cat && cat !== 'todos' ? (cats().filter(function (c) { return c[0] === cat; })[0] || [])[3] : '';
    if (cat) {
      ultimaCat(S.vista, cat);
      wrapEl.appendChild(h('nav', { class: 'migas', 'aria-label': 'Migas de pan' },
        h('a', { class: 'migas-v', href: aMazos(S.vista), 'aria-label': 'Volver a ' + titulo, 'data-key': 'volver-cats' }, ic('back')),
        h('ol', null, h('li', null, h('a', { href: aMazos(S.vista), 'data-key': 'miga-raiz' }, titulo)), h('li', null, h('span', { 'aria-current': 'page' }, catNombre(cat))))));
    }
    wrapEl.appendChild(h('div', { class: 'pagehead' }, h('h1', null, cat ? catNombre(cat) : titulo),
      h('p', { class: 'lede' }, cat === 'todos' ? 'Todos tus ' + titulo.toLowerCase() + ', de cualquier ' + (mtg ? 'formato' : 'origen') + '.' : cat ? [nota, pos ? 'Lo que aún no tienes montado.' : 'Lo que tienes construido.'].filter(Boolean).join(' · ')
        : pos ? 'Qué puedes montar hoy con las copias libres, y qué te lo impide. Elige ' + (mtg ? 'un formato' : 'una categoría') + '.' : 'Los mazos que tienes construidos ahora mismo, por ' + (mtg ? 'formato' : 'origen') + '.'),
      nuevo ? h('div', { class: 'acts' }, nuevo, h('span', { class: 'small' }, 'Monta un plan de mazo aunque no tengas las cartas.')) : null));
    if (!e.sincronizacion && !e.copias) wrapEl.appendChild(banner('warn', 'Todavía no hay inventario', 'Sin copias, ningún mazo se puede montar. Añade tus cartas o importa un CSV en Colección.', [btn('Ir a Colección', { href: '#/' + S.juego + '/coleccion', cls: 'primary' })]));
    else if (e.fallo_actual) wrapEl.appendChild(banner('warn', 'La última sincronización falló', 'Los estados se calculan con la última copia buena (' + fecha(e.sincronizacion.fin) + ').', [btn('Ver inventario', { href: '#/mtg/inventario' })]));
    if (D.list.borrados_semilla && !cat) wrapEl.appendChild(banner('info', plural(D.list.borrados_semilla, 'mazo importado borrado', 'mazos importados borrados'), 'Vienen de la semilla de demostración. Al recuperarlos vuelven limpios: sin favorito ni casillas tachadas.',
      [btn('Recuperar ' + plural(D.list.borrados_semilla, 'mazo importado borrado', 'mazos importados borrados'), { icon: 'plus', key: 'restore', on: function () {
        post('/api/mazos/restaurar-semilla', { confirmar: true }).then(function (r) { toast(r.ok ? 'Recuperados ' + r.data.vueltos + '.' : errText(r)); again(); });
      } })]));
    if (!cat) return rejilla(wrapEl, titulo);
    var rows = listDecks(), total = saved().filter(function (d) { return enCat(d, cat); }).length;
    if (total) { wrapEl.appendChild(buscaMazos()); wrapEl.appendChild(summaryTiles()); wrapEl.appendChild(filterBar()); }   // sin mazos aquí, nada que filtrar
    wrapEl.appendChild(h('div', { class: 'listmeta' }, h('span', { id: 'count', 'aria-live': 'polite' }, rows.length + ' de ' + total + ' mazos'),
      anyFilter() ? h('span', { id: 'resetline' }, btn('Quitar filtros', { cls: 'link', on: resetFilters, key: 'reset2' })) : null,
      h('label', { class: 'sortsel' }, 'Ordenar por ', h('select', { 'data-key': 'sort', onchange: function (ev) { S.filt.sort = ev.target.value; refreshList(); } },
        [['estado', 'Estado'], ['indice', 'Índice'], ['nombre', 'Nombre']].map(function (o) { return h('option', { value: o[0], selected: S.filt.sort === o[0] }, o[1]); }))),
      mtg && total ? h('span', { class: 'honest' }, ic('info'), 'Índice y nivel son heurísticos: comparan estos mazos entre sí, no miden su fuerza.') : null));
    if (total) wrapEl.appendChild(h('div', { class: 'listhead', 'aria-hidden': 'true' }, h('span', null, 'Mazo'), h('span', null, 'Estado'), h('span', null, 'Disponibles'), h('span', null, 'Índice')));
    var enFmt = mtg && cat !== 'todos' && cat !== 'otro';
    wrapEl.appendChild(rows.length ? h('ul', { class: 'list', 'aria-label': 'Mazos' }, rows.map(deckRow))
      : anyFilter() ? empty('Ningún mazo cumple estos filtros', 'Prueba con otro estado o quita algún filtro. Hay ' + total + ' mazos en ' + catNombre(cat) + '.', [btn('Quitar filtros', { cls: 'primary', on: resetFilters, key: 'reset' })], 'search')
        : empty('No hay ' + titulo.toLowerCase() + (cat === 'todos' ? '' : ' en ' + catNombre(cat)), enFmt ? 'Monta un plan de ' + catNombre(cat) + ' con «Nuevo mazo»: no hace falta tener las cartas.' : 'Vuelve a la rejilla para ver las demás categorías.',
          [enFmt && nuevo ? btn('Nuevo mazo de ' + catNombre(cat), { cls: 'primary', icon: 'plus', key: 'nuevo-cat', on: function () { openNuevo(); } }) : null, btn('Ver todas las categorías', { href: aMazos(S.vista), icon: 'back', key: 'vacia-volver' })], 'deck'));
    if (!mtg) return { el: wrapEl, title: catNombre(cat) + ' · ' + titulo };
    wrapEl.appendChild(h('details', { class: 'howto' }, h('summary', null, 'Cómo se calculan el índice, el nivel y el bracket'),
      h('ul', null,
        h('li', null, 'Índice: media ponderada de calidad de cartas (30 %), sinergia (30 %), curva (15 %), eliminación/robo/aceleración (17 %) y maná (8 %). Es una heurística; ningún mazo se ha jugado.'),
        h('li', null, 'Nivel: S desde 92, A desde 85, B desde 75 y C por debajo. Solo compara estos mazos entre sí.'),
        h('li', null, 'Bracket 2 (solo Commander): sin Game Changers, turnos extra ni destrucción masiva de tierras. Mientras no se haya ejecutado la verificación contra Scryfall se muestra «sin verificar».'),
        h('li', null, 'Legal en: un mazo de otro formato sale también en este si encaja en tamaño y todas sus cartas son legales aquí según Scryfall.'),
        h('li', null, 'Estados: construible si todas las cartas tienen copias libres; casi si faltan hasta 3 cartas distintas; bloqueado si faltan más; inconsistente si un mazo construido ya no tiene todas sus copias.'))));
    return { el: wrapEl, title: catNombre(cat) + ' · ' + titulo };
  });
}
function rejilla(wrapEl, titulo) {
  var todos = saved(), mtg = S.juego === 'mtg';
  if (todos.length) wrapEl.appendChild(buscaMazos());
  var ult = ultimaCat(S.vista), atajo = ult && ult !== 'todos' && cats().some(function (c) { return c[0] === ult; })
    ? btn('Seguir en ' + catNombre(ult), { href: aMazos(S.vista, slugDe(ult)), icon: 'move', key: 'atajo-cat', cls: 'quiet atajo' }) : null;
  if (!todos.length) {
    wrapEl.appendChild(empty('No hay ' + titulo.toLowerCase(), S.vista === 'posibles' ? (mtg ? 'Monta un plan con «Nuevo mazo», genera propuestas en Generar o crea uno desde un precon.' : 'Guarda uno desde la ficha de un precon («Guardar como posible mazo») o monta un plan con «Nuevo mazo».')
      : 'Cuando marques un mazo como construido, sale aquí. Mira en Posibles mazos qué puedes montar.', [btn(S.vista === 'posibles' ? 'Ir a Precons' : 'Ver Posibles mazos', { href: S.vista === 'posibles' ? '#/' + S.juego + '/precons' : aMazos('posibles'), cls: 'primary' })], 'deck'));
    return { el: wrapEl, title: titulo };
  }
  var llenas = cats().filter(function (c) { return todos.some(function (d) { return catDe(d) === c[0]; }); });
  wrapEl.appendChild(h('div', { class: 'cathead' }, h('h2', { class: 'sec', id: 'cats-t' }, mtg ? 'Formatos' : 'Categorías', h('small', null, plural(todos.length, 'mazo', 'mazos') + ' en ' + plural(llenas.length, mtg ? 'formato' : 'categoría', mtg ? 'formatos' : 'categorías'))), atajo));
  wrapEl.appendChild(h('ul', { class: 'catgrid', 'aria-labelledby': 'cats-t' }, llenas.map(function (c) { return catCard(c, todos); })));
  var lk = llenas.map(function (c) { return c[0]; }), vacias = mtg ? cats().filter(function (c) { return lk.indexOf(c[0]) < 0; }) : [];
  if (vacias.length) wrapEl.appendChild(h('details', { class: 'catvacias' }, h('summary', { 'data-key': 'cat-vacias' }, plural(vacias.length, 'formato sin mazos aquí', 'formatos sin mazos aquí')),
    h('ul', { class: 'chips' }, vacias.map(function (c) {
      var n = todos.filter(function (d) { return porLegal(d, c[0]); }).length;
      return h('li', null, h('a', { class: 'chip', href: aMazos(S.vista, slugDe(c[0])), 'data-key': 'cat-' + slugDe(c[0]) }, c[1] + (n ? ' · ' + n + ' jugables' : '')));
    }))));
  wrapEl.appendChild(h('p', { class: 'cat-todos' }, h('a', { href: aMazos(S.vista, 'todos'), 'data-key': 'cat-todos' }, ic('list'), 'Ver todos los ' + (S.vista === 'posibles' ? 'posibles mazos' : 'mazos') + ' (' + todos.length + ')')));
  return { el: wrapEl, title: titulo };
}

/* ---------- FICHA ---------- */
function usersText(enUso, cur, tit) {
  return (enUso || []).map(function (u) { return (u[0] === cur ? 'este mazo' : tit[u[0]] || u[0]) + ' (' + u[1] + ')'; });
}
function explain(d) {
  var n = d.nfalta;
  switch (d.estado) {
    case 'construible': return 'Tienes todas sus cartas libres. Puedes montarlo ahora.';
    case 'casi': return 'Te ' + (n === 1 ? 'falta 1 carta distinta' : 'faltan ' + n + ' cartas distintas') + ' para poder montarlo: están en uso en otros mazos o no las tienes.';
    case 'bloqueado': return 'Te faltan ' + n + ' cartas distintas. Mientras los mazos construidos las tengan, no se puede montar.';
    case 'inconsistente': return 'Está construido, pero ' + plural(n, 'carta tiene', 'cartas tienen') + ' más uso que copias en el inventario. No se ha borrado nada: desmarca el mazo que prefieras o recupera las copias en GatheRs.';
    default: return 'Lo marcaste como montado. Sus cartas están descontadas del inventario libre.';
  }
}
function faltaList(d) {
  if (!d.falta.length) return null;
  return h('section', { class: 'faltas', 'aria-labelledby': 'fl-' + d.id }, h('h2', { id: 'fl-' + d.id, class: 'sec' }, d.built ? 'Copias que ya no cubren el uso' : 'Qué te falta'),
    h('ul', null, d.falta.map(function (f) {
      var us = usersText(f.en_uso.filter(function (u) { return u[0] !== d.id; }), d.id, d.titulos);
      return h('li', null, h('b', { translate: 'no' }, f.nombre), h('span', { class: 'sub' }, 'necesito ' + f.necesito + ' · tengo ' + f.tengo + (us.length ? ' · en uso en: ' + us.join(', ') : '') + ' · libres ' + f.libres + (f.tengo === 0 ? ' · no aparece en tu inventario' : '')));
    })),
    d.falta_precio ? faltaPrecio(d) : null);
}
function faltaPrecio(d) {
  var p = d.falta_precio, money = function (c) { return new Intl.NumberFormat('es-ES', { style: 'currency', currency: p.moneda }).format(c / 100); };
  return h('div', { class: 'acts' },
    h('p', { class: 'small' }, 'Comprar lo que falta: ' + (p.total || !p.sin_precio ? '≈ ' + money(p.total) : 'sin precio') + (p.total && p.sin_precio ? ' + ' + plural(p.sin_precio, 'copia', 'copias') + ' sin precio' : '') + ' (impresión normal más barata, en ' + p.moneda + ').'),
    btn('Añadir lo que falta a deseados', { icon: 'heart', key: 'deseos-' + d.id, on: function (ev) {
      var b = ev.currentTarget; b.disabled = true;
      post('/api/mazos/' + encodeURIComponent(d.id) + '/deseos').then(function (r) {
        b.disabled = false; if (!r.ok) return toast(errText(r));
        toast(plural(r.data.copias, 'copia', 'copias') + ' de ' + plural(r.data.cartas, 'carta', 'cartas') + ' en deseados.', 'Ver deseados', function () { location.hash = '#/mtg/coleccion?tab=deseados'; });
      });
    } }));
}
function lineEl(d, q, name, cost, set, cmd, tach, onProg) {
  var basic = BAS.indexOf(name) >= 0, miss = null, on = !!tach[name];
  d.falta.forEach(function (f) { if (f.nombre === name) miss = f; });
  var sub;
  if (basic) sub = h('span', { class: 'sub' }, 'Tierra básica · libres sin límite');
  else {
    var li = d.lineas[name] || { tengo: 0, libres: 0, en_uso: [] }, parts = ['tengo ' + li.tengo];
    if (miss && !d.built) parts.unshift('necesito ' + q);
    sub = h('span', { class: 'sub' }, parts.join(' · '));
    var us = usersText(li.en_uso, d.id, d.titulos);
    if (us.length) sub.appendChild(document.createTextNode(' · en uso en: ' + us.join(', ')));
    sub.appendChild(document.createTextNode(' · libres ' + li.libres));
  }
  var cb = h('input', { type: 'checkbox', checked: on, 'aria-label': 'Tachar ' + name, 'data-key': 'chk-' + d.id + '|' + name,
    onchange: function (ev) {
      var v = ev.target.checked; if (v) tach[name] = 1; else delete tach[name];
      ev.target.closest('.ln').classList.toggle('done', v); onProg();
      post('/api/mazos/' + encodeURIComponent(d.id) + '/tachada', { nombre: name, valor: v }).then(function (r) { if (!r.ok) toast('No se pudo guardar la marca: ' + errText(r)); });
    } });
  var foto = basic ? null : fotoZoom(name, d.lineas[name], 'foto-' + d.id + '|' + name);
  var row = h('label', { class: 'ln' + (on ? ' done' : '') + (miss ? ' miss' : '') + (basic ? ' basic' : '') + (cmd ? ' cmdr' : '') + (foto ? ' conimg' : '') },
    cb, foto, h('span', { class: 'q' }, q),
    h('span', { class: 'nm' }, h('span', { class: 'n', translate: 'no' }, h('span', { lang: 'en' }, name), miss ? h('span', { class: 'tag t-bad' }, ic(d.built ? 'warn' : 'block'), d.built ? 'Copias insuficientes' : (miss.libres ? 'Faltan ' + (q - miss.libres) : 'Falta')) : null), sub),
    h('span', { class: 's', title: set ? (SETN[set] || set) : null }, set || ''), h('span', { class: 'c' }, cost));
  if (foto) foto.firstChild.addEventListener('error', function () { row.classList.remove('conimg'); });
  return row;
}
/* miniatura que abre la vista ampliada de Colección (coleccion.js); sin impresión o sin foto, null. Un botón dentro del <label> de la fila
   no activa la casilla: tachar sigue siendo la casilla y el nombre. Si la foto no carga, se quita. */
function fotoZoom(nombre, x, key) {
  if (!x || !x.img || !x.impresion_id) return null;
  var m = h('img', { src: x.img, alt: '', width: '488', height: '680', loading: 'lazy', decoding: 'async', referrerpolicy: 'no-referrer' });
  var b = h('button', { type: 'button', class: 'cimg lnimg', 'aria-label': 'Ver ' + nombre + ' en grande', 'data-key': key, onclick: function () { window.FortunaVistas.ampliar(x.impresion_id, key); } }, m);
  m.addEventListener('error', function () { b.remove(); });
  return b;
}
/* deckview (G3): el mazo como rejilla de cartas apiladas por copias, agrupada por tipo o zona; alterna con la lista (Rejilla/Lista, recordado
   en este navegador). Cada carta con foto e impresión abre la vista ampliada. */
function dvVista() {
  if (!S.dv) { try { S.dv = window.localStorage.getItem('fortuna.mazo.vista') === 'lista' ? 'lista' : 'rejilla'; } catch (e) { S.dv = 'rejilla'; } }
  return S.dv;
}
function dvSeg() {
  return h('div', { class: 'seg', role: 'group', 'aria-label': 'Cómo se ven las cartas' }, [['rejilla', 'Rejilla', 'grid'], ['lista', 'Lista', 'list']].map(function (o) {
    return h('button', { type: 'button', class: 'segb', 'aria-pressed': String(dvVista() === o[0]), 'data-key': 'dv-' + o[0], onclick: function () {
      S.dv = o[0]; try { window.localStorage.setItem('fortuna.mazo.vista', o[0]); } catch (e) { /* modo privado: solo esta sesión */ } again(); } }, ic(o[2]), o[1]);
  }));
}
function dvBarra(curvaEl) { return h('div', { class: 'dvbar' }, dvSeg(), curvaEl); }
function dvGrid(items) {   // items: {n, nombre, img, impresion_id, key, falta (texto), malo (falta en rojo), hecho (tachada), lang, extra (controles bajo la carta)}
  return h('ul', { class: 'dvgrid' }, items.map(function (x) {
    var m = x.img ? h('img', { src: x.img, alt: '', width: '488', height: '680', loading: 'lazy', decoding: 'async', referrerpolicy: 'no-referrer' }) : null;
    var txt = function () { return h('span', { class: 'cimg-txt', translate: 'no', lang: x.lang }, x.nombre); };
    var zoom = !!(m && x.impresion_id), pila = x.n > 2 ? ' c3' : x.n > 1 ? ' c2' : '';
    var cara = h(zoom ? 'button' : 'span', { type: zoom ? 'button' : null, class: 'cimg' + pila, 'data-key': zoom ? x.key : null, 'aria-label': zoom ? 'Ver ' + x.nombre + ' en grande' : null,
      onclick: zoom ? function () { window.FortunaVistas.ampliar(x.impresion_id, x.key); } : null }, m || txt(), x.n > 1 ? h('span', { class: 'inss', 'aria-hidden': 'true' }, h('span', { class: 'ins tot' }, '×' + x.n)) : null);
    if (m) m.addEventListener('error', function () { m.replaceWith(txt()); });
    return h('li', { class: 'dvc' + (x.falta ? ' miss' : '') + (x.hecho ? ' done' : '') }, cara, h('span', { class: 'sr' }, x.n + ' × ' + x.nombre + (x.hecho ? ', tachada' : '')),
      x.falta ? h('span', { class: 'tag ' + (x.malo ? 't-bad' : 't-mute') }, x.falta) : null, x.extra || null);
  }));
}
/* curve (G3): histograma SVG de maná o energía (0…7+) con su tabla para quien no ve el gráfico. vals: [[coste o null, copias]] */
function cmcDe(coste) {
  var c = String(coste || '').split(' // ')[0], t = c.match(/\{[^}]+\}/g) || (c.match(/\d+|[A-Z]/g) || []).map(function (x) { return '{' + x + '}'; });   // «{1}{U}{U}» o «1UU»
  if (!t.length) return null;
  return t.reduce(function (a, x) { var v = x.slice(1, -1); return a + (/^\d+$/.test(v) ? Number(v) : /^[XYZ]$/.test(v) ? 0 : 1); }, 0);
}
function curva(vals, que) {
  var b = [0, 0, 0, 0, 0, 0, 0, 0], tot = 0, suma = 0;
  vals.forEach(function (v) { if (v[0] == null) return; b[Math.min(7, v[0])] += v[1]; tot += v[1]; suma += v[0] * v[1]; });
  if (!tot) return null;
  var max = Math.max.apply(null, b), et = function (i) { return i === 7 ? '7+' : String(i); };
  var s = document.createElementNS(SVGNS, 'svg'), el = function (tag, at, txt) {
    var e = document.createElementNS(SVGNS, tag); Object.keys(at).forEach(function (k) { e.setAttribute(k, at[k]); }); if (txt != null) e.textContent = txt; s.appendChild(e); };
  s.setAttribute('viewBox', '0 0 224 92'); s.setAttribute('class', 'curvesvg'); s.setAttribute('aria-hidden', 'true');
  b.forEach(function (n, i) {
    var alto = n ? Math.max(2, Math.round(56 * n / max)) : 0, x = i * 28 + 4;
    el('rect', { x: x, y: 74 - alto, width: 20, height: alto, rx: 2, class: 'cb' });
    if (n) el('text', { x: x + 10, y: 70 - alto, 'text-anchor': 'middle', class: 'cn' }, String(n));
    el('text', { x: x + 10, y: 88, 'text-anchor': 'middle', class: 'cx' }, et(i));
  });
  return h('figure', { class: 'curve' }, h('figcaption', null, 'Curva de ' + que + ' · media ' + (suma / tot).toFixed(1).replace('.', ',')), s,
    h('details', { class: 'small' }, h('summary', null, 'Ver como tabla'), h('table', { class: 'tbl' }, h('caption', { class: 'sr' }, 'Cartas por coste de ' + que),
      h('thead', null, h('tr', null, h('th', { scope: 'col' }, 'Coste'), h('th', { scope: 'col' }, 'Cartas'))),
      h('tbody', null, b.map(function (n, i) { return h('tr', null, h('th', { scope: 'row' }, et(i)), h('td', { class: 'num' }, n)); })))));
}
/* «Poder y bracket» de un mazo de Magic (fortuna/poder.py): estimación, nunca «verificado» */
var SPELLBOOK = 'https://commanderspellbook.com';
function poderPanel(d) {
  var p = d.poder; if (!p) return null;
  var id = 'pw-' + d.id, com = d.f === 'com', s = [];
  s.push(h('h2', { id: id }, com ? 'Poder y bracket' : 'Poder estimado'));
  if (!d.total) { s.push(h('p', { class: 'small' }, 'Añade cartas para estimar su poder' + (com ? ' y su bracket.' : '.'))); return h('section', { class: 'panel poder', 'aria-labelledby': id, 'data-key': 'poder' }, s); }
  s.push(h('p', { class: 'pb-top' }, h('span', { class: 'pb-n' }, h('b', null, p.poder), '/100 · ' + p.etiqueta),
    p.bracket ? h('span', { class: 'pb-br' }, 'Bracket sugerido ', h('b', null, p.bracket)) : null));
  if (com) {
    s.push(h('p', null, plural(p.gc.length, 'Game Changer', 'Game Changers') + (p.gc.length ? ': ' : ''), p.gc.length ? h('span', { translate: 'no' }, p.gc.join(', ')) : null));
    s.push(p.motivos.length ? h('div', null, h('h3', { class: 'sec' }, 'Por qué Bracket ' + p.bracket), h('ul', { class: 'small' }, p.motivos.map(function (m) {
      return h('li', null, h('b', null, m.regla + ' → ' + m.bracket + ': '), h('span', { translate: 'no' }, m.cartas.join(', ')));
    }))) : h('p', { class: 'small' }, 'Bracket 2: sin Game Changers, destrucción masiva de tierras, turnos extra encadenados ni combos conocidos.'));
    s.push(h('p', { class: 'small' }, 'Los brackets 1 (Exhibition) y 5 (cEDH) dependen de la intención de la mesa, no de la lista: aquí solo se sugiere del 2 al 4.'));
  }
  s.push(h('div', { class: 'brk', role: 'list', 'aria-label': 'Desglose del poder' }, p.partes.map(function (x) {
    return h('div', { class: 'br', role: 'listitem' }, h('span', { class: 'bn' }, x.nombre + ' ', h('em', null, 'máx. ' + x.peso)),
      h('span', { class: 'bm', 'aria-hidden': 'true' }, bar(100 * x.valor / x.peso)), h('span', { class: 'bv' }, Math.round(x.valor)));
  })));
  s.push(h('p', { class: 'small' }, [p.info.media == null ? null : 'Coste medio ' + p.info.media, plural(p.info.tutores, 'tutor', 'tutores'), plural(p.info.turnos, 'turno extra', 'turnos extra'),
    plural(p.info.fast, 'acelerador rápido', 'aceleradores rápidos')].filter(Boolean).join(' · ')));
  if (p.combos.length) s.push(h('p', { class: 'small' }, 'Combos de 2 cartas: ', h('span', { translate: 'no' }, p.combos.map(function (x) { return x.cartas.join(' + ') + ' (' + x.nombre + ')'; }).join('; '))));
  if (p.avisos.length) s.push(h('ul', { class: 'small pb-av' }, p.avisos.map(function (a) { return h('li', null, ic('warn'), a); })));
  s.push(h('p', { class: 'small' }, (com ? 'Estimación según la guía beta de Wizards; acuérdalo con tu mesa.' : 'Estimación automática con los datos de Scryfall: no mide la sinergia ni cómo se juega.') +
    (com ? ' Combos: ' : ''), com ? h('a', { href: SPELLBOOK, target: '_blank', rel: 'noopener noreferrer' }, 'Commander Spellbook') : null));
  return h('section', { class: 'panel poder', 'aria-labelledby': id, 'data-key': 'poder' }, s);
}
/* «Consistencia» de un mazo de Magic (fortuna/consistencia.py): probabilidades calculadas, siempre «estimación» */
var VEREDICTO = { bien: 't-ok', justo: 't-warn', flojo: 't-bad' };
function pc(p) { return Math.round(100 * p) + ' %'; }
function consistenciaPanel(d) {
  var k = d.consistencia; if (!k) return null;
  var id = 'cs-' + d.id, s = [h('h2', { id: id }, 'Consistencia')], wrap = function () { return h('section', { class: 'panel poder cons', 'aria-labelledby': id, 'data-key': 'consistencia' }, s); };
  if (!d.total) { s.push(h('p', { class: 'small' }, 'Añade cartas para ver si el maná llega a tiempo y si es legal.')); return wrap(); }
  var simb = function (x) { return Array(x.simbolos + 1).join(x.color); };
  s.push(h('p', { class: 'small' }, k.N + ' cartas en la biblioteca, ' + plural(k.L, 'tierra', 'tierras') + '. Cuentas hechas con probabilidad exacta (hipergeométrica), empezando tú y sin mulligan: es una estimación, no cómo irá cada partida.'));
  if (k.colores.length) {
    s.push(h('h3', { class: 'sec' }, 'Maná por color'));
    s.push(h('p', { class: 'small' }, 'Para cada color, el hechizo más difícil de lanzar en el turno igual a su coste. «Bien» es al menos un ' + pc(k.objetivo) + ' de tener sus fuentes a tiempo (si llevas las tierras), «justo» del 80 %, «flojo» por debajo.'));
    s.push(h('div', { class: 'brk', role: 'list', 'aria-label': 'Maná por color' }, k.colores.map(function (x) {
      return h('div', { class: 'br', role: 'listitem' },
        h('span', { class: 'bn' }, h('span', { class: 'cap' }, x.nombre), ': ' + x.fuentes + ' fuentes' + (x.necesarias == null ? ' (ni con todas llega)' : ' (necesitas ' + x.necesarias + ')') + ' ',
          h('em', null, h('span', { translate: 'no', lang: 'en' }, x.carta), ' · ' + simb(x) + ' en el turno ' + x.turno), ' ', tag(x.veredicto, VEREDICTO[x.veredicto])),
        h('span', { class: 'bm', 'aria-hidden': 'true' }, bar(100 * x.p)), h('span', { class: 'bv' }, pc(x.p)));
    })));
    s.push(h('details', { class: 'small' }, h('summary', null, 'Ver como tabla'), h('div', { class: 'tbl-wrap', tabindex: '0', role: 'region', 'aria-label': 'Tabla del maná por color, desplazable' }, h('table', { class: 'tbl' }, h('caption', { class: 'sr' }, 'Fuentes de maná por color'),
      h('thead', null, h('tr', null, ['Color', 'Coste más exigente', 'Fuentes', 'Necesarias', 'Probabilidad', 'Veredicto'].map(function (t) { return h('th', { scope: 'col' }, t); }))),
      h('tbody', null, k.colores.map(function (x) {
        return h('tr', null, h('th', { scope: 'row', class: 'cap' }, x.nombre), h('td', null, h('span', { translate: 'no', lang: 'en' }, x.carta), ' (' + simb(x) + ', turno ' + x.turno + ')'),
          h('td', { class: 'num' }, x.fuentes), h('td', { class: 'num' }, x.necesarias == null ? '—' : x.necesarias), h('td', { class: 'num' }, pc(x.p)), h('td', null, x.veredicto));
      }))))));
    var T = k.tipos, part = [['básica', 'básicas'], ['fetch', 'que buscan (fetch; cuentan por los colores que pueden buscar)'], ['bi', 'de dos colores'], ['tri', 'de tres o más colores'], ['mono', 'no básicas de un color'], ['incolora', 'incoloras']]
      .filter(function (x) { return T[x[0]]; }).map(function (x) { return T[x[0]] + ' ' + x[1]; });
    s.push(h('p', { class: 'small' }, 'Tierras: ' + (part.join(' · ') || 'ninguna') + '. Los hechizos de maná de coste 1 o menos cuentan como media fuente.'));
  }
  if (k.mano) s.push(h('h3', { class: 'sec' }, 'Mano inicial y tierras'), h('dl', { class: 'stats' }, [
    ['Mano de 7 jugable (2 a 5 tierras)', k.mano.p_mano7], ['Te quedas tras un mulligan (a 6)', k.mano.p_mulligan], ['3.ª tierra en el turno 3', k.mano.p_tierra3], ['4.ª tierra en el turno 4', k.mano.p_tierra4]
  ].map(function (x) { return h('div', null, h('dt', null, x[0]), h('dd', null, pc(x[1]))); })),
    h('p', { class: 'small' }, 'Mulligan de Londres: robas 7 y pones 1 abajo, así que una mano de 2 a 6 tierras vale. ' + (MANDO.indexOf(d.fmt) >= 0 ? 'El comandante no se roba; el primer mulligan gratis de muchas mesas no se cuenta.' : 'Las tierras a tiempo, empezando tú.')));
  s.push(h('h3', { class: 'sec' }, 'Legalidad'));
  k.legal.forEach(function (L) {
    var mal = [];
    if (!L.tamano) mal.push((L.exacto ? 'Necesita exactamente ' : 'Necesita al menos ') + L.minimo + ' cartas sin banquillo.');
    if (L.prohibidas.length) mal.push(['Prohibidas: ', L.prohibidas]);
    if (L.no_legales.length) mal.push(['No legales: ', L.no_legales]);
    if (L.copias.length) mal.push(['Más de ' + plural(L.max_copias, 'copia', 'copias') + ': ', L.copias.map(function (c) { return c[1] + '× ' + c[0]; })]);
    if (L.sin_datos.length) mal.push(['Sin datos de Scryfall (sin comprobar): ', L.sin_datos]);
    s.push(h('div', { 'data-key': 'legal-' + L.f }, tag((L.legal ? 'Legal en ' : 'No legal en ') + L.nombre, L.legal ? 't-ok' : 't-bad', L.legal ? 'check' : 'block'),
      mal.length ? h('ul', { class: 'small' }, mal.map(function (m) { return h('li', null, typeof m === 'string' ? m : [m[0], h('span', { translate: 'no', lang: 'en' }, m[1].join(', '))]); })) : null));
  });
  s.push(h('p', { class: 'small' }, 'Con la legalidad de Scryfall guardada en Fortuna: la banlist cambia, así que actualiza los datos de las cartas si hace tiempo.'));
  if (k.precio) {
    var money = function (c) { return new Intl.NumberFormat('es-ES', { style: 'currency', currency: k.precio.moneda }).format(c / 100); }, fp = d.falta_precio;
    s.push(h('h3', { class: 'sec' }, 'Precio'), h('p', { class: 'small', 'data-key': 'cs-precio' }, (k.precio.total ? 'Mazo entero ≈ ' + money(k.precio.total) : 'Mazo entero: sin precios descargados') + (k.precio.total && k.precio.sin_precio ? ' + ' + plural(k.precio.sin_precio, 'copia', 'copias') + ' sin precio' : '') +
      ' · ' + (d.built || !fp || !(fp.total || fp.sin_precio) ? 'por comprar: nada' : 'por comprar ≈ ' + money(fp.total) + (fp.sin_precio ? ' + ' + plural(fp.sin_precio, 'copia', 'copias') + ' sin precio' : '')) +
      '. Impresión normal más barata, sin básicas; los precios cambian cada día.'));
  }
  if (k.avisos.length) s.push(h('ul', { class: 'small pb-av' }, k.avisos.map(function (a) { return h('li', null, ic('warn'), a); })));
  return wrap();
}
/* «Tier y meta» de un mazo de 60 cartas (fortuna/meta.py): regla nuestra y explicada, siempre «estimación» */
function tierBadge(t, big) { return h('span', { class: 'tierb tb-' + t + (big ? ' big' : ''), 'data-key': 'tier-badge' }, 'Tier ' + t); }
function pc1(x) { return (100 * x).toFixed(1).replace('.', ',') + ' %'; }
function wrTxt(a) { return a.wr != null ? 'winrate ' + pc1(a.wr) + ' en ' + a.partidas + ' partidas' : 'winrate sin dato' + (a.partidas ? ' (solo ' + a.partidas + ' partidas)' : ''); }
function cartasQ(xs) { return h('span', { translate: 'no', lang: 'en' }, xs.map(function (x) { return String(x[1]).replace('.', ',') + '× ' + x[0]; }).join(', ')); }
function difMedia(a) {
  return [a.faltan && a.faltan.length ? h('li', null, 'Le faltan: ', cartasQ(a.faltan)) : null, a.sobran && a.sobran.length ? h('li', null, 'Le sobran: ', cartasQ(a.sobran)) : null].filter(Boolean);
}
function sinMetaAviso(t) {
  return banner('info', 'Tiers 1–3 requieren datos del meta', t.meta_existe ? 'Ahora solo se mira cómo está construido (Tiers 4 a 6). Actualizar meta: Inventario > Datos de las cartas.'
    : 'No hay listas de torneo de este formato: solo se mira cómo está construido (Tiers 4 a 6).', t.meta_existe ? [btn('Actualizar meta', { href: '#/mtg/inventario', key: 'tier-ir-meta', icon: 'download' })] : null);
}
function tierPanel(d) {
  var t = d.tier; if (!t) return null;
  var id = 'ti-' + d.id, s = [h('h2', { id: id }, 'Tier y meta')], wrap = function () { return h('section', { class: 'panel poder', 'aria-labelledby': id, 'data-key': 'tier' }, s); };
  if (!d.total) { s.push(h('p', { class: 'small' }, 'Añade cartas para estimar su tier.')); return wrap(); }
  s.push(h('p', { class: 'pb-top' }, tierBadge(t.tier, true), h('span', null, t.descripcion + ' · estimación')));
  var a = t.parecido[0];
  if (t.con_meta && a) {
    s.push(h('p', { 'data-key': 'tier-arq' }, 'Se parece ', h('b', null, pc(a.sim)), ' a ', h('b', { translate: 'no' }, a.nombre), ' (Tier ' + a.tier + ' del arquetipo): ' + pc1(a.cuota) + ' del meta, ' + wrTxt(a) + '.'));
    var dm = difMedia(a); if (dm.length) s.push(h('ul', { class: 'small' }, dm));
    if (t.indice != null) s.push(h('p', { class: 'small' }, 'Índice de meta ' + t.indice + '/100: lo que se juegan sus cartas en las listas recientes.'));
  }
  s.push(h('h3', { class: 'sec' }, 'Por qué Tier ' + t.tier), h('ol', { class: 'small tier-pasos' }, t.pasos.map(function (x) { return h('li', null, x); })));
  if (!t.con_meta) s.push(sinMetaAviso(t));
  s.push(h('div', { class: 'acts' }, btn('Ver la página del tier', { href: '#/mtg/tier/' + encodeURIComponent(d.id), key: 'ver-tier', icon: 'info' })));
  s.push(h('p', { class: 'small' }, 'Estimación con una regla nuestra (cuota y winrate del arquetipo en torneos recientes, parecido de la lista y consistencia): no es una tier list oficial.'));
  return wrap();
}
/* Página «Tier» (#/mtg/tier/<id>): el tier, sus pasos, el índice de meta con la tabla de cartas, el parecido y la consistencia */
function viewTier(id) {
  return api('/api/mazos/' + encodeURIComponent(id || '') + '/tier').then(function (r) {
    var pg = h('div', { class: 'page page-tier' });
    if (!r.ok) {
      pg.appendChild(h('h1', null, 'Tier'));
      pg.appendChild(r.status === 404 ? empty('Sin tier para este mazo', 'El tier solo se estima en mazos de Magic de formatos de 60 cartas (Standard, Modern, Pioneer, Legacy, Pauper…).', [btn('Volver a Mis mazos', { href: '#/mtg/mazos', cls: 'primary', icon: 'back' })], 'search') : fail(r));
      return { el: pg, title: 'Tier' };
    }
    var d = r.data, t = d.tier, m = t.meta, k = d.consistencia, a0 = t.parecido[0];
    pg.appendChild(h('a', { class: 'back', href: '#/mtg/mazos/' + encodeURIComponent(d.id), 'data-key': 'back' }, ic('back'), h('span', { translate: 'no' }, d.t)));
    pg.appendChild(h('div', { class: 'pagehead' }, h('h1', null, 'Tier de ', h('span', { translate: 'no' }, d.corto))));
    pg.appendChild(h('section', { class: 'panel tier-top', 'aria-label': 'Resultado', 'data-key': 'tier' }, h('p', { class: 'pb-top' }, tierBadge(t.tier, true), h('span', null, t.descripcion)),
      h('p', { class: 'small' }, (FMT[t.formato] || fmtName(t.formato, t.formato)) + ' · estimación con una regla nuestra, no una tier list oficial.')));
    if (!t.con_meta) pg.appendChild(sinMetaAviso(t));
    else if (m.viejo) pg.appendChild(banner('warn', 'Datos del meta de hace más de 14 días', 'Las listas son del ' + fechaDia(m.fecha_datos) + '. Actualiza el meta en Inventario > Datos de las cartas.'));
    // 1. cómo sale
    var esc = [1, 2, 3, 4, 5, 6];
    pg.appendChild(h('section', { class: 'panel', 'aria-labelledby': 'tp-como' }, h('h2', { id: 'tp-como' }, 'Cómo sale'),
      h('ol', { class: 'tier-pasos' }, t.pasos.map(function (x) { return h('li', null, x); })),
      h('details', { class: 'small' }, h('summary', null, 'La escala y la regla'),
        h('ul', { class: 'tier-esc' }, esc.map(function (n) { return h('li', { 'aria-current': n === t.tier ? 'true' : null }, tierBadge(n), ' ', TIER_DESC[n]); })),
        h('p', null, 'Tier del arquetipo: T1 con cuota ≥ ' + pc(t.umbrales.t1_cuota) + ' y winrate ≥ media del meta + ' + Math.round(100 * t.umbrales.t1_wr) + ' puntos; T2 con cuota ≥ ' + pc(t.umbrales.t2_cuota) +
          ' o winrate ≥ media + ' + Math.round(100 * t.umbrales.t2_wr) + ' puntos; el resto, T3. El winrate solo cuenta con ' + t.umbrales.partidas + ' partidas o más; los arquetipos genéricos («Aggro», «Generic Midrange»), como mucho T3.'),
        h('p', null, 'Tu mazo: Tiers 1–3 si se parece al menos un ' + pc(t.umbrales.parecido) + ' a un arquetipo (el suyo); sin arquetipo claro, índice de meta ≥ ' + t.umbrales.indice_t3 + ' da como mucho T3 y ≥ ' + t.umbrales.indice_t4 +
          ' T4. Maná «flojo» o mano de 7 jugable por debajo del ' + pc(t.umbrales.mano) + ' bajan un escalón. Sin meta: T4 si el maná va «bien», es legal y el poder llega a ' + t.umbrales.poder + '; T6 si está incompleto, no es legal o no funciona; T5 el resto.'))));
    // 2. índice de meta y cartas
    var ci = h('section', { class: 'panel', 'aria-labelledby': 'tp-ix' }, h('h2', { id: 'tp-ix' }, 'Índice de meta'));
    if (t.indice == null) ci.appendChild(h('p', { class: 'small' }, 'Sin datos del meta de este formato.'));
    else {
      var cs = t.cartas || [], sube = cs.filter(function (x) { return x.efecto === 'sube'; }).length;
      ci.appendChild(h('dl', { class: 'stats' }, [['Índice de meta', t.indice + '/100'], ['Cartas que suben la media', sube], ['Cartas que la bajan', cs.length - sube]].map(function (x) { return h('div', null, h('dt', null, x[0]), h('dd', null, x[1])); })));
      ci.appendChild(h('p', { class: 'small' }, 'Cada carta puntúa por el % de listas recientes de ' + m.nombre + ' que la juegan; el índice es la media de tus cartas no básicas (por copias). 100 es lo que saca una lista típica del meta (el percentil 90); un mazo casero suele quedarse por debajo de 10.'));
      ci.appendChild(h('ul', { class: 'tier-cartas', 'aria-label': 'Cartas del mazo por presencia en el meta' }, cs.map(function (x) {
        return h('li', { class: 'tc-' + x.efecto }, x.img ? miniRb(x.img) : h('span', { class: 'tc-sin', 'aria-hidden': 'true' }),
          h('span', { class: 'tc-t' }, h('b', { translate: 'no', lang: 'en' }, x.copias + '× ' + x.nombre),
            h('small', null, x.presencia ? 'En el ' + pc1(x.presencia) + ' de las listas (' + String(x.copias_meta).replace('.', ',') + (x.copias_meta === 1 ? ' copia' : ' copias') + ' de media)' : 'No sale en las listas recientes')),
          tag(x.efecto === 'sube' ? 'Sube la media' : 'Baja la media', x.efecto === 'sube' ? 't-ok' : 't-mute'));
      })));
    }
    pg.appendChild(ci);
    // 3. parecido con arquetipos
    var ca = h('section', { class: 'panel', 'aria-labelledby': 'tp-arq' }, h('h2', { id: 'tp-arq' }, 'Parecido con los arquetipos'));
    if (!t.parecido.length) ca.appendChild(h('p', { class: 'small' }, 'Sin datos del meta de este formato.'));
    else {
      ca.appendChild(h('div', { class: 'brk', role: 'list', 'aria-label': 'Arquetipos más parecidos' }, t.parecido.map(function (a) {
        return h('div', { class: 'br', role: 'listitem' }, h('span', { class: 'bn' }, h('b', { translate: 'no' }, a.nombre), ' ', h('em', null, 'Tier ' + a.tier + ' · ' + pc1(a.cuota) + ' del meta · ' + plural(a.unicos, 'lista', 'listas') + ' · ' + wrTxt(a))),
          h('span', { class: 'bm', 'aria-hidden': 'true' }, bar(100 * a.sim)), h('span', { class: 'bv' }, pc(a.sim)));
      })));
      var dm = difMedia(a0);
      if (dm.length) ca.appendChild(h('div', null, h('h3', { class: 'sec' }, 'Frente a la lista media de ' + a0.nombre), h('ul', { class: 'small' }, dm)));
      ca.appendChild(h('p', { class: 'small' }, 'Parecido: cartas en común contando copias (Jaccard ponderado), sin tierras básicas. Una lista de un arquetipo suele parecerse un 70 % a su lista media.'));
    }
    pg.appendChild(ca);
    // 4. consistencia y poder
    pg.appendChild(h('section', { class: 'panel', 'aria-labelledby': 'tp-cons' }, h('h2', { id: 'tp-cons' }, 'Consistencia y poder'),
      h('dl', { class: 'stats' }, [['Poder', d.poder.poder + '/100'], ['Mano de 7 jugable', k.mano ? pc(k.mano.p_mano7) : '—'], ['Tierras', k.L], ['Cartas', k.N]].map(function (x) { return h('div', null, h('dt', null, x[0]), h('dd', null, x[1])); })),
      k.colores.length ? h('ul', { class: 'small' }, k.colores.map(function (x) { return h('li', null, h('span', { class: 'cap' }, x.nombre), ': ' + x.fuentes + ' fuentes, ' + pc(x.p) + ' ', tag(x.veredicto, VEREDICTO[x.veredicto])); })) : null,
      h('p', { class: 'small' }, (k.legal[0] ? (k.legal[0].legal ? 'Legal en ' : 'No legal en ') + k.legal[0].nombre + '. ' : '') + 'El detalle está en la ficha del mazo.')));
    // 5. datos y sesgos
    if (m) pg.appendChild(metaFuentes(m));
    return { el: pg, title: 'Tier · ' + d.corto };
  });
}
var TIER_DESC = { 1: 'lo más top: alto winrate en torneos internacionales', 2: 'jugable fuerte en torneos grandes', 3: 'jugable en torneos locales', 4: 'bien constituido para jugar con amigos', 5: 'jugable', 6: 'flojo o no funciona' };
var SESGOS = ['Melee pesa más que MTGO: son torneos de papel grandes y de tienda, y de MTGO solo se publican el top 32 de los Challenges y una selección de 5-0 de las ligas.',
  'Un mismo jugador repite lista en varios torneos: la cuota cuenta cada lista de cada jugador una vez.',
  'El winrate sale de las clasificaciones publicadas, que favorecen a los que quedan arriba: por eso se compara con la media del meta y no con el 50 %.',
  'Los arquetipos salen de reglas escritas a mano: un mazo nuevo sin regla cae en uno genérico («Aggro», «Generic Midrange») hasta que alguien la añade.'];
function metaFuentes(m) {
  var f = m.fuentes || {}, nom = { MTGO: 'MTGO', MTGmelee: 'Melee', Topdeck: 'Topdeck', CardsRealm: 'CardsRealm' };
  return h('section', { class: 'panel', 'aria-labelledby': 'tp-dat', 'data-key': 'meta-fuentes' }, h('h2', { id: 'tp-dat' }, 'Datos y sesgos'),
    h('p', { class: 'small' }, plural(m.n_unicos, 'lista', 'listas') + ' de ' + m.nombre + ' de los últimos ' + m.ventana.dias + ' días (hasta el ' + fechaDia(m.fecha_datos) + '): ' +
      Object.keys(f).map(function (k) { return f[k] + ' de ' + (nom[k] || k); }).join(', ') + ' (' + plural(m.repetidas, 'repetida', 'repetidas') + ' del mismo jugador). Winrate medio publicado: ' + (m.wr_medio == null ? 'sin dato' : pc1(m.wr_medio)) + '.'),
    h('ul', { class: 'small' }, SESGOS.map(function (x) { return h('li', null, x); })),
    h('p', { class: 'small' }, 'Listas: ', h('a', { href: m.creditos.listas, target: '_blank', rel: 'noopener noreferrer' }, 'MTG_decklistcache'), ' (fbettega, GPL-3; listas públicas de MTGO, Melee y Topdeck). Arquetipos: ',
      h('a', { href: m.creditos.reglas, target: '_blank', rel: 'noopener noreferrer' }, 'MTGOFormatData'), ' (' + m.creditos.licencia_reglas + '). Fortuna solo guarda un resumen.'));
}
/* «Resumen del mazo» de Riftbound: sin «poder» (no hay brackets ni calculadoras oficiales) */
var DOMN = {}; [['Fury', 'Furia'], ['Calm', 'Calma'], ['Mind', 'Mente'], ['Body', 'Cuerpo'], ['Chaos', 'Caos'], ['Order', 'Orden'], ['Colorless', 'Incolora']].forEach(function (x) { DOMN[x[0]] = x[1]; });
function resumenRb(d) {
  var p = d.perfil; if (!p) return null;
  var id = 'rr-' + d.id;
  if (!p.cartas) return h('section', { class: 'panel poder', 'aria-labelledby': id, 'data-key': 'resumen-rb' }, h('h2', { id: id }, 'Resumen del mazo'), h('p', { class: 'small' }, 'Añade cartas al mazo principal para ver su resumen.'));
  var fila = function (t, v, pct) { return h('div', { class: 'br', role: 'listitem' }, h('span', { class: 'bn' }, t), h('span', { class: 'bm', 'aria-hidden': 'true' }, bar(pct)), h('span', { class: 'bv' }, v)); };
  return h('section', { class: 'panel poder', 'aria-labelledby': id, 'data-key': 'resumen-rb' }, h('h2', { id: id }, 'Resumen del mazo'),
    h('p', { class: 'small' }, plural(p.cartas, 'carta', 'cartas') + ' en el mazo principal' + (p.media == null ? '' : ' · energía media ' + p.media) + ' · ' + plural(p.might, 'unidad', 'unidades') + ' con might 4 o más'),
    h('h3', { class: 'sec' }, 'Tipos'),
    h('div', { class: 'brk', role: 'list' }, p.tipos.map(function (t) { return fila(t[0], t[1], 100 * t[1] / p.cartas); })),
    h('h3', { class: 'sec' }, 'Copias por carta'),
    h('p', { class: 'small' }, ['3', '2', '1'].map(function (k) { return plural(p.copias[k], 'carta', 'cartas') + ' a ' + k; }).join(' · ') + ' (a 3 copias es más fácil robarla)'),
    h('h3', { class: 'sec' }, 'Dominios: cartas frente a runas'),
    h('div', { class: 'brk', role: 'list' }, p.dominios.map(function (x) { return fila((DOMN[x.dominio] || x.dominio) + ' · ' + plural(x.runas, 'runa', 'runas'), x.cartas, 100 * x.cartas / p.cartas); })),
    h('p', { class: 'small' }, 'Cada fila: dominio y sus runas (de 12); la barra y el número, cartas del mazo de ese dominio. La curva de energía está en la lista del mazo.'));
}
var BRK = [['cal', 'Calidad de las cartas', 30], ['sin', 'Sinergia con el tema', 30], ['cur', 'Curva de maná', 15], ['int', 'Eliminación, robo y aceleración', 17], ['man', 'Maná y colores', 8]];

function viewFicha(id) {
  return Promise.all([api('/api/mazos/' + encodeURIComponent(id)), api('/api/estado')]).then(function (rs) {
    if (rs[1].ok) D.estado = rs[1].data;
    var r = rs[0], wrapEl = h('div', { class: 'page page-mazos detail-open' });
    if (r.status === 404) {
      wrapEl.appendChild(h('h1', null, 'Mazo no encontrado'));
      wrapEl.appendChild(empty('No existe ese mazo', 'El enlace apunta a un mazo que no está en la base de datos (quizá era una propuesta descartada).', [btn('Volver a Mazos', { href: aMazos('mazos'), cls: 'primary', icon: 'back' })], 'search'));
      return { el: wrapEl, title: 'Mazo no encontrado' };
    }
    if (!r.ok) { wrapEl.appendChild(h('h1', null, 'Mazo')); wrapEl.appendChild(fail(r)); return { el: wrapEl, title: 'Mazo' }; }
    wrapEl.appendChild(r.data.o === 'manual' ? fichaPlan(r.data) : r.data.juego === 'riftbound' ? fichaRb(r.data) : ficha(r.data)); return { el: wrapEl, title: r.data.t };
  });
}
function ficha(d) {
  var e = d.estado, tach = {}; d.tachadas.forEach(function (n) { tach[n] = 1; });
  var unsaved = d.o === 'generado' && !d.guardado;
  var head = h('header', { class: 'f-head' }, volverA(d),
    h('div', { class: 'dtitle' }, pips(d.c), h('h1', { id: 'ft-' + d.id, translate: 'no' }, d.t), renombrarBtn(d)),
    h('div', { class: 'theme' }, [fmtName(d.f, d.fmt), origenDe(d), temaDe(d)].filter(Boolean).join(' · ')),
    h('div', { class: 'tags' },
      d.q != null ? tag('Índice ' + (d.qe ? '≈' : '') + d.q + ': heurístico, no mide fuerza', 't-mute', 'info') : null,
      d.auto ? tag('Guía automática', 't-auto', 'spark') : null,
      d.o === 'generado' ? tag('Generado con cartas libres', 't-mute') : null,
      d.o === 'precon' ? tag('Precon de mtgjson.com', 't-mute') : null,
      d.sin_verificar ? tag('Nombres sin verificar contra Scryfall', 't-warn', 'warn') : null));
  if (unsaved) head.appendChild(banner('info', 'Propuesta sin guardar', 'Solo existe mientras no la sustituya otra generación. Guárdala para que aparezca en Mazos y poder marcarla como construida.',
    [btn('Guardar en Mazos', { cls: 'primary', icon: 'plus', on: function () { post('/api/mazos/' + encodeURIComponent(d.id) + '/guardar').then(function (r) { toast(r.ok ? 'Guardado en Mazos.' : errText(r)); again(); }); } })]));
  var pct = d.total ? Math.round(100 * d.ok / d.total) : 0;
  var status = h('section', { class: 'f-status st-' + e, 'aria-labelledby': 'fs-' + d.id }, h('h2', { id: 'fs-' + d.id, class: 'sr' }, 'Estado del mazo'), badge(e, true), h('p', null, explain(d)),
    h('div', { class: 'avail' }, h('span', { class: 'rbar', role: 'img', 'aria-label': d.ok + ' de ' + d.total + ' cartas disponibles' }, bar(pct)), h('span', { class: 'rpct' }, d.ok + ' de ' + d.total + ' cartas disponibles')));
  var progEl = h('span', { class: 'prog', 'aria-live': 'polite' });
  function progText() {
    var t = 0, n = 0;
    if (d.cmd) { t += 1; if (tach[d.cmd]) n += 1; }
    d.g.forEach(function (g) { g.i.forEach(function (i) { t += i[0]; if (tach[i[1]]) n += i[0]; }); });
    progEl.textContent = n + ' de ' + t + ' cartas tachadas';
  }
  progText();
  var acts = h('div', { class: 'acts f-acts' },
    d.built ? btn('Desmarcar como construido', { icon: 'x', on: function () { unbuild(d); }, key: 'build' }) : btn('Marcar como construido', { cls: 'primary', icon: 'built', on: function () { build(d); }, key: 'build', disabled: unsaved }),
    btn('Copiar lista', { icon: 'copy', on: function () { copyDeck(d); }, key: 'copy' }),
    btn('Editar una copia', { icon: 'edit', on: duplicarMazo(d), key: 'dup' }), portadaBtn(d),
    btn(d.fav ? 'Es favorito' : 'Marcar favorito', { icon: 'star', pressed: String(d.fav), on: function () { post('/api/mazos/' + encodeURIComponent(d.id) + '/favorito', { valor: !d.fav }).then(again); }, key: 'fav-' + d.id }),
    btn('Quitar marcas', { cls: 'quiet', on: function () { post('/api/mazos/' + encodeURIComponent(d.id) + '/tachadas/limpiar').then(function () { again(); toast('Marcas quitadas de este mazo.'); }); }, key: 'clear' }),
    progEl, h('div', { id: 'fb-' + d.id }));
  var info = h('div', { class: 'f-info' });
  info.appendChild(h('p', { class: 'plan' }, d.pl));
  info.appendChild(h('div', { class: 'stats-wrap' }, h('dl', { class: 'stats' },
    [['Cartas', d.n], ['Criaturas', d.cr], ['Tierras', d.L], ['CMC medio', d.cmc == null ? null : Number(d.cmc).toFixed(1)]].filter(function (s) { return s[1] != null && s[1] !== ''; }).map(function (s) { return h('div', null, h('dt', null, s[0]), h('dd', null, s[1])); }))));
  add(info, tierPanel(d)); add(info, poderPanel(d)); add(info, consistenciaPanel(d));   // tras el resumen: es la fuente del poder y del bracket (el «verificado» guardado ya no se enseña)
  if (d.gd) info.appendChild(h('section', { class: 'f-how' }, h('h2', { class: 'sec' }, 'Cómo se juega', d.auto ? tag('Guía automática', 't-auto', 'spark') : null), h('p', { class: 'how' }, d.gd),
    d.auto ? h('p', { class: 'small' }, 'Texto generado a partir del tema y de las cartas clave. Nadie lo ha revisado ni se ha jugado.') : null));
  if (d.sub) info.appendChild(h('details', { class: 'idx' }, h('summary', null, 'Cómo sale el índice ' + d.q + ' (heurístico)'), h('div', { class: 'brk' }, BRK.map(function (b) {
    var v = d.sub[b[0]]; return h('div', { class: 'br' }, h('span', { class: 'bn' }, b[1] + ' ', h('em', null, b[2] + ' %')), h('span', { class: 'bm', 'aria-hidden': 'true' }, bar(v)), h('span', { class: 'bv' }, v));
  }))));
  if (d.key && d.key.length) info.appendChild(h('section', null, h('h2', { class: 'sec' }, 'Cartas clave'), h('div', { class: 'chips' }, d.key.map(function (k) { return h('span', { class: 'chip', translate: 'no' }, k); }))));
  if (d.tk && d.tk.length) info.appendChild(h('section', { class: 'f-tok' }, h('h2', { class: 'sec' }, 'Fichas que necesitas'),
    h('ul', { class: 'tok' }, d.tk.map(function (t) { return h('li', null, h('b', null, t[0]), ' ', h('span', null, plural(t[1].length, 'carta', 'cartas') + ': ' + t[1].join(', '))); }))));
  var cols = h('div', { class: 'cols' }), rej = dvVista() === 'rejilla';
  var vals = []; d.g.forEach(function (g) { g.i.forEach(function (i) { vals.push([cmcDe(i[2]), i[0]]); }); });
  var list = h('div', { class: 'f-list' }, h('h2', { class: 'sec' }, 'Lista del mazo', h('small', null, rej ? 'Para tachar cartas al montarlo, cambia a Lista.' : 'Tacha cada carta al montarla.')), dvBarra(curva(vals, 'maná')), cols);
  var carta = function (q, n) {
    var x = d.lineas[n] || {}, miss = d.falta.filter(function (f) { return f.nombre === n; })[0];
    return { n: q, nombre: n, img: x.img, impresion_id: x.impresion_id, key: 'foto-' + d.id + '|' + n, lang: 'en', hecho: !!tach[n], malo: true,
      falta: miss ? (d.built ? 'Copias insuficientes' : miss.libres ? 'Faltan ' + (q - miss.libres) : 'Falta') : null };
  };
  if (rej) {
    cols.className = 'dvgrupos';
    if (d.cmd) cols.appendChild(h('section', { class: 'grp special' }, h('h4', null, 'Comandante'), dvGrid([carta(1, d.cmd)])));
    d.g.forEach(function (g) { cols.appendChild(h('section', { class: 'grp' }, h('h4', null, g.h, h('span', null, g.n)), dvGrid(g.i.map(function (i) { return carta(i[0], i[1]); })))); });
  } else {
    if (d.cmd) cols.appendChild(h('div', { class: 'grp special' }, h('h4', null, 'Comandante'), lineEl(d, 1, d.cmd, '', d.cs, true, tach, progText)));
    d.g.forEach(function (g) { cols.appendChild(h('div', { class: 'grp' }, h('h4', null, g.h, h('span', null, g.n)), g.i.map(function (i) { return lineEl(d, i[0], i[1], i[2], i[3], false, tach, progText); }))); });
  }
  var art = h('article', { class: 'ficha st-' + e, 'aria-labelledby': 'ft-' + d.id });
  var danger = h('div', { class: 'f-danger' },
    h('button', { class: 'btn danger', type: 'button', 'aria-disabled': d.built ? 'true' : null, 'aria-describedby': d.built ? 'del-why-' + d.id : null, 'data-key': 'del',
      onclick: function () { if (!d.built) openBorrar(d); } }, ic('trash'), 'Eliminar mazo'),
    d.built ? h('p', { class: 'small', id: 'del-why-' + d.id }, 'Desmárcalo como construido para poder eliminarlo.') : null);
  add(art, [head, h('div', { class: 'f-side' }, status, acts, faltaList(d)), h('div', { class: 'f-body' }, info, list, danger)]);
  return art;
}

/* ---------- construir / desmarcar ---------- */
function build(d) {
  return post('/api/mazos/' + encodeURIComponent(d.id) + '/construido', {}).then(function (r) {
    if (r.status === 409 && r.data && r.data.disputadas) return openConflict(d, r.data.disputadas, r.data.titulos);
    if (!r.ok) return toast('No se pudo marcar: ' + errText(r));
    again(); announce('Mazo marcado como construido');
    toast('«' + d.corto + '» marcado como construido. Sus copias ya no cuentan como libres.', 'Deshacer', function () { post('/api/mazos/' + encodeURIComponent(d.id) + '/desmarcar').then(again); });
  });
}
function unbuild(d) {
  post('/api/mazos/' + encodeURIComponent(d.id) + '/desmarcar').then(function (r) {
    if (!r.ok) return toast('No se pudo desmarcar: ' + errText(r));
    again(); toast('«' + d.corto + '» desmarcado. Sus copias vuelven a estar libres.', 'Deshacer', function () { post('/api/mazos/' + encodeURIComponent(d.id) + '/construido', { confirmar: true }).then(again); });
  });
}
function openBorrar(d) {
  var dlg = document.getElementById('dlg'); dlg.textContent = '';
  var imp = d.o === 'demo', ok = h('input', { type: 'checkbox', id: 'del-ok' });
  var go = h('button', { class: 'btn danger', type: 'button', disabled: imp, 'data-key': 'dlg-go' }, ic('trash'), 'Eliminar «' + d.t + '»');
  if (imp) ok.addEventListener('change', function () { go.disabled = !ok.checked; });
  go.addEventListener('click', function () {
    go.disabled = true;
    post('/api/mazos/' + encodeURIComponent(d.id) + '/borrar', { confirmar: true, acepto_importado: imp }).then(function (r) {
      if (!r.ok) { go.disabled = false; return toast('No se pudo eliminar: ' + errText(r)); }
      dlg.close('ok'); location.hash = aMazos('posibles', slugDe(catDe(d))); setTimeout(function () { announce('Mazo «' + d.t + '» eliminado'); }, 100); toast('«' + d.corto + '» eliminado.');
    });
  });
  dlg.appendChild(h('form', { method: 'dialog', class: 'dlg-in' },
    h('h2', { id: 'dlg-t' }, 'Eliminar «' + d.corto + '»'),
    h('p', { id: 'dlg-d' }, 'Se pierden ' + (d.fav ? 'la marca de favorito y ' : '') + plural(d.tachadas.length, 'carta tachada', 'cartas tachadas') + '. No se puede deshacer.' +
      (d.o === 'precon' ? ' Las cartas siguen en tu colección Precons.' : '')),
    imp ? h('label', { class: 'check' }, ok, 'Entiendo que es un mazo importado; para recuperarlo hay que reimportar la semilla (Mazos > Recuperar mazos importados).') : null,
    h('div', { class: 'acts dlg-acts' }, h('button', { class: 'btn', value: 'cancel', autofocus: true, 'data-key': 'dlg-cancel' }, 'Cancelar'), go)));
  dlg.setAttribute('aria-labelledby', 'dlg-t'); dlg.setAttribute('aria-describedby', 'dlg-d');
  dlg.showModal();
}
function openConflict(d, disp, tit) {
  var dlg = document.getElementById('dlg'); dlg.textContent = '';
  var others = {}; disp.forEach(function (f) { f.en_uso.forEach(function (u) { if (u[0] !== d.id) others[u[0]] = 1; }); });
  var onames = Object.keys(others).map(function (id) { return tit[id] || id; });
  dlg.appendChild(h('form', { method: 'dialog', class: 'dlg-in' },
    h('h2', { id: 'dlg-t' }, plural(disp.length, 'carta', 'cartas') + ' en conflicto'),
    h('p', { id: 'dlg-d' }, '«' + d.corto + '» necesita copias que no están libres' + (onames.length ? ' porque ' + (onames.length === 1 ? 'el mazo construido ' : 'los mazos construidos ') + onames.join(' y ') + (onames.length === 1 ? ' las tiene' : ' las tienen') : '') + '.'),
    h('div', { class: 'dlg-list' }, h('ul', null, disp.slice(0, 40).map(function (f) {
      var us = f.en_uso.map(function (u) { return (tit[u[0]] || u[0]) + ' (' + u[1] + ')'; });
      return h('li', null, h('b', { translate: 'no' }, f.nombre), h('span', null, 'necesito ' + f.necesito + ' · tengo ' + f.tengo + ' · libres ' + f.libres), h('span', { class: 'who' }, us.length ? 'La tiene: ' + us.join(', ') : 'No está en tu inventario'));
    }))),
    h('p', { class: 'small' }, 'Si continúas, los dos mazos quedan como «inconsistente» hasta que desmarques uno. No se borra nada ni se escribe en GatheRs.'),
    h('div', { class: 'acts dlg-acts' },
      h('button', { class: 'btn', value: 'cancel', autofocus: true, 'data-key': 'dlg-cancel' }, 'Cancelar'),
      h('button', { class: 'btn warn', type: 'button', onclick: function () {
        dlg.close('ok');
        post('/api/mazos/' + encodeURIComponent(d.id) + '/construido', { confirmar: true }).then(function (r) { if (!r.ok) toast('No se pudo marcar: ' + errText(r)); again(); });
      } }, 'Marcar igualmente'))));
  dlg.setAttribute('aria-labelledby', 'dlg-t'); dlg.setAttribute('aria-describedby', 'dlg-d');
  dlg.showModal();
}
function copyDeck(d) {
  var t = d.txt, ok = function () { toast('Lista copiada. Pégala en Moxfield, Archidekt o Arena.'); };
  if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(t).then(ok, fallback); else fallback();
  function fallback() {
    var w = document.getElementById('fb-' + d.id); if (!w) return; w.textContent = '';
    var ta = h('textarea', { class: 'fallback', rows: 6, readonly: true, 'aria-label': 'Lista del mazo para copiar' }); ta.value = t; w.appendChild(ta); ta.focus(); ta.select();
    toast('Selecciona el texto y cópialo con Ctrl+C.');
  }
}

/* =====================================================================
   VISTA 2 · INVENTARIO
   ===================================================================== */
function invQuery() {
  var q = new URLSearchParams({ q: S.inv.q, modo: S.inv.mode, limite: String(S.inv.lim) });
  return api('/api/inventario?' + q.toString());
}
function statTile(n, l) { return h('div', { class: 'stat' }, h('dt', null, l), h('dd', null, n)); }
function pickCsv() { var f = document.querySelector('input[type=file]'); if (f) f.click(); }
function doSync() {
  if (S.busy) return;
  S.busy = true; S.msg = null; announce('Sincronizando con GatheRs'); again();
  post('/api/sincronizar').then(function (r) {
    S.busy = false;
    if (r.ok) {
      S.msg = r.data.scryfall && r.data.scryfall.aviso ? { k: 'warn', t: 'Scryfall no disponible', b: r.data.scryfall.aviso } : null;
      announce('Sincronización terminada'); toast('Inventario sincronizado: ' + r.data.copias + ' copias.');
    } else { S.msg = { k: 'error', t: r.status === 502 ? 'GatheRs no responde' : 'No se pudo sincronizar', b: errText(r) + ' Sigues viendo la última copia buena; no se ha cambiado nada.' }; announce('Error al sincronizar'); }
    again();
  });
}
function onCsv(ev) {
  var f = ev.target.files && ev.target.files[0]; if (!f) return;
  S.csvErr = null; S.msg = null;
  if (f.size > 1000000) { S.csvErr = 'El fichero pesa más de 1 MB.'; return again(); }
  var rd = new FileReader();
  rd.onload = function () {
    S.busy = true; again();
    api('/api/inventario/csv', { method: 'POST', headers: { 'Content-Type': 'text/csv' }, body: String(rd.result) }).then(function (r) {
      S.busy = false;
      if (r.ok) { toast('CSV importado: ' + r.data.copias + ' copias.'); S.msg = r.data.aviso ? { k: 'info', t: 'CSV leído', b: r.data.aviso } : null; }
      else S.csvErr = (r.data && r.data.linea ? 'Línea ' + r.data.linea + ': ' : '') + errText(r) + (/no se ha cambiado/.test(errText(r)) ? '' : '. No se ha cambiado nada.');
      again();
    });
  };
  rd.readAsText(f);
}
function syncPanel() {
  var e = D.estado, busy = S.busy, p = h('section', { class: 'panel syncpanel', 'aria-labelledby': 'sp-t' });
  var ok = e.sincronizacion;
  p.appendChild(h('div', { class: 'sp-head' }, h('div', null, h('h2', { id: 'sp-t' }, 'Sincronización con GatheRs'),
    h('p', { class: 'sp-line' }, busy ? 'Leyendo…' : !ok ? 'Sin sincronizar todavía.' : 'Última sincronización correcta: ' + fecha(ok.fin) + ' · fuente: ' + (ok.fuente === 'csv' ? 'CSV' : 'GatheRs'))),
    h('div', { class: 'acts' },
      btn(busy ? 'Sincronizando…' : 'Sincronizar ahora', { cls: 'primary', icon: 'sync', disabled: busy || !e.gathers_configurado, on: doSync, key: 'sync' }),
      h('label', { class: 'btn filebtn' + (busy ? ' off' : ''), 'data-key': 'csvlabel' }, ic('upload'), 'Importar CSV', h('input', { type: 'file', accept: '.csv,text/csv', class: 'sr', disabled: busy, 'data-key': 'csv', onchange: onCsv })))));
  if (!e.gathers_configurado && e.fuente !== 'propia') p.appendChild(banner('info', 'GatheRs sin configurar', 'Define GATHERS_URL y FORTUNA_COLECCIONES en el contenedor para sincronizar. Mientras tanto puedes importar un CSV.'));
  if (busy) p.appendChild(h('div', { class: 'progress', role: 'progressbar', 'aria-label': 'Sincronizando', 'aria-busy': 'true' }, h('i', { class: 'indet' })));
  if (S.msg) p.appendChild(banner(S.msg.k, S.msg.t, S.msg.b, S.msg.k === 'error' ? [btn('Reintentar', { icon: 'sync', on: doSync, key: 'retry' }), btn('Importar CSV', { icon: 'upload', on: pickCsv, key: 'csv2' })] : null));
  else if (e.fallo_actual && !busy) p.appendChild(banner('error', 'La última sincronización falló', ((e.ultimo_intento && e.ultimo_intento.error) || 'sin detalle') + ' Sigues viendo la última copia buena.', [btn('Reintentar', { icon: 'sync', on: doSync, key: 'retry' }), btn('Importar CSV', { icon: 'upload', on: pickCsv, key: 'csv2' })]));
  if (ok && ok.aviso) p.appendChild(banner('warn', 'Aviso de la sincronización', ok.aviso));
  if (S.csvErr) p.appendChild(banner('error', 'No se pudo importar el CSV', S.csvErr));
  return p;
}
function cardsPanel() {
  var p = h('section', { class: 'panel', 'aria-labelledby': 'dc-t' }, h('h2', { id: 'dc-t' }, 'Datos de las cartas (Scryfall)'),
    h('p', { class: 'small' }, 'Precios, legalidad y Game Changers. Se guardan 7 días; el servidor necesita salida a internet.'));
  var out = h('div', { 'aria-live': 'polite' });
  function run(path, label) {
    return function () {
      out.textContent = 'Trabajando…';
      post(path).then(function (r) {
        out.textContent = '';
        if (!r.ok) out.appendChild(banner('warn', 'Scryfall no disponible', errText(r)));
        else if (r.data.aviso) out.appendChild(banner('warn', 'Scryfall no disponible', r.data.aviso));
        else out.appendChild(banner('info', label, path === '/api/verificar'
          ? r.data.informe.filter(function (x) { return x.br === 3 || x.problemas.length; }).length + ' mazos con aviso de ' + r.data.informe.length + '.' : r.data.pedidas + ' cartas actualizadas.'));
      });
    };
  }
  p.appendChild(h('div', { class: 'acts' }, btn('Refrescar datos de cartas', { icon: 'sync', on: run('/api/enriquecer', 'Datos actualizados'), key: 'enr' }),
    btn('Verificar Game Changers de los 20 mazos', { icon: 'check', on: run('/api/verificar', 'Verificación hecha'), key: 'ver' })));
  p.appendChild(out);
  var cst = h('span', { 'data-key': 'combos-estado' }, 'Combos: comprobando…'), cout = h('div', { 'aria-live': 'polite' });
  var pinta = function (x) { cst.textContent = x ? plural(x.n, 'combo de 2 cartas', 'combos de 2 cartas') + ', descargados el ' + fecha(x.fecha) + '.' : 'Sin datos de combos: el bracket sugerido puede ser mayor.'; };
  api('/api/combos').then(function (r) { if (r.ok) pinta(r.data.combos); else cst.textContent = ''; });
  p.appendChild(h('h3', { class: 'sec' }, 'Combos para el bracket'));
  p.appendChild(h('p', { class: 'small' }, cst, ' Datos de ', h('a', { href: SPELLBOOK, target: '_blank', rel: 'noopener noreferrer' }, 'Commander Spellbook'), ' (commanderspellbook.com). Solo se descargan cuando lo pides.'));
  p.appendChild(h('div', { class: 'acts' }, btn('Actualizar combos', { icon: 'download', key: 'combos', on: function (ev) {
    var b = ev.currentTarget; b.disabled = true; cout.textContent = 'Descargando de Commander Spellbook…';
    post('/api/combos/actualizar').then(function (r) {
      b.disabled = false; cout.textContent = '';
      if (!r.ok) return cout.appendChild(banner('warn', 'No se pudieron actualizar los combos', errText(r)));
      pinta(r.data.combos); toast('Combos actualizados: ' + r.data.combos.n + '.');
    });
  } })));
  p.appendChild(cout); p.appendChild(metaPanel()); return p;
}
/* «Meta de los formatos de 60 cartas»: descarga bajo demanda (fortuna/meta.py) para el tier de los mazos */
function metaPanel() {
  var box = h('div', { 'data-key': 'meta' }), est = h('div', { 'aria-live': 'polite' }), out = h('div', { 'aria-live': 'polite' }), datos = null;
  var sel = h('select', { id: 'meta-fmt', 'data-key': 'meta-fmt', onchange: function () { pinta(); } });
  var b = btn('Actualizar meta de Modern', { icon: 'download', key: 'meta-act', on: function () {
    var f = sel.value, n = datos.nombres[f]; b.disabled = true; out.textContent = 'Descargando las listas de ' + n + ' de los últimos 60 días y las reglas de arquetipo (puede tardar un minuto)…';
    post('/api/meta/actualizar', { formato: f }).then(function (r) {
      b.disabled = false; out.textContent = '';
      if (!r.ok) return out.appendChild(banner('warn', 'No se pudo actualizar el meta de ' + n, errText(r)));
      datos.meta[f] = r.data.meta; pinta(); toast('Meta de ' + n + ' actualizado: ' + plural(r.data.meta.arquetipos.length, 'arquetipo', 'arquetipos') + '.');
    });
  } });
  function pinta() {
    var f = sel.value, x = datos.meta[f], n = datos.nombres[f]; b.lastChild.textContent = 'Actualizar meta de ' + n; est.textContent = '';
    if (!x) return est.appendChild(h('p', { class: 'small', 'data-key': 'meta-estado' }, 'Sin datos del meta de ' + n + ': el tier de sus mazos solo llega a los Tiers 4 a 6.'));
    est.appendChild(h('p', { class: 'small', 'data-key': 'meta-estado' }, plural(x.n_unicos, 'lista', 'listas') + ' de ' + n + ' hasta el ' + fechaDia(x.fecha_datos) + ', descargadas el ' + fecha(x.descargado) + '. Arquetipos principales: ',
      h('span', { translate: 'no' }, x.arquetipos.slice(0, 5).map(function (a) { return a.nombre + ' (T' + a.tier + ', ' + pc1(a.cuota) + ')'; }).join(', ')), '.'));
    if (x.viejo) est.appendChild(banner('warn', 'Datos de hace más de 14 días', 'Actualízalos para que el tier no se quede atrás.'));
  }
  box.appendChild(h('h3', { class: 'sec' }, 'Meta para el tier de los mazos'));
  box.appendChild(h('p', { class: 'small' }, 'Listas de torneo recientes de ', h('a', { href: 'https://github.com/fbettega/MTG_decklistcache', target: '_blank', rel: 'noopener noreferrer' }, 'MTG_decklistcache'),
    ' (MTGO, Melee y Topdeck; GPL-3) y reglas de arquetipo de ', h('a', { href: 'https://github.com/Badaro/MTGOFormatData', target: '_blank', rel: 'noopener noreferrer' }, 'MTGOFormatData'),
    ' (MIT). Solo se descargan cuando lo pides y Fortuna guarda un resumen. Sesgos: Melee pesa más que MTGO, hay listas repetidas del mismo jugador y los mazos sin regla caen en «Aggro» u otro genérico.'));
  box.appendChild(h('div', { class: 'acts' }, h('label', { class: 'meta-sel' }, h('span', null, 'Formato'), sel), b));
  box.appendChild(est); box.appendChild(out);
  api('/api/meta').then(function (r) {
    if (!r.ok) return est.appendChild(h('p', { class: 'small' }, 'No se pudo leer el estado del meta.'));
    datos = r.data; Object.keys(datos.nombres).forEach(function (k) { sel.appendChild(h('option', { value: k }, datos.nombres[k])); }); pinta();
  });
  return box;
}
function invList(r) {
  var box = h('div', { id: 'invbox' });
  if (!r.filas.length) { box.appendChild(empty(S.inv.q ? 'Ninguna carta coincide con «' + S.inv.q.slice(0, 40) + '»' : 'Sin cartas en este filtro', S.inv.q ? 'Revisa la ortografía (los nombres están en inglés, como en Scryfall) o quita el filtro.' : 'Cambia el filtro para ver otras cartas.', [btn('Quitar búsqueda y filtro', { cls: 'primary', on: function () { S.inv.q = ''; S.inv.mode = 'todas'; again(); } })], 'search')); return box; }
  box.appendChild(h('ul', { class: 'invlist', 'aria-label': 'Resultados' }, r.filas.map(function (x) {
    var us = x.usuarios.map(function (u) { return h('a', { href: '#/mtg/mazos/' + encodeURIComponent(u.id) }, u.t + ' (' + u.n + ')'); });
    var sets = Object.keys(x.sets).map(function (k) { return k + ' ' + x.sets[k]; }).join(' · ');
    return h('li', { class: 'irow ' + (x.lib < 0 ? 'neg' : x.lib === 0 ? 'zero' : 'pos') },
      h('div', { class: 'in' }, h('b', { translate: 'no' }, x.n), h('span', { class: 'sub' }, (x.tl || '') + (sets ? ' · ' + sets : ''))),
      h('div', { class: 'ic3' }, h('span', null, h('small', null, 'tengo'), x.o), h('span', null, h('small', null, 'en uso'), x.u), h('span', { class: 'lib' }, h('small', null, 'libres'), x.lib < 0 ? 0 : x.lib)),
      us.length ? h('div', { class: 'iuse' }, h('span', null, 'en uso en:'), us) : null,
      x.lib < 0 ? h('div', { class: 'iwarn' }, ic('warn'), 'Hay más uso que copias (' + x.u + ' en uso, tienes ' + x.o + ')') : null);
  })));
  if (r.total > r.filas.length) box.appendChild(h('div', { class: 'more' }, h('span', null, 'Mostrando ' + r.filas.length + ' de ' + r.total), btn('Mostrar 30 más', { on: function () { S.inv.lim += 30; again(); }, key: 'more' })));
  return box;
}
function viewInv() {
  return Promise.all([api('/api/estado'), invQuery(), api('/api/reportes')]).then(function (rs) {
    var pg = h('div', { class: 'page page-inv' });
    pg.appendChild(h('div', { class: 'pagehead' }, h('h1', null, 'Inventario'), h('p', { class: 'lede' }, 'Tus copias de Magic y cuántas siguen libres tras restar los mazos construidos.')));
    if (!rs[0].ok || !rs[1].ok) { pg.appendChild(fail(rs[0].ok ? rs[1] : rs[0])); return { el: pg, title: 'Inventario' }; }
    D.estado = rs[0].data; var r = rs[1].data, e = D.estado;
    pg.appendChild(syncPanel());
    pg.appendChild(h('dl', { class: 'stats big' }, statTile(r.copias, 'copias'), statTile(r.distintas, 'cartas distintas'), statTile(r.en_uso, 'en uso en mazos'), statTile(r.libres, 'libres')));
    pg.appendChild(h('p', { class: 'small cols-note' }, e.colecciones ? 'Cuenta ' + plural(e.colecciones, 'colección', 'colecciones') + ' de GatheRs; una nueva no entra hasta que la añadas a la configuración.' : 'Sin colecciones configuradas: solo cuenta el CSV importado.'));
    pg.appendChild(cardsPanel());
    var sec = h('section', { class: 'panel', 'aria-labelledby': 'bs-t' }, h('h2', { id: 'bs-t' }, 'Buscar carta'));
    var t;
    var inp = h('input', { type: 'search', id: 'invq', class: 'inp', placeholder: 'Nombre de la carta, p. ej. Reckoner…', autocomplete: 'off', value: S.inv.q, 'data-key': 'invq', maxlength: '100',
      oninput: function (ev) {
        S.inv.q = ev.target.value; S.inv.lim = 30; clearTimeout(t);
        t = setTimeout(function () { invQuery().then(function (x) { if (!x.ok) return; document.getElementById('invbox').replaceWith(invList(x.data)); document.getElementById('invcount').textContent = x.data.total + ' cartas'; }); }, 250);
      } });
    sec.appendChild(h('div', { class: 'searchrow' }, h('label', { class: 'sr', for: 'invq' }, 'Buscar carta por nombre'), h('span', { class: 'sicon' }, ic('search')), inp,
      h('div', { class: 'seg', role: 'group', 'aria-label': 'Filtrar por disponibilidad' }, [['todas', 'Todas'], ['libres', 'Con libres'], ['uso', 'En uso'], ['sinlibres', 'Sin libres']].map(function (o) {
        return h('button', { type: 'button', class: 'segb', 'aria-pressed': String(S.inv.mode === o[0]), 'data-key': 'im-' + o[0], onclick: function () { S.inv.mode = o[0]; S.inv.lim = 30; again(); } }, o[1]);
      }))));
    sec.appendChild(h('p', { class: 'listmeta' }, h('span', { id: 'invcount', 'aria-live': 'polite' }, r.total + ' cartas')));
    sec.appendChild(!e.sincronizacion && !e.copias ? empty('Todavía no hay inventario', 'Sincroniza con GatheRs o importa un CSV para ver tus cartas aquí.', [btn('Importar CSV', { icon: 'upload', on: pickCsv })]) : invList(r));
    pg.appendChild(sec);
    pg.appendChild(soportePanel(rs[2]));
    return { el: pg, title: 'Inventario' };
  });
}

/* ---------- «Reportar un fallo»: diálogo con vista previa de lo que se envía; nunca datos de la colección ni nombres de mazos ---------- */
function diagnostico(cfg) {
  return { version: (cfg && cfg.version) || 'desconocida', pantalla: '#/' + S.juego + '/' + (S.vista || 'mazos'), navegador: navigator.userAgent.slice(0, 300),
    ventana: window.innerWidth + '×' + window.innerHeight, juego: S.juego, errores: ERRS.slice() };
}
function textoReporte(que, esp, dg) {
  var t = '¿Qué ha pasado?\n' + que + '\n\n¿Qué esperabas?\n' + (esp || '(sin rellenar)');
  if (dg) t += '\n\nDatos técnicos\nVersión: ' + dg.version + '\nPantalla: ' + dg.pantalla + '\nJuego: ' + dg.juego + '\nNavegador: ' + dg.navegador + '\nVentana: ' + dg.ventana +
    '\nErrores recientes:' + (dg.errores.length ? '\n' + dg.errores.map(function (e) { return '- ' + e; }).join('\n') : ' ninguno');
  return t;
}
function abrirReporte() {
  var dlg = document.getElementById('dlg'); dlg.textContent = '';
  var cfg = null, guardado = null;
  var que = h('textarea', { id: 'rep-que', class: 'fallback', rows: 4, maxlength: '2000', required: true, 'aria-describedby': 'rep-que-a', 'data-key': 'rep-que' });
  var esp = h('textarea', { id: 'rep-esp', class: 'fallback', rows: 2, maxlength: '1000', 'data-key': 'rep-esp' });
  var inc = h('input', { type: 'checkbox', id: 'rep-diag', checked: true, 'data-key': 'rep-diag' });
  var prev = h('pre', { id: 'rep-prev', class: 'fallback rep-prev', tabindex: '0', 'aria-label': 'Datos técnicos que se incluirán' });
  var out = h('div', { 'aria-live': 'polite' }), extra = h('span', { class: 'rep-extra' });
  var go = h('button', { class: 'btn primary', type: 'submit', 'data-key': 'rep-guardar' }, ic('upload'), 'Guardar informe');
  var cerrar = h('button', { class: 'btn', type: 'button', 'data-key': 'dlg-cancel', onclick: function () { dlg.close('cancel'); } }, 'Cancelar');
  function dg() { return inc.checked ? diagnostico(cfg) : null; }
  function texto() { return textoReporte(que.value.trim(), esp.value.trim(), dg()); }
  function asunto() { return 'Fallo en Fortuna: ' + (que.value.trim().split('\n')[0].slice(0, 60) || 'sin descripción'); }
  function pinta() {
    var d = dg(); prev.hidden = !d; prev.textContent = d ? textoReporte('', '', d).split('Datos técnicos\n')[1] : '';
    extra.textContent = ''; var R = cfg && cfg.reportar, cuerpo = texto().slice(0, 1500);
    if (R && R.url) extra.appendChild(h('a', { class: 'btn', href: R.url + (R.url.indexOf('?') >= 0 ? '&' : '?') + 'title=' + encodeURIComponent(asunto()) + '&body=' + encodeURIComponent(cuerpo),
      target: '_blank', rel: 'noopener noreferrer', 'data-key': 'rep-url' }, 'Abrir incidencia'));
    if (R && R.correo) extra.appendChild(h('a', { class: 'btn', href: 'mailto:' + R.correo + '?subject=' + encodeURIComponent(asunto()) + '&body=' + encodeURIComponent(cuerpo), 'data-key': 'rep-correo' }, 'Enviar por correo'));
  }
  function falta() {   // «¿Qué ha pasado?» es obligatorio: error junto al campo y el foco en él
    if (que.value.trim()) { que.removeAttribute('aria-invalid'); return false; }
    que.setAttribute('aria-invalid', 'true'); out.textContent = ''; out.appendChild(banner('error', 'Falta contar qué ha pasado', 'Escribe al menos una frase en «¿Qué ha pasado?».')); que.focus(); return true;
  }
  que.addEventListener('input', function () { if (que.getAttribute('aria-invalid') && que.value.trim()) { que.removeAttribute('aria-invalid'); out.textContent = ''; } pinta(); }); esp.addEventListener('input', pinta); inc.addEventListener('change', pinta);
  extra.addEventListener('click', function (ev) { if (ev.target.closest('a') && falta()) ev.preventDefault(); });
  var copiar = h('button', { class: 'btn', type: 'button', 'data-key': 'rep-copiar', onclick: function () {
    if (falta()) return;
    var t = texto(), ok = function () { toast('Informe copiado.'); };
    var fb = function () { out.textContent = ''; var ta = h('textarea', { class: 'fallback', rows: 6, readonly: true, 'aria-label': 'Informe para copiar' }); ta.value = t; out.appendChild(ta); ta.focus(); ta.select(); toast('Selecciona el texto y cópialo con Ctrl+C.'); };
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(t).then(ok, fb); else fb();
  } }, ic('copy'), 'Copiar informe');
  function enviar(ev) {
    ev.preventDefault(); if (falta() || go.disabled || guardado) return;
    go.disabled = true; go.lastChild.textContent = 'Guardando…'; out.textContent = '';
    post('/api/reportes', { que: que.value.trim(), esperaba: esp.value.trim(), diagnostico: dg() }).then(function (r) {
      go.lastChild.textContent = 'Guardar informe';
      if (!r.ok) { go.disabled = false; return out.appendChild(banner('error', 'No se pudo guardar el informe', errText(r) + (r.status === 0 || r.status >= 500 ? ' Puedes copiarlo y mandarlo a mano.' : ''))); }
      guardado = r.data.id; go.remove(); cerrar.textContent = 'Cerrar'; cerrar.focus();
      out.appendChild(banner('info', 'Informe guardado', 'Referencia ' + guardado + '. Lo verás en Inventario > Soporte.' + (extra.childNodes.length ? ' Si quieres, mándalo también con los botones de abajo.' : '')));
      announce('Informe guardado, referencia ' + guardado); if (S.vista === 'inventario') again();
    });
  }
  dlg.appendChild(h('form', { class: 'dlg-in wide', onsubmit: enviar, novalidate: true },
    h('h2', { id: 'dlg-t' }, 'Reportar un fallo'),
    h('p', { id: 'dlg-d' }, 'Cuenta qué ha fallado. Se guarda en el servidor de Fortuna para revisarlo. Nunca se incluyen tus cartas, colecciones ni nombres de mazos.'),
    h('div', null, h('label', { for: 'rep-que' }, '¿Qué ha pasado? (obligatorio)'), que, h('p', { id: 'rep-que-a', class: 'small' }, 'Hasta 2000 caracteres.')),
    h('div', null, h('label', { for: 'rep-esp' }, '¿Qué esperabas? (opcional)'), esp),
    h('div', null, h('label', { class: 'check' }, inc, 'Incluir datos técnicos (versión, pantalla, navegador y últimos errores)'), prev),
    out,
    h('div', { class: 'acts dlg-acts' }, cerrar, copiar, extra, go)));
  dlg.setAttribute('aria-labelledby', 'dlg-t'); dlg.setAttribute('aria-describedby', 'dlg-d'); dlg.showModal(); que.focus();
  pinta();
  (D.config ? Promise.resolve(D.config) : api('/api/config').then(function (r) { return r.ok ? (D.config = r.data) : null; })).then(function (c) { cfg = c; pinta(); });
}
/* Inventario > Soporte: los informes guardados, para quien administra Fortuna */
function soportePanel(r) {
  var p = h('section', { class: 'panel', 'aria-labelledby': 'rp-t' }, h('div', { class: 'sp-head' }, h('div', null, h('h2', { id: 'rp-t' }, 'Soporte: informes de fallos'),
    h('p', { class: 'small' }, 'Los que se guardan con «Reportar un fallo». Están en reportes.jsonl, junto a la base de datos.')),
    h('div', { class: 'acts' }, btn('Reportar un fallo', { icon: 'bug', on: abrirReporte, key: 'rep-abrir' }))));
  if (!r.ok) { p.appendChild(banner('error', 'No se pudieron leer los informes', errText(r))); return p; }
  var xs = r.data.reportes;
  if (!xs.length) { p.appendChild(h('p', { class: 'small' }, 'No hay informes guardados.')); return p; }
  p.appendChild(h('ul', { class: 'replist', 'aria-label': 'Informes guardados' }, xs.map(function (x) {
    var dg = x.diagnostico;
    return h('li', { class: 'rep' + (x.resuelto ? ' res' : ''), 'data-key': 'rep-' + x.id },
      h('div', { class: 'rep-h' }, h('b', null, x.resuelto ? 'Resuelto' : 'Abierto'), h('span', { class: 'sub' }, fecha(x.fecha) + ' · ref. ' + x.id + (dg ? ' · ' + dg.pantalla + ' · versión ' + dg.version : ''))),
      h('p', { class: 'rep-q' }, x.que), x.esperaba ? h('p', { class: 'small' }, 'Esperaba: ' + x.esperaba) : null,
      dg && dg.errores.length ? h('details', null, h('summary', null, plural(dg.errores.length, 'error reciente', 'errores recientes')), h('pre', { class: 'fallback' }, dg.errores.join('\n'))) : null,
      h('div', { class: 'acts' },
        btn(x.resuelto ? 'Reabrir' : 'Marcar resuelto', { icon: x.resuelto ? 'sync' : 'check', key: 'rep-res-' + x.id, on: function () {
          post('/api/reportes/' + x.id + '/resuelto', { valor: !x.resuelto }).then(function (q) { if (!q.ok) return toast('No se pudo cambiar: ' + errText(q)); again(); });
        } }),
        btn('Borrar', { icon: 'trash', cls: 'danger', key: 'rep-del-' + x.id, on: function () {
          dlgConfirm('Borrar el informe ' + x.id, 'Se borra del servidor y no se puede deshacer.', 'Borrar', function () {
            post('/api/reportes/' + x.id + '/borrar', {}).then(function (q) { if (!q.ok) return toast('No se pudo borrar: ' + errText(q)); again(); toast('Informe borrado.'); });
          }, 'danger');
        } })));
  })));
  return p;
}

/* =====================================================================
   VISTA 3 · GENERAR
   ===================================================================== */
var COLG = [['W', 'Blanco'], ['U', 'Azul'], ['B', 'Negro'], ['R', 'Rojo'], ['G', 'Verde'], ['C', 'Incoloro']];
function genOpc() {   // «Opciones extra» de Generar (Magic): se recuerdan mientras no recargas
  var g = S.gen; g.opc = g.opc || { obl: [], colores: '', modo: 'maximo', tema: '', todas: false, sin_tener: false, presupuesto: '', arq: '', tier: '' };
  return g.opc;
}
function genCuantas(o) { return o.obl.length + (o.colores ? 1 : 0) + (o.tema ? 1 : 0) + (o.todas ? 1 : 0) + (o.sin_tener ? 1 : 0) + (o.arq ? 1 : 0) + (o.tier ? 1 : 0); }
function genCuerpo() {
  var o = genOpc(), b = { formato: S.gen.fmt, obligatorias: o.obl.map(function (x) { return x.nombre; }), colores: o.colores, modo: o.modo, todas: o.todas, sin_tener: o.sin_tener };
  if (o.tema) b.tema = o.tema;
  if (o.arq) { b.arquetipo = o.arq; b.obligatorias = []; b.colores = ''; delete b.tema; }   // el arquetipo fija cartas, colores y plan
  if (o.tier && MANDO.indexOf(S.gen.fmt) < 0) b.tier = +o.tier;
  var e = parseFloat(String(o.presupuesto).replace(',', '.'));
  if (o.sin_tener && isFinite(e) && e >= 0) b.presupuesto = Math.round(e * 100);
  return b;
}
function startGen(ev) {
  var b = ev && ev.currentTarget; if (b) { b.disabled = true; b.setAttribute('aria-busy', 'true'); b.lastChild.textContent = 'Lanzando…'; }
  S.gen.err = null;
  post('/api/trabajos', genCuerpo()).then(function (r) {
    if (r.status === 409) toast('Ya hay un trabajo en curso: solo se ejecuta uno a la vez.');
    else if (!r.ok) { S.gen.err = errText(r); announce('No se pudo generar: ' + S.gen.err); }
    else { S.gen.cache = r.data.cache; announce(r.data.cache ? 'Resultado ya calculado' : 'Generación iniciada'); }
    again();
  });
}
function cancelGen(id) { return function () { post('/api/trabajos/' + id + '/cancelar').then(function () { announce('Generación cancelada'); setTimeout(again, 700); }); }; }
function pctTxt(x) { return (Math.round(1000 * x) / 10).toLocaleString('es-ES') + ' %'; }
/* propuesta «Basado en un arquetipo del meta»: de qué arquetipo sale, cuánto se le parece y qué te falta para clavarlo (cartas y precio) */
function genArqInfo(d) {
  var a = d.arq, money = function (c) { return new Intl.NumberFormat('es-ES', { style: 'currency', currency: a.moneda || 'EUR' }).format(c / 100); };
  var copias = (a.faltan || []).reduce(function (s, x) { return s + x.copias; }, 0), por = {};
  (a.sustituidas || []).forEach(function (x) { (por[x[0]] = por[x[0]] || []).push(x[1] + (x[2] > 1 ? ' ×' + x[2] : '')); });
  var cambio = Object.keys(por);
  return h('div', { class: 'gc-arq', 'data-key': 'gc-arq-' + d.id },
    h('p', { class: 'small' }, 'Basado en ', h('b', { translate: 'no', lang: 'en' }, a.nombre), ' (Tier ' + a.tier + ' del meta, ' + pctTxt(a.cuota) + ' de las listas' + (a.wr != null ? ', winrate ' + pctTxt(a.wr) : '') + ').',
      a.parecido != null ? h('span', { 'data-key': 'gc-parecido' }, ' Se parece un ' + Math.round(100 * a.parecido) + ' % a su lista media.') : null),
    copias ? h('details', { class: 'gc-falta' }, h('summary', { 'data-key': 'gc-falta-' + d.id }, 'Te falta para clavarlo: ' + plural(copias, 'carta', 'cartas') + ' · ' +
        (a.total || !a.sin_precio ? '≈ ' + money(a.total) : 'sin precio') + (a.total && a.sin_precio ? ' + ' + plural(a.sin_precio, 'copia', 'copias') + ' sin precio' : '')),
      h('ul', { class: 'gc-fl' }, a.faltan.map(function (x) {
        return h('li', null, h('span', null, x.copias + '× ', h('span', { translate: 'no', lang: 'en' }, x.nombre)), h('span', { class: 'gc-pr' }, x.precio != null ? money(x.precio * x.copias) : 'sin precio'));
      })), h('p', { class: 'small' }, 'Lo que le falta a tus copias libres para montar su lista media tal cual. Precio orientativo al generar (impresión normal más barata).'))
      : h('p', { class: 'small' }, ic('check'), ' Tienes libres todas las cartas de su lista media.'),
    cambio.length ? h('details', { class: 'gc-falta' }, h('summary', null, 'Cartas cambiadas (' + cambio.length + ')'),
      h('ul', { class: 'gc-fl' }, cambio.map(function (n) { return h('li', null, h('span', { translate: 'no', lang: 'en' }, n + ' → ' + por[n].join(', '))); }))) : null);
}
function genCard(d) {
  var allFree = d.nfalta === 0, o = d.opc || {}, R = ((juegoDe('mtg') || {}).reglas || {})[d.fmt], plan = o.sin_tener, t = d.tier;
  return h('li', { class: 'gcard' }, h('div', { class: 'gc-head' }, pips(d.c), h('h3', { translate: 'no' }, d.t)),
    h('p', { class: 'rs' }, fmtName(d.f, d.fmt) + (R ? ' · ' + R[0] + ' cartas' : '') + ' · ' + (d.th || '')),
    t ? h('p', { class: 'gc-tier', 'data-key': 'gc-tier' }, h('span', { class: 'tierb tb-' + t.tier }, 'Tier ' + t.tier), h('span', { class: 'small' }, ' estimado · poder ' + t.poder + '/100' +
      (t.mano != null ? ' · mano de 7 jugable ' + Math.round(100 * t.mano) + ' %' : '') + (t.mana && t.mana.length ? ' · maná ' + (t.mana.indexOf('flojo') >= 0 ? 'flojo' : t.mana.indexOf('justo') >= 0 ? 'justo' : 'bien') : '') + (t.con_meta ? '' : ' · sin datos del meta'))) : null,
    d.arq ? genArqInfo(d) : null,
    h('div', { class: 'tags' }, tag('Guía automática', 't-auto', 'spark'), tag('Índice ≈' + d.q + ' (heurístico)', 't-mute'), d.bracket ? tag(d.bracket, 't-warn', 'warn') : null,
      (o.obligatorias || []).length ? tag('En torno a: ' + o.obligatorias.join(', '), 't-mute') : null,
      allFree ? tag((plan ? 'Lo tienes todo: ' : 'Solo cartas libres: ') + d.ok + '/' + d.total + ' cartas', 't-ok', 'check')
        : plan ? tag('Plan de compra: te faltan ' + plural(d.nfalta, 'carta', 'cartas'), 't-warn', 'warn') : tag('Ya no cabe: faltan ' + d.nfalta + ' cartas', 't-bad', 'block')),
    h('div', { class: 'acts' }, btn('Ver mazo', { href: '#/mtg/mazos/' + encodeURIComponent(d.id), key: 'ver-' + d.id }),
      d.guardado ? h('span', { class: 'saved' }, ic('check'), 'Guardado en Posibles mazos') : btn('Guardar', { cls: 'primary', icon: 'plus', on: function () { post('/api/mazos/' + encodeURIComponent(d.id) + '/guardar').then(function (r) { toast(r.ok ? '«' + d.corto + '» guardado en Posibles mazos: «Editar una copia» lo convierte en un plan editable.' : 'No se pudo guardar: ' + errText(r)); again(); }); }, key: 'save-' + d.id }),
      btn('Guardar como plan', { icon: 'edit', key: 'plan-' + d.id, on: function () {
        post('/api/mazos/' + encodeURIComponent(d.id) + '/duplicar', { nombre: d.t }).then(function (r) {
          if (!r.ok) return toast('No se pudo guardar como plan: ' + errText(r));
          location.hash = aMazos('posibles', r.data.id); toast('Plan «' + r.data.corto + '» creado en Posibles mazos: edítalo como quieras.');
        });
      } }),
      d.guardado ? null : btn('Descartar', { cls: 'quiet', on: function () { post('/api/mazos/' + encodeURIComponent(d.id) + '/descartar').then(function () { toast('Propuesta descartada.'); again(); }); }, key: 'disc-' + d.id })));
}
/* «En torno a una carta»: buscador con foto sobre las cartas que Fortuna conoce; sin pintar la pantalla entera a cada tecla */
function genPivote(o, avisoCambio) {
  var box = h('div', { class: 'gx-res', 'aria-live': 'polite' }), elegidas = h('ul', { class: 'gx-chips', 'aria-label': 'Cartas obligatorias' }), t = null, seq = 0;
  function pintaElegidas() {
    elegidas.textContent = ''; avisoCambio();
    if (!o.obl.length) return elegidas.appendChild(h('li', { class: 'small gx-nada' }, 'Ninguna: el generador elige libremente.'));
    o.obl.forEach(function (x, i) {
      elegidas.appendChild(h('li', { class: 'gx-chip' }, miniRb(x.img), h('span', { translate: 'no', lang: 'en' }, x.nombre), i === 0 && MANDO.indexOf(S.gen.fmt) >= 0 && /Legendary|Planeswalker/.test(x.t || '') ? h('small', null, 'comandante') : null,
        h('button', { type: 'button', class: 'btn qb', 'aria-label': 'Quitar ' + x.nombre, 'data-key': 'gx-quita-' + i, onclick: function () { o.obl.splice(i, 1); pintaElegidas(); announce(x.nombre + ' quitada'); } }, ic('x'))));
    });
  }
  function pedir(q) {
    var mio = ++seq; if (q.trim().length < 2) { box.textContent = ''; return; }
    box.textContent = ''; box.appendChild(h('p', { class: 'small' }, 'Buscando…'));
    api('/api/constructor/cartas?' + new URLSearchParams({ juego: 'mtg', q: q.trim(), limite: '12' }).toString()).then(function (r) {
      if (mio !== seq) return; box.textContent = '';
      if (!r.ok) return box.appendChild(banner('error', 'No se pudo buscar', errText(r)));
      if (!r.data.cartas.length) return box.appendChild(h('p', { class: 'small' }, 'Ninguna carta conocida con ese nombre. Fortuna conoce las de tu colección y las que añadiste a un plan.'));
      box.appendChild(h('ul', { class: 'gx-grid', 'aria-label': 'Cartas encontradas' }, r.data.cartas.map(function (x) {
        var ya = o.obl.some(function (y) { return y.nombre === x.nombre; });
        return h('li', null, h('button', { type: 'button', class: 'gx-pick', disabled: ya || o.obl.length >= 10, 'aria-label': (ya ? 'Ya elegida: ' : 'Elegir ') + x.nombre + (x.tengo ? ', tienes ' + x.tengo : ', no la tienes'), 'data-key': 'gx-pick-' + x.nombre,
          onclick: function () { o.obl.push({ nombre: x.nombre, img: x.img, t: x.t }); pintaElegidas(); pedir(inp.value); announce(x.nombre + ' elegida'); } },
          x.img ? miniRb(x.img) : null, h('span', { class: 'gx-nm', translate: 'no', lang: 'en' }, x.nombre), h('small', null, x.tengo ? 'tienes ' + x.tengo : 'no la tienes')));
      })));
    });
  }
  var inp = h('input', { type: 'search', id: 'gx-q', class: 'inp', maxlength: '100', autocomplete: 'off', placeholder: 'Nombre de la carta…', 'data-key': 'gx-q',
    oninput: function (ev) { clearTimeout(t); t = setTimeout(function () { pedir(ev.target.value); }, 250); } });
  pintaElegidas();
  return h('fieldset', { class: 'gx-f' }, h('legend', null, 'En torno a una carta'),
    h('p', { class: 'small', id: 'gx-q-d' }, 'Cartas que van sí o sí. En Commander, Brawl y Oathbreaker la primera que pueda serlo es el comandante; en los demás, la carta pivote, y el tema sale de sus sinergias.'),
    h('div', { class: 'searchrow', role: 'search' }, h('label', { class: 'sr', for: 'gx-q' }, 'Buscar carta obligatoria'), h('span', { class: 'sicon' }, ic('search')), inp), box, elegidas);
}
/* «Basado en un arquetipo del meta»: los arquetipos del formato con tier, cuota, winrate y foto; sin meta, desactivado con el camino a Inventario */
function genArq(o, A, bloquea, cambio) {
  var nf = fmtName(S.gen.fmt, S.gen.fmt), f = h('fieldset', { class: 'gx-f', 'data-key': 'gx-arq', 'aria-describedby': 'gx-arq-d' }, h('legend', null, 'Basado en un arquetipo del meta'));
  if (!A || !A.con_meta) {
    f.disabled = true;
    f.appendChild(h('p', { class: 'small', id: 'gx-arq-d' }, A && A.meta_existe ? 'Sin datos del meta de ' + nf + '. ' : 'Fortuna no tiene datos del meta de ' + nf + ' (solo Modern, Standard, Pioneer, Legacy, Pauper y Vintage). ',
      A && A.meta_existe ? h('a', { href: '#/mtg/inventario', 'data-key': 'gx-arq-inv' }, 'Actualiza el meta en Inventario') : null, A && A.meta_existe ? ' para montar un mazo a partir de un arquetipo de torneo.' : null));
    return f;
  }
  f.appendChild(h('p', { class: 'small', id: 'gx-arq-d' }, 'Parte de la lista media del arquetipo en los torneos de los últimos 60 días y la rellena con tus cartas libres (o, con «Incluir cartas que no tengo», como plan de compra) por orden de presencia; lo que no tienes se cambia por la carta de más presencia con el mismo papel y colores. Datos hasta el ' + fechaDia(A.fecha_datos) + '.' +
    (A.viejo ? ' Tienen más de dos semanas: puedes actualizarlos en Inventario.' : '')));
  var opt = function (val, cuerpo, img) {
    return h('li', null, h('label', { class: 'gx-arq' }, h('input', { type: 'radio', name: 'gx-arq', value: val, checked: o.arq === val, 'data-key': 'gx-arq-' + (val || 'ninguno'),
      onchange: function () { o.arq = val; bloquea(!!val); cambio(); announce(val ? 'Arquetipo elegido: ' + val : 'Sin arquetipo: generación normal'); } }), img, cuerpo));
  };
  f.appendChild(h('ul', { class: 'gx-arqs', 'aria-label': 'Arquetipos del meta de ' + nf }, [opt('', h('span', { class: 'gx-at' }, h('b', null, 'Ninguno'), h('small', null, 'Generación normal con las opciones de abajo')), null)].concat(A.arquetipos.map(function (a) {
    return opt(a.nombre, h('span', { class: 'gx-at' }, h('b', { translate: 'no', lang: 'en' }, a.nombre),
      h('small', null, h('span', { class: 'tierb tb-' + a.tier }, 'Tier ' + a.tier), ' ' + pctTxt(a.cuota) + ' del meta · ' + (a.wr != null ? 'winrate ' + pctTxt(a.wr) : 'sin winrate (pocas partidas)')),
      h('small', null, 'Tienes libres ' + a.tienes + ' de ' + a.total + ' cartas')), a.img ? miniRb(a.img) : h('span', { class: 'tc-sin', 'aria-hidden': 'true' }));
  }))));
  return f;
}
function genTier(o, A) {
  var meta = !!(A && A.con_meta);
  if (!meta && o.tier && +o.tier <= 3) o.tier = '';
  var sel = h('select', { id: 'gx-tier', 'data-key': 'gx-tier', 'aria-describedby': 'gx-tier-d', onchange: function (ev) { o.tier = ev.target.value; } },
    [['', 'Sin objetivo'], ['1', 'Tier 1'], ['2', 'Tier 2 o mejor'], ['3', 'Tier 3 o mejor'], ['4', 'Tier 4 o mejor']].map(function (x) {
      return h('option', { value: x[0], selected: o.tier === x[0], disabled: !meta && x[0] && +x[0] <= 3 }, x[1] + (!meta && x[0] && +x[0] <= 3 ? ' (sin meta)' : ''));
    }));
  return h('div', { class: 'gx-f' }, h('label', { for: 'gx-tier' }, 'Tier objetivo: intenta llegar a…'), sel,
    h('p', { class: 'small', id: 'gx-tier-d' }, (meta ? 'Prueba también las listas medias de los arquetipos con tus cartas y se queda con las propuestas que llegan a ese tier estimado (si alguna llega). '
      : 'Los Tiers 1 a 3 necesitan los datos del meta de este formato: actualiza el meta en Inventario. ') + 'Nunca propone mazos de Tier 6 (los que no funcionan).'));
}
function genExtra(run, A) {
  var o = genOpc(), temas = (juegoDe('mtg') || {}).temas || {}, cnt = h('span', { class: 'cnt gx-cnt' }), sesenta = MANDO.indexOf(S.gen.fmt) < 0;
  var cambio = function () { var n = genCuantas(o); cnt.textContent = n ? plural(n, 'opción', 'opciones') : ''; };
  var colores = h('div', { class: 'seg wrapseg', role: 'group', 'aria-labelledby': 'gx-col-l' }, COLG.map(function (x) {
    var b = h('button', { type: 'button', class: 'segb gx-color', 'aria-pressed': String(o.colores.indexOf(x[0]) >= 0), 'data-key': 'gx-col-' + x[0], onclick: function () {
      o.colores = o.colores.indexOf(x[0]) >= 0 ? o.colores.replace(x[0], '') : o.colores + x[0]; b.setAttribute('aria-pressed', String(o.colores.indexOf(x[0]) >= 0)); modo.disabled = !o.colores; cambio();
    } }, h('span', { class: 'pip pip-' + x[0], 'aria-hidden': 'true' }, x[0]), x[1]);
    return b;
  }));
  var modo = h('fieldset', { class: 'gx-modo', disabled: !o.colores }, h('legend', { class: 'sr' }, 'Cómo se usan los colores'), [['maximo', 'Como máximo', 'esos colores o menos'], ['exacto', 'Exactamente', 'todos esos colores']].map(function (m) {
    return h('label', { class: 'radio' }, h('input', { type: 'radio', name: 'gx-modo', value: m[0], checked: o.modo === m[0], 'data-key': 'gx-modo-' + m[0], onchange: function () { o.modo = m[0]; } }), h('span', { class: 'rl' }, h('b', null, m[1]), h('small', null, m[2])));
  }));
  var tema = h('select', { id: 'gx-tema', 'data-key': 'gx-tema', onchange: function (ev) { o.tema = ev.target.value; cambio(); } },
    [h('option', { value: '' }, 'Cualquiera (el generador prueba todos)')].concat(Object.keys(temas).map(function (k) { return h('option', { value: k, selected: o.tema === k }, temas[k]); })));
  var chk = function (k, id, txt, on) { var i = h('input', { type: 'checkbox', id: id, checked: !!o[k], 'data-key': id, onchange: function () { o[k] = i.checked; cambio(); if (on) on(); } }); return h('label', { class: 'check' }, i, h('span', null, txt)); };
  var pres = h('input', { type: 'number', id: 'gx-pres', class: 'inp gx-pres', min: '0', step: '1', inputmode: 'decimal', value: o.presupuesto, disabled: !o.sin_tener, 'aria-describedby': 'gx-pres-d', 'data-key': 'gx-pres',
    oninput: function (ev) { o.presupuesto = ev.target.value; } });
  var piv = genPivote(o, cambio), colF = h('fieldset', { class: 'gx-f' }, h('legend', { id: 'gx-col-l' }, 'Colores'), colores, modo,
    h('p', { class: 'small' }, 'Incoloro solo: un mazo sin colores con Wastes. Sin elegir, prueba las combinaciones de 1 y 2 colores.')), temaF = h('fieldset', { class: 'gx-f' }, h('label', { for: 'gx-tema' }, 'Arquetipo o tema'), tema);
  var nota = h('p', { class: 'small gx-nota', role: 'status' });
  var bloquea = function (si) { piv.disabled = colF.disabled = temaF.disabled = si; nota.textContent = si ? 'Con un arquetipo del meta, las cartas, los colores y el plan salen de su lista media: las cartas obligatorias, los colores y el tema no se usan.' : ''; };
  if (o.arq && !(A && A.con_meta && A.arquetipos.some(function (a) { return a.nombre === o.arq; }))) o.arq = '';   // otro formato: ese arquetipo no está
  var d = h('details', { class: 'gx', open: !!S.gen.abierto || genCuantas(o) > 0, ontoggle: function () { S.gen.abierto = d.open; } },
    h('summary', { 'data-key': 'gx-sum' }, 'Opciones extra', cnt),
    h('fieldset', { class: 'gx-in', disabled: run },
      sesenta ? genArq(o, A, bloquea, cambio) : null, nota,
      piv, colF, temaF,
      sesenta ? genTier(o, A) : null,
      h('fieldset', { class: 'gx-f' }, h('legend', null, 'Qué cartas usar'),
        chk('todas', 'gx-todas', 'Contar también las cartas de mazos construidos'),
        chk('sin_tener', 'gx-sin', 'Incluir cartas que no tengo (el resultado es un plan de compra; prefiere las tuyas)', function () { pres.disabled = !o.sin_tener; }),
        h('div', { class: 'gx-presr' }, h('label', { for: 'gx-pres' }, 'Presupuesto máximo de lo que falta (' + ((juegoDe('mtg') || {}).moneda || 'EUR') + ')'), pres),
        h('p', { class: 'small', id: 'gx-pres-d' }, 'Opcional, solo con «Incluir cartas que no tengo». Las cartas sin precio conocido no entran si pones presupuesto.'))));
  cambio(); bloquea(!!o.arq);
  return d;
}
function viewGen() {
  if (GEN_J[S.juego]) return viewGenJ(GEN_J[S.juego]);
  var g = S.gen; if (!FMT[g.fmt]) g.fmt = 'mod';
  var arqs = MANDO.indexOf(g.fmt) < 0 ? api('/api/generar/arquetipos?formato=' + g.fmt + (genOpc().todas ? '&todas=true' : '')) : Promise.resolve({ ok: true, data: null });
  return Promise.all([api('/api/trabajos/actual'), api('/api/trabajos/ultimo?formato=' + g.fmt), api('/api/mazos'), api('/api/estado'), arqs]).then(function (rs) {
    var pg = h('div', { class: 'page page-gen' });
    pg.appendChild(h('div', { class: 'pagehead' }, h('h1', null, 'Generar mazos nuevos'), h('p', { class: 'lede' }, 'Propone mazos de cualquier formato con las cartas que tienes libres, sin tocar los mazos construidos. Con «Opciones extra» los montas en torno a una carta, unos colores, un tema o un arquetipo del meta, y les pides un tier. Sigue en segundo plano aunque cierres la pestaña.')));
    for (var i = 0; i < rs.length; i++) if (!rs[i].ok) { pg.appendChild(fail(rs[i])); return { el: pg, title: 'Generar mazos' }; }
    D.list = rs[2].data; D.estado = rs[3].data;
    var viva = rs[0].data.trabajo, ult = rs[1].data, run = !!viva, hasInv = !!D.estado.sincronizacion || D.list.mazos.length > 0;
    if (viva && viva.formato !== g.fmt && FMT[viva.formato]) { g.fmt = viva.formato; return viewGen(); }
    var ctrl = h('section', { class: 'panel', 'aria-labelledby': 'gg-t', 'aria-busy': String(run) }, h('h2', { id: 'gg-t' }, 'Nueva generación'));
    var fmt = fmtPicker('gen-fmt', Object.keys(FMT), g.fmt);
    fmt.disabled = run;
    fmt.addEventListener('change', function () { g.fmt = fmt.value; g.cache = false; g.err = null; again(); });
    ctrl.appendChild(fmt);
    ctrl.appendChild(genExtra(run, rs[4].data));
    var o = genOpc();
    ctrl.appendChild(h('p', { class: 'small' }, !hasInv && !o.sin_tener ? 'No hay inventario: no hay cartas libres con las que generar (o marca «Incluir cartas que no tengo»).' : MANDO.indexOf(g.fmt) >= 0 ? 'El comandante también tiene que estar libre (salvo con «Incluir cartas que no tengo»).' : 'Legalidad y banlist: los de la caché de Scryfall de cada carta.'));
    ctrl.appendChild(h('div', { class: 'acts' }, btn(run ? 'Generando…' : 'Generar mazos', { cls: 'primary', icon: 'spark', on: startGen, disabled: run || (!hasInv && !o.sin_tener), key: 'gen' }),
      run ? btn('Cancelar', { icon: 'stop', on: cancelGen(viva.id), key: 'cancel' }) : null,
      run ? h('span', { class: 'small' }, 'Solo se ejecuta un trabajo a la vez.') : null));
    if (run) {
      var frac = viva.total ? viva.hecho / viva.total : 0, pct = Math.round(100 * frac), seg = (Date.now() - Date.parse(viva.inicio)) / 1000;
      var left = frac > 0.05 && isFinite(seg) ? Math.max(1, Math.round(seg * (1 - frac) / frac / 60)) : null;
      ctrl.appendChild(h('div', { class: 'jobbox', role: 'status' }, h('div', { class: 'jobtop' }, h('b', null, 'Generando mazos de ' + fmtName(viva.formato, viva.formato)), h('span', null, pct + ' %' + (left ? ' · quedan ≈ ' + left + ' min' : ' · calculando el tiempo…'))),
        h('div', { class: 'progress', role: 'progressbar', 'aria-label': 'Progreso de la generación', 'aria-valuemin': '0', 'aria-valuemax': String(viva.total || 1), 'aria-valuenow': String(viva.hecho) }, bar(pct)),
        h('p', { class: 'small' }, viva.hecho + ' de ' + viva.total + ' ' + (MANDO.indexOf(viva.formato) >= 0 ? 'comandantes y temas' : 'combinaciones de color y tema'))));
    }
    var t = ult.trabajo;
    if (g.err) ctrl.appendChild(banner('error', 'No se puede generar con estas opciones', g.err));
    if (!run && t && t.estado === 'cancelado') ctrl.appendChild(banner('info', 'Generación cancelada', 'No se ha guardado nada nuevo. Lo anterior sigue como estaba.', [btn('Volver a generar', { on: startGen, icon: 'sync' })]));
    if (!run && t && t.estado === 'fallido') ctrl.appendChild(banner('error', 'El generador ha fallado', (t.error || 'sin detalle') + ' La web sigue funcionando y no se ha guardado ningún resultado parcial.', [btn('Reintentar', { icon: 'sync', on: startGen, key: 'retry-gen' })]));
    pg.appendChild(ctrl);
    var res = h('section', { class: 'panel', 'aria-labelledby': 'gr-t' });
    var ids = {}; ult.mazos.forEach(function (x) { ids[x] = 1; });
    var cards = D.list.mazos.filter(function (m) { return ids[m.id]; });
    res.appendChild(h('h2', { id: 'gr-t' }, 'Mazos propuestos' + (cards.length ? ' · ' + fmtName(g.fmt, g.fmt) : '')));
    if (t && t.estado === 'hecho' && cards.length) {
      res.appendChild(h('p', { class: 'small' }, (g.cache ? 'Resultado guardado de ' : 'Generado ') + fecha(t.fin) + (g.cache ? ': ni el inventario libre ni las opciones han cambiado desde entonces, así que no hace falta volver a generar.' : '. Cada propuesta se ha validado carta a carta (tamaño, copias, legalidad y cartas libres).') +
        (t.error ? ' ' + t.error + '.' : '') + (t.rss_max_kb ? ' Pico de memoria del generador: ' + Math.round(t.rss_max_kb / 1024) + ' MB.' : '')));
      res.appendChild(h('ul', { class: 'gridlist' }, cards.map(genCard)));
    } else if (!run && t && t.estado === 'hecho' && t.error) res.appendChild(banner('warn', 'Sin propuestas', t.error));
    else res.appendChild(empty(run ? 'Trabajando en ello' : 'Aún no hay propuestas de este formato', run ? 'Los resultados aparecerán aquí al terminar.' : 'Elige un formato y pulsa «Generar mazos».', null, 'spark'));
    pg.appendChild(res);
    return { el: pg, title: 'Generar mazos', after: function () { if (run) poll = setInterval(function () { if (!S.busy) again(); }, 2500); } };
  });
}

/* =====================================================================
   VISTA 4 · PRECONS (lista y mazos de mtgjson.com, solo lectura aquí)
   ===================================================================== */
var FMT = { std: 'Standard', pio: 'Pioneer', his: 'Historic', tim: 'Timeless', mod: 'Modern', leg: 'Legacy', vin: 'Vintage', pau: 'Pauper', bra: 'Brawl', com: 'Commander', oat: 'Oathbreaker' };   // lo rehace render() con /api/juegos
function preQuery(q, extra) {
  var p = new URLSearchParams(); ['q', 'tipo', 'set'].forEach(function (k) { if (q.get(k)) p.set(k, q.get(k)); });
  Object.keys(extra || {}).forEach(function (k) { p.set(k, extra[k]); });
  return p.toString();
}
function listaBanner(l) {
  var act = function (txt, key) { return btn(txt, { icon: 'sync', key: key, on: function () {
    announce('Descargando la lista de mazos…');
    post('/api/precons/lista/actualizar').then(function (r) { S.preErr = r.ok ? null : errText(r); if (r.ok) toast(r.data.cambios ? 'Lista actualizada: ' + r.data.n + ' mazos.' : 'La lista sigue igual.'); again(); }); } }); };
  // el fallo de mtgjson.com se queda en la pantalla (no solo en un toast que se va)
  var err = S.preErr ? banner('error', 'No se pudo descargar la lista de mtgjson.com', S.preErr.replace(/\.$/, '') + '. No se ha cambiado nada: prueba más tarde.') : null;
  if (!l.n) { var e = empty('Todavía no hay lista de precons', 'Se descarga de mtgjson.com solo cuando tú lo pides. Son unos cientos de KB.', [act(err ? 'Reintentar la descarga' : 'Descargar lista', 'lista')], 'box'); if (err) e.insertBefore(err, e.lastChild); return e; }
  return h('div', null, h('p', { class: 'small' }, (l.caducada ? 'Lista de hace ' + l.dias + ' días: conviene actualizarla. ' : 'Lista de ' + fecha(l.descargada) + '. '), ' ', act('Actualizar lista', 'lista')), err);
}
function preResultado(x) {
  var det = [x.code, x.tipo, x.lanzamiento].filter(Boolean).join(' · ');
  return h('li', { class: 'gcard' }, h('div', { class: 'gc-head' }, h('h3', { translate: 'no' }, h('a', { href: '#/mtg/precons/' + encodeURIComponent(x.file_name), 'data-key': 'pre-' + x.file_name }, x.nombre))),
    h('p', { class: 'rs' }, det), x.comandantes.length ? h('p', { class: 'rs', translate: 'no' }, x.comandantes.join(' / ')) : null,
    h('div', { class: 'tags' }, x.indexado ? tag('Indexado', 't-ok', 'check') : tag('Sin indexar', 't-mute'),
      x.coincide === 'comandante' ? tag('Coincide por comandante', 't-mute') : x.coincide === 'carta' ? tag('Coincide por una carta del mazo', 't-mute') : null));
}
function indicePanel(ix, q, hayLista) {
  var p = h('section', { class: 'panel', 'aria-labelledby': 'ix-t' }, h('h2', { id: 'ix-t' }, 'Búsqueda por comandante o carta'),
    h('p', { class: 'small' }, 'Para buscar por comandante o por cualquier carta hay que indexar los mazos (se descargan de uno en uno, 1 por segundo, solo cuando lo pides). Indexados: ' + ix.indexados + ' de ' + ix.catalogo + '.'));
  var corriendo = ix.estado === 'corriendo';
  var acts = h('div', { class: 'acts' });
  if (corriendo) {
    p.appendChild(h('div', { class: 'progress', role: 'progressbar', 'aria-valuemin': '0', 'aria-valuemax': String(ix.total), 'aria-valuenow': String(ix.hecho), 'aria-label': 'Indexando mazos' }, bar(ix.total ? 100 * ix.hecho / ix.total : 0)));
    p.appendChild(h('p', { class: 'small', 'aria-live': 'polite' }, 'Indexando ' + ix.hecho + ' de ' + ix.total + (ix.actual ? ' · ' + ix.actual : '')));
    acts.appendChild(btn('Cancelar', { icon: 'stop', on: function () { post('/api/precons/indice/cancelar').then(again); }, key: 'ix-cancel' }));
  } else {
    if (ix.estado === 'abortado') p.appendChild(banner('error', 'La indexación se detuvo', ix.error));
    else if (ix.estado === 'cancelado') p.appendChild(banner('info', 'Indexación cancelada', 'Lo indexado hasta ahora se conserva.'));
    else if (ix.errores && ix.errores.length) p.appendChild(banner('warn', plural(ix.errores.length, 'mazo no se pudo indexar', 'mazos no se pudieron indexar'), ix.errores.slice(0, 3).join(' · ')));
    var go = function (cuerpo, msg) { return function () { post('/api/precons/indice', cuerpo).then(function (r) { toast(r.ok ? (r.data.nada_que_indexar ? 'Ya está todo indexado.' : msg) : errText(r)); again(); }); }; };
    if (hayLista) {
      if (q.get('set')) acts.appendChild(btn('Indexar el set ' + q.get('set'), { icon: 'plus', on: go({ alcance: 'set', code: q.get('set') }, 'Indexando el set…'), key: 'ix-set' }));
      acts.appendChild(btn('Indexar todos los Commander (' + ix.commander_total + ', unos 4 min)', { icon: 'plus', on: go({ alcance: 'commander' }, 'Indexando los Commander…'), key: 'ix-com' }));
    }
  }
  p.appendChild(acts); return p;
}
function viewPrecons(r) {
  if (S.juego === 'riftbound') return r.id ? viewPreconRb(r.id) : viewPreconsRb();
  if (r.id) return viewPrecon(r.id);
  var q = r.q, lim = Number(q.get('n')) || 30;
  return Promise.all([api('/api/precons?' + preQuery(q, { limite: String(lim) })), api('/api/precons/indice'), api('/api/estado'), api('/api/precons/escritura'), api('/api/precons/operaciones')]).then(function (rs) {
    var pg = h('div', { class: 'page page-pre' }); D.escr = rs[3].ok ? rs[3].data : null;
    pg.appendChild(h('div', { class: 'pagehead' }, h('h1', null, 'Precons'), h('p', { class: 'lede' }, 'Busca mazos preconstruidos de mtgjson.com y mira cuáles ya tienes. Los nombres de carta están en inglés.')));
    if (rs[2].ok) D.estado = rs[2].data;
    if (!rs[0].ok) { pg.appendChild(fail(rs[0])); return { el: pg, title: 'Precons' }; }
    var d = rs[0].data, ix = rs[1].ok ? rs[1].data : null;
    add(pg, escrBanner());
    pg.appendChild(listaBanner(d.lista));
    if (!d.lista.n) return { el: pg, title: 'Precons' };
    var form = h('form', { class: 'searchrow', role: 'search', onsubmit: function (ev) {
      ev.preventDefault(); var f = ev.target, p = new URLSearchParams();
      [['q', f.q.value.trim()], ['tipo', f.tipo.value], ['set', f.set.value]].forEach(function (x) { if (x[1]) p.set(x[0], x[1]); });
      location.hash = '#/mtg/precons' + (p.toString() ? '?' + p.toString() : '');
    } },
      h('label', { class: 'sr', for: 'prq' }, 'Buscar por nombre, set, comandante o carta'), h('span', { class: 'sicon' }, ic('search')),
      h('input', { type: 'search', id: 'prq', name: 'q', class: 'inp', maxlength: '100', autocomplete: 'off', placeholder: 'Nombre, set, comandante o carta…', value: q.get('q') || '', 'data-key': 'prq' }),
      h('label', { class: 'sortsel' }, 'Tipo ', h('select', { name: 'tipo', 'data-key': 'prtipo' }, h('option', { value: '' }, 'Todos los jugables'),
        d.tipos.map(function (t) { return h('option', { value: t.tipo, selected: q.get('tipo') === t.tipo }, t.tipo + ' (' + t.n + ')'); }))),
      h('label', { class: 'sortsel' }, 'Set ', h('select', { name: 'set', 'data-key': 'prset' }, h('option', { value: '' }, 'Todos'),
        d.sets.map(function (s) { return h('option', { value: s, selected: (q.get('set') || '').toUpperCase() === s }, s); }))),
      btn('Buscar', { cls: 'primary', icon: 'search', key: 'prgo' }));
    form.lastChild.type = 'submit';
    pg.appendChild(form);
    pg.appendChild(h('p', { class: 'listmeta' }, h('span', { id: 'precount', 'aria-live': 'polite' }, plural(d.total, 'mazo', 'mazos'))));
    if (d.total === 0 && q.get('q') && d.sin_indexar) pg.appendChild(banner('info', 'Sin resultados en la lista', plural(d.sin_indexar, 'mazo sin indexar', 'mazos sin indexar') + ': la búsqueda por comandante o carta no los ve. Indexa más abajo.'));
    pg.appendChild(d.total ? h('ul', { class: 'gridlist', 'aria-label': 'Resultados' }, d.filas.map(preResultado))
      : empty('Ningún precon coincide', 'Prueba con otro nombre, quita el filtro de tipo o set, o indexa los mazos para buscar por comandante.', null, 'search'));
    if (d.total > d.filas.length) pg.appendChild(h('div', { class: 'more' }, h('span', null, 'Mostrando ' + d.filas.length + ' de ' + d.total),
      btn('Mostrar 30 más', { key: 'prmore', on: function () { location.hash = '#/mtg/precons?' + preQuery(q, { n: String(lim + 30) }); } })));
    if (ix) pg.appendChild(indicePanel(ix, q, true));
    if (rs[4].ok) add(pg, opsPanel(rs[4].data.operaciones));
    return { el: pg, title: 'Precons', after: function () { if (ix && ix.estado === 'corriendo') poll = setInterval(function () { api('/api/precons/indice').then(function (x) { if (x.ok && x.data.estado !== 'corriendo') again(); }); }, 2000); } };
  });
}
function colText(cs) { return cs.map(function (c) { return nomCol(c.nombre) + ' (' + c.copias + ')'; }).join(', '); }
function preLinea(x) {
  var sub = x.tengo ? 'tengo ' + x.tengo + (x.exacta ? '' : ' (otra impresión)') + ' · ' + colText(x.colecciones) : (x.basica ? 'básica' : 'no la tienes');
  return h('li', { class: 'pl' + (x.tengo || x.basica ? '' : ' falta') }, h('b', null, x.n + '×'), ' ', h('span', { translate: 'no', lang: 'en' }, x.nombre),
    x.foil ? tag(x.etched ? 'Grabada' : 'Foil', 't-mute') : null, h('small', { class: 'sub' }, ' ' + x.set.toUpperCase() + ' ' + x.num + ' · ' + sub));
}
function dlgConfirm(titulo, texto, etiqueta, fn, cls) {
  var dlg = document.getElementById('dlg'); dlg.textContent = '';
  dlg.appendChild(h('form', { method: 'dialog', class: 'dlg-in' }, h('h2', { id: 'dlg-t' }, titulo), h('p', { id: 'dlg-d' }, texto),
    h('div', { class: 'acts dlg-acts' }, h('button', { class: 'btn', value: 'cancel', autofocus: true, 'data-key': 'dlg-cancel' }, 'Cancelar'),
      h('button', { class: 'btn ' + (cls || 'primary'), type: 'button', onclick: function () { dlg.close('ok'); fn(); } }, etiqueta))));
  dlg.setAttribute('aria-labelledby', 'dlg-t'); dlg.setAttribute('aria-describedby', 'dlg-d'); dlg.showModal();
}
function opResultado(r, dlg, out) {
  /* Muestra el desenlace de confirmar/reanudar/deshacer dentro del diálogo, con Reanudar/Deshacer si quedó a medias. */
  out.textContent = '';
  var o = r.data && r.data.operacion;
  if (r.ok) { dlg.close('ok');
    if (r.data.mazo) location.hash = '#/mtg/mazos/' + encodeURIComponent(r.data.mazo.id); else again();
    toast(r.data.operacion.estado === 'deshecha' ? 'Operación deshecha.' : 'Añadido a Precons y mazo creado.'); announce('Operación terminada'); return; }
  var acts = [];
  if (o && o.estado === 'parcial') {
    acts.push(btn('Reanudar', { icon: 'sync', key: 'op-resume', on: function () { opEjecutar('/api/precons/operaciones/' + o.id + '/reanudar', {}, dlg, out); } }));
    acts.push(btn('Deshacer', { cls: 'warn', key: 'op-undo', on: function () { opEjecutar('/api/precons/operaciones/' + o.id + '/deshacer', {}, dlg, out); } }));
  }
  out.appendChild(banner('error', 'No se completó', errText(r), acts));
}
function opEjecutar(path, body, dlg, out, id) {
  out.textContent = ''; var p = h('p', { class: 'small', role: 'status' }, 'Escribiendo en GatheRs…'); out.appendChild(p);
  var timer = null;
  function sondear(i) { api('/api/precons/operaciones/' + i).then(function (x) { if (x.ok && p.isConnected) p.textContent = 'Escribiendo en Precons: ' + x.data.hechas + ' de ' + x.data.filas + ' filas'; }); }
  if (id) timer = setInterval(function () { sondear(id); }, 800);
  return post(path, body).then(function (r) { if (timer) clearInterval(timer); opResultado(r, dlg, out); });
}
function openEscritura(plan, f, conflicto) {
  var dlg = document.getElementById('dlg'); dlg.textContent = ''; var out = h('div', { 'aria-live': 'polite' });
  var filas = plan.lineas.map(function (x) {
    return h('tr', null, h('td', { translate: 'no' }, x.nombre), h('td', null, x.set.toUpperCase() + ' ' + x.num), h('td', { class: 'num' }, x.q), h('td', { class: 'num' }, x.fo),
      h('td', { class: 'num' }, x.previo_q + x.previo_f ? x.previo_q + ' + ' + x.previo_f + ' foil' : '–'));
  });
  var donde = plan.destino === 'interno' ? 'Fortuna' : 'GatheRs';
  var go = h('button', { class: 'btn primary', type: 'button', 'data-key': 'dlg-go' }, ic('upload'), 'Confirmar y escribir en ' + donde);
  go.addEventListener('click', function () {
    go.disabled = true;
    opEjecutar('/api/precons/confirmar', { token: plan.token, confirmar: !!conflicto }, dlg, out, plan.id).then(function () { go.disabled = false; });
  });
  dlg.appendChild(h('form', { method: 'dialog', class: 'dlg-in wide' },
    h('h2', { id: 'dlg-t' }, 'Añadir «' + plan.nombre + '» a ' + donde),
    h('p', { id: 'dlg-d' }, 'Se escribirán exactamente estas filas en la colección Precons de ' + donde + ' (' + plural(plan.totales.filas, 'fila', 'filas') + ', ' + plan.totales.copias + ' copias) y se creará el mazo en Fortuna' + (plan.marcar_construido ? ' marcado como construido' : '') + '. Se puede deshacer.'),
    plan.avisos.length ? h('ul', { class: 'small' }, plan.avisos.map(function (a) { return h('li', null, a); })) : null,
    h('div', { class: 'dlg-list' }, h('table', { class: 'tbl' }, h('caption', { class: 'sr' }, 'Filas que se escribirán en ' + donde),
      h('thead', null, h('tr', null, ['Carta', 'Impresión', 'Cantidad', 'Foil', 'Ya en Precons'].map(function (x) { return h('th', { scope: 'col' }, x); }))), h('tbody', null, filas))),
    out, h('div', { class: 'acts dlg-acts' }, h('button', { class: 'btn', value: 'cancel', autofocus: true, 'data-key': 'dlg-cancel' }, 'Cancelar'), go)));
  dlg.setAttribute('aria-labelledby', 'dlg-t'); dlg.setAttribute('aria-describedby', 'dlg-d'); dlg.showModal();
}
function crearPanel(f) {
  var L = f.legalidad, fmts = L ? L.legal_en.concat(['otro']) : Object.keys(FMT).concat(['otro']), E = D.escr || { activa: false, destino: null };
  var donde = E.destino === 'interno' ? 'Fortuna' : 'GatheRs';
  var sel = fmtPicker('cr-fmt', fmts, f.total === 100 && fmts.indexOf('com') >= 0 ? 'com' : fmts[0], 'Otro (sin formato)');
  var cb = h('input', { type: 'checkbox', id: 'cr-built', checked: true, 'data-key': 'cr-built' }), cp = h('input', { type: 'checkbox', id: 'cr-copia', 'data-key': 'cr-copia' });
  var hayLado = f.lineas.some(function (x) { return x.zona === 'side'; });
  var sb = h('input', { type: 'checkbox', id: 'cr-side', checked: true, 'data-key': 'cr-side' });
  var out = h('div', { 'aria-live': 'polite' });
  function crear(confirmar) {
    post('/api/precons/' + encodeURIComponent(f.file_name) + '/crear', { formato: sel.value, marcar_construido: cb.checked, otra_copia: cp.checked, confirmar: !!confirmar }).then(function (r) {
      out.textContent = '';
      if (r.status === 409 && r.data && r.data.disputadas) {
        out.appendChild(banner('warn', plural(r.data.disputadas.length, 'carta en conflicto', 'cartas en conflicto'), 'Marcarlo como construido dejaría mazos «inconsistente»: ' + r.data.disputadas.slice(0, 8).map(function (x) { return x.nombre + ' (necesito ' + x.necesito + ', libres ' + x.libres + ')'; }).join('; ') + '.',
          [btn('Crear y marcar igualmente', { cls: 'warn', on: function () { crear(true); }, key: 'cr-force' })])); return;
      }
      if (!r.ok) { out.appendChild(banner('error', 'No se pudo crear el mazo', errText(r))); return; }
      location.hash = '#/mtg/mazos/' + encodeURIComponent(r.data.id); toast('Mazo creado en Fortuna.'); announce('Mazo creado');
    });
  }
  function previa() {
    out.textContent = '';
    post('/api/precons/' + encodeURIComponent(f.file_name) + '/vista-previa', { modo: 'gathers_y_mazo', formato: sel.value, marcar_construido: cb.checked, otra_copia: cp.checked, incluir_banquillo: sb.checked }).then(function (r) {
      if (!r.ok) { out.appendChild(banner('error', 'No se pudo preparar la escritura', errText(r))); return; }
      openEscritura(r.data, f);
    });
  }
  return h('section', { class: 'panel', 'aria-labelledby': 'cr-t' }, h('h2', { id: 'cr-t' }, 'Añadir a mi colección'),
    h('p', { class: 'small' }, 'Puedes crear solo el mazo en Fortuna, o además escribir sus cartas en la colección Precons de ' + donde + ' (con vista previa y «Deshacer»).'),
    sel,
    h('label', { class: 'check' }, cb, 'Marcar como construido (descuenta sus copias de las libres)'),
    h('label', { class: 'check' }, cp, 'Es otra copia del mismo mazo'),
    hayLado ? h('label', { class: 'check' }, sb, 'Incluir el banquillo al escribir en Precons (nunca cuenta en el mazo)') : null,
    f.sin_verificar ? h('p', { class: 'small' }, 'Hay nombres sin verificar contra Scryfall: no conviene marcarlo como construido.') : null,
    h('div', { class: 'acts' },
      btn('Añadir a Precons y crear mazo…', { cls: 'primary', icon: 'upload', disabled: !E.destino, on: previa, key: 'cr-gathers' }),
      btn('Solo crear el mazo en Fortuna', { icon: 'plus', on: function () { crear(false); }, key: 'cr-go' })),
    E.motivo ? h('p', { class: 'small' }, E.motivo) : null, out);
}
function opsPanel(ops) {
  if (!ops.length) return null;
  var p = h('section', { class: 'panel', 'aria-labelledby': 'ops-t' }, h('h2', { id: 'ops-t' }, 'Operaciones en Precons'));
  var EST = { hecha: 'Hecha', parcial: 'A medias', deshecha: 'Deshecha', fallida: 'Fallida', aplicando: 'Aplicándose', deshaciendo: 'Deshaciéndose' };
  var fila = function (o) {
    var acts = [];
    var run = function (path, tit, txt, et) { return btn(et, { cls: path.indexOf('deshacer') >= 0 ? 'warn' : '', key: 'op-' + o.id + '-' + et, on: function () { dlgConfirm(tit, txt, et, function () {
      post(path, {}).then(function (r) { toast(r.ok ? 'Hecho.' : errText(r)); again(); }); }, path.indexOf('deshacer') >= 0 ? 'warn' : 'primary'); } }); };
    if (o.estado === 'parcial') acts.push(run('/api/precons/operaciones/' + o.id + '/reanudar', 'Reanudar la operación ' + o.id, 'Vuelve a aplicar las filas que faltan; las que ya están no se repiten.', 'Reanudar'));
    if (o.estado === 'hecha' || o.estado === 'parcial') acts.push(run('/api/precons/operaciones/' + o.id + '/deshacer', 'Deshacer la operación ' + o.id, 'Devuelve a Precons exactamente lo que había antes de esta operación. El mazo creado en Fortuna se queda (elimínalo aparte si no lo quieres).' + (o.mazo_construido ? ' ATENCIÓN: ese mazo está marcado como construido; al quitar sus cartas pasará a «inconsistente» hasta que lo desmarques o las repongas.' : ''), 'Deshacer'));
    return h('li', null, h('b', { translate: 'no' }, o.nombre || o.file_name), ' ', tag(EST[o.estado] || o.estado, o.estado === 'hecha' ? 't-ok' : o.estado === 'parcial' ? 't-warn' : 't-mute'),
      h('span', { class: 'small' }, ' ' + o.filas + ' filas · ' + o.copias + ' copias · ' + fecha(o.creado) + (o.error ? ' · ' + o.error : '')), acts.length ? h('div', { class: 'acts' }, acts) : null);
  };
  p.appendChild(h('ul', { class: 'oplist' }, ops.slice(0, 3).map(fila)));
  if (ops.length > 3) p.appendChild(h('details', { class: 'howto' }, h('summary', null, 'Ver ' + (ops.length - 3) + ' operaciones anteriores'), h('ul', { class: 'oplist' }, ops.slice(3).map(fila))));
  return p;
}
function escrBanner() {
  var E = D.escr;
  return !E || E.activa ? null
    : banner('info', 'Precons se guarda en Fortuna', 'La escritura en GatheRs está apagada: al añadir un precon, sus cartas van a tu colección «Precons» de Fortuna (con «Deshacer»).');
}
function viewPrecon(fn) {
  return Promise.all([api('/api/precons/' + encodeURIComponent(fn)), api('/api/precons/escritura')]).then(function (rs) {
    var r = rs[0]; D.escr = rs[1].ok ? rs[1].data : null;
    var pg = h('div', { class: 'page page-pre' });
    if (!r.ok) {
      pg.appendChild(h('h1', null, 'Precon'));
      pg.appendChild(r.status === 404 ? empty('No está en la lista', 'Descarga o actualiza la lista de precons.', [btn('Volver a Precons', { href: '#/mtg/precons', cls: 'primary', icon: 'back' })], 'search')
        : banner('error', 'No se pudo cargar el mazo', errText(r), [btn('Reintentar', { icon: 'sync', on: again }), btn('Volver', { href: '#/mtg/precons', icon: 'back' })]));
      return { el: pg, title: 'Precon' };
    }
    var f = r.data, L = f.legalidad;
    pg.appendChild(h('a', { class: 'back', href: '#/mtg/precons', 'data-key': 'back' }, ic('back'), 'Precons'));
    pg.appendChild(h('div', { class: 'pagehead' }, h('h1', { translate: 'no' }, f.nombre),
      h('p', { class: 'lede' }, [f.code, f.tipo, f.lanzamiento, f.total + ' cartas'].filter(Boolean).join(' · ') + (f.comandantes.length ? ' · Comandante: ' + f.comandantes.join(' / ') : ''))));
    add(pg, escrBanner());
    if (f.aviso_scryfall) pg.appendChild(banner('warn', 'Sin datos de Scryfall', f.aviso_scryfall, [btn('Reintentar', { icon: 'sync', on: again, key: 'retry' })]));
    var tg = h('div', { class: 'tags' });
    if (L) {
      var min = Math.min.apply(null, Object.keys(L.bloqueantes).map(function (k) { return L.bloqueantes[k].length; }).concat([Infinity]));
      tg.appendChild(L.legal_en.length ? tag('Legal en: ' + L.legal_en.map(function (k) { return FMT[k]; }).join(', '), 't-ok', 'check')
        : tag(min === Infinity ? 'No encaja en ningún formato por tamaño' : 'No legal en ninguno: ' + plural(min, 'carta lo impide', 'cartas lo impiden'), 't-bad', 'block'));
    } else tg.appendChild(tag('Legalidad sin datos: reintenta', 't-mute', 'info'));
    tg.appendChild(tag(f.resumen.texto, 't-mute'));
    pg.appendChild(tg);
    if (f.resumen.aviso) pg.appendChild(banner('warn', 'Parece que ya lo tienes', f.resumen.aviso));
    if (f.mazos_creados.length) pg.appendChild(h('p', { class: 'small' }, 'Ya creado en Fortuna: ', f.mazos_creados.map(function (id) { return h('a', { href: '#/mtg/mazos/' + encodeURIComponent(id) }, id); })));
    pg.appendChild(crearPanel(f));
    pg.appendChild(dvBarra(curva(f.lineas.filter(function (x) { return x.zona === 'main' && !/\bLand\b/.test(x.tl || ''); }).map(function (x) { return [cmcDe(x.mc), x.n]; }), 'maná')));
    [['commander', 'Comandante'], ['main', 'Mazo'], ['side', 'Banquillo']].forEach(function (z) {
      var ls = f.lineas.filter(function (x) { return x.zona === z[0]; }); if (!ls.length) return;
      pg.appendChild(h('section', { class: 'panel', 'aria-labelledby': 'z-' + z[0] }, h('h2', { id: 'z-' + z[0] }, z[1] + ' · ' + ls.reduce(function (a, x) { return a + x.n; }, 0) + ' cartas'),
        dvVista() === 'rejilla' ? dvGrid(ls.map(function (x) { return { n: x.n, nombre: x.nombre, img: x.img, lang: 'en', falta: x.tengo || x.basica ? null : 'No la tienes' }; })) : h('ul', { class: 'plist' }, ls.map(preLinea))));
    });
    return { el: pg, title: f.nombre };
  });
}

/* =====================================================================
   RIFTBOUND · precons oficiales (solo lectura) y generador (propuesta sin guardar)
   ===================================================================== */
var ZONAS_RB = [['leyenda', 'Leyenda'], ['mazo', 'Mazo'], ['campos', 'Campos de batalla'], ['runas', 'Runas']];
function miniRb(url) {
  if (!url) return null;
  var m = h('img', { class: 'imini', src: url, alt: '', width: '488', height: '680', loading: 'lazy', decoding: 'async', referrerpolicy: 'no-referrer' });
  m.addEventListener('error', function () { m.remove(); });
  return m;
}
function zonasRb(pg, lineas, conTengo, zonas) {
  var lang = S.juego === 'pokemon' ? null : 'en';
  pg.appendChild(dvBarra(curva(lineas.filter(function (x) { return x.zona === 'mazo'; }).map(function (x) { return [x.en == null ? null : x.en, x.n]; }), 'energía')));
  var caja = dvVista() === 'rejilla' ? pg.appendChild(h('div', { class: 'dvzonas' })) : pg;   // en rejilla, las zonas pequeñas comparten fila
  (zonas || ZONAS_RB).forEach(function (z) {
    var ls = lineas.filter(function (x) { return x.zona === z[0]; }); if (!ls.length) return;
    caja.appendChild(h('section', { class: 'panel zona-' + z[0], 'aria-labelledby': 'z-' + z[0] }, h('h2', { id: 'z-' + z[0] }, z[1] + ' · ' + ls.reduce(function (a, x) { return a + x.n; }, 0)),
      dvVista() === 'rejilla' ? dvGrid(ls.map(function (x) { return { n: x.n, nombre: x.nombre, img: x.img, impresion_id: x.impresion_id, key: 'foto-' + z[0] + '|' + x.impresion_id, lang: lang,
        falta: conTengo && !x.tengo && !x.basica ? 'No la tienes' : null }; })) :
      h('ul', { class: 'plist' }, ls.map(function (x) {
        var sub = !conTengo ? (x.en != null ? 'energía ' + x.en : '') : x.basica ? 'runa: ilimitada' : x.tengo ? 'tengo ' + x.tengo : 'no la tienes';
        return h('li', { class: 'pl' + (conTengo && !x.tengo && !x.basica ? ' falta' : '') }, fotoZoom(x.nombre, x, 'foto-' + z[0] + '|' + x.impresion_id) || miniRb(x.img), h('b', null, x.n + '×'), ' ', h('span', { translate: 'no', lang: S.juego === 'pokemon' ? null : 'en' }, x.nombre),
          sub ? h('small', { class: 'sub' }, ' ' + sub) : null);
      }))));
  });
}
function avisosRb(pg, d) {
  if (d.errores && d.errores.length) pg.appendChild(banner('error', 'No cumple las reglas de construcción', d.errores.join(' · ')));
  if (d.avisos && d.avisos.length) pg.appendChild(banner('warn', 'Avisos', d.avisos.join(' · ')));
}
function tienesRb(x) {   // Q4: barra de lo que tienes, sin estado rojo; «Lo tienes todo» solo si está completo
  var t = x.resumen, pct = t.total ? Math.round(100 * t.tengo / t.total) : 0;
  return h('div', { class: 'avail tienes' }, h('span', { class: 'rbar', role: 'img', 'aria-label': 'Tienes ' + t.tengo + ' de ' + t.total + ' cartas' }, bar(pct)),
    h('span', { class: 'rpct' }, t.tengo >= t.total ? 'Lo tienes todo: ' + t.tengo + '/' + t.total : 'Tienes ' + t.tengo + '/' + t.total + ' cartas · las runas no cuentan'));
}
function viewPreconsRb() {
  return api('/api/riftbound/precons').then(function (r) {
    var pg = h('div', { class: 'page page-pre' });
    pg.appendChild(h('div', { class: 'pagehead' }, h('h1', null, 'Precons'), h('p', { class: 'lede' }, 'Mazos oficiales de Riftbound y cuántas cartas tienes de cada uno. Las runas básicas no cuentan: son ilimitadas.')));
    if (!r.ok) { pg.appendChild(fail(r)); return { el: pg, title: 'Precons' }; }
    var ps = r.data.precons;
    pg.appendChild(ps.length ? h('ul', { class: 'gridlist', 'aria-label': 'Precons' }, ps.map(function (x) {
      return h('li', { class: 'gcard' }, h('div', { class: 'gc-head' }, miniRb(x.img), h('h3', { translate: 'no' }, h('a', { href: '#/riftbound/precons/' + encodeURIComponent(x.id), 'data-key': 'rbp-' + x.id }, x.nombre))),
        h('p', { class: 'rs', translate: 'no' }, x.leyenda),
        tienesRb(x), x.avisos.length ? h('div', { class: 'tags' }, tag(plural(x.avisos.length, 'aviso', 'avisos'), 't-mute', 'info')) : null);
    })) : empty('No hay precons', 'Falta el fichero datos/riftbound_precons.json.', null, 'box'));
    return { el: pg, title: 'Precons' };
  });
}
function viewPreconRb(id) {
  return api('/api/riftbound/precons/' + encodeURIComponent(id)).then(function (r) {
    var pg = h('div', { class: 'page page-pre' });
    pg.appendChild(h('a', { class: 'back', href: '#/riftbound/precons', 'data-key': 'back' }, ic('back'), 'Precons'));
    if (!r.ok) { pg.appendChild(h('h1', null, 'Precon')); pg.appendChild(r.status === 404 ? empty('No existe ese precon', '', null, 'search') : fail(r)); return { el: pg, title: 'Precon' }; }
    var f = r.data;
    pg.appendChild(h('div', { class: 'pagehead' }, h('h1', { translate: 'no' }, f.nombre), h('p', { class: 'lede', translate: 'no' }, 'Leyenda: ' + f.leyenda)));
    pg.appendChild(tienesRb(f));
    avisosRb(pg, f);
    if (f.falta.length) pg.appendChild(h('p', { class: 'small' }, 'Te falta: ' + f.falta.map(function (x) { return (x.necesito - x.libres) + '× ' + x.nombre; }).join(', ')));
    var url = '/api/riftbound/precons/' + encodeURIComponent(f.id) + '/guardar';
    var ver = f.mazo ? btn('Ver mi mazo', { href: aMazos(f.montado ? 'mazos' : 'posibles', f.mazo), key: 'rb-ver', cls: f.montado ? 'primary' : '' }) : null;
    pg.appendChild(h('div', { class: 'acts' },   // «Tengo este mazo» = lo tienes montado: cartas, Mis mazos y construido en un paso
      f.montado ? ver : btn('Tengo este mazo', { cls: 'primary', icon: 'plus', key: 'rb-tengo', on: function () { openTengoRb(f, true); } }),
      f.montado ? btn('Añadir otra copia del mazo', { icon: 'plus', key: 'rb-otra', on: function () { openTengoRb(f, false); } })
        : ver || btn('Guardar como posible mazo', { icon: 'deck', key: 'rb-guardar', on: function () { guardarRb(url, false); } }),
      !f.montado && f.estado === 'construible' ? btn('Ya están en mi colección: marcar como construido', { icon: 'built', key: 'rb-construir', on: function () { guardarRb(url, true); } }) : null));
    zonasRb(pg, f.lineas, true);
    return { el: pg, title: f.nombre };
  });
}
/* «Guardar como posible mazo» de un precon o de la propuesta de Generar (y, si se pide, marcarlo construido, con el mismo aviso de conflicto que Magic) */
function guardarRb(url, construir, cuerpo) {
  post(url, cuerpo).then(function (r) {
    if (!r.ok) return toast('No se pudo guardar: ' + errText(r) + (r.data && r.data.sin_resolver ? ': ' + r.data.sin_resolver.join(', ') : ''));
    location.hash = aMazos(construir ? 'mazos' : 'posibles', r.data.id);
    if (construir) build(r.data); else toast('«' + r.data.corto + '» guardado en Posibles mazos.');
  });
}
/* ficha de un mazo guardado de Riftbound: estado, validación, qué falta y sus zonas con lo que tienes libre */
function fichaRb(d) {
  var e = d.estado, art = h('article', { class: 'ficha st-' + e, 'aria-labelledby': 'ft-' + d.id }), pct = d.total ? Math.round(100 * d.ok / d.total) : 0;
  var cuerpo = h('div', { class: 'f-body' });
  avisosRb(cuerpo, d);
  add(cuerpo, resumenRb(d));
  zonasRb(cuerpo, d.lineas, true);   // copias que tienes; las libres y en qué mazos están, en «Qué te falta»
  add(art, [h('header', { class: 'f-head' }, volverA(d),
      h('div', { class: 'dtitle' }, h('h1', { id: 'ft-' + d.id, translate: 'no' }, d.t), renombrarBtn(d)), h('div', { class: 'theme' }, origenDe(d) ? origenDe(d) + ' · ' : null, h('span', { translate: 'no' }, 'Leyenda: ' + d.leyenda)),
      h('div', { class: 'tags' }, tag(d.o === 'generado' ? 'Generado con tus cartas' : 'Precon de Riftbound', 't-mute'), d.errores.length ? tag('No cumple las reglas', 't-bad', 'warn') : tag('Cumple las reglas de construcción', 't-ok', 'check'))),
    h('div', { class: 'f-side' },
      h('section', { class: 'f-status st-' + e, 'aria-labelledby': 'fs-' + d.id }, h('h2', { id: 'fs-' + d.id, class: 'sr' }, 'Estado del mazo'), badge(e, true), h('p', null, explain(d)),
        h('div', { class: 'avail' }, h('span', { class: 'rbar', role: 'img', 'aria-label': d.ok + ' de ' + d.total + ' cartas disponibles' }, bar(pct)), h('span', { class: 'rpct' }, d.ok + ' de ' + d.total + ' cartas disponibles (runas ilimitadas)'))),
      h('div', { class: 'acts f-acts' },
        d.built ? btn('Desmarcar como construido', { icon: 'x', on: function () { unbuild(d); }, key: 'build' }) : btn('Marcar como construido', { cls: 'primary', icon: 'built', on: function () { build(d); }, key: 'build' }),
        btn(d.fav ? 'Es favorito' : 'Marcar favorito', { icon: 'star', pressed: String(d.fav), on: function () { post('/api/mazos/' + encodeURIComponent(d.id) + '/favorito', { valor: !d.fav }).then(again); }, key: 'fav-' + d.id }),
        d.o === 'generado' ? null : btn('Ver el precon', { href: '#/riftbound/precons/' + encodeURIComponent(d.precon), key: 'rb-precon' }),
        btn('Editar una copia', { icon: 'edit', on: duplicarMazo(d), key: 'dup' }), portadaBtn(d)),
      faltaList(d)),
    cuerpo]);
  cuerpo.appendChild(h('div', { class: 'f-danger' }, h('button', { class: 'btn danger', type: 'button', 'aria-disabled': d.built ? 'true' : null, 'aria-describedby': d.built ? 'del-why-' + d.id : null, 'data-key': 'del',
    onclick: function () { if (!d.built) openBorrar(d); } }, ic('trash'), 'Eliminar mazo'), d.built ? h('p', { class: 'small', id: 'del-why-' + d.id }, 'Desmárcalo como construido para poder eliminarlo.') : null));
  return art;
}
/* =====================================================================
   CONSTRUCTOR · planes de mazo (origen manual) de Magic y Riftbound: se montan sin tener las cartas; cada cambio se guarda al momento
   ===================================================================== */
var ZONAS_PLAN = { mtg: [['cmd', 'Comandante'], ['main', 'Principal'], ['side', 'Banquillo']], riftbound: ZONAS_RB };
var DOM_RB = [['Fury', 'Furia'], ['Calm', 'Calma'], ['Mind', 'Mente'], ['Body', 'Cuerpo'], ['Chaos', 'Caos'], ['Order', 'Orden']];
var FILTROS_PLAN = {
  mtg: { color: [['', 'Todos'], ['W', 'Blanco'], ['U', 'Azul'], ['B', 'Negro'], ['R', 'Rojo'], ['G', 'Verde'], ['C', 'Incoloro']], colorL: 'Color',
    tipo: [['', 'Todos'], ['Creature', 'Criatura'], ['Instant', 'Instantáneo'], ['Sorcery', 'Conjuro'], ['Artifact', 'Artefacto'], ['Enchantment', 'Encantamiento'], ['Planeswalker', 'Planeswalker'], ['Land', 'Tierra'], ['Battle', 'Batalla']] },
  riftbound: { color: [['', 'Todos']].concat(DOM_RB).concat([['Colorless', 'Incolora']]), colorL: 'Dominio',
    tipo: [['', 'Todos'], ['Unit', 'Unidad'], ['Spell', 'Hechizo'], ['Gear', 'Equipo'], ['Battlefield', 'Campo de batalla'], ['Rune', 'Runa'], ['Legend', 'Leyenda']] }
};
function conConstructor() { return S.juego === 'mtg' || S.juego === 'riftbound'; }
function domRb(ds) { return (ds || []).map(function (d) { var x = DOM_RB.filter(function (o) { return o[0] === d; })[0]; return x ? x[1] : d; }).join(' + '); }
function selPlan(id, opts, val, key, on) {
  return h('select', { id: id, 'data-key': key, onchange: on }, opts.map(function (o) { return h('option', { value: o[0], selected: String(val) === o[0] }, o[1]); }));
}
function abrirDlg(titulo, texto, cuerpo, go, ancho) {
  var dlg = document.getElementById('dlg'); dlg.textContent = '';
  dlg.appendChild(h('form', { method: 'dialog', class: 'dlg-in' + (ancho ? ' wide' : ''), onsubmit: function (ev) { ev.preventDefault(); go.click(); } },
    h('h2', { id: 'dlg-t' }, titulo), h('p', { id: 'dlg-d' }, texto), cuerpo,
    h('div', { class: 'acts dlg-acts' }, h('button', { class: 'btn', type: 'button', 'data-key': 'dlg-cancel', onclick: function () { dlg.close('cancel'); } }, 'Cancelar'), go)));
  dlg.setAttribute('aria-labelledby', 'dlg-t'); dlg.setAttribute('aria-describedby', 'dlg-d'); dlg.showModal();
  return dlg;
}
/* formato a elegir entre muchos: tarjetas de radio en rejilla (no un <select> largo), los de 60 cartas y los de comandante aparte.
   Devuelve el fieldset; su .value es la clave elegida. */
function fmtPicker(id, keys, val, otro) {
  if (S.juego === 'mtg') keys = Object.keys(FMT).concat(['otro']).filter(function (k) { return keys.indexOf(k) >= 0; });   // el orden de siempre
  var R = (juegoDe('mtg') || {}).reglas || {}, nom = function (k) { return k === 'otro' ? otro || 'Otro' : FMT[k] || (juegoAct().formatos || {})[k] || k; };
  var radio = function (k) {
    var x = S.juego === 'mtg' ? R[k] : null;
    return h('label', { class: 'radio fmtr' }, h('input', { type: 'radio', name: id, value: k, checked: k === val, 'data-key': id + '-' + k }),
      h('span', { class: 'rl' }, h('b', null, nom(k)), x ? h('small', null, (x[1] ? x[0] : x[0] + '+') + ' · ' + (x[2] === 1 ? 'singleton' : 'hasta ' + x[2])) : k === 'otro' ? h('small', null, 'sin reglas') : null));
  };
  var g = function (t, ks) { return ks.length ? [h('p', { class: 'flab' }, t), h('div', { class: 'fmtgrid' }, ks.map(radio))] : null; };
  var mando = keys.filter(function (k) { return MANDO.indexOf(k) >= 0; }), resto = keys.filter(function (k) { return mando.indexOf(k) < 0 && k !== 'otro'; });
  var fs = h('fieldset', { class: 'fmtset fmtpick', id: id }, h('legend', null, 'Formato'),
    S.juego === 'mtg' && mando.length && resto.length ? [g('60 cartas', resto), g('Con comandante', mando), g('Libre', keys.indexOf('otro') >= 0 ? ['otro'] : [])] : h('div', { class: 'fmtgrid' }, keys.map(radio)));
  Object.defineProperty(fs, 'value', { get: function () { var c = fs.querySelector('input:checked'); return c ? c.value : val; } });
  return fs;
}
/* «Nuevo mazo»: nombre y formato; en Riftbound, la Leyenda (que fija los dominios del mazo), filtrable por dominio */
function openNuevo() {
  var j = S.juego, J = juegoAct(), out = h('div', { 'aria-live': 'polite' }), fmts = J.formatos || (j === 'mtg' ? { com: 'Commander', mod: 'Modern', otro: 'Otro' } : { std: 'Construido', otro: 'Otro' });
  var nom = h('input', { class: 'inp', id: 'nv-nom', maxlength: '100', autocomplete: 'off', 'data-key': 'nv-nom', placeholder: j === 'mtg' ? 'p. ej. Aggro rojo' : 'p. ej. Jinx agresivo' });
  var orden = Object.keys(fmts), pre = j === 'mtg' && fmts[S.cat] ? S.cat : j === 'mtg' && fmts.com ? 'com' : orden[0];   // en una categoría, su formato
  var fmt = fmtPicker('nv-fmt', orden, pre, 'Otro (sin reglas)');
  var go = h('button', { class: 'btn primary', type: 'button', 'data-key': 'dlg-go' }, ic('plus'), 'Crear plan');
  var cuerpo = h('div', { class: 'nv-campos' }, h('label', { for: 'nv-nom' }, 'Nombre'), nom, fmt);
  var ley = null, leyendas = [];
  if (j === 'riftbound') {
    ley = h('select', { id: 'nv-ley', 'data-key': 'nv-ley' });
    var dom = selPlan('nv-dom', [['', 'Todos']].concat(DOM_RB), '', 'nv-dom', function () { pintaLey(); });
    var pintaLey = function () {
      ley.textContent = '';
      var ls = leyendas.filter(function (x) { return !dom.value || x.dom.indexOf(dom.value) >= 0; });
      if (!ls.length) ley.appendChild(h('option', { value: '' }, leyendas.length ? 'Ninguna Leyenda de ese dominio' : 'Sin Leyendas en el catálogo'));
      ls.forEach(function (x) { ley.appendChild(h('option', { value: x.ref }, x.nombre + ' · ' + domRb(x.dom) + (x.tengo ? ' · la tienes' : ''))); });
    };
    add(cuerpo, [h('label', { for: 'nv-dom' }, 'Dominio'), dom, h('label', { for: 'nv-ley' }, 'Leyenda (sus dos dominios son los del mazo)'), ley,
      h('p', { class: 'small' }, 'Empieza con la Leyenda y 12 runas de sus dominios (6 y 6). El Campeón y las demás cartas se añaden con el buscador.')]);
    ley.appendChild(h('option', { value: '' }, 'Cargando Leyendas…'));
    api('/api/constructor/cartas?juego=riftbound&tipo=Legend&limite=300').then(function (r) {
      leyendas = r.ok ? r.data.cartas : []; pintaLey();
      if (r.ok && r.data.aviso) out.appendChild(banner('warn', 'Catálogo vacío', r.data.aviso));
      if (!r.ok) out.appendChild(banner('error', 'No se pudieron cargar las Leyendas', errText(r)));
    });
  }
  cuerpo.appendChild(out);
  go.addEventListener('click', function () {
    out.textContent = ''; go.disabled = true;
    post('/api/mazos/nuevo', { juego: j, nombre: nom.value, formato: fmt.value, leyenda: ley ? ley.value || null : null }).then(function (r) {
      go.disabled = false;
      if (!r.ok) return out.appendChild(banner('error', 'No se pudo crear', errText(r)));
      document.getElementById('dlg').close('ok'); location.hash = aMazos('posibles', r.data.id);
      toast('Plan «' + r.data.corto + '» creado. Añade cartas con el buscador: no hace falta tenerlas.'); announce('Plan de mazo creado');
    });
  });
  abrirDlg('Nuevo mazo', 'Un plan de mazo: lo montas con cualquier carta de ' + J.nombre + ', las tengas o no, y Fortuna te dice cuántas te faltan.', cuerpo, go);
  nom.focus();
}
function cambiarPlan(d, cambios, msg, deshacer) {
  return post('/api/mazos/' + encodeURIComponent(d.id) + '/cartas', { cambios: cambios }).then(function (r) {
    if (!r.ok) return toast('No se ha guardado: ' + errText(r));
    announce(msg || 'Guardado'); again();
    if (deshacer) toast(msg, 'Deshacer', function () { cambiarPlan(d, deshacer, 'Deshecho'); });
  });
}
function lineasPlan(d) { return (d.juego === 'riftbound' ? d.lineas : d.lineas_plan) || []; }
function zonasPlan(d) {
  var zs = ZONAS_PLAN[d.juego || 'mtg'], ls = lineasPlan(d);
  return zs.filter(function (z) { return z[0] !== 'cmd' || MANDO.indexOf(d.fmt) >= 0 || ls.some(function (x) { return x.zona === 'cmd'; }); });
}
function enZona(d, zona, ref) { var x = lineasPlan(d).filter(function (y) { return y.zona === zona && y.ref === ref; })[0]; return x ? x.n : 0; }
/* −/n/+ y «Mover a…» de una carta del plan (la Leyenda de Riftbound no se quita: se cambia por otra desde el buscador) */
function ctlPlan(d, x) {
  var nom = x.nombre, k = x.zona + '|' + x.ref, fija = x.zona === 'leyenda';
  var menos = function () {
    var n = x.n - 1;
    cambiarPlan(d, [{ zona: x.zona, ref: x.ref, copias: n }], n ? 'Una copia menos de ' + nom : '«' + nom + '» quitada del plan', n ? null : [{ zona: x.zona, ref: x.ref, copias: x.n }]);
  };
  var c = h('span', { class: 'qty plan-ctl' },
    h('button', { type: 'button', class: 'btn qb', disabled: fija, 'aria-label': 'Quitar una copia de ' + nom, 'data-key': 'pm-' + k, onclick: menos }, ic('minus')),
    h('span', { class: 'qn', 'aria-label': x.n + ' copias' }, x.n),
    h('button', { type: 'button', class: 'btn qb', disabled: fija, 'aria-label': 'Añadir una copia de ' + nom, 'data-key': 'pp-' + k,
      onclick: function () { cambiarPlan(d, [{ zona: x.zona, ref: x.ref, copias: x.n + 1 }], 'Una copia más de ' + nom); } }, ic('plus')));
  var otras = zonasPlan(d).filter(function (z) { return z[0] !== x.zona && z[0] !== 'leyenda'; });
  if (!fija && otras.length) c.appendChild(h('label', { class: 'sortsel plan-mv' }, h('span', { class: 'sr' }, 'Mover ' + nom + ' a otra zona'),
    selPlan(null, [['', 'Mover a…']].concat(otras), '', 'mv-' + k, function (ev) {
      var z = ev.target.value; if (!z) return;
      cambiarPlan(d, [{ zona: x.zona, ref: x.ref, copias: 0 }, { zona: z, ref: x.ref, copias: enZona(d, z, x.ref) + x.n }], '«' + nom + '» movida a ' + otras.filter(function (o) { return o[0] === z; })[0][1]);
    })));
  return c;
}
function subPlan(x) {
  var coste = x.en != null ? (S.juego === 'riftbound' ? 'energía ' : 'coste ') + x.en + ' · ' : '';
  if (x.basica) return coste + (S.juego === 'riftbound' ? 'runa: ilimitada' : 'básica: sin límite');
  return coste + (x.tengo ? 'tengo ' + x.tengo + (x.libres != null && x.libres < x.tengo ? ' · libres ' + x.libres : '') : 'no la tienes');
}
function zonasPlanEl(d) {
  var ls = lineasPlan(d), rej = dvVista() === 'rejilla', edit = !d.built, mtg = d.juego !== 'riftbound', box = h('div', { class: 'plan-zonas' });
  var vals = ls.filter(function (x) { return x.zona === (mtg ? 'main' : 'mazo') || x.zona === 'cmd'; }).map(function (x) { return [x.en == null ? null : x.en, x.n]; });
  box.appendChild(dvBarra(curva(vals, mtg ? 'maná' : 'energía')));
  zonasPlan(d).forEach(function (z) {
    var zs = ls.filter(function (x) { return x.zona === z[0]; }), n = zs.reduce(function (a, x) { return a + x.n; }, 0);
    var sec = h('section', { class: 'panel zona-' + z[0], 'aria-labelledby': 'pz-' + z[0] }, h('h2', { id: 'pz-' + z[0] }, z[1] + ' · ' + n));
    if (!zs.length) sec.appendChild(h('p', { class: 'small' }, edit ? 'Vacía: añade cartas con el buscador.' : 'Vacía.'));
    else if (rej) sec.appendChild(dvGrid(zs.map(function (x) {
      return { n: x.n, nombre: x.nombre, img: x.img, impresion_id: x.impresion_id, key: 'foto-' + z[0] + '|' + x.ref, lang: 'en', falta: x.tengo || x.basica ? null : 'No la tienes', extra: edit ? ctlPlan(d, x) : null };
    })));
    else sec.appendChild(h('ul', { class: 'plist' }, zs.map(function (x) {
      return h('li', { class: 'pl plan-ln' + (x.tengo || x.basica ? '' : ' falta') }, fotoZoom(x.nombre, x, 'foto-' + z[0] + '|' + x.ref) || miniRb(x.img),
        h('span', { class: 'plan-nm' }, h('b', null, x.n + '×'), ' ', h('span', { translate: 'no', lang: 'en' }, x.nombre), h('small', { class: 'sub' }, ' ' + subPlan(x))), edit ? ctlPlan(d, x) : null);
    })));
    box.appendChild(sec);
  });
  return box;
}
/* buscador del catálogo completo del juego (no solo tu colección), con filtros; lo último que buscaste se recuerda mientras editas */
function zonaDe(d, x) { return d.juego !== 'riftbound' ? 'main' : x.t === 'Legend' ? 'leyenda' : x.t === 'Battlefield' ? 'campos' : x.t === 'Rune' ? 'runas' : 'mazo'; }
function planBuscador(d) {
  var j = d.juego || 'mtg', F = FILTROS_PLAN[j]; S.pb = S.pb || {};
  var st = S.pb[j] = S.pb[j] || { q: '', color: '', tipo: '', coste: '', res: null };
  var box = h('div', { class: 'pb-res', 'aria-live': 'polite' }), t = null, seq = 0;
  var vacio = function () { return !st.q.trim() && !st.color && !st.tipo && st.coste === ''; };
  function pedir() {
    var p = new URLSearchParams({ juego: j, limite: '48' }), mio = ++seq;
    ['q', 'color', 'tipo', 'coste'].forEach(function (k) { if (String(st[k]).trim()) p.set(k, String(st[k]).trim()); });
    if (vacio()) { st.res = null; return pintar(); }
    api('/api/constructor/cartas?' + p.toString()).then(function (r) { if (mio !== seq) return; st.res = r.ok ? r.data : { error: errText(r) }; pintar(); });
  }
  function anadir(x, zona, extra) {
    var n = zona === 'leyenda' ? 1 : enZona(d, zona, x.ref) + 1;
    cambiarPlan(d, [{ zona: zona, ref: x.ref, copias: n }].concat(extra || []), zona === 'leyenda' ? 'Leyenda: ' + x.nombre : '«' + x.nombre + '» añadida (' + n + ')');
  }
  function fila(x) {
    var z = zonaDe(d, x), ya = lineasPlan(d).filter(function (y) { return y.ref === x.ref; }).reduce(function (a, y) { return a + y.n; }, 0);
    var tipo = j === 'riftbound' ? [x.t ? (F.tipo.filter(function (o) { return o[0] === x.t; })[0] || [0, x.t])[1] : null, domRb(x.dom), x.en != null ? 'energía ' + x.en : null]
      : [x.t, x.mc || null];
    var acts = [btn(z === 'leyenda' ? 'Usar como Leyenda' : 'Añadir', { icon: 'plus', cls: 'pb-add', key: 'pa-' + x.ref, disabled: z === 'leyenda' && ya > 0, on: function () { anadir(x, z); } })];
    if (j === 'mtg' && MANDO.indexOf(d.fmt) >= 0 && /Legendary/.test(x.t || '') && /Creature|Planeswalker/.test(x.t || '')) {
      var viejo = lineasPlan(d).filter(function (y) { return y.zona === 'cmd'; }).map(function (y) { return { zona: 'cmd', ref: y.ref, copias: 0 }; });
      acts.push(btn('Comandante', { cls: 'quiet', key: 'pc-' + x.ref, on: function () { cambiarPlan(d, viejo.concat([{ zona: 'cmd', ref: x.ref, copias: 1 }]), 'Comandante: ' + x.nombre); } }));
    }
    return h('li', { class: 'pl pb-ln' }, fotoZoom(x.nombre, x, 'pbf-' + x.ref) || miniRb(x.img),
      h('span', { class: 'plan-nm' }, h('span', { translate: 'no', lang: 'en' }, x.nombre),
        h('small', { class: 'sub' }, ' ' + tipo.filter(Boolean).join(' · ') + ' · ' + (x.tengo ? 'tienes ' + x.tengo : 'no la tienes') + (ya ? ' · en el plan: ' + ya : ''))),
      h('span', { class: 'acts' }, acts));
  }
  function pintar() {
    box.textContent = ''; var r = st.res;
    if (!r) return box.appendChild(h('p', { class: 'small' }, 'Escribe un nombre o elige un filtro. Busca en todo el catálogo de ' + juegoAct().nombre + ', no solo en tu colección.'));
    if (r.error) return box.appendChild(banner('error', 'No se pudo buscar', r.error));
    if (r.aviso) box.appendChild(banner('info', 'Búsqueda limitada', r.aviso));
    if (!r.cartas.length && !r.sugeridas.length) return box.appendChild(h('p', { class: 'small' }, 'Ninguna carta coincide.'));
    if (r.cartas.length) box.appendChild(h('ul', { class: 'plist', 'aria-label': 'Cartas encontradas' }, r.cartas.map(fila)));
    if (r.sugeridas.length) box.appendChild(h('div', null, h('p', { class: 'small' }, 'Más cartas de Scryfall (sus datos se descargan al añadirlas):'),
      h('ul', { class: 'plist' }, r.sugeridas.map(function (n) {
        return h('li', { class: 'pl pb-ln' }, h('span', { class: 'plan-nm', translate: 'no', lang: 'en' }, n), h('span', { class: 'acts' }, btn('Añadir', { icon: 'plus', cls: 'pb-add', key: 'ps-' + n, on: function () {
          api('/api/cartas/impresiones?' + new URLSearchParams({ nombre: n, juego: 'mtg' }).toString()).then(function () { anadir({ ref: n, nombre: n }, 'main'); });   // guarda tipo, coste y foto
        } })));
      }))));
  }
  var inp = h('input', { type: 'search', id: 'pb-q', class: 'inp', maxlength: '100', autocomplete: 'off', placeholder: 'Nombre de la carta…', value: st.q, 'data-key': 'pb-q',
    oninput: function (ev) { st.q = ev.target.value; clearTimeout(t); t = setTimeout(pedir, 250); } });
  var filtro = function (k, l, opts) { return h('label', { class: 'sortsel' }, l + ' ', selPlan('pb-' + k, opts, st[k], 'pb-' + k, function (ev) { st[k] = ev.target.value; pedir(); })); };
  var costes = [['', 'Todos']].concat([0, 1, 2, 3, 4, 5, 6].map(function (n) { return [String(n), String(n)]; })).concat([['7', '7+']]);
  var p = h('section', { class: 'panel plan-busca', 'aria-labelledby': 'pb-t' }, h('h2', { id: 'pb-t' }, 'Añadir cartas'),
    h('div', { class: 'searchrow', role: 'search' }, h('label', { class: 'sr', for: 'pb-q' }, 'Buscar carta en el catálogo'), h('span', { class: 'sicon' }, ic('search')), inp),
    h('div', { class: 'acts pb-filtros' }, filtro('color', F.colorL, F.color), filtro('tipo', 'Tipo', F.tipo), filtro('coste', j === 'riftbound' ? 'Energía' : 'Coste', costes)), box);
  if (st.res || vacio()) pintar(); else pedir();
  return p;
}
function openImportar(d) {
  var ta = h('textarea', { id: 'imp-txt', class: 'fallback', rows: 10, 'data-key': 'imp-txt', placeholder: d.juego === 'riftbound' ? '1 Jinx - Loose Cannon\n3 Jinx - Demolitionist\n…' : 'Commander\n1 Quistis Trepe\n\nDeck\n4 Lightning Bolt\n…' });
  var rep = h('input', { type: 'checkbox', id: 'imp-rep', 'data-key': 'imp-rep' }), out = h('div', { 'aria-live': 'polite' });
  var go = h('button', { class: 'btn primary', type: 'button', 'data-key': 'dlg-go' }, ic('upload'), 'Importar');
  go.addEventListener('click', function () {
    go.disabled = true; out.textContent = '';
    post('/api/mazos/' + encodeURIComponent(d.id) + '/importar', { texto: ta.value, reemplazar: rep.checked }).then(function (r) {
      go.disabled = false;
      if (!r.ok) return out.appendChild(banner('error', 'No se ha importado nada', errText(r)));
      document.getElementById('dlg').close('ok'); again();
      toast(plural(r.data.importadas, 'carta importada', 'cartas importadas') + (r.data.no_entendidas.length ? '. Sin reconocer: ' + r.data.no_entendidas.slice(0, 5).join(', ') + (r.data.no_entendidas.length > 5 ? '…' : '') : '.'));
    });
  });
  abrirDlg('Importar lista', 'Pega una carta por línea («4 Nombre»). ' + (d.juego === 'riftbound' ? 'La zona sale del tipo de carta; solo entran cartas del catálogo de Riftbound.' : 'Las cabeceras Commander, Deck y Sideboard eligen la zona; el set entre paréntesis se ignora.'),
    h('div', null, h('label', { for: 'imp-txt' }, 'Lista'), ta, h('label', { class: 'check' }, rep, 'Reemplazar lo que hay (si no, se suma)'), out), go, true);
  ta.focus();
}
function openRenombrar(d) {
  var inp = h('input', { class: 'inp', id: 'rn-nom', maxlength: '100', value: d.t, autocomplete: 'off', 'data-key': 'rn-nom' }), out = h('div', { 'aria-live': 'polite' });
  var go = h('button', { class: 'btn primary', type: 'button', 'data-key': 'dlg-go' }, 'Renombrar');
  go.addEventListener('click', function () {
    post('/api/mazos/' + encodeURIComponent(d.id) + '/renombrar', { nombre: inp.value }).then(function (r) {
      if (!r.ok) { out.textContent = ''; return out.appendChild(banner('error', 'No se pudo renombrar', errText(r))); }
      document.getElementById('dlg').close('ok'); again(); toast('Ahora se llama «' + r.data.t + '».');
    });
  });
  abrirDlg('Renombrar «' + d.corto + '»', 'De 1 a 100 caracteres.', h('div', null, h('label', { for: 'rn-nom' }, 'Nombre'), inp, out), go);
  inp.select();
}
/* «Elegir portada»: la carta que sale de miniatura en Mis mazos (si no se elige, el comandante o la Leyenda). Tocar una la guarda. */
function cartasPortada(d) {
  var xs = d.juego === 'riftbound' ? d.lineas.map(function (x) { return { ref: x.rid, nombre: x.nombre, img: x.img }; })
    : d.o === 'manual' ? d.lineas_plan.map(function (x) { return { ref: x.ref, nombre: x.nombre, img: x.img }; })
      : Object.keys(d.lineas).map(function (n) { return { ref: n, nombre: n, img: d.lineas[n].img }; });
  var vistos = {};
  return xs.filter(function (x) { return vistos[x.ref] ? false : (vistos[x.ref] = 1); });
}
function openPortada(d) {
  var out = h('div', { 'aria-live': 'polite' });
  function poner(ref) {
    post('/api/mazos/' + encodeURIComponent(d.id) + '/portada', { ref: ref }).then(function (r) {
      if (!r.ok) { out.textContent = ''; return out.appendChild(banner('error', 'No se pudo cambiar la portada', errText(r))); }
      document.getElementById('dlg').close('ok'); again(); toast(ref ? 'Portada: ' + (cartasPortada(d).filter(function (x) { return x.ref === ref; })[0] || {}).nombre + '.' : 'Portada predeterminada.');
    });
  }
  var rejilla = h('ul', { class: 'dvgrid portadas' }, cartasPortada(d).map(function (x) {
    var m = x.img ? h('img', { src: x.img, alt: '', width: '488', height: '680', loading: 'lazy', decoding: 'async', referrerpolicy: 'no-referrer' }) : null;
    var txt = function () { return h('span', { class: 'cimg-txt', translate: 'no', lang: 'en' }, x.nombre); };
    if (m) m.addEventListener('error', function () { m.replaceWith(txt()); });
    return h('li', { class: 'dvc' }, h('button', { type: 'button', class: 'cimg', 'aria-pressed': String(d.portada === x.ref), 'aria-label': 'Usar ' + x.nombre + ' de portada',
      'data-key': 'portada-' + x.ref, onclick: function () { poner(x.ref); } }, m || txt()), m ? h('span', { class: 'pname', translate: 'no', 'aria-hidden': 'true' }, x.nombre) : null);
  }));
  var go = h('button', { class: 'btn', type: 'button', 'data-key': 'portada-def', disabled: !d.portada }, 'Restablecer');
  go.addEventListener('click', function () { if (d.portada) poner(null); });
  abrirDlg('Elegir portada', 'La carta que se ve en la lista de Mis mazos. «Restablecer» vuelve a ' + (d.juego === 'riftbound' ? 'la Leyenda.' : 'la de siempre: el comandante, o ninguna si no tiene.'),
    h('div', null, rejilla, out), go, true);
}
function renombrarBtn(d) { return d.o === 'generado' && !d.guardado ? null : btn('Renombrar', { cls: 'quiet', icon: 'edit', key: 'rename', on: function () { openRenombrar(d); } }); }
function portadaBtn(d) { return btn('Elegir portada', { icon: 'grid', key: 'portada', on: function () { openPortada(d); } }); }
function duplicarMazo(d) {
  return function () {
    post('/api/mazos/' + encodeURIComponent(d.id) + '/duplicar', {}).then(function (r) {
      if (!r.ok) return toast('No se pudo duplicar: ' + errText(r));
      location.hash = aMazos('posibles', r.data.id); toast('Copia editable «' + r.data.corto + '» creada en Posibles mazos.');
    });
  };
}
function fichaPlan(d) {
  var e = d.estado, art = h('article', { class: 'ficha plan-ed st-' + e, 'aria-labelledby': 'ft-' + d.id }), rb = d.juego === 'riftbound';
  var faltan = d.built ? 0 : d.falta.reduce(function (a, f) { return a + f.necesito - f.libres; }, 0), pct = d.total ? Math.round(100 * d.ok / d.total) : 0;
  var texto = d.built ? explain(d) : !d.total ? 'Plan vacío: busca cartas abajo y añádelas. No hace falta tenerlas.'
    : faltan ? 'Te ' + (faltan === 1 ? 'falta 1 carta' : 'faltan ' + faltan + ' cartas') + ' (' + plural(d.falta.length, 'distinta', 'distintas') + ') para montarlo. Puedes seguir editándolo: se guarda tal cual.'
      : 'Tienes libres todas sus cartas: puedes marcarlo como construido.';
  var reglas = rb || d.fmt !== 'otro', nerr = d.errores.length;
  var head = h('header', { class: 'f-head' }, volverA(d),
    h('div', { class: 'dtitle' }, rb ? null : pips(d.c), h('h1', { id: 'ft-' + d.id, translate: 'no' }, d.t),
      renombrarBtn(d)),
    h('div', { class: 'theme' }, fmtName(d.f, d.fmt) + (planEtq(d) ? ' · ' + planEtq(d) : '') + (rb ? ' · Leyenda: ' + d.leyenda : d.cmd ? ' · Comandante: ' + d.cmd : '')),
    h('div', { class: 'tags' }, tag('Plan: no hace falta tener las cartas', 't-mute', 'info'),
      !reglas ? tag('Formato libre: sin reglas que comprobar', 't-mute') : nerr ? tag(plural(nerr, 'aviso de construcción', 'avisos de construcción'), 't-warn', 'warn') : tag('Cumple las reglas de construcción', 't-ok', 'check')));
  var avisos = nerr || d.avisos.length ? h('section', { class: 'panel plan-avisos', 'aria-labelledby': 'pv-' + d.id }, h('h2', { id: 'pv-' + d.id }, 'Avisos de construcción'),
    h('p', { class: 'small' }, 'No impiden guardar: el plan se guarda incompleto si quieres.'),
    h('ul', { class: 'small' }, d.errores.concat(d.avisos).map(function (x) { return h('li', null, x); }))) : null;
  var lista = function () { copyDeck(d); };
  var side = h('div', { class: 'f-side' },
    h('section', { class: 'f-status st-' + e, 'aria-labelledby': 'fs-' + d.id }, h('h2', { id: 'fs-' + d.id, class: 'sr' }, 'Estado del plan'), badge(e, true), h('p', { 'data-key': 'plan-estado' }, texto),
      h('div', { class: 'avail' }, h('span', { class: 'rbar', role: 'img', 'aria-label': d.ok + ' de ' + d.total + ' cartas disponibles' }, bar(pct)), h('span', { class: 'rpct' }, d.ok + ' de ' + d.total + ' cartas disponibles' + (rb ? ' (runas ilimitadas)' : '')))),
    h('div', { class: 'acts f-acts' },
      d.built ? btn('Desmarcar como construido', { icon: 'x', on: function () { unbuild(d); }, key: 'build' })
        : btn('Marcar como construido', { cls: 'primary', icon: 'built', key: 'build', disabled: e !== 'construible' || !d.total, on: function () { build(d); } }),
      btn('Duplicar', { icon: 'copy', key: 'dup', on: duplicarMazo(d) }),
      d.built ? null : btn('Importar lista', { icon: 'upload', key: 'imp', on: function () { openImportar(d); } }),
      btn('Exportar lista', { icon: 'download', key: 'copy', on: lista }), portadaBtn(d),
      btn(d.fav ? 'Es favorito' : 'Marcar favorito', { icon: 'star', pressed: String(d.fav), on: function () { post('/api/mazos/' + encodeURIComponent(d.id) + '/favorito', { valor: !d.fav }).then(again); }, key: 'fav-' + d.id }),
      h('div', { id: 'fb-' + d.id })),
    d.copia && d.copia.built ? h('div', { 'data-key': 'copia-aviso' }, banner('warn', 'Estas cartas ya las usa el mazo «' + d.copia.t + '»',
      d.built ? 'Los dos están construidos con las mismas cartas: cada copia que no tengas dos veces sale como «Copias insuficientes» en ambos.'
        : 'Está construido. Para construir también esta copia necesitas otra copia de cada carta; si no, los dos quedan con copias insuficientes.')) : null,
    avisos, rb ? null : tierPanel(d), rb ? resumenRb(d) : poderPanel(d), rb ? null : consistenciaPanel(d), faltaList(d));
  var cuerpo = h('div', { class: 'f-body' });
  if (d.built) cuerpo.appendChild(banner('info', 'Construido', 'Desmárcalo como construido para seguir editándolo: mientras tanto sus copias están descontadas de las libres.'));
  else cuerpo.appendChild(planBuscador(d));
  cuerpo.appendChild(h('div', { class: 'f-list' }, h('h2', { class: 'sec' }, 'Lista del mazo', h('small', null, d.built ? '' : 'Cada cambio se guarda al momento.')), zonasPlanEl(d)));
  cuerpo.appendChild(h('div', { class: 'f-danger' }, h('button', { class: 'btn danger', type: 'button', 'aria-disabled': d.built ? 'true' : null, 'aria-describedby': d.built ? 'del-why-' + d.id : null, 'data-key': 'del',
    onclick: function () { if (!d.built) openBorrar(d); } }, ic('trash'), 'Eliminar plan'), d.built ? h('p', { class: 'small', id: 'del-why-' + d.id }, 'Desmárcalo como construido para poder eliminarlo.') : null));
  add(art, [head, side, cuerpo]);
  return art;
}
/* «Tengo este mazo» (montar): suma todas sus cartas (runas incluidas) a una colección propia de Riftbound, elegida o creada aquí, y lo deja
   en Mis mazos como construido, todo en una petición. Sin montar es «Añadir otra copia del mazo»: solo las cartas. */
function openTengoRb(f, montar) {
  api('/api/colecciones?juego=riftbound').then(function (r) {
    if (!r.ok) return toast('No se pudieron leer tus colecciones: ' + errText(r));
    var ks = r.data.colecciones.filter(function (k) { return k.editable; });
    var n = {}; f.lineas.forEach(function (x) { n[x.zona] = (n[x.zona] || 0) + x.n; });
    var total = f.lineas.reduce(function (a, x) { return a + x.n; }, 0);
    var dlg = document.getElementById('dlg'); dlg.textContent = ''; var out = h('div', { 'aria-live': 'polite' });
    var sel = h('select', { id: 'tg-col', 'data-key': 'tg-col' }, ks.map(function (k) { return h('option', { value: String(k.id) }, k.nombre + ' (' + k.copias + ' copias)'); }),
      h('option', { value: 'nueva', selected: !ks.length }, 'Nueva colección…'));
    var nom = h('input', { class: 'inp', id: 'tg-nom', maxlength: '60', value: f.nombre, 'data-key': 'tg-nom' });
    var campo = h('div', { hidden: !!ks.length }, h('label', { for: 'tg-nom' }, 'Nombre de la colección nueva'), nom);
    sel.addEventListener('change', function () { campo.hidden = sel.value !== 'nueva'; });
    var go = h('button', { class: 'btn primary', type: 'button', 'data-key': 'dlg-go' }, ic('plus'), montar ? 'Añadir a Mis mazos' : 'Añadir ' + total + ' copias');
    function fallo(x) {
      go.disabled = false; out.textContent = '';
      var sr = x.data && x.data.sin_resolver;
      out.appendChild(banner('error', 'No se ha añadido nada', errText(x) + (sr && sr.length ? ': ' + sr.join(', ') : '')));
    }
    function anadir(id) {
      post('/api/riftbound/precons/' + encodeURIComponent(f.id) + '/anadir', { coleccion_id: id, montar: !!montar }).then(function (x) {
        if (!x.ok) return fallo(x);
        dlg.close('ok'); again();
        // sin «Deshacer»: habría que restar lotes sueltos y no hay operación inversa; se deshace eliminando el mazo y los lotes
        if (montar) { toast('Mazo añadido a Mis mazos', 'Ver mi mazo', function () { location.hash = aMazos('mazos', x.data.mazo); }); announce('Mazo añadido a Mis mazos como construido'); }
        else { toast(x.data.copias + ' copias de «' + f.nombre + '» añadidas.'); announce(x.data.precon.resumen.texto); }
      });
    }
    nom.addEventListener('keydown', function (ev) { if (ev.key === 'Enter') { ev.preventDefault(); go.click(); } });   // Enter no cancela el diálogo
    go.addEventListener('click', function () {
      go.disabled = true; out.textContent = '';
      if (sel.value !== 'nueva') return anadir(Number(sel.value));
      post('/api/colecciones', { nombre: nom.value, juego: 'riftbound' }).then(function (x) { if (!x.ok) return fallo(x); anadir(x.data.id); });
    });
    dlg.appendChild(h('form', { method: 'dialog', class: 'dlg-in' },
      h('h2', { id: 'dlg-t' }, (montar ? 'Tengo «' : 'Otra copia de «') + f.nombre + '»'),
      h('p', { id: 'dlg-d' }, 'Se añadirán ' + total + ' copias en acabado normal: ' + (n.leyenda || 0) + ' de Leyenda, ' + (n.mazo || 0) + ' del mazo, ' +
        plural(n.campos || 0, 'campo de batalla', 'campos de batalla') + ' y ' + (n.runas || 0) + ' runas. Se SUMAN a lo que ya tengas en esa colección (no se sobrescribe nada)' +
        (montar ? ', y el mazo quedará en Mis mazos como construido. Para deshacerlo, desmárcalo y elimínalo, y borra esos lotes en Colección.' : '. Para deshacerlo, borra esos lotes en Colección.')),
      h('div', null, h('label', { for: 'tg-col' }, 'Colección de Riftbound'), sel), campo, out,
      h('div', { class: 'acts dlg-acts' }, h('button', { class: 'btn', value: 'cancel', autofocus: true, 'data-key': 'dlg-cancel' }, 'Cancelar'), go)));
    dlg.setAttribute('aria-labelledby', 'dlg-t'); dlg.setAttribute('aria-describedby', 'dlg-d'); dlg.showModal();
  });
}
/* generador de Riftbound y de Pokémon: propuesta sin guardar, misma pantalla con distinto texto */
var GEN_J = {
  riftbound: { url: '/api/riftbound/generar', guardar: '/api/riftbound/generar/guardar', todas: true, leyendas: true, zonas: ZONAS_RB, tam: 40, lede: 'Propone un mazo de Riftbound con tus cartas: la Leyenda que elijas (o la que más cartas jugables tiene), su Campeón, 40 cartas con una curva de energía razonable, 12 runas y 3 campos de batalla. Es una propuesta, no un mazo competitivo: guárdala si quieres conservarla.' },
  pokemon: { url: '/api/pokemon/generar', zonas: [['pokemon', 'Pokémon'], ['entrenador', 'Entrenadores'], ['energia', 'Energía Básica']], tam: 60, experimental: true,
    lede: 'Propone un mazo de Pokémon de 60 cartas con tus cartas: el tipo con más líneas evolutivas completas, los Entrenadores que tienes (como mucho 4 por nombre y 1 ACE SPEC) y Energía Básica de ese tipo, que es ilimitada. No se guarda.' }
};
/* Riftbound: Leyenda elegida (con foto) y filtro de dominios; sin elegir, la automática de siempre */
function genLeyendas(o, pintaRes) {
  var box = h('div', { class: 'gx-res' }), st = S.rbLey = S.rbLey || { cartas: null, error: null };
  function pinta() {
    box.textContent = '';
    if (st.error) return box.appendChild(banner('error', 'No se pudieron cargar las Leyendas', st.error));
    if (!st.cartas) return box.appendChild(h('p', { class: 'small', role: 'status' }, 'Cargando Leyendas…'));
    var ls = st.cartas.filter(function (x) { return (o.sin_tener || x.tengo > 0) && (!o.dominios.length || (o.dominios.length === 1 ? x.dom.indexOf(o.dominios[0]) >= 0 : x.dom.every(function (d) { return o.dominios.indexOf(d) >= 0; }))); });
    if (o.leyenda && !ls.some(function (x) { return x.ref === o.leyenda; })) o.leyenda = null;   // el filtro la ha dejado fuera
    var opcion = function (x) {
      var on = (x ? x.ref : null) === o.leyenda;
      return h('li', null, h('button', { type: 'button', class: 'gx-pick' + (x ? '' : ' gx-auto'), 'aria-pressed': String(on), 'data-key': 'ley-' + (x ? x.ref : 'auto'),
        'aria-label': x ? x.nombre + ' · ' + domRb(x.dom) + (x.tengo ? ' · la tienes' : ' · no la tienes') : 'Automática: la Leyenda con más cartas jugables',
        onclick: function () { o.leyenda = x ? x.ref : null; pinta(); pintaRes(); announce(x ? 'Leyenda: ' + x.nombre : 'Leyenda automática'); } },
        x && x.img ? miniRb(x.img) : h('span', { class: 'gx-sinfoto', 'aria-hidden': 'true' }, x ? x.nombre.split(' - ')[0] : ic('spark')),
        h('span', { class: 'gx-nm', translate: x ? 'no' : null, lang: x ? 'en' : null }, x ? x.nombre : 'Automática'), h('small', null, x ? domRb(x.dom) + (x.tengo ? '' : ' · no la tienes') : 'la que más cartas tuyas usa')));
    };
    box.appendChild(h('ul', { class: 'gx-grid gx-ley', 'aria-label': 'Leyendas' }, [opcion(null)].concat(ls.map(opcion))));
    if (!ls.length) box.appendChild(h('p', { class: 'small' }, st.cartas.length ? (o.sin_tener ? 'Ninguna Leyenda del catálogo con esos dominios.' : 'No tienes ninguna Leyenda con esos dominios: quita el filtro o marca «Incluir cartas que no tengo».') : 'El catálogo de Riftbound está vacío: «Actualizar precios» en Colección lo descarga.'));
  }
  if (!st.cartas && !st.pidiendo) {
    st.pidiendo = true;
    api('/api/constructor/cartas?juego=riftbound&tipo=Legend&limite=300').then(function (r) { st.pidiendo = false; if (r.ok) st.cartas = r.data.cartas; else st.error = errText(r); pinta(); });
  }
  var doms = h('div', { class: 'seg wrapseg', role: 'group', 'aria-labelledby': 'rb-dom-l' }, DOM_RB.map(function (x) {
    var b = h('button', { type: 'button', class: 'segb', 'aria-pressed': String(o.dominios.indexOf(x[0]) >= 0), 'data-key': 'rb-dom-' + x[0], onclick: function () {
      var i = o.dominios.indexOf(x[0]); if (i >= 0) o.dominios.splice(i, 1); else o.dominios.push(x[0]);
      b.setAttribute('aria-pressed', String(i < 0)); pinta();
    } }, x[1]);
    return b;
  }));
  pinta();
  return [h('fieldset', { class: 'gx-f' }, h('legend', { id: 'rb-dom-l' }, 'Dominios'), doms, h('p', { class: 'small' }, 'Uno: Leyendas que lo tienen. Dos o más: Leyendas que solo usan esos.')),
    h('fieldset', { class: 'gx-f' }, h('legend', null, 'Leyenda'), box)];
}
function viewGenJ(cfg) {
  S.gen = S.gen || {};
  var pg = h('div', { class: 'page page-gen' }), g = S.gen[S.juego], j = S.juego;
  pg.appendChild(h('div', { class: 'pagehead' }, h('h1', null, 'Generar mazo'), h('p', { class: 'lede' }, cfg.lede)));
  if (cfg.experimental) pg.appendChild(banner('warn', 'Experimental: propuesta, no un mazo competitivo'));
  S.genTodas = S.genTodas || {};
  var o = cfg.leyendas ? (S.genRb = S.genRb || { leyenda: null, dominios: [], sin_tener: false }) : null;
  var cuerpo = function () { return cfg.todas ? { todas: !!S.genTodas[j], leyenda: o.leyenda, dominios: o.dominios, sin_tener: o.sin_tener } : undefined; };
  var res = h('div', { class: 'gen-res', 'aria-live': 'polite' });
  var pintaRes = function () {
    res.textContent = ''; var g = S.gen[j]; if (!g) return;
    if (g.error) return res.appendChild(banner('error', 'No se pudo generar', g.error));
    res.appendChild(h('div', { class: 'tags' }, g.completo ? tag('Mazo completo y legal: ' + g.total + ' cartas', 't-ok', 'check') : tag('Incompleto: ' + (g.total || 0) + ' de ' + cfg.tam + ' cartas', 't-bad', 'block'),
      g.leyenda ? tag('Leyenda: ' + g.leyenda, 't-mute') : null, g.campeon ? tag('Campeón: ' + g.campeon, 't-mute') : null, g.tipo ? tag('Tipo: ' + g.tipo, 't-mute') : null));
    if (g.completo && cfg.guardar) res.appendChild(h('div', { class: 'acts' }, btn('Guardar como posible mazo', { icon: 'deck', key: 'gen-guardar', on: function () { guardarRb(cfg.guardar, false, g.cuerpo); } })));
    if (o && g.leyenda && g.cuerpo && g.cuerpo.leyenda && o.leyenda !== g.cuerpo.leyenda) res.appendChild(banner('info', 'Has cambiado la Leyenda', 'Pulsa «Volver a generar» para ver el mazo con la nueva.'));
    if ((g.falta || []).length) res.appendChild(banner('warn', 'Te falta', g.falta.join(' · ')));
    if ((g.faltan || []).length) res.appendChild(banner('info', 'Cartas que no tienes (' + g.faltan.length + ')', g.faltan.join(' · ')));
    avisosRb(res, g);
    if ((g.lineas || []).length) zonasRb(res, g.lineas, !!(g.cuerpo && g.cuerpo.sin_tener), cfg.zonas);
  };
  if (o) {
    var opc = h('section', { class: 'panel', 'aria-labelledby': 'rbg-t' }, h('h2', { id: 'rbg-t' }, 'Opciones'));
    add(opc, genLeyendas(o, pintaRes));
    var chk = function (id, val, txt, on) { var i = h('input', { type: 'checkbox', id: id, checked: val, 'data-key': id, onchange: function () { on(i.checked); } }); return h('label', { class: 'check' }, i, h('span', null, txt)); };
    opc.appendChild(h('fieldset', { class: 'gx-f' }, h('legend', null, 'Qué cartas usar'),
      chk('gen-todas', !!S.genTodas[j], 'Contar también las cartas de mazos construidos', function (v) { S.genTodas[j] = v; }),
      chk('gen-sin', o.sin_tener, 'Incluir cartas que no tengo (todas las del catálogo; prefiere las tuyas)', function (v) { o.sin_tener = v; again(); })));
    pg.appendChild(opc);
  }
  var gen = btn(g && !g.error ? 'Volver a generar' : 'Generar mazo', { cls: 'primary', icon: 'spark', key: 'gen-' + j, on: function () {
    var b = cuerpo(); gen.disabled = true; gen.setAttribute('aria-busy', 'true'); gen.lastChild.textContent = 'Generando…';
    post(cfg.url, b).then(function (r) { S.gen[j] = r.ok ? Object.assign(r.data, { cuerpo: b }) : { error: errText(r) }; announce(r.ok ? 'Propuesta lista' : 'No se pudo generar'); again(); });
  } });
  pg.appendChild(h('div', { class: 'acts' }, gen));
  pg.appendChild(res); pintaRes();
  return Promise.resolve({ el: pg, title: 'Generar mazo' });
}

/* lo que usan las vistas de otros ficheros (coleccion.js): mismas piezas, mismo estado */
window.FortunaUI = { h: h, ic: ic, btn: btn, banner: banner, empty: empty, toast: toast, announce: announce, api: api, post: post, errText: errText,
  fail: fail, plural: plural, nomCol: nomCol, fecha: fecha, statTile: statTile, tag: tag, again: again, D: D, juego: juegoAct };
document.getElementById('dlg').addEventListener('close', function () { announce(''); });
render();
})();
