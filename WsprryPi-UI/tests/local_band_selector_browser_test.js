"use strict";

const { waitForPhp, createBrowserProfile, freePort, waitFor, launchBrowser, finishFixture, spawnFixtureChild, waitForSpawn, reloadDocument } = require("./browser_harness.js");

const assert = require("node:assert/strict");
const fs = require("node:fs");
const http = require("node:http");
const path = require("node:path");

const UI_ROOT = path.resolve(__dirname, "..");


async function main() {
    let page;
    const profileDir = createBrowserProfile();
    const phpPort = await freePort();
    let php, chromium, client, failure;
    const evidence = process.env.WSPRRYPI_SELECTOR_EVIDENCE_DIR;
    if (evidence) fs.mkdirSync(evidence, {recursive:true});
    async function evaluate(expression) {
        const result = await client.send("Runtime.evaluate", {expression, returnByValue:true, awaitPromise:true});
        if (result.exceptionDetails) throw Error(result.exceptionDetails.exception?.description || result.exceptionDetails.text);
        return result.result.value;
    }
    async function reloadConfig() {
        await reloadDocument(client);
        await waitFor(()=>evaluate('document.readyState==="complete" && !!window.LocalBandSelector'), "fresh configuration page");
    }
    try {
        php = spawnFixtureChild("php", ["-S", `127.0.0.1:${phpPort}`, "-t", "data", "tests/browser_fixture_router.php"], {cwd:UI_ROOT});
        await waitForSpawn(php);
        await waitForPhp(php, `http://127.0.0.1:${phpPort}/index.php?page=config`, "PHP fixture");
        ({browser: chromium, client, page} = await launchBrowser({executable: process.env.CHROME_BIN || (process.platform==='darwin' ? '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome' : 'chromium'), args: ['--headless','--no-sandbox','--disable-gpu','about:blank'], profile: profileDir}));
        const cases = require("../../src/device_management/contract/control-controller-vectors.json").cases;
        const readyHost = {...cases.find(v=>v.name==="P209 native recovery readiness").value,
            role:"transmitter", state:"ready", recovery_editable:false};
        await client.send("Page.addScriptToEvaluateOnNewDocument",{source:`
            const fixtureFetch = window.fetch.bind(window);
            window.fetch=(url,options)=>String(url).endsWith("/host/readiness")
                ? Promise.resolve(new Response(JSON.stringify(${JSON.stringify(readyHost)})))
                : fixtureFetch(url,options);
        `});
        await client.send('Page.navigate',{url:`http://127.0.0.1:${phpPort}/index.php?page=config`});
        await waitFor(()=>evaluate('document.readyState==="complete" && !!window.LocalBandSelector'),'configuration UI');
        const noticeHidden = 'document.getElementById("selector-save-notice").hidden';
        assert.equal(await evaluate(noticeHidden), false);
        await reloadConfig();
        assert.equal(await evaluate(noticeHidden), false);
        async function dismissNotice() {
            await waitFor(()=>evaluate('ControllerMode.transmitter && !PicoFirmwareSafety.locked && !ConfigurationRecovery.active'), "local transmitter ready");
            await evaluate('SetupTargets.localLoaded(); document.getElementById("pi-hardware-tab").click()');
            await waitFor(()=>evaluate(`(() => {
                const button = document.getElementById("selector-dismiss-notice");
                return button.getClientRects().length > 0 && !button.matches(":disabled") && !button.closest("[inert]");
            })()`), "dismissal control available");
            await evaluate('document.getElementById("selector-dismiss-notice").click()');
            assert.equal(await evaluate(noticeHidden), true);
        }
        await dismissNotice();
        await reloadConfig();
        assert.equal(await evaluate(noticeHidden), true);
        const storageBlock = await client.send("Page.addScriptToEvaluateOnNewDocument", {source:`Object.defineProperty(window, "localStorage", {get() { throw new DOMException("Storage unavailable", "SecurityError"); }});`});
        await reloadConfig();
        assert.equal(await evaluate(noticeHidden), false);
        await dismissNotice();
        await client.send("Page.removeScriptToEvaluateOnNewDocument", {identifier:storageBlock.identifier});
        await reloadConfig();
        await evaluate('localStorage.removeItem("wsprrypi.bandSelector.saveNoticeDismissed")');
        await reloadConfig();
        await waitFor(()=>evaluate('ControllerMode.transmitter && !PicoFirmwareSafety.locked && !ConfigurationRecovery.active'),"host and maintenance guards");
        await evaluate(`
            // A local HTTP fixture supplies draft and fault state. Only selector
            // requests are intercepted, and the router never forwards requests.
            const el = id => document.getElementById("selector-"+id);
            window.sel = el;
            window.selectorPosts = [];
            window.firstSelectorRead = true;
            window.readGate = new Promise(resolve=>window.releaseRead=resolve);
            SetupTargets.localLoaded();
            window.document.querySelectorAll(".modal.show").forEach(m=>bootstrap.Modal.getInstance(m)?.hide());
            document.querySelectorAll(".modal-backdrop").forEach(m=>m.remove());
            const adapter={identity:"usb:04d8:00dd:serial:"+"45".repeat(32)};
            const p = {route:"i2c",mode:"binary",board:"relay",chip:"pcf8574",mapping:"identity",adapter,
                address:33,speed:{adapter,source:"declared",hz:100000},simple:{"20m":0,"40m":null},
                binary:{"20m":0,"40m":5},inversion_mask:255,idle:0,intermediate:null,
                between_jobs:"idle",release_ms:50,dwell_ms:0,settle_ms:50,lead_ms:200,tail_ms:200,confirmation:{}};
            const view = window.selectorView = {edit_blocked:"",revision:"7",band_selector:p,ptt:{enabled:true,pin:17,active_high:false},
                status:{active:{...p,address:32},active_route:"i2c",restart_required:false,output:{fault:"Adapter unavailable.",commanded_state_known:false,intended_pattern:5,last_written_byte:250}}};
            const originalFetch=window.fetch.bind(window);
            window.fetch=async (url,options={})=>{
                if(!String(url).endsWith("/config/band-selector"))return originalFetch(url,options);
                if(options.method==="POST"){
                    const request=JSON.parse(options.body);
                    selectorPosts.push(request);
                    if(window.commitThenDisconnect){
                        view.band_selector=request.band_selector;view.ptt=request.ptt;
                        view.revision=String(Number(view.revision)+1);
                        view.status={active:request.band_selector,active_route:request.band_selector.route,active_ptt:request.ptt,output:{}};
                        throw Error("Connection lost after commit");
                    }
                    return new Response("{}",{status:412});
                }
                if (window.refuseRead) return new Response("{}",{status:503});
                if (window.firstSelectorRead) {window.firstSelectorRead=false;await readGate;}
                return new Response(JSON.stringify(view));
            };
            document.getElementById("wsprform").inert=false;
            document.getElementById("wsprform").hidden=false;
            const tab=document.getElementById("pi-hardware-tab");
            tab.disabled=false;bootstrap.Tab.getOrCreateInstance(tab).show();
            el("reload").click();
        `);
        await waitFor(()=>evaluate('!firstSelectorRead'),"first read pending");
        assert.equal(await evaluate('sel("chip").disabled && sel("save").disabled'),true);
        assert.equal(await evaluate('sel("dismiss-notice").matches(":disabled")'), false);
        await evaluate('releaseRead()');
        await waitFor(()=>evaluate('sel("route").value==="i2c"'),"selector loaded");
        await evaluate(`
            window.changeSelector=(key,value)=>{
                const input=sel(key);input.value=value;
                input.dispatchEvent(new Event("input",{bubbles:true}));input.dispatchEvent(new Event("change",{bubbles:true}));
            };
            sel("assignments").open=true;
            changeSelector("band","20m");
        `);
        assert.equal(await evaluate('sel("byte").value'),"0");
        await evaluate('document.querySelectorAll("[data-bit]")[5].click()');
        assert.equal(await evaluate('sel("byte").value'),"4");
        await evaluate('changeSelector("mode","simple");changeSelector("mode","binary")');
        assert.equal(await evaluate('sel("byte").value'),"4");
        assert.equal(await evaluate("selectorPosts.length"),0);
        assert.equal(await evaluate('sel("save").matches(":disabled")'),false);
        await evaluate('sel("save").click()');
        await waitFor(()=>evaluate('sel("feedback").textContent.includes("changed elsewhere")'),"stale revision feedback");
        assert.equal(await evaluate('selectorPosts[0].band_selector.binary["20m"]'),4);
        assert.equal(await evaluate('selectorPosts[0].ptt.pin'),17);
        await evaluate('window.refuseRead=true;sel("reload").click()');
        await waitFor(()=>evaluate('sel("feedback").textContent.includes("unavailable")'),"failed read");
        assert.match(await evaluate('sel("inhibited").textContent'),/Last observation/);
        assert.match(await evaluate('sel("active").querySelector("summary").textContent'),/Last observed/);
        await evaluate('window.refuseRead=false;sel("reload").click()');
        await waitFor(()=>evaluate('sel("inhibited").textContent.includes("Adapter unavailable")'),"fresh observation");
        assert.match(await evaluate('sel("active").querySelector("summary").textContent'),/Compare saved/);
        await evaluate('changeSelector("band","20m");changeSelector("lead_ms","801");changeSelector("settle_ms","800")');
        assert.match(await evaluate('sel("budget").textContent'),/exceed/);
        assert.equal(await evaluate('sel("confirm-timing").checked'),false);
        await evaluate('sel("save").click()');
        assert.equal(await evaluate('document.activeElement===sel("release_ms") && selectorPosts.length===1'),true);
        assert.match(await evaluate('sel("differences").textContent'),/address.*32/);
        await evaluate('sel("band").focus()');
        await client.send("Input.dispatchKeyEvent",{type:"keyDown",key:"Tab",code:"Tab",windowsVirtualKeyCode:9});
        await client.send("Input.dispatchKeyEvent",{type:"keyUp",key:"Tab",code:"Tab",windowsVirtualKeyCode:9});
        assert.equal(await evaluate('document.activeElement===sel("byte") && document.activeElement.matches(":focus-visible")'),true);
        await waitFor(()=>evaluate('Number(getComputedStyle(document.getElementById("pi-hardware-pane")).opacity)===1'),"visible Pi I/O pane");
        await evaluate('document.documentElement.style.scrollBehavior="auto"; document.querySelectorAll(".tab-pane").forEach(p=>p.style.transition="none")');
        for (const [device,width,height] of [["desktop",1440,1000],["mobile",390,844]]) {
            await client.send("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:device==="mobile"});
            for (const theme of ["light","dark"]) {
                await evaluate(`(async()=>{document.documentElement.setAttribute("data-bs-theme",${JSON.stringify(theme)});
                    document.getElementById("local-band-selector").scrollIntoView({block:"start",behavior:"instant"});
                    window.scrollBy(0,-document.querySelector("nav").getBoundingClientRect().height-32);sel("route").focus({preventScroll:true});
                    await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
                    await Promise.all(sel("dismiss-notice").getAnimations().map(animation=>animation.finished));})()`);
                assert.equal(await evaluate("document.documentElement.scrollWidth<=innerWidth"),true);
                assert.equal(await evaluate('sel("dismiss-notice").checkVisibility() && sel("dismiss-notice").getBoundingClientRect().bottom < innerHeight'), true);
                if(evidence) {
                    const shot=await client.send("Page.captureScreenshot",{format:"png"});
                    fs.writeFileSync(path.join(evidence,device+"-"+theme+".png"),shot.data,"base64");
                    await evaluate('sel("save").scrollIntoView({block:"center",behavior:"instant"})');
                    const state=await client.send("Page.captureScreenshot",{format:"png"});
                    fs.writeFileSync(path.join(evidence,device+"-"+theme+"-status.png"),state.data,"base64");
                }
            }
        }
        await evaluate('sel("dismiss-notice").focus()');
        assert.equal(await evaluate('document.activeElement === sel("dismiss-notice")'), true);
        await client.send("Input.dispatchKeyEvent",{type:"keyDown",key:"Enter",code:"Enter",windowsVirtualKeyCode:13,text:"\r"});
        await client.send("Input.dispatchKeyEvent",{type:"keyUp",key:"Enter",code:"Enter",windowsVirtualKeyCode:13});
        assert.equal(await evaluate(noticeHidden), true);
        assert.equal(await evaluate('document.activeElement === sel("route") && sel("lead_ms").value === "801" && selectorPosts.length === 1'), true);
        await evaluate('selectorView.edit_blocked="Disable transmissions to edit band selection."; LocalBandSelector.refresh()');
        await waitFor(()=>evaluate('sel("save").disabled && sel("route").disabled && sel("edit-lock").textContent.includes("Disable transmissions")'),"enabled lock");
        assert.equal(await evaluate('sel("lead_ms").value'),"801");
        await evaluate('selectorView.edit_blocked=""; LocalBandSelector.refresh()');
        await waitFor(()=>evaluate('!sel("route").disabled'),"idle unlock");
        await evaluate('changeSelector("route","manual");changeSelector("lead_ms","200");changeSelector("settle_ms","50");window.commitThenDisconnect=true;sel("save").click()');
        await waitFor(()=>evaluate('sel("feedback").textContent.includes("Connection lost")'),"lost acknowledgement");
        await evaluate('LocalBandSelector.refresh()');
        await waitFor(()=>evaluate('sel("feedback").textContent.includes("saved and active")'),"verified readback after lost response");
        await evaluate('selectorView.revision="9";LocalBandSelector.refresh()');
        await waitFor(()=>evaluate('sel("save").disabled && sel("edit-lock").textContent.includes("changed elsewhere")'),"external revision conflict");
        await evaluate('selectorView.status.startup_output_recovery=true;selectorView.status.active_route="i2c";selectorView.status.output.fault="Adapter unavailable.";sel("reload").click()');
        await waitFor(()=>evaluate('!sel("save").disabled'),"explicit conflict reload");
        const outputRecovery = {...cases.find(v=>v.valid && v.family==="configuration-recovery" && v.value.binding).value,
            writable:false,validation:"unvalidated"};
        await evaluate(`window.refuseRead=false; ConfigurationRecovery.accept(${JSON.stringify(outputRecovery)}, undefined, undefined, "output_recovery")`);
        await waitFor(()=>evaluate('sel("route").closest("#configurationRecoveryPanel") && !sel("save").disabled'),"offline selector editor");
        assert.equal(await evaluate('document.getElementById("wsprform").inert && !sel("reload").disabled && selectorPosts.length===2'),true);
        for (const [device,width,height] of [["desktop",1440,1000],["mobile",390,844]]) {
            await client.send("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:device==="mobile"});
            await evaluate('document.getElementById("local-band-selector").scrollIntoView({block:"start",behavior:"instant"})');
            assert.equal(await evaluate("document.documentElement.scrollWidth<=innerWidth"),true);
            if(evidence) {
                const shot=await client.send("Page.captureScreenshot",{format:"png"});
                fs.writeFileSync(path.join(evidence,device+"-output-recovery.png"),shot.data,"base64");
            }
        }
        assert.equal(await evaluate(noticeHidden), true);
        console.log("PASS: Pi-only selector draft, dismissal, storage fallback, shared PTT save, stale conflict, confirmation, and responsive states.");
    } catch (error) { failure = error; } finally {
        await finishFixture({failure: failure, client, browser: chromium, php, profile: profileDir});
    }
}
main().catch(error=>{console.error(error);process.exitCode=1});
