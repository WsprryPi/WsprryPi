"use strict";

const { waitFor: waitForCondition } = require("./browser_harness.js");
// Bounded whole-console rendering and behavior checks, using the owning Test
// Tone fixture's browser/process cleanup. No application transport is available.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

function operationDisconnectFixture() {
    const ok = (condition, message) => { if (!condition) throw Error(message); };
    const original = { WebSocket: window.WebSocket, reloadAllData, getTxState, ajax: $.ajax, systemPaused,
        online: Object.getOwnPropertyDescriptor(navigator, 'onLine') };
    // Model an online browser losing its controller, even when the host test
    // runs in a network-isolated container. Browser-offline has separate cases.
    Object.defineProperty(navigator, 'onLine', {configurable:true, get:()=>true});
    const sockets = [], httpMethods = [];
    class Socket {
        static OPEN=1; static CONNECTING=0;
        readyState=0; listeners={}; sent=[];
        constructor() { sockets.push(this); }
        addEventListener(type, callback) { (this.listeners[type] ||= []).push(callback); }
        emit(type, event={}) { for (const callback of this.listeners[type] || []) callback(event); }
        open() { this.readyState=1; this.emit('open'); }
        message(value) { this.emit('message', {data:JSON.stringify(value)}); }
        send(text) { this.sent.push(JSON.parse(text)); }
    }
    window.WebSocket=Socket; reloadAllData=()=>{}; getTxState=()=>{}; systemPaused=true;
    $.ajax=options=>{httpMethods.push(String(options.method || options.type || 'GET').toUpperCase());return original.ajax(options);};
    try {
        for (const active of [false,true]) for (const failure of ['close','error','fallback']) {
            clearWebSocketReconnectTimer(); clearWsprBandCatalogPendingRequest(); ws=null;
            communicationInterrupted=false; reloadAfterReconnectPending=false;
            backendCurrentlyConnected=true; websocketCurrentlyConnected=false;
            const connected=connectWebSocket('ws://fixture'); connected.open();
            currentRuntimeTransmitBackend='si5351';
            handleOperationConfigSnapshot({mode:'WSPR',transmit:active,callsign:'K1ABC',gridsquare:'FN31',enableOnBoot:'Never',wsprFrequencyHz:14095600});
            updateRuntimeControlConfigStatus('WSPR',active);
            connected.message({tx_state:active?'transmitting':'idle'});
            const expected=active?'Transmitting':'Transmit paused';
            ok(document.getElementById('operationCurrentState').textContent===expected,'known runtime fixture must load: '+JSON.stringify({active,failure,actual:document.getElementById('operationCurrentState').textContent,expected}));
            const cached=JSON.stringify({operationSnapshot,currentRuntimeStatus,currentRuntimeConfigStatus});
            let failing=connected;
            if (failure==='fallback') { ws=null; failing=connectWebSocket('ws://fixture',5000,1); }
            failing.readyState=3;
            failing.emit(failure==='close'?'close':'error',{code:1006,message:'fixture disconnect'});
            ok(document.getElementById('operationCurrentState').textContent==='Reconnecting',failure+' must repaint cached '+expected);
            ok(document.getElementById('operationStateDetail').textContent.includes('Last known operating values'), 'cached values must be identified');
            ok(!document.getElementById('operationRecoveryActions').hidden,'recovery controls must be visible');
            ok(JSON.stringify({operationSnapshot,currentRuntimeStatus,currentRuntimeConfigStatus})===cached,'disconnect must retain authoritative cache');
            clearWebSocketReconnectTimer(); clearWsprBandCatalogPendingRequest(); ws=null;
            const resumed=connectWebSocket('ws://fixture'); resumed.open();
            updateRuntimeControlConfigStatus('WSPR',false);
            resumed.message({tx_state:'idle'});
            ok(document.getElementById('operationCurrentState').textContent==='Transmit paused','fresh runtime must restore known status');
        }
        ok(httpMethods.every(method=>method==='GET'),'disconnect must not write HTTP configuration');
        ok(sockets.every(socket=>socket.sent.every(message=>['wspr_band_catalog','get_tx_state','test_tone_status'].includes(message.command))), 'disconnect must not dispatch transmitter commands');
        return 'PASS: actual close/error/fallback handlers repaint paused and active cached states without mutation';
    } finally {
        clearWebSocketReconnectTimer(); clearWsprBandCatalogPendingRequest(); ws=null;
        window.WebSocket=original.WebSocket; reloadAllData=original.reloadAllData; getTxState=original.getTxState;
        $.ajax=original.ajax; systemPaused=original.systemPaused;
        if (original.online) Object.defineProperty(navigator, 'onLine', original.online);
        else delete navigator.onLine;
    }
}

