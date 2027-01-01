// SPDX-License-Identifier: MIT
// Actual UI producer -> Pi browser/coordinator/HTTPS -> exact Pico API/journal.
'use strict';
const controlRequest=require('./control_pair_request.js');
const assert=require('node:assert/strict'), path=require('node:path');
const crypto=require('node:crypto'), readline=require('node:readline');
const {spawnFixtureChild:spawn,finishChildren}=require('./browser_fixture_process.js');
const {browser,response}=require('./pico_management_fixture.js');
const [build]=process.argv.slice(2);
function lines(process) {
  const queued=[], waiting=[];
  readline.createInterface({input:process.stdout}).on('line',line=>waiting.length?waiting.shift()(line):queued.push(line));
  return ()=>queued.length?Promise.resolve(queued.shift()):new Promise((resolve,reject)=>{
    const timer=setTimeout(()=>reject(Error(`stage=configuration-pair-reply; expected=complete response line; child_exit=${process.exitCode}; child_signal=${process.signalCode}; hang_guard=45000ms`)),45000);
    waiting.push(line=>{clearTimeout(timer);resolve(line);});
  });
}

(async()=>{
  let server,client,primary;
  try {
    server=spawn(path.join(build,'pico_tls_server'),['0','a','settings'],{stdio:['pipe','pipe','inherit']});
    const serverLine=lines(server); assert.match(await serverLine(),/^READY /);
    client=spawn(path.join(build,'pico_management_config_client'),[path.join(build,'credentials-v3')],{stdio:['pipe','pipe','inherit']});
    const clientLine=lines(client), calls=[];
    const call=async request=>{request=controlRequest(request);
      client.stdin.write(JSON.stringify(request)+'\n');
      const result=JSON.parse(await clientLine()); calls.push({request,result}); return result;
    };
    const control=async command=>{server.stdin.write(command+'\n');return serverLine();};
    const dump=async()=>JSON.parse((await control('DUMP')).replace(/^DUMP /,''));
    const exchange=async r=>{
      const result=await call({method:r.method,path:r.url,body:r.body?JSON.stringify(r.body):'',revision:r.headers?.['If-Match']||'',member_context:r.headers?.['X-WsprryPi-Member-Context']||'',headers:r.headers||{}});
      return response(result.body,result.status,result.etag);
    };
    const original=await dump(); assert(original.healthy);
    assert.equal(original.config.wspr_dial_frequency_hz,3568600);
    // Discovery must read current resources without mutating saved settings.
    const resourcesBrowser=browser(exchange);
    await resourcesBrowser.click('pico-member-load');
    const resources=calls.at(-1).result;
    await resourcesBrowser.click('pico-usb-progress-load');
    const progressSupport=calls.at(-1).result;
    assert.equal(progressSupport.status,200,JSON.stringify(progressSupport));
    assert.equal(resources.status,200,JSON.stringify(resources));assert.equal(resources.body.application.schema,'application');
    assert.equal(resources.exchanges.filter(e=>e.method!=='GET').length,0);
    assert.deepEqual(await dump(),original,'resource discovery must not mutate the member');
    assert.equal(resources.status,200,JSON.stringify(resources));
    assert.equal(resources.body.schema,'member-resources');
    assert.match(resourcesBrowser.element('pico-member-recurrence').textContent,/WSPR dial 3568600 Hz/);
    assert.equal(resources.body.application.recurrence.schedule_dial_frequency_nhz,'3568600000000000');
    assert.equal(resources.body.application.hardware.saved.rf_gp,28);
    assert.equal(resources.body.application.hardware.active.rf_gp,28);
    assert(!resourcesBrowser.element('pico-member-station-save').disabled);
    assert(resourcesBrowser.element('pico-member-hardware-save').disabled,'preview is required before save');
    const b=browser(exchange);
    await b.click('pico-remote-load');
    const context=calls.at(-1).result; assert.equal(context.status,200,JSON.stringify(context.body));
    assert.equal(context.body.update_strategy,'merge');
    const loaded=structuredClone(context.body.config);
    b.element('pico-remote-callsign').value='W1AW';
    await b.click('pico-remote-save');
    const saved=calls.at(-1).result; assert.equal(saved.status,200);
    const mutations=saved.exchanges.filter(e=>e.method!=='GET'); assert.equal(mutations.length,1);
    const wire=mutations[0], payload=JSON.parse(wire.body);
    assert.equal(wire.method,'POST'); assert.equal(wire.resource,'config/update');
    assert.deepEqual(payload.config,{station:{callsign:'W1AW'}}); assert.equal(payload.target.device_id,'a'.repeat(32));
    let persisted=await dump(); assert.equal(persisted.config.station.callsign,'W1AW');
    assert.equal(persisted.cursor,original.cursor); assert.equal(persisted.password_sha256,original.password_sha256);
    // DUMP is the unchanged sparse private storage projection; canonical wire
    // readback explicitly includes default amplifier polarity. Preserve stored pins.
    assert.deepEqual(persisted.config.pins,original.config.pins);
    assert.equal(loaded.pins.amplifier_active_high,true);
    // Schedule-only writes preserve unrelated operator drafts and settings.
    b.element('pico-remote-password').value='explicit-new-password';
    b.element('pico-remote-ssid').value='draft-network';
    b.element('pico-remote-schedules').value='240 0';
    await b.click('pico-schedules-save'); assert.equal(calls.at(-1).result.status,200);
    const scheduleWrite=calls.at(-1).result.exchanges.filter(e=>e.method!=='GET')[0];
    assert.equal(scheduleWrite.resource,'config/update');assert.deepEqual(JSON.parse(scheduleWrite.body).config,{schedules:[{period_s:240,phase_s:0}]});
    assert.equal(b.element('pico-remote-password').value,'explicit-new-password');
    persisted=await dump(); assert.equal(persisted.config.wifi.ssid,original.config.wifi.ssid);
    assert.deepEqual(persisted.config.schedules,[{period_s:240,phase_s:0}]);
    // Explicit credential/Wi-Fi/expiry changes are one compatible save.
    b.element('pico-remote-expiry').value='1900000000';
    await b.click('pico-remote-save'); assert.equal(calls.at(-1).result.status,200);
    assert.equal(b.element('pico-remote-password').value,'');
    persisted=await dump(); assert.equal(persisted.config.wifi.ssid,'draft-network');
    assert.equal(persisted.config.expires_utc_s,1900000000);
    assert.equal(persisted.password_sha256,crypto.createHash('sha256').update('explicit-new-password').digest('hex'));
    // Commit the time server before explicitly enabling the applied profile.
    b.element('pico-remote-ntp').value='192.0.2.2';
    await b.click('pico-remote-save');
    assert.equal(calls.at(-1).result.status,200);
    assert.equal((await dump()).config.enabled,false);
    for (const enabled of [true,false]) {
      b.element('pico-remote-enabled').checked=enabled;
      b.element('pico-remote-ntp').value=enabled?'192.0.2.2':loaded.wifi.ntp_ipv4;
      await b.click('pico-remote-save');
      const edited=calls.at(-1).result; assert.equal(edited.status,200,JSON.stringify(edited));
      assert.equal((await dump()).config.wspr_dial_frequency_hz,3568600,'ordinary saves preserve independent standalone WSPR dial');
      assert.equal(edited.exchanges.filter(e=>e.method!=='GET').length,1);
      persisted=await dump(); assert.equal(persisted.config.enabled,enabled);
      assert.equal(persisted.config.wifi.ntp_ipv4,enabled?'192.0.2.2':loaded.wifi.ntp_ipv4);
      assert.equal(persisted.cursor,original.cursor);
    }
    // Host-target and stale writers reject before any outbound mutation.
    const fresh=await call({method:'GET',path:'/api/control/v1/member/configuration'});
    const body={schema:'pico-settings',target:fresh.body.target,operation:'save',config:{expires_utc_s:0}};
    let result=await call({method:'POST',path:'/api/control/v1/member/configuration',body:JSON.stringify({...body,target:{...body.target,device_id:'b'.repeat(32)}}),revision:fresh.etag});
    assert.equal(result.status,409); assert.equal(result.exchanges.filter(e=>e.method!=='GET').length,0);
    await call({method:'GET',path:'/api/control/v1/member/configuration'});
    result=await call({method:'POST',path:'/api/control/v1/member/configuration',body:JSON.stringify(body),revision:fresh.etag}); assert.equal(result.status,200);
    result=await call({method:'POST',path:'/api/control/v1/member/configuration',body:JSON.stringify(body),revision:fresh.etag}); assert.equal(result.status,412);
    {
      const current=await call({method:'GET',path:'/api/control/v1/member/configuration'});
      const reset={...body,target:current.body.target,config:{allow_unqualified_frequency:false,allow_non_amateur_frequency:false,pins:{...loaded.pins,rf_gp:2}}};
      result=await call({method:'POST',path:'/api/control/v1/member/configuration',body:JSON.stringify(reset),revision:current.etag}); assert.equal(result.status,200);
      const resetState=await dump(); assert(!resetState.config.allow_unqualified_frequency&&!resetState.config.allow_non_amateur_frequency);
      const pending=await call({method:'GET',path:'/api/control/v1/member/configuration'});
      assert.equal(pending.body.application.hardware.pending_restart,true);
      assert.equal(pending.body.application.hardware.saved.rf_gp,2);
      assert.equal(pending.body.application.hardware.active.rf_gp,28);
      const a=await call({method:'GET',path:'/api/control/v1/member/configuration'});
      const b=await call({method:'POST',path:'/api/control/v1/member/configuration',body:JSON.stringify({...body,config:{expires_utc_s:1900000000}}),revision:a.etag});
      assert.equal(b.status,200);
      const back=await call({method:'POST',path:'/api/control/v1/member/configuration',body:JSON.stringify(body),revision:b.etag});
      assert.equal(back.status,200);
      const aba=await call({method:'POST',path:'/api/control/v1/member/configuration',body:JSON.stringify(body),revision:a.etag});
      assert.equal(aba.status,412); assert.equal(aba.exchanges.filter(e=>e.method!=='GET').length,0);
    }
    // Actual Pico commit followed by a deliberately discarded client reply.
    await b.click('pico-remote-load'); b.element('pico-remote-callsign').value='K2ABC';
    b.element('pico-remote-password').value='retained-password-draft';
    await call({control:'drop_mutation_reply'});
    await b.click('pico-remote-save');
    assert.notEqual(calls.at(-1).result.status,200);
    assert.equal(calls.at(-1).result.exchanges.filter(e=>e.method!=='GET').length,1);
    assert(b.element('pico-remote-save').disabled);
    assert.equal(b.element('pico-remote-password').value,'retained-password-draft');
    assert.equal((await dump()).config.station.callsign,'K2ABC');
    const count=calls.length; await b.click('pico-remote-save'); assert.equal(calls.length,count);
    await b.click('pico-remote-load'); assert.equal(b.element('pico-remote-callsign').value,'K2ABC');
    assert.equal(b.element('pico-remote-password').value,'retained-password-draft');
    assert.match(b.element('pico-management-feedback').textContent,/draft and password entry are preserved/);
    // Physical flash is replaced only by this test's deterministic RAM adapter.
    assert.equal(await control('FAIL'),'ACK');
    const before=await dump(); b.element('pico-remote-callsign').value='K3ABC';
    await b.click('pico-remote-save'); assert.equal(calls.at(-1).result.status,503);
    const after=await dump(); assert.deepEqual(after.config,before.config); assert.equal(after.cursor,before.cursor);
    console.log(`Current sources: actual UI/protected routing/runtime/HTTPS/Pico resources and journal preservation, resets, revisions and ambiguous saves passed`);
  } catch(error){primary=error;} finally {await finishChildren({failure:primary,children:[client,server]});}
})().catch(error=>{console.error(error);process.exitCode=1;});
