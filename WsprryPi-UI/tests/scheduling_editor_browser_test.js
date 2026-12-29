// SPDX-License-Identifier: MIT
// Synthetic HTTP presentation fixture, using shipped native-target client and
// editor. Actual paired TLS/storage owners are qualified separately.
'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),http=require('node:http');
const {freePort,spawnFixtureChild,waitForSpawn,waitForPhp,createBrowserProfile,launchBrowser,waitFor,finishFixture,closeServer}=require('./browser_harness.js');
const control=require('../data/control-contract.js');
const vectors=require('../../src/device_management/contract/control-controller-vectors.json').cases;
const sample=name=>structuredClone(vectors.find(item=>item.name===name).value);
(async()=>{
 const ui=path.resolve(__dirname,'..'),port=await freePort(),device='a'.repeat(32),host='b'.repeat(32),contract='Wsprry-Control/1';
 let php,proxy,browser,client,profile,failure,advertised=true,localMode=false,failSecond=false,holdReview=false,heldReview=false,releaseReview,lost=false,rejectSave=false,failReadback=false,receipt=null;
 const calls=[],receipts=new Map(),context=sample('paired Pi context'),settings=sample('Pi closed target-settings');
 context.capabilities.push({...control.controllerPiDescriptors['pi-scheduling'],resource:'pi-scheduling',read:true,write:true,activation:'next_occurrence',maximum_bytes:32768});
 context.capabilities.push({...control.controllerPiDescriptors.stop,resource:'stop',read:false,write:true,activation:'immediate',maximum_bytes:32768});
 context.target.device_id=device;context.binding.device_id=device;context.target.name='Workshop Pi';context.capabilities[0].write=true;context.capabilities[0].activation='next_occurrence';Object.assign(context.capabilities[0],control.controllerPiDescriptors['pi-config']);
 assert(control.validControllerDocument({contract,schema:'targets',targets:[context.target]},'targets'));
 assert(control.validControllerDocument(context,'target-context'));
 settings.saved.configuration.Operation["Transmit Backend"]="rp1-gpclk";
  settings.saved.configuration.WSPR['Grid Square']='em18Ig';
  settings.saved.scheduling.solar.location.locator='FN42AB';
 settings.saved.scheduling.solar.day.cw_base_hz='14097000.12345678';
 settings.binding=structuredClone(context.binding);settings.capability_revision=context.capability_revision;settings.revision=context.configuration_revision;
 const second=structuredClone(context);second.target.device_id=second.binding.device_id='c'.repeat(32);second.target.name='Second site Pi';const other=structuredClone(settings);other.binding=structuredClone(second.binding);
 let inventory=[context.target,second.target];const peers=new Map([[device,{context,settings}],['c'.repeat(32),{context:second,settings:other}]]);let revision=0;
 try{
  php=spawnFixtureChild('php',['-S',`127.0.0.1:${port}`,'-t','data','tests/browser_fixture_router.php'],{cwd:ui});await waitForSpawn(php);await waitForPhp(php,`http://127.0.0.1:${port}/index.php?page=config`,'Pi editor templates');
  proxy=http.createServer(async(request,response)=>{
   const route=new URL(request.url,'http://fixture').pathname;
   const reply=(body,status=200,headers={})=>{response.writeHead(status,{'Content-Type':'application/json','Cache-Control':'no-store',...headers});response.end(JSON.stringify(body));};
   if(route==='/api/control/v1/targets'){reply({contract,schema:'targets',targets:advertised?inventory:[]});return;}
   if(route.endsWith('/host/readiness')){const value=sample('P209 native recovery readiness');value.device_id=localMode?device:host;value.role=localMode?'transmitter':'controller-only';value.state='ready';value.recovery_editable=false;reply(value);return;}
   if(route.endsWith('/host/management-session')){reply({contract,schema:'controller-browser-session'},200,{'X-WsprryPi-CSRF':'f'.repeat(64)});return;}
   const chosen=peers.get(route.split('/')[5]);
   if(chosen){
    const {context,settings}=chosen,device=context.binding.device_id;
    calls.push({method:request.method,route});
    if(route.endsWith('/context')){if(failSecond&&device==='c'.repeat(32)){reply({contract,schema:'target-error',error:{code:'transport_unavailable',retryable:true}},503);return;}reply(context);return;}
    if(request.method==='GET'){
     if(failReadback&&receipt&&route.endsWith('/settings')){
      reply({contract,schema:'target-error',error:{code:'transport_unavailable',retryable:true}},503);return;
     }
     if(holdReview&&route.endsWith('/settings')){holdReview=false;heldReview=true;releaseReview=()=>reply(settings,200,{'X-WsprryPi-Readback-Revision':'9'.repeat(64)});return;}
     if(route.endsWith('/status')){const value=sample('Pi closed conservative status');value.binding=structuredClone(context.binding);value.revision=settings.revision;value.solar_enabled=settings.saved.scheduling.solar.enabled;value.execution_owner=device;value.destination_id=device;reply(value);return;}
     reply(route.includes('/operations/')?receipts.get(route.split('/').at(-1)):settings,200,{'X-WsprryPi-Readback-Revision':'9'.repeat(64)});return;
    }
    let raw='';for await(const part of request)raw+=part;const body=JSON.parse(raw);assert.equal(body.binding.device_id,device);
    receipt={contract,schema:'target-operation',binding:body.binding,operation_id:body.operation_id,request_digest:'c'.repeat(64),revision:String(++revision).padStart(64,'0'),state:'committed',error:null};
    if(['earlier-committed','earlier-rejected'].includes(rejectSave)){
     const id='9'.repeat(32);
     const earlier={...receipt,operation_id:id};
     if(rejectSave==='earlier-rejected')Object.assign(earlier,{state:'rejected',revision:null,error:{code:'candidate_invalid',retryable:false}});
     receipts.set(id,earlier);
     reply({contract,schema:'target-error',error:{code:'recovery_required',retryable:false}},503,
       {Location:'/api/control/v1/targets/'+device+'/operations/'+id,'X-WsprryPi-Recovery-Resource':'settings'});
     return;
    }
    if(rejectSave==='direct'){
     reply({contract,schema:'target-error',error:{code:'candidate_invalid',retryable:false}},400);
     return;
    }
    if(rejectSave){
     receipt={...receipt,state:'rejected',revision:null,error:{code:'candidate_invalid',retryable:false}};
     receipts.set(receipt.operation_id,structuredClone(receipt));
     if(lost)reply({contract,schema:'target-error',error:{code:'transport_unavailable',retryable:true}},503);
     else reply(receipt);
     return;
    }
    if(body.candidate)settings.saved=structuredClone(body.candidate);
    settings.revision=receipt.revision;context.configuration_revision=receipt.revision;settings.candidate_digest=String(revision+10).padStart(64,'0');
    if(route.endsWith('/stop')){receipt.revision='e'.repeat(64);settings.saved.configuration.Operation.Transmit=false;settings.revision=receipt.revision;context.configuration_revision=receipt.revision;}
    receipts.set(receipt.operation_id,structuredClone(receipt));
    if(lost){reply({contract,schema:'target-error',error:{code:'transport_unavailable',retryable:true}},503);return;}
    reply(receipt);return;
   }
   const upstream=http.request({hostname:'127.0.0.1',port,path:request.url,method:request.method,headers:request.headers},other=>{response.writeHead(other.statusCode,other.headers);other.pipe(response);});upstream.on('error',()=>response.destroy());request.pipe(upstream);
  });await new Promise(resolve=>proxy.listen(0,'127.0.0.1',resolve));
  profile=createBrowserProfile();({browser,client}=await launchBrowser({executable:process.env.CHROME_BIN||(process.platform==='darwin'?'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome':'chromium'),args:['--headless','--no-sandbox','--disable-gpu','--disable-background-networking','about:blank'],profile,timeoutMs:60000}));
  const run=expression=>client.evaluate(expression);
  const captureState=async(scene,anchor,widths=[390])=>{const output=path.resolve(ui,'../build/phase7-scheduling-ui');fs.mkdirSync(output,{recursive:true});for(const theme of ['light','dark'])for(const width of widths){await client.send('Emulation.setDeviceMetricsOverride',{width,height:1100,deviceScaleFactor:1,mobile:width<768});await run(`document.documentElement.setAttribute('data-bs-theme',${JSON.stringify(theme)});document.querySelector(${JSON.stringify(anchor)}).scrollIntoView({behavior:'instant'});window.scrollBy(0,-120)`);await client.settleRendering();assert(await run('document.documentElement.scrollWidth<=innerWidth'));const shot=await client.send('Page.captureScreenshot',{format:'png'});fs.writeFileSync(path.join(output,`${scene}-${theme}-${width}.png`),Buffer.from(shot.data,'base64'));}};

  await client.send('Page.navigate',{url:`http://127.0.0.1:${proxy.address().port}/index.php?page=config`});
  await waitFor(()=>run("document.readyState==='complete'&&!!window.PiTargetEditors&&!!document.querySelector('#setup-device option[value=\"pi:'+ 'a'.repeat(32)+'\"]')"),'paired Pi Device choice');
  await waitFor(()=>run("!document.getElementById('setup-device').disabled"),'unlocked Device');
  await run("document.getElementById('setup-device').value='pi:'+'a'.repeat(32);document.getElementById('setup-device').dispatchEvent(new Event('change'))");
  await waitFor(()=>run("!document.getElementById('setup-pi-workspace').hidden&&PiTargetEditors.state&&!PiTargetEditors.state.paused&&document.querySelector('#pi-target-fields label')"),'native Pi saved editor');
  assert.equal(calls.filter(call=>call.method!=='GET').length,0,'Selection and reads never save');
  await run("document.getElementById('scheduling-tab').click()");
  await waitFor(()=>run("window.SchedulingEditor?.state&&!SchedulingEditor.state.paused&&document.querySelector('#schedule-fields fieldset')&&!document.getElementById('setup-scheduling').hidden"),'Scheduling read');
  assert.deepEqual(await run("[...document.querySelectorAll('#configTabs [role=tab]')].map(n=>n.textContent.trim())"),['Signal Setup','Scheduling','Transmitter','Device I/O','Fleet','Insights']);
  assert.equal(await run("document.getElementById('setup-device').closest('form,[role=tablist]')"),null);
  const writeCount=()=>calls.filter(v=>v.method!=='GET').length;
  assert.equal(await run("document.querySelector('#schedule-fields fieldset').disabled"),false);
  assert.equal(await run("document.getElementById('schedule-enabled')"),null);
  assert.equal(writeCount(),0,'Preparing enable never sends an action');
  const field=async(label,value)=>run(`(()=>{const l=[...document.querySelectorAll('#schedule-fields label')].find(n=>n.textContent===${JSON.stringify(label)});const n=document.getElementById(l.htmlFor);if(n.type==='checkbox')n.checked=${JSON.stringify(value)};else n.value=${JSON.stringify(value)};n.dispatchEvent(new Event(n.type==='checkbox'?'change':'input',{bubbles:true}));})()`);
  assert(await run("document.getElementById('schedule-periods').hidden && document.getElementById('schedule-actions').hidden && document.getElementById('schedule-basic').checkVisibility()"));
  assert(await run("document.querySelector('#schedule-fields [role=switch]').getAttribute('aria-controls')==='schedule-periods'"));
  await captureState('basic','#setup-scheduling',[1440,390]);
  await field('Advanced Scheduling',true);
  await field('Advanced Scheduling',false);
  assert.equal(await run('SchedulingEditor.state.changed'),false,'A stale stored locator alone must not dirty the schedule');
  await field('Advanced Scheduling',true);
  assert(await run("!document.getElementById('schedule-periods').hidden && document.getElementById('schedule-basic').hidden"));
  assert(await run("!document.getElementById('schedule-fields').textContent.includes('Station Grid Locator') && document.getElementById('schedule-description').textContent.includes('grid locator in Station Setup')"));
  assert(await run("document.getElementById('schedule-periods').textContent.includes('All periods are off')"));
  const periodHeadings=()=>run("[...document.querySelectorAll('#schedule-periods details > summary')].map(s=>s.textContent)");
  assert.deepEqual(await periodHeadings(),['Day: Disabled','Night: Disabled','Morning Gray Line: Disabled','Evening Gray Line: Disabled']);
  const toggleGrayLines=()=>run("document.querySelectorAll('#schedule-periods details:nth-last-of-type(-n+2) input[type=checkbox]').forEach(input=>input.click())");
  await toggleGrayLines();
  assert.deepEqual(await periodHeadings(),['Day: Disabled','Night: Disabled','Morning Gray Line: Enabled','Evening Gray Line: Enabled']);
  await run("document.getElementById('schedule-preview').click()");
  assert(await run("document.getElementById('schedule-preview-result').textContent.includes('Morning Gray Line, Evening Gray Line')"));
  await toggleGrayLines();
  await run("document.querySelector('#schedule-fields details').open=true");await field('Allow transmissions',true);
  assert.deepEqual(await periodHeadings(),['Day: Enabled','Night: Disabled','Morning Gray Line: Disabled','Evening Gray Line: Disabled']);
  await field('WSPR Frequencies','20');
  assert(await run("document.querySelector('#schedule-fields input[aria-invalid=true]').value==='20' && document.getElementById('schedule-save').disabled"));
  await captureState('dial-error','#schedule-fields input[aria-invalid=true]',[1440,390]);
  await field('Allow transmissions',false);
  assert(await run("document.querySelector('#schedule-fields input[aria-invalid=true]').checkVisibility() && document.getElementById('schedule-feedback').innerText.includes('Day WSPR Frequencies')"));
  await field('WSPR Frequencies','0 20m 40m 30m 14095600');
  assert(await run("!document.getElementById('schedule-save').disabled"));
  await field('Allow transmissions',true);
  await field('WSPR Frequencies','20m');
  assert(await run("!document.getElementById('schedule-save').disabled"));
  for(const bad of ['20@5H','20m@28','20m@5X','40m@5@6','0.5Hz']){
   await field('WSPR Frequencies',bad);
   assert(await run("document.getElementById('schedule-save').disabled"),bad);
  }
  await field('WSPR Frequencies','');
  assert(await run("!document.getElementById('schedule-save').disabled"),'Blank period inherits Signal Setup');
  const pins='20m@5H, 40m@6L 0 14.0956MHz@7';
  await field('WSPR Frequencies',pins);
  assert(await run("!document.getElementById('schedule-save').disabled"));
  async function checkMode(mode){
   const wspr=mode==='WSPR';
   assert.equal(await run("document.getElementById('schedule-signal-mode').innerText"),'Signal Setup mode: '+mode);
   const labels=await run("[...document.querySelectorAll('#schedule-periods label')].map(l=>l.textContent)");
   for(const [label,count] of [['WSPR Frequencies',wspr?4:0],['WSPR Frequency Profile',wspr?4:0],['CW Base Frequency (Hz)',wspr?0:4],['Sun’s Lower Angle (°)',2]])
    assert.equal(labels.filter(v=>v===label).length,count,mode+' '+label);
  }
  await checkMode('WSPR');
  assert(await run("document.querySelector('#schedule-fields details select').checkVisibility()"));
  const selectedMode=()=>run("document.querySelector('#schedule-summary [data-schedule-mode]')?.checkVisibility() && document.querySelector('#schedule-summary [data-schedule-mode]').textContent");
  assert.equal(await selectedMode(),'Advanced (unsaved changes)');
  assert(await run("document.getElementById('schedule-observation').textContent.includes('Last confirmed scheduleBasic')"));
  await captureState('draft-mode','#schedule-status',[1440,390]);
  await captureState('day','#schedule-periods',[1440,390]);
  assert.equal(await run("document.getElementById('schedule-enable')"),null,'No separate schedule permission');
  await run("document.getElementById('schedule-preview').click()");assert.equal(writeCount(),0,'Review draft is read-only');
  assert(await run("document.getElementById('schedule-preview-result').textContent.includes('EM18IG')"));
  assert.equal(await run("document.getElementById('schedule-save').disabled"),false);
  failReadback=true;
  await run("document.getElementById('schedule-save').click()");
  await waitFor(()=>run("SchedulingEditor.state.paused && !SchedulingEditor.state.pending && !document.getElementById('schedule-read').disabled && document.getElementById('schedule-feedback').innerText.includes('Schedule saved. Select Refresh')"),'confirmed save survives failed readback');
  assert(await run("document.getElementById('schedule-read').checkVisibility() && document.getElementById('schedule-save').disabled && !document.getElementById('schedule-status').checkVisibility()"));
  const readCount=()=>calls.filter(call=>call.method==='GET'&&call.route.endsWith('/settings')).length;
  const priorReads=readCount();
  await run("document.getElementById('schedule-read').click()");
  await waitFor(()=>readCount()>priorReads,'repeat failed read');
  await waitFor(()=>run("!document.getElementById('schedule-read').disabled"),'repeat read settled');
  assert(await run("document.getElementById('schedule-feedback').innerText.includes('Schedule saved.') && !document.getElementById('schedule-discard').checkVisibility() && !document.getElementById('schedule-preview-result').checkVisibility()"));
  await captureState('confirmed-read-failed','#schedule-feedback',[1440,390]);
  failReadback=false;
  await run("document.getElementById('schedule-read').click()");
  await waitFor(()=>run("!document.getElementById('schedule-fields').inert"),'saved policy readback');
  assert.equal(writeCount(),1);assert.equal(settings.saved.scheduling.enabled,undefined);
  assert.equal(settings.saved.scheduling.solar.enabled,true);
  assert.equal(settings.saved.scheduling.solar.day.wspr_override.Frequency,pins);
  assert.equal(settings.saved.scheduling.solar.location.locator,'EM18IG');
  assert.equal(settings.saved.scheduling.solar.day.cw_base_hz,'14097000.12345678','WSPR saves retain CW precision');
  assert.equal(await run("Array.from(document.querySelectorAll('#schedule-fields label')).find(l=>l.textContent==='WSPR Frequencies').control.value"),pins);
  assert.equal(await selectedMode(),'Advanced');
  assert(await run("document.getElementById('schedule-observation').textContent.includes('Last confirmed scheduleAdvanced')"));
  await run("document.getElementById('radio-tab').click()");
  await waitFor(()=>run("document.querySelector('[data-pi-section=WSPR] input') && [...document.querySelectorAll('[data-pi-section=WSPR] label')].some(label=>label.textContent==='Frequency' && label.control.disabled && label.parentElement.textContent.includes('Advanced Scheduling'))"),'Paired station frequencies locked');
  settings.saved.scheduling.solar.enabled=false;
  settings.revision=context.configuration_revision='4'.repeat(64);
  await run("document.getElementById('pi-target-refresh').click()");
  await waitFor(()=>run("[...document.querySelectorAll('[data-pi-section=WSPR] label')].some(label=>label.textContent==='Frequency' && !label.control.disabled && !label.parentElement.textContent.includes('Advanced Scheduling'))"),'Fresh paired read supersedes cached scheduling mode');
  const pairedFrequency=value=>run(`(()=>{const f=[...document.querySelectorAll('[data-pi-section=WSPR] label')].find(l=>l.textContent==='Frequency').control;f.value=${JSON.stringify(value)};f.dispatchEvent(new Event('input',{bubbles:true}));return f.getAttribute('aria-invalid')})()`);
  assert.equal(await pairedFrequency('8m@5H'),'true');
  const pairedPreference=enabled=>run(`(()=>{
    const dial=document.querySelector('[aria-label="8m preset or frequency in Hz"]');
    const toggle=dial.parentElement.querySelector('input[type=checkbox]');
    toggle.checked=${enabled};toggle.dispatchEvent(new Event('change',{bubbles:true}));
    if(toggle.checked){dial.value='40680000';dial.dispatchEvent(new Event('input',{bubbles:true}));}
    const field=[...document.querySelectorAll('[data-pi-section=WSPR] label')].find(l=>l.textContent==='Frequency').control;
    return [field.value,field.getAttribute('aria-invalid')];
  })()`);
  assert.deepEqual(await pairedPreference(true),['8m@5H','false']);
  assert.deepEqual(await pairedPreference(false),['8m@5H','true']);
  assert.equal(await pairedFrequency('20'),'true');
  await captureState('paired-frequency-error','[data-pi-section=WSPR] input[aria-invalid=true]',[1440,390]);
  assert.equal(await pairedFrequency(pins),'false');
  assert.equal(await pairedFrequency(settings.saved.configuration.WSPR.Frequency),'false');
  settings.saved.scheduling.solar.enabled=true;
  settings.revision=context.configuration_revision='5'.repeat(64);
  await run("document.getElementById('scheduling-tab').click()");
  await waitFor(()=>run("!document.getElementById('schedule-fields').inert && SchedulingEditor.state && !SchedulingEditor.state.paused"),'Paired schedule restored');
  await field('WSPR Frequencies','40m');lost=true;await run("document.getElementById('schedule-save').click()");
  await waitFor(()=>run("SchedulingEditor.state.pending&&!document.getElementById('schedule-check').disabled"),'lost policy save response');
  assert.equal(await selectedMode(),'Advanced (save unconfirmed)');
  assert(await run("!document.querySelector('#schedule-status details').checkVisibility() && !document.getElementById('schedule-hold').checkVisibility() && document.getElementById('schedule-summary').innerText.indexOf('Transmit')<0"));
  assert.equal(writeCount(),2);assert.equal(settings.saved.scheduling.enabled,undefined);
  assert(await run("document.getElementById('schedule-feedback').innerText.includes('Check save status')"));
  await captureState('unconfirmed','#schedule-status',[1440,390]);
  await run("document.getElementById('schedule-read-review').click()");
  await waitFor(()=>run("!document.getElementById('schedule-confirm-review').disabled"),'full current recovery policy');
  const review=await run("document.getElementById('schedule-review-values').textContent");
  for(const expected of ['Signal Setup mode: WSPR',settings.revision,'14097000.12345678','elevation [-6, 6)','band preferences','profile existing_common','saved shift 500 Hz','inherits: 14096900','Retained raw entries'])assert(review.includes(expected),'Recovery includes '+expected);
  assert.equal(writeCount(),2,'Recovery read never sends the retained draft');
  await captureState('recovery','#schedule-review-values');
  holdReview=true;await run("document.getElementById('schedule-read-review').click()");await waitFor(()=>heldReview,'held recovery read');
  await run("document.getElementById('setup-device').value='pi:'+'c'.repeat(32);document.getElementById('setup-device').dispatchEvent(new Event('change'))");await waitFor(()=>run("SchedulingEditor.state?.device==='"+'c'.repeat(32)+"'&&!SchedulingEditor.state.paused"),'away during recovery');
  await run("document.getElementById('setup-device').value='pi:'+'a'.repeat(32);document.getElementById('setup-device').dispatchEvent(new Event('change'))");await waitFor(()=>run("SchedulingEditor.state?.device==='"+device+"'"),'returned during recovery');
  releaseReview();await waitFor(()=>run("!document.getElementById('schedule-read-review').disabled"),'retired read completion');
  assert.equal(await run("document.getElementById('schedule-confirm-review').disabled"),true,'Retired epoch cannot authorize review');assert.equal(await run("document.getElementById('schedule-review-values').textContent"),'');
  await run("document.getElementById('schedule-check').click()");
  await waitFor(()=>run("!SchedulingEditor.state.pending&&!SchedulingEditor.state.paused"),'exact enable receipt recovery');
  await waitFor(()=>run("!document.getElementById('schedule-fields').inert && document.querySelector('#schedule-status details').checkVisibility()"),'station details restored after receipt');
  assert.equal(await selectedMode(),'Advanced');
  assert.equal(writeCount(),2,'Receipt checking never resends enable');lost=false;
  // A retired ordinary read must not enable an unseen new saved candidate.
  await waitFor(()=>run("!document.getElementById('schedule-read').disabled&&!document.getElementById('pi-target-refresh').disabled"),'both target editors settled before ordinary-read race');
  settings.saved.configuration.WSPR['Grid Square']='FN31PR';settings.saved.scheduling.solar.morning.lower_mdeg=-5500;settings.revision=context.configuration_revision='f'.repeat(64);settings.candidate_digest='a'.repeat(64);
  heldReview=false;holdReview=true;await run("document.getElementById('schedule-read').click()");await waitFor(()=>heldReview,'held ordinary scheduling read');
  await run("document.getElementById('setup-device').value='pi:'+'c'.repeat(32);document.getElementById('setup-device').dispatchEvent(new Event('change'))");await waitFor(()=>run("SchedulingEditor.state?.device==='"+'c'.repeat(32)+"'&&!SchedulingEditor.state.paused"),'away during ordinary read');
  await run("document.getElementById('setup-device').value='pi:'+'a'.repeat(32);document.getElementById('setup-device').dispatchEvent(new Event('change'))");await waitFor(()=>run("SchedulingEditor.state?.device==='"+device+"'"),'return during ordinary read');releaseReview();
  await waitFor(()=>run("!document.getElementById('schedule-read').disabled"),'retired ordinary read completion');
  assert.equal(await run("SchedulingEditor.state.paused&&document.getElementById('schedule-fields').inert&&document.getElementById('schedule-save').disabled"),true,'Unseen saved policy never grants editing or enable');
  await run("document.getElementById('schedule-read').click()");await waitFor(()=>run("!SchedulingEditor.state.paused&&!document.getElementById('schedule-fields').inert"),'explicit fresh policy read');
  assert.equal(await run("(()=>{const l=[...document.querySelectorAll('#schedule-fields label')].find(n=>n.textContent==='Sun’s Lower Angle (°)');return document.getElementById(l.htmlFor).value})()"),'-5.5','Fresh read presents the actual new policy');assert.equal(writeCount(),2);
  const periods=['day','night','morning','evening'];
  const retainedLists=periods.map(name=>structuredClone(settings.saved.scheduling.solar[name].wspr_override));
  for(const [mode,rev] of [['FSKCW','1'],['DFCW','2'],['QRSS','3']]){
   settings.saved.configuration.Operation.Mode=mode;
   settings.revision=context.configuration_revision=rev.repeat(64);
   await run("document.getElementById('schedule-read').click()");
   await waitFor(()=>run(`!document.getElementById('schedule-read').disabled && document.getElementById('schedule-signal-mode')?.textContent.endsWith('${mode}')`),'refresh '+mode);
   await checkMode(mode);
   await run("document.querySelector('#schedule-fields details').open=true");
   assert.equal(await run("document.querySelector('#schedule-fields details input[type=text]').value"),'14097000.12345678');
   await captureState('mode-'+mode,'#schedule-periods',[1440,390]);
  }
  await field('CW Base Frequency (Hz)','14097000.1234567891');
  assert(await run("document.querySelector('#schedule-fields .scheduling-field-error')?.textContent.includes('nine decimal places')"));
  await field('CW Base Frequency (Hz)','14097000.123456789');
  assert.equal(await run("document.querySelectorAll('#schedule-fields input[aria-invalid=true]').length"),0);
  await field('CW Base Frequency (Hz)','NaN');await field('Allow transmissions',false);
  const select=async id=>{await run(`document.getElementById('setup-device').value='pi:'+${JSON.stringify(id)};document.getElementById('setup-device').dispatchEvent(new Event('change'))`);await waitFor(()=>run(`SchedulingEditor.state?.device===${JSON.stringify(id)}&&!SchedulingEditor.state.paused`),'target scheduling context');};
  assert.equal(await run("document.querySelector('#schedule-fields input[aria-invalid=true]')?.value"),'NaN');
  assert.equal(await run("document.querySelector('#schedule-fields input[aria-invalid=true]').closest('details').open"),true);
  assert.equal(await run("document.querySelector('#schedule-fields input[aria-invalid=true]').getAttribute('aria-describedby').includes('-error')"),true);
  assert(await run("document.querySelector('#schedule-fields input[aria-invalid=true]').matches(':enabled')"),'Repair invalid entries without turning a period back on');
  await field('Advanced Scheduling',false);
  assert(await run("document.getElementById('schedule-periods').hidden && document.getElementById('schedule-save').disabled && document.getElementById('schedule-feedback').textContent.includes('back on')"));
  await field('Advanced Scheduling',true);
  await captureState('invalid','#schedule-fields input[aria-invalid=true]');
  failSecond=true;await run("document.getElementById('setup-device').value='pi:'+'c'.repeat(32);document.getElementById('setup-device').dispatchEvent(new Event('change'))");
  await waitFor(()=>run("SchedulingEditor.state?.device==='"+'c'.repeat(32)+"'&&SchedulingEditor.state.paused&&document.getElementById('schedule-feedback').textContent.includes('unconfirmed')"),'failed new target read');
  assert.equal(await run("document.getElementById('schedule-summary').textContent"),'');
  assert.equal(await run("document.getElementById('schedule-enabled')"),null,'No separate schedule switch');
  assert.equal(await run("document.getElementById('schedule-review-values').textContent"),'');
  await captureState('failed-target','#setup-scheduling');
  other.saved.configuration.WSPR['Grid Square']='ZZ99';
  other.saved.scheduling.solar.enabled=true;
  failSecond=false;await run("document.getElementById('schedule-read').click()");await waitFor(()=>run('!SchedulingEditor.state.paused'),'second target read recovery');
  await select('c'.repeat(32));await checkMode('WSPR');assert.equal(other.saved.scheduling.enabled,undefined);assert.equal(writeCount(),2);
  await run("document.getElementById('schedule-preview').click()");
  assert.equal(await run("document.getElementById('schedule-preview-result').textContent"),
   'Enter a valid grid locator in Station Setup before the Pi can use this schedule.',
   'The second station cannot inherit the first station grid or its old schedule location');
  // Even when the parsed draft is clean, an invalid raw entry must survive a conflict.
  await field('Sun’s Lower Angle (°)','!');
  await field('Advanced Scheduling',false);
  other.saved.scheduling.solar.enabled=false;
  other.revision=second.configuration_revision='6'.repeat(64);
  other.saved.scheduling.solar.morning.lower_mdeg=-4500;
  await run("document.getElementById('schedule-read').click()");
  await waitFor(()=>run("SchedulingEditor.state.paused && document.getElementById('schedule-feedback').textContent.includes('Saved values changed')"),'raw draft conflict');
  failSecond=true;
  await run("window.confirm=()=>true; document.getElementById('schedule-discard').click()");
  await waitFor(()=>run("!document.getElementById('schedule-discard').disabled && document.getElementById('schedule-feedback').textContent.includes('unconfirmed')"),'failed discard read');
  assert(await run("SchedulingEditor.state.changed && document.querySelector('#schedule-fields input[aria-invalid=true]').value==='!'"));
  failSecond=false;
  await run("document.getElementById('schedule-discard').click()");
  await waitFor(()=>run("!SchedulingEditor.state.changed && !SchedulingEditor.state.paused && document.getElementById('schedule-actions').hidden"),'confirmed discard');
  assert(await run("[...document.querySelectorAll('#schedule-fields label')].find(l=>l.textContent==='Sun’s Lower Angle (°)').control.value==='-4.5'"));
  assert.equal(writeCount(),2);
  await select(device);
  assert.equal(await run("(()=>{const l=[...document.querySelectorAll('#schedule-fields label')].find(n=>n.textContent==='CW Base Frequency (Hz)');return document.getElementById(l.htmlFor).value})()"),'NaN','Invalid typed draft survives target switches');
  assert.equal(await run("document.getElementById('schedule-save').disabled"),true);
  await field('CW Base Frequency (Hz)','1');
  assert(await run("document.querySelector('#schedule-fields details fieldset').checkVisibility()"),'A valid first digit must not hide the rest of the edit');
  await field('CW Base Frequency (Hz)','14097001.12345678');
  const output=path.resolve(ui,'../build/phase7-scheduling-ui');fs.mkdirSync(output,{recursive:true});
  for(const theme of ['light','dark'])for(const width of [1440,390,320]){
   await client.send('Emulation.setDeviceMetricsOverride',{width,height:1100,deviceScaleFactor:1,mobile:width<768});
   await run(`document.documentElement.setAttribute('data-bs-theme',${JSON.stringify(theme)});document.getElementById('setup-scheduling').scrollIntoView({behavior:'instant'});window.scrollBy({top:-120,behavior:'instant'})`);await client.settleRendering();
   assert.equal(await run('document.documentElement.scrollWidth<=innerWidth'),true,'Scheduling page overflow');
   const shot=await client.send('Page.captureScreenshot',{format:'png'});fs.writeFileSync(path.join(output,`scheduling-${theme}-${width}.png`),Buffer.from(shot.data,'base64'));
  }
  // Full document captures include the selector, tab order, fields and actions.
  for(const theme of ['light','dark'])for(const width of [1440,390]){
   await client.send('Emulation.setDeviceMetricsOverride',{width,height:1100,deviceScaleFactor:1,mobile:width<768});
   await run(`document.documentElement.setAttribute('data-bs-theme',${JSON.stringify(theme)});document.querySelectorAll('#schedule-fields details').forEach(n=>n.open=true);window.scrollTo(0,0)`);await client.settleRendering();
   const height=await run('document.documentElement.scrollHeight');
   const shot=await client.send('Page.captureScreenshot',{format:'png',captureBeyondViewport:true,clip:{x:0,y:0,width,height,scale:1}});fs.writeFileSync(path.join(output,`full-${theme}-${width}.png`),Buffer.from(shot.data,'base64'));
  }
  await run("document.querySelector('#schedule-fields input').focus()");
  await client.send('Input.dispatchKeyEvent',{type:'keyDown',key:'Tab',code:'Tab',windowsVirtualKeyCode:9});await client.send('Input.dispatchKeyEvent',{type:'keyUp',key:'Tab',code:'Tab',windowsVirtualKeyCode:9});
  assert.equal(await run("document.activeElement.closest('#schedule-fields')!==null"),true,'Keyboard reaches enabled policy controls');
  lost=true;await run("document.getElementById('schedule-save').click()");await waitFor(()=>run("SchedulingEditor.state.pending&&!document.getElementById('schedule-check').disabled"),'retained unknown policy save');const earlierOperation=receipt.operation_id;assert.equal(writeCount(),3);lost=false;
  assert.deepEqual(periods.map(name=>settings.saved.scheduling.solar[name].wspr_override),retainedLists,'CW edits retain WSPR pins, profile and preferences');
  assert.equal(settings.saved.scheduling.solar.day.cw_base_hz,'14097001.12345678');
  inventory=[second.target];await waitFor(()=>run(`SchedulingEditor.state.paused&&document.querySelector('#setup-device option[value="pi:${device}"]')?.textContent.includes('unavailable Pi')`),'source withdrawal reflected in Device inventory',10000);assert.equal(await run("document.getElementById('schedule-fields').inert&&document.getElementById('schedule-save').disabled"),true,'Withdrawal immediately disables semantic editing');
  await select('c'.repeat(32));assert.equal(await run(`!!document.querySelector('#setup-device option[value="pi:${device}"]')`),true,'Scheduling-only retained target stays selectable');
  const earlierTargetRequests=calls.filter(v=>v.route.includes('/targets/'+device+'/')).length;
  await run("document.getElementById('setup-device').value='pi:'+'a'.repeat(32);document.getElementById('setup-device').dispatchEvent(new Event('change'))");await waitFor(()=>run("SchedulingEditor.state?.device==='"+device+"'&&SchedulingEditor.state.paused&&SchedulingEditor.state.pending"),'read-only retained scheduling target');
  assert.equal(calls.filter(v=>v.route.includes('/targets/'+device+'/')).length,earlierTargetRequests,'Selecting withdrawn retained target never negotiates');assert.equal(writeCount(),3);
  assert.equal(await run("document.getElementById('schedule-fields').inert&&document.getElementById('schedule-save').disabled"),true);
  assert.equal(await run("(()=>{const l=[...document.querySelectorAll('#schedule-fields label')].find(n=>n.textContent==='Sun’s Lower Angle (°)');return document.getElementById(l.htmlFor).value})()"),'-5.5','Unavailable target retains its own entries');
  await captureState('retained-unavailable','#setup-scheduling');
  const lookups=calls.filter(v=>v.route.endsWith('/operations/'+earlierOperation)).length;await run("document.getElementById('schedule-check').click()");await waitFor(()=>calls.filter(v=>v.route.endsWith('/operations/'+earlierOperation)).length===lookups+1,'same retained operation identity');assert.equal(writeCount(),3,'Explicit lookup never resends the retained save');
  await waitFor(()=>run("!document.getElementById('schedule-check').disabled"),'retained check settled');

  // Reload in a distinct local-host session, using the identical editor and
  // requiring the local null-authorization contract rather than paired access.
  localMode=true;advertised=true;inventory=[context.target,second.target];context.authorization=null;
  await finishFixture({client,browser,profile});client=browser=profile=null;
  profile=createBrowserProfile();({browser,client}=await launchBrowser({executable:process.env.CHROME_BIN||(process.platform==='darwin'?'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome':'chromium'),args:['--headless','--no-sandbox','--disable-gpu','--disable-background-networking','about:blank'],profile,timeoutMs:60000}));
  await client.send('Page.navigate',{url:`http://127.0.0.1:${proxy.address().port}/index.php?page=config`});
  await waitFor(()=>run("document.readyState==='complete'&&window.ControllerMode?.transmitter&&window.SetupTargets?.localSelected&&!document.getElementById('scheduling-tab').disabled"),'verified local host with Scheduling available');
  await waitFor(()=>run("document.getElementById('frequencies').disabled && document.getElementById('frequencies-hint').textContent.includes('Advanced Scheduling')"),'Saved schedule locks frequencies before opening Scheduling');
  await run("document.getElementById('scheduling-tab').click()");
  await waitFor(()=>run("SchedulingEditor.state?.device==='"+device+"'&&!SchedulingEditor.state.paused&&!!document.querySelector('#schedule-fields fieldset')"),'local Scheduling same controls');
  assert.equal(await run("document.getElementById('schedule-identity').textContent.includes('local Pi')"),true);
  assert(await run("document.getElementById('frequencies').disabled && document.getElementById('frequencies-hint').textContent.includes('Advanced Scheduling')"));
  await checkMode('QRSS');
  assert.equal(await run("document.querySelector('#schedule-fields details input[type=text]').value"),'14097001.12345678');
  let beforeLocal=writeCount();assert.equal(await run("document.getElementById('schedule-enabled')"),null);await field('Advanced Scheduling',false);await run("document.getElementById('schedule-preview').click()");assert.equal(writeCount(),beforeLocal,'Local drafts and review never save');
  assert.equal(await run(`document.querySelectorAll('#setup-device option[value="pi:${device}"]').length`),0,'This Pi never acquires a paired alias');
  assert(await run("!document.getElementById('frequencies').disabled && document.getElementById('schedule-periods').hidden && !document.getElementById('schedule-save').hidden"));
  assert(await run(`wsprFrequencyError('20m@17H','rp1-gpclk',{},true).includes('GPIO17') &&
    !wsprFrequencyError('20m@17H','rp1-gpclk',{},false) &&
    !wsprFrequencyError('20m@17H','gpio',{},true) &&
    wsprFrequencyError('1552','rp1-gpclk',{}).includes('below')`));
  assert(await run(`['gpio','rp1-gpclk','si5351'].every(backend=>
    ['20','40Hz','0.03kHz','20m@28','8m','5m',', ,'].every(v=>!!wsprFrequencyError(v,backend,{})) &&
    ['20m@0L','40m@27H','60m:wrc15@5','14095600','0','8m@7','5m'].every(v=>!wsprFrequencyError(v,backend,{'8m':40680000,'5m':60000000})))`));
  assert(await run(`(()=>{const f=document.getElementById('frequencies'),old=f.value;
   f.value='20';const rejected=!validateFrequencies()&&f.validationMessage.includes('20 Hz');
   f.value=${JSON.stringify(pins)};const valid=validateFrequencies();f.value=old;validateFrequencies();return rejected&&valid;})()`));
  const previous=structuredClone(settings.saved);
  await run("document.getElementById('schedule-save').click()");
  await waitFor(()=>run("!document.getElementById('schedule-fields').inert && document.getElementById('schedule-actions').hidden"),'Basic Scheduling saved');
  assert.equal(writeCount(),beforeLocal+1);
  previous.scheduling.solar.enabled=false;
  assert.deepEqual(settings.saved,previous,'Switching to Basic preserves the station settings and all period values');
  beforeLocal=writeCount();
  assert(await run("!document.getElementById('frequencies-hint').textContent.includes('Advanced Scheduling') && document.getElementById('frequencies-hint').textContent.includes('20m')"));
  await field('Advanced Scheduling',true);
  assert(await run("document.getElementById('frequencies').disabled && !document.getElementById('schedule-periods').hidden"));
  assert.equal(await selectedMode(),'Advanced (unsaved changes)');
  rejectSave='direct';failReadback=true;
  await run("document.getElementById('schedule-save').click()");
  await waitFor(()=>run("SchedulingEditor.state.paused && !SchedulingEditor.state.pending && document.getElementById('schedule-feedback').innerText.includes('resume editing') && !document.getElementById('schedule-read').disabled"),'failed verification retains the draft read-only');
  assert.equal(writeCount(),++beforeLocal);
  failReadback=false;
  await run("document.getElementById('schedule-read').click()");
  await waitFor(()=>run("!document.getElementById('schedule-save').disabled"),'same draft after verification failure');
  await run("document.getElementById('schedule-save').click()");
  await waitFor(()=>run("!SchedulingEditor.state.paused && !document.getElementById('schedule-fields').inert && document.getElementById('schedule-feedback').innerText.includes('rejected') && !document.getElementById('schedule-save').disabled && !document.getElementById('schedule-preview').disabled"),'400 retains editable draft');
  assert.equal(await selectedMode(),'Advanced (unsaved changes)');
  assert.equal(writeCount(),++beforeLocal);
  rejectSave=true;
  await run("document.getElementById('schedule-save').click()");
  await waitFor(()=>run("!SchedulingEditor.state.paused && document.getElementById('schedule-feedback').innerText.includes('rejected') && !document.getElementById('schedule-read').disabled"),'explicit rejection with refresh available');
  rejectSave=false;
  assert.equal(settings.saved.scheduling.solar.enabled,false);
  await run("document.getElementById('schedule-read').click()");
  await waitFor(()=>run("!document.getElementById('schedule-fields').inert"),'draft restored after rejected save');
  assert.equal(await selectedMode(),'Advanced (unsaved changes)');
  beforeLocal++;
  assert.equal(writeCount(),beforeLocal);
  rejectSave=true;lost=true;
  await run("document.getElementById('schedule-save').click()");
  await waitFor(()=>run("SchedulingEditor.state.pending && !document.getElementById('schedule-check').disabled"),'lost rejection');
  rejectSave=false;lost=false;
  await run("document.getElementById('schedule-check').click()");
  await waitFor(()=>run("!SchedulingEditor.state.pending && !SchedulingEditor.state.paused && document.getElementById('schedule-feedback').innerText.includes('rejected') && !document.getElementById('schedule-read').disabled"),'recovered rejection');
  await run("document.getElementById('schedule-read').click()");
  await waitFor(()=>run("!document.getElementById('schedule-fields').inert"),'draft after recovered rejection');
  assert.equal(await selectedMode(),'Advanced (unsaved changes)');
  beforeLocal++;
  assert.equal(writeCount(),beforeLocal);
  // A receipt for a previous request must never confirm this unsent draft.
  for(const state of ['committed','rejected']){
   rejectSave='earlier-'+state;
   await run("document.getElementById('schedule-save').click()");
   await waitFor(()=>run("SchedulingEditor.state.pending&&!document.getElementById('schedule-check').disabled"),'earlier operation');
   await run("document.getElementById('schedule-check').click()");
   await waitFor(()=>run("!document.getElementById('schedule-check').disabled"),'earlier receipt settled');
   assert(await run("SchedulingEditor.state.pending&&SchedulingEditor.state.changed&&document.getElementById('schedule-feedback').innerText.includes('Compare settings')"),state);
   if(state==='rejected'){
    settings.saved.scheduling.solar.day.wspr_override.Frequency='30m@6L';
    settings.revision=context.configuration_revision='d'.repeat(64);
   }
   await run("document.getElementById('schedule-read-review').click()");
   await waitFor(()=>run("!document.getElementById('schedule-confirm-review').disabled"),'comparison ready');
   await run("document.getElementById('schedule-confirm-review').click()");
   if(state==='rejected'){
    await waitFor(()=>run("!SchedulingEditor.state.pending&&SchedulingEditor.state.paused&&!document.getElementById('schedule-discard').disabled"),'changed hidden list blocks stale save');
    assert(await run("document.getElementById('schedule-save').disabled && document.getElementById('schedule-discard').checkVisibility()"));
    await run("window.confirm=()=>true;document.getElementById('schedule-discard').click()");
    await waitFor(()=>run("!document.getElementById('schedule-fields').inert&&!SchedulingEditor.state.changed"),'fresh settings after explicit discard');
    await field('Advanced Scheduling',true);
   }
   await waitFor(()=>run("!SchedulingEditor.state.pending&&!document.getElementById('schedule-save').disabled"),'earlier receipt retired');
   assert.equal(writeCount(),++beforeLocal);
  }
  rejectSave=false;
  // A concurrent saved policy must not replace this tab's unsaved policy on readback.
  await field('Sun’s Lower Angle (°)','-4');
  await run("document.querySelector('#schedule-fields details').open=true");
  await field('Allow transmissions',true);
  assert(await run("document.querySelector('#schedule-fields details input[type=text]').matches(':enabled') && document.querySelector('#schedule-fields details input[type=text]').checkVisibility()"));
  await field('CW Base Frequency (Hz)','14097002.12345678');
  settings.saved.configuration.Operation.Mode='WSPR';
  settings.saved.configuration.WSPR['Grid Square']='FN42AB';
  settings.revision=context.configuration_revision='7'.repeat(64);
  settings.candidate_digest='8'.repeat(64);
  await run("document.getElementById('schedule-read').click()");
  await waitFor(()=>run("SchedulingEditor.state.paused&&document.getElementById('schedule-feedback').textContent.includes('Saved values changed')"),'local schedule conflict');
  assert(await run("document.getElementById('schedule-save').disabled"));
  assert.equal(await run("(()=>{const label=[...document.querySelectorAll('#schedule-fields label')].find(n=>n.textContent==='Sun’s Lower Angle (°)');return document.getElementById(label.htmlFor).value})()"),'-4');
  assert.equal(settings.saved.configuration.WSPR['Grid Square'],'FN42AB');
  assert.equal(await run("document.getElementById('schedule-signal-mode').textContent"),'Draft mode · QRSS');
  assert.equal(await run("document.querySelector('#schedule-fields details input[type=text]').value"),'14097002.12345678');
  assert.equal(writeCount(),beforeLocal);
  // One snapshot remains <=64; lifetime churn must not evict retained drafts
  // or leave the old target editable when the bounded editor cache is full.
  const churn=[];
  for(let i=0;i<65;i++){const id=(i+1).toString(16).padStart(32,'0'),ctx=structuredClone(context),value=structuredClone(settings);ctx.target.device_id=ctx.binding.device_id=id;ctx.target.name='Churn Pi '+i;ctx.authorization=sample('paired Pi context').authorization;value.binding=structuredClone(ctx.binding);value.saved.scheduling.solar.location.locator='EM18IG';peers.set(id,{context:ctx,settings:value});churn.push(ctx.target);}
  const chooseChurn=async target=>{
   await run(`document.getElementById('setup-device').value='pi:'+${JSON.stringify(target.device_id)};document.getElementById('setup-device').dispatchEvent(new Event('change'))`);
  };
  inventory=[context.target,...churn.slice(0,63)];
  await waitFor(()=>run(`!!document.querySelector('#setup-device option[value="pi:${churn[62].device_id}"]')`),'snapshot-valid churn inventory');
  for(const target of churn.slice(0,63)){
   await chooseChurn(target);
   const id=JSON.stringify(target.device_id);
   // The client resumes after reading settings. The form becomes editable after the status read.
   await waitFor(()=>run(`SchedulingEditor.state?.device===${id}&&!SchedulingEditor.state.paused&&PiTargetEditors.state?.device===${id}&&!PiTargetEditors.state.paused&&document.querySelector('#schedule-fields:not([inert]) fieldset:enabled')!==null`),'editable scheduling form for '+target.device_id);
   await field('Sun’s Lower Angle (°)','-4');
  }
  const retained=await run('SchedulingEditor.retainedTargets().length');assert.equal(retained,64);
  inventory=[context.target,...churn.slice(1,64)];await waitFor(()=>run(`!!document.querySelector('#setup-device option[value="pi:${churn[63].device_id}"]')`),'next churn snapshot');await chooseChurn(churn[63]);
  await waitFor(()=>run("SchedulingEditor.state===null&&document.getElementById('schedule-feedback').textContent.includes('draft limit reached')"),'graceful Scheduling capacity');
  await waitFor(()=>run(`PiTargetEditors.state?.device===${JSON.stringify(churn[63].device_id)}&&!PiTargetEditors.state.paused`),'native cache reaches64');
  inventory=[context.target,...churn.slice(2)];await waitFor(()=>run(`!!document.querySelector('#setup-device option[value="pi:${churn[64].device_id}"]')`),'native capacity snapshot');await chooseChurn(churn[64]);
  await waitFor(()=>run("SchedulingEditor.state===null&&PiTargetEditors.state===null&&document.getElementById('pi-target-feedback').textContent.includes('draft limit reached')"),'graceful shared cache capacity');
  assert.equal(await run("document.getElementById('schedule-fields').children.length===0&&document.getElementById('schedule-read').disabled&&document.getElementById('schedule-save').disabled"),true);
  await captureState('capacity','#setup-scheduling');
  for(const tab of ['radio-tab','transmitter-hardware-tab','pi-hardware-tab']){await run(`document.getElementById('${tab}').click()`);assert.equal(await run("document.getElementById('pi-target-fields').children.length===0&&document.getElementById('pi-target-save').disabled&&document.getElementById('pi-target-stop').disabled"),true,'No old target fields/actions exposed across native tabs');}
  await run("document.getElementById('radio-tab').click()");await captureState('native-capacity','#setup-pi-workspace',[1440,390]);
  assert.equal(await run('SchedulingEditor.retainedTargets().length'),retained,'All retained work survives shared cache exhaustion');assert.equal(writeCount(),beforeLocal);
  await run("document.getElementById('scheduling-tab').click()");await chooseChurn(churn[2]);await waitFor(()=>run(`SchedulingEditor.state?.device===${JSON.stringify(churn[2].device_id)}&&!SchedulingEditor.state.paused`),'retained shared target recovery');
  assert.equal(await run("(()=>{const l=[...document.querySelectorAll('#schedule-fields label')].find(n=>n.textContent==='Sun’s Lower Angle (°)');return document.getElementById(l.htmlFor).value})()"),'-4','The original retained draft is recoverable');assert.equal(writeCount(),beforeLocal);
  console.log('PASS Scheduling: mode-specific WSPR, QRSS, FSKCW and DFCW fields, inactive override retention, local/paired contract client, selected two-Pi drafts, schedule save and readback, lost save receipt recovery, invalid retained inputs, semantic withdrawal, 64-entry churn capacity with retained drafts, preview without writes and desktop/mobile light/dark renders');
 }catch(error){failure=error;if(client)try{console.error(await client.evaluate("({feedback:document.getElementById('schedule-feedback')?.textContent,state:window.SchedulingEditor?.state,fields:document.getElementById('schedule-fields')?.textContent})"));}catch(_){}}
 await finishFixture({failure,client,browser,php,profile,cleanups:[async()=>{if(proxy)await closeServer(proxy);} ]});
})().catch(error=>{console.error(error);process.exitCode=1;});
