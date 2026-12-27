/* Link gate for the published site and the repo's Markdown.
   Usage: node tests/link_check.cjs [--external] [--json out.json]

   docs/ is served under /sclero37/, the same sub-path GitHub Pages uses, so a
   root-absolute link such as /reports/x.html fails here exactly as it does live.

   Default run is offline: every link on every published page (all tabs opened),
   in-page anchors, links back into the repo, and relative links in tracked Markdown.
   --external also requests every outside URL once, and checks paper, trial and
   structure IDs against their registries (the public pages for those are apps
   that answer 200 for any ID, so the page status alone proves nothing).
   Exit 1 on any broken link. Sites that refuse scripts are listed, not failed. */
const fs = require('node:fs');
const http = require('node:http');
const path = require('node:path');
const { execFileSync } = require('node:child_process');
let chromium;
try { ({ chromium } = require('playwright')); }
catch (_) { ({ chromium } = require('/opt/homebrew/lib/node_modules/@playwright/cli/node_modules/playwright')); }

const ROOT = path.resolve(__dirname, '..');
const DOCS = path.join(ROOT, 'docs');
const SUB = '/sclero37/';
const LIVE = 'https://gustoking.github.io';
const REPO = 'https://github.com/gustoking/sclero37';
const EXTERNAL = process.argv.includes('--external');
const JSON_OUT = process.argv.includes('--json') ? process.argv[process.argv.indexOf('--json') + 1] : null;
const UA = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36';
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.css': 'text/css',
  '.png': 'image/png', '.svg': 'image/svg+xml', '.pdf': 'application/pdf', '.xml': 'application/xml',
  '.txt': 'text/plain', '.webmanifest': 'application/manifest+json', '.md': 'text/markdown' };

const tracked = new Set(execFileSync('git', ['ls-files'], { cwd: ROOT, encoding: 'utf8' }).split('\n').filter(Boolean));
const isTracked = p => { p = p.replace(/\/+$/, ''); if (!p) return true;
  if (tracked.has(p)) return true; for (const t of tracked) if (t.startsWith(p + '/')) return true; return false; };

const broken = [];                    // {where, link, why}
const external = new Map();           // url -> Set(where)
const addExternal = (url, where) => { if (!external.has(url)) external.set(url, new Set()); external.get(url).add(where); };

function localFile(pathname) {        // URL path under SUB -> file in docs/, or null
  if (!pathname.startsWith(SUB)) return null;
  let f = path.join(DOCS, decodeURIComponent(pathname.slice(SUB.length)));
  if (!f.startsWith(DOCS)) return null;
  if (fs.existsSync(f) && fs.statSync(f).isDirectory()) f = path.join(f, 'index.html');
  return fs.existsSync(f) ? f : null;
}

// Decide what one link is and whether it holds. `base` is the page URL it sits on.
function judge(raw, base, where, origin) {
  if (!raw) return;
  const href = raw.trim();
  if (!href || /^(mailto:|tel:|javascript:|data:|blob:|about:)/i.test(href) || href.startsWith('#')) return;
  let u; try { u = new URL(href, base); } catch (_) { broken.push({ where, link: href, why: 'not a valid URL' }); return; }
  u.hash = '';
  const mapped = u.origin === LIVE ? origin + u.pathname : null;      // absolute link to our own live site
  if (u.origin === origin || mapped) {
    if (!localFile(u.pathname)) broken.push({ where, link: href,
      why: href.startsWith('/') && !href.startsWith(SUB)
        ? `starts with "/", so on GitHub Pages it points at ${LIVE}${u.pathname} and misses ${SUB}`
        : `no such file in docs/ (${u.pathname})` });
    return;
  }
  const repo = u.href.match(/^https:\/\/(?:github\.com\/gustoking\/sclero37\/(?:blob|tree|raw)\/main|raw\.githubusercontent\.com\/gustoking\/sclero37\/main)\/([^?]*)/);
  if (repo && !isTracked(decodeURIComponent(repo[1])))
    broken.push({ where, link: href, why: `${repo[1]} is not in the public repo (untracked or missing)` });
  if (/^https?:$/.test(u.protocol)) addExternal(u.href, where);
}