function spotsRequestBehavior() {
    const ok = (value, label) => { if (!value) throw Error(label); };
    const original = {ajax: $.ajax, timeout: window.setTimeout, clear: window.clearTimeout, href: location.href, callsign: document.getElementById("callsign").value};
    const requests = [], timers = new Map(); let nextTimer = 900000;
    const busy = () => document.querySelector(".card-body.tab-content").getAttribute("aria-busy");
    $.ajax = options => {
        if (options.url !== "fetch_spots.php") return original.ajax(options);
        const request = {options, aborted: 0, done(fn) {this.success = fn; return this;}, fail(fn) {this.failure = fn; return this;}, always(fn) {this.complete = fn; return this;}, abort() {this.aborted++;}};
        requests.push(request); return request;
    };
    window.setTimeout = (fn, ms) => { if (ms !== 300000) return original.timeout(fn, ms); const id = nextTimer++; timers.set(id, fn); return id; };
    window.clearTimeout = id => { if (!timers.delete(id)) original.clear(id); };
    try {
        const url = new URL(location.href); url.searchParams.delete("demo"); history.replaceState(null, "", url);
        document.getElementById("callsign").value = "AA0NT";
        const source = document.getElementById("spotsSource"); source.value = "auto"; source.dispatchEvent(new Event("change", {bubbles: true}));
        ok(requests.length === 1 && busy() === "true", "lookup exposes busy state");
        source.value = "wspr_live_clickhouse"; source.dispatchEvent(new Event("change", {bubbles: true}));
        ok(requests[0].aborted === 1 && requests.length === 2, "new selection aborts prior request");
        requests[0].success({data: []}); requests[0].complete();
        ok(busy() === "true" && timers.size === 0, "stale completion cannot settle active request or schedule refresh");
        fetchSpots(); ok(requests[1].aborted === 1, "stale completion cannot erase active request ownership");
        document.getElementById("callsign").value = ""; fetchSpots();
        ok(requests[2].aborted === 1, "empty-callsign early return still cancels prior work");
        document.getElementById("callsign").value = "AA0NT"; fetchSpots();
        const active = requests.at(-1); window.dispatchEvent(new Event("offline"));
        ok(active.aborted === 1 && timers.size === 0 && busy() === "false", "offline cancels request and refresh timer");
        active.failure({}, "error"); active.complete();
        ok(timers.size === 0 && busy() === "false", "late offline completion cannot schedule retry");
        ok(document.body.textContent.includes("browser went offline"), "offline result stays visible");
    } finally {
        for (const id of timers.keys()) timers.delete(id);
        $.ajax = original.ajax; window.setTimeout = original.timeout; window.clearTimeout = original.clear;
        history.replaceState(null, "", original.href); document.getElementById("callsign").value = original.callsign;
        document.getElementById("spotsSource").dispatchEvent(new Event("change", {bubbles: true}));
    }
    return "Real Spots request cancellation, stale completion, early return, offline and busy-state checks passed";
}

