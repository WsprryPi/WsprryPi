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
                    gpioClockTransmissionSupported:false,si5351Detected:true};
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
                await capture(width + "-" + tab);
            }
            await run("WSPRRYPI_PLATFORM.si5351Detected = false; updateBackendPlatformSupportUi()");
            assert(await run('byId("transmit_backend").disabled && byId("backendPlatformHint").textContent.includes("Si5351")'));
            await run("WSPRRYPI_PLATFORM.gpioClockTransmissionSupported = true; updateBackendPlatformSupportUi(); validateTransmitterHardwareFields()");
            assert(await run('!byId("transmit_gpio").disabled && ["tx_pin","rp1_gpio_drive_ma"].every(id=>byId(id).classList.contains("is-valid"))'));
            await run('populateRp1GpioDrive(7); WSPRRYPI_PLATFORM.gpioClockTransmissionSupported = false; validateRp1GpioDrive()');
            assert(await run('byId("rp1_gpio_drive_ma").classList.contains("is-invalid")'));
            await run("WSPRRYPI_PLATFORM = {gpioClockTransmissionSupported:false, si5351Detected:true}; updateBackendPlatformSupportUi()");
            assert(await run('byId("transmit_gpio").disabled && byId("transmit_gpio").checked && !byId("transmit_backend").disabled && transmitBackendForPersistence() === "gpio"'));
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
            assert.equal(await run('updateCheckPanelTitleText({updateAvailable:true,versionComparisonUsed:"commit"})'), "A Newer Branch Build Is Available");
            const sizes = await run(`["disconnected","connecting","connected","transmitting"].map(state=>{
                setConnectionState(state);
                const pill = document.querySelector(".navbar-signal-status");
                const text = document.getElementById("connStatusText");
                return [text.textContent, pill.offsetWidth, pill.offsetHeight, text.scrollWidth <= text.clientWidth];
            })`);
            assert.deepEqual(sizes.map(row=>row[0]), ["Disconnected","Connecting…","Connected","Transmitting"]);
            for (const [,w,height,fits] of sizes) assert(w===sizes[0][1] && height===sizes[0][2] && fits, JSON.stringify(sizes));
            await run("PicoFirmwareSafety.begin(); setUpdateCheckDisabled(false)");
            for (const action of ["confirmCancelBtn","disableUpdateChecks"]) {
                await run(`showWsprryPiUpdateModal({currentModalVersion:"4.0.0-rc.2.8"},{
                    versionComparisonUsed:"commit", targetBranch:"devel",targetHeadSha:"${width}-${action}"})`);
                await h.waitFor(()=>run('document.querySelector("#confirmModal.show")?.getAnimations({subtree:true}).length === 0'), "dialog open");
                assert(await run('document.getElementById("confirmActionBtn").disabled'));
                await run(`document.getElementById("${action}").click()`);
                await h.waitFor(()=>run('!document.getElementById("confirmModal").dataset.updateCheckActive'), action);
                assert.equal(await run("readUpdateModalState().reason"), "dismissed");
                assert.equal(await run("isUpdateCheckDisabled()"), action==="disableUpdateChecks");
            }
        }
        console.log("PASS Setup, connection states, pairing headings, and update preferences under firmware hold");
    } catch (error) { failure = error; }
    finally { await h.finishFixture({failure,client,browser,php,profile}); }
}
main().catch(error=>{console.error(error);process.exitCode=1;});
