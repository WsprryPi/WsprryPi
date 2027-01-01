"use strict";

const { waitForPhp, createBrowserProfile, freePort, waitFor, launchBrowser, finishFixture, spawnFixtureChild, waitForSpawn } = require("./browser_harness.js");
// SPDX-License-Identifier: MIT
// Hardware-free rendered USB profile, settings and logging workflow with mocked HTTP responses.

const assert = require("node:assert/strict");
const http = require("node:http");
const path = require("node:path");
const os = require("node:os");

const UI_ROOT = path.resolve(__dirname, "..");


async function main() {
    let page;
    const fs=require("node:fs");
    const phpPort=await freePort(), debugPort=await freePort();
    const url=`http://127.0.0.1:${phpPort}/index.php?page=config`;
    const output=path.resolve(process.env.WSPRRYPI_USB_UI_EVIDENCE_DIR || path.join(UI_ROOT,"../src/build/management-network/ui-usb-progress"));fs.mkdirSync(output,{recursive:true});
    const profileDir=createBrowserProfile();
    let php,chrome,client,failure;
    try {
        php=spawnFixtureChild(process.env.PHP_BIN || "php",["-S",`127.0.0.1:${phpPort}`,"-t","data","tests/browser_fixture_router.php"],{cwd:UI_ROOT});
        await waitForSpawn(php);await waitForPhp(php, url, "PHP fixture");
        ({browser: chrome, client, page} = await launchBrowser({executable: process.env.CHROME_BIN || (process.platform==="darwin"?"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome":"chromium"), args: ["--headless","--no-sandbox","--disable-gpu","--no-first-run","--no-default-browser-check","--disable-background-networking","about:blank"], profile: profileDir, timeoutMs: 60000, expectedDialogs: [
            "Review the current saved values beside your preserved draft. Matching values do not prove an earlier save committed. Send one new explicit save with this fresh revision?",
            "Review current saved and active observations beside your preserved draft. Send one new explicit save using the fresh revision?"
        ]}));await client.send("Page.enable");
        // Install the fixture transport before host-role detection can start Fleet reads.
        await client.send("Page.addScriptToEvaluateOnNewDocument", {source:`(() => {
            const target={scope:'member',device_id:'a'.repeat(32),boot_id:'b'.repeat(32)};
            window.__snapshot={selected:true,transport:'usb',ready:true,management_available:true,host_utc_valid:true,phase:'idle',session_phase:'ready',now_ms:'10000',status_observed_ms:'9000',remote:{output_active:false},owns:false,
                identity:{device_id:target.device_id,boot_id:target.boot_id},common_name:'workbench-pico.local',common_name_confirmed:true,name_pending_restart:false,
                usb:{management:{connected:true,time:{accepted:true,selected:true,uncertainty_ns:'2400000',observed_ms:'9000'}},hostname:{saved:'workbench-pico.local'}}};
            window.__mutations=[];
            window.__catalog={scope:'wsprrypi-device-catalog/1',profiles:[{id:'c'.repeat(32),name:'Saved precision Pico',method:'manual',settings:{Transport:'usb',Endpoint:'/dev/serial/by-id/pico-if02','USB Serial':'PICO123','USB Vendor ID':51966,'USB Product ID':16402,'Device ID':'a'.repeat(32)}}],active_id:'c'.repeat(32)};
            const originalFetch=window.fetch;
            window.fetch=async(url,options={})=>{
                const requestPath=String(url);
                // The fixture router owns the verified role and global maintenance readback.
                if(requestPath.endsWith('/version') || requestPath.endsWith('/api/control/v1/status')) return originalFetch(url,options);
                if(options.method && options.method!=='GET') {
                    window.__mutations.push({url:String(url),body:JSON.parse(options.body||'{}')});
                    if(String(url).endsWith('/host/devices') && options.method==='POST') {
                        const body=JSON.parse(options.body);
                        window.__catalog.profiles[0].settings=body.settings;
                        window.__catalog.profiles[0].name=body.name;
                    }
                }
                const path=requestPath;if(path.endsWith('/member/logging') && window.__loggingConflict)return {ok:false,status:412,headers:{get:()=>''},json:async()=>({error:{code:'revision_conflict'}})};const header={get:()=> '\\"usb-r1\\"'};
                let value=path.endsWith('/api/control/v1/status')?window.__snapshot:
                    path.endsWith('/member/management')?{carrier:'usb_physical',connected:true,host:'',selection_id:'f'.repeat(32),session:null}:
                    path.endsWith('/member/hostname')?{schema:'hostname',target,saved:'workbench-pico.local',active:'workbench-pico.local',default:'wsprrypico-aaaaaaaa.local',writable:true,pending_restart:false}:
                    path.endsWith('/member/progress')?{schema:'progress',target,draft_revision:'1',config_revision:'0',profile_revision:'0',fields:{callsign:'AA0NT'},last_receipt:null,last_outcomes:{},applied_station:null,station:{callsign:'AA0NT',locator:null,power_dbm:null},station_complete:false,complete:false,apply_domains:{all:false,drive:false,network:false,radio:false,station:false},wspr_plan:null,schedule_enabled:false,matches_applied:false,schedule_suspended:true}:
                    path.endsWith('/member/logging')?{schema:'logging',target,saved:{enabled:true,maximum_severity:6},active:{enabled:true,maximum_severity:6,streaming:false,dropped:'0'}}:
                    path.endsWith('/member/wifi')?{schema:'wifi',target,wifi:null,pending_restart:false,storage_healthy:true}:
                    path.endsWith('/host/devices')?window.__catalog:
                    path.endsWith('/host/discovery')?(window.__discovery || {available:false,candidates:[],reason:'USB workflow'}):{};
                return {ok:true,status:200,headers:header,json:async()=>value?.schema?{contract:'Wsprry-Control/1',...value}:value};
            };
        })()`});
        await client.send("Page.navigate", {url}, 60000);
        const evaluate=async expression=>{const result=await client.send("Runtime.evaluate",{expression,awaitPromise:true,returnByValue:true});if(result.exceptionDetails)throw new Error(result.exceptionDetails.exception?.description||result.exceptionDetails.text);return result.result.value;};
        await waitFor(async()=>await evaluate('document.readyState==="complete" && window.ControllerMode?.transmitter && window.PicoFirmwareSafety?.locked===false && !!window.DeviceCatalogUi && !!window.PicoUsbSettingsEditor'),"USB scripts and verified host");
        await evaluate(`(() => {
            configAutosaveSuspended=true;clearPendingPopulateConfigRetry();clearWebSocketReconnectTimer();
            backendCurrentlyConnected=true;websocketCurrentlyConnected=true;syncConnectionAlert();clearBackendStatus('runtime');clearConfigLoadFailureState();
            // Explicit reusable-component fixture; production target routing is
            // exercised separately by the independent controller pair.
            document.getElementById('fleet-pane').append(document.getElementById('pico-target-template').content.cloneNode(true));
            PicoManagementEditor.mount(window);PicoUsbSettingsEditor.mount(window);
            DeviceCatalogUi.populate({Transport:'usb',Endpoint:'/dev/serial/by-id/pico-if02','USB Serial':'PICO123','USB Vendor ID':51966,'USB Product ID':16402,'Device ID':'a'.repeat(32)});
            bootstrap.Tab.getOrCreateInstance(document.getElementById('transmitter-hardware-tab')).show();bootstrap.Tab.getOrCreateInstance(document.getElementById('fleet-tab')).show();

            PicoManagement.setAvailability(true,true);PicoUsbSettings.setAvailability(true);
            document.getElementById('pico-management').open=true;
        })()`);

        // Native metadata failures and a healthy empty inventory are distinct.
        // These mocked replies qualify presentation, not physical USB access.
        for(const [availability,usb,expected] of [
            ['unavailable',{available:false,candidates:[],reason:'USB discovery is unavailable on this host.'},'USB discovery is unavailable on this host'],
            ['empty',{available:true,candidates:[]},'No USB Pico is attached.']
        ]) {
            await evaluate(`window.__discovery={available:false,candidates:[],reason:'Network discovery unavailable',usb:${JSON.stringify(usb)}};window.dispatchEvent(new Event('pageshow'))`);
            await waitFor(async()=>await evaluate(`document.getElementById('fleet-discovery-status').textContent.includes(${JSON.stringify(expected)})`),`USB discovery ${availability}`);
            for(const [name,width,height] of [['desktop',1440,1100],['mobile',390,844]]) {
                await client.send('Emulation.setDeviceMetricsOverride',{width,height,deviceScaleFactor:1,mobile:name==='mobile'});
                for(const theme of ['light','dark']) {
                    await evaluate(`applyThemePreference('${theme}');document.getElementById('fleet-discovery-status').scrollIntoView({block:'center',behavior:'instant'})`);
                    await client.settleRendering();
                    await waitFor(async()=>await evaluate(`(()=>{const e=document.getElementById('fleet-discovery-status');if(!e.getClientRects().length)return false;for(let p=e;p;p=p.parentElement){const s=getComputedStyle(p);if(s.display==='none'||s.visibility!=='visible'||Number(s.opacity)<0.999)return false;}return true})()`),`visible discovery ${availability}/${name}/${theme}`);
                    await evaluate("document.getElementById('fleet-discovery-status').scrollIntoView({block:'center',behavior:'instant'})");
                    await client.settleRendering();
                    assert.equal(await evaluate('document.documentElement.scrollWidth<=innerWidth'),true,`${availability}/${name}/${theme} overflow`);
                    const shot=await client.send('Page.captureScreenshot',{format:'png'});
                    fs.writeFileSync(path.join(output,`discovery-${availability}-${name}-${theme}.png`),Buffer.from(shot.data,'base64'));
                }
            }
        }
        await waitFor(async()=>await evaluate("!document.getElementById('pico-usb-load').matches(':disabled')"),"USB read ready");
        await evaluate("document.getElementById('pico-usb-load').click()");
        await waitFor(async()=>await evaluate("document.getElementById('pico-usb-feedback').textContent.includes('No saved Wi-Fi')"),"USB no-network state");
        // The standalone fixture owns availability; production uses its captured target handle.
        await evaluate("PicoManagement.setAvailability(true,true)");
        await waitFor(async()=>await evaluate("!document.getElementById('pico-usb-progress-load').disabled"),"station progress ready after connection read");
        await evaluate("document.getElementById('pico-usb-progress-load').click()");
        await waitFor(async()=>await evaluate("document.getElementById('pico-usb-progress-state').textContent.includes('station incomplete')"),"partial saved progress");
        await evaluate("document.getElementById('pico-usb-logging-read').click()");
        await waitFor(async()=>await evaluate("!document.getElementById('pico-usb-logging-save').disabled"),"logging readback through shipped controls");
        const findings=[];
        for(const [name,width,height] of [["desktop",1440,1100],["mobile",390,844]]) {
            await client.send("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:name==="mobile"});
            for(const theme of ["light","dark"]) {
                await evaluate(`applyThemePreference('${theme}');document.getElementById('pico-usb-settings').scrollIntoView({block:'start',behavior:'instant'});window.scrollBy(0,-110)`);
                await client.settleRendering();
                assert.equal(await evaluate('document.documentElement.scrollWidth<=innerWidth'),true,`${name}/${theme} horizontal overflow`);
                await evaluate("document.getElementById('pico-usb-logging-controls').open=true;document.getElementById('pico-usb-logging-enabled').focus()");
                assert.equal(await evaluate("document.activeElement.id"),'pico-usb-logging-enabled',await evaluate("JSON.stringify((()=>{const a=[];for(let e=document.getElementById('pico-usb-logging-enabled');e;e=e.parentElement)a.push({id:e.id,cls:e.className,hidden:e.hidden,disabled:e.disabled,display:getComputedStyle(e).display});return a;})())"));
                assert.equal(await evaluate('document.documentElement.scrollWidth<=innerWidth'),true,'full-page logging controls fit');
                assert.equal(await evaluate('document.getElementById("fleet-tab").textContent.trim()'),"Fleet","shipped Fleet navigation label");
                assert.equal(await evaluate('document.getElementById("fleet-pane").classList.contains("active")'),true);
                assert.equal(await evaluate('document.getElementById("pico-usb-wifi-save").disabled'),false);
                const state=await evaluate(`(() => {const input=document.getElementById('pico-usb-ssid'),s=getComputedStyle(input),r=input.getBoundingClientRect();input.focus();return {font:s.fontSize,height:r.height,width:r.width,focus:document.activeElement===input};})()`);
                assert(state.focus&&state.height>0&&state.width>150,JSON.stringify(state));findings.push({name,theme,...state});
                await evaluate("document.getElementById('pico-usb-progress-heading').scrollIntoView({block:'start',behavior:'instant'});window.scrollBy(0,-120)");
                const shot=await client.send("Page.captureScreenshot",{format:"png"});fs.writeFileSync(path.join(output,`${name}-${theme}.png`),Buffer.from(shot.data,"base64"));
            }
        }
        await evaluate("window.__loggingConflict=true;document.getElementById('pico-usb-logging-read').click()");
        await waitFor(async()=>await evaluate("document.getElementById('pico-usb-logging-status').textContent.includes('changed elsewhere')"),"authoritative logging conflict feedback");
        assert.equal(await evaluate("document.getElementById('pico-usb-logging-save').disabled"),true);
        for(const [name,width,height] of [["desktop",1440,1100],["mobile",390,844]]) {
            await client.send("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:name==="mobile"});
            for(const theme of ["light","dark"]) {
                await evaluate(`(async()=>{applyThemePreference('${theme}');document.activeElement?.blur();await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));document.getElementById('pico-usb-logging-status').scrollIntoView({block:'center',behavior:'instant'});await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));})()`);
                assert.equal(await evaluate('document.documentElement.scrollWidth<=innerWidth'),true,'logging refusal fits full page');
                assert.equal(await evaluate("(()=>{const r=document.getElementById('pico-usb-logging-status').getBoundingClientRect();return r.bottom>110 && r.top<innerHeight-40;})()"),true,'logging refusal is visible in the captured viewport');
                assert.equal(await evaluate("document.getElementById('pico-usb-logging-status').closest('fieldset:disabled')"),null,'refusal stays outside disabled controls');
                const shot=await client.send("Page.captureScreenshot",{format:"png"});fs.writeFileSync(path.join(output,`logging-conflict-${name}-${theme}.png`),Buffer.from(shot.data,"base64"));
            }
        }
        assert.equal(await evaluate("window.__mutations.length"),0,"USB reads and logging conflict cannot mutate settings");
        assert.equal(await evaluate("Object.hasOwn(buildConfigPayload(),'Unknown Section')"),false,"Private legacy fields stay outside public configuration");
        // Actual shared editor and Pi wrapper produce the current protected
        // resource request; the paired suite separately exercises its real carrier.
        await evaluate(`(() => {
            const previous=window.fetch;window.__graySettings={enabled:false,day:true,night:true,ordinary_gps:false,day_message_nhz:null,night_message_nhz:null,windows:WsprryGrayLine.defaults(),lists:{basic:'20m',day:'',night:'',morning:'',evening:''}};window.__draft=null;window.__grayRevision=1;window.__grayWrites=[];
            window.fetch=async(url,options={})=>{
                if(!String(url).endsWith('/member/solar'))return previous(url,options);
                if(options.method==='PUT') {
                    const body=JSON.parse(options.body);window.__grayWrites.push({body,revision:options.headers['If-Match']});
                    if(window.__delaySolar)await new Promise(resolve=>{window.__delaySolar=false;window.__releaseSolar=resolve;});
                    // Production C++ serializes object keys in sorted order.
                    const sorted=value=>Array.isArray(value)?value.map(sorted):value&&typeof value==='object'?Object.fromEntries(Object.keys(value).sort().map(key=>[key,sorted(value[key])])):value;
                    if(body.edit.action==='stage')window.__draft=sorted(body.edit.settings);else{window.__graySettings=window.__draft;window.__draft=null;}window.__grayRevision++;
                }
                return {ok:true,status:200,headers:{get:()=> '"gray-'+window.__grayRevision+'"'},json:async()=>({contract:'Wsprry-Control/1',schema:'solar',
                    target:{scope:'member',device_id:'a'.repeat(32),boot_id:'b'.repeat(32)},applied:window.__graySettings,draft:window.__draft,storage_healthy:true,selection:window.__graySettings.windows.morning.enabled?'basic':'unconfigured'})};
            };
            PicoManagement.setAvailability(true,true);document.getElementById('pico-management').open=true;
            document.querySelector('#pico-gray-line-controls [data-action="read"]').click();
        })()`);
        await waitFor(async()=>await evaluate(`!document.querySelector('#pico-gray-line-controls [data-solar="morning"]').matches(':disabled')`),'gray-line readback');
        const migrate = `document.querySelector('#pico-gray-line-controls [data-action="migrate"]')`;
        assert.equal(await evaluate(migrate+'.hidden'),false);
        async function captureSolar(prefix) {
            for(const [name,width,height] of [['desktop',1440,1100],['mobile',390,844]]) {
                await client.send('Emulation.setDeviceMetricsOverride',{width,height,deviceScaleFactor:1,mobile:name==='mobile'});
                for(const theme of ['light','dark']) {
                    await evaluate(`applyThemePreference('${theme}');document.getElementById('pico-management').open=true;document.getElementById('pico-gray-line-controls').scrollIntoView({block:'start',behavior:'instant'})`);
                    await client.settleRendering();
                    assert.equal(await evaluate('document.documentElement.scrollWidth<=innerWidth'),true);
                    const clip=await evaluate(`(()=>{const r=document.getElementById('pico-gray-line-controls').getBoundingClientRect();return {x:0,y:r.top+scrollY,width:innerWidth,height:Math.ceil(r.height),scale:1}})()`);
                    assert(clip.height>200);
                    const shot=await client.send('Page.captureScreenshot',{format:'png',clip,captureBeyondViewport:true});
                    fs.writeFileSync(path.join(output,`${prefix}-${name}-${theme}.png`),Buffer.from(shot.data,'base64'));
                }
            }
        }
        await captureSolar('solar-migration');
        await evaluate(migrate+'.click()');
        await waitFor(()=>evaluate(`window.__grayWrites.length===1 && !document.querySelector('#pico-gray-line-controls [data-action="save"]').disabled`),'unchanged legacy settings staged');
        assert.equal(await evaluate('window.__grayWrites[0].body.edit.action'),'stage');
        assert.deepEqual(await evaluate('window.__draft'),await evaluate('window.__graySettings'));
        assert.equal(await evaluate(migrate+'.hidden'),true);
        await evaluate(`(()=>{const input=document.querySelector('#pico-gray-line-controls [data-solar="morning"]');input.checked=true;input.dispatchEvent(new Event('input',{bubbles:true}));document.querySelector('#pico-gray-line-controls [data-action="save"]').click();})()`);
        await waitFor(async()=>await evaluate(`window.__grayWrites.length===2 && document.querySelector('#pico-gray-line-controls [role="status"]').textContent.includes('Draft saved')`),'gray-line save');
        const grayWrite=await evaluate('window.__grayWrites[1]');
        assert.equal(grayWrite.body.contract,'Wsprry-Control/1');assert.equal(grayWrite.body.schema,'solar');
        assert.deepEqual(grayWrite.body.target,{scope:'member',device_id:'a'.repeat(32),boot_id:'b'.repeat(32)});
        assert.equal(grayWrite.body.edit.settings.windows.morning.enabled,true);assert.equal(grayWrite.revision,'"gray-2"');
        assert.equal(grayWrite.body.edit.action,'stage');
        assert.equal(await evaluate('window.__graySettings.windows.morning.enabled'),false);
        await evaluate(`document.querySelector('#pico-gray-line-controls [data-action="save"]').click()`);
        await waitFor(()=>evaluate('window.__grayWrites.length===3 && window.__graySettings.windows.morning.enabled'),'explicit Solar Apply');
        await captureSolar('gray-line');
        await evaluate(`(()=>{
            window.__editSolar=value=>{
                const field=document.querySelector('#pico-gray-line-controls [data-solar="dayList"]');
                field.value=value;
                for(const event of ['input','change'])field.dispatchEvent(new Event(event,{bubbles:true}));
            };
            window.__delaySolar=true;
            const original=window.setTimeout;
            window.setTimeout=(fn,ms,...args)=>{
                if(ms===800){window.__stageSolar=fn;return 0;}
                return original(fn,ms,...args);
            };
            __editSolar('40m');
        })()`);
        assert.equal(await evaluate('window.__grayWrites.length'),3);
        await evaluate('window.__stageSolar()');
        await waitFor(()=>evaluate('!!window.__releaseSolar'),'first draft awaiting acknowledgement');
        await evaluate("window.__editSolar('40m 0 20m');window.__stageSolar();");
        assert.equal(await evaluate('window.__grayWrites.length'),4);
        await evaluate('window.__releaseSolar()');
        await waitFor(()=>evaluate('window.__grayWrites.length===5 && window.__draft.lists.day==="40m 0 20m"'),'newer entries staged on confirmed revision');
        assert.equal(await evaluate('window.__grayWrites[4].revision'),'"gray-5"');
        assert.equal(await evaluate('window.__graySettings.lists.day'),'');
        console.log('Shipped Solar editor: target/revision/contract producer, confirmed save, desktop/mobile and both themes passed');
        fs.writeFileSync(path.join(output,"checks.json"),JSON.stringify(findings,null,2)+"\n");
        console.log("Rendered USB no-network, progress, logging conflict, public configuration isolation, and gray-line editor at desktop/mobile in light/dark passed");
        console.log(output);
    } catch(error) {failure=error;throw error;} finally {
        await finishFixture({failure: failure, client, browser: chrome, php, profile: profileDir});
    }
}
main().catch(error=>{console.error(error);process.exitCode=1;});
