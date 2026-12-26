const {chromium}=require('playwright'),assert=require('node:assert'),path=require('node:path'),{pathToFileURL}=require('node:url');
(async()=>{
const b=await chromium.launch({channel:'chrome',headless:true});
try{
const p=await b.newPage();
await p.goto(pathToFileURL(path.resolve('Explore.html')).href);
for(const width of [320,390,671,672,673,768,820,920,1024,1440]){
 await p.setViewportSize({width,height:width===920?420:900});
 const field=p.locator('input');
 await field.fill('unmatchablezz');
 assert.equal(await p.locator('details:visible').count(),0);
 await field.fill('42922009');
 assert.ok(await p.locator('details:visible').count());
 await p.locator('summary:visible').first().press('Enter');
 assert.ok(await p.locator('details[open] p').first().isVisible());
 await field.fill('');
 for(const size of ['100%','150%']){
 await p.evaluate(s=>document.documentElement.style.fontSize=s,size);
 const errors=await p.evaluate(()=>Array.from(document.querySelectorAll('html,body,main,section,div,details,summary,p,header,input,footer')).filter(e=>e.scrollWidth>e.clientWidth+1||e.getBoundingClientRect().right>innerWidth+1||e.getBoundingClientRect().left<0).map(x=>x.tagName));
 assert.deepEqual(errors,[],width+' '+size+' '+errors);
 await p.evaluate(()=>scrollTo(0,0));
 if(size==='100%')await p.screenshot({path:'evaluations/'+width+'.png'});
 }
 await p.locator('details[open] summary').first().click();
 console.log(width,'OK');
}
}finally{await b.close()}
})()
