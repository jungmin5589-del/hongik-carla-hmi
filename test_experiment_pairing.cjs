const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const req=require('node:module').createRequire(path.join(require('node:os').homedir(),'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/package.json'));
const {chromium}=req('playwright');
(async()=>{
 const browser=await chromium.launch({channel:'msedge',headless:true});
 try {
  const page=await browser.newPage({viewport:{width:1440,height:1000}});
  let available=true;
  await page.route('**/*',async route=>{
   const url=new URL(route.request().url());
   if(url.port==='8776'){
    if(url.pathname==='/pc/state')return route.fulfill({status:available?200:503,json:available?{address:'192.0.2.10',pin:'123456',expires:Date.now()/1000+180,paired:false}:{}});
    return route.fulfill({contentType:'image/png',body:Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aD1sAAAAASUVORK5CYII=','base64')});
   }
   const names={'/':'experiment.html','/experiment-setup.js':'experiment_setup.js','/connection-pairing.js':'connection_pairing.js'};
   if(names[url.pathname])return route.fulfill({path:path.join(__dirname,names[url.pathname])});
   if(url.pathname==='/api/experiment/status')return route.fulfill({json:{phase:'choose'}});
   if(url.pathname==='/api/stt/status')return route.fulfill({json:{state:'ready'}});
   const asset=path.join(__dirname,'course_ui',url.pathname);
   if(url.pathname.startsWith('/vendor/')&&fs.existsSync(asset))return route.fulfill({path:asset});
   return route.fulfill({status:204});
  });
  await page.goto('http://127.0.0.1:8774/');
  await page.waitForFunction(()=>document.querySelector('#pin').textContent==='123456');
  assert.equal(await page.locator('#url').getAttribute('href'),'http://192.0.2.10:8776/m/navigation');
  await page.locator('#qr').waitFor({state:'visible'});
  assert.match(await page.locator('#qr').getAttribute('src'),/qr.png\?tablet=1/);
  assert.equal(await page.locator('#rounds button').count(),5);
  await page.screenshot({path:path.join(require('node:os').tmpdir(),'hji-qr-desktop.png')});
  await page.setViewportSize({width:390,height:844});
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
  available=false;await page.locator('#refresh').click();
  await page.waitForFunction(()=>document.querySelector('#qr').hidden);
  assert.equal(await page.locator('#url').getAttribute('href'),null);
  assert.equal(await page.locator('#pin').textContent(),'');
  console.log('PASS first-page pairing QR, current address, PIN, mobile width and unavailable-server clearing');
 } finally {await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
