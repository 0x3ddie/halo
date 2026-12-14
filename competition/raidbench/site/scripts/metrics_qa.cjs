const fs=require('node:fs'), os=require('node:os'), path=require('node:path'), {pathToFileURL}=require('node:url'),assert=require('node:assert/strict');
const pw=require(process.env.HOME+'/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright-core');
(async()=>{
  const dir=path.resolve(__dirname,'../dist');
  const browser=await pw.chromium.launch({headless:true,executablePath:process.env.HOME+'/Library/Caches/ms-playwright/chromium_headless_shell-1243/chrome-headless-shell-mac-x64/chrome-headless-shell',args:['--disable-background-networking','--disable-component-update','--disable-sync','--no-sandbox']});
  try {
    for(const width of [1320,740,390,320]) {
      const p=await browser.newPage({viewport:{width,height:930}});const errors=[];
      p.on('pageerror',e=>errors.push(e.message));
      await p.goto(pathToFileURL(path.join(dir,'results.html')).href);
      const inspect=async label=>{
        await p.evaluate(()=>document.fonts.ready);
        const dims=await p.evaluate(()=>[document.documentElement.scrollWidth,document.documentElement.clientWidth]);
        assert(dims[0]<=dims[1],JSON.stringify({label,dims}));
        if(width===1320||width===390) await p.screenshot({path:path.join(os.tmpdir(),'clashbench-'+label+'-'+width+'.png')});
      };
      for(const [name,n] of [['menu',4],['direction',4],['draft',3],['entry',4],['army',4],['draft',3]]) {
        await p.locator('[data-view="'+name+'"]').click();
        assert.equal(await p.locator('table.rankings tbody tr').count(),n);
        assert.equal(await p.locator('#breakdown tbody tr').count(),12);
        assert.equal(await p.locator('a#csv').getAttribute('href'),'downloads/'+name+'.csv');
        assert.ok(await p.locator('.cb-rank--first').count()>=1); if(['menu','direction'].includes(name)) assert.equal(await p.locator('.pick-name').count(),48);
        await inspect(name);
      }
      await p.goto(pathToFileURL(path.join(dir,'method.html')).href);
      await inspect('method');
      assert.equal(await p.locator('a[download]').getAttribute('href'),'downloads/clashbench-entry.zip');
      await p.locator('a[href="#model-kit"]').click();
      assert(p.url().endsWith('#model-kit'));
      assert.deepEqual(errors,[]);
      await p.close();
      console.log(width,'passed');
    }
  } finally { await browser.close(); }
})().catch(e=>{console.error(e);process.exit(1)});