// ---------- 1. Published pages, rendered in a real browser ----------
async function crawl(origin) {
  const pages = [];
  (function walk(dir) { for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
    const f = path.join(dir, e.name);
    if (e.isDirectory()) walk(f); else if (e.name.endsWith('.html')) pages.push(path.relative(DOCS, f)); } })(DOCS);
  const browser = await chromium.launch({ channel: 'chrome', headless: true,
    args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
  const ids = { pmid: new Map(), nct: new Map(), pdb: new Map() };
  const note = (kind, id, where) => { if (!ids[kind].has(id)) ids[kind].set(id, new Set()); ids[kind].get(id).add(where); };
  try {
    for (const rel of pages.sort()) {
      const where = `docs/${rel}`;
      const url = origin + SUB + rel.split(path.sep).join('/');
      const ctx = await browser.newContext({ serviceWorkers: 'block' });
      const page = await ctx.newPage();
      // Stay offline: outside requests are recorded for the external pass, never sent from here.
      await page.route('**/*', route => {
        const r = route.request().url();
        if (r.startsWith(origin)) return route.continue();
        if (/^https?:/.test(r)) addExternal(r.split('#')[0], `${where} (loaded by the page)`);
        return route.abort();
      });
      page.on('response', res => { if (res.url().startsWith(origin) && res.status() >= 400)
        broken.push({ where: `${where} (loaded by the page)`, link: res.url().replace(origin, ''), why: `HTTP ${res.status()}` }); });
      await page.goto(url, { waitUntil: 'load' });
      const grab = () => page.evaluate(() => ({
        links: [...document.querySelectorAll('a[href], area[href], link[href], [src]')].map(e => e.getAttribute('href') || e.getAttribute('src')),
        anchors: [...document.querySelectorAll('a[href^="#"]')].map(a => a.getAttribute('href')).filter(h => h.length > 1)
          .filter(h => { try { const id = decodeURIComponent(h.slice(1)); return !document.getElementById(id) && !document.getElementsByName(id).length; } catch (_) { return true; } }),
      }));
      const seen = new Set(), missing = new Set();
      const take = async () => { const g = await grab(); g.links.forEach(l => seen.add(l)); g.anchors.forEach(a => missing.add(a)); };
      await page.evaluate(() => document.querySelectorAll('details').forEach(d => { d.open = true; }));
      await take();
      const tabs = await page.$$('[role=tab]');
      for (const t of tabs) { await t.click({ force: true }).catch(() => {}); await page.waitForTimeout(120);
        await page.evaluate(() => document.querySelectorAll('details').forEach(d => { d.open = true; })); await take(); }
      // Exercise every 3D structure category and chip so every PDB fetch and inspector link is verified.
      const v3dTab = await page.$('#tab-viewer3d');
      if (v3dTab) {
        await v3dTab.click({ force: true }).catch(() => {});
        await page.waitForTimeout(250);
        for (const grp of await page.$$('#struct-group-tabs [data-sgroup]')) {
          await grp.click({ force: true }).catch(() => {});
          await page.waitForTimeout(120);
          for (const chip of await page.$$('.struct-picker:not([hidden]) .struct-chip')) {
            await chip.click({ force: true }).catch(() => {});
            await page.waitForTimeout(180);
            await take();
          }
        }
        // Every "View 3D" / "3D Pocket" button must actually load its structure, not leave the stage on "Loading".
        const n3d = await page.$$eval('[data-open-3d]', bs => bs.length).catch(() => 0);
        for (let i = 0; i < n3d; i++) {
          const btn = (await page.$$('[data-open-3d]'))[i];
          const sid = await btn.getAttribute('data-open-3d');
          await page.evaluate(() => { const t = document.getElementById('stage-title'); if (t) t.textContent = '__probe__'; });
          await btn.evaluate(b => b.click());
          await page.waitForTimeout(sid.startsWith('pdb:') ? 2500 : 300);
          const title = await page.evaluate(() => document.getElementById('stage-title')?.textContent || '');
          if (title === '__probe__' || /^Loading|failed|could not/i.test(title))
            broken.push({ where, link: `[data-open-3d="${sid}"] button`, why: `3D viewer did not load it (stage: "${title}")` });
        }
      }
      // An anchor is only missing if no tab ever rendered its target.
      for (const a of missing) { const ok = await page.evaluate(h => { const id = decodeURIComponent(h.slice(1));
        return !!document.getElementById(id) || !!document.getElementsByName(id).length; }, a).catch(() => false);
        if (!ok) broken.push({ where, link: a, why: 'in-page anchor with no matching id' }); }
      for (const l of seen) judge(l, url, where, origin);
      // Lists are paged on screen, so also read the IDs and URLs the page carries as data.
      const data = await page.evaluate(() => { const s = document.getElementById('sclero-data'); return s ? s.textContent : ''; });
      if (data) (function walk(o, k) {
        if (Array.isArray(o)) return o.forEach(v => walk(v, k));
        if (o && typeof o === 'object') return Object.entries(o).forEach(([kk, v]) => walk(v, kk));
        const s = String(o == null ? '' : o).trim(), tag = `${where} (page data: ${k})`;
        if (/^https?:\/\//.test(s) && !/\s/.test(s)) judge(s, url, tag, origin);
        else if (/^(pmids?|omitted_pmid)$/i.test(k) && /^\d{4,9}$/.test(s)) note('pmid', s, tag);
        else if (/^ncts?$/i.test(k) && /^NCT\d{8}$/i.test(s)) note('nct', s.toUpperCase(), tag);
        else if (/^pdb_id$/i.test(k) && /^[0-9][A-Za-z0-9]{3}$/.test(s)) note('pdb', s.toUpperCase(), tag);
        else if (/^doi$/i.test(k) && /^10\.\d{4,9}\//.test(s)) judge('https://doi.org/' + s, url, tag, origin);
      })(JSON.parse(data), '');
      await ctx.close();
    }
  } finally { await browser.close(); }
  // sitemap, manifest and service-worker lists are links too.
  const sm = path.join(DOCS, 'sitemap.xml');
  if (fs.existsSync(sm)) for (const m of fs.readFileSync(sm, 'utf8').matchAll(/<loc>([^<]+)<\/loc>/g)) judge(m[1], origin + SUB, 'docs/sitemap.xml', origin);
  const mf = path.join(DOCS, 'manifest.webmanifest');
  if (fs.existsSync(mf)) { const j = JSON.parse(fs.readFileSync(mf, 'utf8'));
    for (const l of [j.start_url, ...(j.icons || []).map(i => i.src)]) judge(l, origin + SUB, 'docs/manifest.webmanifest', origin); }
  const sw = path.join(DOCS, 'sw.js');
  if (fs.existsSync(sw)) for (const m of fs.readFileSync(sw, 'utf8').matchAll(/addAll\(\[([^\]]*)\]/g))
    for (const q of m[1].matchAll(/['"]([^'"]+)['"]/g)) judge(q[1], origin + SUB, 'docs/sw.js', origin);
  return { pages, ids };
}

// ---------- 2. Markdown in the public repo ----------
function markdown() {
  let files = 0, links = 0;
  for (const f of [...tracked].filter(t => t.endsWith('.md'))) {
    if (!fs.existsSync(path.join(ROOT, f))) continue;
    files++;
    const text = fs.readFileSync(path.join(ROOT, f), 'utf8').replace(/^(```|~~~)[\s\S]*?^\1.*$/gm, '').replace(/`[^`\n]*`/g, '');
    const found = [];
    for (let i = text.indexOf(']('); i !== -1; i = text.indexOf('](', i + 2)) {   // balanced, so DOIs with brackets survive
      let depth = 1, j = i + 2;
      for (; j < text.length && depth; j++) { const c = text[j]; if (c === '(') depth++; else if (c === ')') depth--; else if (c === '\n') break; }
      if (!depth) found.push(text.slice(i + 2, j - 1).trim().replace(/\s+"[^"]*"$/, '').replace(/^<|>$/g, ''));
    }
    for (const m of text.matchAll(/<(https?:\/\/[^>\s]+)>/g)) found.push(m[1]);
    for (const m of text.matchAll(/^\s*\[[^\]]+\]:\s*(\S+)/gm)) found.push(m[1]);
    for (const m of text.matchAll(/(?:href|src)="([^"]+)"/g)) found.push(m[1]);
    for (const link of found) {
      if (!link || link.startsWith('#') || /^(mailto:|tel:)/i.test(link)) continue;
      links++;
      if (/^https?:\/\//i.test(link)) { judge(link, link, f, 'http://none.invalid'); continue; }
      if (/^[a-z][a-z0-9+.-]*:/i.test(link)) continue;
      const target = decodeURIComponent(link.split('#')[0].split('?')[0]);
      const rel = target.startsWith('/') ? target.slice(1) : path.posix.normalize(path.posix.join(path.posix.dirname(f), target));
      if (rel.startsWith('..') || !isTracked(rel === '.' ? '' : rel))
        broken.push({ where: f, link, why: fs.existsSync(path.join(ROOT, rel))
          ? `${rel} exists on this machine but is not in the public repo, so it 404s on GitHub` : `${rel} does not exist` });
    }
  }
  return { files, links };
}

// ---------- 3. Outside links (only with --external) ----------
async function get(url, opts = {}) {
  const res = await fetch(url, { redirect: 'follow', signal: AbortSignal.timeout(30000),
    headers: { 'user-agent': UA, accept: 'text/html,application/json;q=0.9,*/*;q=0.8', 'accept-language': 'en-GB,en;q=0.9' }, ...opts });
  return res;
}
async function pool(items, n, fn) { let i = 0; await Promise.all(Array.from({ length: n }, async () => { while (i < items.length) await fn(items[i++]); })); }

async function checkExternal(ids) {
  const out = { ok: 0, broken: [], unverified: [] };
  const fail = (url, why) => out.broken.push({ link: url, why, where: [...(external.get(url) || [])] });
  const unsure = (url, why) => out.unverified.push({ link: url, why, where: [...(external.get(url) || [])] });

  // Registry checks for IDs. These decide the europepmc / clinicaltrials / rcsb links.
  const pmidFromUrl = u => (u.match(/europepmc\.org\/(?:article|abstract)\/MED\/(\d+)/i) || u.match(/pubmed\.ncbi\.nlm\.nih\.gov\/(\d+)/) || [])[1];
  const nctFromUrl = u => (u.match(/clinicaltrials\.gov\/(?:study|show|ct2\/show)\/(NCT\d{8})/i) || [])[1];
  const pdbFromUrl = u => (u.match(/rcsb\.org\/structure\/([0-9][A-Za-z0-9]{3})\b/i) || [])[1];
  const byId = { pmid: new Map(), nct: new Map(), pdb: new Map() };
  const tie = (kind, id, url) => { if (!byId[kind].has(id)) byId[kind].set(id, new Set()); if (url) byId[kind].get(id).add(url); };
  for (const [kind, m] of Object.entries(ids)) for (const id of m.keys()) tie(kind, id, null);
  const plain = [];
  for (const url of external.keys()) {
    const p = pmidFromUrl(url), n = nctFromUrl(url), s = pdbFromUrl(url);
    if (p) tie('pmid', p, url); else if (n) tie('nct', n.toUpperCase(), url); else if (s) tie('pdb', s.toUpperCase(), url); else plain.push(url);
  }
  const whereId = (kind, id) => [...(ids[kind].get(id) || []), ...[...byId[kind].get(id)].flatMap(u => [...external.get(u)])];
  const idResult = (kind, id, found, label) => { if (found) { out.ok++; return; }
    out.broken.push({ link: label, why: `${kind.toUpperCase()} ${id} not found in the registry`, where: [...new Set(whereId(kind, id))] }); };

  const pmids = [...byId.pmid.keys()];
  for (let i = 0; i < pmids.length; i += 150) {
    const chunk = pmids.slice(i, i + 150);
    try {
      const r = await get('https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi?db=pubmed&retmode=json&id=' + chunk.join(','));
      const j = (await r.json()).result || {};
      for (const id of chunk) idResult('pmid', id, j[id] && !j[id].error, `https://europepmc.org/article/MED/${id}`);
    } catch (e) { for (const id of chunk) out.unverified.push({ link: `PMID ${id}`, why: `registry lookup failed: ${e.message}`, where: whereId('pmid', id) }); }
    await new Promise(r => setTimeout(r, 400));
  }
  await pool([...byId.nct.keys()], 3, async id => {
    try { const r = await get(`https://clinicaltrials.gov/api/v2/studies/${id}?fields=NCTId`);
      if (r.status === 200) out.ok++; else if (r.status === 404) idResult('nct', id, false, `https://clinicaltrials.gov/study/${id}`);
      else out.unverified.push({ link: `https://clinicaltrials.gov/study/${id}`, why: `registry answered HTTP ${r.status}`, where: whereId('nct', id) });
      await r.body?.cancel();
    } catch (e) { out.unverified.push({ link: `https://clinicaltrials.gov/study/${id}`, why: e.message, where: whereId('nct', id) }); }
  });
  await pool([...byId.pdb.keys()], 3, async id => {
    try { const r = await get(`https://data.rcsb.org/rest/v1/core/entry/${id}`);
      if (r.status === 200) out.ok++; else if (r.status === 404) idResult('pdb', id, false, `https://www.rcsb.org/structure/${id}`);
      else out.unverified.push({ link: `https://www.rcsb.org/structure/${id}`, why: `registry answered HTTP ${r.status}`, where: whereId('pdb', id) });
      await r.body?.cancel();
    } catch (e) { out.unverified.push({ link: `https://www.rcsb.org/structure/${id}`, why: e.message, where: whereId('pdb', id) }); }
  });

  // Everything else: one request each, at most two at a time per host.
  const busy = new Map();
  const one = async url => {
    const host = new URL(url).host;
    while ((busy.get(host) || 0) >= 2) await new Promise(r => setTimeout(r, 150));
    busy.set(host, (busy.get(host) || 0) + 1);
    try {
      let status, err, landed = url;
      for (let attempt = 0; attempt < 2; attempt++) {
        try { const r = await get(url); status = r.status; landed = r.url || url; err = null; await r.body?.cancel(); }
        catch (e) { err = (e.cause && e.cause.code) || e.name || e.message; status = 0; }
        if (status && ![429, 500, 502, 503, 504].includes(status)) break;
        await new Promise(r => setTimeout(r, 2500));
      }
      const gate = /\/(login|signin|sign-in|error|notfound|404)\b/i;
      const doi = (url.match(/^https?:\/\/(?:dx\.)?doi\.org\/(10\.[^?#]+)/i) || [])[1];
      const signIn = /^https:\/\/github\.com\/login\b/.test(landed);   // opening an issue needs a GitHub account; that is not a dead link
      if (status >= 200 && status < 300 && !signIn && gate.test(new URL(landed).pathname) && !gate.test(new URL(url).pathname))
        fail(url, `lands on a login or error page (${landed})`);
      else if (status >= 200 && status < 300) out.ok++;
      else if (status === 404 || status === 410) fail(url, `HTTP ${status}`);
      else if (err === 'ENOTFOUND') fail(url, 'domain does not exist');
      else if (doi) {      // the publisher refused us; ask the DOI registry whether the DOI itself is real
        try { const r = await get('https://doi.org/api/handles/' + doi); const j = await r.json();
          if (j.responseCode === 1) { out.ok++; out.doi_only = (out.doi_only || 0) + 1; }
          else if (j.responseCode === 100) fail(url, 'DOI is not registered');
          else unsure(url, `DOI registry answered ${j.responseCode}`);
        } catch (e) { unsure(url, `publisher refused, DOI registry lookup failed (${e.message})`); }
      }
      else unsure(url, status ? `HTTP ${status} (site refuses scripts or is busy)` : `no answer (${err})`);
    } finally { busy.set(host, busy.get(host) - 1); }
  };
  await pool(plain, 10, one);
  return out;
}

(async () => {
  const server = http.createServer((req, res) => {
    const f = localFile(decodeURIComponent(new URL(req.url, 'http://x').pathname));
    if (!f) { res.writeHead(404); return res.end('not found'); }
    res.writeHead(200, { 'content-type': MIME[path.extname(f)] || 'application/octet-stream' });
    fs.createReadStream(f).pipe(res);
  });
  await new Promise(r => server.listen(0, '127.0.0.1', r));
  const origin = `http://127.0.0.1:${server.address().port}`;
  let site, md, ext = null;
  try { site = await crawl(origin); md = markdown(); if (EXTERNAL) ext = await checkExternal(site.ids); }
  finally { server.close(); }

  const idCount = Object.values(site.ids).reduce((n, m) => n + m.size, 0);
  console.log(`pages rendered: ${site.pages.length} · Markdown files: ${md.files} (${md.links} links) · outside URLs found: ${external.size} · reference IDs in page data: ${idCount}`);
  const uniq = [...new Map(broken.map(b => [`${b.where}|${b.link}`, b])).values()];
  for (const b of uniq) console.log(`BROKEN  ${b.where}\n        ${b.link}\n        ${b.why}`);
  if (ext) {
    for (const b of ext.broken) console.log(`BROKEN  ${b.where.slice(0, 3).join(' ; ')}${b.where.length > 3 ? ` ; +${b.where.length - 3} more` : ''}\n        ${b.link}\n        ${b.why}`);
    for (const b of ext.unverified) console.log(`UNSURE  ${b.where.slice(0, 2).join(' ; ')}\n        ${b.link}\n        ${b.why}`);
    console.log(`outside links: ${ext.ok} confirmed${ext.doi_only ? ` (${ext.doi_only} of them at the DOI registry only, publisher refuses scripts)` : ''} · ${ext.broken.length} broken · ${ext.unverified.length} could not be confirmed by script`);
  }
  if (JSON_OUT) fs.writeFileSync(JSON_OUT, JSON.stringify({ internal_broken: uniq, external: ext,
    external_urls: [...external].map(([u, w]) => ({ url: u, where: [...w] })) }, null, 1));
  const bad = uniq.length + (ext ? ext.broken.length : 0);
  console.log(bad ? `LINK CHECK FAILED: ${bad} broken` : `link check passed${EXTERNAL ? '' : ' (offline: site, anchors, repo and Markdown links; run with --external for outside links)'}`);
  process.exit(bad ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1); });
