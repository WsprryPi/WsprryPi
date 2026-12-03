"use strict";

const { waitForPhp, createBrowserProfile, freePort, waitFor, launchBrowser, finishFixture, spawnFixtureChild, waitForSpawn, childDiagnostic } = require("./browser_harness.js");
// SPDX-License-Identifier: MIT
// Hardware-free rendered Pico network workflow with mocked HTTP responses.

const assert = require("node:assert/strict");
const http = require("node:http");
const path = require("node:path");

const UI_ROOT = path.resolve(__dirname, "..");


async function main() {
    let page;
    const fs = require('node:fs');
    const phpPort = await freePort();
    const url = `${process.env.WSPRRYPI_UI_FIXTURE_URL || `http://127.0.0.1:${phpPort}/`}index.php?page=config&setup_tab=%23fleet-pane`;
    const profileDir = createBrowserProfile();
    const output = path.resolve(UI_ROOT, '../src/build/management-network/ui');
    fs.mkdirSync(output, { recursive: true });
    const captureScreenshots = process.env.WSPRRYPI_UI_CAPTURE !== '0';
    const resourceBuild=path.dirname(output);
    const resourceFixtures={
        loaded:JSON.parse(fs.readFileSync(path.join(resourceBuild,'resources-loaded-engineering_mtls.json'))),
        consumer:JSON.parse(fs.readFileSync(path.join(resourceBuild,'resources-pending-consumer_station.json'))),
        fault:JSON.parse(fs.readFileSync(path.join(resourceBuild,'resources-fault-engineering_mtls.json')))
    };
    resourceFixtures.unset = structuredClone(resourceFixtures.loaded);
    resourceFixtures.unset.application.recurrence.schedule_dial_frequency_nhz = '0';
    resourceFixtures.unset.application.recurrence.enabled = false;
    let chrome, client, php, failure;
    const capture = async (name, parameters = {format:'png'}) => {
        if (!captureScreenshots) return;
        const shot = await client.send('Page.captureScreenshot', parameters);
        fs.writeFileSync(path.join(output, name), Buffer.from(shot.data, 'base64'));
    };
    try {
        if (!process.env.WSPRRYPI_UI_FIXTURE_URL) {
            php = spawnFixtureChild('php', ['-S', `127.0.0.1:${phpPort}`, '-t', 'data', 'tests/browser_fixture_router.php'], { cwd: UI_ROOT });
            await waitForSpawn(php);
        }
        await waitForPhp(php, url, 'PHP fixture');
        ({browser: chrome, client, page} = await launchBrowser({executable: process.env.CHROME_BIN || (process.platform === 'darwin' ? '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome' : 'chromium'), args: ['--headless', '--no-sandbox', '--disable-gpu', '--no-first-run', '--no-default-browser-check', '--disable-background-networking', "about:blank"], profile: profileDir, timeoutMs: 60000, expectedDialogs: [
            "Review the current saved values beside your preserved draft. Matching values do not prove an earlier save committed. Send one new explicit save with this fresh revision?",
            "Review current saved and active observations beside your preserved draft. Send one new explicit save using the fresh revision?",
            "Review the current saved beacon schedule beside your draft. Save the draft using the fresh revision?",
            "Review saved progress beside your preserved draft. Send one new explicit change using this fresh read?",
            "Replace these station drafts with this Pico's saved progress?"
        ]}));
        // Navigate the owned target explicitly; startup can expose a blank page.
        await client.send("Page.navigate", {url}, 60000);
        await client.send('Page.enable');
        const evaluate = expression => client.evaluate(expression);
        await waitFor(async () => await evaluate('document.readyState === "complete" && !!window.DeviceCatalogUi && !!window.PicoManagementEditor'), 'Pico management scripts');
        assert.equal(await evaluate('document.getElementById("fleet-tab-item").hidden'), false);
        await waitFor(async () => await evaluate('document.getElementById("fleet-tab").classList.contains("active")'), 'Fleet deep link');
        assert.equal(await evaluate('new URL(location.href).searchParams.get("setup_tab")'), '#fleet-pane');
        assert.equal(await evaluate('document.getElementById("fleet-tab").disabled'), false);
        assert.equal(await evaluate('document.getElementById("fleet-catalog-controls").closest("[role=tabpanel]").id'), 'fleet-pane');
        // Saved navigation values are literal targets, never CSS selectors.
        await evaluate('document.getElementById("transmitter-hardware-tab").click()');
        await waitFor(async () => await evaluate('document.getElementById("transmitter-hardware-tab").classList.contains("active")'), 'Transmitter before invalid saved navigation');
        for (const target of ['#fleet-pane"]', '"] , #fleet-tab, [data-bs-target="x', '#missing-pane']) {
            await evaluate(`(() => {
                const tabs=document.getElementById('configTabs');
                const url=new URL(location.href);url.searchParams.set('setup_tab',${JSON.stringify(target)});
                history.replaceState(null,'',url);restorePersistedTabState(tabs);
            })()`);
            assert.equal(await evaluate('new URL(location.href).searchParams.has("setup_tab")'),false,'invalid tab URL removed');
            assert.equal(await evaluate('document.getElementById("fleet-tab").classList.contains("active")'),false);
        }
        await evaluate(`(() => {
            const tabs=document.getElementById('configTabs');
            window.__originalRestoreScope=tabs.dataset.persistTabStateScope;
            tabs.dataset.persistTabStateScope='always';
            localStorage.setItem(getPersistedTabStorageKey(tabs),'#fleet-pane"]');
            restorePersistedTabState(tabs);
        })()`);
        assert.equal(await evaluate('localStorage.getItem(getPersistedTabStorageKey(document.getElementById("configTabs")))'),null,'malformed stored target removed');
        await evaluate(`(() => {
            const tabs=document.getElementById('configTabs');
            const url=new URL(location.href);url.searchParams.set('setup_tab','#pi-hardware-pane');history.replaceState(null,'',url);
            restorePersistedTabState(tabs);
        })()`);
        await waitFor(async()=>await evaluate('document.getElementById("pi-hardware-tab").classList.contains("active")'),'visible saved tab restores');
        await evaluate(`(() => {
            const tabs=document.getElementById('configTabs');
            tabs.dataset.persistTabStateScope=window.__originalRestoreScope;
            bootstrap.Tab.getOrCreateInstance(document.getElementById('transmitter-hardware-tab')).show();
            localStorage.removeItem(getPersistedTabStorageKey(tabs));clearPersistedTabUrlState(tabs);
        })()`);
        await waitFor(async()=>await evaluate('document.getElementById("transmitter-hardware-tab").classList.contains("active")'),'Transmitter restored after hostile tab inputs');
        await evaluate(`(() => {
            configAutosaveSuspended = true;
            clearPendingPopulateConfigRetry(); clearWebSocketReconnectTimer();
            backendCurrentlyConnected = true; websocketCurrentlyConnected = true;
            syncConnectionAlert(); clearBackendStatus('runtime'); clearConfigLoadFailureState();
            const style = document.createElement('style'); style.textContent='* { scroll-behavior: auto !important; }'; document.head.append(style);
            window.__resourceFixtures = ${JSON.stringify(resourceFixtures)};
            window.__resourceState = 'loaded';
            window.__progress = {"contract":"Wsprry-Control/1","schema": "progress", "target": {"scope": "member", "device_id": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "boot_id": "11111111111111111111111111111111"}, "draft_revision": "1", "config_revision": "1", "profile_revision": "0", "fields": {"callsign": "AA0NT", "locator": null, "power_dbm": null}, "last_receipt": null, "last_outcomes": {}, "applied_station": {"callsign": "AA0NT", "locator": "EM18", "power_dbm": 20}, "station": {"callsign": "AA0NT", "locator": null, "power_dbm": null}, "station_complete": false, "complete": false, "apply_domains": {"drive":false,"station": false, "network": false, "radio": false, "all": false}, "wspr_plan": null, "schedule_enabled": false, "schedule_suspended": true, "matches_applied": false};
            window.__requests = [];
            window.__remoteFailure = false;
            window.__statusFailure = false;
            window.__discoveryState = "active";
            window.__snapshot = { selected:true, firmware_maintenance:false, transport:'network', ready:true, host_utc_valid:true, phase:'idle', session_phase:'ready', now_ms:'10000', status_observed_ms:'1000',
                remote:{output_active:false}, owns:false, network:{hostname:'wsprrypico-aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa.local',port:18443,expected_identity:'wsprrypico-aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa.local',resolved_address:'192.0.2.27',authenticated_identity:'wsprrypico-aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa.local',state:'ready',observed_ms:'9000'} };
            const originalFetch=window.fetch;
            window.fetch = async (url, options = {}) => {
                if (String(url).endsWith('/version')) return originalFetch(url,options);
                window.__requests.push({url,options});
                if (String(url).endsWith('/member/filter-selector')) {
                    const defaults={backend:'gpio',policy:'fixed_manual',release_ms:20,settle_ms:20,selectors:[],ranges:[]};
                    window.__filters ||= {contract:'Wsprry-Control/1',schema:'filter-selector',target:window.__resourceFixtures.loaded.target,saved:structuredClone(defaults),boot_active:structuredClone(defaults),pending_restart:false,runtime:{backend:'gpio',stage:'idle',id:null},cleanup_pending:false,admission_error:null,output_active:false,rf_active:false,storage_healthy:true,reserved:[{gp:2,role:'rf'},{gp:14,role:'button'}]};
                    if(options.method==='PUT'){window.__filters.saved=JSON.parse(options.body).settings;window.__filters.pending_restart=true;}
                    return {ok:true,headers:{get:()=> '"'+(window.__filters.pending_restart?'4':'3').repeat(64)+'"'},json:async()=>structuredClone(window.__filters)};
                }
                if (String(url).endsWith('/member/amplifier-timing')) {
                    window.__timing ||= {contract:'Wsprry-Control/1',schema:'amplifier-timing',target:window.__resourceFixtures.loaded.target,saved:{lead_ms:200,tail_ms:200},boot_active:{lead_ms:200,tail_ms:200},pending_restart:false,phase:'inactive',output_active:false,rf_active:false,storage_healthy:true};
                    if(options.method==='PUT'){window.__timing.saved=JSON.parse(options.body).timing;window.__timing.pending_restart=true;}
                    return {ok:true,headers:{get:()=>window.__timing.pending_restart?'\"timing-r2\"':'\"timing-r1\"'},json:async()=>structuredClone(window.__timing)};
                }
                if (String(url).endsWith('/member/management')) {
                    const body = options.body ? JSON.parse(options.body) : null;
                    if (body?.action === 'connect' && window.__consumerBusy) return {ok:false,status:window.__consumerBusy==='rate'?429:409,json:async()=>({error:{code:({capacity:'radio_session_capacity',pending:'radio_login_pending',rate:'radio_login_rate_limited'})[window.__consumerBusy]||'radio_session_busy'}})};
                    if (body?.action === 'connect') window.__management = {carrier:body.carrier,host:body.host,connected:true};
                    if (body?.action === 'disconnect') window.__management = {carrier:'disconnected',host:'',connected:false};
                    return {ok:true,headers:{get:()=>''},json:async()=>window.__management || {carrier:'engineering_mtls',host:'',connected:false}};
                }
                if (String(url).includes('/member/progress')) {
                    if(window.__progressFailure)return {ok:false,status:window.__progressFailure==='fault'?503:409,json:async()=>({error:{code:window.__progressFailure==='fault'?'storage_fault':'saved_progress_unavailable'}})};
                    const result=structuredClone(window.__progress);
                    if(options.method==='POST') {
                        const body=JSON.parse(options.body);result.request_id=body.request_id;result.outcomes={};
                        for(const [key,value] of Object.entries(body.fields||{})) {
                            const invalid=key==='locator'&&value!==null&&!/^[A-R]{2}[0-9]{2}([A-X]{2})?$/.test(value);
                            result.outcomes[key]=invalid?'invalid':value===null?'cleared':'saved';
                            if(!invalid){result.station[key]=value;result.fields[key]=value;}
                        }
                        if(body.application) {result.applied_station=structuredClone(result.station);delete result.request_id;delete result.outcomes;}
                        const stored=structuredClone(result);delete stored.request_id;delete stored.outcomes;window.__progress=stored;
                    }
                    return {ok:true,headers:{get:()=> '\"progress-r1\"'},json:async()=>result};
                }
                if (String(url).endsWith('/member/gps')) {
                    const resource=window.__resourceFixtures[window.__resourceState];
                    return {ok:true,headers:{get:()=> '\"resource-r1\"'},json:async()=>({contract:'Wsprry-Control/1',schema:'gps',target:resource.target,saved:null,boot_active:null,pending_restart:false,runtime:null,storage_healthy:resource.application.hardware.storage_healthy})};
                }
                if (String(url).endsWith('/member/si5351')) {
                    const resource=window.__resourceFixtures[window.__resourceState];
                    return {ok:true,headers:{get:()=> '\"resource-r1\"'},json:async()=>({contract:'Wsprry-Control/1',schema:'si5351',target:resource.target,saved:null,boot_active:null,pending_restart:false,physically_qualified:false,qualification:null,execution_engine:resource.application.hardware.execution_engine,runtime:null,storage_healthy:resource.application.hardware.storage_healthy})};
                }
                if (String(url).endsWith('/member/application')) {
                    if(window.__resourceState==='unsupported')return {ok:false,status:409,json:async()=>({error:{code:'shared_resources_unavailable'}})};
                    return {ok:true,headers:{get:()=> '\"resource-r1\"'},json:async()=>structuredClone(window.__resourceFixtures[window.__resourceState])};
                }
                if (String(url).endsWith('/member/pins/validate'))return {ok:true,headers:{get:()=>''},json:async()=>({valid:true,operational_supported:true,applied:false})};
                if (String(url).endsWith('/member/station') || String(url).endsWith('/member/hardware'))return {ok:true,headers:{get:()=> '\"resource-r2\"'},json:async()=>({pending_restart:true})};
                if (String(url).endsWith('/host/devices')) return {ok:true,headers:{get:()=> '"catalog-r1"'},json:async()=>({scope:'wsprrypi-device-catalog/1',version:1,active_id:'c'.repeat(32),active_unmatched:false,profiles:[{id:'c'.repeat(32),name:'Bench Pico',method:'manual',discovery_id:'',legacy_unverified:false,settings:{Transport:'network',Hostname:'wsprrypico-aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa.local','TCP Port':18443,'TLS Server Identity':'pico.local','TLS CA File':'/etc/wsprrypi/pico/ca.crt','TLS Client Certificate':'/etc/wsprrypi/pico/client.crt','TLS Client Key':'/etc/wsprrypi/pico/client.key',Endpoint:'', 'USB Serial':'','USB Vendor ID':0,'USB Product ID':0,'Device ID':'a'.repeat(32),'Start Uncertainty ns':1000000,'Allow Frequency Adjustment':false}}]})};
                if (String(url).endsWith('/host/discovery')) return {ok:true,json:async()=>({available:true,reason:'',candidates:[{id:'service-nearby',interface:2,protocol:0,instance:'Nearby Pico',domain:'local',target:'nearby.local',port:40123,binding:'plain',state:'online',first_seen_ms:1,last_seen_ms:2}]})};
                if (String(url).endsWith('/status')) {
                    if (window.__statusFailure) throw new Error('Connection interrupted');
                    return {ok:true, json:async()=>({host:window.__snapshot})};
                }
                if (String(url).endsWith('/jobs')) throw Error('Settings workflow attempted to submit a job');
                if (String(url).endsWith('/network')) return {ok:true,headers:{get:()=> '\"network-r1\"'},json:async()=>({enabled:true,ipv4:'192.0.2.27',configured_hostname:window.__snapshot.network.hostname,advertised_hostname:window.__discoveryState==='active'?window.__snapshot.network.hostname:'',mdns_state:window.__discoveryState,mdns_reason:window.__discoveryState==='conflict'?'name_conflict':''})};
                if (window.__remoteFailure) return {ok:false,status:412,json:async()=>({error:{code:'revision_conflict'}})};
                if (String(url).endsWith('/member/configuration')) {
                    if (window.__beacon) {
                        const target=window.__resourceFixtures.loaded.target;
                        if (options.method==='POST') window.__beacon.gps=JSON.parse(options.body).config.gps;
                        const config=window.__beacon.gps?{gps:window.__beacon.gps}:{};
                        return {ok:true,headers:{get:()=>window.__beacon.stale?'"other-revision"':'"resource-r1"'},
                            json:async()=>({contract:'Wsprry-Control/1',schema:'pico-settings',target,reboot_required:false,config})};
                    }
                    if (options.method === 'POST' && window.__mutationFailure) return {ok:false,status:window.__mutationFailure==='unsupported'?409:503,json:async()=>({error:{code:window.__mutationFailure==='unsupported'?'unsupported_configuration_updates':'management_outcome_unknown'}})};
                    return {ok:true,headers:{get:()=> '\"remote-r1\"'},json:async()=>({schema:'pico-settings',target:{scope:'member',device_id:'a'.repeat(32),boot_id:'1'.repeat(32)},update_strategy:'merge',reboot_required:false,config:{version:1,enabled:false,station:{callsign:'AA0NT',locator:'EM18',power_dbm:20},wifi:{ssid:'Bench Wi-Fi',password:null,ntp_ipv4:'192.0.2.1'},schedules:[{period_s:120,phase_s:0}]}})};
                }
                return {ok:true,headers:{get:()=> '"remote-r1"'},json:async()=>({config:{version:1,enabled:false,station:{callsign:'AA0NT',locator:'EM18',power_dbm:20},wifi:{ssid:'Bench Wi-Fi',password:null,ntp_ipv4:'192.0.2.1'},schedules:[{period_s:120,phase_s:0}]}})};
            };
            // Component visual harness: mount the current reusable editor with its
            // mocked logical exchange; real target routing is covered by the pair.
            document.getElementById('fleet-pane').append(document.getElementById('pico-target-template').content.cloneNode(true));
            PicoManagementEditor.mount(window);PicoUsbSettingsEditor.mount(window);
            window.DeviceCatalogUi.populate({Transport:'network',Hostname:window.__snapshot.network.hostname,'TCP Port':18443,'Device ID':'a'.repeat(32),'TLS CA File':'/etc/wsprrypi/pico/ca.crt','TLS Client Certificate':'/etc/wsprrypi/pico/client.crt','TLS Client Key':'/etc/wsprrypi/pico/client.key','TLS Server Identity':'','Start Uncertainty ns':1000000,'Allow Frequency Adjustment':false,Endpoint:'/dev/preserved','USB Serial':'00001234','USB Vendor ID':51966,'USB Product ID':16402});


            PicoManagement.setAvailability(true,true);
            document.getElementById('fleet-tab').click();
        })()`);
        await evaluate("document.getElementById('pico-management').open=true");
        assert.equal(await evaluate('document.getElementById("pico-combined-settings").open'), false,
            'combined settings start collapsed');
        await evaluate('document.querySelector("#pico-combined-settings > summary").click()');
        assert(await evaluate('document.getElementById("pico-remote-load").getClientRects().length > 0'),
            'opening combined settings exposes its read action');
        await evaluate('document.getElementById("pico-remote-load").click()');
        await waitFor(async () => await evaluate('document.getElementById("pico-remote-callsign").value === "AA0NT"'), 'standalone settings');
        await evaluate(`document.getElementById('pico-remote-callsign').value='MYDRAFT'; window.__remoteFailure=true; document.getElementById('pico-remote-save').click();`);
        await waitFor(async () => await evaluate('document.getElementById("pico-management-feedback").textContent.includes("changed elsewhere")'), 'revision feedback');
        assert.equal(await evaluate('document.getElementById("pico-remote-callsign").value'), 'MYDRAFT');
        assert.equal(await evaluate('document.getElementById("pico-remote-password").value'), '');
        await evaluate(`window.__remoteFailure=false; document.getElementById('pico-remote-load').click();`);
        await waitFor(async () => await evaluate('document.getElementById("pico-management-feedback").textContent.includes("draft and password entry are preserved")'), 'conflict readback');
        assert.equal(await evaluate('document.getElementById("pico-remote-callsign").value'),'MYDRAFT');
        await evaluate(`document.getElementById('pico-remote-password').value='unsaved-secret'; document.getElementById('pico-schedules-save').click();`);
        await waitFor(async () => await evaluate('document.getElementById("pico-management-feedback").textContent.includes("schedules saved")'), 'schedule save');
        assert.equal(await evaluate('document.getElementById("pico-remote-password").value'),'unsaved-secret');
        for (const viewport of [{name:'desktop',width:1280,height:900},{name:'mobile',width:390,height:844}]) {
            await client.send('Emulation.setDeviceMetricsOverride', {...viewport, deviceScaleFactor:1,mobile:viewport.name==='mobile'});
            await waitFor(async () => await evaluate('(() => { const tab=document.getElementById("fleet-tab").getBoundingClientRect(); const list=document.getElementById("configTabs").getBoundingClientRect(); return tab.left >= list.left - 1 && tab.right <= list.right + 1; })()'), 'Fleet tab in view');
            for (const section of ['pico-remote-password','pico-management-feedback']) {
                await evaluate(`document.getElementById('${section}').scrollIntoView({block:'center',behavior:'instant'});`);
                await client.settleRendering();
                await capture(`${viewport.name}-schedule-${section}.png`, {format:'png'});
            }
        }
        for (const state of ['entry', 'connected', 'busy', 'capacity', 'pending', 'rate']) {
            await evaluate(`window.__consumerBusy=${JSON.stringify(['busy','capacity','pending','rate'].includes(state)?state:false)}; window.PicoManagement.setAvailability(true,true); document.getElementById('pico-management-carrier').value='consumer_station'; document.getElementById('pico-management-carrier').dispatchEvent(new Event('change')); document.getElementById('pico-management-host').value='192.168.1.53';`);
            if (state !== 'entry') {
                await evaluate(`document.getElementById('pico-management-password').value='synthetic-test-password'; document.getElementById('pico-management-connect').click();`);
                await waitFor(async()=>await evaluate('document.getElementById("pico-management").getAttribute("aria-busy")==="false"'),'consumer login result');
                assert.equal(await evaluate('document.getElementById("pico-management-password").value'),'');
            }
            for (const theme of ['light','dark']) for (const viewport of [{name:'desktop',width:1280,height:900},{name:'mobile',width:390,height:844}]) {
                await client.send('Emulation.setDeviceMetricsOverride',{...viewport,deviceScaleFactor:1,mobile:viewport.name==='mobile'});
                await evaluate(`applyThemePreference('${theme}'); document.getElementById('pico-management-carrier').scrollIntoView({block:'start',behavior:'instant'}); window.scrollBy(0,-190);`);
                // Allow the resized layout to paint before framing the scoped feedback.
                await evaluate(`new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))`);
                if (['busy','capacity','pending','rate'].includes(state))
                    await evaluate(`document.getElementById('pico-management-connection-feedback').scrollIntoView({block:'center',behavior:'instant'}); new Promise(resolve=>requestAnimationFrame(resolve))`);
                await capture(`${viewport.name}-${theme}-consumer-${state}.png`,{format:'png'});
                assert(await evaluate('document.documentElement.scrollWidth<=innerWidth+1'),'consumer management overflow');
            }
            if (state === 'connected') {
                await evaluate(`document.getElementById('pico-management-disconnect').click();`);
                await waitFor(async()=>await evaluate('document.getElementById("pico-management").getAttribute("aria-busy")==="false"'),'consumer disconnect');
            }
        }
        await evaluate(`window.__consumerBusy=false; window.__management={carrier:'engineering_mtls',host:'',connected:false}; document.getElementById('pico-management-state').click();`);
        await waitFor(async()=>await evaluate('document.getElementById("pico-management").getAttribute("aria-busy")==="false"'),'restore engineering management');
        // One batched P15.4 visual pass: real emitted resource fixtures, with
        // mocked browser transport only. Actual carrier evidence runs separately.
        for (const state of ['loaded','unset','consumer','fault','unsupported']) {
            await evaluate(`window.__resourceState='${state}'; window.PicoManagement.setAvailability(true,true); document.getElementById('pico-member-load').click();`);
            await waitFor(async()=>await evaluate('document.getElementById("pico-management").getAttribute("aria-busy")==="false"'),'shared resource load');
            if(state==='unset') {
                assert.match(await evaluate('document.getElementById("pico-member-recurrence").textContent'),/WSPR dial not configured/);
                assert.doesNotMatch(await evaluate('document.getElementById("pico-member-recurrence").textContent'),/WSPR dial 0 Hz/);
            }
            if(state==='loaded') {
                assert.equal(await evaluate('document.getElementById("pico-member-station-save").disabled'),false);
                assert.equal(await evaluate(`(()=>{
                    const original=window.scheduleAutosave; let calls=0; window.scheduleAutosave=()=>{calls++;};
                    for(const id of ['pico-member-callsign','pico-member-rf','pico-remote-password','pico-management-carrier']) {
                        const e=document.getElementById(id);e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}));
                    }
                    window.scheduleAutosave=original;return calls===0;
                })()`),true,'member draft changes must never schedule host autosave');
                await evaluate(`document.getElementById('pico-member-load').click()`);
                await waitFor(async()=>await evaluate('!document.getElementById("pico-member-validate").disabled'),'resources after carrier draft change');
                assert.equal(await evaluate(`document.querySelector('#pico-gps-controls [data-gps="enabled"]').disabled`),false);
                const previews=await evaluate('window.__requests.filter(r=>r.url.endsWith("/member/pins/validate")).length');
                await evaluate(`(()=>{const e=document.querySelector('#pico-gps-controls [data-gps="location"]');e.value='gps';e.dispatchEvent(new Event('change',{bubbles:true}));document.getElementById('pico-member-validate').click();})()`);
                assert.equal(await evaluate('document.activeElement.dataset.gps'),'enabled');
                assert.equal(await evaluate('window.__requests.filter(r=>r.url.endsWith("/member/pins/validate")).length'),previews);
                await evaluate(`(()=>{const e=document.querySelector('#pico-gps-controls [data-gps="location"]');e.value='manual';e.dispatchEvent(new Event('change',{bubbles:true}));})()`);
                assert.equal(await evaluate(`document.querySelector('#pico-gps-controls [data-gps="enabled"]').checkValidity()`),true,'Policy correction clears dependent GPS validity');
                await evaluate(`(()=>{
                    const set=(key,value)=>{const e=document.querySelector('#pico-gps-controls [data-gps="'+key+'"]');e.value=String(value);e.dispatchEvent(new Event('change',{bubbles:true}));};
                    document.querySelector('#pico-gps-controls details').open=true;
                    set('enabled',true);set('rx_gp',1);set('pps_gp',1);
                    document.getElementById('pico-member-validate').click();
                })()`);
                assert.equal(await evaluate('document.activeElement.dataset.gps'),'pps_gp');
                assert.equal(await evaluate('window.__requests.filter(r=>r.url.endsWith("/member/pins/validate")).length'),previews,'GPS conflict refuses before sending pin preview');
                await evaluate(`(()=>{for(const [key,value] of [['pps_gp','3'],['enabled','false']]){const e=document.querySelector('#pico-gps-controls [data-gps="'+key+'"]');e.value=value;e.dispatchEvent(new Event('change',{bubbles:true}));}})()`);
                for(const view of [{name:'desktop',width:1280,height:900},{name:'mobile',width:390,height:844},{name:'landscape',width:740,height:360}]) {
                    await client.send('Emulation.setDeviceMetricsOverride',{width:view.width,height:view.height,deviceScaleFactor:1,mobile:view.name!=='desktop'});
                    await client.settleRendering();
                    await evaluate(`document.getElementById('pico-gps-controls').scrollIntoView({block:'start',behavior:'instant'})`);
                    await evaluate('new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))');
                    const clip=await evaluate(`(()=>{const r=document.getElementById('pico-gps-controls').getBoundingClientRect();return {x:0,y:r.top+scrollY,width:innerWidth,height:Math.ceil(r.height),scale:1}})()`);
                    await capture(`gps-${view.name}.png`,{format:'png',clip,captureBeyondViewport:true});
                    assert(await evaluate('document.documentElement.scrollWidth<=innerWidth+1'),'GPS editor has no horizontal overflow');
                }
                await client.send('Emulation.setDeviceMetricsOverride',{width:1280,height:900,deviceScaleFactor:1,mobile:false});
                const before=await evaluate('window.__requests.filter(r=>r.options.method==="PUT").length');
                await evaluate(`document.getElementById('pico-member-validate').click()`);
                await waitFor(async()=>await evaluate('document.getElementById("pico-member-pin-feedback").textContent.includes("Preview only")'),'pin preview');
                assert.equal(await evaluate('window.__requests.filter(r=>r.options.method==="PUT").length'),before);
                assert.equal(await evaluate('document.getElementById("pico-member-hardware-save").disabled'),false);
                const mutations = 'window.__requests.filter(r=>r.url.endsWith("/member/configuration") && r.options.method==="POST")';
                const saves = await evaluate(`${mutations}.length`);
                await evaluate(`(()=>{
                    window.__beacon={stale:true};
                    const set=(field,value)=>{field.value=value;field.dispatchEvent(new Event('change',{bubbles:true}));};
                    set(document.querySelector('#pico-gps-controls [data-gps="receiver"]'),'e108');
                    set(document.getElementById('pico-member-button'),'');
                    document.getElementById('pico-remote-password').value='pending-network-password';
                    set(document.querySelector('#pico-member-beacon-controls [data-gps="daylight"]'),'day_manual');
                    document.getElementById('pico-member-beacon-save').click();
                })()`);
                await waitFor(async()=>await evaluate('document.getElementById("pico-member-beacon-feedback").textContent.includes("changed")'),'stale beacon revision');
                assert.equal(await evaluate(`${mutations}.length`),saves);
                await evaluate(`window.__beacon.stale=false;document.getElementById('pico-member-load').click()`);
                await waitFor(async()=>await evaluate('!document.getElementById("pico-member-beacon-save").disabled'),'beacon loaded for review');
                assert.match(await evaluate('document.getElementById("pico-member-beacon-saved").textContent'),/Saved: 24 hours. Your draft is preserved./);
                for(const [name,width,height] of [['desktop',1280,900],['mobile',390,844]]) {
                    await client.send('Emulation.setDeviceMetricsOverride',{width,height,deviceScaleFactor:1,mobile:name==='mobile'});
                    await evaluate(`document.getElementById('pico-member-beacon-controls').scrollIntoView({block:'center',behavior:'instant'})`);
                    await client.settleRendering();
                    await capture(`beacon-${name}.png`);
                    assert.equal(await evaluate('document.documentElement.scrollWidth<=innerWidth+1'),true);
                }
                await evaluate("document.getElementById('pico-member-beacon-save').click()");
                await waitFor(async()=>await evaluate('document.getElementById("pico-member-beacon-feedback").textContent.includes("Beacon schedule saved")'),'isolated beacon save');
                assert.equal(await evaluate(`${mutations}.length`),saves+1);
                assert.deepEqual(await evaluate(`JSON.parse(${mutations}.at(-1).options.body).config`),
                    await evaluate("({gps:{...WsprryGps.defaults,daylight:'day_manual'}})"));
                assert.equal(await evaluate("document.querySelector('#pico-gps-controls [data-gps=receiver]').value"),'e108');
                assert.equal(await evaluate("document.getElementById('pico-member-button').value"),'');
                assert.equal(await evaluate("document.getElementById('pico-remote-password').value"),'pending-network-password');
                await evaluate("delete window.__beacon;document.getElementById('pico-remote-password').value=''");
            }
            if(state==='consumer') {
                assert.equal(resourceFixtures.consumer.profile_owned_station,false,'current consumer connection permits live station edits');
                assert.equal(await evaluate('document.getElementById("pico-member-station-save").disabled'),false,'live station authority enables explicit station save');
                assert.match(await evaluate('document.getElementById("pico-member-active").textContent'),/Unknown/);
                assert.match(await evaluate('document.getElementById("pico-member-restart").textContent'),/latched/);
                await evaluate(`window.__resourceFixtures.consumer.profile_owned_station=true; document.getElementById('pico-member-load').click()`);
                await waitFor(async()=>await evaluate('document.getElementById("pico-management").getAttribute("aria-busy")==="false"'),'profile-owned station readback');
                assert.equal(await evaluate('document.getElementById("pico-member-station-save").disabled'),true,'profile-owned station remains read-only');
                await evaluate(`window.__resourceFixtures.consumer.profile_owned_station=false; document.getElementById('pico-member-load').click()`);
                await waitFor(async()=>await evaluate('document.getElementById("pico-management").getAttribute("aria-busy")==="false"'),'live station authority readback');
                assert.equal(await evaluate('document.getElementById("pico-member-station-save").disabled'),false,'live authority restores explicit station save');
            }
            if(state==='fault'||state==='unsupported') assert.equal(await evaluate('document.getElementById("pico-member-hardware-save").disabled'),true);
            for(const theme of ['light','dark'])for(const viewport of [{name:'desktop',width:1280,height:900},{name:'mobile',width:390,height:844}]) {
                await client.send('Emulation.setDeviceMetricsOverride',{...viewport,deviceScaleFactor:1,mobile:viewport.name==='mobile'});
                await evaluate(`applyThemePreference('${theme}'); document.getElementById('pico-member-heading').scrollIntoView({block:'start',behavior:'instant'});`);
                const rect=await evaluate(`(()=>{const r=document.getElementById('pico-member-heading').closest('section').getBoundingClientRect();return {x:Math.max(0,r.x+scrollX),y:Math.max(0,r.y+scrollY),width:r.width,height:r.height,scale:1};})()`);
                await capture(`${viewport.name}-${theme}-resources-${state}.png`,{format:'png',captureBeyondViewport:true,clip:rect});
                assert(await evaluate('document.documentElement.scrollWidth<=innerWidth+1'),'member resource overflow');
                assert(await evaluate('[...document.querySelectorAll("[data-pico-resource]")].every(e=>document.querySelector(`label[for="${e.id}"]`))'),'member control labels');
                assert.equal(await evaluate('getComputedStyle(document.getElementById("pico-member-feedback")).fontSize'),'14px');
            }
        }
        // Independent station saves: one desktop/mobile, light/dark visual batch.
        for(const state of ['incomplete','invalid','complete','fault','unsupported']) {
            await evaluate(`window.__progressFailure='${['fault','unsupported'].includes(state)?state:''}'; window.PicoManagement.invalidate(); window.PicoManagement.setAvailability(true,true); document.getElementById('pico-usb-progress-load').click();`);
            await waitFor(async()=>await evaluate('document.getElementById("pico-management").getAttribute("aria-busy")==="false"'),'station progress read');
            if(!['fault','unsupported'].includes(state)) {
                await evaluate(`document.getElementById('pico-usb-progress-discard').click()`);
                assert.equal(await evaluate('document.getElementById("pico-member-power").value'),'');
                if(state==='invalid') {
                    await evaluate(`document.getElementById('pico-member-locator').value='BAD'; document.getElementById('pico-member-locator').dispatchEvent(new Event('input',{bubbles:true})); document.getElementById('pico-usb-progress-save').click()`);
                    await waitFor(async()=>await evaluate('document.getElementById("pico-member-locator-progress").textContent.includes("Invalid")'),'per-field rejection');
                    assert.equal(await evaluate('document.getElementById("pico-member-locator").value'),'BAD');
                }
                if(state==='complete') {
                    await evaluate(`window.__progress.station={callsign:'AA0NT',locator:'EM18',power_dbm:0};window.__progress.fields={...window.__progress.station};window.__progress.station_complete=true;window.__progress.apply_domains.station=true;document.getElementById('pico-usb-progress-load').click()`);
                    await waitFor(async()=>await evaluate('!document.getElementById("pico-usb-progress-apply").disabled'),'explicit progress application');
                    await evaluate(`document.getElementById('pico-usb-progress-discard').click()`);
                    assert.equal(await evaluate('document.getElementById("pico-member-power").value'),'0');
                }
            } else assert.equal(await evaluate('document.getElementById("pico-usb-progress-save").disabled'),true);
            for(const theme of ['light','dark'])for(const viewport of [{name:'desktop',width:1280,height:900},{name:'mobile',width:390,height:844}]) {
                await client.send('Emulation.setDeviceMetricsOverride',{...viewport,deviceScaleFactor:1,mobile:viewport.name==='mobile'});
                await evaluate(`applyThemePreference('${theme}'); document.getElementById('pico-member-callsign').scrollIntoView({block:'start',behavior:'instant'});window.scrollBy(0,-150)`);
                await client.settleRendering();
                const stationClip=await evaluate(`(()=>{const h=document.getElementById('pico-member-station-hint').previousElementSibling,r=h.closest('section').getBoundingClientRect(),a=h.getBoundingClientRect(),b=document.getElementById('pico-usb-progress-state').getBoundingClientRect();return {x:Math.max(0,r.x+scrollX),y:a.top+scrollY,width:r.width,height:b.bottom-a.top+12,scale:1};})()`);
                await capture(`${viewport.name}-${theme}-station-progress-${state}.png`,{format:'png',captureBeyondViewport:true,clip:stationClip});
                assert(await evaluate('document.documentElement.scrollWidth<=innerWidth+1'),'station progress overflow');
                assert(await evaluate(`['callsign','locator','power'].every(n=>document.getElementById('pico-member-'+n).getAttribute('aria-describedby').includes('pico-member-'+n+'-progress'))`),'field outcome descriptions');
            }
        }
        await evaluate(`window.__progressFailure='';document.getElementById('pico-usb-progress-load').click()`);
        await waitFor(async()=>await evaluate('!document.getElementById("pico-usb-progress-save").disabled'),'restored progress after unsupported fixture');
        await evaluate(`document.documentElement.style.zoom='2';document.getElementById('pico-usb-progress-load').scrollIntoView({block:'center',behavior:'instant'})`);
        assert(await evaluate('document.documentElement.scrollWidth<=innerWidth+1'),'station progress 200% zoom overflow');
        await capture('mobile-station-progress-zoom.png',{format:'png'});
        await evaluate(`document.documentElement.style.zoom='';document.getElementById('pico-usb-progress-load').focus()`);
        await client.send('Input.dispatchKeyEvent',{type:'keyDown',key:'Tab',code:'Tab',windowsVirtualKeyCode:9});
        await client.send('Input.dispatchKeyEvent',{type:'keyUp',key:'Tab',code:'Tab',windowsVirtualKeyCode:9});
        assert(await evaluate('document.activeElement.tagName==="BUTTON"'),'station progress keyboard navigation');
        for (const state of ['saved', 'stale', 'unsupported', 'ambiguous', 'busy']) {
            await evaluate(`window.__remoteFailure=false; window.__mutationFailure=''; window.PicoManagement.setAvailability(true); document.getElementById('pico-remote-load').click();`);
            await waitFor(async () => await evaluate('!document.getElementById("pico-remote-save").disabled'), 'settings readback');
            await evaluate(`document.getElementById('pico-remote-callsign').value='K1ABC'; window.__remoteFailure=${state === 'stale'}; window.__mutationFailure='${['unsupported','ambiguous'].includes(state) ? state : ''}'; ${state === 'busy' ? 'window.PicoManagement.setAvailability(false)' : "document.getElementById('pico-remote-save').click()"};`);
            await waitFor(async () => await evaluate('document.getElementById("pico-management").getAttribute("aria-busy") === "false"'), 'settings result');
            for (const theme of ['light','dark']) for (const viewport of [{name:'desktop',width:1280,height:900},{name:'mobile',width:390,height:844}]) {
                await client.send('Emulation.setDeviceMetricsOverride',{...viewport,deviceScaleFactor:1,mobile:viewport.name==='mobile'});
                await evaluate(`applyThemePreference('${theme}'); document.getElementById('pico-management-feedback').scrollIntoView({block:'center',behavior:'instant'});`);
                await waitFor(async () => await evaluate(`(() => {
                    const element=document.getElementById('pico-management-feedback');
                    element.scrollIntoView({block:'center',behavior:'instant'});
                    const r=element.getBoundingClientRect();
                    if (!(r.height>0 && r.top>=0 && r.bottom<=innerHeight-32)) {
                        throw Error(JSON.stringify({state:'${state}',theme:'${theme}',viewport:'${viewport.name}',
                            rect:{top:r.top,bottom:r.bottom,height:r.height},height:innerHeight,
                            closedDisclosures:[...document.querySelectorAll('details:not([open])')].filter(d=>d.contains(element)).map(d=>d.id)}));
                    }
                    return true;
                })()`), 'settings feedback in viewport');
                await client.settleRendering();
                await capture(`${viewport.name}-${theme}-settings-${state}.png`, {format:'png'});
                assert(await evaluate('document.documentElement.scrollWidth <= window.innerWidth + 1'),'settings horizontal overflow');
            }
        }
        await evaluate(`window.__remoteFailure=false; window.__mutationFailure=''; window.PicoManagement.setAvailability(true); document.getElementById('pico-remote-load').click();`);
        await waitFor(async () => await evaluate('!document.getElementById("pico-remote-save").disabled'), 'final settings readback');
        await evaluate(`document.getElementById('pico-remote-password').value='unsaved-secret';`);
        for (const discovery of ['active', 'conflict', 'failed']) {
            await evaluate(`(() => {for(let node=document.getElementById('pico-network-feedback');node;node=node.parentElement)if(node.tagName==='DETAILS')node.open=true;})()`);
            await evaluate(`window.__discoveryState='${discovery}'; document.getElementById('pico-network-load').click();`);
            await waitFor(async () => await evaluate(`document.getElementById('pico-network-feedback').textContent.includes('Discovery: ${discovery}.')`), 'discovery feedback');
            assert.equal(await evaluate('document.getElementById("pico-remote-password").value'), 'unsaved-secret');
            for (const viewport of [{name:'desktop',width:1280,height:900},{name:'mobile',width:390,height:844}]) {
                await client.send('Emulation.setDeviceMetricsOverride', {...viewport,deviceScaleFactor:1,mobile:viewport.name==='mobile'});
                await client.settleRendering();
                await evaluate(`document.getElementById('pico-network-feedback').scrollIntoView({block:'center',behavior:'instant'});`);
                await client.settleRendering();
                await waitFor(async () => await evaluate(`(() => {const r=document.getElementById('pico-network-feedback').getBoundingClientRect();return r.height>0&&r.top>=0&&r.bottom<=innerHeight;})()`), 'Wi-Fi feedback is visible in the viewport');
                await capture(`${viewport.name}-discovery-${discovery}.png`, {format:'png'});
                assert(await evaluate('document.documentElement.scrollWidth <= window.innerWidth + 1'), 'discovery horizontal overflow');
            }
        }
        for (const viewport of [{name:'desktop',width:1280,height:900},{name:'mobile',width:390,height:844}]) {
            await client.send('Emulation.setDeviceMetricsOverride', {...viewport, deviceScaleFactor:1,mobile:viewport.name==='mobile'});
            await evaluate('window.scrollTo({top:0,behavior:"instant"})');
            await client.settleRendering();
            const layout=await client.send('Page.getLayoutMetrics');
            await capture(`${viewport.name}-full.png`, {format:'png',captureBeyondViewport:true,clip:{x:0,y:0,width:viewport.width,height:layout.cssContentSize.height,scale:1}});
            for (const section of ['pico-management','pico-management-feedback']) {
                await evaluate(`document.getElementById('${section}').scrollIntoView({block:'center',behavior:'instant'});`);
                await client.settleRendering();
                await capture(`${viewport.name}-${section}.png`, {format:'png'});
            }
            assert(await evaluate('document.documentElement.scrollWidth <= window.innerWidth + 1'), 'horizontal overflow');
        }
        assert.equal(await evaluate("window.__requests.filter(r=>r.url.endsWith('/jobs')).length"),0,'Settings workflows must not submit jobs');
        await evaluate(`document.getElementById('fleet-tab').click(); document.getElementById('pico-management').hidden=false; document.getElementById('pico-management').open=true; PicoManagement.setAvailability(true,true); document.getElementById('amplifier-timing-read').click()`);
        await waitFor(()=>evaluate('document.getElementById("amplifier-lead-ms").value === "200"'),'member amplifier timing readback');
        assert.equal(await evaluate('document.getElementById("amplifier-tail-ms").value'),'200');
        for(const viewport of [{name:'desktop',width:1280,height:1100},{name:'mobile',width:390,height:1100}]) {
            await client.send('Emulation.setDeviceMetricsOverride',{width:viewport.width,height:viewport.height,deviceScaleFactor:1,mobile:viewport.width<600});
            await evaluate('document.querySelectorAll("details").forEach(d=>d.open=d.contains(document.getElementById("amplifier-timing-settings")) || d.querySelector(":scope > summary")?.textContent.startsWith("Platform limits"));scrollTo(0,0)');
            assert.equal(await evaluate('document.documentElement.scrollWidth<=innerWidth'),true,'timing layout overflow');
            const timingLayout=await client.send('Page.getLayoutMetrics');
            await capture(`amplifier-timing-${viewport.name}.png`,{format:'png',captureBeyondViewport:true,clip:{x:0,y:0,width:viewport.width,height:timingLayout.cssContentSize.height,scale:1}});
        }
        const filterButton=text=>evaluate(`Array.from(document.querySelectorAll('#filter-selector-controls button')).find(b=>b.textContent===${JSON.stringify(text)}).click()`);
        const filterField=(label,value)=>evaluate(`(()=>{const l=Array.from(document.querySelectorAll('#filter-selector-controls label')).find(l=>l.firstChild?.textContent===${JSON.stringify(label)}),input=l.querySelector('input,select');input.value=${JSON.stringify(String(value))};input.dispatchEvent(new Event('input',{bubbles:true}));})()`);
        await filterButton('Read saved selectors');await waitFor(()=>evaluate('document.getElementById("filter-selector-controls").innerText.includes("Saved GPIO · fixed")'),'selector read');
        await filterButton('Add selector');await filterField('Selector name','HF filters');await filterField('Pico GPIO',6);await filterField('Polarity','false');
        await filterButton('Add frequency range');await filterField('Range name','40m');await filterField('Selector',1);await filterField('From (Hz)',7000000);await filterField('Through (Hz)',7300000);await filterField('Selection policy','required');
        assert.equal(await evaluate(`Array.from(document.querySelectorAll('#filter-selector-controls button')).find(b=>b.textContent==='Save selectors').disabled`),false);
        if(process.env.WSPRRYPI_FILTER_CAPTURE_DIR){const filterOutput=path.resolve(process.env.WSPRRYPI_FILTER_CAPTURE_DIR);fs.mkdirSync(filterOutput,{recursive:true});
            for(const [name,width,height] of [['desktop',1280,1000],['mobile',390,1000]])for(const theme of ['light','dark']){
                await client.send('Emulation.setDeviceMetricsOverride',{width,height,deviceScaleFactor:1,mobile:width<600});
                await evaluate(`document.documentElement.setAttribute('data-bs-theme','${theme}');document.querySelectorAll('details').forEach(d=>{if(d.contains(document.getElementById('filter-selector-controls')))d.open=true;});document.getElementById('filter-selector-controls').scrollIntoView();document.getAnimations().forEach(a=>a.finish());`);
                assert.equal(await evaluate('document.documentElement.scrollWidth<=innerWidth'),true,'selector '+name+' '+theme);
                const clip=await evaluate('(()=>{const r=document.getElementById("filter-selector-controls").getBoundingClientRect();return {x:0,y:r.top+scrollY,width:innerWidth,height:r.height,scale:1};})()');
                const shot=await client.send('Page.captureScreenshot',{format:'png',captureBeyondViewport:true,clip});fs.writeFileSync(path.join(filterOutput,`filter-pi-${name}-${theme}.png`),Buffer.from(shot.data,'base64'));
            }
        }
        await filterButton('Save selectors');await waitFor(()=>evaluate('document.getElementById("filter-selector-controls").innerText.includes("Selectors saved")'),'selector confirmed save');assert.equal(await evaluate('__filters.saved.selectors[0].gp'),6);assert.equal(await evaluate('__filters.saved.selectors[0].active_high'),false);
        console.log('Rendered selector workflow, GPIO/polarity input, exact readback and themes passed');
        console.log(captureScreenshots ? 'Screenshots: '+output : 'Screenshot capture disabled; existing visual evidence retained.');
    } catch (error) {
        // Preserve the actual failing viewport, rather than only earlier
        // successful captures, before the owned browser is shut down.
        if (client && chrome?.exitCode === null) {
            try { await capture('failure.png'); }
            catch (captureError) { console.error('Failure capture:', captureError.message); }
        }
        failure = new Error(`${error.message}\n${childDiagnostic(chrome || php)}`, { cause: error });
    } finally {
        await finishFixture({failure: failure, client, browser: chrome, php, profile: profileDir});
    }
}
main().catch(error=>{console.error(error);process.exitCode=1;});
