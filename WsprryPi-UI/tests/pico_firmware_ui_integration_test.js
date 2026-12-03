// SPDX-License-Identifier: MIT
// Hardware-free rendered Pico network workflow with mocked HTTP responses.
"use strict";

const assert = require("node:assert/strict");
const http = require("node:http");
const net = require("node:net");
const path = require("node:path");
const { spawnFixtureChild, waitForSpawn, childDiagnostic, spawnIsolatedProcess, stopIsolatedProcess, stopChild } = require("./browser_fixture_process.js");
const WebSocket = require("ws");

const UI_ROOT = path.resolve(__dirname, "..");

function freePort() {
    return new Promise((resolve, reject) => {
        const server = net.createServer();
        server.once("error", reject);
        server.listen(0, "127.0.0.1", () => {
            const { port } = server.address();
            server.close((error) => error ? reject(error) : resolve(port));
        });
    });
}

function getJson(url) {
    return new Promise((resolve, reject) => {
        http.get(url, (response) => {
            let body = "";
            response.setEncoding("utf8");
            response.on("data", (chunk) => { body += chunk; });
            response.on("end", () => {
                try {
                    resolve(JSON.parse(body));
                } catch (error) {
                    reject(error);
                }
            });
        }).on("error", reject);
    });
}

function getStatus(url) {
    return new Promise((resolve, reject) => {
        http.get(url, (response) => {
            response.resume();
            response.on("end", () => resolve(response.statusCode));
        }).on("error", reject);
    });
}

async function waitFor(check, description, timeoutMs = 10000) {
    const deadline = Date.now() + timeoutMs;
    let lastError;
    while (Date.now() < deadline) {
        try {
            const value = await check();
            if (value) return value;
        } catch (error) {
            lastError = error;
        }
        await new Promise((resolve) => setTimeout(resolve, 50));
    }
    throw new Error(`Timed out waiting for ${description}${lastError ? `: ${lastError.message}` : ""}`);
}

class CdpClient {
    constructor(url) {
        this.socket = new WebSocket(url);
        this.nextId = 1;
        this.pending = new Map();
        this.dialogs = [];
        this.dialogError = null;
        const reviewDialogs = new Set([
            "Review the current saved values beside your preserved draft. Matching values do not prove an earlier save committed. Send one new explicit save with this fresh revision?",
            "Review current saved and active observations beside your preserved draft. Send one new explicit save using the fresh revision?"
        ]);
        const failDialog = error => {
            this.dialogError = error;
            for (const { reject } of this.pending.values()) reject(error);
            this.pending.clear();
        };
        this.socket.on("message", (raw) => {
            const message = JSON.parse(raw);
            if (message.method === 'Page.javascriptDialogOpening') {
                const expected = message.params.type === 'confirm' && reviewDialogs.has(message.params.message);
                this.dialogs.push(message.params.message);
                if (!expected) failDialog(new Error(`Unexpected browser dialog: ${message.params.type}: ${message.params.message}`));
                void this.send('Page.handleJavaScriptDialog', { accept: expected }).catch(failDialog);
                return;
            }
            if (!message.id || !this.pending.has(message.id)) return;
            const { resolve, reject } = this.pending.get(message.id);
            this.pending.delete(message.id);
            if (message.error) reject(new Error(message.error.message));
            else resolve(message.result);
        });
    }

    async open() {
        if (this.socket.readyState === WebSocket.OPEN) return;
        await new Promise((resolve, reject) => {
            this.socket.once("open", resolve);
            this.socket.once("error", reject);
        });
    }

    send(method, params = {}) {
        const id = this.nextId++;
        return new Promise((resolve, reject) => {
            this.pending.set(id, { resolve, reject });
            this.socket.send(JSON.stringify({ id, method, params }));
        });
    }

    close() {
        this.socket.close();
    }
}

