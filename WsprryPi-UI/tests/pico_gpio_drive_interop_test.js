// Actual protected Pi -> engineering TLS / authenticated Consumer-Radio -> Pico.
'use strict';
const controlRequest=require('./control_pair_request.js');
const assert=require('node:assert/strict'),path=require('node:path'),readline=require('node:readline'),{spawnFixtureChild:spawn,finishChildren}=require('./browser_fixture_process.js');
if(!process.argv[2])throw Error('Usage: node pico_gpio_drive_interop_test.js BUILD_DIRECTORY');
const {driveCases}=require('./gpio_drive_pair_cases.js');
const build=path.resolve(process.argv[2]);
function lines(child){const queue=[],waiters=[];readline.createInterface({input:child.stdout}).on('line',l=>waiters.length?waiters.shift()(l):queue.push(l));return()=>queue.length?Promise.resolve(queue.shift()):new Promise((resolve,reject)=>{const t=setTimeout(()=>reject(Error(`stage=gpio-pair-reply; expected=complete response line; child_exit=${child.exitCode}; child_signal=${child.signalCode}; hang_guard=30000ms`)),30000);waiters.push(l=>{clearTimeout(t);resolve(l);});});}
(async()=>{for(const carrier of process.argv.includes('--engineering-only')?['engineering']:['engineering','station','ap']){
 let server,client,primary;
 try{
  let readServer;
  if(carrier==='engineering'){server=spawn(path.join(build,'pico_tls_server'),['0','a','settings'],{stdio:['pipe','pipe','inherit']});readServer=lines(server);assert.match(await readServer(),/^READY /);}
  client=spawn(path.join(build,carrier==='engineering'?'pico_management_config_client':'consumer_interop'),carrier==='engineering'?[path.join(build,'credentials-v3')]:['--stdio',carrier],{stdio:['pipe','pipe','inherit']});const next=lines(client);if(carrier!=='engineering')assert.match(await next(),/^READY /);
  const call=async r=>{r=controlRequest(r);client.stdin.write(JSON.stringify(r)+'\n');return JSON.parse(await next());};
  const get=resource=>call({method:'GET',path:'/api/control/v1/member/'+resource});
  const post=(resource,body,revision)=>call({method:resource==='gpio-drive'?'PUT':'POST',path:'/api/control/v1/member/'+resource,body:JSON.stringify(body),revision});
  const connect=()=>call({method:'POST',path:'/api/control/v1/member/management',body:JSON.stringify(carrier==='engineering'?{action:'engineering_mtls'}:{action:'connect',carrier:carrier==='ap'?'consumer_ap':'consumer_station',host:carrier==='ap'?'192.168.4.1':'192.168.1.53',password:'test-password'})});
  const selection=await connect();
  assert.equal(selection.status,200,carrier+': '+JSON.stringify(selection));
  if(process.env.WSPRRYPI_INTEROP_TRACE)console.error(carrier,selection,await get('management'));
  const initial=await get('gpio-drive');
  assert.equal(initial.status,200,JSON.stringify(initial));const target=initial.body.target;
  assert.equal(initial.body.boot_active,carrier==='engineering'?4:12,'saved engineering setting versus fresh consumer boot default');
  await driveCases(call);
  for(const drive of [2,4,8,12]){
   const before=await get('gpio-drive');const written=await post('gpio-drive',{schema:'gpio-drive',target,gpio_drive_ma:drive},before.etag);
   assert.equal(written.status,200,JSON.stringify(written));assert.equal(written.body.saved,drive);assert.equal(written.body.pad_readback,null);
   const settings=await get('configuration');assert.equal(settings.status,200,JSON.stringify(settings));assert.equal(settings.body.config.gpio_drive_ma,drive);
   const unrelated=await post('configuration',{schema:'pico-settings',target,operation:'save',config:{expires_utc_s:0}},settings.etag);assert.equal(unrelated.status,200,JSON.stringify(unrelated));
   const after=await get('gpio-drive');assert.equal(after.body.saved,drive);assert.equal(after.body.boot_active,initial.body.boot_active);
   const bad=await post('gpio-drive',{schema:'gpio-drive',target,gpio_drive_ma:6},after.etag);assert.equal(bad.status,400,JSON.stringify(bad));
  }
  const draftRead=await get('gpio-drive-progress');assert.equal(draftRead.status,200,JSON.stringify(draftRead));
  const draftWrite=await call({method:'PUT',path:'/api/control/v1/member/gpio-drive-progress',revision:draftRead.etag,
    body:JSON.stringify({contract:'Wsprry-Control/1',schema:'progress',target,request_id:'4'.repeat(32),fields:{gpio_drive_ma:8}})});
  assert.equal(draftWrite.status,200,JSON.stringify(draftWrite));
  const freshDraft=await get('gpio-drive-progress');assert.equal(freshDraft.status,200,JSON.stringify(freshDraft));
  const applied=await call({method:'POST',path:'/api/control/v1/member/gpio-drive-progress',revision:freshDraft.etag,
    body:JSON.stringify({contract:'Wsprry-Control/1',schema:'progress',target,application:{draft_revision:freshDraft.body.draft_revision,domain:'drive'}})});
  assert.equal(applied.status,200,JSON.stringify(applied));assert.equal((await get('gpio-drive')).body.saved,8);
  const a=await get('gpio-drive');await call({control:'drop_mutation_reply'});
  const dropped=await post('gpio-drive',{schema:'gpio-drive',target,gpio_drive_ma:4},a.etag);assert.notEqual(dropped.status,200);
  let reconciled=await get('gpio-drive');
  if(carrier!=='engineering'){assert.notEqual(reconciled.status,200);await call({control:'expire'});const reconnected=await connect();assert.equal(reconnected.status,200,JSON.stringify(reconnected));reconciled=await get('gpio-drive');}
  assert.equal(reconciled.status,200,JSON.stringify(reconciled));assert.equal(reconciled.body.saved,4);assert.equal(reconciled.body.pending_restart,true);
  console.log(carrier+': all strengths, settings updates, invalid mutation and lost-reply reconciliation passed through actual protected runtime/carrier/Pico services');
 }catch(error){primary=error;}finally{await finishChildren({failure:primary,children:[client,server]});}
}})().catch(e=>{console.error(e);process.exitCode=1;});