function runtimeContractBehavior() {
    const ok = (value, label) => { if (!value) throw Error(label); };
    const field = id => document.getElementById(id);
    const original = {runtime: currentRuntimeStatus, config: currentRuntimeConfigStatus, snapshot: operationSnapshot,
        ajax: ajaxWithEndpointFallback, refresh: getTxState, socket: ws, online: Object.getOwnPropertyDescriptor(navigator, "onLine")};
    Object.defineProperty(navigator, "onLine", {configurable: true, get: () => true});
    try {
        for (const [value, expected] of [[true, true], [false, false], ["true", true], ["false", false],
            [1, true], ["1", true], [0, false], ["0", false], ["invalid", null]]) {
            ok(getConfigBoolValue({Transmit: value}, "Operation", "Transmit", null) === expected,
                "preserve transmit readback for " + JSON.stringify(value));
        }
        for (const mode of ["QRSS", "FSKCW", "DFCW"]) {
            currentRuntimeConfigStatus = {mode, transmitEnabled: true};
            currentRuntimeStatus = normalizeRuntimeStatus({runtime_mode: mode, tx_state: "transmitting", frequency_hz: 14097100,
                offset_hz: 5, selector_gpio_enabled: true, selector_gpio: 4, selector_gpio_active_high: true,
                cw_message: "A  B", cw_active_char_index: 2, next_transmission_at: "2026-11-04T20:00:00Z", plan_type: "STALE-WSPR"});
            renderRuntimeControlStatus();
            ok(field("runtime_wspr_plan_value").textContent === "A  B", mode + " renders actual message and spaces instead of stale WSPR plan");
            ok(field("runtime_wspr_plan_value").querySelector(".is-active").textContent === " ", mode + " active character retains whitespace");
            ok(field("runtime_frequency_value").textContent.includes("14.0971 MHz @ GPIO4H"), mode + " frequency and selector");
            if (mode !== "QRSS") ok(field("runtime_frequency_value").textContent.includes("5 Hz"), mode + " shift keeps Hz units");
            currentRuntimeStatus.txState = "idle"; renderRuntimeControlStatus();
            ok(field("runtime_wspr_plan_value").textContent === "2026-11-04T20:00:00Z", mode + " idle next time");
            currentRuntimeConfigStatus.transmitEnabled = false; renderRuntimeControlStatus();
            ok(field("runtime_wspr_plan_value").textContent === "Disabled", mode + " paused state cannot display stale next time");
        }
        currentRuntimeConfigStatus = {mode: "WSPR", transmitEnabled: true};
        currentRuntimeStatus = normalizeRuntimeStatus({runtime_mode: "WSPR", tx_state: "idle", frequency_is_skip: true, frequency_hz: 14097100,
            plan_type: "Type2AndType3", frame_count: 2, current_frame: 1, frame_callsign: "AA0NT/12", frame_locator: "EM18IG", power_dbm: 20});
        renderRuntimeControlStatus();
        ok(field("runtime_frequency_value").textContent === "(Skip)", "skip window is not a stale frequency");
        ok(field("runtime_wspr_plan_value").textContent === "Type2AndType3 F1/2 AA0NT/12 EM18IG 20dBm", "frame, identity and power remain meaningful");
        ok(field("stop_transmit").disabled, "idle enabled scheduling cannot expose Stop as active");
        currentRuntimeStatus.txState = "transmitting"; renderRuntimeControlStatus();
        ok(!field("stop_transmit").disabled, "actual active runtime enables Stop");
        const sent = []; ws = {readyState: WebSocket.OPEN, send: text => sent.push(JSON.parse(text))};
        stopTransmission(); stopTransmission();
        ok(sent.length === 1 && sent[0].command === "stop" && sent[0].persist_transmit === true && Object.keys(sent[0]).length === 2,
            "Stop is explicit, persistent and single-flight");
        clearStopRequestTimeout(); stopRequestInFlight = false;
        const requests = []; let pending; let refreshes = 0;
        getTxState = () => {refreshes++;};
        ajaxWithEndpointFallback = (endpoint, options) => {
            ok(endpoint === SETTINGS_ENDPOINT && options.type === "PATCH", "canonical settings mutation boundary");
            requests.push(JSON.parse(options.data)); pending = $.Deferred(); return pending;
        };
        operationSnapshot = {...operationSnapshot, enableOnBoot: "Never"};
        for (const [value, expected] of [["restart", "Always"], ["follow_last", "Follow"], ["disable", "Never"]]) {
            const radio = document.querySelector(`input[name="operation_reboot_behavior"][value="${value}"]`);
            radio.checked = true; radio.dispatchEvent(new Event("change", {bubbles: true}));
            ok(JSON.stringify(requests.at(-1)) === JSON.stringify({Operation: {"Enable on Boot": expected}}), "actual reboot radio emits " + expected);
            pending.resolve({});
        }
        currentRuntimeStatus = normalizeRuntimeStatus({runtime_mode: "WSPR", frequency_hz: 14095600});
        updateRuntimeControlConfigStatus("WSPR", null);
        Object.defineProperty(navigator, "onLine", {configurable: true, get: () => false});
        field("transmit").checked = true;
        patchTransmitControl();
        ok(!field("transmit").checked && field("runtime_frequency_value").textContent.includes("Not available") &&
            currentRuntimeConfigStatus.transmitEnabled === null, "failed enable preserves unknown placement");
        Object.defineProperty(navigator, "onLine", {configurable: true, get: () => true});
        setTransmitFromBackend(true);
        field("transmit").checked = false;
        patchTransmitControl();
        setTransmitFromBackend(false);
        pending.reject({}, "error");
        ok(!field("transmit").checked && field("runtime_frequency_value").textContent.includes("Transmissions disabled"),
            "late failure preserves the newer confirmed disabled reading");
        const before = refreshes; requestTransmitEnabledChange(false); pending.resolve({});
        ok(JSON.stringify(requests.at(-1)) === JSON.stringify({Operation: {Transmit: false}}), "transmit uses canonical Operation field");
        ok(refreshes === before + 1, "successful transmit setting refreshes runtime immediately");
    } finally {
        clearStopRequestTimeout(); stopRequestInFlight = false;
        currentRuntimeStatus = original.runtime; currentRuntimeConfigStatus = original.config; operationSnapshot = original.snapshot;
        ajaxWithEndpointFallback = original.ajax; getTxState = original.refresh; ws = original.socket;
        if (original.online) Object.defineProperty(navigator, "onLine", original.online); else delete navigator.onLine;
        renderRuntimeControlStatus();
    }
    return "Actual runtime modes, message progression, next-time/paused state, Stop, reboot radios and transmit refresh passed";
}

