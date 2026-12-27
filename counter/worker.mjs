// Never write arbitrary paths, headers, identifiers or referrers to analytics.
const pages = new Set(['', 'Explore.html', 'reports/nifedipine-vs-bosentan.html',
  'reports/SCLERO37-Clinician-Dossier.html']);
const views = new Set(['mindmap', 'checks', 'library', 'overview', 'forest', 'netbenefit',
  'traditions', 'council', 'radar', 'omni', 'targets', 'viewer3d', 'breakthroughs']);
const links = new Set(['dossier pdf', 'three questions', 'suggest a question',
  'how sign-off works', 'methods paper']);
const origin = 'https://gustoking.github.io';

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname !== '/count' || request.method !== 'POST' ||
        request.headers.get('Origin') !== origin) return new Response(null, {status: 403});
    const headers = {'Access-Control-Allow-Origin': origin, 'Cache-Control': 'no-store'};
    if (request.headers.get('DNT') === '1' || request.headers.get('Sec-GPC') === '1')
      return new Response(null, {status: 204, headers});

    const q = url.searchParams;
    const kind = q.get('kind'), name = q.get('name');
    const allowed = kind === 'page' ? pages : kind === 'view' ? views : kind === 'click' ? links : null;
    // Chrome may send Content-Length: 0, which Workers exposes as an empty stream.
    if (!allowed?.has(name) || q.size !== 2 ||
        (request.body && !(await request.body.getReader().read()).done))
      return new Response(null, {status: 400, headers});

    env.COUNTS.writeDataPoint({blobs: [kind, name || 'workbench']});
    return new Response(null, {status: 204, headers});
  }
};
