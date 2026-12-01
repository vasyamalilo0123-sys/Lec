// Рендер екранів Doctrina у PNG 1170×2532 (CSS 390×844, масштаб 3).
// Запуск: node render.js            — усі екрани
//         node render.js 05         — лише ті, чиє ім'я містить «05»
const { chromium } = require('playwright');
const path = require('path');
const fs = require('fs');

const OUT = path.join(__dirname, 'png');
const URL = 'file://' + path.join(__dirname, 'screens.html');

const SHOTS = [
  ['01-splash',            { screen: 'splash' }],
  ['02-home',              { screen: 'home' }],
  ['03-question',          { screen: 'question', sel: 0, rev: 0 }],
  ['04-question-selected', { screen: 'question', sel: 1, rev: 0 }],
  ['05-question-correct',  { screen: 'question', sel: 1, rev: 1 }],
  ['06-result',            { screen: 'result' }],
  ['07-streak',            { screen: 'streak' }],
];

(async () => {
  fs.mkdirSync(OUT, { recursive: true });
  const only = process.argv[2];
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 3 });
  await page.goto(URL);
  await page.waitForSelector('body[data-ready="1"]');
  for (const [name, scene] of SHOTS) {
    if (only && !name.includes(only)) continue;
    await page.evaluate(s => window.setScene(s), scene);
    await page.screenshot({ path: path.join(OUT, name + '.png') });
    console.log(name);
  }
  await browser.close();
})();
