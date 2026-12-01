// Логотипи SVG → PNG з прозорим тлом (для 3D-сцени й титрів).
const { chromium } = require('playwright'); const path = require('path'); const fs = require('fs');
(async () => {
  const b = await chromium.launch(); const p = await b.newPage({ deviceScaleFactor: 1 });
  for (const n of ['logo-mark', 'logo', 'logo-stacked']) {
    const svg = fs.readFileSync(path.join(__dirname, n + '.svg'), 'utf8');
    await p.setContent(`<body style="margin:0;background:transparent">${svg}</body>`);
    const el = await p.$('svg');
    await el.screenshot({ path: path.join(__dirname, 'png', n + '.png'), omitBackground: true });
    console.log(n);
  }
  await b.close();
})();
