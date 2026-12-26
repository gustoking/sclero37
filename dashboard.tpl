<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>SCLERO37 · Evidence library</title>
<style>
:root{--bg:#f5f7f6;--card:#fff;--ink:#13262f;--muted:#486069;--teal:#0f5c52;--teal-soft:#e7f4f1;--border:#cfe0dc;--amber-bg:#fef6e7;--amber:#854d0e;--blue-bg:#eaf3fa;--blue:#184e77}
*{box-sizing:border-box}
body{font:1rem/1.6 system-ui,-apple-system,Segoe UI,Roboto,sans-serif;background:var(--bg);color:var(--ink);margin:auto;padding:1.25rem 4%;max-width:1160px;overflow-wrap:anywhere}
header,footer{border-bottom:2px solid var(--teal);padding:.8rem 0;display:flex;gap:.75rem;justify-content:space-between;flex-wrap:wrap;color:var(--teal);align-items:center}
h1{font:600 clamp(1.55rem,3.3vw,2.45rem)/1.2 Georgia,serif;max-width:44ch;margin:.6rem 0 1.4rem;color:var(--ink)}
h2,small{display:block;font:700 .84rem/1.5 system-ui,sans-serif;color:var(--teal);letter-spacing:.04em;text-transform:uppercase}
h2{margin:1.6rem 0 0}
h3{font:700 .98rem/1.35 system-ui,sans-serif;margin:1rem 0 .25rem;color:var(--teal)}
section{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:.85rem;margin-bottom:1rem}
section div{background:var(--card);border:1px solid var(--border);border-radius:10px;padding:.9rem 1rem}
strong{display:block;font:700 1.85rem/1.1 Georgia,serif;color:var(--ink)}
.banner{background:var(--teal-soft);border:1px solid var(--border);border-left:4px solid var(--teal);border-radius:10px;padding:.9rem 1.1rem;margin:1rem 0;display:flex;flex-wrap:wrap;gap:.75rem;justify-content:space-between;align-items:center}
.banner a{background:var(--teal);color:#fff;text-decoration:none;font-weight:600;padding:.55rem .9rem;border-radius:8px;display:inline-block}
.banner a:hover{opacity:.92}
.tabs{display:flex;flex-wrap:wrap;gap:.45rem;margin:.75rem 0}
.tab{border:1px solid var(--border);background:var(--card);color:var(--ink);border-radius:999px;padding:.45rem .85rem;font:600 .86rem/1.2 system-ui,sans-serif;cursor:pointer;min-height:40px}
.tab[aria-pressed="true"]{background:var(--teal);color:#fff;border-color:var(--teal)}
input{width:100%;border:1px solid #52716e;background:var(--card);border-radius:8px;padding:.8rem .95rem;font:inherit;margin:.5rem 0}
output{display:block;font-size:.9rem;color:var(--muted);margin-bottom:.75rem}
details{background:var(--card);border:1px solid var(--border);border-radius:10px;margin:.7rem 0;padding:0 1rem}
summary{cursor:pointer;padding:.95rem 0;font-weight:600;min-height:48px;color:var(--ink)}
summary::marker{color:var(--teal)}
summary small{display:inline;margin-left:.25rem;text-transform:none;letter-spacing:0;font-weight:600;color:var(--teal)}
summary small:after{content:"";display:block;height:.3rem}
details[open]{padding-bottom:1.25rem}
.pe-box{background:var(--teal-soft);border-left:4px solid var(--teal);border-radius:8px;padding:.85rem 1rem;margin:.75rem 0}
.pe-box h3{margin-top:0}
.meta-box{background:var(--blue-bg);border-radius:8px;padding:.7rem .95rem;margin:.6rem 0;font-size:.92rem;color:var(--blue)}
a{color:#065d54;display:inline-block;padding:.5rem 0}
p{max-width:78ch;white-space:pre-line;margin:.5rem 0}
footer{margin-top:2rem;border-bottom:none;border-top:1px solid var(--border);align-items:center}
@media(min-width:42rem){section{grid-template-columns:repeat(4,1fr)}}
@media print{body{background:#fff}label,input,output,.tabs,.banner,footer{display:none}details{break-inside:avoid;border:1px solid #ccc}}
</style>
<header><b>SCLERO37</b><span>@date</span></header>
<main>
<h2>Research question</h2>
<h1>@question</h1>
<section>@metrics</section>
<div class="banner"><div><b>Featured Visual Evidence Brief:</b> Nifedipine vs Bosentan vs Sildenafil (Phat 2025, RAPIDS-2, SEDUCE &amp; NHS England pathway)</div><a href="/reports/nifedipine-vs-bosentan.html">Open Visual Brief &rarr;</a></div>
<p>AI drafts require human review. Research synthesis only — no clinical advice.</p>
<p><small>@telemetry</small></p>
<label for="q"><b>Evidence library</b></label>
<input id="q" type="search" placeholder="Search titles, abstracts, drugs, genes, Ayurveda, TRIPOD or PMID">
<div class="tabs" role="group" aria-label="Filter evidence">
  <button type="button" class="tab" data-cat="all" aria-pressed="true">All</button>
  <button type="button" class="tab" data-cat="frontier" aria-pressed="false">Frontier Reviews &amp; Plain-English</button>
  <button type="button" class="tab" data-cat="vascular_prevention" aria-pressed="false">Vascular &amp; Prevention RCTs</button>
  <button type="button" class="tab" data-cat="early_interception" aria-pressed="false">Early / Limited SSc</button>
  <button type="button" class="tab" data-cat="cross_tradition" aria-pressed="false">TCM &amp; Ayurveda Papers</button>
  <button type="button" class="tab" data-cat="xml" aria-pressed="false">Full-Text XML</button>
  <button type="button" class="tab" data-cat="translational" aria-pressed="false">AlphaFold &amp; Targets</button>
  <button type="button" class="tab" data-cat="trials" aria-pressed="false">Trial Gaps</button>
</div>
<output aria-live="polite"></output>
<article>@rows</article>
</main>
<footer>Independent research · Manchester<a href="https://circle37.co.uk/">Built by Circle37</a></footer>
<script>
const field=document.querySelector('input'),items=[...document.querySelectorAll('details')],tabs=[...document.querySelectorAll('.tab')];
let activeCat='all';
function applyFilter(){
  const q=field.value.trim().toLowerCase();
  let n=0;
  for(const el of items){
    const cats=(el.dataset.cats||'').split(' ');
    const catOk=activeCat==='all'||cats.includes(activeCat);
    const txtOk=!q||el.textContent.toLowerCase().includes(q);
    el.hidden=!(catOk&&txtOk);
    if(!el.hidden)n++;
  }
  document.querySelector('output').textContent=n+' matching records';
}
for(const btn of tabs){
  btn.onclick=()=>{
    activeCat=btn.dataset.cat;
    for(const b of tabs)b.setAttribute('aria-pressed',b===btn?'true':'false');
    applyFilter();
  };
}
field.oninput=applyFilter;
applyFilter();
</script></html>