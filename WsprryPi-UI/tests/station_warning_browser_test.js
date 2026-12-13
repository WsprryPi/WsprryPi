// SPDX-License-Identifier: MIT
// A disposable PHP root models only the public status directory and its owner.
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const h = require("./browser_harness.js");

async function main() {
    const temp = fs.mkdtempSync(path.join(os.tmpdir(), "station-warning-"));
    const root = path.join(temp, "data");
    const marker = path.join(temp, "status", "reboot");
    const profile = h.createBrowserProfile();
    let browser, client, php, failure;
    try {
        fs.mkdirSync(path.dirname(marker));
        fs.cpSync(path.join(__dirname, "../data"), root, {recursive: true});
        const source = path.join(root, "page_warning.php");
        fs.writeFileSync(source, fs.readFileSync(source, "utf8")
            .replace("/var/lib/wsprrypi-apt-status/", path.dirname(marker).replaceAll("'", "\\'") + "/")
            .replaceAll("['uid'] !== 0", "['uid'] !== " + process.getuid()));
        const host = "127.0.0.1:" + await h.freePort();
        const url = "http://" + host + "/index.php?page=";
        php = h.spawnFixtureChild("php", ["-S", host, "-t", root], {cwd: root});
        await h.waitForPhp(php, url + "config");
        const args = ["--headless", "--disable-gpu", "--disable-background-networking"];
        // The Debian Actions container cannot start Chromium's sandbox.
        if (process.platform === "linux" && process.env.GITHUB_ACTIONS === "true") args.push("--no-sandbox");
        ({client, browser} = await h.launchBrowser({profile, args}));
        await client.send("Page.enable");
        const evaluate = code => client.evaluate(code);
        const visible = "Array.from(document.querySelectorAll('[data-station-warning]:not([hidden])'), x => x.dataset.stationWarning).join(',')";
        const expect = value => h.waitFor(async () => await evaluate(visible) === value, "station notice " + value, 8000);
        for (const width of [1440, 390]) {
            await client.send("Emulation.setDeviceMetricsOverride", {width, height: 850, mobile: width === 390, deviceScaleFactor: 1});
            fs.writeFileSync(marker, "module-loading-disabled\n");
            for (const name of ["operation", "logs", "spots", "maintenance", "config"]) {
                await client.send("Page.navigate", {url: url + name});
                await h.waitFor(() => evaluate("location.search === '?page=" + name + "' && document.readyState === 'complete'"), name, 15000);
                await expect("reboot");
                assert(await evaluate("document.querySelector('[data-station-warning=reboot]').getBoundingClientRect().right <= innerWidth"));
            }
            await h.reloadDocument(client);
            await expect("reboot");
            await evaluate("document.querySelector('[data-station-warning=reboot] a').focus()");
            await client.send("Input.dispatchKeyEvent", {type: "keyDown", key: "Enter", code: "Enter", windowsVirtualKeyCode: 13});
            await h.waitFor(() => evaluate("location.search === '?page=maintenance' && document.readyState === 'complete'"), "Maintenance", 15000);
            await evaluate("document.body.insertAdjacentHTML('beforeend', '<div id=draft contenteditable=true>unsaved</div>'); document.querySelector('#draft').focus(); true");
            for (const [code, expected] of [["provider-unverified\n", "unverified"], ["unknown\n", ""],
                ["module-loading-disabled\n", "reboot"], [null, ""]]) {
                if (code) fs.writeFileSync(marker, code);
                else fs.unlinkSync(marker);
                await h.waitFor(async () => {
                    await evaluate("document.dispatchEvent(new Event('visibilitychange'))");
                    return await evaluate(visible) === expected;
                }, "updated warning " + expected, 8000);
                assert.equal(await evaluate("document.querySelector('#stationWarnings').hidden"), expected === "");
                assert(await evaluate("document.activeElement.id === 'draft' && document.activeElement.textContent === 'unsaved'"));
            }
        }
    } catch (error) {
        failure = error;
    } finally {
        await h.finishFixture({failure, browser, client, php, profile, cleanups: [
            () => fs.rmSync(temp, {recursive: true, force: true})
        ]});
    }
}
main().then(() => console.log("Station reboot notices passed"), error => { console.error(error); process.exitCode = 1; });
