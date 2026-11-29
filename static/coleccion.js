(function () {
'use strict';
/* Fortuna · pantalla Colección (#/coleccion). Mismas reglas que app.js: todo con h() y textContent, sin HTML de datos,
   sin estilos en línea (solo CSSOM), español. Usa las piezas que app.js deja en window.FortunaUI al arrancar. */
var U;   // window.FortunaUI, se lee al pintar (app.js se carga después de este fichero)
var ACAB = { normal: 'Normal', foil: 'Foil', etched: 'Grabada (etched)', holo: 'Holo', reverse: 'Reverse holo' };
var FUENTE = { scryfall: 'Scryfall', tcgcsv: 'TCGplayer (tcgcsv)', tcgdex: 'TCGdex' };
var J;   // descriptor del juego activo (U.juego()), se lee al pintar
var ESTADOS = [['', 'Sin indicar'], ['NM', 'NM · casi nueva'], ['LP', 'LP · poco jugada'], ['MP', 'MP · jugada'], ['HP', 'HP · muy jugada'], ['DMG', 'DMG · dañada']];
var IDIOMAS = [['', 'Sin indicar'], ['en', 'Inglés'], ['es', 'Español'], ['fr', 'Francés'], ['de', 'Alemán'], ['it', 'Italiano'], ['pt', 'Portugués'],
  ['ja', 'Japonés'], ['ko', 'Coreano'], ['ru', 'Ruso'], ['zhs', 'Chino simplificado'], ['zht', 'Chino tradicional']];
var IDN = {}; IDIOMAS.forEach(function (x) { IDN[x[0]] = x[1]; });
var RAREZA = { common: 'Común', uncommon: 'Infrecuente', rare: 'Rara', mythic: 'Mítica', special: 'Especial', bonus: 'Bonus', epic: 'Épica', showcase: 'Showcase', promo: 'Promo', legendary: 'Legendaria' };
var RCLS = { common: 'comun', uncommon: 'infrecuente', rare: 'rara', mythic: 'mitica', epic: 'mitica' };   // color del punto (--r-*)
function rareza(r) { return r && RAREZA[String(r).toLowerCase()] || r; }
function en() { return J && J.clave === 'pokemon' ? null : 'en'; }   // nombres y tipos de Magic y Riftbound están en inglés; los de Pokémon vienen en español
var C = { editar: false, k: null, q: '', acabado: '', estado: '', idioma: '', orden: 'nombre', lim: 50, vista: null, tab: 'copias', f: {} };
var AVANZ = ['color', 'tipo', 'rareza', 'cmc_min', 'cmc_max', 'legal', 'precio_min', 'precio_max', 'con_precio'];
var datos = { cols: null };
var SEL = {};   // lotes elegidos para acciones en bloque, por clave
var LISTA = [];   // las cartas (grupos de lotes) pintadas ahora: la vista ampliada pasa de una a otra con las flechas
var DES = {};     // Magic: nombre -> deseo global {id, cantidad} (la fila «Wanted»)

function guardado(clave, valor) {   // localStorage puede no existir o fallar (modo privado): se ignora
  try { if (valor === undefined) return window.localStorage.getItem(clave); window.localStorage.setItem(clave, valor); } catch (e) { return null; }
  return null;
}
function dinero(c, m) {
  if (c == null) return '—';
  return new Intl.NumberFormat('es-ES', { style: 'currency', currency: m || 'EUR' }).format(c / 100);
}
function centimos(s) {   // '1,50' o '1.5' -> 150; null si no tiene forma de precio
  var m = /^\s*(\d{1,7})(?:[.,](\d{1,2}))?\s*$/.exec(s || '');
  return m ? Number(m[1]) * 100 + Number(((m[2] || '') + '00').slice(0, 2)) : null;
}
function opciones(lista, actual) { return lista.map(function (o) { return U.h('option', { value: o[0], selected: o[0] === actual }, o[1]); }); }
function sel(id, etiqueta, lista, actual, on, key) {
  return U.h('label', { class: 'sortsel', for: id }, etiqueta + ' ', U.h('select', { id: id, 'data-key': key || id, onchange: on }, opciones(lista, actual)));
}
function hash() {
  var q = new URLSearchParams();
  if (C.k != null) q.set('k', C.k);
  if (C.tab !== 'copias') q.set('tab', C.tab);
  var s = q.toString(); history.replaceState(null, '', '#/' + J.clave + '/coleccion' + (s ? '?' + s : ''));
}
function propias() { return (datos.cols ? datos.cols.colecciones : []).filter(function (k) { return k.editable; }); }
function actual() { return (datos.cols ? datos.cols.colecciones : []).filter(function (k) { return k.id === C.k; })[0] || null; }
function lote(x) { return { coleccion_id: x.coleccion_id, impresion_id: x.impresion_id, acabado: x.acabado, estado: x.estado, idioma: x.idioma }; }
function clave(x) { return [x.coleccion_id, x.impresion_id, x.acabado, x.estado, x.idioma].join('|'); }
function describe(x) { return [ACAB[x.acabado] || x.acabado, x.estado, x.idioma && (IDN[x.idioma] || x.idioma)].filter(Boolean).join(' · '); }

var PAGINA = 200;   // lo más que da /api/copias de una vez: «Mostrar 50 más» pasado ese número pide varias páginas (desde=0, 200, 400…)
function consulta() {
  var q = new URLSearchParams({ orden: C.orden, juego: J.clave });
  if (C.k != null) q.set('coleccion', C.k);
  if (C.q) q.set('q', C.q);
  ['acabado', 'estado', 'idioma'].forEach(function (f) { if (C[f]) q.set(f, C[f]); });
  AVANZ.forEach(function (f) { if (C.f[f] != null && C.f[f] !== '') q.set(f, String(C.f[f])); });
  var pags = [];
  for (var d = 0; d < C.lim; d += PAGINA) {
    q.set('desde', String(d)); q.set('limite', String(Math.min(PAGINA, C.lim - d)));
    pags.push(U.api('/api/copias?' + q.toString()));
  }
  return Promise.all(pags).then(function (rs) {
    var mal = rs.filter(function (r) { return !r.ok; })[0]; if (mal) return mal;
    var r = rs[0]; r.data.filas = [].concat.apply([], rs.map(function (x) { return x.data.filas; }));
    return r;
  });
}

/* ---------- acciones sobre un lote ---------- */
function cambiar(x, modo, despues) {
  var txt = (modo === 'sumar' ? 'Añadida una ' : 'Quitada una ') + (x.acabado === 'normal' ? '' : ACAB[x.acabado].toLowerCase() + ' ') + 'de ' + x.nombre;
  U.post('/api/copias', Object.assign(lote(x), { cantidad: 1, modo: modo })).then(function (r) {
    if (!r.ok) { U.toast(U.errText(r)); return; }
    U.announce(txt + '. Quedan ' + r.data.cantidad + '.'); U.again(); if (despues) despues();
  });
}
function borrarLote(x) {
  confirmar('Borrar ' + U.plural(x.cantidad, 'copia', 'copias') + ' de «' + x.nombre + '»',
    'Se quita el lote ' + x.set + ' ' + x.numero + ' (' + describe(x) + ') de «' + x.coleccion + '». No toca tus mazos ni tus compras. No se puede deshacer.', 'Borrar', function (cerrar) {
      U.post('/api/copias/borrar', lote(x)).then(function (r) { cerrar(); if (!r.ok) return U.toast(U.errText(r)); U.toast('Lote borrado.'); U.announce('Lote de ' + x.nombre + ' borrado'); U.again(); });
    });
}
function cantidad(x, despues) {
  var h = U.h, nom = x.nombre, fo = x.acabado === 'normal' ? '' : ' ' + ACAB[x.acabado].toLowerCase();
  if (!x.editable) return h('span', { class: 'qn', 'aria-label': x.cantidad + ' copias' }, '×' + x.cantidad);
  return h('span', { class: 'qty' },
    h('button', { type: 'button', class: 'btn qb', 'aria-label': 'Quitar una' + fo + ' de ' + nom, 'data-key': 'menos-' + clave(x), onclick: function () { cambiar(x, 'restar', despues); } }, U.ic('minus')),
    h('span', { class: 'qn', 'aria-label': x.cantidad + ' copias' }, x.cantidad),
    h('button', { type: 'button', class: 'btn qb', 'aria-label': 'Añadir una' + fo + ' de ' + nom, 'data-key': 'mas-' + clave(x), onclick: function () { cambiar(x, 'sumar', despues); } }, U.ic('plus')));
}

/* Una carta = sus lotes de la misma colección, impresión, estado e idioma, uno por acabado (normal, foil…): en la tarjeta y en la lista
   salen juntos, cada acabado con su −/+ (el + de un acabado que aún no tienes crea su lote con ese estado e idioma). */
function grupos(filas) {
  var out = [], por = {};
  filas.forEach(function (x) {
    var k = [x.coleccion_id, x.impresion_id, x.estado, x.idioma].join('|');
    if (!por[k]) { por[k] = { base: x, lotes: {} }; out.push(por[k]); }
    por[k].lotes[x.acabado] = x;
  });
  return out;
}
function acabadosDe(g) {   // los dos primeros del juego (normal y foil/holo) y cualquier otro que ya tengas
  return J.acabados.filter(function (a, j) { return j < 2 || g.lotes[a]; });
}
function deUnAcabado(g, a) { return g.lotes[a] || Object.assign({}, g.base, { acabado: a, cantidad: 0, precio: null }); }
function sinAcabado(x) { return [x.estado, x.idioma && (IDN[x.idioma] || x.idioma)].filter(Boolean).join(' · '); }
function gclave(g) { return [g.base.coleccion_id, g.base.impresion_id, g.base.estado, g.base.idioma].join('|'); }
function cantidades(g, despues) {
  var h = U.h, nom = g.base.nombre;
  return h('div', { class: 'qrows' }, acabadosDe(g).map(function (a) {
    var x = deUnAcabado(g, a), et = ACAB[a] || a, fo = a === 'normal' ? '' : ' ' + et.toLowerCase();
    var lbl = h('span', { class: 'qlab' }, a === 'normal' ? null : h('span', { 'aria-hidden': 'true' }, '✦ '), et);
    if (!g.base.editable) return h('div', { class: 'qrow' }, lbl, h('span', { class: 'qn', 'aria-label': x.cantidad + ' ' + et.toLowerCase() }, x.cantidad));
    return h('div', { class: 'qrow' }, lbl, h('span', { class: 'qty' },
      h('button', { type: 'button', class: 'btn qb', disabled: !x.cantidad, 'aria-label': 'Quitar una' + fo + ' de ' + nom, 'data-key': 'menos-' + clave(x), onclick: function () { cambiar(x, 'restar', despues); } }, U.ic('minus')),
      h('span', { class: 'qn', 'aria-label': x.cantidad + ' ' + et.toLowerCase() }, x.cantidad),
      h('button', { type: 'button', class: 'btn qb', 'aria-label': 'Añadir una' + fo + ' de ' + nom, 'data-key': 'mas-' + clave(x), onclick: function () { cambiar(x, 'sumar', despues); } }, U.ic('plus'))));
  }), deseada(nom, gclave(g), despues));
}
/* «Wanted»: el deseo global de ese nombre (sin mazo, impresión ni acabado), el mismo de la pestaña Deseados. Solo Magic. */
function deseada(nom, k, despues) {
  var h = U.h, d = DES[nom], q = d ? d.cantidad : 0, mtg = J.clave === 'mtg';
  var hecho = function (r) {
    if (!r.ok) return U.toast(U.errText(r));
    if (r.data.borrado) delete DES[nom]; else DES[nom] = { id: r.data.id, cantidad: r.data.cantidad };   // la vista ampliada se repinta antes que la lista
    U.announce(nom + ': ' + (r.data.cantidad || 0) + ' deseadas'); U.again(); if (despues) despues(); };
  var menos = function () { if (!d) return; (q > 1 ? U.post('/api/deseos/' + d.id, { cantidad: q - 1 }) : U.post('/api/deseos/' + d.id + '/borrar', {})).then(hecho); };
  var mas = function () { U.post('/api/deseos', { nombre: nom, cantidad: 1 }).then(hecho); };
  return h('div', { class: 'qrow' + (mtg ? '' : ' off') }, h('span', { class: 'qlab' }, 'Deseadas'), h('span', { class: 'qty' },
    h('button', { type: 'button', class: 'btn qb', disabled: !mtg || !q, 'aria-label': 'Quitar una deseada de ' + nom + (mtg ? '' : ' (deseados solo en Magic)'), 'data-key': 'wmenos-' + k, onclick: menos }, U.ic('minus')),
    h('span', { class: 'qn', 'aria-label': mtg ? q + ' deseadas' : 'deseados solo en Magic' }, mtg ? q : '—'),
    h('button', { type: 'button', class: 'btn qb', disabled: !mtg, 'aria-label': 'Añadir una deseada de ' + nom + (mtg ? '' : ' (deseados solo en Magic)'), 'data-key': 'wmas-' + k, onclick: mas }, U.ic('plus'))));
}
function preciosG(g, m) {
  var l = acabadosDe(g).filter(function (a) { return g.lotes[a]; }).map(function (a) { var x = g.lotes[a]; return (a === 'normal' ? '' : '✦ ') + (x.precio == null ? 'sin precio' : dinero(x.precio, m)); });
  return l.join(' · ') + (l.length && Object.keys(g.lotes).some(function (a) { return g.lotes[a].precio != null; }) ? ' c/u' : '');
}
function borrarGrupo(g) {
  var l = Object.keys(g.lotes).map(function (a) { return g.lotes[a]; });
  if (l.length === 1) return borrarLote(l[0]);
  var x = g.base, n = l.reduce(function (s, y) { return s + y.cantidad; }, 0);
  confirmar('Borrar ' + U.plural(n, 'copia', 'copias') + ' de «' + x.nombre + '»',
    'Se quitan ' + U.plural(l.length, 'lote', 'lotes') + ' de ' + x.set + ' ' + x.numero + ' (' + l.map(function (y) { return ACAB[y.acabado] || y.acabado; }).join(', ') + ') de «' + x.coleccion + '». No toca tus mazos ni tus compras. No se puede deshacer.', 'Borrar', function (cerrar) {
      cerrar(); enBloque('/api/copias/editar', { lotes: l.map(lote), accion: 'borrar' }, function (d) { return 'Borradas ' + U.plural(d.copias, 'copia', 'copias') + '.'; });
    });
}
function titulo(x) { return [x.set + ' ' + x.numero, rareza(x.rareza)].filter(Boolean).join(' · '); }

/* Lo que se ve de un vistazo de una carta (G1/G2): total, foil, libres (Magic: las que no están en mazos construidos) y deseadas. */
function cuentas(g) {
  var l = Object.keys(g.lotes).map(function (a) { return g.lotes[a]; }), w = DES[g.base.nombre];
  var tot = l.reduce(function (s, y) { return s + y.cantidad; }, 0), foil = l.reduce(function (s, y) { return s + (y.acabado === 'normal' ? 0 : y.cantidad); }, 0);
  return { tot: tot, foil: foil, libres: g.base.en_mazos ? g.base.libres : null, des: w ? w.cantidad : 0 };
}
function insignias(n) {
  var h = U.h;
  return [n.foil ? h('span', { class: 'ins foil' }, '✦ ' + n.foil) : null, n.libres != null ? h('span', { class: 'ins' }, U.plural(n.libres, 'libre', 'libres')) : null,
    n.des ? h('span', { class: 'ins' }, '♡ ' + n.des) : null];
}
function cuentasTxt(n) {
  return [U.plural(n.tot, 'copia', 'copias'), n.foil ? n.foil + ' foil' : null, n.libres != null ? U.plural(n.libres, 'libre', 'libres') : null, n.des ? U.plural(n.des, 'deseada', 'deseadas') : null].filter(Boolean).join(', ');
}
function foto(x, imagenes, txt) {
  var h = U.h, img = imagenes && x.img ? h('img', { src: x.img, alt: '', width: '488', height: '680', loading: 'lazy', decoding: 'async', referrerpolicy: 'no-referrer' }) : null;
  if (img) img.addEventListener('error', function () { img.replaceWith(h('span', { class: 'cimg-txt' }, txt || null)); });
  return img || h('span', { class: 'cimg-txt' }, txt || null);
}
function fila(g, m, i) {
  var h = U.h, x = g.base, l = Object.keys(g.lotes).map(function (a) { return g.lotes[a]; }), todos = l.every(function (y) { return SEL[clave(y)]; });
  var nom = h('button', { type: 'button', class: 'btn link zoomb', 'data-key': 'zoom-' + gclave(g), 'aria-label': 'Ver ' + x.nombre + ' en grande', translate: 'no', lang: en(), onclick: function () { ampliar(i); } }, x.nombre);
  var sub = h('span', { class: 'sub' }, [titulo(x), sinAcabado(x), C.k == null ? U.nomCol(x.coleccion) : null, preciosG(g, m)].filter(Boolean).join(' · '));
  var imgs = datos.cols && datos.cols.imagenes;
  // la miniatura repite el botón del nombre: fuera del orden de tabulación y del lector
  var mini = imgs ? h('button', { type: 'button', class: 'cimg xs', tabindex: '-1', 'aria-hidden': 'true', onclick: function () { ampliar(i); } }, foto(x, true)) : null;
  if (!(C.editar && x.editable)) {   // consulta (G1): miniatura, nombre, set·nº…, insignias y ×N; se edita en la vista ampliada o con «Editar cantidades»
    var n = cuentas(g);
    return h('li', { class: 'crow cq' }, mini, h('div', { class: 'in' }, nom, sub),
      h('div', { class: 'cqn' }, h('span', { class: 'qn', 'aria-label': cuentasTxt(n) }, '×' + n.tot), h('span', { class: 'inss', 'aria-hidden': 'true' }, insignias(n))));
  }
  var ck = h('input', { type: 'checkbox', class: 'ck', 'aria-label': 'Elegir ' + x.nombre + ' (' + titulo(x) + ')', checked: todos, 'data-key': 'ck-' + gclave(g),
    onchange: function (ev) { l.forEach(function (y) { if (ev.target.checked) SEL[clave(y)] = lote(y); else delete SEL[clave(y)]; }); U.again(); } });
  return h('li', { class: 'crow chk' }, ck, h('div', { class: 'in' }, nom, sub),
    h('div', { class: 'acts' }, cantidades(g), h('button', { type: 'button', class: 'btn quiet qb', 'aria-label': 'Borrar ' + x.nombre + ' (' + titulo(x) + ')', 'data-key': 'del-' + gclave(g), onclick: function () { borrarGrupo(g); } }, U.ic('trash'))));
}
/* Rejilla (G2): la carta con insignias encima (×N, ✦ foil, «N libres», ♡ deseadas) y debajo solo nombre y set·nº */
function carta(g, m, imagenes, i) {
  var h = U.h, x = g.base, n = cuentas(g);
  return h('li', { class: 'ccard' }, h('button', { type: 'button', class: 'cimg', 'data-key': 'zoomg-' + gclave(g), 'aria-label': 'Ver ' + x.nombre + ' en grande (' + cuentasTxt(n) + ')', onclick: function () { ampliar(i); } },
      foto(x, imagenes), h('span', { class: 'qsum inss', 'aria-hidden': 'true' }, h('span', { class: 'ins tot' }, '×' + n.tot), insignias(n))),
    h('b', { translate: 'no', lang: en() }, x.nombre), h('span', { class: 'sub' }, [x.set + ' ' + x.numero, C.k == null ? U.nomCol(x.coleccion) : null].filter(Boolean).join(' · ')));
}

function enBloque(ruta, cuerpo, ok) {
  U.post(ruta, cuerpo).then(function (r) {
    if (!r.ok) return U.toast(U.errText(r));
    SEL = {}; U.toast(ok(r.data)); U.announce(ok(r.data)); U.again();
  });
}
function barraLotes() {
  var h = U.h, l = Object.keys(SEL).map(function (k) { return SEL[k]; });
  if (!l.length) return null;
  var pedir = function (titulo, etiqueta, lista, fn) {
    var s = h('select', { id: 'blq-s' }, opciones(lista, lista[0][0])), go = h('button', { class: 'btn primary', type: 'button', 'data-key': 'dlg-go' }, etiqueta);
    var dlg = dialogo(titulo, h('div', null, h('label', { for: 'blq-s' }, 'Elige'), s), go);
    go.addEventListener('click', function () { dlg.close(); fn(s.value); });
  };
  var otras = propias().map(function (k) { return [String(k.id), k.nombre]; });
  return h('div', { class: 'acts bloque', role: 'region', 'aria-label': 'Acciones con los lotes elegidos' },
    h('b', null, U.plural(l.length, 'lote elegido', 'lotes elegidos')),
    U.btn('Mover a…', { icon: 'move', key: 'blq-mover', on: function () { pedir('Mover ' + U.plural(l.length, 'lote', 'lotes'), 'Mover', otras, function (v) {
      enBloque('/api/copias/mover', { lotes: l, destino: Number(v) }, function (d) { return 'Movidas ' + U.plural(d.copias, 'copia', 'copias') + '.'; }); }); } }),
    U.btn('Estado…', { key: 'blq-estado', on: function () { pedir('Cambiar el estado', 'Cambiar', ESTADOS, function (v) {
      enBloque('/api/copias/editar', { lotes: l, accion: 'estado', estado: v }, function (d) { return 'Estado cambiado en ' + U.plural(d.lotes, 'lote', 'lotes') + '.'; }); }); } }),
    U.btn('Idioma…', { key: 'blq-idioma', on: function () { pedir('Cambiar el idioma', 'Cambiar', IDIOMAS, function (v) {
      enBloque('/api/copias/editar', { lotes: l, accion: 'idioma', idioma: v }, function (d) { return 'Idioma cambiado en ' + U.plural(d.lotes, 'lote', 'lotes') + '.'; }); }); } }),
    U.btn('Borrar', { cls: 'quiet', icon: 'trash', key: 'blq-borrar', on: function () {
      confirmar('Borrar ' + U.plural(l.length, 'lote', 'lotes'), 'Se quitan de sus colecciones. No toca tus mazos ni tus compras.', 'Borrar', function (cerrar) {
        cerrar(); enBloque('/api/copias/editar', { lotes: l, accion: 'borrar' }, function (d) { return 'Borradas ' + U.plural(d.copias, 'copia', 'copias') + '.'; });
      });
    } }),
    U.btn('Quitar la selección', { cls: 'quiet', key: 'blq-nada', on: function () { SEL = {}; U.again(); } }));
}

/* ---------- diálogos ---------- */
function dialogo(titulo, cuerpo, acciones) {
  var h = U.h, dlg = document.getElementById('dlg'); dlg.textContent = '';
  dlg.appendChild(h('form', { method: 'dialog', class: 'dlg-in', onsubmit: function (ev) { ev.preventDefault(); } }, h('h2', { id: 'dlg-t' }, titulo), cuerpo,
    h('div', { class: 'acts dlg-acts' }, h('button', { class: 'btn', type: 'button', 'data-key': 'dlg-cancel', onclick: function () { dlg.close(); } }, 'Cancelar'), acciones)));
  dlg.setAttribute('aria-labelledby', 'dlg-t'); dlg.removeAttribute('aria-describedby'); dlg.onkeydown = dlg.onclose = dlg.onclick = null;
  if (!dlg.open) dlg.showModal();   // la vista ampliada se repinta (flechas, −/+, borrar) sin cerrar el diálogo
  return dlg;
}
function confirmar(titulo, texto, etiqueta, fn, cls) {
  var go = U.h('button', { class: 'btn ' + (cls || 'danger'), type: 'button', 'data-key': 'dlg-go' }, etiqueta);
  var dlg = dialogo(titulo, U.h('p', { id: 'dlg-d' }, texto), go); dlg.setAttribute('aria-describedby', 'dlg-d');
  go.addEventListener('click', function () { go.disabled = true; fn(function () { dlg.close(); }); });
}
function pedirNombre(titulo, inicial, etiqueta, fn) {
  var h = U.h, inp = h('input', { id: 'dlg-nombre', class: 'inp', maxlength: '60', required: true, value: inicial || '', autocomplete: 'off' }), err = h('p', { class: 'small', 'aria-live': 'polite' });
  var go = h('button', { class: 'btn primary', type: 'submit', 'data-key': 'dlg-go' }, etiqueta);
  var dlg = dialogo(titulo, h('div', null, h('label', { for: 'dlg-nombre' }, 'Nombre (1 a 60 caracteres)'), inp, err), go);
  var hecho = function (ev) { if (ev) ev.preventDefault(); fn(inp.value, function (r) { if (r.ok) { dlg.close(); return; } err.textContent = U.errText(r); inp.focus(); }); };
  go.addEventListener('click', hecho); inp.addEventListener('keydown', function (ev) { if (ev.key === 'Enter') hecho(ev); });
  setTimeout(function () { inp.focus(); }, 0);
}
function nuevaColeccion(despues) {
  pedirNombre('Nueva colección', '', 'Crear', function (n, fin) {
    U.post('/api/colecciones', { nombre: n, juego: J.clave }).then(function (r) { fin(r); if (!r.ok) return; C.k = r.data.id; hash(); U.toast('Colección «' + r.data.nombre + '» creada.'); if (despues) despues(); else U.again(); });
  });
}
function renombrar(k) {
  pedirNombre('Renombrar «' + k.nombre + '»', k.nombre, 'Renombrar', function (n, fin) {
    U.post('/api/colecciones/' + k.id + '/renombrar', { nombre: n }).then(function (r) { fin(r); if (r.ok) { U.toast('Renombrada.'); U.again(); } });
  });
}
function borrarColeccion(k) {
  var h = U.h, otras = propias().filter(function (x) { return x.id !== k.id; });
  var s = k.copias && otras.length ? h('select', { id: 'brk-s' }, opciones([['', 'Borrarlas con ella']].concat(otras.map(function (x) { return [String(x.id), 'Moverlas a «' + x.nombre + '»']; })), '')) : null;
  var go = h('button', { class: 'btn danger', type: 'button', 'data-key': 'dlg-go' }, 'Borrar colección');
  var dlg = dialogo('Borrar la colección «' + k.nombre + '»', h('div', null,
    h('p', { id: 'dlg-d' }, k.copias ? 'Tiene ' + U.plural(k.copias, 'copia', 'copias') + ' en ' + U.plural(k.filas, 'lote', 'lotes') + '. Los mazos y las compras no se tocan.' : 'Está vacía.'),
    s ? h('label', { for: 'brk-s' }, 'Sus cartas') : null, s), go);
  dlg.setAttribute('aria-describedby', 'dlg-d');
  go.addEventListener('click', function () {
    go.disabled = true;
    U.post('/api/colecciones/' + k.id + '/borrar', s && s.value ? { mover_a: Number(s.value) } : { confirmar: true }).then(function (r) {
      dlg.close(); if (!r.ok) return U.toast(U.errText(r));
      C.k = s && s.value ? Number(s.value) : null; SEL = {}; hash(); U.toast(r.data.movidas ? 'Colección borrada; ' + U.plural(r.data.movidas, 'copia movida', 'copias movidas') + '.' : 'Colección borrada.'); U.again();
    });
  });
}
/* Riftbound: CSV de colección (Set,CollectorNumber,Quantity,FoilQuantity,Provider) a una colección propia. Primero la vista previa
   (simular: cuántas copias entran y qué filas no están en el catálogo); «Importar» solo se activa tras ella, con lo mismo. */
function importarRb() {
  var h = U.h, cols = propias();
  if (!cols.length) { confirmar('Importar CSV', 'Primero crea una colección de Riftbound donde entren las cartas.', 'Nueva colección', function (fin) { fin(); nuevaColeccion(importarRb); }, 'primary'); return; }
  var file = h('input', { type: 'file', id: 'imp-f', accept: '.csv,text/csv', 'data-key': 'imp-f' });
  var txt = h('textarea', { id: 'imp-txt', class: 'inp', rows: '5', spellcheck: 'false', 'data-key': 'imp-txt', placeholder: 'Set,CollectorNumber,Quantity,FoilQuantity,Provider\nVEN,61,0,1,RiftboundSQLite' });
  var modo = h('select', { id: 'imp-modo' }, opciones([['anadir', 'Añadir a lo que hay'], ['reemplazar', 'Reemplazar lo que tiene la colección']], 'anadir'));
  var dest = h('select', { id: 'imp-dest' }, opciones(cols.map(function (k) { return [String(k.id), k.nombre]; }), String(actual() && actual().editable ? C.k : cols[0].id)));
  var res = h('div', { id: 'imp-res', 'aria-live': 'polite' });
  var ver = h('button', { class: 'btn', type: 'button', 'data-key': 'imp-ver' }, 'Vista previa');
  var go = h('button', { class: 'btn primary', type: 'button', 'data-key': 'dlg-go', disabled: true }, U.ic('upload'), 'Importar');
  var dlg = dialogo('Importar CSV de Riftbound', h('div', { style: { display: 'grid', gap: 'var(--s-3)' } },
    h('p', { class: 'small' }, 'CSV de colección de Riftbound (Set,CollectorNumber,Quantity,FoilQuantity,Provider): Quantity entra como normal y FoilQuantity como foil. Las filas que no están en el catálogo se saltan y se listan.'),
    h('div', { class: 'altagrid' }, h('label', { for: 'imp-dest' }, 'Colección', dest), h('label', { for: 'imp-modo' }, 'Modo', modo)),
    h('div', { class: 'altagrid', style: { gridTemplateColumns: '1fr' } }, h('label', { for: 'imp-f' }, 'Fichero (máximo 1 MB)', file), h('label', { for: 'imp-txt' }, 'O pega el CSV', txt)),
    res), [ver, go]);
  var texto = null;
  function cambia() { texto = null; go.disabled = true; res.textContent = ''; }
  [file, txt, modo, dest].forEach(function (x) { x.addEventListener(x === txt ? 'input' : 'change', cambia); });
  function enviar(simular, t) {
    var q = new URLSearchParams({ modo: modo.value, destino: dest.value }); if (simular) q.set('simular', 'true');
    return U.api('/api/copias/importar?' + q.toString(), { method: 'POST', headers: { 'Content-Type': 'text/csv' }, body: t });
  }
  function fallo(r) { res.textContent = ''; res.appendChild(U.banner('error', 'No se pudo importar', (r.data && r.data.linea ? 'Línea ' + r.data.linea + ': ' : '') + U.errText(r))); }
  function previa(t) {
    ver.disabled = true;
    enviar(true, t).then(function (r) {
      ver.disabled = false; if (!r.ok) return fallo(r);
      var d = r.data; texto = t; go.disabled = !d.copias; res.textContent = '';
      res.appendChild(h('div', { class: 'imp-prev' },
        h('p', null, 'Entran ' + U.plural(d.copias, 'copia', 'copias') + ' de ' + d.total + ' en el CSV (' + d.normal + ' normales y ' + d.foil + ' foil, ' + U.plural(d.filas, 'fila', 'filas') + ') en «' + d.coleccion + '».'),
        d.quitadas ? h('p', null, 'Reemplazar quita antes las ' + U.plural(d.quitadas, 'copia', 'copias') + ' que tiene ahora.') : null,
        d.no_encontradas.length ? h('div', null, h('p', null, 'No encontradas en el catálogo (' + d.no_encontradas.length + '), no entran:'),
          h('ul', { class: 'small', id: 'imp-no' }, d.no_encontradas.map(function (x) { return h('li', null, x); }))) : null));
      U.announce('Vista previa lista');
    });
  }
  ver.addEventListener('click', function () {
    var f = file.files && file.files[0]; res.textContent = '';
    if (!f && !txt.value.trim()) { res.appendChild(U.banner('error', 'Elige un fichero o pega el CSV', null)); return; }
    if (f && f.size > 1000000) { res.appendChild(U.banner('error', 'El fichero pesa más de 1 MB', null)); return; }
    if (!f) return previa(txt.value);
    var rd = new FileReader(); rd.onload = function () { previa(String(rd.result)); }; rd.readAsText(f);
  });
  go.addEventListener('click', function () {
    if (texto == null) return; go.disabled = true;
    enviar(false, texto).then(function (r) {
      if (!r.ok) { go.disabled = false; return fallo(r); }
      dlg.close(); C.k = Number(dest.value); hash();
      U.toast('Importadas ' + U.plural(r.data.copias, 'copia', 'copias') + (r.data.no_encontradas.length ? '; ' + U.plural(r.data.no_encontradas.length, 'fila no encontrada', 'filas no encontradas') + '.' : '.'));
      U.announce('CSV importado'); U.again();
    });
  });
}
function importar() {
  if (J.clave === 'riftbound') return importarRb();
  var h = U.h, file = h('input', { type: 'file', id: 'imp-f', accept: '.csv,text/csv', 'data-key': 'imp-f' }), err = h('div', { 'aria-live': 'polite' });
  var modo = h('select', { id: 'imp-modo' }, opciones([['anadir', 'Añadir a lo que hay'], ['reemplazar', 'Reemplazar las colecciones del fichero']], 'anadir'));
  var dest = h('select', { id: 'imp-dest' }, opciones([['', 'Las que dice el fichero (se crean si faltan)']].concat(propias().map(function (k) { return [String(k.id), 'Todo a «' + k.nombre + '»']; })), C.k != null && actual() && actual().editable ? String(C.k) : ''));
  var go = h('button', { class: 'btn primary', type: 'button', 'data-key': 'dlg-go' }, U.ic('upload'), 'Importar');
  var dlg = dialogo('Importar CSV', h('div', null,
    h('p', { class: 'small' }, 'CSV de Fortuna (coleccion,cantidad,acabado,estado,idioma,nombre,set,numero,scryfall_id,precio_compra,moneda) o el de GatheRs (Set,CollectorNumber,Quantity,FoilQuantity,Provider; necesita una colección de destino). Todo o nada: si una línea falla, no se cambia nada.'),
    h('label', { for: 'imp-f' }, 'Fichero (máximo 5 MB)'), file, h('label', { for: 'imp-modo' }, 'Modo'), modo, h('label', { for: 'imp-dest' }, 'Destino'), dest, err), go);
  go.addEventListener('click', function () {
    var f = file.files && file.files[0]; err.textContent = '';
    if (!f) { err.appendChild(U.banner('error', 'Elige un fichero', null)); return; }
    if (f.size > 5000000) { err.appendChild(U.banner('error', 'El fichero pesa más de 5 MB', null)); return; }
    var rd = new FileReader(); go.disabled = true;
    rd.onload = function () {
      var q = new URLSearchParams({ modo: modo.value }); if (dest.value) q.set('destino', dest.value);
      U.api('/api/copias/importar?' + q.toString(), { method: 'POST', headers: { 'Content-Type': 'text/csv' }, body: String(rd.result) }).then(function (r) {
        go.disabled = false;
        if (!r.ok) { err.appendChild(U.banner('error', 'No se pudo importar', (r.data && r.data.linea ? 'Línea ' + r.data.linea + ': ' : '') + U.errText(r))); return; }
        dlg.close(); U.toast('Importadas ' + U.plural(r.data.copias, 'copia', 'copias') + ' en ' + U.plural(r.data.filas, 'lote', 'lotes') + '.'); U.announce('CSV importado'); U.again();
      });
    };
    rd.readAsText(f);
  });
}

/* Vista ampliada: la carta en grande, su ficha, sus precios (moneda, fuente y fecha), tus lotes de esa carta (−/+ y borrar) y, en Magic,
   cuántas están libres y en qué mazos. <dialog> nativo (foco atrapado, Esc cierra); ←/→ pasan de carta; al cerrar, el foco vuelve a la carta. */
function zoomKey(g) { return (C.vista === 'rejilla' ? 'zoomg-' : 'zoom-') + gclave(g); }
function ampliar(i, fija) {
  var g = fija || LISTA[i]; if (!g) return; var x = g.base;
  var h = U.h, dlg0 = document.getElementById('dlg'), ae = document.activeElement;
  var foco = dlg0.open && dlg0.contains(ae) && ae.dataset ? ae.dataset.key : null;   // tras −/+ el foco sigue en el mismo botón
  var repinta = fija && dlg0.open;
  var qs = new URLSearchParams({ impresion_id: x.impresion_id }).toString();
  Promise.all([U.api('/api/cartas/ampliada?' + qs), U.api('/api/compras?' + qs)]).then(function (rr) {
    var r = rr[0], cps = rr[1].ok ? rr[1].data.filas : [];
    if (repinta && !dlg0.open) return;   // se cerró mientras llegaba el repintado (tras −/+): no se vuelve a abrir
    if (!r.ok) { U.toast(U.errText(r)); return; }
    var d = r.data, otra = function () { ampliar(i, g); };
    var img = d.img ? h('img', { src: d.img, alt: d.nombre, width: '488', height: '680', decoding: 'async', referrerpolicy: 'no-referrer' }) : null;
    if (img) img.addEventListener('error', function () { img.replaceWith(h('span', { class: 'cimg-txt', translate: 'no' }, d.nombre)); });
    var campo = function (et, v) {
      if (et === 'Rareza') return [h('dt', null, et), h('dd', null, h('span', { class: 'rar' + (RCLS[String(v).toLowerCase()] ? ' r-' + RCLS[String(v).toLowerCase()] : '') }, rareza(v)))];
      return [h('dt', null, et), h('dd', { class: et === 'Texto' ? 'reglas' : null, lang: et === 'Artista' ? null : en() }, Array.isArray(v) ? v.map(function (y) { return U.tag(String(y)); }) : String(v))];
    };
    var dl = h('dl', { class: 'zfields' }, campo('Set', d.set_nombre ? d.set_nombre + ' (' + d.set + ')' : d.set), campo('Número', d.numero), d.campos.map(function (c) { return campo(c[0], c[1]); }));
    var precios = h('ul', { class: 'zprecios', 'aria-label': 'Precios' }, d.precios.length ? d.precios.map(function (p) {
      return h('li', null, (ACAB[p.acabado] || p.acabado) + ': ' + dinero(p.valor, p.moneda) + ' · ' + (FUENTE[p.fuente] || p.fuente) + ', ' + U.fecha(p.fecha));
    }) : h('li', null, 'Sin precio.'));
    var lotes = h('ul', { class: 'invlist clist', 'aria-label': 'Tus lotes de esta carta' }, d.lotes.map(function (l) {
      return h('li', { class: 'crow' }, h('div', { class: 'in' }, h('b', null, l.set + ' ' + l.numero), h('span', { class: 'sub' }, [describe(l), U.nomCol(l.coleccion)].filter(Boolean).join(' · '))),
        h('div', { class: 'acts' }, cantidad(l, otra), l.editable ? h('button', { type: 'button', class: 'btn quiet qb', 'aria-label': 'Borrar el lote de ' + l.nombre + ' (' + describe(l) + ')', 'data-key': 'zdel-' + clave(l), onclick: function () { borrarLote(l); } }, U.ic('trash')) : null));
    }));
    var mz = d.mazos ? h('p', { class: 'small' }, U.plural(d.mazos.libres, 'libre', 'libres') + ' de ' + d.mazos.tengo + (d.mazos.en_uso.length ? ' · en mazos construidos: ' : ' · en ningún mazo construido'),
      d.mazos.en_uso.map(function (u, j) { return [j ? ', ' : '', h('a', { href: '#/mtg/mazos/' + encodeURIComponent(u.id) }, u.titulo + ' (' + u.copias + ')')]; })) : null;
    var mios = d.lotes.filter(function (l) { return l.editable; });
    var todosFuera = mios.length > 1 ? U.btn('Eliminar todos los lotes de esta carta', { cls: 'quiet', icon: 'trash', key: 'zdel-todos', on: function () {
      var n = mios.reduce(function (a, l) { return a + l.cantidad; }, 0);
      confirmar('Eliminar todos los lotes de «' + d.nombre + '»', 'Se quitan ' + U.plural(mios.length, 'lote', 'lotes') + ' (' + U.plural(n, 'copia', 'copias') + ') de tus colecciones propias: ' +
        mios.map(function (l) { return l.set + ' ' + l.numero + ' ' + describe(l) + ' en «' + l.coleccion + '»'; }).join('; ') + '. Las de GatheRs no se tocan, ni tus mazos ni tus compras. No se puede deshacer.', 'Eliminar todos', function (cerrar) {
          cerrar(); enBloque('/api/copias/editar', { lotes: mios.map(lote), accion: 'borrar' }, function (r) { return 'Borradas ' + U.plural(r.copias, 'copia', 'copias') + ' de ' + d.nombre + '.'; });
        });
    } }) : null;
    var paso = function (k, et, ic) { return !g.vuelta && LISTA[i + k] ? U.btn(et, { icon: ic, key: 'zoom-' + (k < 0 ? 'ant' : 'sig'), on: function () { ampliar(i + k); } }) : null; };
    var dlg = dialogo(d.nombre, h('div', { class: 'zoom' },
      h('div', { class: 'cimg zimg' }, img || h('span', { class: 'cimg-txt', translate: 'no' }, d.nombre)),
      h('div', { class: 'zinfo' }, dl, h('h3', null, 'Precio'), precios, mz, h('div', { class: 'qrows' }, deseada(d.nombre, 'z', otra)),
        J.clave === 'mtg' ? null : h('p', { class: 'small' }, 'Deseadas solo existe para Magic por ahora.'), h('h3', null, 'Tus lotes'),
        d.lotes.length ? lotes : h('p', { class: 'small' }, 'No tienes ningún lote de esta carta.'), todosFuera,
        cps.length ? [h('h3', null, 'Compras'), compras({ filas: cps })] : null)),
      [paso(-1, 'Anterior', 'back'), paso(1, 'Siguiente', null)]);
    dlg.querySelector('form').classList.add('wide');
    dlg.querySelector('[data-key=dlg-cancel]').textContent = 'Cerrar';
    // salida siempre a la vista: botón arriba (pegado al hacer scroll en móvil) y tocar fuera del cuadro; Esc ya cierra (dialog nativo)
    dlg.querySelector('form').prepend(h('div', { class: 'zclose' }, h('button', { type: 'button', class: 'btn quiet', 'data-key': 'zoom-x', 'aria-label': 'Cerrar la vista ampliada', onclick: function () { dlg.close(); } }, U.ic('x'), 'Cerrar')));
    dlg.onclick = function (ev) { if (ev.target === dlg) dlg.close(); };
    dlg.onkeydown = function (ev) {
      if (/^(INPUT|SELECT|TEXTAREA)$/.test(ev.target.tagName)) return;
      var k = ev.key === 'ArrowLeft' ? -1 : ev.key === 'ArrowRight' ? 1 : 0;
      if (k && !g.vuelta && LISTA[i + k]) { ev.preventDefault(); ampliar(i + k); }
    };
    dlg.onclose = function () {   // tras −/+ la lista se repintó: se busca la tarjeta por su data-key
      var y = g.vuelta ? g : LISTA[i] || g, b = document.querySelector('[data-key="' + (y.vuelta || zoomKey(y)).replace(/"/g, '') + '"]');
      if (b) b.focus();
    };
    var f = foco && dlg.querySelector('[data-key="' + foco.replace(/"/g, '') + '"]'); if (f) f.focus();
    if (!fija) U.announce(d.nombre + ', ' + d.set + ' ' + d.numero);   // al pasar de carta; tras −/+ ya se anuncia la cantidad
  });
}

/* Alta: buscar el nombre, elegir la impresión y el lote. */
function alta() {
  if (!propias().length) { nuevaColeccion(alta); return; }
  var h = U.h, st = { nombre: null, imp: null }, t;
  var ayuda = 'Escribe al menos 2 letras (en inglés' + (J.clave === 'mtg' ? ', como en Scryfall).' : ').');
  var q = h('input', { id: 'alta-q', class: 'inp', type: 'search', autocomplete: 'off', maxlength: '100', placeholder: J.clave === 'mtg' ? 'p. ej. Sol Ring' : '', 'aria-describedby': 'alta-ayuda', 'aria-controls': 'alta-nombres' });
  var nombres = h('ul', { id: 'alta-nombres', class: 'pickl', 'aria-label': 'Nombres encontrados' }), imps = h('div', { class: 'pickl' }), nota = h('p', { id: 'alta-ayuda', class: 'small', 'aria-live': 'polite' }, ayuda);
  var kSel = h('select', { id: 'alta-k' }, opciones(propias().map(function (k) { return [String(k.id), k.nombre]; }), String(C.k != null && actual() && actual().editable ? C.k : propias()[0].id)));
  var aSel = h('select', { id: 'alta-a' }, opciones(J.acabados.map(function (a) { return [a, ACAB[a] || a]; }), 'normal'));
  var eSel = h('select', { id: 'alta-e' }, opciones(ESTADOS, '')), iSel = h('select', { id: 'alta-i' }, opciones(IDIOMAS, ''));
  var n = h('input', { id: 'alta-n', class: 'inp num', type: 'number', min: '1', max: '10000', value: '1', inputmode: 'numeric' });
  var err = h('div', { 'aria-live': 'polite' });
  var go = h('button', { class: 'btn primary', type: 'button', 'data-key': 'dlg-go', disabled: true }, U.ic('plus'), 'Añadir');
  function miniatura(url) {
    if (!url) return null;
    var m = h('img', { class: 'imini', src: url, alt: '', width: '488', height: '680', loading: 'lazy', decoding: 'async', referrerpolicy: 'no-referrer' });
    m.addEventListener('error', function () { m.remove(); });
    return m;
  }
  function elegirNombre(nom) {
    st.nombre = nom; st.imp = null; go.disabled = true; imps.textContent = ''; nota.textContent = 'Buscando impresiones de ' + nom + '…';
    U.api('/api/cartas/impresiones?' + new URLSearchParams({ nombre: nom, juego: J.clave }).toString()).then(function (r) {
      if (!r.ok) { nota.textContent = U.errText(r); return; }
      var l = r.data.impresiones; nota.textContent = U.plural(l.length, 'impresión', 'impresiones') + ' de ' + nom + (r.data.sin_red ? ' (sin conexión: solo las que ya conoce Fortuna)' : '') + '.';
      imps.appendChild(h('fieldset', { class: 'fmtset' }, h('legend', null, 'Impresión'), l.map(function (x, i) {
        var radio = h('input', { type: 'radio', name: 'alta-imp', value: String(i), 'data-key': 'alta-imp-' + i, onchange: function () { st.imp = x; go.disabled = false; } });
        var mini = x.img ? h('img', { class: 'imini', src: x.img, alt: '', width: '488', height: '680', loading: 'lazy', decoding: 'async', referrerpolicy: 'no-referrer' }) : null;   // alt vacío: el texto de al lado ya la nombra
        if (mini) mini.addEventListener('error', function () { mini.remove(); });
        return h('label', { class: 'radio' }, radio, mini, h('span', { class: 'rl' }, h('b', null, x.set + ' ' + x.numero), h('small', { translate: 'no' }, x.nombre)));
      })));
      if (l.length === 1) { imps.querySelector('input').checked = true; st.imp = l[0]; go.disabled = false; }
    });
  }
  q.addEventListener('input', function () {
    clearTimeout(t); var v = q.value.trim(); nombres.textContent = '';
    if (v.length < 2) { nota.textContent = ayuda; return; }
    t = setTimeout(function () {
      U.api('/api/cartas/buscar?' + new URLSearchParams({ q: v, juego: J.clave }).toString()).then(function (r) {
        if (!r.ok || q.value.trim() !== v) return;
        nombres.textContent = '';
        r.data.nombres.forEach(function (nom, i) { nombres.appendChild(h('li', null, h('button', { type: 'button', class: 'btn quiet pickb', 'data-key': 'alta-nom-' + i, translate: 'no', onclick: function () { elegirNombre(nom); } }, miniatura((r.data.imagenes || {})[nom]), nom))); });
        nota.textContent = r.data.nombres.length ? U.plural(r.data.nombres.length, 'nombre', 'nombres') + ': elige uno.' : 'Ningún nombre coincide' + (r.data.sin_red ? ' entre las cartas que conoce Fortuna (sin conexión).' : '.') + (r.data.aviso ? ' ' + r.data.aviso : '');
      });
    }, 350);
  });
  var dlg = dialogo('Añadir cartas', h('div', null,
    h('label', { for: 'alta-q' }, 'Nombre de la carta'), q, nota, nombres, imps,
    h('div', { class: 'altagrid' },
      h('label', { for: 'alta-k' }, 'Colección', kSel), h('label', { for: 'alta-n' }, 'Cantidad', n),
      h('label', { for: 'alta-a' }, 'Acabado', aSel), h('label', { for: 'alta-e' }, 'Estado', eSel), h('label', { for: 'alta-i' }, 'Idioma', iSel)), err), go);
  dlg.querySelector('form').classList.add('wide');
  go.addEventListener('click', function () {
    var cant = Number(n.value); err.textContent = '';
    if (!st.imp) return; if (!(cant >= 1 && cant <= 10000 && Math.floor(cant) === cant)) { err.appendChild(U.banner('error', 'Cantidad entre 1 y 10 000', null)); n.focus(); return; }
    var cuerpo = { coleccion_id: Number(kSel.value), cantidad: cant, acabado: aSel.value, estado: eSel.value, idioma: iSel.value, modo: 'sumar' };
    if (st.imp.scryfall_id) cuerpo.scryfall_id = st.imp.scryfall_id; else cuerpo.impresion_id = st.imp.impresion_id;
    go.disabled = true;
    U.post('/api/copias', cuerpo).then(function (r) {
      go.disabled = false;
      if (!r.ok) { err.appendChild(U.banner('error', 'No se pudo añadir', U.errText(r))); return; }
      U.toast('Añadidas ' + cant + ' de ' + r.data.nombre + ' (ahora ' + r.data.cantidad + ').'); U.announce(cant + ' ' + r.data.nombre + ' añadidas');
      q.value = ''; nombres.textContent = ''; imps.textContent = ''; st.imp = null; go.disabled = true; n.value = '1'; q.focus(); U.again();
    });
  });
  setTimeout(function () { q.focus(); }, 0);
}

/* ---------- la vista ---------- */
function cabecera(cols, k) {
  var m = cols.precios.moneda, t = k || cols.total;
  var dias = cols.precios.dias, h = U.h;
  return h('div', null,   // con «Todas», las cifras ya están en el resumen de arriba: aquí solo las de la colección elegida
    k ? h('dl', { class: 'stats big' }, U.statTile(t.copias, 'copias'), U.statTile(valorTxt(t, m), 'valor'), U.statTile(t.sin_precio, 'sin precio'),
      k.coste != null ? U.statTile(dinero(k.coste, m), 'coste') : null, k.beneficio != null ? U.statTile(dinero(k.beneficio, m), 'beneficio') : null) : null,
    k && t.sin_precio && t.sin_precio >= t.copias ? h('p', { class: 'small' }, sinPrecioTxt(t)) : null,
    k && k.aviso ? h('p', { class: 'small' }, 'Coste y beneficio: ' + k.aviso + '. Edita la moneda de esas compras en la vista ampliada de cada carta (sección Compras).') : null,
    k && k.beneficio != null && t.sin_precio ? h('p', { class: 'small' }, 'El beneficio no cuenta las ' + t.sin_precio + ' copias sin precio.') : null,
    h('div', { class: 'preciosf' }, h('details', { class: 'small precios' }, h('summary', null, 'Precios: ' + (cols.precios.fecha ? (FUENTE[cols.precios.fuente] || cols.precios.fuente) + ', ' + (dias ? 'de hace ' + U.plural(dias, 'día', 'días') : 'de hoy') : 'todavía no hay')), (cols.precios.fecha ? 'Precios de ' + (FUENTE[cols.precios.fuente] || cols.precios.fuente) + ' en ' + m + ', ' + (dias ? 'de hace ' + U.plural(dias, 'día', 'días') : 'de hoy') + '.' : 'Todavía no hay precios.') +
      ' Lo que no tiene precio en ' + m + ' no se suma con otra moneda: cuenta como «sin precio». '),
    // fuera del <details>: plegado no se veía (Pokémon no tiene nada que cargar hasta que añades cartas)
    U.btn('Actualizar precios', { cls: 'quiet', icon: 'sync', key: 'precios', on: function (ev) {
      var b = ev.currentTarget; b.disabled = true; U.announce('Actualizando precios');
      U.post('/api/precios/actualizar', { juego: J.clave }).then(function (r) { b.disabled = false; U.toast(!r.ok ? U.errText(r) : r.data.aviso || (r.data.pedidas ? 'Precios actualizados.' : 'Los precios ya son de hoy.')); U.again(); });
    } })));
}
/* Valor honesto (R2): sin copias o si nada tiene precio, «—» (la causa va al lado), nunca «0,00 €». */
function valorTxt(t, m) { return !t.copias || (!t.valor && t.sin_precio >= t.copias) ? '—' : dinero(t.valor, m); }
function sinPrecioTxt(t) {
  if (!t.sin_precio) return null;
  return t.sin_precio >= t.copias ? 'Sin precios: actualiza los precios o revisa la moneda.' : U.plural(t.sin_precio, 'copia', 'copias') + ' sin precio (no cuentan en el valor).';
}
/* Resumen (arriba de Colección): cartas, libres, en mazos y valor estimado de mercado SOLO del juego activo, y una tarjeta por colección
   de ese juego (más «Todas»), que la abre. Las de otro juego no salen: se ven al cambiar de juego arriba. */
function resumen(cols) {
  var h = U.h, m = cols.precios.moneda, t0 = cols.total;
  var ks = cols.colecciones.filter(function (k) { return k.juego === J.clave; });   // /api/colecciones ya filtra por juego; esto lo asegura
  var valor = valorTxt(t0, m), causa = (t0.sin_precio < t0.copias || cols.precios.fecha) && sinPrecioTxt(t0);
  var tarjeta = function (k, actual, on) {
    var t = { copias: k.copias, valor: k.valor || 0, sin_precio: k.sin_precio || 0 };
    return h('button', { type: 'button', class: 'ovk', 'aria-pressed': String(actual), 'data-key': 'k-' + k.id, onclick: on },
      h('b', { translate: 'no', title: U.nomCol(k.nombre) !== k.nombre ? k.nombre : null }, U.nomCol(k.nombre)),
      h('span', { class: 'sub' }, U.plural(t.copias, 'carta', 'cartas') + ' · ' + valorTxt(t, m)),
      k.origen === 'gathers' ? h('span', { class: 'sr' }, ' (de GatheRs, solo lectura)') : null);
  };
  var abrir = function (id) { return function () { C.k = id; C.lim = 50; SEL = {}; hash(); U.again(); }; };
  var lista = [tarjeta({ id: null, nombre: 'Todas', copias: t0.copias, valor: t0.valor, sin_precio: t0.sin_precio }, C.k === null, abrir(null))]
    .concat(ks.map(function (k) { return tarjeta(k, C.k === k.id, abrir(k.id)); }));
  return h('section', { class: 'panel ovw', 'aria-labelledby': 'ov-t' },
    h('div', { class: 'ovhead' }, h('h2', { id: 'ov-t' }, 'Resumen de ' + J.nombre)),
    statline(t0.copias, J.mazos ? cols.en_mazos : null, valor),
    causa ? h('p', { class: 'small' }, causa) : null,
    h('h3', { class: 'ovsub' }, 'Tus colecciones'),
    h('div', { class: 'ovcards ktabs', role: 'group', 'aria-label': 'Colecciones de ' + J.nombre }, lista),
    vitrina(datos.vitrina, m));
}
/* G4: las cifras en una línea («686 cartas · 645 libres · 41 en mazos · — de valor»); libres y en mazos solo con un juego que tiene mazos */
function statline(copias, enMazos, valor) {
  var h = U.h, p = [[copias, copias === 1 ? 'carta' : 'cartas']];
  if (enMazos != null && copias) p.push([Math.max(0, copias - enMazos), 'libres'], [enMazos, 'en mazos']);
  p.push([valor, 'de valor']);
  return h('p', { class: 'statline' }, p.map(function (x, j) { return [j ? h('span', { class: 'sep', 'aria-hidden': 'true' }, ' · ') : null, h('span', { class: 'st' }, h('b', { class: 'num' }, String(x[0])), ' ' + x[1])]; }));
}
/* «Más valiosas» y «Últimas añadidas»: 5 portadas de cada una (la de más valor solo si hay precios); cada una abre la vista ampliada */
function vitrina(v, m) {
  var h = U.h;
  if (!v || !datos.cols.imagenes) return null;
  var grupo = function (titulo, k, l, precio) {
    if (!l.length) return null;
    return h('section', { class: 'vit', 'aria-labelledby': 'vit-' + k }, h('h3', { id: 'vit-' + k }, titulo), h('ul', { class: 'vitl' }, l.map(function (x) {
      var key = 'vit-' + k + '-' + x.impresion_id;
      return h('li', null, h('button', { type: 'button', class: 'cimg', 'data-key': key, 'aria-label': 'Ver ' + x.nombre + ' en grande' + (precio ? ', ' + dinero(x.precio, m) : ''),
        onclick: function () { ampliar(0, { base: x, vuelta: key }); } }, foto(x, true, x.nombre), precio ? h('span', { class: 'qsum inss', 'aria-hidden': 'true' }, h('span', { class: 'ins' }, dinero(x.precio, m))) : null));
    })));
  };
  var a = grupo('Más valiosas', 'val', v.valiosas, true), b = grupo('Últimas añadidas', 'ult', v.ultimas, false);
  return a || b ? h('div', { class: 'vitrina' }, a, b) : null;
}
function cartasDe(r, n, filtro) {   // las n primeras impresiones distintas de una respuesta de /api/copias
  var vistos = {}, out = [];
  (r && r.ok ? r.data.filas : []).forEach(function (x) { if (out.length < n && !vistos[x.impresion_id] && (!filtro || filtro(x))) { vistos[x.impresion_id] = 1; out.push(x); } });
  return out;
}
function barra() {
  var h = U.h, t, on = function (f) { return function (ev) { C[f] = ev.target.value; C.lim = 50; U.again(); }; };
  var inp = h('input', { type: 'search', id: 'col-q', class: 'inp', placeholder: 'Buscar por nombre…', autocomplete: 'off', value: C.q, maxlength: '100', 'data-key': 'col-q',
    oninput: function (ev) { C.q = ev.target.value; C.lim = 50; clearTimeout(t); t = setTimeout(function () { U.again(); }, 300); } });
  var n = ['acabado', 'estado', 'idioma'].filter(function (f) { return C[f]; }).length + AVANZ.filter(function (f) { return C.f[f] != null && C.f[f] !== ''; }).length;
  var abierto = !!C.verFiltros, caja, tog = h('button', { type: 'button', class: 'btn filt-t', 'aria-expanded': String(abierto), 'aria-controls': 'col-filtros', 'data-key': 'filt',
    onclick: function () { C.verFiltros = !C.verFiltros; caja.classList.toggle('open', C.verFiltros); tog.setAttribute('aria-expanded', String(C.verFiltros)); } },
    U.ic('search'), 'Filtros y orden' + (n ? ' (' + n + ' activos)' : ''));
  var vistaSeg = h('div', { class: 'seg', role: 'group', 'aria-label': 'Cómo se ve' }, [['lista', 'Lista', 'list'], ['rejilla', 'Rejilla', 'grid']].map(function (o) {
    return h('button', { type: 'button', class: 'segb', 'aria-pressed': String(C.vista === o[0]), 'data-key': 'vista-' + o[0], onclick: function () { C.vista = o[0]; guardado('fortuna.coleccion.vista', o[0]); U.again(); } }, U.ic(o[2]), o[1]);
  }));
  // en móvil, acabado/estado/idioma/orden y «Más filtros» van plegados tras «Filtros y orden (n activos)»; en pantalla ancha se ven siempre
  return h('div', { class: 'filters' },
    h('div', { class: 'searchrow' }, h('label', { class: 'sr', for: 'col-q' }, 'Buscar carta en la colección'), h('span', { class: 'sicon' }, U.ic('search')), inp),
    h('div', { class: 'acts filt-bar' }, tog, vistaSeg),
    caja = h('div', { id: 'col-filtros', class: 'acts colfilt' + (abierto ? ' open' : '') },
      sel('col-a', 'Acabado', [['', 'Todos']].concat(J.acabados.map(function (a) { return [a, ACAB[a] || a]; })), C.acabado, on('acabado')),
      sel('col-e', 'Estado', [['', 'Todos']].concat(ESTADOS.slice(1)), C.estado, on('estado')),
      sel('col-i', 'Idioma', [['', 'Todos']].concat(IDIOMAS.slice(1)), C.idioma, on('idioma')),
      sel('col-o', 'Ordenar por', [['nombre', 'Nombre'], ['precio', 'Precio'], ['fecha', 'Fecha de alta'], ['cantidad', 'Cantidad'], ['numero', 'Número, de menor a mayor'], ['numero_desc', 'Número, de mayor a menor'], ['set', 'Set y número, A-Z'], ['set_desc', 'Set y número, Z-A']], C.orden, on('orden')),
      J.filtros ? masFiltros() : null));
}
function masFiltros() {
  var h = U.h, n = AVANZ.filter(function (f) { return C.f[f] != null && C.f[f] !== ''; }).length, t;
  var pon = function (f, v) { if (v === '' || v == null) delete C.f[f]; else C.f[f] = v; C.lim = 50; };
  var on = function (f) { return function (ev) { pon(f, ev.target.value); U.again(); }; };
  var num = function (id, f, etiqueta, max) {
    return h('label', { for: id }, etiqueta, h('input', { id: id, class: 'inp num', type: 'number', min: '0', max: max, inputmode: 'numeric', value: C.f[f] == null ? '' : String(C.f[f]), 'data-key': id,
      oninput: function (ev) { var v = ev.target.value; clearTimeout(t); t = setTimeout(function () { if (v === '' || (Number(v) >= 0 && Number(v) <= Number(max))) { pon(f, v === '' ? null : Math.floor(Number(v))); U.again(); } }, 400); } }));
  };
  var euros = function (id, f, etiqueta) {
    return h('label', { for: id }, etiqueta, h('input', { id: id, class: 'inp num', inputmode: 'decimal', maxlength: '11', placeholder: '0,00', 'data-key': id,
      value: C.f[f] == null ? '' : (C.f[f] / 100).toFixed(2).replace('.', ','),
      onchange: function (ev) { var v = ev.target.value.trim(), ct = centimos(v); if (v && ct == null) { U.toast('Precio no válido: p. ej. 1,50'); return; } pon(f, v ? ct : null); U.again(); } }));
  };
  var selF = function (id, f, etiqueta, lista) { return h('label', { for: id }, etiqueta, h('select', { id: id, 'data-key': id, onchange: on(f) }, opciones([['', 'Todos']].concat(lista), C.f[f] == null ? '' : String(C.f[f])))); };
  return h('details', { class: 'masf', open: n > 0 }, h('summary', null, 'Más filtros' + (n ? ' (' + n + ')' : '')),
    h('div', { class: 'altagrid' },
      selF('f-color', 'color', 'Color', [['W', 'Blanco'], ['U', 'Azul'], ['B', 'Negro'], ['R', 'Rojo'], ['G', 'Verde'], ['C', 'Incoloro']]),
      h('label', { for: 'f-tipo' }, 'Tipo', h('input', { id: 'f-tipo', class: 'inp', maxlength: '60', placeholder: 'p. ej. Creature', value: C.f.tipo || '', 'data-key': 'f-tipo',
        oninput: function (ev) { var v = ev.target.value; clearTimeout(t); t = setTimeout(function () { pon('tipo', v.trim()); U.again(); }, 400); } })),
      selF('f-rareza', 'rareza', 'Rareza', [['common', 'Común'], ['uncommon', 'Infrecuente'], ['rare', 'Rara'], ['mythic', 'Mítica']]),
      num('f-cmin', 'cmc_min', 'Coste desde', '30'), num('f-cmax', 'cmc_max', 'Coste hasta', '30'),
      selF('f-legal', 'legal', 'Legal en', [['std', 'Standard'], ['pio', 'Pioneer'], ['his', 'Historic'], ['tim', 'Timeless'], ['mod', 'Modern'], ['leg', 'Legacy'], ['vin', 'Vintage'], ['pau', 'Pauper'], ['bra', 'Brawl'], ['com', 'Commander'], ['oat', 'Oathbreaker']]),
      euros('f-pmin', 'precio_min', 'Precio desde'), euros('f-pmax', 'precio_max', 'Precio hasta'),
      selF('f-conp', 'con_precio', 'Precio', [['true', 'Con precio'], ['false', 'Sin precio']])),
    n ? U.btn('Quitar estos filtros', { cls: 'quiet', key: 'f-limpia', on: function () { C.f = {}; U.again(); } }) : null);
}
function acciones(k) {
  var h = U.h, exp = '/api/copias/exportar' + (k ? '?coleccion=' + k.id : ''), mtg = J.clave === 'mtg';   // CSV y disponibilidad: solo Magic
  // F3: 1 primaria (Añadir cartas) + Importar + «Más»; lo destructivo solo dentro de «Más», al final y separado
  var caja, tog = h('button', { type: 'button', class: 'btn masacc-t', 'aria-expanded': 'false', 'aria-controls': 'col-masacc', 'data-key': 'masacc',
    'aria-label': 'Más acciones', onclick: function () { masAcc(!caja.classList.contains('open')); } }, U.ic('more'), h('span', { class: 'mtxt' }, 'Más'));
  function masAcc(v) { caja.classList.toggle('open', v); tog.setAttribute('aria-expanded', String(v)); }
  caja = h('div', { id: 'col-masacc', class: 'menu-p',   // se pinta cerrado: al repintar o navegar, «Más» se cierra
    onclick: function (ev) { if (ev.target.closest('.btn')) masAcc(false); },   // elegir una opción cierra el menú
    onkeydown: function (ev) { if (ev.key === 'Escape') { ev.stopPropagation(); masAcc(false); tog.focus(); } } },
    U.btn('Nueva colección', { icon: 'plus', key: 'nueva', on: function () { nuevaColeccion(); } }),
    k && k.editable ? U.btn('Renombrar', { icon: 'edit', key: 'ren', on: function () { renombrar(k); } }) : null,
    U.btn('Imprimir', { icon: 'print', key: 'print', on: function () { window.print(); } }),
    mtg ? h('a', { class: 'btn', href: exp, download: 'fortuna-copias.csv', 'data-key': 'exp' }, U.ic('download'), 'Exportar CSV') : null,
    mtg ? h('a', { class: 'btn', href: '#/mtg/inventario', 'data-key': 'inv' }, U.ic('box'), 'Disponibilidad y sincronización') : null,
    k && k.editable ? h('div', { class: 'm-peligro' }, U.btn('Borrar colección', { icon: 'trash', key: 'borrark', on: function () { borrarColeccion(k); } })) : null);
  return h('div', { class: 'acts colacts' },
    U.btn('Añadir cartas', { cls: 'primary', icon: 'plus', key: 'alta', on: alta }),
    mtg || J.clave === 'riftbound' ? U.btn('Importar CSV', { icon: 'upload', key: 'imp', on: importar }) : null,
    h('div', { class: 'menu' }, tog, caja));
}
document.addEventListener('click', function (ev) {   // tocar fuera cierra «Más»
  var m = document.getElementById('col-masacc');
  if (m && m.classList.contains('open') && !ev.target.closest('.menu')) { m.classList.remove('open'); var t = document.querySelector('[data-key=masacc]'); if (t) t.setAttribute('aria-expanded', 'false'); }
});
function hayFiltro() { return !!(C.q || C.acabado || C.estado || C.idioma || Object.keys(C.f).length); }
function listado(r, cols) {
  var h = U.h, m = cols.precios.moneda, box = h('div', { id: 'colbox' });
  var editables = C.vista !== 'rejilla' && r.filas.some(function (x) { return x.editable; });
  box.appendChild(h('div', { class: 'listmeta' }, h('span', { 'aria-live': 'polite' }, U.plural(r.total, 'lote', 'lotes') + ' · ' + U.plural(r.copias, 'copia', 'copias')),
    editables ? U.btn(C.editar ? 'Hecho' : 'Editar cantidades', { cls: C.editar ? 'primary' : 'quiet', icon: C.editar ? 'check' : 'edit', key: 'editar', on: function () {
      C.editar = !C.editar; SEL = {}; U.announce(C.editar ? 'Editando cantidades: −/+ y borrar en cada lote' : 'Fin de la edición'); U.again(); } }) : null));
  if (!r.filas.length) {
    var filtro = hayFiltro();
    box.appendChild(U.empty(filtro ? 'Nada coincide' : 'Sin cartas todavía', filtro ? 'Cambia la búsqueda o los filtros.' : 'Añade cartas una a una o importa un CSV.',
      filtro ? [U.btn('Quitar filtros', { cls: 'primary', key: 'limpia', on: function () { C.q = C.acabado = C.estado = C.idioma = ''; C.f = {}; U.again(); } })]
        : [U.btn('Añadir cartas', { cls: 'primary', icon: 'plus', on: alta }), J.clave !== 'pokemon' ? U.btn('Importar CSV', { icon: 'upload', on: importar }) : null], filtro ? 'search' : 'box'));
    return box;
  }
  var gs = LISTA = grupos(r.filas);
  var bl = C.vista === 'rejilla' || !C.editar ? null : barraLotes(); if (bl) box.appendChild(bl);
  box.appendChild(C.vista === 'rejilla' ? h('ul', { class: 'cgrid', 'aria-label': 'Cartas' }, gs.map(function (g, i) { return carta(g, m, cols.imagenes, i); }))
    : h('ul', { class: 'invlist clist', 'aria-label': 'Lotes' }, gs.map(function (g, i) { return fila(g, m, i); })));
  if (r.total > r.filas.length) box.appendChild(h('div', { class: 'more' }, h('span', null, 'Mostrando ' + r.filas.length + ' de ' + r.total), U.btn('Mostrar 50 más', { key: 'more', on: function () { C.lim += 50; U.again(); } })));
  return box;
}

/* ---------- deseados y lista de compra ---------- */
function cambiarDeseo(d, q) {
  if (q < 1) return borrarDeseo(d);
  U.post('/api/deseos/' + d.id, { cantidad: q }).then(function (r) { if (!r.ok) return U.toast(U.errText(r)); U.announce(d.nombre + ': ' + q + ' deseadas'); U.again(); });
}
function borrarDeseo(d) {
  U.post('/api/deseos/' + d.id + '/borrar', {}).then(function (r) { if (!r.ok) return U.toast(U.errText(r)); U.toast('Quitada de deseados: ' + d.nombre + '.'); U.again(); });
}
function deseoFila(d, m) {
  var h = U.h, fo = d.acabado && d.acabado !== 'normal' ? ' ' + ACAB[d.acabado].toLowerCase() : '';
  var sub = [d.set ? d.set + ' ' + d.numero + fo : 'cualquier impresión', d.mazo ? 'para ' + d.mazo : null, 'libres ' + d.libres,
    d.mazo_id ? (d.comprar ? 'comprar ' + d.comprar : 'ya no le falta') : null, d.precio == null ? 'sin precio' : dinero(d.precio, m) + ' c/u', d.nota].filter(Boolean).join(' · ');
  return h('li', { class: 'crow' }, h('div', { class: 'in' }, h('b', { translate: 'no' }, d.nombre), h('span', { class: 'sub' }, sub)),
    h('div', { class: 'acts' }, h('span', { class: 'qty' },
      h('button', { type: 'button', class: 'btn qb', 'aria-label': 'Desear una menos de ' + d.nombre, 'data-key': 'dmenos-' + d.id, onclick: function () { cambiarDeseo(d, d.cantidad - 1); } }, U.ic('minus')),
      h('span', { class: 'qn', 'aria-label': d.cantidad + ' deseadas' }, d.cantidad),
      h('button', { type: 'button', class: 'btn qb', 'aria-label': 'Desear una más de ' + d.nombre, 'data-key': 'dmas-' + d.id, onclick: function () { cambiarDeseo(d, d.cantidad + 1); } }, U.ic('plus'))),
      h('button', { type: 'button', class: 'btn quiet qb', 'aria-label': 'Quitar ' + d.nombre + ' de deseados', 'data-key': 'ddel-' + d.id, onclick: function () { borrarDeseo(d); } }, U.ic('trash'))));
}
function deseados(dd) {
  var h = U.h, m = dd.moneda, box = h('div', null), err = h('div', { 'aria-live': 'polite' });
  var nom = h('input', { id: 'des-n', class: 'inp', autocomplete: 'off', maxlength: '200', placeholder: 'Nombre exacto, p. ej. Sol Ring', 'data-key': 'des-n' });
  var cant = h('input', { id: 'des-q', class: 'inp num', type: 'number', min: '1', max: '10000', value: '1', inputmode: 'numeric', 'data-key': 'des-q' });
  var anadir = function (ev) {
    if (ev) ev.preventDefault(); err.textContent = '';
    var n = nom.value.trim(), q = Number(cant.value);
    if (!n) { err.appendChild(U.banner('error', 'Escribe el nombre de la carta', null)); nom.focus(); return; }
    if (!(q >= 1 && q <= 10000 && Math.floor(q) === q)) { err.appendChild(U.banner('error', 'Cantidad entre 1 y 10 000', null)); cant.focus(); return; }
    U.post('/api/deseos', { nombre: n, cantidad: q }).then(function (r) { if (!r.ok) { err.appendChild(U.banner('error', 'No se pudo añadir', U.errText(r))); return; } U.toast('Añadida a deseados: ' + r.data.nombre + '.'); U.again(); });
  };
  box.appendChild(h('form', { class: 'acts desform', onsubmit: anadir }, h('label', { for: 'des-n' }, 'Carta'), nom, h('label', { for: 'des-q' }, 'Cantidad'), cant,
    h('button', { class: 'btn primary', type: 'submit', 'data-key': 'des-go' }, U.ic('heart'), 'Añadir a deseados')));
  box.appendChild(err);
  var c = dd.compra;
  var compra = h('section', { class: 'panel', 'aria-labelledby': 'compra-t' }, h('h2', { id: 'compra-t' }, 'Lista de compra'),
    h('p', { class: 'small' }, 'Lo que te falta de verdad: para un mazo, lo que hoy le falta (necesito − libres); el resto, lo que pediste. Precio orientativo: la impresión normal más barata en ' + m + '.'));
  if (!c.filas.length) compra.appendChild(U.empty('Nada que comprar', 'Añade cartas a deseados o usa «Añadir lo que falta a deseados» en la ficha de un mazo.', null, 'heart'));
  else {
    compra.appendChild(h('ul', { class: 'invlist clist', 'aria-label': 'Lista de compra' }, c.filas.map(function (x) {
      return h('li', { class: 'crow' }, h('div', { class: 'in' }, h('b', { translate: 'no' }, x.cantidad + ' ' + x.nombre)),
        h('span', { class: 'sub' }, x.precio == null ? 'sin precio' : dinero(x.precio * x.cantidad, m)));
    })));
    compra.appendChild(h('p', { class: 'listmeta' }, 'Total ' + (!c.total && c.sin_precio ? '—' : dinero(c.total, m)) + (c.sin_precio ? ' · ' + U.plural(c.sin_precio, 'copia', 'copias') + ' sin precio (no cuentan)' : '')));
    compra.appendChild(h('div', { class: 'acts' }, U.btn('Imprimir', { icon: 'print', key: 'print-compra', on: function () { window.print(); } }), U.btn('Copiar lista', { icon: 'list', key: 'copiar', on: function () {
      var ok = function () { U.toast('Lista copiada (' + U.plural(c.filas.length, 'línea', 'líneas') + ').'); };
      try { navigator.clipboard.writeText(c.texto).then(ok, function () { U.toast('No se pudo copiar: el navegador no lo permite.'); }); } catch (e) { U.toast('No se pudo copiar: el navegador no lo permite.'); }
    } })));
  }
  box.appendChild(compra);
  var sec = h('section', { class: 'panel', 'aria-labelledby': 'des-t' }, h('h2', { id: 'des-t' }, 'Deseados (' + dd.deseos.length + ')'));
  sec.appendChild(dd.deseos.length ? h('ul', { class: 'invlist clist', 'aria-label': 'Deseados' }, dd.deseos.map(function (d) { return deseoFila(d, m); }))
    : U.empty('Sin deseados', 'Lo que quieras conseguir. No cuenta como copia: tus mazos no cambian.', null, 'heart'));
  box.appendChild(sec);
  return box;
}
function editarCompra(x) {
  var h = U.h, err = h('div', { 'aria-live': 'polite' });
  var q = h('input', { id: 'cmp-q', class: 'inp num', type: 'number', min: '1', max: '10000', value: String(x.cantidad), inputmode: 'numeric' });
  var p = h('input', { id: 'cmp-p', class: 'inp num', inputmode: 'decimal', maxlength: '11', value: (x.precio_unidad / 100).toFixed(2).replace('.', ',') });
  var mo = h('select', { id: 'cmp-m' }, opciones([['EUR', 'EUR'], ['USD', 'USD']], x.moneda));
  var f = h('input', { id: 'cmp-f', class: 'inp', type: 'date', value: x.fecha });
  var no = h('input', { id: 'cmp-n', class: 'inp', maxlength: '200', value: x.nota || '' });
  var go = h('button', { class: 'btn primary', type: 'button', 'data-key': 'dlg-go' }, 'Guardar');
  var dlg = dialogo('Compra de ' + x.nombre, h('div', { class: 'altagrid' }, h('label', { for: 'cmp-q' }, 'Cantidad', q), h('label', { for: 'cmp-p' }, 'Precio por copia', p),
    h('label', { for: 'cmp-m' }, 'Moneda', mo), h('label', { for: 'cmp-f' }, 'Fecha', f), h('label', { for: 'cmp-n' }, 'Nota', no), err), go);
  go.addEventListener('click', function () {
    var ct = centimos(p.value), n = Number(q.value); err.textContent = '';
    if (ct == null || !(n >= 1 && n <= 10000 && Math.floor(n) === n)) { err.appendChild(U.banner('error', 'Revisa cantidad (1 a 10 000) y precio (p. ej. 1,50)', null)); return; }
    U.post('/api/compras/' + x.id, { cantidad: n, precio_unidad: ct, moneda: mo.value, fecha: f.value || null, nota: no.value }).then(function (r) {
      if (!r.ok) { err.appendChild(U.banner('error', 'No se pudo guardar', U.errText(r))); return; }
      dlg.close(); U.toast('Compra guardada.'); U.again();
    });
  });
}
function compras(r) {
  var h = U.h;
  if (!r.filas.length) return U.empty('Sin compras', 'Importa un CSV con precio_compra para registrar lo que pagaste.', null, 'list');
  return h('ul', { class: 'invlist clist', 'aria-label': 'Compras' }, r.filas.map(function (x) {
    return h('li', { class: 'crow' }, h('div', { class: 'in' }, h('b', { translate: 'no' }, x.cantidad + ' ' + x.nombre),
      h('span', { class: 'sub' }, [x.set + ' ' + x.numero, ACAB[x.acabado] || x.acabado, dinero(x.precio_unidad, x.moneda) + ' c/u', 'total ' + dinero(x.precio_unidad * x.cantidad, x.moneda),
        x.fecha, x.coleccion || 'colección borrada', x.nota].filter(Boolean).join(' · '))),
      h('div', { class: 'acts' },
        h('button', { type: 'button', class: 'btn quiet qb', 'aria-label': 'Editar la compra de ' + x.nombre, 'data-key': 'cedit-' + x.id, onclick: function () { editarCompra(x); } }, U.ic('edit')),
        h('button', { type: 'button', class: 'btn quiet qb', 'aria-label': 'Borrar la compra de ' + x.nombre + ' (no toca las copias)', 'data-key': 'cdel-' + x.id, onclick: function () {
          confirmar('Borrar la compra de ' + x.nombre, 'Se borra solo el registro de la compra; las copias se quedan.', 'Borrar compra', function (cerrar) {
            U.post('/api/compras/' + x.id + '/borrar', {}).then(function (r) { cerrar(); if (!r.ok) return U.toast(U.errText(r)); U.toast('Compra borrada.'); U.again(); });
          });
        } }, U.ic('trash'))));
  }));
}
/* Aviso que se puede quitar con «Entendido»; el descarte se recuerda en este navegador (si localStorage falla, vuelve a salir).
   La clave lleva lo que cambia (p. ej. cuántas duplicadas): si cambia, el aviso vuelve. */
function aviso(clave, tipo, titulo, texto) {
  if (guardado('fortuna.aviso.' + clave) === '1') return null;
  var b = U.banner(tipo, titulo, texto, [U.btn('Entendido', { cls: 'quiet', key: 'aviso-' + clave, on: function () {
    guardado('fortuna.aviso.' + clave, '1'); var sig = document.getElementById('col-t'); b.remove(); U.announce('Aviso quitado');
    if (sig) { sig.setAttribute('tabindex', '-1'); sig.focus(); }   // el foco no se pierde al quitar el botón
  } })]);
  return b;
}
function tabs() {
  if (J.clave !== 'mtg') return null;   // Copias/Deseados: Deseados solo existe en Magic; las compras se ven en la vista ampliada de cada carta
  return U.h('div', { class: 'seg', role: 'group', 'aria-label': 'Sección' }, [['copias', 'Copias', 'box'], ['deseados', 'Deseados', 'heart']].map(function (o) {
    return U.h('button', { type: 'button', class: 'segb', 'aria-pressed': String(C.tab === o[0]), 'data-key': 'tab-' + o[0], onclick: function () { C.tab = o[0]; hash(); U.again(); } }, U.ic(o[2]), o[1]);
  }));
}

function cargarDes(r) {   // los deseos globales (fila «Wanted» de la vista ampliada)
  DES = {};
  if (r && r.ok) r.data.deseos.forEach(function (d) { if (!d.mazo_id && !d.impresion_id && !d.acabado) DES[d.nombre] = { id: d.id, cantidad: d.cantidad }; });
}
/* La vista ampliada desde fuera de Colección (la ficha de un mazo): una sola carta, sin flechas; al cerrar, el foco vuelve a `vuelta` (data-key). */
function ampliarImpresion(impresion_id, vuelta) {
  U = window.FortunaUI; J = U.juego(); LISTA = [];
  (J.clave === 'mtg' ? U.api('/api/deseos') : Promise.resolve(null)).then(function (r) { cargarDes(r); ampliar(0, { base: { impresion_id: impresion_id }, vuelta: vuelta }); });
}

function vista(r) {
  U = window.FortunaUI;
  if (J && J.clave !== U.juego().clave) { C.q = C.acabado = C.estado = C.idioma = ''; C.f = {}; C.lim = 50; SEL = {}; }   // otro juego: sin los filtros del anterior
  J = U.juego();
  if (!C.vista) C.vista = guardado('fortuna.coleccion.vista') === 'rejilla' ? 'rejilla' : 'lista';
  var k = r.q.get('k'); C.k = k == null || k === '' ? null : Number(k); C.tab = r.q.get('tab') || 'copias';
  if (C.tab === 'compras' || (C.tab === 'deseados' && J.clave !== 'mtg')) C.tab = 'copias';   // la pestaña Compras ya no existe: enlaces viejos, a Copias   // deseados: solo Magic por ahora
  if (C.tab === 'deseados') return U.api('/api/deseos').then(function (r) {
    var h = U.h, pg = h('div', { class: 'page page-col' });
    pg.appendChild(h('div', { class: 'pagehead' }, h('h1', null, 'Colección'), h('p', { class: 'lede' }, 'Lo que quieres conseguir y cuánto cuesta.')));
    pg.appendChild(tabs());
    pg.appendChild(r.ok ? deseados(r.data) : U.fail(r));
    return { el: pg, title: 'Deseados' };
  });
  var top = function (o) { return U.api('/api/copias?' + new URLSearchParams({ juego: J.clave, orden: o, limite: '15' }).toString()); };
  return Promise.all([U.api('/api/colecciones?juego=' + encodeURIComponent(J.clave)), consulta(), U.api('/api/estado'), J.clave === 'mtg' ? U.api('/api/deseos') : null, top('precio'), top('fecha')]).then(function (rs) {
    cargarDes(rs[3]);
    datos.vitrina = { valiosas: cartasDe(rs[4], 5, function (x) { return x.precio != null && x.img; }), ultimas: cartasDe(rs[5], 5, function (x) { return x.img; }) };   // portadas: solo con foto
    var h = U.h, pg = h('div', { class: 'page page-col' });
    pg.appendChild(h('div', { class: 'pagehead' }, h('h1', null, 'Colección', J.clave === 'mtg' ? null : h('span', { class: 'h1j' }, ' de ' + J.nombre)), h('p', { class: 'lede' }, 'Tus cartas por colección, con acabado, estado, idioma y valor.'),
      J.clave === 'pokemon' ? h('p', { class: 'small' }, 'Datos y precios de TCGdex (Cardmarket en EUR, TCGplayer en USD). Fortuna no está afiliada a The Pokémon Company, Nintendo, Game Freak ni Creatures.') : null));
    if (J.clave === 'mtg') pg.appendChild(tabs());
    if (!rs[0].ok || !rs[1].ok) { pg.appendChild(U.fail(rs[0].ok ? rs[1] : rs[0])); return { el: pg, title: 'Colección' }; }
    if (rs[2].ok) U.D.estado = rs[2].data;
    var cols = datos.cols = rs[0].data;
    if (C.k != null && !actual()) { C.k = null; hash(); }
    var kk = actual();
    pg.appendChild(resumen(cols));
    pg.appendChild(cabecera(cols, kk));
    var av = function (b) { if (b) pg.appendChild(b); };   // aviso() da null si ya se quitó
    if (kk && !kk.editable) av(aviso('gathers-solo-lectura', 'info', 'Colección de GatheRs', 'Es una copia de solo lectura de la última sincronización: se cambia en GatheRs.'));
    if (cols.duplicadas) av(aviso('duplicadas-' + cols.duplicadas, 'warn', 'Puede que cuentes cartas dos veces', U.plural(cols.duplicadas, 'impresión está', 'impresiones están') + ' a la vez en una colección propia y en una de GatheRs.'));
    pg.appendChild(acciones(kk));
    var sec = h('section', { class: 'panel', 'aria-labelledby': 'col-t' }, h('h2', { id: 'col-t' }, kk ? U.nomCol(kk.nombre) : 'Todas las colecciones'));
    if (rs[1].data.total || hayFiltro()) sec.appendChild(barra());
    sec.appendChild(listado(rs[1].data, cols));
    pg.appendChild(sec);
    return { el: pg, title: 'Colección' };
  });
}

/* Buscador global de cartas (barra superior o «/»), en el juego activo: por nombre en cualquier idioma del que haya datos
   (/api/buscador). Elegir una carta abre la vista ampliada (con /api/cartas/preparar si no está en ninguna colección); solo si no hay
   ninguna impresión, una ficha corta con «Deseadas» (Magic). */
var BQ = { juego: null, q: '' };   // la última búsqueda: al volver a abrir el buscador sigue ahí
var LANG = { zhs: 'zh-Hans', zht: 'zh-Hant' };
function buscador() {
  U = window.FortunaUI; J = U.juego();
  if (BQ.juego !== J.clave) BQ = { juego: J.clave, q: '' };
  var h = U.h, t = null, seq = 0, cartas = [];
  var q = h('input', { id: 'bq', class: 'inp', type: 'search', autocomplete: 'off', spellcheck: 'false', maxlength: '100', enterkeyhint: 'search', value: BQ.q,
    placeholder: J.clave === 'mtg' ? 'p. ej. Rayo, Lightning Bolt, Blitzschlag' : J.clave === 'pokemon' ? 'p. ej. Pikachu, Glurak, Investigación' : 'p. ej. Jinx', 'aria-describedby': 'bq-nota bq-idi', 'aria-controls': 'bq-res', 'data-key': 'bq' });
  var nota = h('p', { id: 'bq-nota', class: 'small', 'aria-live': 'polite' }), idi = h('div', { id: 'bq-idi', class: 'bq-idi small' });
  var res = h('ul', { id: 'bq-res', class: 'bq-res', 'aria-label': 'Cartas encontradas' }), ficha = h('div');
  var dlg = dialogo('Buscar cartas de ' + J.nombre, h('div', { class: 'bq' }, h('label', { for: 'bq', class: 'sr' }, 'Nombre de la carta, en cualquier idioma'), q, nota, res, ficha, idi));
  dlg.querySelector('form').classList.add('wide');
  dlg.onclose = function () { var b = document.querySelector('[data-key=buscar]'); if (b) b.focus(); };
  function lista(ev) {   // ↓/↑ entre el campo y los resultados; Enter en el campo elige el primero
    var bs = [].slice.call(dlg.querySelectorAll('#bq-res:not([hidden]) button, .bq-imps button')), i = bs.indexOf(document.activeElement);
    if (ev.key === 'ArrowDown' && bs.length) { ev.preventDefault(); bs[Math.min(i + 1, bs.length - 1)].focus(); }
    else if (ev.key === 'ArrowUp' && i >= 0) { ev.preventDefault(); (i ? bs[i - 1] : q).focus(); }
    else if (ev.key === 'Enter' && ev.target === q && bs.length) { ev.preventDefault(); bs[0].click(); }
  }
  q.addEventListener('keydown', lista); res.addEventListener('keydown', lista); ficha.addEventListener('keydown', lista);
  function mini(x) {
    if (!x.img) return h('span', { class: 'imini bq-sin', 'aria-hidden': 'true' });
    var m = h('img', { class: 'imini', src: x.img, alt: '', width: '488', height: '680', loading: 'lazy', decoding: 'async', referrerpolicy: 'no-referrer' });
    m.addEventListener('error', function () { m.replaceWith(h('span', { class: 'imini bq-sin', 'aria-hidden': 'true' })); });
    return m;
  }
  function fila(x, i) {
    var co = x.coincide, sub = [x.tipo, x.set ? x.set + (x.numero ? ' ' + x.numero : '') : null].filter(Boolean).join(' · ');
    return h('li', null, h('button', { type: 'button', class: 'btn quiet bq-it', 'data-key': 'bq-' + i, onclick: function () { impresionesDe(x, i, true); } }, mini(x),
      h('span', { class: 'bq-tx' }, h('b', { translate: 'no', lang: en() }, x.nombre),
        co ? h('span', { class: 'small' }, h('span', { translate: 'no', lang: LANG[co.idioma] || co.idioma || null }, co.nombre), co.idioma ? ' · ' + (IDN[co.idioma] || co.idioma) : '') : null,
        sub ? h('span', { class: 'small', lang: en() }, sub) : null),
      h('span', { class: 'bq-n' + (x.copias ? ' si' : '') }, h('span', { 'aria-hidden': 'true' }, x.copias ? '×' + x.copias : '—'), h('span', { class: 'sr' }, x.copias ? ', tienes ' + x.copias : ', no la tienes'))));
  }
  function buscar() {
    var v = q.value.trim(), mio = ++seq; BQ.q = v; ficha.textContent = ''; res.hidden = false;
    if (v.length < 2) { res.textContent = ''; nota.textContent = 'Escribe al menos 2 letras. Da igual el idioma, las tildes o las mayúsculas.'; return; }
    nota.textContent = 'Buscando…';
    U.api('/api/buscador?' + new URLSearchParams({ q: v, juego: J.clave }).toString()).then(function (r) {
      if (mio !== seq) return;
      res.textContent = '';
      if (!r.ok) { nota.textContent = U.errText(r); return; }
      var cs = r.data.cartas, n = r.data.total; cartas = cs; cs.forEach(function (x, i) { res.appendChild(fila(x, i)); });
      nota.textContent = (n ? (n === 1 ? '1 carta.' : (n > cs.length ? 'Las ' + cs.length + ' primeras de ' + n + ' cartas' : U.plural(n, 'carta', 'cartas')) + ': ↓ para recorrerlas, Enter ve las impresiones de la primera.') : 'Ninguna carta coincide con «' + v + '».') +
        (r.data.sin_red ? ' Sin conexión: solo salen las cartas que Fortuna ya conoce.' : '') + (r.data.aviso ? ' ' + r.data.aviso : '');
      pintaIdi(r.data.nombres);
      if (n === 1) impresionesDe(cs[0], 0, false);   // una sola carta: sus impresiones directamente (el foco sigue en el campo)
    });
  }
  function pintaIdi(e) {   // qué idiomas valen en este juego y, si se puede, el botón que descarga los nombres traducidos
    if (!e || idi.querySelector('[aria-busy=true]')) return;
    idi.textContent = '';
    var ls = e.idiomas.filter(function (l) { return l !== 'en' && !(l === 'es' && J.clave === 'pokemon'); }).map(function (l) { return (IDN[l] || l).toLowerCase(); }), base = J.clave === 'pokemon' ? 'español e inglés' : 'inglés';
    if (!e.descargable) { idi.appendChild(h('p', null, J.nombre + ': sus datos solo traen nombres en inglés. Se busca sin tildes, mayúsculas ni signos.')); return; }
    idi.appendChild(h('p', null, ls.length ? 'Se busca en ' + base + ' y además en ' + ls.join(', ') + '. Nombres de ' + (e.origen || e.fuente).replace(/ \([^)]*~[^)]*\)$/, '') + ': ' + U.fecha(e.fecha) + '.'
      : 'Ahora solo se busca en ' + base + ', entre las cartas que Fortuna conoce. Para buscar en otros idiomas, descarga los nombres de ' + e.fuente + '.'));
    var b = U.btn(ls.length ? 'Actualizar nombres' : 'Descargar nombres en otros idiomas', { icon: 'download', cls: ls.length ? 'quiet' : '', key: 'bq-descargar', on: function () {
      b.disabled = true; b.setAttribute('aria-busy', 'true'); b.lastChild.textContent = 'Descargando… (puede tardar un minuto)';
      U.post('/api/buscador/nombres', { juego: J.clave }).then(function (r) {
        b.removeAttribute('aria-busy');
        if (!r.ok) { b.disabled = false; b.lastChild.textContent = 'Reintentar la descarga'; idi.appendChild(U.banner('error', 'No se pudieron descargar los nombres', U.errText(r))); return; }
        U.announce('Nombres descargados: ' + r.data.cartas + ' cartas.'); pintaIdi(r.data); if (q.value.trim().length >= 2) buscar();
      });
    } });
    idi.appendChild(b);
    if (e.ayuda) idi.appendChild(h('p', { class: 'bq-ayuda' }, e.ayuda));
  }
  /* Las impresiones de una carta (todas las ediciones, de la más nueva a la más vieja en Magic), cada una con su foto, set, número, rareza,
     precio y tus copias; elegir una abre su vista ampliada. Con varias cartas, «Todas las cartas» vuelve a la lista. */
  function impresionesDe(x, i, foco) {
    var mio = seq, est = h('p', { class: 'small', 'aria-live': 'polite' }, 'Buscando las impresiones de ' + x.nombre + '…'), grid = h('ul', { class: 'bq-imps', 'aria-label': 'Impresiones de ' + x.nombre });
    var co = x.coincide, volver = cartas.length > 1 ? U.btn('Todas las cartas (' + cartas.length + ')', { icon: 'back', cls: 'quiet', key: 'bq-volver', on: function () {
      ficha.textContent = ''; res.hidden = false; var b = res.querySelector('[data-key="bq-' + i + '"]'); (b || q).focus(); } }) : null;
    res.hidden = true; ficha.textContent = '';   // la carta ya va de cabecera: con varias, «Todas las cartas» vuelve a la lista
    ficha.appendChild(h('section', { class: 'bq-carta', 'aria-labelledby': 'bq-ft' }, volver,
      h('h3', { id: 'bq-ft', translate: 'no', lang: en() }, x.nombre),
      co || x.tipo ? h('p', { class: 'small' }, co ? h('span', { translate: 'no', lang: LANG[co.idioma] || co.idioma || null }, co.nombre + (co.idioma ? ' · ' + (IDN[co.idioma] || co.idioma) : '') + (x.tipo ? ' · ' : '')) : null, x.tipo ? h('span', { lang: en() }, x.tipo) : null) : null,
      est, grid));
    var h3 = ficha.querySelector('h3'); h3.setAttribute('tabindex', '-1');
    if (foco) (volver || h3).focus();
    U.api('/api/buscador/impresiones?' + new URLSearchParams({ nombre: x.nombre, juego: J.clave }).toString()).then(function (r) {
      if (mio !== seq) return;
      if (!r.ok) { est.textContent = U.errText(r); return; }
      var l = r.data.impresiones, n = r.data.total, mias = l.reduce(function (a, y) { return a + y.copias; }, 0);
      est.textContent = (n ? U.plural(n, 'impresión', 'impresiones') + (n > l.length ? ' (las ' + l.length + ' más recientes)' : '') + (mias ? ' · tienes ×' + mias : ' · no tienes ninguna') + '. Elige una para verla en grande.'
        : 'Fortuna no conoce ninguna impresión de ' + x.nombre + '.') + (r.data.sin_red ? ' Sin conexión: solo las que Fortuna ya tenía guardadas.' : '');
      l.forEach(function (y, j) {
        var pie = [rareza(y.rareza), y.precio != null ? dinero(y.precio, y.moneda) : null].filter(Boolean).join(' · ');
        grid.appendChild(h('li', null, h('button', { type: 'button', class: 'bq-imp' + (y.copias ? ' mia' : ''), 'data-key': 'bq-imp-' + j, onclick: function () { abrir(x, y); },
          'aria-label': x.nombre + ', ' + y.set + ' ' + y.numero + (pie ? ', ' + pie : '') + (y.copias ? ', tienes ' + y.copias : '') },
          mini(y), h('span', { class: 'bq-ic', 'aria-hidden': 'true' }, h('b', null, y.set + ' ' + y.numero), y.copias ? h('span', { class: 'bq-n si' }, '×' + y.copias) : null),
          pie ? h('span', { class: 'small', 'aria-hidden': 'true' }, pie) : null)));
      });
      if (!l.length) ficha.querySelector('.bq-carta').appendChild(U.btn('Ver la carta', { icon: 'search', key: 'bq-ver', on: function () { abrir(x, null); } }));
    });
  }
  function abrir(x, y) {   // la vista ampliada de siempre; si esa impresión no está guardada, /api/cartas/preparar la guarda con su precio
    var imp = y ? y.impresion_id : x.impresion_id;
    if (J.clave === 'riftbound') return imp ? ampliarImpresion(imp, 'buscar') : fichaCorta(x, []);   // su catálogo ya está en local
    nota.textContent = 'Abriendo ' + x.nombre + '…';
    U.post('/api/cartas/preparar', { juego: J.clave, nombre: x.nombre, set: (y || x).set || null, numero: (y || x).numero || null, impresion_id: imp || null }).then(function (r) {
      if (!r.ok) return fichaCorta(x, [], U.errText(r));
      if (r.data.sin_red) U.toast('Sin conexión: se ve lo que Fortuna ya tenía guardado (puede faltar el precio).');
      ampliarImpresion(r.data.impresion_id, 'buscar');
    });
  }
  function fichaCorta(x, l, err) {   // sin ninguna impresión (sin red y sin caché): no hay vista ampliada
    var img = (l.filter(function (y) { return y.img; })[0] || x).img;
    nota.textContent = err || (l.length ? U.plural(l.length, 'impresión', 'impresiones') + ' de ' + x.nombre + '.' : 'Fortuna aún no tiene ninguna impresión de ' + x.nombre + '.');
    ficha.textContent = '';
    ficha.appendChild(h('section', { class: 'bq-ficha', 'aria-labelledby': 'bq-ft' }, img ? mini({ img: img }) : null, h('div', null,
      h('h3', { id: 'bq-ft', translate: 'no', lang: en() }, x.nombre), x.tipo ? h('p', { class: 'small', lang: en() }, x.tipo) : null,
      l.length ? h('p', { class: 'small' }, l.slice(0, 8).map(function (y) { return y.set + ' ' + y.numero; }).join(' · ') + (l.length > 8 ? '…' : '')) : null,
      h('p', { class: 'small' }, 'No la tienes. Para añadir copias: Colección › Añadir cartas.'),
      J.clave === 'mtg' ? U.btn('Añadir a deseados', { icon: 'heart', key: 'bq-desear', on: function () {
        U.post('/api/deseos', { nombre: x.nombre, cantidad: 1 }).then(function (r) { if (!r.ok) return U.toast(U.errText(r)); U.toast('Añadida a deseados: ' + r.data.nombre + '.'); });
      } }) : null)));
    var b = ficha.querySelector('button'); if (b) b.focus();
  }
  q.addEventListener('input', function () { clearTimeout(t); t = setTimeout(buscar, 250); });
  buscar();
  if (BQ.q.length < 2) U.api('/api/buscador/nombres?juego=' + encodeURIComponent(J.clave)).then(function (r) { if (r.ok) pintaIdi(r.data); });
  setTimeout(function () { q.focus(); q.select(); }, 0);
}

window.FortunaVistas = window.FortunaVistas || {};
window.FortunaVistas.coleccion = vista;
window.FortunaVistas.ampliar = ampliarImpresion;
window.FortunaVistas.buscar = buscador;
})();
