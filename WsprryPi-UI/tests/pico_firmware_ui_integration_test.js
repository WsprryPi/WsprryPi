// SPDX-License-Identifier: MIT
// Hardware-free rendered Pico firmware maintenance guard with synthetic host status.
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
        await waitFor(async () => evaluate(`
            document.readyState === "complete" && window.ControllerMode?.transmitter &&
            window.PicoFirmwareSafety?.locked === false
        `), "initial transmitter status");

        // Exercise the shipped guard through its own host status poll. The
        // standalone member updater is not mounted on the configuration page.
        const banner = "document.getElementById('pico-firmware-safety')";
        assert.equal(await evaluate(banner + ".hidden"), true);
        await evaluate(`(() => {
            const original = window.fetch.bind(window);
            window.fixtureStatus = true;
            window.failedReads = 0;
            window.fetch = async (url, options) => {
                const response = await original(url, options);
                if (new URL(url, location.href).pathname !== "/api/control/v1/status") return response;
                if (window.fixtureStatus === null) {
                    window.failedReads++;
                    return new Response(null, {status: 503});
                }
                const status = await response.json();
                status.host.firmware_maintenance = window.fixtureStatus;
                return Response.json(status);
            };
        })()`);
        await waitFor(async () => evaluate(`PicoFirmwareSafety.locked && !${banner}.hidden`), "maintenance hold");
        assert.match(await evaluate(banner + ".textContent"), /Pico firmware maintenance is active/);
        // Simulate another renderer re-enabling a protected setting.
        await evaluate("document.getElementById('callsign').disabled = false");
        await waitFor(async () => evaluate("document.getElementById('callsign').disabled"), "protected setting");
        await evaluate("window.fixtureStatus = null");
        await waitFor(async () => evaluate("window.failedReads > 0"), "unavailable status");

        const findings = [];
        for (const [name, width, height] of [["desktop", 1440, 1100], ["mobile", 390, 844]]) {
            await client.send("Emulation.setDeviceMetricsOverride", {width, height, deviceScaleFactor: 1, mobile: name === "mobile"});
            for (const theme of ["light", "dark"]) {
                await evaluate(`(async () => {
                    applyThemePreference('${theme}');
                    await document.fonts.ready;
                    await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
                })()`);
                const state = await evaluate(`(() => {
                    const rect = ${banner}.getBoundingClientRect();
                    return {
                        held: PicoFirmwareSafety.locked && document.getElementById('callsign').disabled,
                        visible: rect.height > 0 && rect.top >= 0 && rect.bottom <= innerHeight,
                        fits: document.documentElement.scrollWidth <= innerWidth
                    };
                })()`);
                assert.deepEqual(state, {held: true, visible: true, fits: true}, name + "/" + theme);
                findings.push({name, theme, ...state});
                const shot = await client.send("Page.captureScreenshot", {format: "png"});
                fs.writeFileSync(path.join(output, name + "-" + theme + "-maintenance.png"), Buffer.from(shot.data, "base64"));
            }
        }
        await evaluate("window.fixtureStatus = false");
        await waitFor(async () => evaluate(`!PicoFirmwareSafety.locked && ${banner}.hidden`), "host maintenance release");
        fs.writeFileSync(path.join(output, "checks.json"), JSON.stringify(findings, null, 2) + "\n");
        console.log("Firmware maintenance hold, failed status read, recovery and desktop/mobile light/dark layouts passed");
    } finally {
        if(client)client.close();if(chrome)await stopIsolatedProcess(chrome);if(php)await stopChild(php);
        fs.rmSync(profileDir,{recursive:true,force:true});
    }
}
main().catch(error=>{console.error(error);process.exitCode=1;});
