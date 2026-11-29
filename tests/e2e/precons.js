// Recorrido de Precons con Chrome sin cabeza contra servidor_precons.py (puerto 8122). No forma parte de pytest.
// Uso: NODE_PATH=$(npm root -g) node tests/e2e/precons.js /ruta/capturas
const { chromium } = require('playwright');
const SP = process.argv[2] || '/tmp';
(async () => {
  const browser = await chromium.launch({ executablePath: '/usr/bin/google-chrome', args: ['--no-sandbox'] });
  const page = await (await browser.newContext({ viewport: { width: 1280, height: 900 } })).newPage();
  const errs = []; page.on('console', m => { if (['error', 'warning'].includes(m.type())) errs.push(m.type() + ': ' + m.text()); }); page.on('pageerror', e => errs.push('pageerror: ' + e.message));
  const ok = (c, m) => { console.log((c ? 'OK   ' : 'FALLA'), m); if (!c) process.exitCode = 1; };
  await page.goto('http://127.0.0.1:8122/#/precons'); await page.waitForSelector('main h1');
  ok(/Todavía no hay lista/.test(await page.locator('main').innerText()), 'estado vacío antes de descargar');
  await page.click('[data-key=lista]'); await page.waitForSelector('#prq');
  ok(/^7 mazos/.test(await page.locator('#precount').innerText()), 'lista descargada: 8 en caché, 7 jugables (Jumpstart oculto)');
  await page.fill('#prq', 'buckle'); await page.click('[data-key=prgo]'); await page.waitForFunction(() => /^1 mazo\b/.test(document.querySelector('#precount').innerText));
  ok((await page.locator('.gcard').count()) === 1, 'búsqueda por nombre');
  await page.fill('#prq', 'kotori'); await page.click('[data-key=prgo]'); await page.waitForFunction(() => /^0 mazos/.test(document.querySelector('#precount').innerText));
  ok(/Sin resultados/.test(await page.locator('main').innerText()), 'comandante sin indexar: avisa');
  await page.click('[data-key=ix-com]'); await page.waitForTimeout(500);
  await page.waitForFunction(() => /Indexados: 3/.test(document.body.innerText), null, { timeout: 15000 }).catch(() => {});
  await page.reload(); await page.waitForSelector('#prq'); await page.fill('#prq', 'kotori'); await page.click('[data-key=prgo]'); await page.waitForSelector('.gcard');
  ok(/Buckle Up/.test(await page.locator('.gcard').innerText()), 'tras indexar, Kotori encuentra Buckle Up');
  await page.screenshot({ path: SP + '/precons-lista.png' });
  await page.click('.gcard h3 a'); await page.waitForSelector('#cr-t');
  ok(/Legal en: .*Commander/.test(await page.locator('main').innerText()), 'ficha con legalidad');
  ok(await page.locator('.dvgrid .dvc').count() > 10, 'ficha en rejilla de cartas agrupada por zona (G3; los datos falsos no traen coste: sin curva)');
  await page.screenshot({ path: SP + '/precons-ficha.png' });
  await page.click('[data-key=dv-lista]'); await page.waitForSelector('.plist .pl');
  ok(await page.locator('.dvgrid').count() === 0, 'alternancia a Lista');
  // escritura: vista previa -> confirmar
  await page.click('[data-key=cr-gathers]'); await page.waitForSelector('dialog[open] table');
  ok((await page.locator('dialog[open] tbody tr').count()) > 50, 'diálogo con la tabla de filas exactas');
  await page.screenshot({ path: SP + '/precons-dialogo.png' });
  await page.click('dialog[open] [data-key=dlg-go]'); await page.waitForSelector('main .ficha', { timeout: 15000 });
  ok(/Precon de mtgjson/.test(await page.locator('main').innerText()), 'mazo creado y navegado a su ficha');
  { // renombrar el precon (conserva su nombre de origen); su copia dice «Copia de precon» (no «Plan de mazo») y avisa de que comparte cartas
    const CAP = process.env.CAPTURAS_PODER || SP;
    const fotos = async (n) => { for (const [w, hh] of [[1280, 900], [390, 844]]) for (const cs of ['light', 'dark']) {
      await page.setViewportSize({ width: w, height: hh }); await page.emulateMedia({ colorScheme: cs }); await page.waitForTimeout(250);
      await page.screenshot({ path: `${CAP}/${n}-${w}-${cs === 'light' ? 'claro' : 'oscuro'}.png`, fullPage: true });
      ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1), n + ': sin scroll horizontal a ' + w);
    } await page.setViewportSize({ width: 1280, height: 900 }); await page.emulateMedia({ colorScheme: 'light' }); };
    const fid = decodeURIComponent(await page.evaluate(() => location.hash.split('/').pop())), t0 = await page.locator('article.ficha h1').innerText();
    await page.click('[data-key=rename]'); await page.fill('#rn-nom', 'Kotori'); await page.click('dialog[open] [data-key=dlg-go]');
    await page.waitForFunction(() => document.querySelector('article.ficha h1').innerText === 'Kotori');
    ok((await page.locator('article.ficha .theme').innerText()).includes('Precon: ' + t0), 'precon renombrado: «Precon: ' + t0 + '» de subtítulo');
    await page.waitForSelector('[data-key=poder]'); await fotos('5-precon-renombrado');
    await page.click('[data-key=dup]'); await page.waitForSelector('article.ficha.plan-ed');
    const th = await page.locator('article.ficha .theme').innerText();
    ok(/Copia de precon/.test(th) && !/Plan de mazo/.test(th), 'copia de un precon: «Copia de precon», no «Plan de mazo»');
    ok(/Estas cartas ya las usa el mazo «Kotori»/.test(await page.locator('[data-key=copia-aviso]').innerText()), 'copia de un precon construido: avisa de que comparte cartas');
    await fotos('6-copia-precon');
    await page.goto('http://127.0.0.1:8122/#/mtg/posibles/todos'); await page.waitForSelector('.list .item');
    ok(/Copia de precon/.test(await page.locator('.list .item', { hasText: 'Kotori (copia)' }).innerText()), 'lista: la copia dice «Copia de precon»');
    await page.locator('.list .item', { hasText: 'Kotori (copia)' }).locator('a.pick').click(); await page.waitForSelector('article.ficha.plan-ed');
    await page.click('[data-key=del]'); await page.waitForSelector('dialog[open] [data-key=dlg-go]'); await page.click('dialog[open] [data-key=dlg-go]'); await page.waitForSelector('.listmeta');
    await page.goto('http://127.0.0.1:8122/#/mtg/mazos/' + encodeURIComponent(fid)); await page.waitForSelector('article.ficha [data-key=build]');
  }
  // borrar el mazo (se creó construido: primero se desmarca, si no «Eliminar» está desactivado)
  await page.click('[data-key=build]'); await page.waitForSelector('[data-key=del]:not([aria-disabled])');
  await page.click('[data-key=del]'); await page.waitForSelector('dialog[open] [data-key=dlg-go]'); await page.click('dialog[open] [data-key=dlg-go]'); await page.waitForSelector('.listmeta');
  // historial y deshacer
  await page.goto('http://127.0.0.1:8122/#/precons'); await page.waitForSelector('#ops-t');
  ok(/Hecha/.test(await page.locator('.oplist').innerText()), 'historial con la operación hecha');
  await page.click('.oplist .btn'); await page.waitForSelector('dialog[open]'); await page.click('dialog[open] .btn.warn'); await page.waitForTimeout(800); await page.reload(); await page.waitForSelector('#ops-t');
  ok(/Deshecha/.test(await page.locator('.oplist').innerText()), 'operación deshecha');
  await page.screenshot({ path: SP + '/precons-historial.png' });
  await page.setViewportSize({ width: 390, height: 800 }); await page.reload(); await page.waitForSelector('#ops-t');
  ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1), 'sin scroll horizontal a 390 px');
  console.log('errores de consola:', errs.length ? errs : 'ninguno'); await browser.close();
})().catch(e => { console.error('EXCEPCIÓN', e.message); process.exit(2); });
