// Recorrido manual automatizado (Playwright + Chrome). Uso: python tests/e2e/servidor_dev.py /tmp/devdb &  y luego  NODE_PATH=$(npm root -g) node tests/e2e/recorrido.js /tmp/capturas
// Necesita GatheRs simulado (lo levanta servidor_dev.py) y un Chrome local. No forma parte de pytest.
const { chromium } = require('playwright');
const SP = process.argv[2];
(async () => {
  const browser = await chromium.launch({ executablePath: '/usr/bin/google-chrome', args: ['--no-sandbox'] });
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } });
  const page = await ctx.newPage();
  const errs = [];
  page.on('console', m => { if (['error', 'warning'].includes(m.type())) errs.push(m.type() + ': ' + m.text()); });
  page.on('pageerror', e => errs.push('pageerror: ' + e.message));
  const log = (...a) => console.log(...a);
  const listo = () => page.waitForSelector('main[aria-busy=false]');   // la pantalla terminó de repintarse (un menú abierto antes se cerraría)
  const ok = (c, m) => { if (!c) throw new Error('comprobación: ' + m); };
  // G1: la lista de Colección es de consulta; −/+, borrar y elegir lotes, con «Editar cantidades» (el botón pasa a «Hecho»)
  const editar = async (on) => { const b = page.locator('[data-key=editar]'); if (on) await b.waitFor({ timeout: 5000 }); else if (!(await b.count())) return; if (((await b.innerText()).trim() === 'Hecho') !== on) { await b.click(); await page.waitForTimeout(400); } };
  await page.goto('http://127.0.0.1:8121/');
  await page.waitForSelector('main h1');
  log('1 vacío:', await page.locator('.banner').first().innerText().catch(() => '-'));
  await page.screenshot({ path: SP + '/shots/1-vacio.png' });
  { // tema: botón de icono pequeño al pie de la barra (escritorio) que cicla Sistema -> Oscuro -> Claro; en móvil, fila dentro de «Más»
    const tb = page.locator('[data-key=tema]'), th = () => page.evaluate(() => document.documentElement.getAttribute('data-theme') || '');
    const bx = await tb.boundingBox(), chip = await page.locator('#chip').boundingBox();
    ok(bx.width <= 48 && bx.height <= 48 && bx.y > chip.y - 120 && bx.y < chip.y, 'tema: icono pequeño al pie de la barra lateral, sobre el chip');
    ok(/^Tema: Sistema/.test(await tb.getAttribute('aria-label')) && /Tema: Sistema/.test(await tb.getAttribute('title')), 'tema: aria-label y tooltip con el modo actual');
    const seq = []; for (let i = 0; i < 3; i++) { await tb.click(); seq.push(await th()); }
    ok(seq.join(',') === 'dark,light,', 'tema: cicla Sistema -> Oscuro -> Claro -> Sistema (' + seq.join(',') + ')');
    await page.setViewportSize({ width: 390, height: 800 }); await page.click('[data-key=nav-mas]');
    ok(await tb.isVisible() && /Tema: Sistema/.test(await tb.innerText()), 'tema en móvil: fila compacta dentro de «Más»');
    await page.click('[data-key=nav-mas]'); await page.setViewportSize({ width: 1280, height: 900 });
  }
  // sincronizar
  await page.click('a[href="#/mtg/inventario"]'); await page.waitForSelector('#sp-t');
  await page.click('[data-key=sync]'); await page.waitForSelector('.stat dd');
  await page.waitForFunction(() => document.querySelector('.stat dd').innerText.trim() === '794', null, { timeout: 20000 });
  log('2 copias:', await page.locator('.stat dd').allInnerTexts());
  await page.screenshot({ path: SP + '/shots/2-inventario.png' });
  // mazos
  await page.click('a[href="#/mtg/posibles"]'); await page.waitForSelector('.catgrid .catcard');
  { // Posibles empieza por la rejilla de categorías (formatos); tocar una entra en su lista, con migas y atajo a la última
    ok(await page.locator('.list').count() === 0 && await page.locator('.catgrid [data-key=cat-todos]').count() === 0 && await page.locator('p.cat-todos [data-key=cat-todos]').count() === 1, 'Posibles: rejilla de categorías sin lista directa; «Ver todos» es un enlace bajo la rejilla');
    ok(await page.locator('.catcard img').count() === 0 && await page.locator('.catcard .cat-hud svg.cat-logo').count() === await page.locator('.catcard').count(), 'tarjetas de formato: emblema en vez de portada');
    ok(/^Modern: \d+ mazos?/.test(await page.locator('[data-key=cat-modern]').getAttribute('aria-label')), 'tarjeta de formato: aria-label con nombre y recuento');
    log('3 categorías:', (await page.locator('.catcard .cat-n').allInnerTexts()).join(' · '));
    await page.click('[data-key=cat-modern]'); await page.waitForSelector('.list .item'); await listo();
    ok(/#\/mtg\/posibles\/modern$/.test(page.url()) && /Posibles mazos\s*›?\s*Modern/.test(await page.locator('.migas').innerText()) && (await page.locator('main h1').innerText()) === 'Modern', 'categoría Modern: ruta, migas y título');
    await page.click('[data-key=miga-raiz]'); await page.waitForSelector('[data-key=atajo-cat]');
    ok(/Seguir en Modern/.test(await page.locator('[data-key=atajo-cat]').innerText()), 'la rejilla recuerda la última categoría');
    await page.click('[data-key=cat-todos]'); await page.waitForSelector('.list .item'); await listo();
  }
  log('3 tiles:', (await page.locator('.tile').allInnerTexts()).map(s => s.replace(/\n/g, ' ')));
  log('3 filas:', await page.locator('.list .item').count());
  await page.screenshot({ path: SP + '/shots/3-mazos.png' });
  // ficha + construir
  await page.click('.list .item a.pick >> nth=0'); await page.waitForSelector('article.ficha');
  log('4 ficha:', await page.locator('h1').innerText());
  await page.click('[data-key=build]'); await page.waitForSelector('.badge.big.b-construido');
  log('4 estado tras construir:', await page.locator('.f-status .badge').innerText());
  await page.screenshot({ path: SP + '/shots/4-ficha.png', fullPage: true });
  // conflicto
  await page.goto('http://127.0.0.1:8121/#/posibles/todos?est=bloqueado'); await page.waitForSelector('.list .item');
  await page.click('.list .item a.pick >> nth=0'); await page.waitForSelector('article.ficha');
  await page.click('[data-key=build]'); await page.waitForSelector('dialog[open]');
  log('5 diálogo:', (await page.locator('dialog h2').innerText()));
  await page.screenshot({ path: SP + '/shots/5-conflicto.png' });
  await page.click('dialog [data-key=dlg-cancel]');
  // G3: la ficha abre en rejilla agrupada con la curva; tachar está en la vista Lista
  log('6 rejilla:', await page.locator('.dvgrid .dvc').count(), 'cartas ·', await page.locator('.curve figcaption').innerText().catch(() => 'sin curva'));
  ok(await page.locator('.dvgrid').count() > 0 && await page.locator('.curve table').count() === 1, 'ficha en rejilla con curva y su tabla');
  await page.click('[data-key=dv-lista]'); await page.waitForSelector('.ln');
  // tachar
  const first = page.locator('.ln input[type=checkbox]').first(); await first.check();
  await page.waitForTimeout(400);
  log('6 progreso:', await page.locator('.prog').innerText());
  // móvil
  await page.setViewportSize({ width: 375, height: 800 });
  for (const h of ['#/mazos', '#/inventario', '#/generar']) {
    await page.goto('http://127.0.0.1:8121/' + h); await page.waitForSelector('main h1'); await page.waitForTimeout(400);
    const w = await page.evaluate(() => [document.documentElement.scrollWidth, document.documentElement.clientWidth]);
    log('7 móvil', h, 'scrollWidth/clientWidth', w);
    await page.screenshot({ path: SP + '/shots/m' + h.slice(2) + '.png' });
  }
  await page.goto('http://127.0.0.1:8121/#/mazos/demo-mod-03'); await page.waitForSelector('article.ficha'); await page.waitForTimeout(300);
  log('7 móvil ficha', await page.evaluate(() => [document.documentElement.scrollWidth, document.documentElement.clientWidth]));
  await page.screenshot({ path: SP + '/shots/m-ficha.png' });
  // generar vista
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto('http://127.0.0.1:8121/#/generar'); await page.waitForSelector('main h1'); await page.screenshot({ path: SP + '/shots/8-generar.png' });
  // colección propia: alta, +/−, borrar, exportar, importar y móvil
  await page.goto('http://127.0.0.1:8121/#/coleccion'); await page.waitForSelector('.page-col');
  await listo(); await page.click('[data-key=masacc]'); await page.click('[data-key=nueva]'); await page.fill('#dlg-nombre', 'Carpeta'); await page.click('dialog [data-key=dlg-go]');
  await page.waitForSelector('.ktabs [aria-pressed=true] >> text=Carpeta'); await page.waitForSelector('dialog[open]', { state: 'detached' }).catch(() => {});
  await page.click('[data-key=alta]'); await page.fill('#alta-q', 'Sol'); await page.click('[data-key=alta-nom-0]');
  await page.waitForSelector('[data-key=alta-imp-0]'); await page.check('[data-key=alta-imp-0]'); await page.fill('#alta-n', '2');
  await page.selectOption('#alta-e', 'NM'); await page.click('dialog [data-key=dlg-go]'); await page.waitForTimeout(500);
  await page.click('dialog [data-key=dlg-cancel]');
  await page.waitForSelector('.clist .crow'); log('9 alta:', await page.locator('.clist .crow').first().innerText().then(t => t.replace(/\n/g, ' ')));
  ok(await page.locator('.clist [data-key^=mas-]').count() === 0, 'lista de consulta sin −/+');
  await editar(true); await page.click('.clist [data-key^=mas-]'); await page.waitForTimeout(400); log('9 +1:', await page.locator('.clist .qn').first().innerText());
  await page.click('.clist [data-key^=menos-]'); await page.waitForTimeout(400); log('9 −1:', await page.locator('.clist .qn').first().innerText());
  const csv = await page.evaluate(() => fetch(document.querySelector('[data-key=exp]').href).then(r => r.text()));
  log('9 exportar:', csv.split('\n').length - 1, 'líneas');
  await page.click('[data-key=vista-rejilla]'); await page.waitForSelector('.cgrid'); await page.screenshot({ path: SP + '/shots/9-coleccion.png', fullPage: true });
  await page.click('.cgrid [data-key^=zoomg-]'); await page.click('dialog [data-key^=zdel-] >> nth=0'); await page.click('dialog [data-key=dlg-go]'); await page.waitForSelector('.empty');
  await page.click('[data-key=imp]'); await page.setInputFiles('#imp-f', { name: 'c.csv', mimeType: 'text/csv', buffer: Buffer.from(csv) });
  await page.click('dialog [data-key=dlg-go]'); await page.waitForSelector('.cgrid .ccard'); log('9 importar:', await page.locator('.cgrid .ccard').count(), 'cartas');
  await page.setViewportSize({ width: 390, height: 844 }); await page.waitForTimeout(300);
  log('9 móvil colección', await page.evaluate(() => [document.documentElement.scrollWidth, document.documentElement.clientWidth]));
  await page.screenshot({ path: SP + '/shots/m-coleccion.png', fullPage: true });
  await page.setViewportSize({ width: 1280, height: 900 });
  // deseados: lo que falta de un mazo bloqueado y lista de compra
  await page.goto('http://127.0.0.1:8121/#/posibles/todos?est=bloqueado'); await page.waitForSelector('.list .item');
  await page.click('.list .item a.pick >> nth=0'); await page.waitForSelector('article.ficha');
  await page.click('[data-key^=deseos-]'); await page.waitForSelector('#toast:not([hidden])'); log('10 deseados:', await page.locator('#toast').innerText());
  await page.click('[data-key=nav-coleccion]'); await page.waitForSelector('.page-col'); log('10 toast tras navegar: oculto', await page.locator('#toast').isHidden());
  if (!(await page.locator('#toast').isHidden())) throw new Error('el toast sigue visible tras cambiar de pantalla (Q2)');
  await page.goto('http://127.0.0.1:8121/#/coleccion?tab=deseados'); await page.waitForSelector('#compra-t');
  log('10 compra:', await page.locator('[aria-label="Lista de compra"] li').count(), 'líneas ·', await page.locator('#compra-t ~ .listmeta').innerText());
  await page.fill('#des-n', 'Sol Ring'); await page.click('[data-key=des-go]'); await page.waitForTimeout(400);
  await page.screenshot({ path: SP + '/shots/10-deseados.png', fullPage: true });
  // alta (sin precio de compra en el formulario), cabecera; sin pestaña Compras (van en la vista ampliada)
  await page.goto('http://127.0.0.1:8121/#/coleccion'); await page.waitForSelector('.page-col');
  await page.click('.ktabs [data-key^=k-]:not([data-key=k-null]) >> text=Carpeta');
  await page.click('[data-key=alta]'); await page.fill('#alta-q', 'Sol'); await page.click('[data-key=alta-nom-0]');
  await page.waitForSelector('[data-key=alta-imp-0]'); await page.check('[data-key=alta-imp-0]'); log('11 sin precio en el alta:', await page.locator('#alta-p, #alta-m').count());
  await page.click('dialog [data-key=dlg-go]'); await page.waitForTimeout(500); await page.click('dialog [data-key=dlg-cancel]'); await page.waitForTimeout(300);
  log('11 cabecera:', (await page.locator('.stats.big').innerText()).replace(/\n/g, ' '));
  ok(await page.locator('[data-key=tab-compras]').count() === 0, 'sin pestaña Compras: las compras se ven y editan en la vista ampliada de la carta');
  const imp = await page.evaluate(async () => {   // una compra con precio (como la de un CSV con precio_compra) y abrir su carta ampliada
    const k = (await (await fetch('/api/colecciones?juego=mtg')).json()).colecciones.find(k => k.editable && k.copias);
    const x = (await (await fetch('/api/copias?juego=mtg&coleccion=' + k.id)).json()).filas[0];
    await fetch('/api/copias', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ coleccion_id: x.coleccion_id, impresion_id: x.impresion_id, cantidad: 1, modo: 'sumar', precio_unidad: 150, moneda: 'EUR' }) });
    window.FortunaVistas.ampliar(x.impresion_id); return x.impresion_id;
  });
  await page.waitForSelector('dialog[open] [aria-label=Compras] [data-key^=cedit-]');
  await page.click('dialog [data-key^=cedit-] >> nth=0'); await page.fill('#cmp-p', '2'); await page.click('dialog [data-key=dlg-go]'); await page.waitForTimeout(500);
  const cps = await page.evaluate(async i => (await (await fetch('/api/compras?impresion_id=' + encodeURIComponent(i))).json()).filas, imp);
  ok(cps.some(c => c.precio_unidad === 200), 'compra editada desde la vista ampliada (2,00 €)'); log('11 compras en la vista ampliada:', cps.length);
  // vista ampliada: abrir desde la lista, −/+ dentro, flecha a la siguiente, Esc devuelve el foco a la carta; a 390 px sin desborde
  await page.goto('http://127.0.0.1:8121/#/coleccion'); await page.waitForSelector('.page-col'); await page.click('[data-key=vista-lista]');
  await page.click('.ktabs [data-key^=k-]:not([data-key=k-null]) >> text=Carpeta'); await page.waitForTimeout(300); await page.click('[data-key^=zoom-] >> nth=0'); await page.waitForSelector('dialog[open] .zoom');
  log('15 zoom:', await page.locator('#dlg-t').innerText(), '·', await page.locator('dialog .zfields dt').count(), 'campos ·', await page.locator('dialog [aria-label="Tus lotes de esta carta"] li').count(), 'lotes');
  const lq = page.locator('dialog [aria-label="Tus lotes de esta carta"] .qn'), q0 = await lq.first().innerText(); await page.click('dialog [data-key^=mas-] >> nth=0'); await page.waitForTimeout(600);
  log('15 zoom +1:', q0, '->', await lq.first().innerText(), '· foco en', await page.evaluate(() => document.activeElement.dataset.key));
  await page.click('dialog [data-key^=menos-] >> nth=0'); await page.waitForTimeout(600);
  const t0 = await page.locator('#dlg-t').innerText(); await page.keyboard.press('ArrowRight'); await page.waitForTimeout(500);
  log('15 zoom →:', t0, '->', await page.locator('#dlg-t').innerText());
  await page.keyboard.press('Escape'); await page.waitForTimeout(300);
  log('15 zoom Esc: abierto', await page.locator('dialog[open]').count(), '· foco en', await page.evaluate(() => document.activeElement.dataset.key));
  await page.setViewportSize({ width: 390, height: 800 }); await page.click('[data-key=vista-rejilla]'); await page.click('[data-key^=zoomg-] >> nth=0'); await page.waitForSelector('dialog[open] .zoom');
  log('15 zoom 390: desborde', await page.evaluate(() => { const d = document.querySelector('dialog'); return d.scrollWidth > d.clientWidth || document.documentElement.scrollWidth > 390; }));
  await page.screenshot({ path: SP + '/shots/15-zoom-390.png' }); await page.keyboard.press('Escape');
  await page.locator('.cgrid .ccard').first().locator('[data-key^=zoomg-]').click(); await page.waitForSelector('dialog [data-key=zoom-x]');
  await page.click('dialog [data-key=zoom-x]'); log('15 salir con el botón: diálogo abierto', await page.evaluate(() => document.querySelector('dialog').open));
  await page.locator('.cgrid .ccard').first().locator('[data-key^=zoomg-]').click(); await page.waitForSelector('dialog [data-key=zoom-x]');
  await page.mouse.click(2, 2); await page.waitForTimeout(300); log('15 salir tocando fuera: diálogo abierto', await page.evaluate(() => document.querySelector('dialog').open));
  // tarjeta de la rejilla: solo resume (sin −/+ ni borrar); «Wanted» se cambia en la vista ampliada, a 390 px
  const tarj = page.locator('.cgrid .ccard').first(), sm = async () => (await page.locator('.cgrid .ccard').first().locator('.qsum').innerText()).replace(/\s+/g, ' ').trim();
  log('16 tarjeta:', await sm(), '· botones en la tarjeta:', await tarj.locator('.qb').count());
  await tarj.locator('[data-key^=zoomg-]').click(); await page.waitForSelector('dialog [data-key^=wmas-]');
  await page.click('dialog [data-key^=wmas-]'); await page.waitForTimeout(600); await page.keyboard.press('Escape'); await page.waitForTimeout(300);
  log('16 +wanted:', await sm(), '· desborde', await page.evaluate(() => document.documentElement.scrollWidth > 390));
  await page.screenshot({ path: SP + '/shots/16-tarjetas-390.png' });
  await tarj.locator('[data-key^=zoomg-]').click(); await page.waitForSelector('dialog [data-key^=wmenos-]');
  await page.click('dialog [data-key^=wmenos-]'); await page.waitForTimeout(500); await page.keyboard.press('Escape'); await page.waitForTimeout(300); log('16 deshecho:', await sm());
  await page.setViewportSize({ width: 1280, height: 900 }); await page.click('[data-key=vista-lista]'); await page.waitForTimeout(300);
  // más filtros (datos de Scryfall de la semilla): solo las rojas
  await page.goto('http://127.0.0.1:8121/#/coleccion'); await page.waitForSelector('.masf');
  await page.click('.masf summary'); await page.selectOption('#f-color', 'R'); await page.waitForFunction(() => /\(1\)/.test(document.querySelector('.masf summary').textContent));
  log('13 filtro color:', await page.locator('.listmeta').first().innerText(), '·', await page.locator('.masf summary').innerText());
  await page.click('[data-key=f-limpia]'); await page.waitForTimeout(300);
  // «Mostrar 50 más» pasado el tope de 200 de la API: la pantalla pide varias páginas y no da error
  for (let i = 0; i < 5; i++) { await page.click('[data-key=more]'); await page.waitForTimeout(400); }
  log('19 más de 200:', await page.locator('.more span').innerText().catch(() => 'todo'), '·', await page.locator('.clist .crow').count(), 'filas · error', await page.locator('.page-col .banner.error').count());
  // mover en bloque y borrar una colección moviendo sus cartas
  await page.click('[data-key=tab-copias]'); await page.waitForSelector('.ktabs');
  await listo(); await page.click('[data-key=masacc]'); await page.click('[data-key=nueva]'); await page.fill('#dlg-nombre', 'Caja'); await page.click('dialog [data-key=dlg-go]'); await page.waitForTimeout(400);
  await page.click('.ktabs button >> text=Carpeta'); await page.click('[data-key=vista-lista]'); await page.waitForSelector('[data-key=editar]'); await editar(true); await page.waitForSelector('.clist .ck');
  await page.check('.clist .ck >> nth=0'); await page.waitForSelector('.bloque'); await page.click('[data-key=blq-mover]');
  await page.selectOption('#blq-s', { label: 'Caja' }); await page.click('dialog [data-key=dlg-go]'); await page.waitForTimeout(500);
  log('12 mover:', await page.locator('#toast').innerText());
  await page.click('.ktabs button >> text=Caja'); await page.waitForSelector('.ovk[aria-pressed=true] >> text=Caja'); await page.waitForSelector('.clist .crow'); log('12 en Caja:', await page.locator('.clist .crow').count(), 'lotes');
  await listo(); await page.click('[data-key=masacc]'); await page.click('[data-key=borrark]'); await page.waitForSelector('dialog[open]'); await page.click('dialog [data-key=dlg-go]'); await page.waitForTimeout(500);
  log('12 borrar:', await page.locator('#toast').innerText());
  // resumen de arriba (R2 valor honesto, R3 compacto): cifras, tarjetas de colección y, a 390×844, la primera carta por encima de 780 px
  await page.goto('http://127.0.0.1:8121/#/coleccion'); await page.waitForSelector('.ovw');
  log('17 resumen:', (await page.locator('.statline').innerText()).replace(/\n/g, ' '), '·', await page.locator('.ovw p.small').allInnerTexts(), '·', await page.locator('.ovcards .ovk').count(), 'tarjetas');
  await page.click('.ovcards .ovk >> nth=1'); await page.waitForTimeout(400); log('17 abre:', await page.locator('#col-t').innerText(), '· pulsada', await page.locator('.ovk[aria-pressed=true] b').innerText());
  await page.setViewportSize({ width: 390, height: 844 }); await page.click('.ovcards .ovk >> nth=0'); await page.waitForSelector('[data-key=k-null][aria-pressed=true]'); await page.waitForTimeout(500); await editar(false);
  log('17 móvil: alto de fila', Math.round((await page.locator('.clist .crow').first().boundingBox()).height), 'px · primera fila en y =', Math.round((await page.locator('.clist .crow, .cgrid .ccard').first().boundingBox()).y + await page.evaluate(() => window.scrollY)), '· desborde', await page.evaluate(() => document.documentElement.scrollWidth > 390));
  await page.screenshot({ path: SP + '/shots/17-resumen-390.png' });
  // R3 a 390×844: «Más acciones» y «Filtros y orden» plegados (aria-expanded), botones de 44 px y avisos que se quitan y no vuelven
  const alto = sel => page.evaluate(s => Math.min(...[...document.querySelectorAll(s)].filter(e => e.offsetParent).map(e => e.getBoundingClientRect().height)), sel);
  log('18 plegado:', await page.locator('#col-masacc button:visible, #col-masacc a:visible').count(), 'acciones y', await page.locator('#col-filtros select:visible').count(), 'selects visibles');
  await listo(); await page.click('[data-key=masacc]'); log('18 más acciones:', await page.getAttribute('[data-key=masacc]', 'aria-expanded'), '·', await page.locator('#col-masacc .btn:visible').count(), 'botones · alto mínimo', await alto('#col-masacc .btn'));
  await listo(); await page.click('[data-key=masacc]'); await page.click('[data-key=filt]');
  log('18 filtros:', await page.getAttribute('[data-key=filt]', 'aria-expanded'), '·', await page.locator('#col-filtros select:visible').count(), 'selects · alto mínimo', await alto('#col-filtros select'));
  await page.selectOption('#col-a', 'foil'); await page.waitForTimeout(500); log('18 contador:', await page.locator('[data-key=filt]').innerText(), '· abierto tras repintar', await page.getAttribute('[data-key=filt]', 'aria-expanded'));
  await page.selectOption('#col-a', ''); await page.waitForTimeout(400); await page.click('[data-key=filt]');
  const avisos = await page.locator('[data-key^=aviso-]').count();
  if (avisos) { await page.click('[data-key^=aviso-] >> nth=0'); log('18 aviso quitado; foco en', await page.evaluate(() => document.activeElement.id)); }
  await page.reload(); await page.waitForSelector('.ovw'); await page.waitForTimeout(400);
  log('18 avisos:', avisos, '->', await page.locator('[data-key^=aviso-]').count(), '· primera fila en y =', Math.round((await page.locator('.clist .crow, .cgrid .ccard').first().boundingBox()).y + await page.evaluate(() => window.scrollY)), '· desborde', await page.evaluate(() => document.documentElement.scrollWidth > 390));
  await page.screenshot({ path: SP + '/shots/18-compacto-390.png' }); await page.setViewportSize({ width: 1280, height: 900 });
  // vista ampliada: «Eliminar todos los lotes de esta carta», con confirmación
  await page.goto('http://127.0.0.1:8121/#/coleccion'); await page.waitForSelector('.ovw'); await page.click('.ktabs button >> text=Carpeta'); await page.click('[data-key=vista-lista]');
  await page.waitForSelector('.ovk[aria-pressed=true] >> text=Carpeta'); await page.waitForTimeout(400); await page.waitForSelector('.clist .crow'); await editar(true); await page.click('.clist [data-key^=mas-] >> nth=1'); await page.waitForTimeout(500);
  await page.click('[data-key^=zoom-] >> nth=0'); await page.waitForSelector('dialog[open] .zoom');
  const nl = await page.locator('dialog [aria-label="Tus lotes de esta carta"] li').count();
  await page.click('dialog [data-key=zdel-todos]'); log('20 confirmar:', await page.locator('#dlg-d').innerText());
  await page.click('dialog [data-key=dlg-go]'); await page.waitForTimeout(600);
  log('20 eliminar todos:', nl, 'lotes ->', await page.locator('#toast').innerText(), '· diálogo abierto', await page.locator('dialog[open]').count(), '· filas en Carpeta', await page.locator('.clist .crow').count());
  // G5: el diálogo se cierra al cambiar de pantalla; a 390×844, «Añadir» se ve sin desplazar (hoja inferior con acciones fijas)
  await page.setViewportSize({ width: 390, height: 844 }); await page.click('[data-key=alta]'); await page.waitForSelector('dialog[open] #alta-q');
  await page.fill('#alta-q', 'Sol'); await page.click('[data-key=alta-nom-0]'); await page.waitForSelector('[data-key=alta-imp-0]');
  const go = await page.locator('dialog [data-key=dlg-go]').boundingBox(); log('21 hoja: «Añadir» en y =', Math.round(go.y), '-', Math.round(go.y + go.height));
  ok(go.y + go.height <= 844, '«Añadir» visible sin desplazar a 390×844');
  await page.screenshot({ path: SP + '/shots/21-hoja-390.png' });
  await page.evaluate(() => { location.hash = '#/mtg/mazos'; }); await page.waitForSelector('.page-mazos');
  log('21 navegar con el diálogo abierto: abierto', await page.locator('dialog[open]').count()); ok(await page.locator('dialog[open]').count() === 0, 'el diálogo se cierra al cambiar de pantalla');
  await page.setViewportSize({ width: 1280, height: 900 });
  // constructor (plan de mazo): crear → añadir cartas del catálogo (sin tenerlas) → se guarda solo; Magic y, si está activo, Riftbound.
  // Capturas a 1280 y 390, claro y oscuro, en CAPTURAS_CONSTRUCTOR (o shots/)
  const CAP = process.env.CAPTURAS_CONSTRUCTOR || SP + '/shots';
  const fotos = async (nombre, dir) => {
    for (const [w, hh] of [[1280, 900], [390, 844]]) for (const cs of ['light', 'dark']) {
      await page.setViewportSize({ width: w, height: hh }); await page.emulateMedia({ colorScheme: cs }); await page.waitForTimeout(250);
      await page.screenshot({ path: `${dir || CAP}/${nombre}-${w}-${cs === 'light' ? 'claro' : 'oscuro'}.png`, fullPage: !(await page.locator('dialog[open]').count()) });
      ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1), nombre + ': sin scroll horizontal a ' + w);
    }
    await page.setViewportSize({ width: 1280, height: 900 }); await page.emulateMedia({ colorScheme: 'light' });
  };
  // «Elegir portada»: rejilla con las cartas del mazo; tocar una la guarda y la lista la usa; «Restablecer» vuelve a la predeterminada
  const CAPP = process.env.CAPTURAS_PORTADA || SP + '/shots';
  const portada = async (id, juego, n) => {
    const mazo = async () => (await page.evaluate(j => fetch('/api/mazos?juego=' + j).then(r => r.json()), juego)).mazos.filter(m => m.id === id)[0];
    await page.goto('http://127.0.0.1:8121/#/' + juego + '/mazos/' + encodeURIComponent(id)); await page.waitForSelector('article.ficha'); await listo();
    await page.click('[data-key=portada]'); await page.waitForSelector('dialog[open] .portadas');
    const nt = await page.locator('dialog .portadas button').count(); ok(nt > 1, 'portada: la rejilla tiene las cartas del mazo (' + nt + ')');
    ok(await page.locator('dialog [data-key=portada-def]').isDisabled(), 'portada: «Restablecer» desactivado sin portada elegida');
    await fotos(n + '-elegir', CAPP);
    const b = page.locator('dialog .portadas button').nth(1), ref = (await b.getAttribute('data-key')).replace(/^portada-/, '');
    await b.click(); await page.waitForSelector('#toast:not([hidden])'); await listo();
    ok((await mazo()).portada === ref, 'portada guardada (' + ref + ')');
    await page.click('[data-key=portada]'); await page.waitForSelector('dialog[open] .portadas');
    ok(await page.locator(`dialog .portadas [data-key="portada-${ref}"]`).getAttribute('aria-pressed') === 'true', 'portada: la elegida sale marcada');
    await page.click('dialog [data-key=portada-def]'); await page.waitForSelector('dialog[open]', { state: 'detached' }); await listo();
    ok((await mazo()).portada === null, 'portada restablecida');
    await page.evaluate(([i, r]) => fetch('/api/mazos/' + encodeURIComponent(i) + '/portada', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ ref: r }) }), [id, ref]);
    await page.goto('http://127.0.0.1:8121/#/' + juego + '/' + ((await mazo()).built ? 'mazos' : 'posibles') + '/todos'); await page.reload(); await page.waitForSelector('.list .item'); await fotos(n + '-lista', CAPP);
    log('25 portada', juego, id, ':', nt, 'cartas ·', ref, '· img en la lista', (await mazo()).img);
  };
  await portada('demo-com-01', 'mtg', '1-mtg');
  const activos = (await page.evaluate(() => fetch('/api/juegos').then(r => r.json()))).juegos.map(j => j.clave);
  await page.goto('http://127.0.0.1:8121/#/mtg/posibles'); await listo(); await page.click('[data-key=nuevo-mazo]'); await page.waitForSelector('dialog[open] #nv-nom');
  await page.fill('#nv-nom', 'Plan Quistis'); await page.check('#nv-fmt input[value=com]'); await fotos('1-nuevo-mtg');
  await page.click('dialog [data-key=dlg-go]'); await page.waitForSelector('article.ficha.plan-ed'); await listo();
  if (await page.getAttribute('[data-key=dv-rejilla]', 'aria-pressed') !== 'true') { await page.click('[data-key=dv-rejilla]'); await listo(); }   // la vista se recuerda: empieza en Rejilla
  await page.fill('#pb-q', 'Quistis'); await page.click('[data-key="pc-Quistis Trepe"]');
  await page.waitForFunction(() => /Comandante: Quistis Trepe/.test(document.querySelector('.theme').innerText));
  await page.fill('#pb-q', ''); await page.selectOption('#pb-tipo', 'Creature'); await page.selectOption('#pb-color', 'U'); await page.waitForSelector('.pb-ln [data-key^=pa-]');
  await page.click('.pb-ln [data-key^=pa-] >> nth=1'); await page.waitForSelector('.zona-main .dvc'); await listo();
  await page.click('.zona-main [data-key^="pp-main|"] >> nth=0'); await page.waitForFunction(() => /Principal · 2/.test(document.querySelector('.zona-main h2').innerText));
  await page.reload(); await page.waitForSelector('article.ficha.plan-ed');
  const zm = await page.locator('.zona-main h2').innerText(), est = await page.locator('[data-key=plan-estado]').innerText();
  log('22 plan Magic:', zm, '·', est, '·', await page.locator('.plan-avisos li').count(), 'avisos'); ok(/Principal · 2/.test(zm) && await page.locator('.plan-avisos').count() === 1, 'plan de Magic guardado con sus avisos (no bloquean)');
  // «Poder y bracket»: en el plan y en cualquier mazo de Magic; estimación, nunca «verificado». Capturas en CAPTURAS_PODER (o shots/)
  const CAPW = process.env.CAPTURAS_PODER || SP + '/shots';
  const panelPoder = async (que) => {
    const t = await page.locator('[data-key=poder]').innerText();
    ok(/Bracket sugerido [234]/.test(t) && /Game Changer/.test(t) && /Estimación según la guía beta de Wizards; acuérdalo con tu mesa/.test(t) && !/verificado/i.test(t), que + ': panel Poder y bracket');
    ok(!/verificado|Nivel [SABC]/.test(await page.locator('article.ficha').innerText()), que + ': la ficha no enseña «verificado» ni «Nivel»');
    ok(await page.locator('[data-key=poder] .br').count() === 7 && /\d+\/100/.test(t), que + ': poder 0–100 con 7 barras');
    log('26 poder', que, ':', t.split('\n').slice(1, 3).join(' · '));
  };
  await panelPoder('plan'); await page.locator('[data-key=poder]').scrollIntoViewIfNeeded(); await fotos('1-plan-mtg', CAPW);
  await fotos('2-ficha-mtg-rejilla'); await page.click('[data-key=dv-lista]'); await page.waitForSelector('.plan-ln'); await fotos('3-ficha-mtg-lista'); await page.click('[data-key=dv-rejilla]');
  await page.goto('http://127.0.0.1:8121/#/mtg/posibles/commander'); await page.waitForSelector('.list .item'); ok(/Plan Quistis/.test(await page.locator('.list').innerText()), 'el plan sale en Posibles mazos');
  { // la fila de Commander: «29/100 · casual · Bracket 2 est.» (y su texto completo para lector), sin «Nivel» ni «verificado»
    const t = await page.locator('.list .item', { hasText: 'Plan Quistis' }).locator('[data-key=poder-fila]').innerText(), lt = await page.locator('.list').innerText();
    ok(/^\d+\/100 · \S+( \S+)? · Bracket [234] est\./.test(t) && !/Nivel|verificado/.test(lt), 'lista: el plan de Commander dice «N/100 · etiqueta · Bracket N est.»');
    ok(/^Poder \d+ de 100, .+, bracket sugerido [234], estimación/.test(await page.locator('.list .item', { hasText: 'Plan Quistis' }).locator('[data-key=poder-fila] .sr').textContent()), 'lista: texto completo para lector de pantalla');
    ok(await page.locator('.list [data-key=poder-fila]').count() > 1, 'lista: el poder sale en todos los mazos de Commander, no solo en los planes');
  }
  await fotos('2-lista', CAPW);
  await page.goto('http://127.0.0.1:8121/#/mtg/mazos/demo-com-01'); await page.waitForSelector('article.ficha'); await listo(); await panelPoder('demo-com-01');
  ok(await page.evaluate(() => { const p = document.querySelector('[data-key=poder]'), g = document.querySelector('.f-how'); return !!g && !!(p.compareDocumentPosition(g) & Node.DOCUMENT_POSITION_FOLLOWING); }), 'ficha con guía: el panel va tras el resumen, antes de «Cómo se juega»');
  await page.locator('[data-key=poder]').scrollIntoViewIfNeeded(); await fotos('3-ficha-demo', CAPW);
  { // «Consistencia» junto a «Poder»: maná por color con veredicto, mano inicial, legalidad y precio; estimación. Capturas en CAPTURAS_CONSISTENCIA
    const CAPC = process.env.CAPTURAS_CONSISTENCIA || SP + '/shots';
    for (const [id, fmt] of [['demo-mod-01', 'Modern'], ['demo-com-01', 'Commander']]) {
      await page.goto('http://127.0.0.1:8121/#/mtg/mazos/' + id); await page.waitForSelector('[data-key=consistencia]'); await listo();
      const c = page.locator('[data-key=consistencia]'), t = await c.innerText();
      ok(/Maná por color/.test(t) && /(bien|justo|flojo)/.test(t) && /Mano de 7 jugable/.test(t) && /\d+ %/.test(t) && /estimación/.test(t), id + ': panel Consistencia');
      ok(new RegExp('(No legal|Legal) en ' + fmt).test(t) && /Mazo entero/.test(t), id + ': legalidad en ' + fmt + ' y precio');
      ok(await page.evaluate(() => { const p = document.querySelector('[data-key=poder]'), k = document.querySelector('[data-key=consistencia]'); return !!(p.compareDocumentPosition(k) & Node.DOCUMENT_POSITION_FOLLOWING); }), id + ': Consistencia tras Poder');
      await c.locator('summary').first().click(); ok(await c.locator('table th[scope=row]').count() > 0, id + ': tabla alternativa del maná');
      log('28 consistencia', id, ':', t.split('\n').filter(l => / %$|Legal en|Mazo entero/.test(l)).slice(0, 4).join(' · '));
      await c.scrollIntoViewIfNeeded(); await fotos((id === 'demo-mod-01' ? '1-modern' : '2-commander'), CAPC);
    }
    ok(await page.evaluate(() => fetch('/api/mazos/demo-mod-01').then(r => r.json()).then(d => d.consistencia.legal[0].f === 'mod')), 'API: la legalidad de un mazo de Modern es la de Modern');
  }
  { // «Tier» de un mazo de 60 cartas (fortuna/meta.py): sin meta, T4–T6 y aviso; «Actualizar meta de Modern» (GitHub de juguete); con meta, arquetipo,
    // cuota y winrate en la ficha, «T1 · 56/100» en la lista y la página Tier con la tabla de cartas. Capturas en CAPTURAS_TIER (o shots/)
    const CAPT = process.env.CAPTURAS_TIER || SP + '/shots', U = 'http://127.0.0.1:8121/';
    const fila = async () => { for (const v of ['posibles', 'mazos']) { await page.goto(U + '#/mtg/' + v + '/modern'); await page.waitForSelector('main h1'); await listo(); if (await page.locator('[data-key="deck-demo-mod-01"]').count()) return page.locator('.list .item', { has: page.locator('[data-key="deck-demo-mod-01"]') }); } throw new Error('demo-mod-01 no sale en Modern'); };
    await page.goto(U + '#/mtg/mazos/demo-mod-01'); await page.waitForSelector('[data-key=tier]'); await listo();
    let t = await page.locator('[data-key=tier]').innerText();
    ok(/Tier [456]/.test(t) && /Tiers 1–3 requieren datos del meta/.test(t) && /estimación/i.test(t), 'tier sin meta: T4–T6 con aviso «Tiers 1–3 requieren datos del meta»');
    ok(await page.evaluate(() => { const a = document.querySelector('[data-key=tier]'), b = document.querySelector('[data-key=poder]'); return !!(a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING); }), 'el panel Tier va antes de Poder');
    log('29 tier sin meta:', t.split('\n').slice(1, 3).join(' · '));
    await page.locator('[data-key=tier]').scrollIntoViewIfNeeded(); await fotos('1-ficha-sin-meta', CAPT);
    let f = await fila(), ft = await f.locator('[data-key=tier-fila]').innerText();
    ok(/^T[456] · \d+\/100/.test(ft) && /sin datos del meta/.test(await f.locator('[data-key=tier-fila] .sr').textContent()), 'lista sin meta: «T5 · 56/100» con asterisco y texto para lector');
    await fotos('2-lista-sin-meta', CAPT);
    await page.goto(U + '#/mtg/inventario'); await page.waitForSelector('[data-key=meta-estado]'); await listo();
    ok((await page.locator('[data-key=meta-act]').innerText()).trim() === 'Actualizar meta de Modern' && /MTGOFormatData/.test(await page.locator('[data-key=meta]').innerText()) && /Melee pesa más que MTGO/.test(await page.locator('[data-key=meta]').innerText()), 'Inventario: botón «Actualizar meta de Modern» con créditos y sesgos');
    await page.click('[data-key=meta-act]'); await page.waitForFunction(() => /listas de Modern hasta el/.test(document.querySelector('[data-key=meta-estado]').innerText), null, { timeout: 60000 });
    log('29 meta:', await page.locator('[data-key=meta-estado]').innerText());
    await page.locator('[data-key=meta]').scrollIntoViewIfNeeded(); await fotos('3-inventario-meta', CAPT);
    await page.goto(U + '#/mtg/mazos/demo-mod-01'); await page.waitForSelector('[data-key=tier-arq]'); await listo();
    t = await page.locator('[data-key=tier]').innerText();
    ok(/Se parece \d+ % a Rakdos Control \(Tier 1 del arquetipo\)/.test(t) && /del meta, winrate [\d,]+ % en \d+ partidas/.test(t) && /Tier [12]/.test(t) && /Por qué Tier/.test(t), 'tier con meta: arquetipo, tier, cuota y winrate con partidas');
    log('29 tier con meta:', t.split('\n').slice(1, 4).join(' · '));
    await page.locator('[data-key=tier]').scrollIntoViewIfNeeded(); await fotos('4-ficha-meta', CAPT);
    f = await fila(); ok(/^T[12] · \d+\/100/.test(await f.locator('[data-key=tier-fila]').innerText()) && !(await f.locator('[data-key=tier-fila] .ast').count()), 'lista con meta: «T2 · 56/100» sin asterisco');
    await fotos('5-lista-meta', CAPT);
    await f.locator('[data-key="tier-lnk-demo-mod-01"]').click(); await page.waitForSelector('.page-tier .tier-cartas'); await listo();
    ok(/#\/mtg\/tier\/demo-mod-01$/.test(page.url()) && /^Tier de /.test(await page.locator('main h1').innerText()), 'Mis mazos → página Tier');
    const pt = await page.locator('main').innerText();
    ok(/Cómo sale/.test(pt) && /Índice de meta/.test(pt) && /Parecido con los arquetipos/.test(pt) && /Consistencia y poder/.test(pt) && /Datos y sesgos/.test(pt) && /MTG_decklistcache/.test(pt), 'página Tier: pasos, índice, arquetipos, consistencia y fuentes');
    ok(await page.locator('.tier-cartas li').count() > 10 && await page.locator('.tier-cartas .tag').count() === await page.locator('.tier-cartas li').count(), 'página Tier: tabla de cartas con «sube/baja la media»');
    log('29 página tier:', await page.locator('.tier-cartas li').count(), 'cartas ·', (await page.locator('[data-key=tier] .pb-top').innerText()).replace(/\n/g, ' '));
    await fotos('6-pagina-tier', CAPT);
    await page.goto(U + '#/mtg/mazos/demo-mod-01'); await page.waitForSelector('[data-key=ver-tier]'); await page.click('[data-key=ver-tier]'); await page.waitForSelector('.page-tier'); ok(/tier\/demo-mod-01$/.test(page.url()), 'ficha → página Tier');
    await page.goto(U + '#/mtg/tier/demo-com-01'); await page.waitForSelector('main h1'); await listo(); ok(/Sin tier para este mazo/.test(await page.locator('main').innerText()), 'Commander: sin página de tier');
  }
  await page.goto('http://127.0.0.1:8121/#/mtg/mazos/demo-com-02'); await page.waitForSelector('article.ficha'); await listo(); await panelPoder('demo-com-02'); await fotos('4-ficha-demo', CAPW);
  await page.goto('http://127.0.0.1:8121/#/mtg/inventario'); await page.waitForSelector('[data-key=combos]'); await listo();
  ok(/Commander Spellbook/.test(await page.locator('#dc-t').locator('..').innerText()), 'Datos de las cartas: crédito a Commander Spellbook');
  await page.click('[data-key=combos]'); await page.waitForFunction(() => !document.querySelector('[data-key=combos]').disabled, null, { timeout: 120000 });
  log('27 Actualizar combos:', await page.locator('#dc-t').locator('..').locator('.banner').innerText().catch(() => 'ok (descargados)'));
  await page.goto('http://127.0.0.1:8121/#/mtg/posibles/commander'); await page.waitForSelector('.list .item');
  { // «Plan de mazo» solo mientras no está construido (lista y ficha)
    const fila = page.locator('.list .item', { hasText: 'Plan Quistis' }); ok(/Plan de mazo/.test(await fila.innerText()), 'plan sin construir: dice «Plan de mazo»');
    const pid = (await fila.locator('a.pick').getAttribute('data-key')).replace(/^deck-/, '');
    await page.evaluate(id => fetch('/api/mazos/' + encodeURIComponent(id) + '/construido', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{"confirmar":true}' }), pid);
    await page.goto('http://127.0.0.1:8121/#/mtg/mazos/commander'); await page.reload(); await page.waitForSelector('.list .item');   // marcado por la API: recargar los datos
    ok(!/Plan de mazo/.test(await page.locator('.list .item', { hasText: 'Plan Quistis' }).innerText()), 'plan construido: sin «Plan de mazo» en Mis mazos');
    await page.goto('http://127.0.0.1:8121/#/mtg/mazos/' + encodeURIComponent(pid)); await page.waitForSelector('article.ficha'); await listo();
    ok(!/Plan de mazo/.test(await page.locator('article.ficha .theme').innerText()), 'plan construido: sin «Plan de mazo» en la ficha');
    await page.evaluate(id => fetch('/api/mazos/' + encodeURIComponent(id) + '/desmarcar', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' }), pid);
  }
  { // formato por legalidad: un mazo «Otro» (como un precon de Standard) con todas sus cartas legales en Modern sale en la categoría Modern,
    // con «Legal en Modern» en la fila; su formato guardado no cambia. Capturas en CAPTURAS_FORMATO (o shots/)
    const CAPF = process.env.CAPTURAS_FORMATO || SP + '/shots';
    const fid = await page.evaluate(async () => {
      const J = { method: 'POST', headers: { 'Content-Type': 'application/json' } };
      const src = await (await fetch('/api/mazos/demo-mod-03')).json();
      const id = (await (await fetch('/api/mazos/nuevo', { ...J, body: JSON.stringify({ juego: 'mtg', nombre: 'Cloud de Standard', formato: 'otro' }) })).json()).id;
      const cambios = src.g.flatMap(g => g.i.map(x => ({ zona: 'main', ref: x[1], copias: x[0] })));
      await fetch('/api/mazos/' + encodeURIComponent(id) + '/cartas', { ...J, body: JSON.stringify({ cambios }) });
      return id;
    });
    await page.goto('http://127.0.0.1:8121/#/mtg/posibles'); await page.waitForSelector('.catgrid'); await listo();
    ok(/\+1 jugables/.test(await page.locator('[data-key=cat-modern]').innerText()), 'rejilla: Modern cuenta el mazo «Otro» jugable en Modern');
    await page.click('[data-key=cat-modern]'); await page.waitForSelector('.list .item'); await listo();
    const fila = page.locator('.list .item', { hasText: 'Cloud de Standard' });
    ok(await fila.count() === 1 && /Otro formato · Legal en Modern/.test(await fila.innerText()), 'categoría Modern: el mazo «Otro» legal en Modern sale con «Legal en Modern»');
    log('25 categoría Modern:', await page.locator('#count').innerText(), '·', (await fila.locator('.rs').innerText()));
    await fila.scrollIntoViewIfNeeded(); await fotos('1-filtro-modern', CAPF);
    await page.goto('http://127.0.0.1:8121/#/mtg/posibles/commander'); await page.waitForSelector('.list .item'); await listo();
    ok(await page.locator('.list .item', { hasText: 'Cloud de Standard' }).count() === 0, 'categoría Commander: no sale (60 cartas)');
    await page.goto('http://127.0.0.1:8121/#/mtg/posibles/otro'); await page.waitForSelector('.list .item'); await listo();
    ok(!/Legal en Modern/.test(await page.locator('.list .item', { hasText: 'Cloud de Standard' }).innerText()), 'en su categoría (Otro formato): sin «Legal en Modern»');
    await page.goto('http://127.0.0.1:8121/#/mtg/posibles?f=mod'); await page.waitForSelector('.list .item'); await listo();
    ok(/#\/mtg\/posibles\/modern$/.test(page.url()), 'los enlaces de antes (?f=mod) llevan a la categoría');
    await page.evaluate(id => fetch('/api/mazos/' + encodeURIComponent(id) + '/borrar', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ confirmar: true }) }), fid);
  }
  { // categorías y todos los formatos: de un formato sin mazos se crea un plan con ese formato ya elegido (tarjetas, no un <select>),
    // la ficha vuelve a su categoría. Capturas 390/1280, claro y oscuro, en CAPTURAS_CATEGORIAS (o shots/)
    const CAPK = process.env.CAPTURAS_CATEGORIAS || SP + '/shots';
    await page.goto('http://127.0.0.1:8121/#/mtg/posibles'); await page.waitForSelector('.catgrid'); await listo(); await fotos('1-rejilla-posibles', CAPK);
    await page.click('[data-key=cat-vacias]'); await page.click('.catvacias [data-key=cat-legacy]'); await page.waitForSelector('[data-key=nuevo-cat]'); await listo();
    ok(/No hay posibles mazos en Legacy/.test(await page.locator('.empty').innerText()), 'categoría vacía: estado vacío con «Nuevo mazo de Legacy»');
    await fotos('2-categoria-vacia', CAPK);
    await page.click('[data-key=nuevo-cat]'); await page.waitForSelector('dialog[open] #nv-fmt');
    ok(await page.locator('#nv-fmt input[type=radio]').count() === 12 && await page.locator('#nv-fmt input[value=leg]').isChecked() && await page.locator('dialog select#nv-fmt').count() === 0, 'Nuevo mazo: 12 formatos en tarjetas, Legacy ya elegido');
    await page.fill('#nv-nom', 'Legacy de prueba'); await fotos('3-nuevo-formatos', CAPK);
    await page.click('dialog [data-key=dlg-go]'); await page.waitForSelector('article.ficha.plan-ed'); await listo();
    ok(/^Legacy/.test(await page.locator('article.ficha .theme').innerText()) && (await page.locator('[data-key=back]').innerText()).trim() === 'Legacy', 'plan de Legacy: formato en la ficha y «volver» a Legacy');
    const lid = decodeURIComponent(page.url().split('/').pop());
    await page.click('[data-key=back]'); await page.waitForSelector('.list .item'); await listo();
    ok(/#\/mtg\/posibles\/legacy$/.test(page.url()) && /Legacy de prueba/.test(await page.locator('.list').innerText()), 'la lista de Legacy tiene el plan');
    await page.goto('http://127.0.0.1:8121/#/mtg/posibles'); await page.waitForSelector('.catgrid'); await listo();
    await page.fill('#mz-q', 'legacy de'); await page.press('#mz-q', 'Enter'); await page.waitForSelector('.list .item'); await listo();
    ok(/#\/mtg\/posibles\/todos\?q=legacy/.test(page.url()) && await page.locator('.list .item').count() === 1, 'el buscador de la rejilla busca en todas las categorías');
    await page.goto('http://127.0.0.1:8121/#/mtg/posibles/modern'); await page.waitForSelector('.list .item'); await listo(); await fotos('4-lista-modern', CAPK);
    await page.goto('http://127.0.0.1:8121/#/mtg/mazos'); await page.waitForSelector('.catgrid'); await listo(); await fotos('5-rejilla-mis-mazos', CAPK);
    log('29 categorías:', (await page.locator('.catcard .cat-n').allInnerTexts()).join(' · '));
    await page.evaluate(id => fetch('/api/mazos/' + encodeURIComponent(id) + '/borrar', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ confirmar: true }) }), lid);
  }
  { // Generar (Magic): los 11 formatos y «Opciones extra» (carta obligatoria con foto, colores, tema, qué cartas usar, presupuesto).
    // Error legible antes de lanzar, progreso, resultado con su ficha (poder y consistencia) y Guardar. Capturas en CAPTURAS_GENERAR (o shots/)
    const CAPG = process.env.CAPTURAS_GENERAR || SP + '/shots';
    await page.goto('http://127.0.0.1:8121/#/mtg/generar'); await page.waitForSelector('#gen-fmt'); await listo();
    ok(await page.locator('#gen-fmt input[type=radio]').count() === 11, 'Generar: los 11 formatos de Magic en tarjetas');
    ok(!(await page.locator('details.gx').getAttribute('open') !== null), 'Opciones extra: plegadas al entrar');
    await fotos('1-generar', CAPG);
    await page.check('#gen-fmt input[value=pau]'); await listo();
    await page.click('[data-key=gx-sum]'); await page.fill('#gx-q', 'Rinoa');
    await page.waitForSelector('.gx-grid .gx-pick'); await page.click('.gx-grid .gx-pick >> nth=0');
    ok(await page.locator('.gx-chip').count() === 1 && /Rinoa/.test(await page.locator('.gx-chip').innerText()) && /1 opción/.test(await page.locator('.gx-cnt').innerText()), 'carta obligatoria elegida (chip y contador)');
    await page.click('[data-key=gen]'); await page.waitForSelector('.banner.error'); await listo();
    const eg = await page.locator('.banner.error').innerText();
    log('32 generar: error legible:', eg.replace(/\n/g, ' ')); ok(/no es legal en Pauper/.test(eg), 'error legible: la obligatoria no es legal en Pauper');
    await fotos('2-error', CAPG);
    await page.check('#gen-fmt input[value=com]'); await listo();
    ok(await page.locator('details.gx[open] .gx-chip').count() === 1, 'al cambiar de formato las opciones siguen (y el bloque abierto)');
    await page.click('[data-key=gx-col-W]'); await page.click('[data-key=gx-col-G]'); await page.check('[data-key=gx-modo-exacto]'); await page.check('#gx-todas');
    ok(await page.locator('[data-key=gx-col-W][aria-pressed=true]').count() === 1 && await page.locator('#gx-pres').isDisabled(), 'colores con aria-pressed; presupuesto solo con «Incluir cartas que no tengo»');
    await page.check('#gx-sin'); ok(!(await page.locator('#gx-pres').isDisabled()), 'presupuesto activo con «Incluir cartas que no tengo»'); await page.uncheck('#gx-sin');
    await fotos('3-opciones', CAPG);
    await page.click('[data-key=gen]'); await page.waitForSelector('.jobbox, .gcard', { timeout: 20000 });
    if (await page.locator('.jobbox').count()) { ok(/Generando mazos de Commander/.test(await page.locator('.jobbox').innerText()), 'progreso con el formato'); await fotos('4-progreso', CAPG); }
    await page.waitForSelector('.gcard', { timeout: 120000 }); await listo();
    const gc = await page.locator('.gcard').first().innerText();
    log('33 generar Commander en torno a Rinoa:', await page.locator('.gcard').count(), 'propuestas ·', gc.split('\n').slice(0, 2).join(' · '));
    ok(/En torno a: Rinoa Heartilly/.test(gc) && /Commander · 100 cartas/.test(gc) && !/undefined/.test(await page.locator('main').innerText()), 'propuesta en torno a la carta, con formato y tamaño');
    await fotos('5-resultado', CAPG);
    await page.click('.gcard >> nth=0 >> [data-key^=ver-]'); await page.waitForSelector('article.ficha'); await listo();
    ok(await page.locator('[data-key=consistencia]').count() === 1 && /Rinoa Heartilly/.test(await page.locator('article.ficha').innerText()), 'ficha de la propuesta con su panel de consistencia');
    await fotos('6-ficha', CAPG);
    await page.goBack(); await page.waitForSelector('.gcard'); await listo();
    await page.click('.gcard >> nth=0 >> [data-key^=save-]'); await page.waitForSelector('#toast:not([hidden])');
    ok(/guardado en Posibles mazos/.test(await page.locator('#toast').innerText()), 'Guardar: la propuesta queda en Posibles mazos');
    await page.click('[data-key=gx-quita-0]'); await page.click('[data-key=gx-col-W]'); await page.click('[data-key=gx-col-G]'); await page.uncheck('#gx-todas');
  }
  { // Generar con el meta (el de juguete de servidor_dev: «Rakdos Control» es demo-mod-01; «Burn», cartas que no tienes). Sin meta (Standard): la opción
    // desactivada con «Actualiza el meta en Inventario»; con meta: arquetipos con tier/cuota/winrate, el arquetipo bloquea cartas/colores/tema,
    // propuesta con parecido, tier/poder/consistencia y «Te falta para clavarlo», y «Guardar como plan». Capturas en CAPTURAS_GENERAR_META (o shots/)
    const CAPM = process.env.CAPTURAS_GENERAR_META || SP + '/shots', U = 'http://127.0.0.1:8121/';
    await page.goto(U + '#/mtg/generar'); await page.waitForSelector('#gen-fmt'); await listo();
    await page.check('#gen-fmt input[value=std]'); await page.waitForSelector('[data-key=gx-arq]'); await listo();
    if (!(await page.locator('details.gx[open]').count())) await page.click('[data-key=gx-sum]');
    const sm = await page.locator('[data-key=gx-arq]').innerText();
    ok(await page.locator('[data-key=gx-arq]').evaluate(e => e.disabled) && /Actualiza el meta en Inventario/.test(sm) && await page.locator('[data-key=gx-arq-inv]').getAttribute('href') === '#/mtg/inventario', 'sin meta: «Basado en un arquetipo del meta» desactivado con «Actualiza el meta en Inventario»');
    ok(await page.locator('#gx-tier option[value="3"]').isDisabled() && !(await page.locator('#gx-tier option[value="4"]').isDisabled()), 'sin meta: Tier objetivo 1–3 desactivado, Tier 4 sí');
    await page.locator('[data-key=gx-arq]').scrollIntoViewIfNeeded(); await fotos('1-sin-meta', CAPM);
    await page.check('#gen-fmt input[value=mod]'); await page.waitForSelector('.gx-arqs'); await listo();
    const arqs = await page.locator('.gx-arqs .gx-arq').allInnerTexts();
    log('35 arquetipos de Modern:', arqs.map(x => x.replace(/\n/g, ' ')).join(' | '));
    ok(arqs.length === 3 && /Ninguno/.test(arqs[0]) && /Rakdos Control/.test(arqs[1]) && /Tier 1/.test(arqs[1]) && /del meta · winrate [\d,]+ %/.test(arqs[1]) && /Tienes libres \d+ de \d+ cartas/.test(arqs[1]), 'con meta: arquetipos con tier, cuota, winrate y cuántas tienes');
    await page.check('[data-key="gx-arq-Rakdos Control"]');
    ok(await page.locator('#gx-tema').isDisabled() && await page.locator('#gx-q').isDisabled() && /salen de su lista media/.test(await page.locator('.gx-nota').innerText()), 'el arquetipo bloquea cartas obligatorias, colores y tema (con aviso)');
    await page.locator('[data-key=gx-arq]').scrollIntoViewIfNeeded(); await fotos('2-arquetipos', CAPM);
    await page.click('[data-key=gen]'); await page.waitForSelector('.gcard [data-key^=gc-arq-]', { timeout: 120000 }); await listo();
    let gt = await page.locator('.gcard').first().innerText();
    log('35 propuesta del arquetipo:', gt.split('\n').slice(0, 5).join(' · '));
    ok(/Rakdos Control: tu versión/.test(gt) && /Se parece un \d+ % a su lista media/.test(gt) && /Tier [1-5]\s+estimado · poder \d+\/100 · mano de 7 jugable \d+ %/.test(gt) && !/undefined|NaN/.test(gt), 'propuesta: parecido real, tier, poder y consistencia estimados');
    await page.locator('.gcard').first().scrollIntoViewIfNeeded(); await fotos('3-resultado', CAPM);
    await page.check('#gx-sin'); await page.check('[data-key="gx-arq-Burn"]'); await page.click('[data-key=gen]');
    await page.waitForFunction(() => /Burn: tu versión/.test((document.querySelector('.gcard') || {}).innerText || ''), null, { timeout: 120000 }); await listo();
    await page.click('.gcard >> nth=0 >> [data-key^=gc-falta-]'); await listo();
    gt = await page.locator('.gcard').first().innerText();
    log('35 Burn como plan:', (gt.match(/Te falta para clavarlo[^\n]*/) || [''])[0]);
    ok(/Te falta para clavarlo: \d+ cartas · /.test(gt) && /Goblin Guide/.test(gt) && /Cartas cambiadas/.test(gt), '«Te falta para clavarlo» con cartas y precio, y las cambiadas');
    await page.locator('.gcard').first().scrollIntoViewIfNeeded(); await fotos('4-te-falta', CAPM);
    await page.click('.gcard >> nth=0 >> [data-key^=plan-]'); await page.waitForSelector('article.ficha.plan-ed'); await page.waitForSelector('#toast:not([hidden])');
    ok(/Plan «Burn» creado en Posibles mazos/.test(await page.locator('#toast').innerText()) && /Burn: tu versión/.test(await page.locator('article.ficha h1, article.ficha h2').first().innerText()), '«Guardar como plan»: plan editable en Posibles mazos');
    await listo(); await fotos('5-plan', CAPM);
    await page.goto(U + '#/mtg/generar'); await page.waitForSelector('.gx-arqs'); await listo();
    await page.check('[data-key=gx-arq-ninguno]'); await page.uncheck('#gx-sin');
  }
  if (activos.includes('riftbound')) {
    await page.goto('http://127.0.0.1:8121/#/riftbound/posibles'); await listo(); await page.click('[data-key=nuevo-mazo]'); await page.waitForSelector('dialog[open] #nv-ley');
    await page.waitForFunction(() => document.querySelector('#nv-ley').options[0].value !== '');
    await page.fill('#nv-nom', 'Jinx a mi manera'); await page.selectOption('#nv-dom', 'Chaos'); await fotos('4-nuevo-riftbound');
    await page.click('dialog [data-key=dlg-go]'); await page.waitForSelector('article.ficha.plan-ed'); await listo();
    await page.fill('#pb-q', 'Demolitionist'); await page.click('.pb-ln [data-key^=pa-] >> nth=0'); await page.waitForSelector('.zona-mazo .dvc'); await listo();
    await page.fill('#pb-q', ''); await page.selectOption('#pb-tipo', 'Battlefield'); await page.waitForSelector('.pb-ln [data-key^=pa-]'); await page.click('.pb-ln [data-key^=pa-] >> nth=0');
    await page.waitForSelector('.zona-campos .dvc'); await page.reload(); await page.waitForSelector('article.ficha.plan-ed');
    const rz = await page.locator('.zona-mazo h2').innerText() + ' · ' + await page.locator('.zona-runas h2').innerText();
    log('23 plan Riftbound:', rz, '·', await page.locator('[data-key=plan-estado]').innerText()); ok(/Mazo · 1/.test(rz) && /Runas · 12/.test(rz), 'plan de Riftbound guardado con Leyenda, Campeón y runas');
    await fotos('5-ficha-riftbound');
    { const t = await page.locator('[data-key=resumen-rb]').innerText(); ok(/Resumen del mazo/.test(t) && /Dominios/.test(t) && !/poder/i.test(t), 'Riftbound: «Resumen del mazo» sin la palabra poder');
      await page.locator('[data-key=resumen-rb]').scrollIntoViewIfNeeded(); await fotos('4-plan-riftbound', CAPW); }
    // «Tengo este mazo» en un paso: cartas a la colección + Mis mazos + construido; sin segundo «Marcar como construido»
    await page.goto('http://127.0.0.1:8121/#/riftbound/precons/jinx-prueba'); await listo(); await page.click('[data-key=rb-tengo]'); await page.waitForSelector('dialog[open] #tg-col');
    await fotos('6-tengo-riftbound');
    await page.click('dialog [data-key=dlg-go]'); await page.waitForSelector('#toast:not([hidden]) .toast-btn');
    ok(/Mazo añadido a Mis mazos/.test(await page.locator('#toast').innerText()), 'toast «Mazo añadido a Mis mazos» con «Ver mi mazo»');
    await page.waitForSelector('[data-key=rb-otra]');
    ok(await page.locator('[data-key=rb-construir], [data-key=rb-tengo]').count() === 0, 'tras «Tengo», ni «Marcar como construido» ni «Tengo» otra vez');
    await page.click('#toast .toast-btn'); await page.waitForSelector('article.ficha .badge.big.b-construido');
    ok(/#\/riftbound\/mazos\/rb-jinx-prueba/.test(page.url()), '«Ver mi mazo» lleva a la ficha, construido');
    await portada('rb-jinx-prueba', 'riftbound', '2-riftbound');
    { // Riftbound: categorías por origen (Precons, Planes...) en vez de formatos
      const CAPK = process.env.CAPTURAS_CATEGORIAS || SP + '/shots';
      for (const v of ['posibles', 'mazos']) {
        await page.goto('http://127.0.0.1:8121/#/riftbound/' + v); await page.waitForSelector('.catgrid'); await listo();
        ok(await page.locator('p.cat-todos [data-key=cat-todos]').count() === 1 && await page.locator('.catgrid [data-key=cat-todos], [data-key=cat-modern]').count() === 0 && await page.locator('.catcard img').count() === 0, 'Riftbound ' + v + ': rejilla por origen, con emblemas y «Ver todos» abajo');
        log('30 Riftbound', v, ':', (await page.locator('.catcard .cat-n').allInnerTexts()).join(' · '));
        await fotos('6-rejilla-riftbound-' + v, CAPK);
      }
    }
    await page.goto('http://127.0.0.1:8121/#/riftbound/mazos/rb-jinx-prueba'); await page.waitForSelector('[data-key=resumen-rb]'); await listo(); await fotos('5-ficha-riftbound', CAPW);
    await page.goto('http://127.0.0.1:8121/#/riftbound/generar'); await listo(); await page.check('#gen-todas'); await page.click('[data-key=gen-riftbound]');
    await page.waitForSelector('.page-gen .tags'); const gt = await page.locator('.page-gen').innerText();
    log('24 generar Riftbound (contando mazos construidos):', (gt.match(/(Mazo completo[^\n]*|Incompleto[^\n]*)/) || [''])[0]); ok(!/undefined/.test(gt), 'Generar no pinta «undefined»');
    { // Generar Riftbound: Leyenda elegida con foto (las tuyas; con «Incluir cartas que no tengo», todo el catálogo) y filtro de dominios
      const CAPG = process.env.CAPTURAS_GENERAR || SP + '/shots';
      await page.waitForSelector('[data-key=ley-ogn-001-298]');
      ok(await page.locator('[data-key=ley-ogn-005-298]').count() === 0 && await page.locator('[data-key=ley-auto][aria-pressed=true]').count() === 1, 'Riftbound: solo tus Leyendas; «Automática» elegida');
      await page.click('[data-key=ley-ogn-001-298]'); await page.click('[data-key=gen-riftbound]'); await page.waitForSelector('[data-key=gen-guardar]'); await listo();
      ok(/Leyenda: Jinx - Loose Cannon/.test(await page.locator('.page-gen').innerText()), 'Riftbound: la Leyenda elegida se respeta');
      await fotos('7-riftbound', CAPG);
      await page.click('[data-key=gen-guardar]'); await page.waitForSelector('article.ficha'); await listo();
      ok(/#\/riftbound\/posibles\/rbg-/.test(page.url()) && /Leyenda: Jinx/.test(await page.locator('article.ficha').innerText()), 'Riftbound: la propuesta se guarda en Posibles mazos y abre su ficha');
      await page.goto('http://127.0.0.1:8121/#/riftbound/generar'); await listo(); await page.check('#gen-sin'); await page.waitForSelector('[data-key=ley-ogn-005-298]'); await listo();
      await page.click('[data-key=rb-dom-Body]');
      ok(await page.locator('[data-key=ley-ogn-001-298]').count() === 0 && await page.locator('[data-key=ley-ogn-005-298]').count() === 1, 'Riftbound: filtro de dominios (Cuerpo: solo Vi)');
      await page.click('[data-key=ley-ogn-005-298]'); await page.click('[data-key=gen-riftbound]'); await page.waitForFunction(() => /Leyenda: Vi/.test(document.querySelector('.page-gen').innerText)); await listo();
      const vt = await page.locator('.page-gen').innerText();
      ok(/Leyenda: Vi - Brawler/.test(vt) && /Cartas que no tienes/.test(vt) && !/undefined/.test(vt), 'Riftbound: Leyenda del catálogo que no tienes, con lo que falta');
      log('34 generar Riftbound con Vi:', (vt.match(/(Mazo completo[^\n]*|Incompleto[^\n]*)/) || [''])[0]);
      await fotos('8-riftbound-catalogo', CAPG);
      await page.click('[data-key=rb-dom-Body]'); await page.click('[data-key=ley-auto]'); await page.uncheck('#gen-sin'); await page.uncheck('#gen-todas');
    }
    { // importar CSV de colección de Riftbound: vista previa (con una fila que no está en el catálogo) y luego importar
      const kid = await page.evaluate(() => fetch('/api/colecciones', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ nombre: 'Importada RB', juego: 'riftbound' }) }).then(r => r.json()).then(d => d.id));
      await page.goto('http://127.0.0.1:8121/#/riftbound/coleccion?k=' + kid); await page.waitForSelector('.page-col'); await listo();
      await page.click('[data-key=imp]'); await page.waitForSelector('dialog[open] #imp-txt');
      await page.fill('#imp-txt', 'Set,CollectorNumber,Quantity,FoilQuantity,Provider\nOGN,10,2,1,RiftboundSQLite\nOGN,999,1,0,RiftboundSQLite\n');
      ok(await page.locator('dialog [data-key=dlg-go]').isDisabled(), 'importar Riftbound: «Importar» espera a la vista previa');
      await page.click('[data-key=imp-ver]'); await page.waitForSelector('#imp-no li'); await fotos('7-importar-riftbound');
      const pv = await page.locator('#imp-res').innerText();
      ok(/Entran 3 copias de 4/.test(pv) && /OGN 999/.test(pv), 'importar Riftbound: vista previa con copias, total y no encontradas');
      await page.click('dialog [data-key=dlg-go]'); await page.waitForSelector('#toast:not([hidden])');
      ok(/Importadas 3 copias; 1 fila no encontrada/.test(await page.locator('#toast').innerText()), 'importar Riftbound: toast');
      log('31 importar Riftbound:', pv.split('\n')[0]);
    }
  } else log('23 plan Riftbound: Riftbound no está activo (FORTUNA_JUEGOS=mtg,riftbound)');
  { // «Reportar un fallo»: botón al pie de la barra (en móvil, dentro de «Más»), diálogo con vista previa sin datos personales, guardar y verlo en Inventario > Soporte
    const CAPR = process.env.CAPTURAS_REPORTES || SP + '/shots';
    await page.goto('http://127.0.0.1:8121/#/mtg/mazos/demo-mod-01'); await page.waitForSelector('article.ficha'); await listo();
    await page.evaluate(() => { location.hash = '#/mtg/mazos/no-existe-xyz'; }); await listo();   // un 404 de /api que el informe recoge, sin el id de la ruta
    await page.goto('http://127.0.0.1:8121/#/mtg/mazos/demo-mod-01'); await listo();
    await page.click('[data-key=reportar]'); await page.waitForSelector('dialog[open] #rep-que');
    ok(await page.evaluate(() => document.activeElement.id) === 'rep-que', 'reportar: el foco empieza en «¿Qué ha pasado?»');
    await page.click('[data-key=rep-guardar]'); await page.waitForSelector('dialog .banner.error');
    ok(await page.locator('#rep-que[aria-invalid=true]').count() === 1, 'reportar: sin texto no se guarda y marca el campo');
    await page.fill('#rep-que', 'Al pulsar Construir no pasa nada'); await page.fill('#rep-esp', 'Que se marque como construido');
    const pv = await page.locator('#rep-prev').innerText(), titulo = await page.evaluate(() => fetch('/api/mazos/demo-mod-01').then(r => r.json()).then(d => d.t));
    ok(/Pantalla: #\/mtg\/mazos$/m.test(pv) && /GET \/api\/mazos\/… → 404/.test(pv) && !/demo-mod-01|no-existe-xyz/.test(pv) && !pv.includes(titulo), 'reportar: vista previa con pantalla y errores, sin ids ni nombre del mazo');
    ok(await page.locator('[data-key=rep-correo], [data-key=rep-url]').count() === 0, 'reportar: sin FORTUNA_REPORTAR_A ni _URL, solo guardar y copiar');
    await fotos('1-dialogo', CAPR);
    await page.uncheck('#rep-diag'); ok(await page.locator('#rep-prev').isHidden(), 'reportar: sin datos técnicos la vista previa se oculta'); await page.check('#rep-diag');
    await page.click('[data-key=rep-guardar]'); await page.waitForSelector('dialog .banner.info');
    const ref = (await page.locator('dialog .banner.info').innerText()).match(/Referencia ([0-9a-f]{8})/)[1];
    await fotos('2-guardado', CAPR);
    await page.keyboard.press('Escape'); ok(await page.locator('dialog[open]').count() === 0, 'reportar: Esc cierra el diálogo');
    await page.goto('http://127.0.0.1:8121/#/mtg/inventario'); await page.waitForSelector('#rp-t'); await listo();
    const li = page.locator('[data-key=rep-' + ref + ']'); ok(/Al pulsar Construir/.test(await li.innerText()) && /Abierto/.test(await li.innerText()), 'Soporte: el informe sale en la lista');
    await li.scrollIntoViewIfNeeded(); await fotos('3-lista', CAPR);
    await page.click('[data-key=rep-res-' + ref + ']'); await page.waitForFunction(r => /Resuelto/.test(document.querySelector('[data-key=rep-' + r + ']').innerText), ref);
    await page.setViewportSize({ width: 390, height: 844 }); await page.click('[data-key=nav-mas]');
    ok(await page.locator('[data-key=reportar]').isVisible() && /Reportar un fallo/.test(await page.locator('[data-key=reportar]').innerText()), 'reportar en móvil: fila dentro de «Más»');
    await page.click('[data-key=nav-mas]'); await page.setViewportSize({ width: 1280, height: 900 });
    log('40 reportar: guardado', ref, '· marcado resuelto');
  }
  { // buscador global de cartas: «/» o el botón de la barra; nombres en otros idiomas (AtomicCards de juguete, sin red); una carta enseña todas sus impresiones; ↓, Enter y Tab abren la vista ampliada
    const CAPB = process.env.CAPTURAS_BUSCADOR || SP + '/shots', U = 'http://127.0.0.1:8121/';
    const espera = (re) => page.waitForFunction(r => new RegExp(r).test(document.querySelector('#bq-nota').innerText) && !/Buscando/.test(document.querySelector('#bq-nota').innerText), re.source);
    await page.goto(U + '#/mtg/coleccion'); await listo();
    await page.keyboard.press('/'); await page.waitForSelector('dialog[open] #bq');
    ok(await page.evaluate(() => document.activeElement.id) === 'bq', 'buscador: «/» lo abre con el foco en el campo');
    await page.fill('#bq', 'cola de fenix'); await espera(/Ninguna carta/);
    ok(await page.locator('[data-key=bq-descargar]').count() === 1 && /solo se busca en inglés/.test(await page.locator('#bq-idi').innerText()) && /bloquea mtgjson\.com[\s\S]*cópialo a la carpeta de datos/.test(await page.locator('#bq-idi').innerText()), 'buscador: sin nombres traducidos lo dice y ofrece descargarlos');
    await page.click('[data-key=bq-descargar]'); await espera(/1 carta\./);
    const primera = () => page.evaluate(() => (document.querySelector('#bq-res .bq-it') || {}).textContent || '');   // con 1 carta la lista se oculta: textContent
    ok(/Phoenix Down/.test(await primera()) && /Cola de fénix · Español/.test(await primera()) && /×\d/.test(await primera()), 'buscador: «cola de fenix» (sin tilde) encuentra Phoenix Down, con sus copias');
    ok(/además en alemán, español, francés, japonés/.test(await page.locator('#bq-idi').innerText()), 'buscador: dice en qué idiomas busca');
    for (const [q, re] of [['RIESENWUCHS', /Giant Growth[\s\S]*Alemán/], ['巨大化', /Giant Growth[\s\S]*Japonés/], ['giant-growth', /Giant Growth/], ['Rayo', /Lightning Bolt[\s\S]*Español/]]) {
      await page.fill('#bq', q);   // la nota anterior ya dice «carta»: se espera a que el primer resultado cambie
      ok(await page.waitForFunction(r => { const b = document.querySelector('#bq-res .bq-it'); return b && new RegExp(r).test(b.textContent); }, re.source, { timeout: 5000 }).then(() => true, () => false), 'buscador: ' + q);
    }
    // Pedro: «Crecimiento Gigante» debe dar TODAS las ediciones, no solo la que tiene (Scryfall de juguete: 4 impresiones)
    await page.fill('#bq', 'Crecimiento Gigante'); await page.waitForSelector('.bq-imps .bq-imp >> nth=3');
    const imps = await page.locator('.bq-imps .bq-imp').evaluateAll(bs => bs.map(b => b.getAttribute('aria-label')));
    ok(imps.length === 4 && imps.filter(t => /tienes 1/.test(t)).length === 1 && /BRO 183/.test(imps.find(t => /tienes 1/.test(t))) && imps.every(t => /Común/.test(t)) && imps.filter(t => /€/.test(t)).length >= 3,
      'buscador: una sola carta enseña todas sus impresiones (rareza, precio y ×N en la que tienes): ' + imps.join(' | '));
    ok(await page.evaluate(() => document.activeElement.id) === 'bq' && /4 impresiones · tienes ×1/.test(await page.locator('.bq-carta').innerText()), 'buscador: el foco sigue en el campo y dice cuántas hay y cuántas tienes');
    await fotos('1-impresiones', CAPB);
    await page.fill('#bq', 'phoenix'); await page.waitForFunction(() => /Phoenix Down/.test((document.querySelector('#bq-res .bq-it') || {}).textContent || ''));
    await fotos('1-resultados', CAPB);
    await page.focus('#bq'); await page.keyboard.press('ArrowDown');
    ok(await page.evaluate(() => document.activeElement.dataset.key) === 'bq-0', 'buscador: ↓ pasa al primer resultado');
    await page.keyboard.press('Enter'); await page.waitForSelector('.bq-imps .bq-imp');
    ok(await page.locator('#bq-res').isHidden() && await page.evaluate(() => document.activeElement.dataset.key) === 'bq-volver', 'buscador: Enter enseña sus impresiones, con «Todas las cartas» para volver');
    await page.keyboard.press('Tab'); await page.keyboard.press('Enter'); await page.waitForSelector('dialog[open] .zoom');
    ok(/Phoenix Down/.test(await page.locator('#dlg-t').innerText()), 'buscador: elegir abre la vista ampliada');
    await fotos('2-ampliada', CAPB);
    await page.keyboard.press('Escape'); await page.waitForTimeout(200);
    ok(await page.locator('dialog[open]').count() === 0 && await page.evaluate(() => document.activeElement.dataset.key) === 'buscar', 'buscador: Esc cierra y el foco vuelve al botón de la barra');
    await page.click('[data-key=buscar]'); await page.fill('#bq', 'blitzschlag'); await page.waitForSelector('.bq-imps [data-key=bq-imp-0]'); await page.evaluate(() => { document.getElementById('toast').hidden = true; });   // el «Sin conexión» de Phoenix Down (e2e sin red), no de esta
    await page.click('[data-key=bq-imp-0]'); await page.waitForSelector('dialog[open] .zoom');
    ok(await page.locator('#toast').isHidden(), 'buscador: Lightning Bolt llega de Scryfall (falso): sin aviso de «sin conexión»');
    const zt = await page.locator('dialog .zoom').innerText();
    ok(/Lightning Bolt/.test(await page.locator('#dlg-t').innerText()) && /Normal: 1,20\s€/.test(zt) && /Instant/.test(zt) && /No tienes ningún lote/.test(zt) && await page.locator('[data-key=wmas-z]').count() === 1,
      'buscador: una carta que no tienes abre la misma vista ampliada, con su precio y «Deseadas»');
    await fotos('3-no-la-tienes', CAPB); await page.keyboard.press('Escape');
    await page.setViewportSize({ width: 390, height: 844 }); await listo();
    const bb = await page.locator('[data-key=buscar]').boundingBox();
    ok(bb && bb.width >= 44 && bb.height >= 44 && bb.y < 80, 'buscador en móvil: botón de 44 px en la barra superior');
    await page.setViewportSize({ width: 1280, height: 900 });
    for (const j of activos.filter(x => x !== 'mtg')) {   // el mismo buscador en los otros juegos activos, con lo que cada uno tiene
      await page.goto(U + '#/' + j + '/coleccion'); await listo(); await page.click('[data-key=buscar]'); await page.waitForSelector('dialog[open] #bq');
      ok(await page.locator('#bq').inputValue() === '', 'buscador: la búsqueda de otro juego no se arrastra');
      if (j === 'pokemon') { await page.fill('#bq', 'glurak'); await espera(/carta/).catch(() => {}); if (await page.locator('[data-key=bq-descargar]').count()) { await page.click('[data-key=bq-descargar]'); await espera(/1 carta\./); } ok(/Charizard[\s\S]*Alemán/.test(await primera()), 'buscador Pokémon: «glurak» (alemán) encuentra Charizard'); }
      else { await page.fill('#bq', (await page.evaluate(() => fetch('/api/constructor/cartas?juego=riftbound&limite=1').then(r => r.json()))).cartas[0].nombre.slice(0, 4).toUpperCase()); await espera(/carta/);
        ok(/solo traen nombres en inglés/.test(await page.locator('#bq-idi').innerText()) && await page.locator('[data-key=bq-descargar]').count() === 0, 'buscador Riftbound: dice que solo hay inglés, sin descarga'); }
      await fotos('4-' + j, CAPB); await page.keyboard.press('Escape');
    }
    log('41 buscador: idiomas', (await page.evaluate(() => fetch('/api/buscador/nombres?juego=mtg').then(r => r.json()))).idiomas.join(','), '· juegos', activos.join(','));
  }
  // impresión: sin navegación ni botones
  await page.goto('http://127.0.0.1:8121/#/coleccion'); await page.waitForSelector('.page-col'); await page.emulateMedia({ media: 'print' });
  log('14 impresión: botones visibles', await page.locator('button:visible').count(), '· cabecera visible', await page.locator('header.top').isVisible());
  await page.screenshot({ path: SP + '/shots/14-imprimir.png' }); await page.emulateMedia({ media: 'screen' });
  log('errores de consola:', errs.length, errs.slice(0, 8));
  await browser.close();
})().catch(e => { console.error('FALLO', e); process.exit(1); });
