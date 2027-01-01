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
    let readinessUnavailable = false, holdSession = false, releaseSession;
    let boardReview, boardHeader;
    let driverStatus, driverBoot;
    let recoveryOutput, submittedRecovery, releaseRecovery, si5351Support = "yes";
    let holdRecovery = false, readinessState, nextOrdinaryConfig, ambiguousBody, reconciledConfig;
    let maintenance = false, configStatus = 200, holdRuntime = false;
    let busyReplies = 0;
    const concurrent = process.argv.includes("--concurrent");
    let revision = 1, releaseConflict;
    const revisions = [];
    const count = (method, route) => requests.filter(r => r.method === method && r.route === route).length;
    try {
        const phpPort = await h.freePort();
        php = h.spawnFixtureChild("php", ["-S", `127.0.0.1:${phpPort}`, "-t", "data", "tests/browser_fixture_router.php"], {cwd: ui,env:{...process.env,WSPRRYPI_UI_FIXTURE_PREFIX:"/wsprrypi"}});
        await h.waitForSpawn(php);
        await h.waitForPhp(php, `http://127.0.0.1:${phpPort}/index.php?page=config`);
        proxy = http.createServer((req, res) => {
            const pathname = new URL(req.url, "http://fixture").pathname;
            const route = pathname.replace(/^\/wsprrypi\//,"/");
            // Keep document navigation counts independent of the daemon-free status poll.
            const warning = route === "/index.php" && new URL(req.url, "http://fixture").search === "?station_warning=1";
            requests.push({method: req.method, route: warning ? "/index.php?station_warning=1" : route});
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
                if (concurrent) res.setHeader("ETag", '"' + revision + '"');
                if (holdConfig) { heldConfig = () => json(config, configStatus); return; }
                return json(config, configStatus);
            }
            if (concurrent && route === "/config/si5351-addresses" && req.method === "GET") {
                return json({"I2C Bus":1, Addresses:["0x60"], "Discovery Error":""});
            }
            if (route === "/config" && req.method === "PATCH") {
                let body = "";
                req.on("data", chunk => {body += chunk;});
                req.on("end", () => {
                    if (concurrent) {
                        if (busyReplies > 0) {
                            busyReplies--;
                            json({error:"invalid_config", message:"management_busy"}, 400);
                            return;
                        }
                        revisions.push(req.headers["if-match"]);
                        if (req.headers["if-match"] !== '"' + revision + '"') {
                            releaseConflict = () => json({error:"revision_conflict",
                                message:"Settings changed elsewhere. Your draft is preserved; reload saved settings before retrying."},412);
                            return;
                        }
                        res.setHeader("ETag", '"' + ++revision + '"');
                    }
                    config = {...config, ...JSON.parse(body)};
                    json({});
                });
                return;
            }
            if (recoveryOutput && route.endsWith("/host/management-session") && req.method === "POST") {
                res.setHeader("X-WsprryPi-CSRF", "f".repeat(64));
                const reply = () => json({contract:"Wsprry-Control/1",schema:"controller-browser-session"});
                if (holdSession) {releaseSession = reply;return;}
                return reply();
            }
            if (route.endsWith("/host/configuration-recovery") && req.method === "GET" && recoveryOutput) {
                if (boardReview) res.setHeader("X-WsprryPi-Board", boardReview);
                res.setHeader("X-WsprryPi-Onboard-Output", recoveryOutput);
                if (si5351Support) res.setHeader("X-WsprryPi-Si5351-Build", si5351Support);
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
                    const request = JSON.parse(body);
                    boardHeader = req.headers["x-wsprrypi-confirm-board"];
                    submittedRecovery = request.configuration;
                    if (["gpio","rp1-unconfirmed"].includes(recoveryOutput) && config.validation === "initialization") {
                        if (recoveryOutput === "rp1-unconfirmed") {
                            if (!ambiguousBody) {
                                ambiguousBody = body;
                                return json({contract:"Wsprry-Control/1",schema:"target-error",error:{code:"capacity",retryable:true}},409);
                            }
                            assert.equal(body,ambiguousBody,"Checking an uncertain save replays the original operation");
                        }
                        assert.equal(req.headers["if-match"], '"' + config.revision + '"');
                        assert.deepEqual(request.binding,config.binding);
                        assert.equal(request.capability_revision,config.capability_revision);
                        const receipt = {contract:"Wsprry-Control/1",schema:"target-operation",binding:request.binding,
                            operation_id:request.operation_id,request_digest:"d".repeat(64),revision:"e".repeat(64),state:"committed",error:null};
                        if (reconciledConfig) {
                            recoveryOutput = undefined;configStatus = 200;config = reconciledConfig;reconciledConfig = undefined;
                        }
                        return json(receipt);
                    }
                    json({contract:"Wsprry-Control/1",schema:"target-error",error:{code:"candidate_invalid"}},400);
                });
                return;
            }
            if (route === "/api/control/v1/status") {
                if (readinessState === "output_recovery") return json({error:{code:"authority_pending"}},503);
                return json({host:{firmware_maintenance:maintenance}});
            }
            if (route.endsWith("/insights-presence")) return json({device_id:"a".repeat(32),package:"installed"});
            if (route.endsWith("/host/devices")) return json({scope: "wsprrypi-device-catalog/1", profiles: []});
            if (route.endsWith("/host/fleet")) {
                res.setHeader("ETag", '"1"');
                return json({scope:"wsprrypi-device-fleet/1", maximum_outputs:32, controller_incarnation:"a".repeat(32),
                    publication_revision:"1", now_ms:String(Date.now()), assignments:[], outputs:{}});
            }
            if (route.endsWith("/host/discovery")) return json({available: true, candidates: []});
            if (route.endsWith("/targets")) return json({contract: "Wsprry-Control/1", schema: "targets", targets: []});
            if (route.endsWith("/host/readiness") && req.headers["x-wsprrypi-check-rp1"] === "1" && driverStatus)
                res.setHeader("X-WsprryPi-RP1-Driver", driverStatus);
            if (route.endsWith("/host/readiness") && readinessUnavailable) {
                readinessUnavailable = false;
                return json({contract:"Wsprry-Control/1",schema:"target-error",error:{code:"authority_pending",retryable:false}},503);
            }
            if (route.endsWith("/host/readiness")) return json({contract: "Wsprry-Control/1", schema: "host-readiness",
                device_id: "a".repeat(32), boot_id: req.headers["x-wsprrypi-check-rp1"] && driverBoot || "b".repeat(32), role: "transmitter", state: readinessState || (recoveryOutput ? "configuration_recovery" : "ready"), recovery_editable: !readinessState && !!recoveryOutput});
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
                if (state.startsWith("driver-")) await run("(document.getElementById('rp1DriverHelp').hidden ? document.getElementById('rp1DriverStatus') : document.getElementById('rp1DriverHelp')).scrollIntoView({block:'center',behavior:'instant'})");
                else if (state.startsWith("identity-")) await run("document.getElementById('gridsquare').scrollIntoView({block:'center',behavior:'instant'})");
                else await run("window.scrollTo({top:0,behavior:'instant'})");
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
        if (concurrent) {
            config.Platform["I2C Buses"] = [{Number:1, Name:"Onboard I2C"}];
            config.Si5351["I2C Bus"] = 1;
            config.Si5351["I2C Address"] = "0x60";
            versionStatus = 200;
            holdConfig = false;
            const profile2 = h.createBrowserProfile();
            const peer = await h.launchBrowser({profile:profile2, args:["--headless","--no-sandbox","--disable-gpu"]});
            try {
                for (const tab of [client, peer.client]) {
                    await tab.send("Page.navigate", {url:origin + "/index.php?page=config"});
                    await h.waitFor(() => tab.evaluate("window.SetupTargets?.localWritable && websocketCurrentlyConnected && DeviceCatalogUi.hostRevision === '\"1\"'"), "loaded same revision", 20000);
                }
                async function typeCall(tab, text) {
                    await tab.evaluate("document.getElementById('callsign').select()");
                    await tab.send("Input.insertText", {text});
                }
                await typeCall(client, "!");
                configStatus = 503;
                await run("populateConfig()");
                await until("!populateConfigRunning", "failed refresh with invalid input");
                assert.equal(await run("document.getElementById('callsign').value"), "!");
                assert.equal(revision, 1);
                configStatus = 200;
                await run("populateConfig()");
                await until("!populateConfigRunning", "background refresh with invalid input");
                assert.equal(await run("document.getElementById('callsign').value"), "!");
                await typeCall(client, "K1ABC");
                await until("!configAutosaveDirty && !configAutosaveInFlight", "draft reverted");
                await refresh(503);
                versionStatus = 200;
                await typeCall(client, "W1AW");
                await until("SetupTargets.retainingLocalDraft", "pending draft during restart");
                await peer.client.evaluate("document.getElementById('transmit_backend').click()");
                await h.waitFor(() => revision === 2, "other operator changed output");
                assert.equal(config.Operation["Transmit Backend"], "si5351");
                assert.equal(config.Operation.Transmit, false);
                await refresh(200);
                await until("SetupTargets.localSelected && SetupTargets.retainingLocalDraft", "review before resume");
                assert.deepEqual(revisions, ['"1"']);
                await run("document.getElementById('setup-local-resume').click()");
                await h.waitFor(() => !!releaseConflict, "stale conditional save");
                await typeCall(client, "N0XYZ");
                releaseConflict();
                await until("!configAutosaveInFlight", "conflict returned");
                await new Promise(resolve => setTimeout(resolve, 1800));
                assert.deepEqual(revisions, ['"1"', '"1"'], "No blind retry of a newer draft");
                assert.equal(config.WSPR["Call Sign"], "K1ABC");
                assert.equal(config.Operation["Transmit Backend"], "si5351");
                assert.equal(config.Operation.Transmit, false);
                assert.equal(await run("document.getElementById('callsign').value"), "N0XYZ");
                assert(await run("hasUnsavedLocalConfigChanges()"));
                assert.match(await run("document.getElementById('configSaveStatusDetail').textContent"), /changed elsewhere/);
                await capture("concurrent-conflict");
                await typeCall(client, "K2ABC");
                busyReplies = 4;
                await typeCall(peer.client, "K1XYZ");
                await h.waitFor(() => peer.client.evaluate("document.querySelector('#configSaveStatusDetail button')?.textContent === 'Retry save'"), "busy retry bound", 12000);
                assert.equal(revision, 2);
                assert.equal(await peer.client.evaluate("isConfigAutosaveNetworkPaused()"), false);
                await peer.client.evaluate("document.querySelector('#configSaveStatusDetail button').click()");
                await h.waitFor(() => revision === 3, "other operator saved another edit", 5000);
                await refresh(503);
                await typeCall(client, "W2ABC");
                await until("SetupTargets.retainingLocalDraft", "offline edit retained");
                await refresh(200);
                await until("SetupTargets.localSelected && SetupTargets.retainingLocalDraft", "conflicted draft retained");
                assert(await run("document.getElementById('setup-local-draft').hidden && document.getElementById('setup-local-resume').disabled"));
                assert.match(await run("document.getElementById('configSaveStatusHint').textContent"), /Autosave is paused/);
                await new Promise(resolve => setTimeout(resolve, 1200));
                assert.deepEqual(revisions, ['"1"', '"1"', '"2"']);
                assert.equal(config.Operation["Transmit Backend"], "si5351");
                assert.equal(config.Operation.Transmit, false);
                assert.equal(busyReplies, 0);
                assert.equal(config.WSPR["Call Sign"], "K1XYZ");
                await run("populateConfig()");
                await until("!populateConfigRunning", "refresh while conflicted");
                assert.equal(await run("DeviceCatalogUi.hostRevision"), '"1"');
                assert.equal(await run("document.getElementById('callsign').value"), "W2ABC");
                assert.match(await run("document.getElementById('configSaveStatusDetail').textContent"), /changed elsewhere/);
                assert.deepEqual(exceptions, []);
                console.log("PASS: concurrent operator save, interrupted draft, stale revision, and newer edit");
            } finally {
                await h.finishFixture({...peer,profile:profile2});
            }
            return;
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
        const operationControls = "Array.from(document.querySelectorAll('#transmit,#stop_transmit,input[name=operation_reboot_behavior]'),field=>field.disabled)";
        const beforeMaintenance = await run(operationControls);
        assert(beforeMaintenance.includes(false) && beforeMaintenance.includes(true));
        await run("PicoFirmwareSafety.begin();syncStopButtonState();syncTransmitAvailabilityUi();setRebootBehaviorUiDisabled(false)");
        assert((await run(operationControls)).every(Boolean));
        await run("PicoFirmwareSafety.observeFirmware({running:false,maintenance:false})");
        assert.deepEqual(await run(operationControls),beforeMaintenance,"Recover current Operation permissions without enabling idle Stop");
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
        assert.equal(await run("document.getElementById('connStatusText')?.textContent"), "Connected");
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
        const mayLeave = "window.dispatchEvent(new Event('beforeunload', {cancelable:true}))";
        assert(await run(mayLeave), "No draft warning before the first configuration read");
        const checks = count("GET", "/version");
        await run("document.getElementById('hostRoleRetry').click()");
        await until("document.querySelector('#controllerOnlyNotice .page-warning__message').textContent.includes('attempt 2 failed')", "Manual retry shows a new result");
        assert.equal(count("GET", "/version"), checks + 1);
        await capture("startup-retry");
        // A second tab has already exhausted this outage's budget.
        await run("localStorage.setItem('wsprrypi.host-check:' + (window.WSPRRYPI_PATHS?.versionPath || '/version'), String(Date.now() - 46000))");
        await run("document.getElementById('hostRoleRetry').click()");
        await until("document.querySelector('#controllerOnlyNotice .page-warning__message').textContent.includes('timed out')", "Shared deadline");
        assert.equal(await run("document.getElementById('hostCheckClock').textContent"), "45 s / 45 s");
        assert(await run("!document.getElementById('hostRoleRetry').disabled"));
        await capture("startup-timeout");
        assert(await run(mayLeave), "Retry does not create edits");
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
        assert.equal(await run(mayLeave), false, "A real unsaved edit still warns");
        const healthyPolls = count("GET", "/version");
        await h.waitFor(() => count("GET", "/version") >= healthyPolls + 2, "ordinary verification with focused draft", 14000);
        assert.equal(await run("document.activeElement.id"), "callsign");
        assert.equal(await run("document.getElementById('callsign').value"), "?");
        assert(await run("SetupTargets.localWritable"));
        for (let cycle = 0; cycle < 2; cycle++) {
            await refresh(503);
            assert(await run(formVisible), "A transient background failure must keep the previously loaded local form visible");
            assert.equal(await run(inert), false);
            assert(await run(selectorDisabled));
            if (cycle === 1) {
                await run("document.getElementById('callsign').select()");
                await client.send("Input.insertText", {text: "??"});
                assert(await run("SetupTargets.retainingLocalDraft"));
            }
            assert.equal(await run("SetupTargets.localWritable"), false);
            if (cycle === 0) {
                await until("configAutosaveTimer === null", "pending autosave expires during hold");
                const polls = count("GET", "/version");
                await h.waitFor(() => count("GET", "/version") >= polls + 2, "two scheduled failed polls", 14000);
                assert(failedPolls.at(-1) - failedPolls.at(-2) >= 4500, "Retries respect the five-second polling interval");
                assert(await run(formVisible));
                assert.equal(await run(inert), false);
                assert.match(await run("document.getElementById('setup-device-state').textContent"), /edit this draft/);
                await capture("interrupted");
            }
            versionStatus = 200;
            await run("document.getElementById('hostRoleRetry').focus()");
            await client.send("Input.dispatchKeyEvent", {type:"keyDown",key:"Enter",code:"Enter",windowsVirtualKeyCode:13});
            await client.send("Input.dispatchKeyEvent", {type:"keyUp",key:"Enter",code:"Enter",windowsVirtualKeyCode:13});
            if (cycle === 1) {
                await until("SetupTargets.localSelected && SetupTargets.retainingLocalDraft", "draft after reconnect");
                assert.equal(await run("SetupTargets.localWritable"), false);
                await run("document.getElementById('setup-local-resume').click()");
            }
            await until("SetupTargets.localWritable", "verified after retry");
            assert.equal(await run("document.getElementById('callsign').value"), cycle ? "??" : "?");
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
        await run("document.getElementById('callsign').blur()");
        assert.deepEqual(await run("[configAutosaveDirty,configAutosaveTimer === null,hasUnsavedLocalConfigChanges(),document.getElementById('configSaveStatus').dataset.state]"),
            [false,true,false,"saved"], "Leaving a saved callsign must not schedule a second save");
        await capture("recovered");
        const fleetPath = "/api/control/v1/host/fleet";
        const beforeFleet = count("GET", fleetPath);
        assert.equal(beforeFleet, 0, "Unopened local Fleet schedules do not compete with settings");
        await run("document.getElementById('fleet-tab').click()");
        await h.waitFor(() => run("document.getElementById('fleet-catalog-title').getClientRects().length > 0"), "opening Fleet shows device management");
        assert.equal(count("GET", fleetPath), 0, "Device management does not request a separate fleet schedule");
        await run("document.getElementById('radio-tab').click()");
        // Keep the reconnect read pending so it cannot accidentally repair a dirty form.
        heldConfig = undefined;
        holdConfig = true;
        await refresh(403);
        assert.equal(await run(formVisible), false);
        await refresh(503);
        assert.equal(await run(formVisible), false, "An outage cannot restore a view after authorization was refused");
        await refresh(200);
        await h.waitFor(() => !!heldConfig, "reconnect read pending");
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
        assert(await run(mayLeave), "Host replacement cannot create a draft warning on a saved form");
        holdConfig = false;
        heldConfig();
        await until("!populateConfigRunning", "stale configuration read discarded");
        assert(await run("!hasUnsavedLocalConfigChanges()"), "Stale response must leave the form clean");
        role = {role:"transmitter"};
        for (const backend of ["rp1-gpclk", "si5351"]) {
            config.Operation["Transmit Backend"] = backend;
            config.Platform = {"Raspberry Pi Generation":5, "RP1 GPIO Operator Visible":true, "GPIO Clock Transmission Supported":false};
            const before = count("PATCH","/config");
            await client.send("Page.navigate", {url: origin + "/index.php?page=config"});
            await until("window.SetupTargets?.localWritable && typeof transmitBackendForPersistence === 'function' && !configAutosaveSuspended && transmitBackendForPersistence() === " +
                JSON.stringify(backend), "Ordinary Setup loads " + backend);
            assert.equal(count("PATCH","/config"), before);
            driverStatus = backend === "rp1-gpclk" ? "gpio4" : "missing";
            await run("document.getElementById('transmitter-hardware-tab').click()");
            const driver = "document.getElementById('rp1DriverStatus')";
            if (backend === "si5351") {
                await until(driver + ".hidden && !" + driver + ".textContent", "Si5351 hides RP1 driver status");
            } else {
                await until(driver + ".textContent.includes('GPIO4 is active')", "Local driver status");
            }
            await run("document.getElementById('radio-tab').click()");
            if (backend === "rp1-gpclk") {
                await until("['4','20'].includes(document.getElementById('tx_pin').value)", "Saved RP1 pin");
                assert.equal(count("GET","/api/rp1-gpclk-route"), 0);
                await until("document.querySelectorAll('#configTabs [role=tab]').length === 6 && Array.from(document.querySelectorAll('#configTabs [role=tab]')).every(tab => !tab.disabled && !tab.closest('[hidden]'))", "All six Setup tabs available without a route");
            }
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
            ["initialization","rp1-missing","rp1-gpclk","Raspberry Pi 5 GPIO (RP1)","driver required for onboard GPIO is unavailable"],
            ["invalid","rp1-inhibited","si5351","Si5351","inhibiting onboard output"],
            ["initialization","gpio","gpio","Raspberry Pi GPIO",""],
            ["initialization","rp1-unconfirmed","rp1-gpclk","Raspberry Pi 5 GPIO (RP1)",""],
            ["invalid","rp1-unsupported","si5351","Si5351","no RP1 output support"]
        ]) {
            const before = writes();
            config = structuredClone(base);
            config.draft = structuredClone(cases.find(c => c.name === "P209 complete recovery save").value.configuration);
            config.writable = true;
            config.validation = validation;
            config.defaulted_fields = [];
            config.draft.Operation["Transmit Backend"] = backend;
            if (validation === "initialization") config.draft.WSPR["Band Preferences"] = {"40m":7038600};
            recoveryOutput = output;
            driverStatus = output === "rp1-unconfirmed" ? "neutral" : undefined;
            const page = validation === "initialization" ? "maintenance" : "config";
            const installOrigin = output === "rp1-unconfirmed" ? origin + "/wsprrypi" : origin;
            const ordinaryBefore = count("GET", "/config");
            readinessState = output === "rp1-unsupported" ? "ready" : undefined;
            holdRecovery = output === "rp1-missing";
            await client.send("Page.navigate", {url: installOrigin + "/index.php?page=" + page});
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
            if (validation === "initialization") {
                await until("window.ConfigurationRecovery?.active", "Maintenance verified initialization");
                const link = await run("document.querySelector('#configurationRecoveryNotice a').href");
                assert.equal(await run("document.getElementById('configurationRecoveryPanel').hidden"), true);
                assert.equal(link,installOrigin + "/index.php?page=config");
                await client.send("Page.navigate", {url: link + (output === "rp1-missing" ? "&setup_tab=%23fleet-pane" : "")});
                await until("window.ConfigurationRecovery?.active", "Setup verified initialization");
                assert.deepEqual(await run(`[document.getElementById('configurationRecoveryNotice').hidden,
                    !document.getElementById('wsprform').inert && document.getElementById('callsign').getClientRects().length > 0]`).then(states => [link, ...states]),
                    [installOrigin + "/index.php?page=config", true, true], "Warning destination, hidden self-navigation, usable native form");
                assert(await run("!document.getElementById('initialSave')"), "Initial setup has no save button");
                assert(await run("document.getElementById('local-band-selector').hidden && !document.getElementById('native-band-table').hidden && !document.getElementById('native-band-table').disabled"),
                    "Initial setup keeps native assignments available without loading the separate selector");
                submittedRecovery = undefined;
                assert(await run(`["callsign", "gridsquare"].every(id =>
                    document.getElementById(id).classList.contains("is-valid"))`),
                    "Identity feedback remains available while other setup choices are pending");
                await capture("native-initial-" + output);
                const callField = "document.getElementById('callsign')";
                await run("new Promise(resolve => setTimeout(resolve, CONFIG_AUTOSAVE_DELAY_MS + 100))");
                assert.equal(submittedRecovery, undefined, "Viewing an untouched candidate must not initialize the station");
                await run(`${callField}.value='W1AW'; ${callField}.dispatchEvent(new Event('input',{bubbles:true}));
                    ${callField}.value=''; ${callField}.dispatchEvent(new Event('input',{bubbles:true}))`);
                assert(await run("NativeStationSetup.invalid"));
                await run("new Promise(resolve => setTimeout(resolve, CONFIG_AUTOSAVE_DELAY_MS + 100))");
                assert.equal(submittedRecovery, undefined, "Invalid input cannot autosave");
                await run("populateConfig()");
                await until("!populateConfigRunning", "Repeat initial read settled");
                assert.equal(await run(callField + ".value"), "", "An invalid edit survives refresh");
                await run(`${callField}.value='AA0NT'; ${callField}.dispatchEvent(new Event('input',{bubbles:true}))`);
                await run("new Promise(resolve => setTimeout(resolve, CONFIG_AUTOSAVE_DELAY_MS + 100))");
                assert.equal(submittedRecovery, undefined, "Restoring the original value cancels the first save");
                const expected = structuredClone(config.draft);
                if (output === "rp1-unconfirmed") {
                    await run("document.getElementById('transmitter-hardware-tab').click()");
                    const status = "document.getElementById('rp1DriverStatus')";
                    await until(status + ".textContent.includes('RP1 driver installed and operational')", "Automatic first-run check");
                    driverBoot = "c".repeat(32);
                    await run("ConfigurationRecovery.checkDriver()");
                    await until(status + ".textContent.includes('Unable to verify')", "Reject success from another boot");
                    driverBoot = undefined;
                    for (const [state,message] of [["gpio4","GPIO4 is active"],["gpio20","GPIO20 is active"],["busy","deferred"],["incomplete","unavailable"],["restart","Restart"],["inhibited","inhibited"],["invalid","Unable to verify"],
                        ["unresponsive","not responding"],["neutral","No GPIO output pin is active"]]) {
                        driverStatus = state;
                        await run("ConfigurationRecovery.checkDriver()");
                        await until(status + ".textContent.includes('" + message + "')", "Initial RP1 check " + state);
                        const operational = ["neutral","gpio4","gpio20"].includes(state);
                        assert.equal(await run(status + ".className.includes('success')"), operational);
                        assert.equal(await run("document.getElementById('rp1DriverHelp').hidden"), operational);
                        if (state === "restart") await capture("driver-restart");
                    }
                    assert.equal(submittedRecovery, undefined, "Driver checks never save a draft");
                    assert(!await run("document.getElementById('rp1DriverHelp').getClientRects().length"));
                    await capture("driver-neutral");
                    const pin = "document.getElementById('tx_pin')";
                    await until(pin + ".getClientRects().length", "Visible RP1 pin selector");
                    assert(await run(pin + ".matches(':enabled')"), "Initial Setup permits RP1 pin selection");
                    assert.deepEqual(await run("Array.from(" + pin + ".options,o=>o.text)"), ["Select a pin…","GPIO4","GPIO20"]);
                    assert(await run(pin + ".value === '' && " + pin + ".options[0].disabled"));
                    await run(callField + ".value='K1ABC'; " + callField + ".dispatchEvent(new Event('input',{bubbles:true}))");
                    await run("new Promise(resolve => setTimeout(resolve, CONFIG_AUTOSAVE_DELAY_MS + 100))");
                    assert.equal(submittedRecovery, undefined, "Valid station identity cannot implicitly choose GPIO4");
                    assert.match(await run("document.getElementById('initialValidation').textContent"), /Transmitter.*Transmit Pin/);
                    await run("document.getElementById('transmit_backend').click()");
                    assert(!await run("NativeStationSetup.invalid"), "Si5351 does not need a pin");
                    await run("document.getElementById('transmit_gpio').click()");
                    assert(await run("NativeStationSetup.invalid && " + pin + ".value === ''"));
                    await capture("initial-rp1-pin");
                    await run(`${pin}.value = '20'; ${pin}.dispatchEvent(new Event('change',{bubbles:true}))`);
                    expected.GPIO["Transmit Pin"] = 20;
                }
                if (output === "rp1-missing") {
                    await run("document.getElementById('transmitter-hardware-tab').click()");
                    await until("document.getElementById('transmitter-hardware-pane').classList.contains('active')","Native transmitter tab");
                    assert.equal(await run("document.getElementById('configPageTitle').textContent"),"Transmitter");
                    const help = "document.getElementById('rp1DriverHelp')";
                    async function checkHelpIcon() {
                        const sizes = await run(`Array.from(${help}.querySelectorAll('a, a svg'), el => [el.getBoundingClientRect().width, el.getBoundingClientRect().height])`);
                        assert.deepEqual(sizes, [[44,44],[16,16]]);
                        assert(await run(`getComputedStyle(${help}.querySelector('svg')).stroke === getComputedStyle(${help}).color`));
                    }
                    assert(await run(help + ".getClientRects().length && document.getElementById('transmit_gpio').disabled"));
                    assert.equal(await run(help + ".querySelector('a').href"), "https://pidocs.wsprrypi.net/devel/Advanced_Operations/rp1_gpclk.html");
                    await checkHelpIcon();
                    assert.match(await run(help + ".querySelector('a').getAttribute('aria-label')"), /RP1 GPCLK installation and troubleshooting/);
                    assert.match(await run(help + ".textContent"), /RP1 GPCLK driver required for onboard GPIO is unavailable/);
                    assert(await run("document.getElementById('backendPlatformHint').hidden"));
                    assert(await run(help + ".querySelector('a').focus(), document.activeElement === " + help + ".querySelector('a')"));
                    await capture("driver-gpio");
                    await run("document.getElementById('pi-hardware-tab').click()");
                    await until("document.getElementById('configPageTitle').textContent === 'Device I/O'", "Initial device controls");
                    assert(await run("!document.getElementById('use_led').disabled && document.getElementById('local-band-selector').hidden"));
                    await capture("initial-device-io");
                    await run("document.getElementById('transmitter-hardware-tab').click()");
                    await run(`ConfigurationRecovery.accept(${JSON.stringify(config)}, 'rp1-neutral', 'yes')`);
                    await until("document.getElementById('rp1DriverStatus').textContent.includes('Unable to verify')", "A neutral hint alone cannot confirm operation");
                    await capture("initial-neutral");
                    const deferredReads = () => requests.filter(r => /\/(devices|discovery|insights-presence)$/.test(r.route)).length;
                    const seen = deferredReads();
                    await run("new Promise(resolve => setTimeout(resolve, 5100))");
                    assert.equal(deferredReads(), seen, "Deferred tabs do not poll during initial setup");
                    assert(await run(`['scheduling-tab','fleet-tab','insights-tab'].every(id => {
                        const tab = document.getElementById(id);
                        return tab.disabled && tab.closest('li').hidden && !tab.getClientRects().length;
                    })`), "Unavailable tabs stay hidden past Insights fallback");
                    await run(`ConfigurationRecovery.accept(${JSON.stringify(config)}, 'rp1-missing', 'yes')`);
                    assert.match(await run(help + ".textContent"), /driver required for onboard GPIO is unavailable/);
                    assert(await run("document.getElementById('backendPlatformHint').hidden"));
                    await run("document.getElementById('transmit_backend').click()");
                    await checkHelpIcon();
                    assert.match(await run(help + ".querySelector('a').getAttribute('aria-label')"), /RP1 GPCLK installation and troubleshooting/);
                    assert.match(await run(help + ".textContent"), /optional and will not conflict/);
                    assert.equal(await run(help + ".querySelectorAll('a').length"),1);
                    assert(await run("document.getElementById('backendPlatformHint').hidden"));
                    await capture("driver-si5351");
                    await run(`ConfigurationRecovery.accept(${JSON.stringify(config)}, 'rp1-missing', 'no')`);
                    assert.match(await run("NativeStationSetup.error"), /selected output is unavailable/);
                    await run("new Promise(resolve => setTimeout(resolve, CONFIG_AUTOSAVE_DELAY_MS + 100))");
                    assert.equal(submittedRecovery, undefined, "Missing build evidence inhibits a newly selected output");
                    await run(`ConfigurationRecovery.accept(${JSON.stringify(config)}, 'rp1-missing', 'yes')`);
                    assert(await run("document.getElementById('transmit_gpio').disabled"), "Missing RP1 stays visible but unavailable");
                    await run(`ConfigurationRecovery.accept(${JSON.stringify(config)}, 'rp1-neutral', 'yes')`);
                    await run("document.getElementById('transmit_gpio').click()");
                    assert(await run("document.getElementById('transmit_gpio').checked"), "Neutral RP1 permits configuration");
                    assert.doesNotMatch(await run(help + ".textContent"), /optional/);
                    await run("const tx=document.getElementById('tx_pin');tx.value='4';tx.dispatchEvent(new Event('change',{bubbles:true}))");
                    await run("document.getElementById('radio-tab').click()");
                    await run(`(() => {
                        const row = document.querySelector('#band-preferences-body [data-band="20m"]');
                        const mode = row.querySelector('.band-preference-mode'), custom = row.querySelector('.band-preference-custom');
                        mode.value = 'custom';mode.dispatchEvent(new Event('change',{bubbles:true}));
                        const error = row.querySelector('.band-preferences__error');
                        if (!error.textContent) throw Error("Missing empty dial error");
                        mode.value = 'default';mode.dispatchEvent(new Event('change',{bubbles:true}));
                        if (error.textContent || custom.validationMessage || NativeStationSetup.invalidEdit)
                            throw Error("Default retained a custom dial error");
                        mode.value = 'custom';mode.dispatchEvent(new Event('change',{bubbles:true}));
                        custom.value = '14095600';custom.dispatchEvent(new Event('input',{bubbles:true}));
                        if (mode.classList.contains('is-invalid') || error.textContent)
                            throw Error("Corrected dial left invalid controls");
                    })()`);
                    expected.WSPR["Band Preferences"]["20m"] = 14095600;
                    await run("document.getElementById('qrss_mode').click();document.getElementById('mode_dfcw').click();document.getElementById('cw_speed_qrss6').click()");
                    assert(await run(`["callsign", "gridsquare"].every(id =>
                        document.getElementById(id).classList.contains("is-valid"))`),
                        "Switching to DFCW retains both valid indicators");
                    await capture("identity-dfcw");
                    expected.Operation.Mode = "DFCW";expected.CW["Dot Seconds"] = 6;
                    await run(`(() => {
                        const message = document.getElementById('qrss_message'), repeat = document.getElementById('tx_repeat_every');
                        message.value = 'TTTTTTTTTTTTTTTTTTTT';message.dispatchEvent(new Event('input',{bubbles:true}));
                        repeat.value = '1';repeat.dispatchEvent(new Event('input',{bubbles:true}));
                    })()`);
                    assert.match(await run("NativeStationSetup.error"), /exceeds the repeat interval/);
                    await run("const repeat = document.getElementById('tx_repeat_every'); repeat.value='60';repeat.dispatchEvent(new Event('input',{bubbles:true}))");
                    assert.equal(await run("NativeStationSetup.error"), "", "Correcting the interval releases the pending CW message");
                    expected.CW.Message = "TTTTTTTTTTTTTTTTTTTT";expected.CW["Repeat Minutes"] = 60;
                    await run("document.getElementById('pi-hardware-tab').click();document.getElementById('band-gpio-enabled-20m').click()");
                    assert(await run("NativeStationSetup.invalid"), "Enabled band requires a pin");
                    await run("const pin = document.getElementById('band-gpio-gpio-20m');pin.value='17';pin.dispatchEvent(new Event('change',{bubbles:true}))");
                    expected["Band GPIO"]["20m"] = {...expected["Band GPIO"]["20m"],Enabled:true,GPIO:17};
                    await run("document.getElementById('radio-tab').click();document.getElementById('wspr_mode').click()");
                    expected.Operation.Mode = "WSPR";
                    await run("const frequenciesInput=document.getElementById('frequencies'); frequenciesInput.value=''; frequenciesInput.dispatchEvent(new Event('input',{bubbles:true}))");
                    expected.WSPR.Frequency = "0";
                }
                await run("const c=document.getElementById('callsign'); c.value='K1ABC'; c.dispatchEvent(new Event('input',{bubbles:true})); scheduleAutosave(); flushAutosave()");
                expected.WSPR["Call Sign"] = "K1ABC";
                if (output === "gpio") {
                    await run(`ConfigurationRecovery.accept(${JSON.stringify({...config,writable:false})}, 'gpio', 'yes')`);
                    await run("new Promise(resolve => setTimeout(resolve, CONFIG_AUTOSAVE_DELAY_MS + 100))");
                    assert.equal(submittedRecovery, undefined, "Revoked writability cancels a queued write");
                    holdSession = true;
                    await run(`ConfigurationRecovery.accept(${JSON.stringify(config)}, 'gpio', 'yes')`);
                    await h.waitFor(() => !!releaseSession, "Autosave acquired a protected session");
                    await run(`ConfigurationRecovery.accept(${JSON.stringify({...config,writable:false})}, 'gpio', 'yes')`);
                    holdSession = false;releaseSession();
                    await until("document.getElementById('initialRetry').hidden && document.getElementById('initialFeedback').textContent.includes('cannot be changed')","Unsent save released after writability changed");
                    assert.equal(submittedRecovery, undefined, "Revocation during session acquisition prevents the PUT");
                    await run(`ConfigurationRecovery.accept(${JSON.stringify(config)}, 'gpio', 'yes')`);
                }
                await run("window.initialDocumentMarker = true; document.getElementById('gridsquare').focus()");

                const oldCommands = commands.length;
                await run(`requestTransmitEnabledChange(true);disableScheduledTransmissionsForTestTone('active');
                    sendTestToneStartPayload({command:'tone_start'});sendCommand({command:'tone_start'});
                    void ajaxWithEndpointFallback(SETTINGS_ENDPOINT,{type:'PATCH'});flushAutosave();`);
                assert.deepEqual(commands.slice(oldCommands).filter(c => !['get_tx_state','wspr_band_catalog','test_tone_status'].includes(c)),[]);
                assert.equal(writes(), before + (output === "gpio" ? 1 : 0), "Only the held session request may precede the initial settings PUT");
                await h.waitFor(() => !!submittedRecovery, "Valid edits autosave the native draft");
                assert.deepEqual(submittedRecovery, expected);
                if (output === "rp1-unconfirmed") {
                    readinessUnavailable = true;
                    readinessState = "ready";
                    await until("document.getElementById('initialFeedback').textContent.includes('not confirmed')","Ready before receipt");
                    assert(await run("configAutosaveSuspended && document.getElementById('callsign').disabled"));
                    reconciledConfig = structuredClone(ordinaryConfig);
                    const puts = count("PUT","/api/control/v1/host/configuration-recovery");
                    await run("document.getElementById('initialRetry').click();document.getElementById('initialRetry').click()");
                    await h.waitFor(() => count("PUT","/api/control/v1/host/configuration-recovery") === puts + 1,"One protected retry");
                    await until("window.SetupTargets?.localWritable && !configAutosaveSuspended","Matching receipt permits normal Setup");
                    assert(!await run("document.querySelector('#tx_pin option[value=\"\"]') !== null"), "First-run prompt removed");
                    configStatus = 409;
                }
                if (output === "gpio") {
                    await until("document.getElementById('initialFeedback').textContent.includes('Starting controller')", "Committed before readiness");
                    assert(await run("configAutosaveSuspended && !SetupTargets.localWritable && !document.getElementById('initialSpinner').hidden"));
                    await capture("identity-starting");
                    await run("sessionStorage.setItem(CONFIG_DRAFT_STORAGE_KEY,JSON.stringify({version:1,payload:{WSPR:{'Call Sign':'STALE'}}}))");
                    config = {...ordinaryConfig, WSPR:{...ordinaryConfig.WSPR,"Call Sign":"K1ABC"}};
                    recoveryOutput = undefined;readinessState = "ready";configStatus = 503;
                    const savedPuts = count("PUT","/api/control/v1/host/configuration-recovery");
                    await until("document.getElementById('initialFeedback').textContent.includes('could not be verified')", "Failed readback retains the setup lock");
                    assert(await run("configAutosaveSuspended && !SetupTargets.localWritable && document.getElementById('gridsquare').disabled"));
                    configStatus = 200;
                    await run("document.getElementById('initialRetry').click()");
                    await until("window.SetupTargets?.localWritable && !configAutosaveSuspended", "Verified startup restores native Setup");
                    assert(await run("['fleet-tab','scheduling-tab'].every(id => !document.getElementById(id).disabled && !document.getElementById(id).closest('li').hidden)"));
                    assert.equal(count("PUT","/api/control/v1/host/configuration-recovery"),savedPuts, "Readback retry does not repeat the save");
                    assert(await run("window.initialDocumentMarker && !document.getElementById('gridsquare').disabled && !document.getElementById('callsign').disabled"), "Initial setup completes in the same document");
                    assert.equal(await run(callField + ".value"), "K1ABC");
                    assert.equal(await run("sessionStorage.getItem(CONFIG_DRAFT_STORAGE_KEY)"), null);
                    assert(await run("document.activeElement.id==='gridsquare' && document.getElementById('initialFeedback').textContent.includes('Station settings saved')"));
                    await capture("identity-saved");
                    await run(callField + ".select()");
                    await client.send("Input.insertText",{text:"W1AW"});
                    await h.waitFor(() => config.WSPR["Call Sign"] === "W1AW", "Ordinary edits autosave after initialization");
                    configStatus = 409;
                }
                continue;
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
            if (output.startsWith("rp1-") && label === "Si5351")
                assert.match(await run(backendField + ".parentElement.textContent"), /optional and will not conflict/);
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
                assert.match(await run(backendField + ".parentElement.textContent"), /optional and will not conflict/);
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
        config = structuredClone(base);
        config.draft = structuredClone(cases.find(c => c.name === "P209 complete recovery save").value.configuration);
        config.writable = true;config.validation = "invalid";config.defaulted_fields = [];
        config.draft.Operation.Transmit = true;
        config.draft.Operation["Transmit Backend"] = "gpio";
        boardReview = "changed";recoveryOutput = "gpio";readinessState = undefined;
        submittedRecovery = undefined;
        await client.send("Page.navigate",{url:origin + "/index.php?page=config"});
        await until("document.getElementById('configurationRecoverySave')?.textContent === 'Confirm board and save'", "Board review");
        assert(await run("document.querySelector('#configurationRecoveryNotice h2').textContent.includes('Different Raspberry Pi')"));
        assert.equal(submittedRecovery, undefined);
        if (process.env.WSPRRYPI_SETUP_SCREENSHOTS) {
            for (const [size,width,height] of [["desktop",1440,1000],["mobile",390,844]]) {
                await client.send("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:size==="mobile"});
                await run("window.scrollTo(0,0)");
                await client.settleRendering();
                assert(await run("document.documentElement.scrollWidth <= innerWidth"));
                const shot=await client.send("Page.captureScreenshot",{format:"png"});
                fs.writeFileSync(path.join(process.env.WSPRRYPI_SETUP_SCREENSHOTS,size+"-board.png"),shot.data,"base64");
            }
        }
        await run("document.getElementById('configurationRecoverySave').click()");
        await h.waitFor(() => !!submittedRecovery,"Explicit board confirmation");
        assert.equal(boardHeader,"yes");
        assert.equal(submittedRecovery.Operation.Transmit,false);
        assert.equal(submittedRecovery.Operation["Enable on Boot"],"Never");
        boardReview = undefined;
        // An invalid native value can be the only unsaved input. A ready
        // observation must not reload the page and silently erase it.
        config = structuredClone(base);
        config.draft = structuredClone(cases.find(c => c.name === "P209 complete recovery save").value.configuration);
        config.validation = "initialization";config.writable = true;config.defaulted_fields = [];
        recoveryOutput = "gpio";readinessState = undefined;
        config.writable = false;recoveryOutput = "unknown";si5351Support = undefined;
        await client.send("Page.navigate",{url:origin + "/index.php?page=config"});
        await until("window.ConfigurationRecovery?.initializing","Verified read-only initialization");
        assert(await run("document.getElementById('callsign').disabled"));
        assert.match(await run("document.getElementById('initialFeedback').textContent"),/read-only/);
        config.writable = true;
        await run("populateConfig()");
        await until("window.ConfigurationRecovery?.initialEditable","Verified draft becomes writable");
        assert(await run("document.getElementById('transmit_backend').disabled && document.getElementById('transmit_gpio').disabled"));
        assert.match(await run("document.getElementById('backendPlatformHint').textContent"),/No alternative/);
        si5351Support = "yes";recoveryOutput = "gpio";
        for (const page of ["operation","logs"]) {
            await client.send("Page.navigate",{url:origin + "/index.php?page=" + page});
            await until("window.ConfigurationRecovery?.active","Initial notice on " + page);
            assert(await run("!document.getElementById('configurationRecoveryNotice').hidden"));
            assert.equal(await run("document.querySelector('#configurationRecoveryNotice a').href"),origin + "/index.php?page=config");
        }
        config.draft.WSPR["Call Sign"] = "N0CALL";
        await client.send("Page.navigate",{url:origin + "/index.php?page=config"});
        await until("window.ConfigurationRecovery?.initialEditable","Local station draft available");
        assert(await run("NativeStationSetup.invalid"), "A placeholder identity blocks WSPR initialization");
        await run(`document.querySelector('label[for="qrss_mode"]').click()`);
        assert(await run(`document.getElementById("qrss_mode").checked &&
            document.getElementById("qrss_config").checkVisibility() &&
            ["callsign", "gridsquare"].every(id => document.getElementById(id).checkVisibility()) &&
            document.getElementById("callsign").value === "N0CALL" &&
            document.getElementById("callsign").classList.contains("is-invalid") &&
            document.getElementById("callsign").getAttribute("aria-invalid") === "true" &&
            document.getElementById("gridsquare").classList.contains("is-valid") &&
            document.getElementById("gridsquare").getAttribute("aria-invalid") === "false" &&
            document.getElementById("wspr_config").checkVisibility() === document.getElementById("wspr_mode").checked &&
            ["wspr_mode", "qrss_mode"].every(id => document.getElementById(id).labels[0].checkVisibility())`));
        await capture("identity-cw");
        assert.equal(await run("NativeStationSetup.error"), "", "Unedited WSPR placeholders do not block a valid CW station");
        await run(`document.querySelector('label[for="wspr_mode"]').click()`);
        assert(await run(`document.getElementById("wspr_mode").checked &&
            document.getElementById("op_info").checkVisibility() &&
            !document.getElementById("qrss_config").checkVisibility() &&
            document.getElementById("wspr_config").checkVisibility() === document.getElementById("wspr_mode").checked &&
            ["wspr_mode", "qrss_mode"].every(id => document.getElementById(id).labels[0].checkVisibility())`));
        assert(await run("NativeStationSetup.invalid"), "Returning to WSPR restores identity validation");
        const writesBeforeInvalid = writes();
        await run("const grid = document.getElementById('gridsquare'); grid.value='X';grid.dispatchEvent(new Event('input',{bubbles:true}))");
        readinessState = "ready";
        await until("!document.getElementById('initialReturn').hidden","Ready cannot discard incomplete input");
        assert.equal(await run("document.getElementById('gridsquare').value"),"X");
        assert.equal(writes(),writesBeforeInvalid);
        await capture("initial-draft-retained");
        readinessState = undefined;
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
        config = {...structuredClone(base),writable:false,validation:"unvalidated"};
        config.draft.Operation["Transmit Backend"] = "si5351";
        readinessState = "output_recovery";
        await client.send("Page.navigate", {url: "about:blank"});
        const beforeOutputHold = writes();
        await client.send("Page.navigate", {url: origin + "/index.php?page=config#configurationRecoveryPanel"});
        await until("window.ConfigurationRecovery?.active && !document.getElementById('configurationOutputHold').hidden", "Output recovery on Setup");
        assert(await run("document.getElementById('configurationSettingsReview').hidden && document.getElementById('configurationRecoveryNotice').hidden"));
        assert(await run("document.getElementById('setup-device-state').hidden"));
        assert.equal(await run("document.querySelector('#configurationOutputHold a').href"), origin + "/index.php?page=logs");
        await capture("output-recovery");
        assert(await run("!document.getElementById('tx_pin').getClientRects().length"));
        config.draft.Operation["Transmit Backend"] = "rp1-gpclk";
        await client.send("Page.navigate", {url: "about:blank"});
        await client.send("Page.navigate", {url: origin + "/index.php?page=config#configurationRecoveryPanel"});
        await until("window.ConfigurationRecovery?.active && !document.getElementById('configurationOutputHold').hidden", "Output recovery remains locked");
        assert.equal(writes(), beforeOutputHold);
        assert.equal(count("GET","/api/rp1-gpclk-route/handback"), 0);
        await client.send("Page.navigate", {url: "about:blank"});
        readinessState = undefined;
        nextOrdinaryConfig = ordinaryConfig;
        const previousOrdinary = count("GET", "/config");
        await client.send("Page.navigate", {url: origin + "/index.php?page=config"});
        await h.waitFor(() => count("GET", "/config") > previousOrdinary, "Read-only startup transition returns to ordinary settings");
        await until("window.SetupTargets?.localWritable && !configAutosaveSuspended && !ConfigurationRecovery.active", "Ready Setup restored");
        // Reuse the same confirmation controls under a firmware hold.
        await run("PicoFirmwareSafety.begin(); maybePromptForUiRefresh('browser-fixture-update')");
        const enabledRefresh = "document.activeElement === document.getElementById('confirmModal') && !document.getElementById('confirmActionBtn').disabled && !document.getElementById('confirmCancelBtn').disabled";
        await until(enabledRefresh, "Refresh and Cancel available during maintenance");
        await capture("refresh-required");
        await run("document.getElementById('confirmCancelBtn').click()");
        await until("!uiRefreshPromptActive && !document.body.classList.contains('modal-open')", "Cancel dismisses refresh");
        await run("showConfirmationDialog({title:'Protected action'})");
        await until("document.activeElement === document.getElementById('confirmModal') && document.getElementById('confirmActionBtn').disabled", "Shared action button is protected again");
        await run("document.querySelector('#confirmModal .btn-close').click()");
        await until("!document.body.classList.contains('modal-open')", "Protected prompt closed");
        await run("maybePromptForUiRefresh('browser-fixture-next-update')");
        await until(enabledRefresh, "Second refresh available");
        await run("document.getElementById('confirmActionBtn').click()");
        await until("new URL(location.href).searchParams.get('ui_refresh') === 'browser-fixture-next-update'", "Refresh navigates to the requested build");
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