async function reviewIntegratedUi(client, origin, evidence) {
    fs.mkdirSync(evidence, {recursive: true});
    const evaluate = expression => client.evaluate(expression);
    const settled = () => client.settleRendering();
    const waitFor = (expression, description) => waitForCondition(() => evaluate(expression), description);
    const capture = async name => {
        const shot = await client.send("Page.captureScreenshot", {format:"png"});
        fs.writeFileSync(path.join(evidence, `${name}.png`), Buffer.from(shot.data, "base64"));
    };
    const measure = () => evaluate(`(() => {
        const pixel = document.createElement('canvas').getContext('2d', {willReadFrequently:true});
        function rgba(color) {pixel.clearRect(0,0,1,1);pixel.fillStyle=color;pixel.fillRect(0,0,1,1);return [...pixel.getImageData(0,0,1,1).data];}
        function background(node) {
            const ancestors=[];for(let n=node;n;n=n.parentElement)ancestors.unshift(n);
            return ancestors.reduce((base,n)=>{const c=rgba(getComputedStyle(n).backgroundColor),a=c[3]/255;return c.slice(0,3).map((v,i)=>v*a+base[i]*(1-a));},[255,255,255]);
        }
        function luminance(c) {return c.map(v=>{v/=255;return v<=.04045?v/12.92:((v+.055)/1.055)**2.4;}).reduce((s,v,i)=>s+v*[.2126,.7152,.0722][i],0);}
        const contrast=(a,b)=>{const x=luminance(a),y=luminance(b);return (Math.max(x,y)+.05)/(Math.min(x,y)+.05);};
        const buttons=[...document.querySelectorAll('.btn,.nav-link')].filter(n=>!n.disabled&&!n.classList.contains('disabled')&&n.getClientRects().length&&n.textContent.trim()&&!n.closest('details:not([open])')&&getComputedStyle(n).visibility!=='hidden').map(n=>({id:n.id||n.textContent.trim(),ratio:contrast((()=>{const c=rgba(getComputedStyle(n).color),b=background(n),a=c[3]/255;return c.slice(0,3).map((v,i)=>v*a+b[i]*(1-a));})(),background(n)),font:getComputedStyle(n).fontSize,color:getComputedStyle(n).color,bg:background(n)}));
        const dangling=[...document.querySelectorAll('[aria-describedby]')].filter(n=>n.getClientRects().length).flatMap(n=>n.getAttribute('aria-describedby').split(/\\s+/).filter(id=>!document.getElementById(id)).map(id=>({control:n.id,id})));
        return {width:innerWidth,height:innerHeight,scrollWidth:document.documentElement.scrollWidth,buttons,dangling};
    })()`);
    await client.send("Page.addScriptToEvaluateOnNewDocument", {source:`
        // Real production log handlers receive synthetic SSE, never journalctl.
        window.EventSource=class {
            static OPEN=1;static CLOSED=2;readyState=1;listeners={};
            constructor(){window.__reviewLogStream=this;}
            addEventListener(type,handler){(this.listeners[type]||=[]).push(handler);}
            close(){this.readyState=2;}
            emit(type,data){const e={type,data:JSON.stringify(data)};this['on'+type]?.(e);for(const f of this.listeners[type]||[])f(e);}
        };
    `});
    await client.send("DOM.enable");await client.send("CSS.enable");
    const measurements=[];
    let navigationGeneration = 0;
    for (const view of ["operation","config","logs","spots","maintenance"]) {
        // Page.navigate can return while the old document is still ready.
        // Retire that document explicitly so its cached runtime/tone state
        // cannot satisfy the new page's load predicate.
        const retired = ++navigationGeneration;
        await evaluate(`window.__integratedReviewRetiredDocument=${retired}`);
        await client.send("Page.navigate", {url:`${origin}/index.php?page=${view}${view==='spots'?'&demo=1':''}`});
        await waitFor(`window.__integratedReviewRetiredDocument!==${retired} && document.readyState==='complete' && typeof applyThemePreference==='function' && window.PicoFirmwareSafety?.locked===false`, `${view} fresh document and idle host firmware status`);
        await client.send("Page.bringToFront");
        if (view === 'config') {
            // This visual fixture renders sample settings while its HTTP router refuses /config.
            await waitFor('window.ControllerMode?.transmitter', 'verified local Setup host');
            await evaluate('SetupTargets.localLoaded()');
        }
        if (view==='operation') {
            console.log(await evaluate(`(${operationDisconnectFixture.toString()})()`));
            console.log(await evaluate(`(${runtimeContractBehavior.toString()})()`));
        }
        if (view === "operation") {
            const prior = await evaluate("({status: currentRuntimeStatus, config: currentRuntimeConfigStatus, snapshot: operationSnapshot})");
            await evaluate("operationSnapshot = {...operationSnapshot, wsprFrequencyHz: 0}");
            const plan = {runtime_mode: "WSPR", tx_state: "waiting", plan_type: "Type1", frequency_hz: 14095600, offset_hz: 37};
            const cleared = {...plan, tx_state: "idle", plan_type: "", offset_hz: 0};
            const cases = [
                ["disabled", false, cleared, "Transmissions disabled"],
                ["unknown", null, cleared, "Not available"],
                ["waiting", true, plan, "+37 Hz"],
                ["confirmed-stop", false, plan, "Transmissions disabled"],
                ["no-status", null, null, "Not available"],
                ["frequency_gpio", true, {...plan, offset_hz: -37, selector_gpio_enabled: true, selector_gpio: 7}, "-37 Hz"],
                ["frequency", true, {...plan, tx_state: "transmitting", offset_hz: 0}, "0 Hz"],
                ["missing", true, {...plan, offset_hz: undefined}, "Not available"],
                ["null", true, {...plan, offset_hz: null}, "Not available"],
                ["blank", true, {...plan, offset_hz: ""}, "Not available"],
                ["other-mode", true, {...plan, runtime_mode: "FSKCW"}, "Not available"],
                ["no-dial", true, {...plan, frequency_hz: 0}, "Not available"],
                ["skip", true, {...plan, state: "skipped", frequency_is_skip: true}, null],
            ];
            for (const width of [1440, 390]) {
                await client.send("Emulation.setDeviceMetricsOverride", {width, height: width === 390 ? 844 : 1000, deviceScaleFactor: 1, mobile: width === 390});
                for (const [name, enabled, message, expected] of cases) {
                    const result = await evaluate(`(() => {
                        applyThemePreference("light");
                        currentRuntimeStatus = normalizeRuntimeStatus(${JSON.stringify(message)});
                        updateRuntimeControlConfigStatus("WSPR", ${enabled});
                        const node = document.getElementById("runtime_frequency_value");
                        const secondary = document.getElementById("runtime_frequency_secondary_label");
                        window.scrollTo({top: 0, behavior: "instant"});
                        return {primary: document.getElementById("runtime_frequency_primary_label").textContent,
                            secondary: secondary.hidden ? null : secondary.textContent,
                            aligned: secondary.hidden || Math.abs(secondary.getBoundingClientRect().left - node.children[1].getBoundingClientRect().left) < 1,
                            values: Array.from(node.children, item => item.textContent)};
                    })()`);
                    assert.equal(result.primary, name === "frequency" || name === "skip" ? "USB dial" : "Next USB dial", name);
                    assert.equal(result.secondary, expected === null ? null : "Randomization", name);
                    assert.ok(result.aligned, name + " placement must align with its label");
                    assert.deepEqual(result.values, expected === null ? ["(Skip)"] :
                        [name === "no-dial" || name === "no-status" ? "Not available" : name === "frequency_gpio" ? "14.0956 MHz @ GPIO7L" : "14.0956 MHz", expected], name);
                    await settled();
                    const clip = await evaluate(`(() => {
                        const box = document.getElementById("runtime_frequency_value").closest("article").getBoundingClientRect();
                        return {x: box.x + scrollX, y: box.y + scrollY, width: box.width, height: box.height, scale: 1};
                    })()`);
                    const shot = await client.send("Page.captureScreenshot", {format: "png", clip, captureBeyondViewport: true});
                    const prefix = width === 1440 ? "docs-" : "mobile-";
                    fs.writeFileSync(path.join(evidence, prefix + name + ".png"), Buffer.from(shot.data, "base64"));
                }
            }
            await evaluate(`currentRuntimeStatus = ${JSON.stringify(prior.status)}; currentRuntimeConfigStatus = ${JSON.stringify(prior.config)}; operationSnapshot = ${JSON.stringify(prior.snapshot)}; renderRuntimeControlStatus();`);
        }
        if (view === "spots") console.log(await evaluate(`(${spotsRequestBehavior.toString()})()`));
        if (view === "logs") {
            await evaluate(`__reviewLogStream.onopen();__reviewLogStream.emit('message',{type:'journal',__REALTIME_TIMESTAMP:'1792173600000000',PRIORITY:'6',SYSLOG_IDENTIFIER:'wsprrypi-long-service-identifier',MESSAGE:'First visible record: '+ 'long-technical-value-'.repeat(14)});`);
            await waitFor("!!document.querySelector('.logs-line')", "production log record");
        }
        if (view === "maintenance") {
            await evaluate("setUpdateCheckDisabled(false);updateWsprryPiVersion();");
            await waitFor("document.getElementById('updateCheckStatus').dataset.state==='failed'", "unavailable version settles panel");
            assert.equal(await evaluate("document.getElementById('updateCheckPanelTitle').textContent"), "Unable to Check for Updates");
            // Exercise the malformed-success branch separately from HTTP failure.
            await evaluate(`window.__oldGetJson=getJsonWithEndpointFallback;getJsonWithEndpointFallback=()=>$.Deferred().resolve({}).promise();updateWsprryPiVersion();getJsonWithEndpointFallback=window.__oldGetJson;`);
            assert.equal(await evaluate("document.getElementById('updateCheckStatus').dataset.state"), "failed");
            await evaluate("setUpdateCheckDisabled(true);updateWsprryPiVersion();");
            await waitFor("document.getElementById('updateCheckStatus').dataset.state==='disabled'", "disabled preference retained");
        }
        for (const theme of ["light","dark"]) for (const size of [{name:"desktop",width:1440,height:1000},{name:"compact",width:1024,height:1000},{name:"mobile",width:390,height:844}]) {
            await client.send("Emulation.setDeviceMetricsOverride", {width:size.width,height:size.height,deviceScaleFactor:1,mobile:size.name==='mobile'});
            await evaluate(`document.documentElement.style.fontSize='';applyThemePreference('${theme}');window.scrollTo(0,0);`);
            await settled();
            if (view === "spots" && size.name === "mobile") {
                assert.ok(await evaluate("(()=>{const box=document.querySelector('.spots-card .table-responsive');return box.scrollWidth>box.clientWidth && ['auto','scroll'].includes(getComputedStyle(box).overflowX)})()"), "mobile Spots retains readable columns with horizontal navigation");
            }
            const result=await measure();measurements.push({view,theme,size:size.name,...result});fs.writeFileSync(path.join(evidence,'measurements.json'),JSON.stringify(measurements,null,2));
            assert.ok(result.scrollWidth<=result.width+1, `${view} ${theme} ${size.name} overflow: ${JSON.stringify(result)}`);
            assert.deepEqual(result.dangling,[],`${view}: descriptions resolve`);
            assert.deepEqual(result.buttons.filter(b=>b.ratio<4.5),[],`${view} ${theme} button contrast: ${JSON.stringify(result.buttons)}`);
            if (view === "logs") {
                const layout=await evaluate(`(()=>{const controls=document.querySelector('.logs-control-row').getBoundingClientRect(),line=document.querySelector('.logs-line').getBoundingClientRect();return {controlsBottom:controls.bottom,firstLine:line.top};})()`);
                assert.ok(layout.firstLine>=layout.controlsBottom,JSON.stringify(layout));
            }
            if (view === "operation" && size.name==='mobile') {
                assert.ok(await evaluate("document.querySelector('.operation-hero__controls').getBoundingClientRect().top < document.querySelector('.operation-hero__reboot').getBoundingClientRect().top"),"mobile runtime controls precede reboot policy");
            }
            await capture(`${view}-${theme}-${size.name}`);
            if (size.name==='desktop') {
                const doc=await client.send('DOM.getDocument',{depth:0});
                for(const selector of ['#operationRetryButton','#repairConfigButton','#test_tone','#updateCheckNowBtn','#updateCheckToggleBtn','#btn-clear','#btn-reconnect']) {
                    const {nodeId}=await client.send('DOM.querySelector',{nodeId:doc.root.nodeId,selector});
                    if(!nodeId)continue;
                    for(const pseudoClasses of [['hover'],['active'],['focus-visible']]) {
                        await client.send('CSS.forcePseudoState',{nodeId,forcedPseudoClasses:pseudoClasses});await settled();
                        const states=await measure();
                        assert.deepEqual(states.buttons.filter(b=>b.ratio<4.5),[],`${view} ${theme} ${selector} ${pseudoClasses} contrast: ${JSON.stringify(states.buttons)}`);
                    }
                    await client.send('CSS.forcePseudoState',{nodeId,forcedPseudoClasses:[]});
                }
            }
            if(size.name==='mobile') {
                await evaluate("document.querySelector('.footer-meta').open=true;window.scrollTo(0,document.body.scrollHeight)");await settled();
                const about=await evaluate("(()=>{const r=document.querySelector('.footer-meta__panel').getBoundingClientRect();return {width:r.width,left:r.left,right:r.right,scroll:document.documentElement.scrollWidth};})()");
                assert.ok(about.width>200&&about.left>=0&&about.right<=size.width+1&&about.scroll<=size.width+1,JSON.stringify(about));
                if(theme==='dark')await capture(`${view}-about-dark-mobile`);
                await evaluate("document.querySelector('.footer-meta').open=false;window.scrollTo(0,0)");
            }
            await evaluate("document.documentElement.style.fontSize='200%';syncFixedChromeOffsets();window.scrollTo(0,0)");await settled();
            assert.ok(await evaluate("document.documentElement.scrollWidth<=innerWidth+1"),`${view} ${theme} ${size.name} 200% text overflow`);
            const shellBounds=await evaluate(`(()=>{
                const nodes=[...document.querySelectorAll('.navbar-signal-status__value,.time-label,.time-value,#mainNav .nav-link')].filter(n=>n.getClientRects().length);
                return nodes.map(n=>{const box=n.getBoundingClientRect(),range=document.createRange();range.selectNodeContents(n);const text=range.getBoundingClientRect();const parent=n.closest('.navbar-signal-status,.card-header,#mainNavbar').getBoundingClientRect();return {id:n.id||n.className,left:text.left,right:text.right,parentLeft:parent.left,parentRight:parent.right,viewport:innerWidth,boxLeft:box.left,boxRight:box.right};});
            })()`);
            assert.deepEqual(shellBounds.filter(b=>b.left<b.parentLeft-1||b.right>b.parentRight+1||b.right>b.viewport+1),[],`${view} ${theme} ${size.name} 200% clipped shell text: ${JSON.stringify(shellBounds)}`);
            const brandOverlap=await evaluate(`(()=>{
                const range=document.createRange();range.selectNodeContents(document.querySelector('.navbar-brand-copy'));
                const copy=range.getBoundingClientRect(),status=document.querySelector('.navbar-signal-status').getBoundingClientRect();
                return copy.left<status.right-1&&copy.right>status.left+1&&copy.top<status.bottom-1&&copy.bottom>status.top+1;
            })()`);
            assert.equal(brandOverlap,false,`${view} ${theme} ${size.name} 200% brand/status overlap`);
            if(view==='operation') {
                const stopBounds=await evaluate(`(()=>{
                    const button=document.getElementById('stop_transmit'),box=button.getBoundingClientRect(),panel=button.parentElement.getBoundingClientRect();
                    return {left:box.left,right:box.right,panelLeft:panel.left,panelRight:panel.right,scroll:button.scrollWidth,client:button.clientWidth};
                })()`);
                assert.ok(stopBounds.left>=stopBounds.panelLeft&&stopBounds.right<=stopBounds.panelRight+1&&stopBounds.scroll<=stopBounds.client+1,
                    `200% Stop control must fit its panel: ${JSON.stringify(stopBounds)}`);
            }
            if(view==='maintenance' && size.name==='mobile') {
                await evaluate("document.querySelector('.navbar-toggler').focus()");
                for(const type of ['keyDown','keyUp']) await client.send('Input.dispatchKeyEvent',{type,key:' ',code:'Space',windowsVirtualKeyCode:32});
                await waitFor("document.getElementById('mainNav').classList.contains('show') && !document.getElementById('mainNav').classList.contains('collapsing')",'enlarged menu opens');
                await evaluate("document.getElementById('themeToggle').scrollIntoView({block:'center',behavior:'instant'});document.getElementById('themeToggle').focus()");await settled();
                const menu=await evaluate("(()=>{const n=document.getElementById('themeToggle'),r=n.getBoundingClientRect();return {top:r.top,bottom:r.bottom,height:innerHeight,focused:document.activeElement===n};})()");
                assert.ok(menu.top>=0&&menu.bottom<=menu.height&&menu.focused,`200% mobile navigation must reach theme control: ${JSON.stringify(menu)}`);
                await capture(`maintenance-menu-${theme}-mobile-200-percent`);
                await evaluate("document.querySelector('.navbar-toggler').scrollIntoView({block:'center',behavior:'instant'});document.querySelector('.navbar-toggler').focus()");
                for(const type of ['keyDown','keyUp']) await client.send('Input.dispatchKeyEvent',{type,key:' ',code:'Space',windowsVirtualKeyCode:32});
                await waitFor("!document.getElementById('mainNav').classList.contains('show') && !document.getElementById('mainNav').classList.contains('collapsing')",'enlarged menu closes');
                assert.ok(await evaluate("document.activeElement===document.querySelector('.navbar-toggler') && getComputedStyle(document.activeElement).outlineStyle==='solid'"),'menu closes with visible keyboard focus');
                await evaluate("window.scrollTo(0,0)");
            }
            if(view==='logs') {
                const bounds=await evaluate(`(()=>{const p=document.getElementById('logs-overlay-controls').getBoundingClientRect();return [...document.querySelectorAll('#logs-overlay-controls .btn')].map(n=>{const r=n.getBoundingClientRect();return {id:n.id,left:r.left,right:r.right,containerLeft:p.left,containerRight:p.right,scroll:n.scrollWidth,client:n.clientWidth};});})()`);
                assert.deepEqual(bounds.filter(b=>b.left<b.containerLeft||b.right>b.containerRight+1||b.scroll>b.client+1),[],JSON.stringify(bounds));
                const rects=await evaluate("[...document.querySelectorAll('#logs-overlay-controls .btn')].map(n=>{const r=n.getBoundingClientRect();return {left:r.left,right:r.right,top:r.top,bottom:r.bottom};})");
                assert.ok(rects[0].right<=rects[1].left||rects[0].bottom<=rects[1].top,'log controls must not overlap');
            }
            if (size.name==='mobile' && theme==='dark') await capture(`${view}-dark-mobile-200-percent`);
            if(view==='logs' && size.name==='mobile' && theme==='dark') {
                await evaluate("document.querySelector('.logs-control-row').scrollIntoView({block:'center',behavior:'instant'})");await settled();
                await capture('logs-dark-mobile-200-controls');
            }
            await evaluate("document.documentElement.style.fontSize=''");
        }
        if (view === "config") {
            for (const mode of ["WSPR","QRSS","FSKCW","DFCW"]) {
                await evaluate(`configAutosaveSuspended=true;applyConfigModeSelection('${mode}');`);await settled();
                assert.equal(await evaluate("selectedConfigMode()"),mode);
                const draft = await evaluate("document.getElementById('qrss_frequency').value");
                if(mode !== 'WSPR') assert.equal(await evaluate("document.querySelector('label[for=\"qrss_frequency\"]').textContent"), ({QRSS:'Carrier Frequency',FSKCW:'Space Frequency',DFCW:'Dot Frequency'})[mode]);
                await capture(`config-${mode}-dark-mobile`);
                assert.equal(await evaluate("document.getElementById('qrss_frequency').value"),draft);
                if(mode === 'QRSS') {
                    await client.send('Emulation.setDeviceMetricsOverride',{width:1440,height:1800,deviceScaleFactor:1,mobile:false});
                    await evaluate("applyThemePreference('light');document.querySelector('footer.fixed-bottom').style.visibility='hidden';document.getElementById('qrss_config').scrollIntoView({block:'start'});window.scrollBy(0,-100)");await settled();
                    const clip=await evaluate("(()=>{const b=document.getElementById('qrss_config').getBoundingClientRect();return {x:b.x,y:b.y+scrollY,width:b.width,height:b.height,scale:1};})()");
                    const shot=await client.send('Page.captureScreenshot',{format:'png',captureBeyondViewport:true,clip});
                    fs.writeFileSync(path.join(evidence,'docs-CW_Mode.png'),Buffer.from(shot.data,'base64'));
                    await client.send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
                    await evaluate("document.querySelector('footer.fixed-bottom').style.visibility='';applyThemePreference('dark');window.scrollTo(0,0)");await settled();
                }
            }
        }
    }
    // Open and dismiss Test Tone entirely by keyboard; no Start is invoked.
    await evaluate("document.getElementById('test_tone').focus()");
    for(const type of ['keyDown','keyUp']) await client.send('Input.dispatchKeyEvent',{type,key:' ',code:'Space',windowsVirtualKeyCode:32});
    await waitFor("document.getElementById('testToneModal').classList.contains('show')",'keyboard opens Test Tone');
    await waitFor("document.getElementById('testToneModal').contains(document.activeElement)",'modal receives keyboard focus');
    for(const type of ['keyDown','keyUp']) await client.send('Input.dispatchKeyEvent',{type,key:'Escape',code:'Escape',windowsVirtualKeyCode:27});
    await waitFor("!document.getElementById('testToneModal').classList.contains('show') && document.activeElement.id==='test_tone'",'Escape restores trigger focus');
    assert.equal(await evaluate("getComputedStyle(document.activeElement).outlineStyle"),'solid','keyboard focus outline is visible');
    await capture('maintenance-keyboard-return-dark-mobile');
    fs.writeFileSync(path.join(evidence,"measurements.json"),JSON.stringify(measurements,null,2));
    console.log(`Integrated console: 5 pages, 4 modes, 2 themes x 3 viewports, 200% text, button contrast, descriptions and first-record clearance passed; ${evidence}`);
    await require("./page_warning_browser.js").reviewPageWarnings(client, origin, path.join(evidence, "page-warnings"));
}
module.exports={reviewIntegratedUi};
