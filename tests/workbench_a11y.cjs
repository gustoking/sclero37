/* Accessibility + responsive gate for Workbench.html.
   Usage: node tests/workbench_a11y.cjs [baseUrl]
   With no URL it opens the local file directly.
   Fails loudly: any assertion error exits non-zero. */
const assert = require('node:assert');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
let chromium;
try { ({ chromium } = require('playwright')); }
catch (_) { ({ chromium } = require('/opt/homebrew/lib/node_modules/@playwright/cli/node_modules/playwright')); }

const TARGET = process.argv[2] || pathToFileURL(path.resolve('Workbench.html')).href;
const MIN_FONT_PX = 12.5;   // nothing smaller than this anywhere
const WIDTHS = [320, 390, 768, 1024, 1440];

const lum = c => { const s = c.map(v => { v /= 255; return v <= .03928 ? v / 12.92 : Math.pow((v + .055) / 1.055, 2.4); });
  return .2126 * s[0] + .7152 * s[1] + .0722 * s[2]; };
const rgb = s => s.match(/\d+/g).slice(0, 3).map(Number);
const ratio = (a, b) => { const x = lum(rgb(a)), y = lum(rgb(b));
  return (Math.max(x, y) + .05) / (Math.min(x, y) + .05); };

(async () => {
  const browser = await chromium.launch({ channel: 'chrome', headless: true,
    args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
  const problems = [];
  try {
    // 1. No horizontal overflow in any view, at any width, at normal and 150% text.
    for (const width of WIDTHS) {
      const page = await browser.newPage({ viewport: { width, height: 900 } });
      page.on('pageerror', e => problems.push(`JS error @${width}: ${e.message}`));
      await page.goto(TARGET);
      const views = await page.$$eval('.view-btn', a => a.map(x => x.dataset.view));
      assert.ok(views.length >= 10, 'expected the full set of view tabs');
      for (const scale of ['1', '1.5']) {
        await page.evaluate(v => document.documentElement.style.setProperty('--tscale', v), scale);
        for (const v of views) {
          await page.click(`.view-btn[data-view="${v}"]`);
          await page.waitForTimeout(90);
          const over = await page.evaluate(() => {
            const out = [];
            document.querySelectorAll('.panel.active *, .app > *').forEach(e => {
              if (!e.offsetParent) return;
              const r = e.getBoundingClientRect();
              // scroll containers are allowed to be wider than the screen
              if ((r.right > innerWidth + 1 || r.left < -1) &&
                  !e.closest('.table-wrap,.svg-box,#webgl-3d-stage')) {
                out.push(e.id || String(e.className).slice(0, 30));
              }
            });
            return [...new Set(out)].slice(0, 3);
          });
          if (over.length) problems.push(`overflow ${width}px @${scale} in "${v}": ${over.join(', ')}`);
        }
      }
      await page.close();
    }

    const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
    await page.goto(TARGET);

    // 2. Readable text everywhere.
    const tiny = await page.evaluate(min => {
      const out = [];
      document.querySelectorAll('body *').forEach(e => {
        if (!e.offsetParent || e.children.length || !e.textContent.trim()) return;
        const px = parseFloat(getComputedStyle(e).fontSize);
        if (px < min) out.push(`${e.tagName}.${String(e.className).slice(0, 20)}=${px}px`);
      });
      return [...new Set(out)].slice(0, 6);
    }, MIN_FONT_PX);
    if (tiny.length) problems.push(`text under ${MIN_FONT_PX}px: ${tiny.join(', ')}`);

    const bodyPx = await page.evaluate(() => parseFloat(getComputedStyle(document.body).fontSize));
    if (bodyPx < 16) problems.push(`body text ${bodyPx}px is below the 16px minimum`);

    // 3. Tabs follow the WAI-ARIA pattern and announce themselves.
    const tabs = await page.evaluate(() => ({
      tabs: document.querySelectorAll('[role=tab]').length,
      wired: document.querySelectorAll('[role=tab][aria-controls]').length,
      panels: document.querySelectorAll('[role=tabpanel]').length,
      live: !!document.querySelector('[aria-live]'),
      skip: !!document.querySelector('.skip-link'),
      main: !!document.getElementById('main-content'),
    }));
    if (tabs.wired !== tabs.tabs) problems.push(`${tabs.tabs - tabs.wired} tabs missing aria-controls`);
    if (tabs.panels !== tabs.tabs) problems.push(`${tabs.tabs} tabs but ${tabs.panels} tabpanels`);
    if (!tabs.live) problems.push('no aria-live region to announce view changes');
    if (!tabs.skip) problems.push('no skip link');
    if (!tabs.main) problems.push('no #main-content landmark');

    // Arrow keys must move the selection.
    await page.click('.view-btn');
    const before = await page.evaluate(() => document.querySelector('[role=tab][aria-selected=true]').dataset.view);
    await page.keyboard.press('ArrowRight');
    const after = await page.evaluate(() => document.querySelector('[role=tab][aria-selected=true]').dataset.view);
    if (before === after) problems.push('ArrowRight does not move between tabs');

    // 4. Contrast of real rendered text, in every theme (WCAG AA = 4.5:1).
    for (const theme of ['light', 'dark', 'contrast']) {
      await page.click(`[data-theme-set="${theme}"]`);
      await page.waitForTimeout(200);
      const samples = await page.evaluate(() => {
        const g = e => getComputedStyle(e);
        return [...document.querySelectorAll('.panel.active p,.card .sub,.kpi span,footer,.subtitle,.fp-note')]
          .filter(e => e.offsetParent).slice(0, 8)
          .map(e => ({ fg: g(e).color, bg: g(e.closest('.card,.kpi,body') || document.body).backgroundColor,
                       t: e.textContent.trim().slice(0, 20) }));
      });
      assert.ok(samples.length, `no text sampled in ${theme}`);
      for (const s of samples) {
        const r = ratio(s.fg, s.bg);
        if (r < 4.5) problems.push(`${theme}: contrast ${r.toFixed(2)}:1 on "${s.t}"`);
      }
    }
    await page.click('[data-theme-set="light"]');

    // 5. Reader preferences persist.
    await page.click('[data-tsize="1.5"]');
    await page.reload();
    await page.waitForTimeout(400);
    const kept = await page.evaluate(() =>
      getComputedStyle(document.documentElement).getPropertyValue('--tscale').trim());
    if (kept !== '1.5') problems.push(`text size not remembered after reload (got "${kept}")`);
    await page.click('[data-tsize="1"]');

    // 6. Print shows exactly one view, hides the chrome, and stamps provenance.
    await page.emulateMedia({ media: 'print' });
    await page.waitForTimeout(150);
    const pr = await page.evaluate(() => ({
      visible: [...document.querySelectorAll('.panel')].filter(e => getComputedStyle(e).display !== 'none').length,
      nav: getComputedStyle(document.querySelector('.nav-views')).display,
      bar: getComputedStyle(document.querySelector('.a11y-bar')).display,
      stamp: getComputedStyle(document.getElementById('print-stamp')).display,
    }));
    if (pr.visible !== 1) problems.push(`print shows ${pr.visible} panels, expected 1`);
    if (pr.nav !== 'none' || pr.bar !== 'none') problems.push('print does not hide the navigation chrome');
    if (pr.stamp === 'none') problems.push('print is missing the provenance stamp');
    await page.emulateMedia({ media: 'screen' });

    // 7. Modern web protocol / hardening checks.
    const cspViolations = [];
    page.on('console', m => { if (/Content Security Policy|Refused to/i.test(m.text()))
      cspViolations.push(m.text().slice(0, 140)); });
    await page.reload();
    await page.waitForTimeout(600);

    const head = await page.evaluate(() => {
      const meta = n => (document.querySelector(`meta[name="${n}"]`) || {}).content || '';
      const prop = n => (document.querySelector(`meta[property="${n}"]`) || {}).content || '';
      const csp = (document.querySelector('meta[http-equiv="Content-Security-Policy"]') || {}).content || '';
      let ld = null;
      try { ld = JSON.parse(document.querySelector('script[type="application/ld+json"]').textContent); }
      catch (_) {}
      return {
        csp,
        description: meta('description'),
        colorScheme: meta('color-scheme'),
        themeColors: document.querySelectorAll('meta[name="theme-color"]').length,
        canonical: (document.querySelector('link[rel=canonical]') || {}).href || '',
        manifest: (document.querySelector('link[rel=manifest]') || {}).href || '',
        og: prop('og:title'),
        ldType: ld && ld['@type'],
        // the 3D engine must NOT be in the initial HTML: it is 656KB, loaded on demand
        eagerMol: !!document.querySelector('head > script[src*="3Dmol"]'),
      };
    });
    if (!head.csp.includes("script-src 'self' 'sha256-")) problems.push('CSP is not hash-locked for script');
    if (head.csp.includes("script-src") && head.csp.includes("'unsafe-eval'")) problems.push("CSP allows 'unsafe-eval'");
    for (const d of ["base-uri 'none'", "object-src 'none'", "worker-src 'self' blob:"]) {
      if (!head.csp.includes(d)) problems.push(`CSP missing: ${d}`);
    }
    if (head.description.length < 60) problems.push('meta description missing or too short');
    if (!head.canonical) problems.push('no canonical URL');
    if (!head.manifest) problems.push('no web app manifest');
    if (!head.og) problems.push('no Open Graph title');
    if (head.colorScheme !== 'light dark') problems.push('meta color-scheme not set to "light dark"');
    if (head.themeColors < 2) problems.push('theme-color not set for both light and dark');
    if (head.ldType !== 'Dataset') problems.push('no schema.org Dataset structured data');
    if (head.eagerMol) problems.push('3Dmol.js is render-blocking in <head>; it should load on demand');

    // Discovery and PWA files must actually be served.
    for (const f of ['robots.txt', 'sitemap.xml', 'manifest.webmanifest',
                     'assets/icon-192.png', 'assets/icon-512.png', 'sw.js']) {
      const status = await page.evaluate(async u => (await fetch(u)).status, f);
      if (status !== 200) problems.push(`${f} returns ${status}`);
    }
    const manifest = await page.evaluate(async () => (await fetch('manifest.webmanifest')).json());
    if (!(manifest.icons || []).some(i => (i.purpose || '').includes('maskable')))
      problems.push('manifest has no maskable icon');
    if (!manifest.start_url) problems.push('manifest has no start_url');

    // Exercise the heavy paths, then assert the policy never fired.
    await page.click('.view-btn[data-view="viewer3d"]');
    await page.waitForTimeout(4000);
    await page.click('#btn-surface-toggle');     // molecular surface uses a blob worker
    await page.waitForTimeout(2200);
    await page.click('#btn-glossary');
    await page.waitForTimeout(400);
    await page.keyboard.press('Escape');
    const lig = await page.evaluate(() =>
      (typeof glViewer !== 'undefined' && glViewer && glViewer.getModel())
        ? glViewer.getModel().selectedAtoms({ resn: activeComplex.ligand }).length : -1);
    if (lig <= 0) problems.push('3D structure did not render after lazy load');
    if (cspViolations.length) problems.push(`CSP blocked ${cspViolations.length}: ${cspViolations[0]}`);

    // 8. Reduced motion must stop the 3D auto-spin.
    const rm = await browser.newContext({ reducedMotion: 'reduce', viewport: { width: 1280, height: 900 } });
    const rp = await rm.newPage();
    await rp.goto(TARGET);
    await rp.click('.view-btn[data-view="viewer3d"]');
    await rp.waitForTimeout(600);
    const spin = await rp.evaluate(() => document.getElementById('btn-spin').getAttribute('aria-pressed'));
    if (spin !== 'false') problems.push('auto-spin still on when the reader asked for reduced motion');
    await rm.close();
  } finally {
    await browser.close();
  }

  if (problems.length) {
    console.error('Workbench quality gate FAILED:');
    for (const p of problems) console.error('  - ' + p);
    process.exit(1);
  }
  console.log(`Workbench quality gate passed: no overflow at ${WIDTHS.join('/')}px (100% and 150% text), `
    + `AA contrast in light/dark/high-contrast, ARIA tabs with arrow keys, persisted preferences, print, `
    + `reduced-motion, hash-locked CSP with no violations, lazy 3D engine, manifest/robots/sitemap.`);
})();
