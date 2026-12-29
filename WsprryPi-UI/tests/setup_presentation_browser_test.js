// SPDX-License-Identifier: MIT
// Local templates only. The fixture router never forwards application requests.
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const h = require("./browser_harness.js");

async function main() {
    const port = await h.freePort();
    const url = "http://127.0.0.1:" + port + "/index.php?page=";
    const profile = h.createBrowserProfile();
    const directory = process.env.WSPRRYPI_PRESENTATION_SCREENSHOTS;
    if (directory) fs.mkdirSync(directory, {recursive: true});
    let php, browser, client, failure;
    const run = expression => client.evaluate(expression);
    async function capture(name) {
        assert(await run("document.documentElement.scrollWidth <= innerWidth"), name);
        if (!directory) return;
        const shot = await client.send("Page.captureScreenshot", {format:"png"});
        fs.writeFileSync(path.join(directory, name + ".png"), shot.data, "base64");
    }
    async function navigate(page) {
        await client.send("Page.navigate", {url: url + page});
        await h.waitFor(() => run('document.readyState==="complete" && window.ControllerMode?.transmitter && window.PicoFirmwareSafety?.locked === false'), page);
    }
    try {
        php = h.spawnFixtureChild("php", ["-S", "127.0.0.1:" + port, "-t", "data", "tests/browser_fixture_router.php"],
            {cwd: path.resolve(__dirname, "..")});
        await h.waitForSpawn(php);
        await h.waitForPhp(php, url + "config");
        ({browser, client} = await h.launchBrowser({profile, args:["--headless","--no-sandbox","--disable-gpu"]}));
        for (const width of [1440, 390]) {
            await client.send("Emulation.setDeviceMetricsOverride", {width, height: 950, deviceScaleFactor:1, mobile:width < 500});
            await navigate("config");
            await run(`
                window.byId = id => document.getElementById(id);
                SetupTargets.localLoaded();
                document.querySelectorAll(".tab-pane").forEach(el => el.style.transition = "none");
                window.WSPRRYPI_PLATFORM = {raspberryPiGeneration:5,rp1GpioOperatorVisible:true,
                    gpioClockTransmissionSupported:false,si5351Detected:true,
                    gpioClockTransmissionError:"Restart the Raspberry Pi to activate the installed RP1 driver."};
                setTransmitBackendSelection("gpio");
                populateRp1GpioDrive(2);
                setTxPin(4);
                clickTransmitBackend();
                validateTransmitterHardwareFields();
            `);
            assert(await run('!document.querySelector(".config-pane-intro__label, .config-header-actions > p") && byId("configSaveStatusHint").hidden'));
            assert(await run('byId("transmit_gpio").checked && byId("transmit_gpio").disabled && !byId("transmit_backend").disabled'));
            assert(await run('["tx_pin","rp1_gpio_drive_ma"].every(id=>!byId(id).classList.contains("is-valid"))'));
            assert(await run('byId("direct-pps-hint").querySelector("a").hash === "#direct-pps-calibration-on-pi-5"'));
            for (const tab of ["radio","transmitter-hardware","pi-hardware","fleet"]) {
                await run(`byId("${tab}-tab").click(); window.scrollTo({top:0,behavior:"instant"})`);
                await h.waitFor(() => run(`byId("${tab}-pane").checkVisibility() && byId("${tab}-pane").classList.contains("active")`), tab);
                if (tab === "radio") {
                    await run('byId("wspr_mode").closest("fieldset").scrollIntoView({block:"center",behavior:"instant"})');
                    await capture(width + "-mode");
                    assert(await run(`byId("op_info").querySelector("legend").textContent === "Station Identity" &&
                        byId("op_info").nextElementSibling.contains(byId("wspr_mode")) &&
                        byId("qrss_mode").closest("fieldset").querySelector("legend").textContent === "Signal Mode"`));
                    await run('window.scrollTo({top:0,behavior:"instant"})');
                }
                if (tab === "fleet") {
                    assert(await run(`(() => {
                        const device = byId("fleet-device");
                        const panel = device.closest("fieldset.config-panel");
                        const group = device.closest(".fleet-catalog");
                        const style = getComputedStyle(group);
                        return panel.querySelector("legend").textContent === "Device Management" &&
                            panel.contains(byId("fleet-refresh")) && !group.querySelector(":scope > :is(h3,h4,h5)") &&
                            device.labels.length === 1 && device.labels[0].textContent === "Saved and Nearby Devices" &&
                            style.borderTopWidth === "0px" && style.backgroundColor === "rgba(0, 0, 0, 0)";
                    })()`));
                    await run(`
                        const originalFetch = window.fetch;
                        const profile = {id:"bench", name:"Workshop transmitter", method:"manual",
                            settings:{Transport:"usb", Endpoint:"/dev/serial/by-id/" + "a".repeat(64), "Device ID":"a".repeat(32)}};
                        const radio = {id:"radio", instance:"Garden station", interface:2, state:"online", binding:"consumer", target:"garden.local", port:80};
                        const observations = [
                            {id:"hp", instance:"HP OfficeJet", state:"invalid"},
                            {id:"zebra", instance:"Zebra Technologies", state:"removed"},
                            {...radio, id:"fake", instance:"WsprryPico", binding:""},
                            {...radio, id:"stale", state:"stale"},
                            {...radio, id:"wrong-port", port:8080},
                            radio
                        ];
                        window.fetch = (url, options) => {
                            if (String(url).endsWith("/host/devices"))
                                return Promise.resolve(Response.json({scope:"wsprrypi-device-catalog/1", profiles:[profile], active_id:profile.id}));
                            if (String(url).endsWith("/host/discovery"))
                                return Promise.resolve(Response.json({available:true, candidates:observations, usb:{available:true, candidates:[
                                    {id:"attached", instance:"USB station", state:"online", binding:"usb",
                                        settings:{Transport:"usb", Endpoint:"/dev/ttyACM0", "USB Serial":"PICO123", "USB Vendor ID":11914, "USB Product ID":10}}
                                ]}}));
                            return originalFetch(url, options);
                        };
                        byId("fleet-refresh").click();
                    `);
                    await h.waitFor(() => run('byId("fleet-device").value === "known:bench"'), "Fleet profile");
                    assert.deepEqual(await run('Array.from(byId("fleet-device").options, option => option.value)'),
                        ["known:bench", "nearby:attached", "nearby:radio"]);
                    if (directory) {
                        await run('byId("fleet-device").size = 6; byId("fleet-device").scrollIntoView({block:"center",behavior:"instant"})');
                        await capture(width + "-fleet-options");
                        await run('byId("fleet-device").removeAttribute("size")');
                    }
                    await run(`
                        byId("fleet-device").value = "nearby:radio";
                        byId("fleet-device").dispatchEvent(new Event("change"));
                        radio.state = "removed";
                        byId("fleet-refresh").click();
                    `);
                    await h.waitFor(() => run('byId("fleet-device").options.length === 2'), "Expired advertisement removed");
                    assert.deepEqual(await run('Array.from(byId("fleet-device").options, option => option.value)'),
                        ["known:bench", "nearby:attached"]);
                    assert(await run('!byId("fleet-device").querySelector("optgroup:empty") && !byId("fleet-device").value && byId("fleet-manage").disabled'));
                    await run(`
                        byId("fleet-device").value = "known:bench";
                        byId("fleet-device").dispatchEvent(new Event("change"));
                        window.fetch = originalFetch;
                    `);
                    if (width === 390) {
                        await client.send("Emulation.setDeviceMetricsOverride", {width:320, height:800, deviceScaleFactor:1, mobile:true});
                        await run('byId("fleet-catalog-controls").scrollIntoView({block:"center",behavior:"instant"})');
                        await capture("320-fleet");
                        await client.send("Emulation.setDeviceMetricsOverride", {width, height:950, deviceScaleFactor:1, mobile:true});
                    }
                    for (const action of ["fleet-add", "fleet-edit"]) {
                        await run(`byId("${action}").click(); byId("fleet-editor").scrollIntoView({block:"start",behavior:"instant"}); window.scrollBy(0,-120)`);
                        assert(await run('document.activeElement === byId("fleet-name") && byId("fleet-editor").checkVisibility()'));
                        await capture(width + "-" + action);
                        await run('byId("fleet-editor-cancel").click()');
                        assert(await run(`byId("fleet-editor").hidden && document.activeElement === byId("${action}")`));
                    }
                    await run('byId("fleet-catalog-controls").scrollIntoView({block:"center",behavior:"instant"})');
                }
                await capture(width + "-" + tab);
            }
            assert(await run('byId("backendStatus").textContent === WSPRRYPI_PLATFORM.gpioClockTransmissionError && byId("backendPlatformHint").hidden'));
            await run(`
                byId("transmitter-hardware-tab").click();
                byId("backendStatus").scrollIntoView({block:"center",behavior:"instant"});
                window.pendingRp1 = [];
                window.originalRead = getJsonWithEndpointFallback;
                getJsonWithEndpointFallback = () => {
                    const deferred = $.Deferred();
                    pendingRp1.push(deferred);
                    return deferred;
                };
                window.rp1Reply = (pin, error) => ({
                    Platform:{"Raspberry Pi Generation":5,"RP1 GPIO Operator Visible":true,
                        "GPIO Clock Transmission Supported":!error,"GPIO Clock Transmission Error":error},
                    Operation:{"Transmit Backend":"rp1-gpclk"},GPIO:{"Transmit Pin":pin}
                });
                refreshRp1Status();
                refreshRp1Status();
                pendingRp1.pop().resolve(rp1Reply(4,"RP1 output is disabled by the driver configuration."));
                pendingRp1.pop().resolve(rp1Reply(4,""));
                refreshRp1Status();
                pendingRp1.pop().resolve(rp1Reply(20,""));
                refreshRp1Status();
                const inconsistent = rp1Reply(4,"Blocked");
                inconsistent.Platform["GPIO Clock Transmission Supported"] = true;
                pendingRp1.pop().resolve(inconsistent);
                getJsonWithEndpointFallback = originalRead;
            `);
            assert(await run('byId("backendStatus").textContent.includes("disabled by the driver") && byId("backendPlatformHint").hidden && byId("transmit_gpio").disabled'));
            await capture(width + "-inhibited");
            await run("WSPRRYPI_PLATFORM.si5351Detected = false; updateBackendPlatformSupportUi()");
            assert(await run('byId("transmit_backend").disabled && byId("backendPlatformHint").textContent.includes("Si5351")'));
            await run("WSPRRYPI_PLATFORM.gpioClockTransmissionSupported = true; updateBackendPlatformSupportUi(); validateTransmitterHardwareFields()");
            assert(await run('byId("backendStatus").hidden && !byId("transmit_gpio").disabled && ["tx_pin","rp1_gpio_drive_ma"].every(id=>byId(id).classList.contains("is-valid"))'));
            await run('populateRp1GpioDrive(7); WSPRRYPI_PLATFORM.gpioClockTransmissionSupported = false; validateRp1GpioDrive()');
            assert(await run('byId("rp1_gpio_drive_ma").classList.contains("is-invalid")'));
            await run("WSPRRYPI_PLATFORM = {gpioClockTransmissionSupported:false, si5351Detected:true}; updateBackendPlatformSupportUi()");
            assert(await run('byId("transmit_gpio").disabled && byId("transmit_gpio").checked && !byId("transmit_backend").disabled && transmitBackendForPersistence() === "gpio"'));
            await run(`
                window.reads = [];
                window.saves = 0;
                scheduleAutosave = () => ++saves;
                ajaxWithEndpointFallback = (endpoint, options) => {
                    const pending = $.Deferred();
                    reads.push({endpoint, options, pending});
                    return pending;
                };
                window.adapters = (...numbers) => ({Platform:{"I2C Buses":numbers.map(Number => ({Number})),
                    "I2C Bus Discovery Error":"", "Si5351 Transport":"linux-i2c"}});
                window.synth = byId("transmit_backend");
                window.retry = byId("si5351-recheck");
                window.hint = byId("backendPlatformHint");
                window.warning = byId("backendStatus");
                WSPRRYPI_PLATFORM = {gpioClockTransmissionSupported:true,si5351Transport:"linux-i2c",i2cBuses:[]};
                populateI2cBuses(1);
                populateSi5351Addresses(1,"0x61",[]);
                byId("callsign").value = "W1AW";
                updateBackendPlatformSupportUi();
                synth.click();
                synth.closest("fieldset").scrollIntoView({block:"start",behavior:"instant"});
                window.scrollBy(0,-95);
            `);
            assert(await run('synth.disabled && !synth.checked && !retry.parentElement.hidden && hint.textContent.includes("No accessible") && !reads.length'));
            await capture(width + "-no-adapter");
            await run('retry.click(); retry.click()');
            assert(await run('reads.length === 1 && reads[0].endpoint === SETTINGS_ENDPOINT && reads[0].options.type === "GET" && retry.disabled'));
            await run('reads.pop().pending.resolve(adapters(1)); byId("rp1DriverStatus").hidden=false; byId("rp1DriverStatus").textContent="GPIO4 is active"; synth.click(); validatePage()');
            assert(await run('byId("rp1DriverStatus").hidden && !byId("rp1DriverStatus").textContent'));
            assert(await run('synth.checked && !synth.disabled && retry.disabled && hint.textContent.includes("Checking") && currentTransmitUnavailableMessage().includes("Checking")'));
            await run('setConfigSaveStatus("pending","Changes pending"); configAutosaveDirty=true; suspendConfigAutosave(false); configAutosaveNetworkPaused=false; flushAutosave()');
            assert(await run('byId("configSaveStatus").textContent.includes("Checking Si5351") && reads.length === 1'));
            await run('reads.pop().pending.resolve({"I2C Bus":1,Addresses:[],"Discovery Error":""}); validatePage()');
            assert(await run('synth.checked && !synth.disabled && !warning.hidden && WSPRRYPI_PLATFORM.si5351Detected === false && warning.textContent.includes("No compatible Si5351") && !retry.disabled'));
            assert(await run('byId("configSaveStatus").dataset.state === "invalid"'));
            await capture(width + "-no-device");
            await run('saves=0; retry.click(); reads.pop().pending.reject(); true');
            assert(await run('warning.textContent.includes("could not refresh") && !retry.disabled && synth.checked'));
            await run('retry.click(); reads.pop().pending.resolve(adapters(2))');
            assert(await run('!reads.length && warning.textContent.includes("bus 1 is unavailable") && byId("si5351_i2c_bus").value==="1"'));
            await run('retry.click(); reads.pop().pending.resolve(adapters(1)); reads.pop().pending.resolve({"I2C Bus":1,Addresses:["0x61"],"Discovery Error":""})');
            assert(await run('!saves && warning.hidden && retry.parentElement.hidden && byId("callsign").value==="W1AW" && byId("si5351_i2c_address").value==="0x61"'));
            await run('refreshSi5351Addresses(1); byId("transmit_gpio").click(); reads.pop().pending.reject(); true');
            assert(await run('!synth.checked && warning.hidden && !synth.disabled'));
            await navigate("operation");
            await run(`
                setSelectedRuntimeTransmitBackend("rp1-gpclk");
                window.WSPRRYPI_PLATFORM = {gpioClockTransmissionSupported:false,si5351Detected:false,
                    gpioClockTransmissionError:"RP1 output is disabled by the driver configuration."};
            `);
            assert(await run('currentTransmitUnavailableMessage() === WSPRRYPI_PLATFORM.gpioClockTransmissionError'));
            assert(await run('WSPRRYPI_PLATFORM.gpioClockTransmissionSupported = true;currentTransmitUnavailableMessage() === ""'));
            await navigate("maintenance");
            await run('document.getElementById("backupRestore").scrollIntoView({block:"start",behavior:"instant"}); window.scrollBy({top:-document.querySelector("nav").offsetHeight-12,behavior:"instant"})');
            assert(await run(`(() => {
                const form = document.getElementById("backupCreateForm");
                const intro = form.previousElementSibling;
                const phrase = document.getElementById("backupPassphrase");
                const restore = document.getElementById("restorePassphrase");
                return restore.getAttribute("aria-describedby") === "backupPassphraseReminder" &&
                    [phrase, document.getElementById("backupConfirmation"), restore].every(el => el.type === "password" && el.required) &&
                    intro.checkVisibility() && intro.textContent.includes("Backups can include credentials used to connect to paired devices. Your passphrase encrypts the backup to protect those credentials.") &&
                    intro.textContent.includes("Without it, you cannot restore the backup.") &&
                    intro.textContent.includes("Remote devices need their own backups.") &&
                    intro.getBoundingClientRect().bottom <= phrase.getBoundingClientRect().top &&
                    phrase.getAttribute("aria-describedby") === "backupEncryptionReason backupPassphraseReminder backupPassphraseHint" &&
                    phrase.getAttribute("aria-describedby").split(" ").every(id => document.getElementById(id)?.textContent.trim());
            })()`), "Backup guidance precedes passphrase entry");
            for (const theme of ["dark", "light"]) {
                await run(`applyThemePreference("${theme}")`);
                await capture(width + "-backup-" + theme);
            }
            assert.deepEqual(await run('Array.from(document.querySelectorAll("#controllerAccess h3"),el=>el.textContent)'), ["Manage This Pi","Manage Another Pi"]);
            await run('document.getElementById("controllerAccess").scrollIntoView({block:"center",behavior:"instant"})');
            await capture(width + "-pairing");
            await run("document.fonts.ready.then(() => true)");
            let baseline;
            for (const font of ["", "Arial, sans-serif", "monospace"]) {
                const sizes = await run(`(() => {
                    const pill = document.querySelector(".navbar-signal-status");
                    const text = document.getElementById("connStatusText");
                    text.style.fontFamily = ${JSON.stringify(font)};
                    const rows = ["disconnected","connecting","connected","transmitting"].map(state => {
                        setConnectionState(state);
                        const range = document.createRange();
                        range.selectNodeContents(text);
                        const label = range.getBoundingClientRect();
                        const box = pill.getBoundingClientRect();
                        const nav = document.getElementById("mainNavbar").getBoundingClientRect();
                        const toggle = document.querySelector(".navbar-toggler");
                        const menu = (toggle.offsetWidth ? toggle : document.getElementById("mainNav")).getBoundingClientRect();
                        return {
                            label: text.textContent,
                            geometry: [box.x, box.y, box.width, box.height, label.x, nav.height, menu.x, menu.y],
                            fits: range.getClientRects().length === 1 && label.right <= box.right &&
                                text.scrollWidth <= text.clientWidth && box.right <= innerWidth
                        };
                    });
                    text.style.removeProperty("font-family");
                    return rows;
                })()`);
                assert.deepEqual(sizes.map(row => row.label), ["Disconnected","Connecting…","Connected","Transmitting"]);
                for (const row of sizes) {
                    const context = JSON.stringify({width, font, row});
                    assert(row.fits, context);
                    baseline ??= row.geometry;
                    assert.deepEqual(row.geometry, baseline, context);
                }
            }
            assert(await run('["aboutUpdates","updateCheckPanel","versionUpdateLink"].every(id=>!document.getElementById(id).checkVisibility())'));
            assert(await run('!performance.getEntriesByType("resource").some(r=>/apt-status|api.github.com/.test(r.name))'));
            await run(`
                window.aptCalls = [];
                window.sample = {status:"current", channel:"testing", installed:"4.0.0~rc.2.8-1+trixie.1",
                    candidate:"4.0.0~rc.2.8-1+trixie.1", checked:1750000000, published:1749900000, expires:1760000000};
                const originalFetch = fetch;
                window.fetch = (url,options) => {
                    if (!String(url).includes("apt-status.php")) return originalFetch(url,options);
                    aptCalls.push(url);
                    return Promise.resolve(new Response(JSON.stringify(sample)));
                };
                localStorage.removeItem(APT_DISMISSED_KEY);
                localStorage.setItem("wsprrypi.updateCheckDisabled","true");
                document.getElementById("aboutUpdates").dataset.apt="yes";
                initUpdateCheckControls();
                document.querySelector(".footer-meta").open=true;
                window.aptState=()=>document.getElementById("updateCheckStatus").dataset.state;
            `);
            assert(await run('aptCalls.length===0 && aptState()==="disabled"'));
            await run('document.getElementById("aboutCheckNow").click()');
            await h.waitFor(()=>run('aptState()==="current"'), "manual while disabled");
            assert(await run('isUpdateCheckDisabled() && aptCalls[0].endsWith("/apt-status.php?manual=1")'));
            await run('document.querySelector(".footer-meta").scrollIntoView({block:"end",behavior:"instant"})');
            assert(await run('document.getElementById("aboutCheckNow").getBoundingClientRect().bottom <= innerHeight'));
            await capture(width+"-about");
            await run('document.getElementById("updateCheckToggle").click(); closeFooterMetaPanel(); document.getElementById("updateCheckPanel").scrollIntoView({block:"center",behavior:"instant"})');
            await h.waitFor(()=>run('aptCalls.length===2 && !aptRequest'), "automatic enabled");
            await capture(width+"-updates");
            for (const status of ["held","blocked","stale","configuration","unknown"]) {
                await run(`sample.status="${status}";document.getElementById("updateCheckNowBtn").click()`);
                await h.waitFor(()=>run(`aptState()==="${status}"`),status);
                assert(await run('!document.querySelector("#confirmModal.show") && !document.getElementById("versionUpdateLink").checkVisibility()'));
            }
            await run("PicoFirmwareSafety.begin()");
            for (const action of ["confirmCancelBtn","disableUpdateChecks"]) {
                await run(`sample.status="available";sample.candidate="4.0.0~rc.2.9-${action==="confirmCancelBtn"?1:2}+trixie.1";checkAptUpdates()`);
                await h.waitFor(()=>run('document.querySelector("#confirmModal.show")?.getAnimations({subtree:true}).length === 0'), "dialog open");
                assert(await run('document.getElementById("confirmActionBtn").disabled'));
                await capture(width+"-available");
                await run(`document.getElementById("${action}").click()`);
                await h.waitFor(()=>run('!document.getElementById("confirmModal").dataset.updateCheckActive'), action);
                assert.equal(await run("isUpdateCheckDisabled()"), action==="disableUpdateChecks");
                if (action==="confirmCancelBtn") {
                    await run("checkAptUpdates()");
                    await h.waitFor(()=>run('!aptRequest'),"repeat");
                    assert(await run('!document.querySelector("#confirmModal.show") && localStorage.getItem(APT_DISMISSED_KEY)===sample.candidate'));
                }
            }
        }
        console.log("PASS Setup, connection states, pairing headings, and update preferences under firmware hold");
    } catch (error) { failure = error; }
    finally { await h.finishFixture({failure,client,browser,php,profile}); }
}
main().catch(error=>{console.error(error);process.exitCode=1;});
