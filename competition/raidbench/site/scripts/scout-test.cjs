const fs=require('fs'), path=require('path'),url=require('url'),assert=require('node:assert/strict'),os=require('os');
const {chromium}=require(process.env.PLAYWRIGHT_MODULE || os.homedir()+'/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright-core');
const root=path.resolve(__dirname,'..'), matrix=process.argv[2]||path.resolve(root,'../../outputs/raidbench-calibration-v1/entry-probe/results.csv');
const csv=fs.readFileSync(matrix,'utf8').trim().split(/\r?\n/).slice(1).map(r=>r.split(','));
const u=process.env.SCOUT_URL || url.pathToFileURL(path.resolve(root,'dist/scout.html')).href;
const browserPath=process.env.BROWSER_PATH || os.homedir()+'/Library/Caches/ms-playwright/chromium_headless_shell-1243/chrome-headless-shell-mac-x64/chrome-headless-shell';
(async()=>{
 const browser=await chromium.launch({executablePath:browserPath,headless:true,args:['--disable-background-networking','--no-sandbox']});try{
 const page=await browser.newPage({viewport:{width:1350,height:945},reducedMotion:'reduce'});let rounds=0;let errors=[];
 page.on('pageerror',e=>errors.push(e.message));page.setDefaultTimeout(4500);
 await page.goto(u);await page.evaluate(()=>document.fonts.ready);
 await page.screenshot({path:'/tmp/scout-site.png',fullPage:true});assert.equal(await page.locator('#base').inputValue(),'1');
 await page.locator('#village [data-building="0"]').click();assert.match(await page.locator('#stats').innerText(),/HP/);
 for(const side of 'NESW'){
  for(let i=0;i<12;i++){
   const row=csv.find(r=>Number(r[0])===900000+i&&r[2]===side);
   await page.locator('#base').selectOption(String(i));
   assert.equal(await page.locator('#outcome').textContent(),'');assert.ok(await page.locator('#attack').isDisabled());
   if(i%2===1)await page.locator('#map-'+side).click();
   else await page.locator('#sides label').nth('NESW'.indexOf(side)).click();
   assert.ok(await page.locator('#attack').isEnabled());
   await page.locator('#attack').click();assert.ok(await page.locator('#outcome').isVisible());
   assert.equal(await page.locator('.my-row td').nth(0).innerText(),row[6]+'/3');
   assert.equal(await page.locator('.my-row td').nth(1).innerText(),Number(row[7]).toFixed(2)+'%');
   assert.equal(await page.locator('#outcome a').count(),[1,2].includes(i)?2:0);
   if(i===1&&side==='E')await page.screenshot({path:'/tmp/scout-site-done.png',fullPage:true});
   rounds++;
  }
  await page.reload();assert.equal(await page.locator('#played').innerText(),'12/12');
  await page.locator('#my-raids').click();let download=page.waitForEvent('download');await page.locator('#download-answers').click();
  const data=fs.readFileSync(await(await download).path(),'utf8').trim().split('\n').map(v=>JSON.parse(v));
  assert.equal(data.length,12);assert.ok(data.every((v,i)=>v.response===side&&v.case_id==='b'+String(i+1).padStart(2,'0')));
  await page.locator('#reset').click();await page.locator('#keep').click();assert.equal(await page.locator('#scorebody tbody tr').count(),12);
  await page.locator('#reset').click();await page.locator('#clear').click();assert.equal(await page.locator('#played').innerText(),'0/12');
 }
 for(const width of [375,320,768,960,1024]){
  await page.setViewportSize({width,height:820});await page.goto(u);
  if(width===375)await page.screenshot({path:'/tmp/scout-site-phone.png',fullPage:true});
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'overflow '+width);
  if(width===375){await page.locator('#map-E').click();await page.locator('#attack').click();await page.locator('#advance').click();assert.equal(await page.locator('#base').inputValue(),'2');}
 }
 assert.deepEqual(errors,[]);console.log({rounds,errors,checks:'building inspection, 48 choices, state persistence, JSONL, reset/cancel, mobile, next, hidden results'});
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exit(1)});