async function main() {
    const fs=require("node:fs"),os=require("node:os");
    const phpPort=await freePort(),debugPort=await freePort();
    const url=`http://127.0.0.1:${phpPort}/index.php?page=config`;
    const output=path.resolve(UI_ROOT,"../src/build/management-network/ui-firmware");fs.mkdirSync(output,{recursive:true});
    const profileDir=fs.mkdtempSync(path.join(os.tmpdir(),"wsprrypi-firmware-ui-"));
    let php,chrome,client;
    try {
        php=spawnFixtureChild("php",["-S",`127.0.0.1:${phpPort}`,"-t","data","tests/browser_fixture_router.php"],{cwd:UI_ROOT});
        await waitForSpawn(php);await waitFor(async()=>await getStatus(url)===200,"PHP fixture");
        chrome=spawnIsolatedProcess(process.env.CHROME_BIN || (process.platform==="darwin"?"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome":"chromium"),
            ["--headless","--no-sandbox","--disable-gpu","--no-first-run","--no-default-browser-check","--disable-background-networking",`--remote-debugging-port=${debugPort}`,`--user-data-dir=${profileDir}`,url]);
        await waitForSpawn(chrome);
        const page=await waitFor(async()=>(await getJson(`http://127.0.0.1:${debugPort}/json`)).find(p=>p.type==="page"),"Chrome",60000);
        client=new CdpClient(page.webSocketDebuggerUrl);await client.open();await client.send("Page.enable");
        const evaluate=async expression=>{const result=await client.send("Runtime.evaluate",{expression,awaitPromise:true,returnByValue:true});if(result.exceptionDetails)throw new Error(result.exceptionDetails.exception?.description||result.exceptionDetails.text);return result.result.value;};
        await waitFor(async()=>await evaluate('document.readyState==="complete" && !!window.DeviceCatalogUi && !!window.PicoFirmware'),"firmware scripts");
        await evaluate(`(() => {
            configAutosaveSuspended=true;clearPendingPopulateConfigRetry();clearWebSocketReconnectTimer();
            backendCurrentlyConnected=true;websocketCurrentlyConnected=true;syncConnectionAlert();clearBackendStatus('runtime');clearConfigLoadFailureState();
            window.__snapshot={selected:true,transport:'usb',ready:true,management_available:true,host_utc_valid:true,phase:'idle',session_phase:'ready',now_ms:'10000',status_observed_ms:'9000',remote:{output_active:false},owns:false,identity:{device_id:'c'.repeat(32),boot_id:'b'.repeat(32)}};
            window.__base={serial:'1545B6EFBF78028C',device_id:'c'.repeat(32),installed_version:'0.1.0-ci.39084514130.1',selection_id:'fixture-selection',running:false,maintenance:false};
            window.__fw={...__base};window.__requests=[];
            window.fetch=async(url,options={})=>{
                if(String(url).endsWith('/member/firmware')) {
                    if(options.method==='POST')window.__requests.push(JSON.parse(options.body));
                    return {ok:true,status:200,headers:{get:()=>''},json:async()=>window.__fw};
                }
                const value=String(url).endsWith('/api/control/v1/status')?window.__snapshot:
                    String(url).endsWith('/host/devices')?{scope:'wsprrypi-device-catalog/1',profiles:[],active_id:null}:
                    String(url).endsWith('/host/discovery')?{available:false,candidates:[],reason:'fixture'}:{};
                return {ok:true,status:200,headers:{get:()=>''},json:async()=>value===window.__snapshot ? {host:{...value,firmware_maintenance:window.__fw.maintenance===true}} : value};
            };
            DeviceCatalogUi.populate({Transport:'usb',Endpoint:'/dev/serial/by-id/pico-if02','USB Serial':'1545B6EFBF78028C','USB Vendor ID':51966,'USB Product ID':16402,'Device ID':'c'.repeat(32)});
            DeviceCatalogUi.select(true);bootstrap.Tab.getOrCreateInstance(document.getElementById('fleet-tab')).show();

            PicoFirmware.setAvailability(true);document.getElementById('pico-firmware').open=true;
            window.confirm=()=>true;
        })()`);
        await waitFor(async()=>await evaluate("getComputedStyle(document.getElementById('fleet-pane')).opacity==='1'"),"Fleet tab transition");
        assert.equal(await evaluate("document.getElementById('pico-firmware-branch').value"),"main");
        assert.equal(await evaluate("document.getElementById('pico-firmware-source').value"),"");
        assert.equal(await evaluate("document.getElementById('pico-firmware-version').value"),"");
        assert.equal(await evaluate("document.getElementById('pico-firmware-version-field').hidden"),true);
        await evaluate(`document.getElementById('pico-firmware-read').click()`);
        await waitFor(async()=>await evaluate("document.getElementById('pico-firmware-read-status').textContent.includes('Status read at')"),"firmware status read");
        assert.equal(await evaluate("document.getElementById('pico-firmware-plan').disabled"),true);
        for (const [name,width,height] of [["desktop",1440,1100],["mobile",390,844]]) {
            await client.send("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:name==="mobile"});
            for (const theme of ["light","dark"]) {
                await evaluate(`(async()=>{applyThemePreference('${theme}');await document.fonts.ready;await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));document.getElementById('pico-firmware').scrollIntoView({block:'start',behavior:'instant'});window.scrollBy(0,-110);await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));})()`);
                await waitFor(async()=>await evaluate("(()=>{const r=document.getElementById('pico-firmware-source').getBoundingClientRect();return r.top>110 && r.bottom<innerHeight-40;})()"),"firmware source visible in capture");
                assert.equal(await evaluate("document.getElementById('pico-firmware-source').value"),"");
                assert.equal(await evaluate('document.documentElement.scrollWidth<=innerWidth'),true,`${name}/${theme} firmware default fits`);
                const shot=await client.send("Page.captureScreenshot",{format:"png"});
                fs.writeFileSync(path.join(output,`default-${name}-${theme}.png`),Buffer.from(shot.data,"base64"));
            }
        }
        await evaluate("document.getElementById('pico-firmware-source').value='version';document.getElementById('pico-firmware-source').dispatchEvent(new Event('change'))");
        assert.equal(await evaluate("document.getElementById('pico-firmware-plan').disabled"),true);
        assert.equal(await evaluate("window.__requests.length"),0);
        for (const version of ["v1.0.0-rc.3", "1.0.0-rc.3"]) {
            await evaluate(`document.getElementById('pico-firmware-version').value=${JSON.stringify(version)};document.getElementById('pico-firmware-version').dispatchEvent(new Event('change'));document.getElementById('pico-firmware-plan').click()`);
            await waitFor(async()=>await evaluate("!document.getElementById('pico-firmware-plan').disabled"),"version normalization");
            assert.equal(await evaluate("window.__requests.at(-1).version"),"1.0.0-rc.3");
            assert.equal(await evaluate("document.getElementById('pico-firmware-version').value"),"1.0.0-rc.3");
        }
        const states={
            checked:{operation:'plan',plan_id:'fixture-plan',result:{ok:true,branch:'main',version:'1.0.0-rc.3',source:'b4e966797cf016f6b8ed873dbe638522fc4d81c7',workflow:{run_id:43598991515,attempt:1}}},
            pending:{operation:'upgrade',running:true,maintenance:true,result:null},
            bootstrap_pending:{operation:'plan',running:true,result:null},
            bootstrap_unavailable:{operation:'plan',result:{ok:false,recovery_required:false,error:'No verified compatible Pico USB installer is available in recent devel CI runs; retry after compatible software verification completes'}},
            refusal:{operation:'plan',result:{ok:false,error:'No verified main CI download is available.'}},
            failure:{operation:'upgrade',maintenance:true,recovery_plan_id:'fixture-plan',recovery_version:'0.1.0-ci.40000000000.1',result:{ok:false,error:'Saved semantic state differs after reboot; keep member in maintenance'}},
            reconnect:{operation:'recover',maintenance:true,recovery_plan_id:'fixture-plan',recovery_version:'0.1.0-ci.40000000000.1',result:{ok:false,error:'Firmware verified; Pi reconnection remains unconfirmed.'}},
            success:{operation:'upgrade',result:{ok:true,version:'0.1.0-ci.40000000000.1'}},
            erase_ready:{result:null},
            erase_waiting:{operation:'erase',maintenance:true,recovery_operation:'erase',manual_bootsel_required:true,recovery_plan_id:'erase-plan',result:{ok:true,operation:'erase',stage:'awaiting_bootsel'}},
            erase_running:{operation:'recover',running:true,maintenance:true,recovery_operation:'erase',result:null},
            erase_failure:{operation:'recover',maintenance:true,recovery_operation:'erase',recovery_plan_id:'erase-plan',result:{ok:false,operation:'erase',error:'Full flash comparison failed'}},
            erased:{operation:'recover',result:{ok:true,operation:'erase',erase_verified:true,erased_bytes:4194304}}
        };
        const findings=[];
        for(const [name,width,height] of [["desktop",1440,1100],["mobile",390,844]]) {
            await client.send("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:name==="mobile"});
            for(const theme of ["light","dark"]) for(const [state,value] of Object.entries(states)) {
                await evaluate(`applyThemePreference('${theme}');window.__fw={...window.__base,...${JSON.stringify(value)}};document.getElementById('pico-firmware-read').click()`);
                await waitFor(async()=>await evaluate("document.getElementById('pico-firmware-read').disabled===false"),`${name}/${theme}/${state} firmware status read`);
                await waitFor(async()=>await evaluate("PicoFirmwareSafety.locked===(__fw.maintenance===true || __fw.running===true && __fw.operation!=='plan')"),"host maintenance observation");
                await evaluate("document.getElementById('pico-firmware-erase').closest('details').open=true");
                await evaluate("document.getElementById('pico-firmware').scrollIntoView({block:'start',behavior:'instant'});window.scrollBy(0,-110)");
                await new Promise(resolve=>setTimeout(resolve,100));
                const observed=await evaluate(`(() => {const b=document.getElementById('pico-firmware-upgrade'),r=b.getBoundingClientRect();return {overflow:document.documentElement.scrollWidth>innerWidth,installDisabled:b.disabled,recoverHidden:document.getElementById('pico-firmware-recover').hidden,buttonHeight:r.height,text:document.getElementById('pico-firmware-feedback').textContent};})()`);
                if(observed.buttonHeight<36) {
                    const diagnostic=await evaluate(`(() => {let e=document.getElementById('pico-firmware-upgrade');const a=[];for(;e;e=e.parentElement)a.push({id:e.id,tag:e.tagName,hidden:e.hidden,open:e.open,display:getComputedStyle(e).display});return a;})()`);
                    const shot=await client.send("Page.captureScreenshot",{format:"png"});fs.writeFileSync(path.join(output,"fixture-failure.png"),Buffer.from(shot.data,"base64"));
                    throw Error(`${name}/${theme}/${state}: hidden firmware control: ${JSON.stringify(diagnostic)}`);
                }
                assert(!observed.overflow,`${name}/${theme}/${state} horizontal overflow`);assert(observed.buttonHeight>=36);
                assert.equal(observed.installDisabled,state!=="checked",`${name}/${theme}/${state} installation gate`);assert.equal(observed.recoverHidden,!value.maintenance);
                if(state==="checked") {
                    assert.match(observed.text,/Checked 1\.0\.0-rc\.3/);
                    assert.match(observed.text,/b4e966797cf016f6b8ed873dbe638522fc4d81c7/);
                    assert.match(observed.text,/43598991515\/1/);
                }
                findings.push({name,theme,state,...observed});
                const shot=await client.send("Page.captureScreenshot",{format:"png"});fs.writeFileSync(path.join(output,`${name}-${theme}-${state}.png`),Buffer.from(shot.data,"base64"));
                if(name==="mobile" && ["erase_waiting","erased","bootstrap_pending","bootstrap_unavailable"].includes(state)) {
                    await evaluate("document.getElementById('pico-firmware-feedback').scrollIntoView({block:'center',behavior:'instant'})");
                    const detail=await client.send("Page.captureScreenshot",{format:"png"});fs.writeFileSync(path.join(output,`${name}-${theme}-${state}-detail.png`),Buffer.from(detail.data,"base64"));
                }
            }
        }
        fs.writeFileSync(path.join(output,"checks.json"),JSON.stringify(findings,null,2)+"\n");
        console.log("Actual firmware UI rendered at desktop/mobile light/dark, including full erase preparation, BOOTSEL, verification, failure and blank completion; no overflow; buttons and recovery gates passed");console.log(output);
    } finally {
        if(client)client.close();if(chrome)await stopIsolatedProcess(chrome);if(php)await stopChild(php);
        fs.rmSync(profileDir,{recursive:true,force:true});
    }
}
main().catch(error=>{console.error(error);process.exitCode=1;});
