/* Visit-counter gate. Usage: node tests/count_check.cjs
   Serves docs/ to a real browser as if it were the live site (same host and path)
   and catches every request that tries to leave it. Nothing reaches the real counter.

   Counting off: no page may contact any outside host.
   Counting on:  one count per page load, one per view opened, one per named link;
                 only the page name and the referring host are sent;
                 nothing for a browser that sends Global Privacy Control or Do Not Track;
                 nothing for an automated browser; no cookies. */
const fs = require('node:fs');
const path = require('node:path');
let chromium;
try { ({ chromium } = require('playwright')); }
catch (_) { ({ chromium } = require('/opt/homebrew/lib/node_modules/@playwright/cli/node_modules/playwright')); }

const DOCS = path.resolve(__dirname, '..', 'docs');
const LIVE = 'https://gustoking.github.io/sclero37/';
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png',
  '.svg': 'image/svg+xml', '.pdf': 'application/pdf', '.webmanifest': 'application/manifest+json' };
const index = fs.readFileSync(path.join(DOCS, 'index.html'), 'utf8');
const ep = (index.match(/var EP='(https:\/\/[a-z0-9-]+\.goatcounter\.com)\/count'/) || [])[1] || '';
const pages = [];
(function walk(dir) { for (const e of fs.readdirSync(dir, { withFileTypes: true })) { const f = path.join(dir, e.name);
  if (e.isDirectory()) walk(f); else if (e.name.endsWith('.html')) pages.push(path.relative(DOCS, f).split(path.sep).join('/')); } })(DOCS);

const problems = [];
const expect = (ok, msg) => { if (!ok) problems.push(msg); };

async function visitor(browser, { init, referer } = {}) {
  const ctx = await browser.newContext({ serviceWorkers: 'block' });
  if (init) await ctx.addInitScript(init);
  const hits = [], strays = [];
  await ctx.route('**/*', route => {
    const u = route.request().url();
    if (u.startsWith(LIVE)) {
      let f = path.join(DOCS, decodeURIComponent(new URL(u).pathname.slice('/sclero37/'.length)));
      if (fs.existsSync(f) && fs.statSync(f).isDirectory()) f = path.join(f, 'index.html');
      if (!fs.existsSync(f)) return route.fulfill({ status: 404, body: '' });
      return route.fulfill({ status: 200, contentType: MIME[path.extname(f)] || 'application/octet-stream', body: fs.readFileSync(f) });
    }
    if (/^https:\/\/[a-z0-9-]+\.goatcounter\.com\//.test(u)) { hits.push(new URL(u)); return route.fulfill({ status: 200, body: '' }); }
    if (/^https?:/.test(u)) strays.push(u);
    return route.abort();
  });
  const open = async rel => { const page = await ctx.newPage();
    await page.goto(LIVE + (rel === 'index.html' ? '' : rel), { waitUntil: 'load', referer }); await page.waitForTimeout(350); return page; };
  return { ctx, hits, strays, open };
}

(async () => {
  // A browser that does not announce itself as automated stands in for a person.
  const human = await chromium.launch({ channel: 'chrome', headless: true, args: ['--disable-blink-features=AutomationControlled'] });
  const robot = await chromium.launch({ channel: 'chrome', headless: true });
  try {
    // 1. An ordinary visitor, arriving from a webmail link with private details in its address.
    const v = await visitor(human, { referer: 'https://mail.example.org/inbox?message=PRIVATE-ID' });
    for (const rel of pages) {
      const before = v.hits.length;
      const page = await v.open(rel);
      if (rel === 'index.html') expect(await page.evaluate(() => navigator.webdriver) !== true, 'test browser still announces itself as automated, so a person cannot be simulated');
      const got = v.hits.slice(before);
      const want = '/sclero37/' + (rel === 'index.html' ? '' : rel);
      if (!ep) { expect(got.length === 0, `${rel}: counting is off but ${got.length} count(s) were sent`); }
      else {
        expect(got.length === 1, `${rel}: expected one count on load, got ${got.length}`);
        if (got[0]) {
          expect(got[0].origin === ep, `${rel}: count went to ${got[0].origin}, not ${ep}`);
          expect(got[0].searchParams.get('p') === want, `${rel}: counted as "${got[0].searchParams.get('p')}", expected "${want}"`);
          const keys = [...got[0].searchParams.keys()].sort().join(',');
          expect(['p,r,rnd', 'p,rnd'].includes(keys), `${rel}: sent fields "${keys}", only p, r and rnd are allowed`);
          expect(got[0].searchParams.get('r') === 'mail.example.org' || !got[0].searchParams.has('r'), `${rel}: referrer sent as "${got[0].searchParams.get('r')}", only the host name is allowed`);
          expect(!got[0].href.includes('PRIVATE-ID') && !got[0].href.includes('inbox'), `${rel}: the referring address leaked into the count`);
        }
      }
      if (rel === 'index.html') {
        const n0 = v.hits.length;
        await page.click('#tab-checks'); await page.waitForTimeout(250);
        await page.evaluate(() => { document.addEventListener('click', e => e.preventDefault(), true);
          document.querySelector('[data-count="three questions"]').click(); });
        await page.waitForTimeout(250);
        const extra = v.hits.slice(n0).map(h => [h.searchParams.get('p'), h.searchParams.get('e')]);
        if (!ep) expect(extra.length === 0, `counting is off but opening a view or a link sent ${extra.length} count(s)`);
        else expect(JSON.stringify(extra) === JSON.stringify([['/sclero37/view/checks', null], ['click: three questions', 'true']]),
          `view and link counts were ${JSON.stringify(extra)}`);
        if (ep) expect(await page.locator('#count-notice').count() === 1 && /no cookies/i.test(await page.locator('#count-notice').innerText()),
          'the Checks view does not show the plain-English counting notice');
      }
      await page.close();
    }
    expect((await v.ctx.cookies()).length === 0, `the site set ${(await v.ctx.cookies()).length} cookie(s)`);
    expect(v.strays.length === 0, `pages tried to reach other outside hosts: ${[...new Set(v.strays.map(s => new URL(s).host))].join(', ')}`);
    await v.ctx.close();

    // 2. Visitors who asked not to be tracked, and an automated browser: nothing may be sent.
    const quiet = [
      ['Global Privacy Control', human, () => Object.defineProperty(Navigator.prototype, 'globalPrivacyControl', { get: () => true })],
      ['Do Not Track', human, () => Object.defineProperty(Navigator.prototype, 'doNotTrack', { get: () => '1' })],
      ['an automated browser', robot, undefined],
    ];
    for (const [who, browser, init] of quiet) {
      const q = await visitor(browser, { init });
      for (const rel of pages) { const page = await q.open(rel);
        if (rel === 'index.html') { await page.click('#tab-checks'); await page.waitForTimeout(200); }
        await page.close(); }
      expect(q.hits.length === 0, `${who}: ${q.hits.length} count(s) were sent, expected none`);
      await q.ctx.close();
    }
  } finally { await human.close(); await robot.close(); }

  if (problems.length) { for (const p of problems) console.log('FAIL  ' + p); console.log(`VISIT COUNTER CHECK FAILED: ${problems.length}`); process.exit(1); }
  console.log(ep
    ? `visit counter check passed: ${pages.length} pages each send one count (page name and referring host only) to ${ep}; views and named links counted; nothing sent for Global Privacy Control, Do Not Track or automated browsers; no cookies; no other outside host contacted`
    : `visit counter check passed: counting is off and none of the ${pages.length} pages contacts any outside host`);
})().catch(e => { console.error(e); process.exit(1); });
