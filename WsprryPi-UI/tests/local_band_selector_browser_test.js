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
        assert.equal(await evaluate('document.getElementById("selector-save-notice")'), null);
        await reloadConfig();
        await waitFor(()=>evaluate('ControllerMode.transmitter && !PicoFirmwareSafety.locked && !ConfigurationRecovery.active'),"host and maintenance guards");
        await evaluate(`
            // A local HTTP fixture supplies draft and fault state. Only selector
            // requests are intercepted, and the router never forwards requests.
            const el = id => document.getElementById("selector-"+id);
            window.sel = el;
            window.selectorPosts = [];
            window.discard = true;
            window.confirm = () => window.discard;
            window.formVersion = "tag7";
            DeviceCatalogUi.setHostRevision(formVersion);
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
                if(String(url).endsWith("/config")) return new Response("{}", {headers:{ETag:formVersion}});
                if(!String(url).endsWith("/config/band-selector"))return originalFetch(url,options);
                if(options.method==="POST"){
                    const request=JSON.parse(options.body);
                    selectorPosts.push(request);
                    if(window.commitThenDisconnect || window.succeed){
                        view.band_selector=request.band_selector;view.ptt=request.ptt;
                        view.revision=String(Number(view.revision)+1);
                        view.status={active:request.band_selector,active_route:request.band_selector.route,active_ptt:request.ptt,output:{}};
                        view.status.activation_held=!!window.holdActivation;
                        window.formVersion="tag"+view.revision;
                        if(window.commitThenDisconnect) throw Error("Connection lost after commit");
                        return new Response(JSON.stringify({revision:view.revision}));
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
        assert(await evaluate('document.getElementById("native-band-table").hidden && sel("amp").hidden'));
        await evaluate('PicoFirmwareSafety.begin();releaseRead()');
        assert(await evaluate('sel("route").matches(":disabled") && sel("save").matches(":disabled")'));
        await evaluate('PicoFirmwareSafety.observeFirmware({running:false,maintenance:false})');
        await waitFor(()=>evaluate('sel("route").value==="i2c"'),"selector loaded");
        await evaluate(`
            window.changeSelector=(key,value)=>{
                const input=sel(key);input.value=value;
                input.dispatchEvent(new Event("input",{bubbles:true}));input.dispatchEvent(new Event("change",{bubbles:true}));
            };
            sel("assignments").open=true;
            changeSelector("band","20m");
        `);
        assert(await evaluate('!sel("unassigned").checked && !document.querySelector("[data-bit]:checked")'));
        assert(await evaluate('sel("address").selectedOptions[0].text==="0x21" && sel("adapter").value.startsWith("usb:")'));
        assert(await evaluate('sel("amp").previousElementSibling.contains(document.getElementById("use_amp")) && !sel("amp").hidden'));
        await evaluate('sel("unassigned").click()');
        assert(await evaluate('sel("unassigned").checked'));
        await evaluate('document.querySelectorAll("[data-bit]")[5].click()');
        assert(await evaluate('!sel("unassigned").checked && document.querySelector("[data-bit]:checked").dataset.bit==="2"'));
        await evaluate('changeSelector("mode","simple");changeSelector("mode","binary")');
        assert(await evaluate('!sel("unassigned").checked && document.querySelector("[data-bit]:checked").dataset.bit==="2"'));
        assert.equal(await evaluate("selectorPosts.length"),0);
        await evaluate('PicoFirmwareSafety.begin();sel("save").click()');
        assert(await evaluate('sel("save").matches(":disabled") && selectorPosts.length===0'));
        await evaluate('PicoFirmwareSafety.observeFirmware({running:false,maintenance:false})');
        await waitFor(()=>evaluate('!sel("save").matches(":disabled")'),"selector draft editable after maintenance");
        assert(await evaluate('document.querySelector("[data-bit]:checked").dataset.bit==="2" && selectorPosts.length===0'));
        await evaluate('sel("save").click()');
        await waitFor(()=>evaluate('sel("feedback").textContent.includes("changed elsewhere")'),"stale revision feedback");
        assert.equal(await evaluate('selectorPosts[0].band_selector.binary["20m"]'),4);
        assert.equal(await evaluate('selectorPosts[0].ptt.pin'),17);
        await evaluate('window.refuseRead=true;sel("reload").click()');
        await waitFor(()=>evaluate('sel("feedback").textContent.includes("unavailable")'),"failed read");
        assert.match(await evaluate('sel("inhibited").textContent'),/Last observation/);
        assert.match(await evaluate('sel("active").querySelector("summary").textContent'),/Last Observed/);
        assert(await evaluate('sel("route").disabled && sel("edit-lock").textContent.includes("controller connection")'));
        await evaluate('window.refuseRead=false');
        await waitFor(()=>evaluate('!sel("route").disabled && !sel("feedback").textContent'),"automatic reconnect");
        await evaluate('window.refuseRead=false;sel("reload").click()');
        await waitFor(()=>evaluate('sel("inhibited").textContent.includes("Adapter unavailable")'),"fresh observation");
        assert.match(await evaluate('sel("active").querySelector("summary").textContent'),/Compare Saved/);
        await evaluate('changeSelector("band","20m");changeSelector("lead_ms","801");changeSelector("settle_ms","800")');
        assert.match(await evaluate('sel("budget").textContent'),/exceed/);
        assert(await evaluate('!sel("confirm-timing") && !sel("confirm-idle")'));
        await evaluate('sel("save").click()');
        assert.equal(await evaluate('document.activeElement===sel("release_ms") && selectorPosts.length===1'),true);
        assert.match(await evaluate('sel("differences").textContent'),/address.*32/);
        await evaluate('sel("band").focus()');
        await client.send("Input.dispatchKeyEvent",{type:"keyDown",key:"Tab",code:"Tab",windowsVirtualKeyCode:9});
        await client.send("Input.dispatchKeyEvent",{type:"keyUp",key:"Tab",code:"Tab",windowsVirtualKeyCode:9});
        assert.equal(await evaluate('document.activeElement===document.querySelector("[data-bit]") && document.activeElement.matches(":focus-visible")'),true);
        await waitFor(()=>evaluate('Number(getComputedStyle(document.getElementById("pi-hardware-pane")).opacity)===1'),"visible Pi I/O pane");
        await evaluate('document.documentElement.style.scrollBehavior="auto"; document.querySelectorAll(".tab-pane").forEach(p=>p.style.transition="none")');
        for (const [device,width,height] of [["desktop",1440,1000],["mobile",390,844]]) {
            await client.send("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:device==="mobile"});
            for (const theme of ["light","dark"]) {
                await evaluate(`(async()=>{document.documentElement.setAttribute("data-bs-theme",${JSON.stringify(theme)});
                    document.getElementById("local-band-selector").scrollIntoView({block:"start",behavior:"instant"});
                    window.scrollBy(0,-document.querySelector("nav").getBoundingClientRect().height-32);sel("route").focus({preventScroll:true});
                    await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
                })()`);
                assert.equal(await evaluate("document.documentElement.scrollWidth<=innerWidth"),true);
                assert.equal(await evaluate('sel("route").checkVisibility() && !sel("details").hidden && !sel("assignments").hidden'), true);
                if(evidence) {
                    const shot=await client.send("Page.captureScreenshot",{format:"png"});
                    fs.writeFileSync(path.join(evidence,device+"-"+theme+".png"),shot.data,"base64");
                    await evaluate('sel("save").scrollIntoView({block:"center",behavior:"instant"})');
                    const state=await client.send("Page.captureScreenshot",{format:"png"});
                    fs.writeFileSync(path.join(evidence,device+"-"+theme+"-status.png"),state.data,"base64");
                }
            }
        }
        await evaluate('selectorView.edit_blocked="Disable transmissions to edit band selection."; LocalBandSelector.refresh()');
        await waitFor(()=>evaluate('sel("save").disabled && sel("route").disabled && sel("edit-lock").textContent.includes("only be edited when transmissions are disabled")'),"enabled lock");
        assert.equal(await evaluate('sel("lead_ms").value'),"801");
        await evaluate('selectorView.edit_blocked=""; LocalBandSelector.refresh()');
        await waitFor(()=>evaluate('!sel("route").disabled'),"idle unlock");
        assert(await evaluate('sel("edit-lock").hidden && !sel("edit-lock").textContent'));
        await evaluate('window.discard=false;changeSelector("route","native")');
        assert(await evaluate('sel("route").value==="i2c" && sel("lead_ms").value==="801"'));
        await evaluate('window.discard=true;changeSelector("route","native")');
        assert(await evaluate('sel("details").hidden && sel("assignments").hidden && !document.getElementById("native-band-table").hidden'));
        for (const reason of ["Stop Test Tone to edit band selection.", "Finish recovery before editing band selection.",
            "RP1 output is disabled by the driver configuration.", "Restart the Raspberry Pi to activate the installed RP1 driver."]) {
            await evaluate(`selectorView.edit_blocked=${JSON.stringify(reason)}; LocalBandSelector.refresh()`);
            await waitFor(()=>evaluate(`sel("edit-lock").textContent===${JSON.stringify(reason)} && sel("route").disabled &&
                document.getElementById("native-band-table").disabled && !sel("reload").disabled`),"native lock " + reason);
        }
        if (evidence) for (const [device,width,height] of [["desktop",1440,1000],["mobile",390,844]]) {
            await client.send("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:device==="mobile"});
            assert(await evaluate(`(() => {
                const hint = document.getElementById("band-gpio-hint");
                const summary = hint.previousElementSibling;
                return summary.clientWidth === hint.clientWidth && getComputedStyle(summary).font === getComputedStyle(hint).font;
            })()`));
            await evaluate('sel("edit-lock").scrollIntoView({block:"center",behavior:"instant"})');
            assert(await evaluate('sel("edit-lock").checkVisibility() && document.documentElement.scrollWidth<=innerWidth'));
            const shot = await client.send("Page.captureScreenshot",{format:"png"});
            fs.writeFileSync(path.join(evidence,device+"-lock.png"),shot.data,"base64");
        }
        await evaluate('selectorView.edit_blocked=""');
        await waitFor(()=>evaluate('!sel("route").disabled && !sel("retry").hidden'),"native poll unlock");
        assert(await evaluate('selectorPosts.length===1 && sel("save").hidden && sel("amp").hidden'));
        await evaluate('window.commitThenDisconnect=true;changeSelector("route","manual");changeSelector("route","native");changeSelector("route","manual")');
        assert(await evaluate('sel("details").hidden && sel("save").hidden && document.getElementById("native-band-table").hidden'));
        await waitFor(()=>evaluate('selectorPosts.length===2'),"manual autosave");
        await evaluate('LocalBandSelector.refresh()');
        await waitFor(()=>evaluate('sel("feedback").textContent.includes("saved and active")'),"verified readback after lost response");
        assert(await evaluate('selectorPosts[1].band_selector.route==="manual" && selectorPosts[1].band_selector.lead_ms===200 && DeviceCatalogUi.hostRevision==="tag8"'));
        await evaluate('changeSelector("route","i2c");changeSelector("ptt-pin","99");sel("save").click()');
        assert(await evaluate('!sel("ptt-pin").validity.valid && !sel("save").hidden && sel("save").textContent==="Confirm and Apply Settings"'));
        await evaluate('changeSelector("ptt-pin","17");changeSelector("inversion_mask","128");changeSelector("chip","pcf8574a")');
        assert(await evaluate('sel("idle").value==="0" && sel("address").value==="" && sel("address").options[8].text==="0x3F" && selectorPosts.length===2'));
        await evaluate('changeSelector("route","manual")');
        // A local PATCH advances both revisions. The queued selector must use
        // the new revision, and a successful POST must return the new form tag.
        await evaluate(`
            window.commitThenDisconnect=false; window.succeed=true;
            configAutosaveInFlight=true; changeSelector("route","native");
        `);
        await evaluate('new Promise(resolve=>setTimeout(resolve,950))');
        assert.equal(await evaluate("selectorPosts.length"),2);
        await evaluate(`
            selectorView.revision="9";window.formVersion="tag9";
            DeviceCatalogUi.setHostRevision(formVersion); LocalBandSelector.formSaved(formVersion);
            configAutosaveInFlight=false;
        `);
        await waitFor(()=>evaluate('DeviceCatalogUi.hostRevision==="tag10" && !sel("route").disabled'),"coordinated native autosave");
        assert(await evaluate('selectorPosts.length===3 && selectorPosts[2].expected_revision==="9" && selectorPosts[2].band_selector.route==="native" && sel("save").hidden && sel("reload").hidden'));
        if (evidence) for (const [device,width,height] of [["desktop",1440,1000],["mobile",390,844]]) {
            await client.send("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:device==="mobile"});
            await evaluate('sel("feedback").scrollIntoView({block:"center",behavior:"instant"})');
            assert(await evaluate('sel("feedback").checkVisibility() && document.documentElement.scrollWidth<=innerWidth'));
            const shot=await client.send("Page.captureScreenshot",{format:"png"});
            fs.writeFileSync(path.join(evidence,device+"-native.png"),shot.data,"base64");
        }
        await evaluate('changeSelector("route","manual");selectorView.edit_blocked="Stop Test Tone to edit band selection."');
        await waitFor(()=>evaluate('sel("route").disabled && sel("edit-lock").textContent.includes("Test Tone")'),"blocked before submission");
        await evaluate('selectorView.edit_blocked=""; LocalBandSelector.refresh()');
        await waitFor(()=>evaluate('!sel("retry").hidden'),"explicit retry after hold");
        assert.equal(await evaluate('selectorPosts.length'),3);
        await evaluate('changeSelector("route","i2c")');
        await evaluate('new Promise(resolve=>setTimeout(resolve,1000))');
        assert(await evaluate('!sel("save").hidden && selectorPosts.length===3'));
        await evaluate('window.holdActivation=true;sel("save").click()');
        await waitFor(()=>evaluate('sel("feedback").textContent.includes("saved but not active")'),"activation hold");
        await evaluate('selectorView.status.activation_held=false; LocalBandSelector.refresh()');
        await waitFor(()=>evaluate('DeviceCatalogUi.hostRevision==="tag11" && sel("feedback").textContent.includes("saved and active")'),"explicit I²C application");
        assert(await evaluate('selectorPosts.length===4 && selectorPosts[3].band_selector.route==="i2c" && !!selectorPosts[3].band_selector.confirmation'));
        await evaluate('selectorView.revision="12";selectorView.edit_blocked="Stop Test Tone to edit band selection.";LocalBandSelector.refresh()');
        await waitFor(()=>evaluate('sel("edit-lock").textContent.includes("Stop Test Tone")'),"safety lock precedes revision notice");
        await evaluate('selectorView.edit_blocked=""; LocalBandSelector.refresh()');
        await waitFor(()=>evaluate('sel("save").disabled && sel("edit-lock").textContent.includes("changed elsewhere")'),"external revision conflict");
        await evaluate('selectorView.band_selector.route="native";sel("reload").click()');
        await waitFor(()=>evaluate('sel("route").value==="native" && !sel("route").disabled'),"native baseline");
        await evaluate('selectorView.revision="13";LocalBandSelector.refresh()');
        await waitFor(()=>evaluate('sel("route").disabled && !document.getElementById("native-band-table").disabled'),"native autosave revision");
        await evaluate('selectorView.revision="14";selectorView.band_selector.route="manual";LocalBandSelector.refresh()');
        await waitFor(()=>evaluate('document.getElementById("native-band-table").disabled && sel("edit-lock").textContent.includes("method changed")'),"external method change");
        await evaluate('selectorView.band_selector.idle=null;selectorView.status.startup_output_recovery=true;selectorView.status.active_route="i2c";selectorView.status.output.fault="Adapter unavailable.";sel("reload").click()');
        await waitFor(()=>evaluate('!sel("save").disabled'),"explicit conflict reload");
        assert(await evaluate('sel("idle").value===sel("inversion_mask").value'));
        await evaluate('changeSelector("inversion_mask","128")');
        assert(await evaluate('sel("idle").value==="128"'));
        const outputRecovery = {...cases.find(v=>v.valid && v.family==="configuration-recovery" && v.value.binding).value,
            writable:false,validation:"unvalidated"};
        await evaluate(`window.refuseRead=false; ConfigurationRecovery.accept(${JSON.stringify(outputRecovery)}, undefined, undefined, "output_recovery")`);
        await waitFor(()=>evaluate('sel("route").closest("#configurationRecoveryPanel") && !sel("save").disabled'),"offline selector editor");
        assert.equal(await evaluate('document.getElementById("wsprform").inert && !sel("reload").disabled && selectorPosts.length===4'),true);
        for (const [device,width,height] of [["desktop",1440,1000],["mobile",390,844]]) {
            await client.send("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:device==="mobile"});
            await evaluate('document.getElementById("local-band-selector").scrollIntoView({block:"start",behavior:"instant"})');
            assert.equal(await evaluate("document.documentElement.scrollWidth<=innerWidth"),true);
            if(evidence) {
                const shot=await client.send("Page.captureScreenshot",{format:"png"});
                fs.writeFileSync(path.join(evidence,device+"-output-recovery.png"),shot.data,"base64");
            }
        }
        assert(await evaluate('document.getElementById("configSaveStatusHint").hidden'));
        await evaluate(`ConfigurationRecovery.accept(${JSON.stringify(outputRecovery)})`);
        assert(await evaluate(`document.getElementById("configSaveStatusHint").checkVisibility() &&
            document.getElementById("configSaveStatusHint").textContent.includes("must be verified") &&
            document.getElementById("configSaveStatus").checkVisibility()`));
        console.log("PASS: Pi-only selector draft, conditional controls, shared PTT save, stale conflict, confirmation, and responsive states.");
    } catch (error) { failure = error; } finally {
        await finishFixture({failure: failure, client, browser: chromium, php, profile: profileDir});
    }
}
main().catch(error=>{console.error(error);process.exitCode=1});
