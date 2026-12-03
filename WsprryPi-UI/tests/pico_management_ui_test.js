// SPDX-License-Identifier: MIT
'use strict';
const assert = require('node:assert/strict');
const {browser,response,context,config} = require('./pico_management_fixture.js');
const {schedules,changes} = require('../data/pico-management.js');
(async()=>{
  const {stationHint}=require('../data/pico-management.js');
  const fs=require('node:fs'),path=require('node:path');
  const view=fs.readFileSync(path.join(__dirname,'../data/views/pico-target-settings.php'),'utf8');
  assert(view.includes(stationHint(null)));
  assert(!stationHint(null).includes('Type 1 station writes only'));
  assert.match(stationHint('application'),/automatically selects WSPR Type 1, 2 or 3/);
  for(const name of ['callsign','locator','power']) assert.match(view,new RegExp('id="pico-member-'+name+'"[^>]*aria-describedby="pico-member-station-hint [^"]*"'));

  // No observation or draft exists on first load, including availability loss.
  const element=()=>({value:'',disabled:false,textContent:'',options:[],listeners:{},setAttribute(){},addEventListener(name,fn){this.listeners[name]=fn;}});
  const driveStatus=element();
  const drive=require('../data/gpio-drive.js').create({select:element(),read:element(),save:element(),discard:element(),status:driveStatus,
    exchange:async()=>({revision:'"drive-1"',data:{schema:'gpio-drive',target:{scope:'member',device_id:'a'.repeat(32),boot_id:'1'.repeat(32)},saved:4,boot_active:4,pad_readback:4,pending_restart:false,application_error:null,rf_gp:0,execution_engine:'pio',storage_healthy:true}})});
  drive.invalidate();assert.match(driveStatus.textContent,/has not been read/);assert.doesNotMatch(driveStatus.textContent,/changed|preserved/);
  drive.setAvailability(true);drive.setAvailability(false);assert.match(driveStatus.textContent,/has not been read/);
  drive.setAvailability(true);await drive.load();drive.invalidate();assert.match(driveStatus.textContent,/Target or saved revision changed/);

  assert.deepEqual(schedules(''), []);
  assert.throws(()=>schedules('121 0'));
  assert.deepEqual(changes(config,{enabled:false,station:config.station,wifi:config.wifi,schedules:config.schedules,expires_utc_s:0}),{});
  let fail=false, reboot=false;
  const b=browser(r=>fail ? response({error:{code:'revision_conflict'}},412) : response({...context(),reboot_required:reboot}));
  await b.click('pico-remote-load');
  assert.equal(b.networkReads.length,1,'Wi-Fi state loads automatically with the confirmed connection');
  assert.match(b.element('pico-network-feedback').textContent,/Wi-Fi: enabled/);
  assert.equal(b.element('pico-remote-callsign').value,'AA0NT');
  await b.click('pico-remote-save'); assert.equal(b.requests.length,1);
  b.element('pico-remote-callsign').value='K1ABC';
  await b.click('pico-remote-save');
  assert.equal(b.requests.at(-1).method,'POST');
  assert.equal(b.requests.at(-1).url,'/api/control/v1/member/configuration');
  assert.deepEqual(b.requests.at(-1).body.config,{station:{callsign:'K1ABC'}});
  assert.match(b.element('pico-management-feedback').textContent,/without a restart/);
  b.element('pico-remote-password').value='private-draft'; fail=true;
  await b.click('pico-remote-save');
  assert.match(b.element('pico-management-feedback').textContent,/changed elsewhere/);
  assert.equal(b.element('pico-remote-password').value,'private-draft');
  assert(b.element('pico-remote-save').disabled);
  const count=b.requests.length; await b.click('pico-remote-save'); assert.equal(b.requests.length,count);
  fail=false; await b.click('pico-remote-load');
  assert.equal(b.element('pico-remote-callsign').value,'K1ABC');
  assert.equal(b.element('pico-remote-password').value,'private-draft');
  assert.match(b.element('pico-remote-callsign-hint').textContent,/Saved: AA0NT/);
  assert.match(b.element('pico-management-feedback').textContent,/draft and password entry are preserved/);
  const beforeReview=b.requests.length;b.root.confirm=()=>false;await b.click('pico-schedules-save');assert.equal(b.requests.length,beforeReview);b.root.confirm=()=>true;
  reboot=true; await b.click('pico-schedules-save');
  assert.equal(b.element('pico-remote-password').value,'private-draft');
  assert.deepEqual(Object.keys(b.requests.at(-1).body.config),['schedules']);
  assert.match(b.element('pico-management-feedback').textContent,/require a Pico restart/);
  await b.click('pico-remote-save'); assert.equal(b.element('pico-remote-password').value,'');
  let disconnected=false;
  const loss=browser(()=>{ if(disconnected) throw new Error('network failure'); return response(context()); });
  await loss.click('pico-remote-load'); loss.element('pico-remote-ssid').value='changed'; disconnected=true;
  await loss.click('pico-remote-save'); assert(loss.element('pico-remote-save').disabled);
  assert.equal(loss.element('pico-remote-ssid').value,'changed');
  assert.equal(loss.requests.filter(r=>r.method==='POST').length,1);
  disconnected=false; await loss.click('pico-remote-load');
  assert.equal(loss.element('pico-remote-ssid').value,'changed');
  const login = browser(r => r.url.endsWith('/member/management')
    ? response({connected:true,carrier:'consumer_station',device_id:'a'.repeat(32),boot_id:'1'.repeat(32),generation:'1'})
    : response(context()));
  await new Promise(resolve=>setImmediate(resolve));
  login.root.DeviceCatalogUi.read = () => ({Transport:'network_plain'});
  login.root.PicoManagement.setAvailability(false, true);
  login.element('pico-management-carrier').value = 'consumer_station';
  login.element('pico-management-host').value = '192.168.1.53';
  login.element('pico-management-password').value = 'test-password';
  await login.click('pico-management-connect');
  assert.equal(login.requests[0].url, '/api/control/v1/member/management');
  assert.equal(login.requests[0].body.password, 'test-password');
  assert.equal(login.element('pico-management-password').value, '');
  assert(!login.element('pico-remote-load').disabled);
  assert(login.element('pico-remote-save').disabled);
  assert.match(login.element('pico-management-connection-feedback').textContent, /authenticated/);
  await login.click('pico-remote-load');
  assert(!login.element('pico-remote-save').disabled);
  const occupied = browser(() => response({error:{code:'radio_session_busy'}},409));
  await new Promise(resolve=>setImmediate(resolve));
  occupied.element('pico-management-carrier').value='consumer_ap';
  occupied.element('pico-management-host').value='192.168.4.1';
  occupied.element('pico-management-password').value='test-password';
  await occupied.click('pico-management-connect');
  occupied.root.PicoManagement.setAvailability(true,true);
  assert(occupied.element('pico-remote-load').disabled);
  assert.match(occupied.element('pico-management-connection-feedback').textContent,/did not close/);
  assert.equal(occupied.requests.length,1);
  for(const [code,status,message] of [['radio_session_capacity',409,/three Pico radio sessions/],['radio_login_pending',409,/30 seconds/],['radio_login_rate_limited',429,/one second/]]) {
    const limited=browser(()=>response({error:{code}},status));await new Promise(resolve=>setImmediate(resolve));
    limited.element('pico-management-carrier').value='consumer_station';limited.element('pico-management-host').value='192.168.1.53';limited.element('pico-management-password').value='test-password';
    await limited.click('pico-management-connect');assert.match(limited.element('pico-management-connection-feedback').textContent,message);
    assert.equal(limited.requests.length,1);assert.equal(limited.element('pico-management-password').value,'');
  }
  const recovery=browser(r=>r.body?.action==='inspect_logins' ? response({schema:'consumer-recovery/1',device_id:'a'.repeat(32),boot_id:'1'.repeat(32),generation:'3',authority:'192.168.1.53',interface:'station',proof_ms:5000,selection_id:'f'.repeat(32),sessions:[{selector:'b'.repeat(32),state:'active'}]}) : response({retired:true,present:true}));
  await new Promise(resolve=>setImmediate(resolve));recovery.element('pico-management-carrier').value='consumer_station';recovery.element('pico-management-host').value='192.168.1.53';
  await recovery.click('pico-management-inspect');recovery.element('pico-management-target').value='b'.repeat(32);recovery.element('pico-management-password').value='test-password';
  recovery.root.confirm=()=>false;const n=recovery.requests.length;await recovery.click('pico-management-retire');assert.equal(recovery.requests.length,n);
  recovery.root.confirm=()=>true;await recovery.click('pico-management-retire');assert.equal(recovery.requests.at(-1).body.action,'retire_login');assert.equal(recovery.requests.at(-1).body.scope.boot_id,'1'.repeat(32));assert.equal(recovery.element('pico-management-password').value,'');
  const nativeLoss=browser(()=>{throw new Error('UI reply lost');});await new Promise(resolve=>setImmediate(resolve));
  nativeLoss.element('pico-management-carrier').value='consumer_station';nativeLoss.element('pico-management-host').value='192.168.1.53';nativeLoss.element('pico-management-password').value='test-password';
  await nativeLoss.click('pico-management-connect');nativeLoss.root.managementState={carrier:'consumer_station',host:'192.168.1.53',connected:true,selection_id:'f'.repeat(32),session:null};
  await nativeLoss.click('pico-management-state');assert.equal(nativeLoss.requests.filter(r=>r.body?.action==='connect').length,1);assert.equal(nativeLoss.element('pico-management-connect').disabled,true);assert.equal(nativeLoss.element('pico-remote-load').disabled,false);
  console.log('Pico settings producer, partial edits, no-change, drafts, conflict/readback, password and restart feedback passed');
})().catch(error=>{console.error(error);process.exitCode=1;});
