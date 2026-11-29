// Capturas del README con los datos de ejemplo (colección sintética de datos/muestra-csv y mazos de demostración). No forma parte de pytest.
// Uso: python tests/e2e/servidor_dev.py /tmp/devdb &  y luego  NODE_PATH=$(npm root -g) node tests/e2e/capturas.js docs/capturas
const { chromium } = require('playwright');
const OUT = process.argv[2] || 'docs/capturas', URL = 'http://127.0.0.1:8121/';
(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROME || '/usr/bin/google-chrome', args: ['--no-sandbox'] });
  const page = await (await browser.newContext({ viewport: { width: 1280, height: 860 }, colorScheme: 'light' })).newPage();
  const listo = async () => { await page.waitForSelector('main[aria-busy=false]'); await page.waitForTimeout(400); };
  const foto = (n) => page.screenshot({ path: `${OUT}/${n}.png` });
  await page.goto(URL); await page.waitForSelector('main h1'); await listo(); await foto('1-primer-arranque');
  await page.click('a[href="#/mtg/inventario"]'); await page.waitForSelector('#sp-t'); await page.click('[data-key=sync]');
  await page.waitForFunction(() => +document.querySelector('.stat dd')?.innerText.trim() > 0, null, { timeout: 20000 }); await listo(); await foto('2-inventario');
  await page.click('a[href="#/mtg/posibles"]'); await page.waitForSelector('.catgrid .catcard'); await listo(); await foto('3-posibles');
  await page.click('[data-key=cat-commander]'); await page.waitForSelector('.list .item'); await page.click('.list .item a.pick >> nth=0');
  await page.waitForSelector('article.ficha'); await listo(); await foto('4-ficha');
  await page.goto(URL + '#/coleccion'); await page.reload(); await page.waitForSelector('.page-col'); await listo(); await foto('5-coleccion');
  await browser.close();
})().catch(e => { console.error(e); process.exit(1); });
