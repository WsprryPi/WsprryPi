// SPDX-License-Identifier: MIT
// Production Setup scripts and templates with loopback-only HTTP and WebSocket peers.
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const http = require("node:http");
const path = require("node:path");
const {WebSocketServer} = require("ws");
const h = require("./browser_harness.js");

async function main() {
    const ui = path.resolve(__dirname, "..");
    const requests = [], commands = [], exceptions = [], failedPolls = [];
    const profile = h.createBrowserProfile();
    let versionStatus = 503, role = {role: "transmitter"}, heldConfig;
    let config = {Operation: {Mode: "WSPR", Transmit: false}, WSPR: {"Call Sign": "K1ABC", "Grid Square": "EM18", Frequency: "20m"},
        GPIO: {"Transmit Pin": 4, "Power Level": 7}, CW: {}, Calibration: {}, Si5351: {"Power Level": 1}, "Band GPIO": {},
        Platform: {"Raspberry Pi Generation": 4, "GPIO Clock Transmission Supported": true}};
    let php, proxy, browser, client, failure, holdConfig = true;
    let recoveryOutput, submittedRecovery, releaseRecovery;
    let holdRecovery = false, readinessState, nextOrdinaryConfig;
    let maintenance = false, configStatus = 200, holdRuntime = false;
    const count = (method, route) => requests.filter(r => r.method === method && r.route === route).length;
    try {
        const phpPort = await h.freePort();
        php = h.spawnFixtureChild("php", ["-S", `127.0.0.1:${phpPort}`, "-t", "data", "tests/browser_fixture_router.php"], {cwd: ui});
        await h.waitForSpawn(php);
        await h.waitForPhp(php, `http://127.0.0.1:${phpPort}/index.php?page=config`);
        proxy = http.createServer((req, res) => {
            const route = new URL(req.url, "http://fixture").pathname;
            requests.push({method: req.method, route});
            const json = (value, status = 200) => {
                res.writeHead(status, {"Content-Type": "application/json", "Cache-Control": "no-store"});
                res.end(JSON.stringify(value));
            };
            if (route === "/version") {
                if (versionStatus === 503) failedPolls.push(performance.now());
                return json({host_status: role, wspr_version: "Browser fixture"}, versionStatus);
            }
            if (route === "/config" && req.method === "GET") {
                if (recoveryOutput) {
                    readinessState = undefined;
                    return json({contract:"Wsprry-Control/1",schema:"target-error",error:{code:"recovery_required",retryable:false}},409);
                }
                if (holdConfig) { heldConfig = () => json(config, configStatus); return; }
                return json(config, configStatus);
            }
            if (route === "/config" && req.method === "PATCH") {
                let body = "";
                req.on("data", chunk => {body += chunk;});
                req.on("end", () => { config = {...config, ...JSON.parse(body)}; json({}); });
                return;
            }
            if (recoveryOutput && route.endsWith("/host/management-session") && req.method === "POST") {
                res.setHeader("X-WsprryPi-CSRF", "f".repeat(64));
                return json({contract:"Wsprry-Control/1",schema:"controller-browser-session"});
            }
            if (route.endsWith("/host/configuration-recovery") && req.method === "GET" && recoveryOutput) {
                res.setHeader("X-WsprryPi-Onboard-Output", recoveryOutput);
                res.setHeader("X-WsprryPi-Si5351-Build", "yes");
                const observed = config;
                if (nextOrdinaryConfig) {
                    config = nextOrdinaryConfig;
                    nextOrdinaryConfig = undefined;
                    recoveryOutput = undefined;
                    readinessState = "ready";
                    configStatus = 200;
                }
                if (holdRecovery) { releaseRecovery = () => json(observed); return; }
                return json(observed);
            }
            if (route.endsWith("/host/configuration-recovery") && req.method === "PUT") {
                let body = "";
                req.on("data", chunk => {body += chunk;});
                req.on("end", () => {
                    submittedRecovery = JSON.parse(body).configuration;
                    json({contract:"Wsprry-Control/1",schema:"target-error",error:{code:"candidate_invalid"}},400);
                });
                return;
            }
            if (route === "/api/control/v1/status") return json({host:{firmware_maintenance:maintenance}});
            if (route.endsWith("/host/devices")) return json({scope: "wsprrypi-device-catalog/1", profiles: []});
            if (route.endsWith("/host/fleet")) {
                res.setHeader("ETag", '"1"');
                return json({scope:"wsprrypi-device-fleet/1", maximum_outputs:32, controller_incarnation:"a".repeat(32),
                    publication_revision:"1", now_ms:String(Date.now()), assignments:[], outputs:{}});
            }
            if (route.endsWith("/host/discovery")) return json({available: true, candidates: []});
            if (route.endsWith("/targets")) return json({contract: "Wsprry-Control/1", schema: "targets", targets: []});
            if (route.endsWith("/host/readiness")) return json({contract: "Wsprry-Control/1", schema: "host-readiness",
                device_id: "a".repeat(32), boot_id: "b".repeat(32), role: "transmitter", state: readinessState || (recoveryOutput ? "configuration_recovery" : "ready"), recovery_editable: !readinessState && !!recoveryOutput});
            if (route.endsWith("/host/local-output")) return json({local_requested: false, local_effective: false});
            const upstream = http.request({hostname: "127.0.0.1", port: phpPort, path: req.url, method: req.method, headers: req.headers}, reply => {
                res.writeHead(reply.statusCode, reply.headers);
                reply.pipe(res);
            });
            upstream.on("error", () => { res.destroy(); });
            req.pipe(upstream);
        });
        const sockets = new WebSocketServer({server: proxy, path: "/socket"});
        sockets.on("connection", socket => socket.on("message", raw => {
            const command = JSON.parse(raw).command;
            commands.push(command);
            if (command === "get_tx_state" && !holdRuntime) socket.send(JSON.stringify({tx_state: "idle", runtime_mode: "WSPR", frequency_hz: 14095600, offset_hz: -37}));
        }));
        await new Promise(resolve => proxy.listen(0, "127.0.0.1", resolve));
        const origin = `http://127.0.0.1:${proxy.address().port}`;
        ({browser, client} = await h.launchBrowser({profile, args: ["--headless", "--no-sandbox", "--disable-gpu"]}));
        client.on("event", msg => {
            if (msg.method === "Runtime.exceptionThrown") exceptions.push(msg.params.exceptionDetails.text);
        });
        await client.send("Runtime.enable");
        const run = expression => client.evaluate(expression);
        const until = (condition, description) => h.waitFor(() => run(condition), description, 20000);
        const refresh = async code => { versionStatus = code; await run("ControllerMode.refresh()"); };
        const formVisible = "document.getElementById('callsign').getClientRects().length > 0";
        const selectorDisabled = "document.getElementById('setup-device').disabled";
        const inert = "document.getElementById('wsprform').inert";
        async function capture(state) {
            const directory = process.env.WSPRRYPI_SETUP_SCREENSHOTS;
            const checkLayout = state === "operation-recovered";
            if (!directory && !checkLayout) return;
            if (directory) fs.mkdirSync(directory, {recursive:true});
            for (const [name,width,height] of [["desktop",1440,1000],["mobile",390,844]]) {
                await client.send("Emulation.setDeviceMetricsOverride", {width,height,deviceScaleFactor:1,mobile:name === "mobile"});
                await run("window.scrollTo({top:0,behavior:'instant'})");
                await client.settleRendering();
                assert(await run("document.documentElement.scrollWidth <= innerWidth"));
                if (checkLayout) {
                    const layout = await run(`(() => {
                        const hero = document.querySelector("#operationLocalView .operation-hero");
                        const summary = document.getElementById("operationRuntimeSummary");
                        const rem = parseFloat(getComputedStyle(document.documentElement).fontSize);
                        const style = getComputedStyle(summary);
                        return {
                            separation: (summary.getBoundingClientRect().top - hero.getBoundingClientRect().bottom) / rem,
                            rowGap: parseFloat(style.rowGap) / rem,
                            columnGap: parseFloat(style.columnGap) / rem,
                            columns: style.gridTemplateColumns.split(" ").length
                        };
                    })()`);
                    assert.ok(Math.abs(layout.separation - 1.6) < 0.002, name + " controls-to-summary gap");
                    assert.ok(Math.abs(layout.rowGap - 1.05) < 0.002 && Math.abs(layout.columnGap - 1.05) < 0.002, name + " summary gaps");
                    assert.equal(layout.columns, name === "mobile" ? 1 : 3);
                    if (directory && name === "mobile")
                        await run("window.scrollBy({top:document.getElementById('operationRuntimeSummary').getBoundingClientRect().top - innerHeight / 2,behavior:'instant'})");
                }
                if (!directory) continue;
                const shot = await client.send("Page.captureScreenshot", {format:"png"});
                fs.writeFileSync(path.join(directory, name + "-" + state + ".png"), shot.data, "base64");
            }
            if (!directory) await client.send("Emulation.clearDeviceMetricsOverride");
        }
        // Exercise Operation on the same isolated peer, with its first real settings read pending.
        versionStatus = 200;
        await client.send("Page.navigate", {url: origin + "/index.php?page=operation"});
        await h.waitFor(() => !!heldConfig, "Operation settings pending");
        await until("websocketCurrentlyConnected && !PicoFirmwareSafety.locked", "live link before settings");
        const headline = "document.getElementById('operationCurrentState').textContent";
        assert.match(await run(headline), /loading|reading/i, "A pending first read is not a controller failure");
        assert.equal(await run("document.getElementById('operation_reboot_disable').getClientRects().length"), 0);
        assert.match(await run("document.getElementById('operationStateDetail').textContent"), /confirms its settings/);
        await capture("operation-loading");
        configStatus = 503;
        heldConfig();
        await until(headline + " === 'Controller unavailable'", "real config failure");
        holdConfig = false;
        configStatus = 200;
        await until("operationSnapshotLoaded && document.getElementById('operationCurrentState').textContent === 'Transmit paused'", "config retry restores Operation");
        // A new document has no runtime reading. Saved Transmit=false alone cannot
        // tell the operator whether output is currently paused.
        holdRuntime = true;
        await client.send("Page.navigate", {url: origin + "/index.php?page=operation"});
        await until("typeof operationSnapshotLoaded !== 'undefined' && operationSnapshotLoaded && websocketCurrentlyConnected && !PicoFirmwareSafety.locked && !runtimeObservedAt", "saved settings before runtime");
        assert.match(await run(headline), /Waiting for current readings/);
        assert.equal(await run("document.getElementById('transmit').disabled"), true);
        await run("void LocalOutput.enable()");
        holdRuntime = false;
        await until("operationSnapshotLoaded && document.getElementById('operationCurrentState').textContent === 'Transmit paused'", "config retry restores Operation");
        const operationReads = count("GET", "/config");
        const history = "document.getElementById('operationLastObservation')";
        // Isolate the HTTP transport to observe fallback dispatch across a complete
        // loss/reverification cycle without exercising an output or settings write.
        await run(`window.fixturePatchAttempts = 0;
            window.fixturePatch = $.Deferred();
            window.originalAjax = $.ajax;
            $.ajax = options => {
                if (options.type !== "PATCH") return originalAjax(options);
                fixturePatchAttempts++;
                return fixturePatch.promise();
            };
            void ajaxWithEndpointFallback(SETTINGS_ENDPOINT, {type:"PATCH"});`);
        for (let i = 0; i < 2; i++) {
            await refresh(503);
            assert(await run(history + "?.getClientRects().length > 0"), "Last confirmed Operation readings remain visible");
            const saved = await run(history + ".innerText");
            assert.match(saved, /Transmit paused/);
            assert.match(saved, /WSPR/);
            assert.match(saved, /14\.0956 MHz/);
            assert.match(saved, /Randomization Transmissions disabled/, "disabled schedule takes precedence over the fixture offset in the last observation");
            assert.match(saved, /\d{1,2}:\d{2}/);
            await run("patchRebootBehaviorControl();requestTransmitEnabledChange(false);stopTransmission();openConfirmModal('reboot',{});");
            if (!i) await capture("operation-interrupted");
            assert.equal(await run(history + ".innerText"), saved);
            holdRuntime = true;
            await refresh(200);
            assert(await run(history + ".getClientRects().length > 0"), "Host verification alone cannot refresh a runtime observation");
            await run("LocalOutput.enable(); requestTransmitEnabledChange(true)");
            assert.equal(count("POST", "/api/control/v1/host/local-output/enable"), 0);
            holdRuntime = false;
            await until(history + ".hidden", "fresh runtime read restores live status");
            assert.equal(await run("document.getElementById('operation_reboot_disable').disabled"), false);
        }
        await run("fixturePatch.reject({status:503}, 'error'); $.ajax = originalAjax; void 0");
        assert.equal(await run("fixturePatchAttempts"), 1, "An old write cannot retry after authority changes");
        assert.equal(count("GET", "/config"), operationReads);
        await capture("operation-recovered");
        maintenance = true;
        await until("PicoFirmwareSafety.locked", "confirmed maintenance");
        await refresh(200);
        assert(await run("PicoFirmwareSafety.locked"));
        await run("requestTransmitEnabledChange(false); stopTransmission()");
        await refresh(403);
        for (const socket of sockets.clients) socket.send(JSON.stringify({tx_state:"transmitting"}));
        await run("new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))");
        assert.equal(await run("document.getElementById('connStatusText')?.textContent"), "Live link connected");
        await refresh(503);
        assert(await run(history + ".hidden"), "Refusal discards the local read-only observation");
        maintenance = false;
        heldConfig = null;
        holdConfig = holdRuntime = true;
        await refresh(200);
        await h.waitFor(() => !!heldConfig, "replacement read pending");
        const firstReply = heldConfig;
        const beforeReplace = count("GET", "/config");
        await refresh(403);
        await refresh(200);
        firstReply();
        await h.waitFor(() => heldConfig !== firstReply, "a new read after refused authority");
        assert.equal(await run("operationSnapshotLoaded"), false, "Old response cannot authorize the new context");
        assert.equal(count("GET", "/config"), beforeReplace + 1);
        holdConfig = false;
        heldConfig();
        await until("operationSnapshotLoaded && !PicoFirmwareSafety.locked", "replacement settings accepted");
        assert(await run("localOperationBlocked()"), "Settings alone cannot restore runtime authority");
        assert.equal(await run("document.getElementById('operationRuntimeSummary').getClientRects().length"), 0,
            "A settings reply cannot restore withdrawn readings");
        await run("void LocalOutput.enable()");
        holdRuntime = false;
        await until("!localOperationBlocked()", "fresh runtime after refusal");
        assert.deepEqual(requests.filter(r => !["GET","HEAD"].includes(r.method)), []);
        heldConfig = null;
        holdConfig = true;
        versionStatus = 503;
        await client.send("Page.navigate", {url: origin + "/index.php?page=config"});
        await until("document.getElementById('hostRoleRetry')?.hidden === false", "initial verification failed");
        assert(await run(selectorDisabled));
        assert.equal(await run(formVisible), false);
        await refresh(200);
        await h.waitFor(() => !!heldConfig, "initial settings read");
        await until("!document.getElementById('setup-device').disabled", "catalog available independently of settings");
        assert(await run(inert));
        assert.equal(await run(formVisible), false, "Setup must not flash unpopulated settings while the first read is pending");
        await refresh(503);
        holdConfig = false;
        heldConfig();
        await until("!populateConfigRunning", "delayed settings response");
        assert.equal(await run("SetupTargets.localWritable"), false);
        assert.equal(await run(formVisible), false, "An unverified first read cannot reveal local settings");
        await refresh(200);
        await until("SetupTargets.localWritable && !document.getElementById('wsprform').inert && websocketCurrentlyConnected", "editable local settings");
        assert(await run(formVisible));
        const baselineReads = count("GET", "/config");
        await run("document.getElementById('callsign').focus()");
        await refresh(200);
        assert.equal(await run("document.activeElement.id"), "callsign");
        await run("document.getElementById('callsign').select()");
        await client.send("Input.insertText", {text: "?"});
        const healthyPolls = count("GET", "/version");
        await h.waitFor(() => count("GET", "/version") >= healthyPolls + 2, "ordinary verification with focused draft", 14000);
        assert.equal(await run("document.activeElement.id"), "callsign");
        assert.equal(await run("document.getElementById('callsign').value"), "?");
        assert(await run("SetupTargets.localWritable"));
        for (let cycle = 0; cycle < 2; cycle++) {
            await refresh(503);
            assert(await run(formVisible), "A transient background failure must keep the previously loaded local form visible");
            assert(await run(inert));
            assert(await run(selectorDisabled));
            assert.equal(await run("SetupTargets.localWritable"), false);
            if (cycle === 0) {
                await until("configAutosaveTimer === null", "pending autosave expires during hold");
                const polls = count("GET", "/version");
                await h.waitFor(() => count("GET", "/version") >= polls + 2, "two scheduled failed polls", 14000);
                assert(failedPolls.at(-1) - failedPolls.at(-2) >= 4500, "Retries respect the five-second polling interval");
                assert(await run(formVisible));
                assert(await run(inert));
                assert.match(await run("document.getElementById('setup-device-state').textContent"), /read-only/);
                await capture("interrupted");
            }
            versionStatus = 200;
            await run("document.getElementById('hostRoleRetry').focus()");
            await client.send("Input.dispatchKeyEvent", {type:"keyDown",key:"Enter",code:"Enter",windowsVirtualKeyCode:13});
            await client.send("Input.dispatchKeyEvent", {type:"keyUp",key:"Enter",code:"Enter",windowsVirtualKeyCode:13});
            await until("SetupTargets.localWritable", "verified after retry");
            assert.equal(await run("document.getElementById('callsign').value"), "?");
        }
        assert.equal(count("GET", "/config"), baselineReads);
        assert.deepEqual(requests.filter(r => r.method !== "GET" && r.method !== "HEAD"), []);
        await run("document.getElementById('callsign').select()");
        await client.send("Input.insertText", {text:"W1AW"});
        await until("document.getElementById('configSaveStatus').dataset.state === 'saved'", "ordinary healthy autosave");
        assert.equal((await h.getJson(origin + "/config")).WSPR["Call Sign"], "W1AW");
        assert.equal(count("PATCH", "/config"), 1);
        await run("document.getElementById('callsign').select()");
        await client.send("Input.insertText", {text:"K1XYZ"});
        await refresh(503);
        await until("configAutosaveTimer === null", "valid edit held before dispatch");
        assert.equal(count("PATCH", "/config"), 1);
        await refresh(200);
        await h.waitFor(() => config.WSPR["Call Sign"] === "K1XYZ", "operator edit saved to local fixture");
        assert.equal((await h.getJson(origin + "/config")).WSPR["Call Sign"], "K1XYZ");
        assert.equal(count("PATCH", "/config"), 2);
        assert.equal(config.Operation.Transmit, false);
        await until("document.getElementById('configSaveStatus').dataset.state === 'saved'", "visible save confirmation");
        await capture("recovered");
        const fleetPath = "/api/control/v1/host/fleet";
        const beforeFleet = count("GET", fleetPath);
        assert.equal(beforeFleet, 0, "Unopened local Fleet schedules do not compete with settings");
        await run("document.getElementById('fleet-tab').click()");
        await h.waitFor(() => run("document.getElementById('fleet-catalog-title').getClientRects().length > 0"), "opening Fleet shows device management");
        assert.equal(count("GET", fleetPath), 0, "Device management does not request a separate fleet schedule");
        await run("document.getElementById('radio-tab').click()");
        await refresh(403);
        assert.equal(await run(formVisible), false);
        await refresh(503);
        assert.equal(await run(formVisible), false, "An outage cannot restore a view after authorization was refused");
        await refresh(200);
        role = {role:"transmitter", unexpected:true};
        await refresh(200);
        assert.equal(await run(formVisible), false, "Malformed verification hides local settings");
        role = {role:"transmitter"};
        await refresh(200);
        role = {role:"controller-only",controller_ready:true,device_id:"c".repeat(32),local_output:null,local_transmission_available:false};
        await refresh(200);
        assert.equal(await run(formVisible), false);
        assert.equal(await run("ControllerMode.blocked"), true);
        assert.deepEqual(commands.filter(c => !["get_tx_state","wspr_band_catalog","test_tone_status"].includes(c)), []);
        assert.deepEqual(requests.filter(r => r.method !== "GET" && r.method !== "HEAD"), [{method:"PATCH",route:"/config"}, {method:"PATCH",route:"/config"}]);
        assert.deepEqual(exceptions, []);
        assert.equal(count("GET", "/index.php"), 3);
        role = {role:"transmitter"};
        for (const backend of ["rp1-gpclk", "si5351"]) {
            config.Operation["Transmit Backend"] = backend;
            config.Platform = {"Raspberry Pi Generation":5, "RP1 GPIO Operator Visible":true, "GPIO Clock Transmission Supported":false};
            const before = count("PATCH","/config");
            await client.send("Page.navigate", {url: origin + "/index.php?page=config"});
            await until("window.SetupTargets?.localWritable && typeof transmitBackendForPersistence === 'function' && !configAutosaveSuspended && transmitBackendForPersistence() === " +
                JSON.stringify(backend), "Ordinary Setup loads " + backend);
            assert.equal(count("PATCH","/config"), before);
            await run("document.getElementById('callsign').select()");
            const call = backend === "si5351" ? "W1AW" : "K1ABC";
            await client.send("Input.insertText", {text:call});
            await h.waitFor(() => count("PATCH","/config") === before + 1 && config.WSPR["Call Sign"] === call, "Unrelated ordinary Setup edit");
            assert.equal(config.Operation["Transmit Backend"], backend);
            if (backend === "si5351") {
                assert.equal(await run("window.WSPRRYPI_PLATFORM.si5351Detected"), false);
                assert.equal(await run(`(() => {
                    const field = document.getElementById('si5351_i2c_address');
                    const prior = field.value;
                    const other = prior === '0x61' ? '0x62' : '0x61';
                    field.add(new Option(other,other));field.value = other;
                    const valid = validateTransmitterHardwareFields();
                    field.value = prior;return valid;
                })()`), false, "An unverified replacement address cannot use the saved endpoint exemption");
            }
        }
        const ordinaryConfig = structuredClone(config);
        configStatus = 409;
        const cases = require("../../src/device_management/contract/control-controller-vectors.json").cases;
        const base = cases.find(c => c.valid && c.family === "configuration-recovery" && c.value.binding).value;
        const backendField = `document.querySelector('[data-recovery-section="Operation"][data-recovery-key="Transmit Backend"]')`;
        const writes = () => requests.filter(r => !["GET","HEAD"].includes(r.method)).length;
        for (const [validation, output, backend, label, hint] of [
            ["initialization","rp1-missing","rp1-gpclk","Raspberry Pi 5 GPIO (RP1)","provider is unavailable"],
            ["invalid","rp1-inhibited","si5351","Si5351","inhibiting onboard output"],
            ["initialization","gpio","gpio","Raspberry Pi GPIO",""],
            ["invalid","rp1-unsupported","si5351","Si5351","no RP1 output support"]
        ]) {
            const before = writes();
            config = structuredClone(base);
            config.draft = structuredClone(cases.find(c => c.name === "P209 complete recovery save").value.configuration);
            config.writable = true;
            config.validation = validation;
            config.defaulted_fields = [];
            config.draft.Operation["Transmit Backend"] = backend;
            recoveryOutput = output;
            const page = validation === "initialization" ? "maintenance" : "config";
            const ordinaryBefore = count("GET", "/config");
            readinessState = output === "rp1-unsupported" ? "ready" : undefined;
            holdRecovery = output === "rp1-missing";
            await client.send("Page.navigate", {url: origin + "/index.php?page=" + page});
            if (holdRecovery) {
                await h.waitFor(() => !!releaseRecovery, "Maintenance is waiting for its recovery document");
                await refresh(403);
                holdRecovery = false;
                releaseRecovery();
                await until("!populateConfigRunning", "Old recovery response finished");
                assert.equal(await run("ConfigurationRecovery.active"), false, "Maintenance discards a response after host verification is lost");
                const validBinding = config.binding;
                config.binding = {...validBinding,boot_id:"c".repeat(32)};
                const readsBeforeMismatch = count("GET", "/api/control/v1/host/configuration-recovery");
                await refresh(200);
                await h.waitFor(() => count("GET", "/api/control/v1/host/configuration-recovery") > readsBeforeMismatch,
                    "Recovery document from a different boot arrived");
                await until("!populateConfigRunning && !ConfigurationRecovery.active", "Mismatched recovery remains unavailable");
                config.binding = validBinding;
                await run("populateConfig()");
            }
            await until(backendField + " !== null", "visible backend choices for " + output);
            if (output === "rp1-unsupported") {
                assert(count("GET", "/config") > ordinaryBefore, "Ready-to-held transition follows the typed 409 to recovery");
            } else assert.equal(count("GET", "/config"), ordinaryBefore, "Held Setup reads the dedicated resource directly");
            await run(`${backendField}.closest('details').open = true; ${backendField}.focus()`);
            assert(await run(`document.activeElement === ${backendField}`));
            const labels = await run(`Array.from(${backendField}.options).slice(1).map(o => o.textContent)`);
            const expected = output.startsWith("rp1-") ? ["Raspberry Pi 5 GPIO (RP1)","Si5351"] : ["Raspberry Pi GPIO","Si5351"];
            assert.deepEqual(labels, output === "rp1-unsupported" ? ["Si5351"] : expected);
            assert.equal(await run(backendField + ".selectedOptions[0].textContent"), label);
            assert((await run(backendField + ".parentElement.textContent")).includes(hint));
            if (process.env.WSPRRYPI_SETUP_SCREENSHOTS && hint) {
                for (const [size,width,height] of [["desktop",1440,1000],["mobile",390,844]]) {
                    await client.send("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:size==="mobile"});
                    await run(`${backendField}.scrollIntoView({block:'center',behavior:'instant'})`);
                    await client.settleRendering();
                    const shot=await client.send("Page.captureScreenshot",{format:"png"});
                    fs.writeFileSync(path.join(process.env.WSPRRYPI_SETUP_SCREENSHOTS,size+"-"+output+".png"),shot.data,"base64");
                }
            }
            assert.equal(writes(), before, "Rendering never writes settings");
            if (output === "rp1-inhibited") {
                const field = `document.querySelector('[data-recovery-section="CW"][data-recovery-key="Message"]')`;
                await run(`${field}.value = 'KEEP DRAFT'; ${field}.dispatchEvent(new Event('input'))`);
                await run(`ConfigurationRecovery.accept(${JSON.stringify(config)}, 'rp1-unconfirmed', 'yes')`);
                assert((await run(backendField + ".parentElement.textContent")).includes("unconfirmed"));
                assert.equal(await run(field + ".value"), "KEEP DRAFT");
                assert.equal(await run(backendField + ".selectedOptions[0].textContent"), label);
            }
            submittedRecovery = undefined;
            await run("document.getElementById('configurationRecoverySave').click()");
            await h.waitFor(() => !!submittedRecovery, "Protected save submits the selected backend");
            assert.equal(submittedRecovery.Operation["Transmit Backend"], backend);
            if (output === "rp1-inhibited") {
                assert.equal(submittedRecovery.CW.Message, "KEEP DRAFT");
                await run(`ConfigurationRecovery.accept(${JSON.stringify({...config,writable:false})},'rp1-unconfirmed','yes')`);
                assert(await run(backendField + ".disabled && document.getElementById('configurationRecoverySave').disabled"));
            }
        }
        // A typed late hold is authoritative, including on the ordinary settings route.
        const lateRequests = await run(`(() => {
            const ajax = $.ajax, urls = [];
            try {
                $.ajax = options => {
                    urls.push(options.url);
                    return $.Deferred().reject({status:503,responseJSON:{contract:"Wsprry-Control/1",
                        schema:"target-error",error:{code:"authority_pending",retryable:false}}},"error");
                };
                getJsonWithEndpointFallback(SETTINGS_ENDPOINT);
                return urls;
            } finally { $.ajax = ajax; }
        })()`);
        assert.deepEqual(lateRequests, ["/config"], "A typed 503 never retries settings on another port");
        // The owner can finish startup between the readiness and draft reads.
        // Its read-only response must lead back to ordinary settings automatically.
        nextOrdinaryConfig = ordinaryConfig;
        config = {...structuredClone(base),writable:false,validation:"unvalidated"};
        const previousOrdinary = count("GET", "/config");
        await client.send("Page.navigate", {url: origin + "/index.php?page=config"});
        await h.waitFor(() => count("GET", "/config") > previousOrdinary, "Read-only startup transition returns to ordinary settings");
        await until("window.SetupTargets?.localWritable && !configAutosaveSuspended && !ConfigurationRecovery.active", "Ready Setup restored");
        assert.deepEqual(exceptions, []);
        console.log("PASS: Setup startup, delayed settings, polling holds, draft recovery, autosave, and host replacement");
    } catch (error) {
        failure = error;
        if (client) console.error(await client.evaluate(`({
            message: document.getElementById("configSaveStatus")?.textContent,
            detail: document.getElementById("configSaveStatusDetail")?.textContent,
            field: document.getElementById("callsign")?.value, focus: document.activeElement?.id,
            invalid: [...document.querySelectorAll("#wsprform [aria-invalid=true]")].map(el => el.id),
            writable: SetupTargets.localWritable, suspended: configAutosaveSuspended
        })`).catch(() => "Setup diagnostics unavailable"));
        console.error("Setup trace:", requests.filter(r => ["/version","/config","/index.php"].includes(r.route)), commands, exceptions);
    } finally {
        await h.finishFixture({failure, client, browser, php, profile, cleanups: proxy ? [() => h.closeServer(proxy)] : []});
    }
}
main().catch(error => {console.error(error); process.exitCode = 1;});
