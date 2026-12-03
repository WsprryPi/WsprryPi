// SPDX-License-Identifier: MIT
// Shipped legacy Fleet presentation: retained history is never execution authority.
'use strict';
const assert=require('node:assert/strict'),path=require('node:path'),fs=require('node:fs');
const {freePort,createBrowserProfile,spawnFixtureChild,waitForSpawn,waitForPhp,launchBrowser,waitFor,finishFixture}=require('./browser_harness.js');
(async()=>{
 let php,browser,client,profile,failure;
 try {
  const ui=path.resolve(__dirname,'..'),port=await freePort(),url=`http://127.0.0.1:${port}/index.php?page=config`;
  php=spawnFixtureChild('php',['-S',`127.0.0.1:${port}`,'-t','data','tests/browser_fixture_router.php'],{cwd:ui});await waitForSpawn(php);await waitForPhp(php,url,'retired Fleet fixture');
  profile=createBrowserProfile();({browser,client}=await launchBrowser({executable:process.env.CHROME_BIN||(process.platform==='darwin'?'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome':'chromium'),args:['--headless','--no-sandbox','--disable-gpu','--disable-background-networking','about:blank'],profile,timeoutMs:60000}));
  const run=expression=>client.evaluate(expression);
  // Host-role detection can start Fleet's first refresh during page boot.
  await client.send('Page.addScriptToEvaluateOnNewDocument',{source:`(()=>{
   window.__originalFetch=window.fetch;window.__requests=[];window.__fail=false;window.__revision=0;
   const id='a'.repeat(32);
   window.__fleet={scope:'wsprrypi-device-fleet/1',version:1,maximum_outputs:32,controller_incarnation:'f'.repeat(32),publication_revision:'1',now_ms:'10000',removals:[],assignments:[{device_id:id,name:'Bench Pico with retained controller work',product:'WsprryPico',enabled:true,in_flight:true,schedule:{mode:'tone',frequency_hz:14097100,duration_ms:1000,period_seconds:60,phase_seconds:0}}],outputs:{[id]:{state:'migration_required',message:'Migration required. Output and ownership remain unconfirmed.',assignment_generation:id,control_revision:'0',observation_revision:'1',observation_age_ms:null,boot_id:null,can_resume:false,can_pause:false,can_reconcile:false,actions:[]}}};
   window.fetch=async(url,options={})=>{
    window.__requests.push({url:String(url),method:options.method||'GET'});
    if(String(url).includes('/host/fleet')){
     if(window.__fail)throw Error('Controller disconnected');
     window.__fleet.publication_revision=String(++window.__revision);window.__fleet.now_ms=String(10000+window.__revision);
     return new Response(JSON.stringify(window.__fleet),{headers:{ETag:'"fleet-1"'}});
    }
    if(String(url).endsWith('/host/readiness'))return new Response(JSON.stringify({contract:'Wsprry-Control/1',schema:'host-readiness',device_id:'f'.repeat(32),boot_id:'f'.repeat(32),role:'transmitter',state:'ready',recovery_editable:false}));
    if(String(url).endsWith('/targets'))return new Response(JSON.stringify({contract:'Wsprry-Control/1',schema:'targets',targets:[]}));
    if(String(url).endsWith('/host/devices'))return new Response(JSON.stringify({scope:'wsprrypi-device-catalog/1',version:1,profiles:[],active_id:'',active_unmatched:false}));
    if(String(url).endsWith('/host/discovery'))return new Response(JSON.stringify({available:false,candidates:[],reason:'Fixture'}));
    return window.__originalFetch(url,options);
   };
  })()`});
  for(const page of ['config','operation','maintenance']){
   await client.send('Page.navigate',{url:url.replace('page=config','page='+page)});
   await waitFor(()=>run("document.readyState==='complete'"),page+' ready');
   assert(await run("!document.querySelector('#fleet-schedules,#operationFleetView,#recurrenceMigration')"));
   assert(await run("!window.__requests.some(r=>r.url.includes('/host/fleet')||r.url.includes('/host/retirements'))"));
  }
  console.log('PASS Setup, Operation, and Maintenance use device-owned schedules');
 }catch(error){failure=error;throw error;}finally{await finishFixture({failure,client,browser,php,profile});}
})().catch(error=>{console.error(error);process.exitCode=1;});
