<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>SCLERO37 · Evidence library</title>
<style>
*{box-sizing:border-box}body{font:1rem/1.55 system-ui;color:#162e39;margin:auto;padding:1.4rem 5%;max-width:1150px;overflow-wrap:anywhere}header,footer{border-bottom:2px solid #12675c;padding:.8rem 0;display:flex;gap:.75rem;justify-content:space-between;flex-wrap:wrap;color:#104f49}h1{font:500 clamp(1.65rem,3.5vw,2.65rem)/1.18 Georgia;max-width:44ch;margin:1rem 0 2rem}h2,small{display:block;font:600 .9rem/1.6 system-ui;color:#205750;letter-spacing:.035em}h2{margin:2rem 0 0}section{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:1rem;background:#edf6f3;padding:1rem}strong{display:block;font:2rem Georgia}input{width:100%;border:1px solid #52716e;border-radius:5px;padding:.8rem;font:inherit;margin:.5rem 0}summary{cursor:pointer;padding:1rem 0;font-weight:600;min-height:48px}summary::marker{color:#146356}summary small{display:inline;margin-left:.25rem}summary small:after{content:"";display:block;height:.35rem}details,footer{border-top:1px solid #bacdc9}details[open]{padding-bottom:1.5rem}a{color:#065d54;display:inline-block;padding:.7rem 0}p{max-width:78ch;white-space:pre-line}footer{margin-top:2rem;align-items:center}@media(min-width:42rem){section{grid-template-columns:repeat(4,1fr);padding:1.5rem}}@media print{label,input,output,footer{display:none}details{break-inside:avoid}}
</style>
<header><b>SCLERO37</b><span>@date</span></header><main><h2>Research question</h2><h1>@question</h1><section>@metrics</section>
<p>AI drafts require human review. All roles use the same model. Research only.</p>
<p><small>@telemetry</small></p>
<label for="q"><b>Evidence library</b></label><input id="q" type="search" placeholder="Search titles, abstracts or PMID"><output aria-live="polite"></output>
<article>@rows</article></main><footer>Independent research · Manchester<a href="https://circle37.co.uk/">Built by Circle37</a></footer>
<script>
const field=document.querySelector('input'),items=[...document.querySelectorAll('details')];
field.oninput=()=>{let n=0;for(const el of items){el.hidden=!el.textContent.toLowerCase().includes(field.value.trim().toLowerCase());if(!el.hidden)n++}document.querySelector('output').textContent=n+' matching records'};field.oninput()
</script></html>
