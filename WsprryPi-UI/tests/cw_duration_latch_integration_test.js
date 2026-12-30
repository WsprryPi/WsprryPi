"use strict";

const { waitForPhp, createBrowserProfile, freePort, waitFor, launchBrowser, finishFixture, spawnFixtureChild, waitForSpawn } = require("./browser_harness.js");

const assert = require("node:assert/strict");
const http = require("node:http");
const path = require("node:path");
const fs = require("node:fs");

const UI_ROOT = path.resolve(__dirname, "..");


async function browserTest() {
    const fail = (message) => { throw new Error(message); };
    const equal = (actual, expected, message) => {
        if (actual !== expected) {
            fail(`${message}: expected ${JSON.stringify(expected)}, got ${JSON.stringify(actual)}`);
        }
    };
    const ok = (condition, message) => { if (!condition) fail(message); };
    const includes = (actual, expected, message) => {
        ok(String(actual).includes(expected), `${message}: ${JSON.stringify(actual)}`);
    };

    class FakeClock {
        constructor() {
            this.now = 0;
            this.nextId = 1;
            this.tasks = new Map();
        }

        setTimeout(callback, delay = 0) {
            const id = this.nextId++;
            this.tasks.set(id, { callback, due: this.now + Number(delay || 0) });
            return id;
        }

        clearTimeout(id) {
            this.tasks.delete(id);
        }

        tick(milliseconds) {
            const end = this.now + milliseconds;
            while (true) {
                const ready = [...this.tasks.entries()]
                    .filter(([, task]) => task.due <= end)
                    .sort((a, b) => a[1].due - b[1].due || a[0] - b[0])[0];
                if (!ready) break;
                const [id, task] = ready;
                this.tasks.delete(id);
                this.now = task.due;
                task.callback();
            }
            this.now = end;
        }

        reset() {
            this.now = 0;
            this.tasks.clear();
        }
    }

    class FakeDeferred {
        constructor() {
            this.doneCallbacks = [];
            this.failCallbacks = [];
            this.alwaysCallbacks = [];
            this.settled = false;
            this.outcome = "";
            this.args = [];
        }

        done(callback) {
            if (this.outcome === "resolved") callback(...this.args);
            else if (!this.settled) this.doneCallbacks.push(callback);
            return this;
        }
        fail(callback) {
            if (this.outcome === "rejected") callback(...this.args);
            else if (!this.settled) this.failCallbacks.push(callback);
            return this;
        }
        always(callback) {
            if (this.settled) callback(...this.args);
            else this.alwaysCallbacks.push(callback);
            return this;
        }

        resolve() {
            if (this.settled) return;
            this.settled = true;
            this.outcome = "resolved";
            this.doneCallbacks.forEach((callback) => callback());
            this.alwaysCallbacks.forEach((callback) => callback());
        }

        reject(xhr, textStatus = "error") {
            if (this.settled) return;
            this.settled = true;
            this.outcome = "rejected";
            this.args = [xhr, textStatus];
            this.failCallbacks.forEach((callback) => callback(xhr, textStatus));
            this.alwaysCallbacks.forEach((callback) => callback());
        }
    }

    // Every controller response is mocked; container network isolation must
    // not turn these autosave scenarios into browser-offline scenarios.
    Object.defineProperty(navigator, "onLine", { configurable: true, get: () => true });
    const clock = new FakeClock();
    window.setTimeout = clock.setTimeout.bind(clock);
    window.clearTimeout = clock.clearTimeout.bind(clock);

    const patches = [];
    let patchMode = "success";
    let pendingPatch = null;
    ajaxWithEndpointFallback = (endpoint, options) => {
        const deferred = new FakeDeferred();
        patches.push({ endpoint, options, deferred });
        if (patchMode === "success") deferred.resolve();
        else if (patchMode === "pending") pendingPatch = deferred;
        else if (patchMode === "transient") deferred.reject({ status: 0 }, "error");
        return deferred;
    };

    const statusTransitions = [];
    const realSetConfigSaveStatus = setConfigSaveStatus;
    setConfigSaveStatus = (state, message = "", detail = "", options = {}) => {
        statusTransitions.push({ state, message, detail });
        return realSetConfigSaveStatus(state, message, detail, options);
    };

    const dialogs = [];
    showMessageDialog = (options) => { dialogs.push(options); };
    showBackendStatus = () => {};
    clearBackendStatus = () => {};
    persistLocalConfigDraftIfPossible = () => {};
    removePersistedConfigDraft = () => {};

    const field = (id) => document.getElementById(id);
    const setValue = (id, value, eventType = "input") => {
        field(id).value = String(value);
        field(id).dispatchEvent(new Event(eventType, { bubbles: true }));
    };
    const selectMode = (mode) => {
        field("qrss_mode").checked = true;
        ["QRSS", "FSKCW", "DFCW"].forEach((value) => {
            field(`mode_${value.toLowerCase()}`).checked = value === mode;
        });
    };

    // Keep this focused on the real CW controls and their validation. Other
    // Setup panels are orthogonal and may be empty when the PHP fixture runs
    // without a controller backend.
    const productionValidatePage = validatePage;
    validatePage = () => {
        const mode = selectedConfigMode();
        let valid = validateCwMessage() &&
            validateCwDotSeconds() &&
            validateCwRepeatMinutes() &&
            validateCwStartSecond();
        const activeIds = mode === "DFCW"
            ? ["dfcw_intra_element_gap", "dfcw_inter_character_gap", "dfcw_inter_word_gap"]
            : ["cw_intra_element_gap", "cw_inter_character_gap", "cw_inter_word_gap"];
        activeIds.forEach((id) => {
            valid = validatePositiveCwField(id, "Enter a positive spacing value.") && valid;
        });
        return valid;
    };

    // This isolated fixture supplies local fields rather than fetching the owner.
    window.SetupTargets.localLoaded();
    const reset = (mode = "QRSS") => {
        clock.reset();
        patches.length = 0;
        dialogs.length = 0;
        statusTransitions.length = 0;
        patchMode = "success";
        pendingPatch = null;
        configAutosaveTimer = null;
        configSaveStatusClearTimer = null;
        configAutosaveSuspended = false;
        configAutosaveInFlight = false;
        configAutosavePendingAfterFlight = false;
        configAutosaveDirty = false;
        configAutosaveNetworkPaused = false;
        lastSavedConfigPayload = "";
        persistedStationIdentity = null;
        lastFailedConfigPayload = "";
        lastFailedConfigMessage = "";
        cwDurationPolicyLatched = false;
        selectMode(mode);
        field("qrss_message").value = "E";
        field("dot_length").value = "1";
        field("tx_repeat_every").value = "1";
        field("tx_start_second").value = "5";
        field("cw_intra_element_gap").value = "1";
        field("cw_inter_character_gap").value = "3";
        field("cw_inter_word_gap").value = "7";
        field("dfcw_intra_element_gap").value = "0.333333";
        field("dfcw_inter_character_gap").value = "1";
        field("dfcw_inter_word_gap").value = "3";
        field("qrss_message").setCustomValidity("");
        clearFieldValidationState(field("qrss_message"));
        realSetConfigSaveStatus("", "", "");
        statusTransitions.length = 0;
    };

    const assertLatched = (draft) => {
        equal(field("qrss_message").value, draft, "draft must remain unchanged");
        includes(field("qrss_message").validationMessage, "calculated", "custom validity must explain duration");
        includes(field("qrss_message").validationMessage, "repeat interval", "custom validity must name repeat interval");
        ok(field("qrss_message").classList.contains("is-invalid"), "Message must have is-invalid");
        equal(field("qrss_message").getAttribute("aria-invalid"), "true", "Message aria-invalid");
        equal(field("configSaveStatus").textContent, "Save failed", "inline short status");
        ok(field("configSaveStatusDetail").hidden, "duration must not open the top validation box");
        includes(field("qrss-message-hint").textContent, "calculated", "local Message hint must explain duration");
        includes(field("qrss-message-hint").textContent, "repeat interval", "local hint must name repeat interval");
    };

    // Pico limits are independent of the repeat interval and preserve the draft.
    const realDeviceCatalogUi = window.DeviceCatalogUi;
    window.DeviceCatalogUi = { selected: () => true, maximumJobDurationSeconds: 3600, maximumJobEvents: 512 };
    for (const mode of ["QRSS", "FSKCW", "DFCW"]) {
        reset(mode); field("tx_repeat_every").value = "120";
        for (const count of [31, 32]) {
            field("qrss_message").value = "?".repeat(count);
            ok(validateCwMessage(), mode + " must accept " + count + " complex characters");
        }
        field("qrss_message").value = "?".repeat(33);
        ok(!validateCwMessage(), mode + " must reject 33 characters");
        equal(field("qrss_message").value.length, 33, "Pico validation must not truncate");
        includes(field("qrss_message").validationMessage, "32 characters including spaces", "length explanation");
        field("qrss_message").value = " ".repeat(31) + "E";
        ok(validateCwMessage(), "spaces count within 32");
        field("qrss_message").value = " ".repeat(32) + "E";
        ok(!validateCwMessage(), "spaces count at 33");
        field("qrss_message").value = "E";
        for (const dot of [3599.999999999, 3600]) {
            field("dot_length").value = String(dot);
            ok(validateCwMessage(), "Pico duration accepts boundary " + dot);
        }
        field("dot_length").value = "3600.000001";
        ok(!validateCwMessage(), "Pico duration above 60 minutes rejected");
        includes(field("qrss_message").validationMessage, "This Pico allows", "duration names actual device limit");
        field("dot_length").value = "0.1";field("qrss_message").value = "?".repeat(32);
        window.DeviceCatalogUi.maximumJobEvents = 162;
        ok(!validateCwMessage(), "old event CAPS reject complex message");
        includes(field("qrss_message").validationMessage, "383 events", "event explanation is distinct");
        window.DeviceCatalogUi.maximumJobEvents = 512;
        window.DeviceCatalogUi.maximumJobDurationSeconds = 110.592;
        field("dot_length").value = "111";field("qrss_message").value = "E";
        ok(!validateCwMessage(), "old duration CAPS remain authoritative");
        window.DeviceCatalogUi.maximumJobDurationSeconds = 3600;
    }
    reset();field("tx_repeat_every").value="120";
    field("dot_length").value="0.3333333339";field("qrss_message").value="T";
    updateCwMessageLengthEstimate();
    includes(field("cw_message_length_estimate").textContent,"0.999999999 s","quantize dot before multiplying dash");
    includes(field("cw_message_length_estimate").textContent,"1 / 512 events","normal preview names event ceiling");
    field("dot_length").value="3600.000000001";field("qrss_message").value="E";
    ok(!validateCwMessage(),"one ns above duration rejected");
    includes(field("qrss_message").validationMessage,"3600.000000001 s","rejection preserves exact calculated duration");
    window.DeviceCatalogUi = { selected: () => false };
    reset();field("tx_repeat_every").value="120";field("qrss_message").value="E".repeat(33);
    ok(validateCwMessage(), "Pico character limit must not affect another backend");
    window.DeviceCatalogUi = realDeviceCatalogUi;

    // 1 and 2: local overlong input and repeated overlong edits.
    reset();
    field("dot_length").value = "20";
    setValue("qrss_message", "EE");
    clock.tick(800);
    assertLatched("EE");
    equal(patches.length, 0, "overlong local edit must not PATCH");
    setValue("qrss_message", "EEE");
    clock.tick(800);
    assertLatched("EEE");
    equal(patches.length, 0, "repeated overlong edit must not PATCH");
    equal(dialogs.length, 0, "repeated overlong edit must not open modal");

    // 3: shortening EE to T produces exactly 60 seconds at a 20-second dot.
    statusTransitions.length = 0;
    setValue("qrss_message", "T");
    clock.tick(800);
    equal(field("qrss_message").validationMessage, "", "equality must clear duration validity");
    ok(!field("qrss_message").classList.contains("is-invalid"), "equality must clear invalid styling");
    equal(field("qrss_message").getAttribute("aria-invalid"), "false", "equality aria-invalid");
    equal(patches.length, 1, "shortening recovery must PATCH once");
    ok(statusTransitions.some(({ state }) => state === "saving"), "recovery must enter Saving");
    ok(statusTransitions.some(({ state }) => state === "saved"), "recovery must enter Saved");

    // 4: increasing repeat interval clears the latch and saves once.
    reset();
    field("dot_length").value = "61";
    setValue("qrss_message", "E");
    assertLatched("E");
    setValue("tx_repeat_every", "2");
    clock.tick(800);
    equal(patches.length, 1, "repeat interval recovery must PATCH once");
    equal(field("qrss_message").validationMessage, "", "repeat recovery validity");
    equal(field("qrss_message").getAttribute("aria-invalid"), "false", "repeat recovery aria-invalid");

    // 5: dot length and only the active spacing group control recovery.
    reset();
    field("dot_length").value = "61";
    setValue("qrss_message", "E");
    setValue("dot_length", "60");
    clock.tick(800);
    equal(patches.length, 1, "dot-length recovery must PATCH once");
    equal(field("qrss_message").validationMessage, "", "dot-length recovery validity");

    reset("QRSS");
    field("dot_length").value = "20";
    setValue("qrss_message", "EE");
    setValue("dfcw_inter_character_gap", "0.1");
    clock.tick(800);
    assertLatched("EE");
    equal(patches.length, 0, "inactive DFCW spacing must not recover QRSS");
    setValue("cw_inter_character_gap", "0.5");
    clock.tick(800);
    equal(patches.length, 1, "active QRSS spacing recovery must PATCH once");
    equal(field("qrss_message").validationMessage, "", "active spacing recovery validity");

    // 6: ordinary validation wins after duration-latch clearing.
    reset();
    field("dot_length").value = "61";
    setValue("qrss_message", "E");
    setValue("qrss_message", "");
    clock.tick(800);
    equal(field("qrss_message").validationMessage, "CW message is required.", "empty validation must survive");
    ok(field("qrss_message").classList.contains("is-invalid"), "empty Message remains invalid");
    equal(patches.length, 0, "empty Message must not PATCH");
    ok(field("configSaveStatusDetail").hidden, "ordinary validation must not open the top box");

    reset();
    field("dot_length").value = "61";
    setValue("qrss_message", "E");
    setValue("qrss_message", "E@");
    clock.tick(800);
    equal(field("qrss_message").validationMessage, "CW message contains unsupported character @.", "unsupported validation must survive");
    ok(field("qrss_message").classList.contains("is-invalid"), "unsupported Message remains invalid");
    equal(patches.length, 0, "unsupported Message must not PATCH");

    // 7: a structured rejection latches inline and completion cannot retry.
    reset();
    patchMode = "pending";
    setValue("qrss_message", "E");
    clock.tick(800);
    equal(patches.length, 1, "valid draft must begin one PATCH");
    field("dot_length").value = "61";
    validateCwMessage();
    pendingPatch.reject({
        status: 400,
        responseJSON: {
            error: "invalid_config",
            message: "Configured QRSS message duration of 1m 01s exceeds repeat_every interval of 1m 00s. Reduce the message length, shorten the unit length, or increase repeat_every.",
            policy: "cw_duration_repeat_interval",
            field: "CW.Message",
            mode: "QRSS",
            message_duration_seconds: 61,
            repeat_interval_seconds: 60,
        },
    });
    assertLatched("E");
    clock.tick(1600);
    equal(patches.length, 1, "structured rejection completion must not retry overlong payload");

    // 8: exercise the real connectWebSocket message routing.
    class FakeWebSocket {
        static CONNECTING = 0;
        static OPEN = 1;
        static CLOSED = 3;
        constructor(url) {
            this.url = url;
            this.readyState = FakeWebSocket.CONNECTING;
            this.listeners = new Map();
            FakeWebSocket.instances.push(this);
        }
        addEventListener(type, callback) {
            if (!this.listeners.has(type)) this.listeners.set(type, []);
            this.listeners.get(type).push(callback);
        }
        emit(type, event) {
            (this.listeners.get(type) || []).forEach((callback) => callback(event));
        }
        close() { this.readyState = FakeWebSocket.CLOSED; }
    }
    FakeWebSocket.instances = [];
    if (ws && typeof ws.close === "function") ws.close();
    ws = null;
    window.WebSocket = FakeWebSocket;
    connectWebSocket({ proxyUrl: "ws://test/socket", directUrl: "ws://test:8081", name: "test" }, 5000);
    const socket = FakeWebSocket.instances[0];
    ok(socket, "fake WebSocket must be created");

    reset();
    field("dot_length").value = "61";
    setValue("qrss_message", "E");
    const durationMessage = "Configured QRSS message duration of 1m 01s exceeds repeat_every interval of 1m 00s. Reduce the message length, shorten the unit length, or increase repeat_every.";
    socket.emit("message", { data: JSON.stringify({
        type: "configuration",
        state: "reload_failed",
        message: durationMessage,
    }) });
    assertLatched("E");
    equal(dialogs.length, 0, "mapped duration reload failure must not open modal");

    field("dot_length").value = "1";
    validateCwMessage();
    socket.emit("message", { data: JSON.stringify({
        type: "configuration",
        state: "reload_failed",
        message: durationMessage,
    }) });
    equal(dialogs.length, 1, "duration message with valid draft must use generic modal");
    equal(dialogs[0].title, "Configuration Reload Failed", "duration fallback modal title");

    socket.emit("message", { data: JSON.stringify({
        type: "configuration",
        state: "reload_failed",
        message: "Unrelated backend failure.",
    }) });
    equal(dialogs.length, 2, "unrelated reload failure must open generic modal");
    equal(dialogs[1].message, "Unrelated backend failure.", "unrelated fallback message");

    // 9: start-second drafts validate locally, preserve zero, and autosave after correction.
    reset("DFCW");
    equal(field("tx_start_second").type, "number", "start second input type");
    equal(field("tx_start_second").min, "0", "start second minimum");
    equal(field("tx_start_second").max, "59", "start second maximum");
    equal(field("tx_start_second").step, "1", "start second step");
    ok(field("tx_start_second").required, "start second must be required");
    equal(
        getConfigIntValue({}, "CW", "Start Second", 5),
        5,
        "missing start second must populate with fallback 5"
    );
    equal(
        getConfigIntValue({ "Start Second": 0 }, "CW", "Start Second", 5),
        0,
        "population helper must preserve explicit zero"
    );
    ["QRSS", "FSKCW", "DFCW"].forEach((mode) => {
        selectMode(mode);
        field("tx_start_second").value = "59";
        ok(validateCwStartSecond(), `${mode} must share valid start-second behavior`);
    });
    const durationBefore = field("cw_message_length_estimate").textContent;
    setValue("tx_start_second", "5.5");
    clock.tick(800);
    equal(patches.length, 0, "fractional start second must block autosave");
    equal(field("tx_start_second").value, "5.5", "invalid start-second draft must remain local");
    equal(field("tx_start_second").getAttribute("aria-invalid"), "true", "invalid start second aria state");
    setValue("tx_start_second", "0");
    clock.tick(800);
    equal(patches.length, 1, "valid start-second correction must resume autosave");
    const savedPayload = JSON.parse(patches[0].options.data);
    equal(savedPayload.CW["Start Second"], 0, "autosave payload must preserve explicit zero");
    equal(field("cw_message_length_estimate").textContent, durationBefore, "start second must not alter duration estimate");
    field("wspr_mode").checked = true;
    field("qrss_mode").checked = false;
    field("tx_start_second").value = "invalid";
    ok(validateCwStartSecond(), "WSPR must ignore CW start-second validation");
    ok(!field("tx_start_second").classList.contains("is-invalid"), "WSPR must clear start-second invalid styling");

    // 10: a new edit immediately revokes stale Saved, then progresses normally.
    reset();
    syncConfigAutosaveBaseline();
    equal(field("configSaveStatus").textContent, "Saved", "baseline must begin saved");
    setValue("qrss_message", "T");
    equal(field("configSaveStatus").textContent, "Changes pending", "edit must immediately revoke Saved");
    equal(field("configSaveStatus").dataset.state, "pending", "pending status state");
    ok(hasUnsavedLocalConfigChanges(), "debounced edit must be unsaved");
    clock.tick(800);
    ok(statusTransitions.some(({ message }) => message === "Saving..."), "request must enter Saving");
    equal(field("configSaveStatus").textContent, "Saved", "successful current payload must show Saved");
    equal(hasUnsavedLocalConfigChanges(), false, "successful current payload must be saved");

    // 11: completion of an older in-flight payload cannot claim the newer edit is saved.
    reset();
    syncConfigAutosaveBaseline();
    patchMode = "pending";
    setValue("qrss_message", "T");
    clock.tick(800);
    equal(patches.length, 1, "first payload must begin one PATCH");
    equal(field("configSaveStatus").textContent, "Saving...", "first payload must show Saving");
    const firstPatch = pendingPatch;
    field("qrss_message").dispatchEvent(new Event("change", {bubbles: true}));
    equal(field("configSaveStatus").textContent, "Saving...", "Blur must not queue an identical in-flight payload");
    ok(hasUnsavedLocalConfigChanges(), "An in-flight save must still guard navigation");
    equal(configAutosaveTimer, null, "No second debounce for an unchanged in-flight payload");
    setValue("qrss_message", "EE");
    equal(field("configSaveStatus").textContent, "Changes pending", "newer edit must replace Saving with pending");
    ok(hasUnsavedLocalConfigChanges(), "newer edit must remain unsaved while first request is in flight");
    clock.tick(800);
    equal(patches.length, 1, "newer payload must queue behind first request");
    statusTransitions.length = 0;
    patchMode = "success";
    firstPatch.resolve();
    equal(field("configSaveStatus").textContent, "Changes pending", "older completion must retain pending status");
    ok(!statusTransitions.some(({ state }) => state === "saved"), "older completion must not enter Saved");
    ok(hasUnsavedLocalConfigChanges(), "older completion must not clear unsaved state");
    clock.tick(800);
    equal(patches.length, 2, "newer payload must subsequently PATCH");
    equal(field("configSaveStatus").textContent, "Saved", "only newest completion may show Saved");
    equal(hasUnsavedLocalConfigChanges(), false, "newest completion must clear unsaved state");

    // 12: invalid edits revoke stale Saved, then retain actionable validation feedback.
    reset();
    syncConfigAutosaveBaseline();
    setValue("qrss_message", "");
    equal(field("configSaveStatus").textContent, "Changes pending", "invalid edit must immediately revoke Saved");
    clock.tick(800);
    equal(field("configSaveStatus").textContent, "Invalid - not saved", "validation must replace pending feedback");
    equal(field("configSaveStatus").dataset.state, "invalid", "invalid status state");
    ok(hasUnsavedLocalConfigChanges(), "invalid edit must remain unsaved");

    // 13: suspended initial population must not display pending feedback.
    reset();
    syncConfigAutosaveBaseline();
    statusTransitions.length = 0;
    suspendConfigAutosave(true);
    setValue("qrss_message", "T");
    equal(field("configSaveStatus").textContent, "Saved", "suspended population must preserve baseline status");
    ok(!statusTransitions.some(({ state }) => state === "pending"), "suspended population must not enter pending");
    suspendConfigAutosave(false);

    // 14: invalid station identity remains local while an unrelated valid
    // setting is persisted with explicit partial-save feedback.
    reset();
    const focusedValidatePage = validatePage;
    validatePage = (options = {}) => {
        let valid = true;
        for (const id of ["callsign", "gridsquare"]) {
            setIdentityValidity(field(id));
            const fieldValid = field(id).checkValidity();
            setFieldValidationState(field(id), fieldValid);
            valid = valid && fieldValid;
        }
        return options.allowInvalidStationIdentity === true || valid;
    };
    field("wspr_mode").checked = true;
    field("qrss_mode").checked = false;
    field("callsign").value = "NXXX";
    field("gridsquare").value = "ZZ99";
    syncConfigModeSections();
    syncConfigAutosaveBaseline();
    ok(field("configSaveStatusDetail").hidden, "initial placeholder identity must not open a box");
    const paneTop = field("radio-pane").getBoundingClientRect().top;
    setValue("callsign", ""); clock.tick(1000);
    for (const grid of ["", "E", "EM", "EM1"]) {
        setValue("gridsquare", grid); clock.tick(1000);
        ok(field("configSaveStatusDetail").hidden, "incomplete identity must stay quiet after debounce");
        ok(Math.abs(field("radio-pane").getBoundingClientRect().top - paneTop) <= 0.5,
            "routine identity edits must not move the pane");
    }
    equal(patches.length, 0, "invalid identity edits alone must not PATCH");
    setConfigSaveStatus("error", "Save failed", "An earlier unrelated draft was rejected.");
    setValue("gridsquare", "EM1"); clock.tick(1000);
    equal(field("configSaveStatus").textContent, "Identity change not saved", "a confirmed saved payload retires an obsolete rejection");
    ok(field("configSaveStatusDetail").hidden, "an obsolete rejection must not linger over the remaining identity draft");
    setValue("callsign", "BAD CALL");
    field("use_led").checked = !field("use_led").checked;
    field("use_led").dispatchEvent(new Event("change", { bubbles: true }));
    clock.tick(800);
    equal(patches.length, 1, "unrelated valid change must PATCH despite invalid identity draft");
    const partialSavePayload = JSON.parse(patches[0].options.data);
    equal(partialSavePayload.WSPR["Call Sign"], "NXXX", "PATCH must retain persisted callsign");
    equal(partialSavePayload.WSPR["Grid Square"], "ZZ99", "PATCH must retain persisted locator");
    equal(
        partialSavePayload.Operation["Use LED"],
        field("use_led").checked,
        "PATCH must include the unrelated LED change"
    );
    equal(field("configSaveStatus").textContent, "Other changes saved", "partial-save status");
    ok(field("configSaveStatusDetail").hidden, "partial-save identity warning must not open the validation box");
    ok(hasUnsavedLocalConfigChanges(), "invalid identity draft must remain visibly unsaved");
    setValue("callsign", "AA0NT"); setValue("gridsquare", "EM18"); clock.tick(1000);
    equal(patches.length, 2, "corrected identity must save once");
    equal(JSON.parse(patches[1].options.data).WSPR["Call Sign"], "AA0NT", "corrected callsign is saved");
    equal(JSON.parse(patches[1].options.data).WSPR["Grid Square"], "EM18", "corrected locator is saved");
    ok(field("configSaveStatusDetail").hidden, "corrected identity must not open a box");
    validatePage = focusedValidatePage;

    // CW shows the same identity fields. Never send a partial identity draft.
    reset();
    syncConfigModeSections();
    syncConfigAutosaveBaseline();
    ok(field("op_info").checkVisibility(), "CW must keep Station Identity visible");
    setValue("gridsquare", "EM1"); clock.tick(1000);
    equal(patches.length, 0, "incomplete CW identity must stay local");
    setValue("qrss_message", "T"); clock.tick(1000);
    equal(patches.length, 1, "valid CW message must save independently");
    equal(JSON.parse(patches[0].options.data).WSPR["Grid Square"], "EM18", "retain saved locator");
    equal(field("gridsquare").value, "EM1", "preserve incomplete CW draft");
    setValue("gridsquare", "EM19"); clock.tick(1000);
    equal(patches.length, 2, "corrected CW identity must save once");
    equal(JSON.parse(patches[1].options.data).WSPR["Grid Square"], "EM19", "save corrected locator");

    // A newer incomplete draft must not roll back an acknowledged CW identity edit.
    patchMode = "pending";
    setValue("gridsquare", "EM20"); clock.tick(1000);
    setValue("gridsquare", "EM2");
    setValue("qrss_message", "EE"); clock.tick(1000);
    patchMode = "success";
    pendingPatch.resolve(); clock.tick(1000);
    equal(patches.length, 4, "queued CW message saves once");
    equal(JSON.parse(patches[3].options.data).WSPR["Grid Square"], "EM20", "keep latest acknowledged locator");
    equal(field("gridsquare").value, "EM2", "newer draft survives earlier acknowledgement");
    field("gridsquare").value = "EM20";

    for (const mode of ["QRSS", "FSKCW", "DFCW"]) {
        reset(mode);
        syncConfigModeSections();
        syncConfigAutosaveBaseline();
        productionValidatePage({allowInvalidStationIdentity: true});
        for (const id of ["callsign", "gridsquare"]) {
            ok(field(id).classList.contains("is-valid"), mode + " keeps valid " + id + " feedback");
            equal(field(id).getAttribute("aria-invalid"), "false", mode + " valid " + id);
        }
        field("callsign").value = "BAD CALL";
        productionValidatePage({allowInvalidStationIdentity: true});
        ok(field("callsign").classList.contains("is-invalid"), mode + " marks invalid callsign");
        equal(field("callsign").getAttribute("aria-invalid"), "true", mode + " invalid callsign");
        field("callsign").value = "AA0NT";
        field("gridsquare").value = "EM2";
        productionValidatePage({allowInvalidStationIdentity: true});
        ok(field("gridsquare").checkVisibility(), mode + " keeps the locator visible");
        ok(field("gridsquare").classList.contains("is-invalid"), mode + " marks an incomplete edit");
        field("gridsquare").value = "EM20";
        productionValidatePage({allowInvalidStationIdentity: true});
        ok(field("gridsquare").classList.contains("is-valid"), mode + " restores valid locator feedback");
    }

    // 15: a transient controller failure pauses autosave without an 800 ms
    // request/status loop. Further edits stay local until an existing
    // connectivity signal resumes exactly one save of the newest payload.
    reset();
    syncConfigAutosaveBaseline();
    patchMode = "transient";
    setValue("qrss_message", "T");
    clock.tick(800);
    equal(patches.length, 1, "transient failure must attempt one PATCH");
    equal(field("configSaveStatus").textContent, "Save paused", "transient status must remain paused");
    includes(
        field("configSaveStatusDetail").textContent,
        "controller could not be reached",
        "transient detail must explain the controller failure"
    );
    ok(configAutosaveNetworkPaused, "transient failure must latch network pause");
    ok(hasUnsavedLocalConfigChanges(), "transient failure must retain unsaved state");
    const pausedTransitionCount = statusTransitions.length;
    setConfigLoadFailureState();
    equal(field("configSaveStatus").textContent, "Save paused", "config polling must preserve paused-save feedback");
    equal(statusTransitions.length, pausedTransitionCount, "config polling must not repeat paused live feedback");
    clock.tick(8000);
    equal(patches.length, 1, "paused autosave must not poll with PATCH requests");
    equal(statusTransitions.length, pausedTransitionCount, "paused autosave must not repeat live status announcements");

    setValue("dot_length", "61"); clock.tick(1000);
    equal(field("configSaveStatus").textContent, "Save paused", "local duration error must preserve connection failure status");
    ok(!field("configSaveStatusDetail").hidden, "local duration error must preserve connection failure details");
    includes(field("qrss-message-hint").textContent, "repeat interval", "duration still has local guidance while disconnected");
    setValue("dot_length", "1"); clock.tick(1000);
    equal(field("configSaveStatus").textContent, "Save paused", "duration correction must not claim a disconnected save is running");
    setInvalidIdentitySaveStatus("Identity change not saved");
    equal(field("configSaveStatus").textContent, "Save paused", "identity validation must preserve request failure details");

    setValue("qrss_message", "EE");
    clock.tick(8000);
    equal(patches.length, 1, "edits while paused must remain local");
    equal(field("configSaveStatus").textContent, "Save paused", "paused edit must not replace failure feedback");

    patchMode = "success";
    ok(resumeConfigAutosaveAfterControllerRecovery(), "controller recovery must resume a paused save");
    equal(field("configSaveStatus").textContent, "Connection restored", "recovery must be announced once");
    ok(!resumeConfigAutosaveAfterControllerRecovery(), "duplicate recovery signals must not queue another save");
    clock.tick(800);
    equal(patches.length, 2, "recovery must retry exactly once");
    equal(JSON.parse(patches[1].options.data).CW.Message, "EE", "recovery must save the newest draft");
    equal(field("configSaveStatus").textContent, "Saved", "successful recovery must settle as Saved");
    equal(hasUnsavedLocalConfigChanges(), false, "successful recovery must clear unsaved state");

    // 16: a successful config reload may prove that an uncertain PATCH was
    // already applied. Recovery must still clear the pause latch so the next
    // ordinary edit can save.
    reset();
    configAutosaveNetworkPaused = true;
    configAutosaveDirty = false;
    ok(!resumeConfigAutosaveAfterControllerRecovery(), "already-applied recovery needs no duplicate PATCH");
    ok(!configAutosaveNetworkPaused, "already-applied recovery must clear the pause latch");
    setValue("qrss_message", "T");
    clock.tick(800);
    equal(patches.length, 1, "the next edit after already-applied recovery must save normally");

    // Preserved inactive spacing is repaired locally without switching modes.
    for (const [mode, group, fieldId] of [["QRSS", "dfcw", "dfcw_inter_word_gap"], ["DFCW", "conventional", "cw_inter_word_gap"]]) {
        reset(mode);
        syncConfigModeSections();
        cwRepairRevealed.conventional = cwRepairRevealed.dfcw = false;
        field(fieldId).value = "0";
        syncCwTimingControls();
        const action = field(`cw-repair-${group}`);
        ok(!action.hidden, "inactive invalid spacing must expose a local repair action");
        ok(field(action.getAttribute("aria-controls")).hidden, "inactive spacing starts collapsed");
        action.click();
        await new Promise(requestAnimationFrame);
        equal(action.getAttribute("aria-expanded"), "true", "repair disclosure must expand");
        ok(!field(fieldId).disabled, "repair field must be editable");
        equal(document.activeElement.id, fieldId, "repair must focus the invalid field");
        equal(selectedConfigMode(), mode, "repair must not change mode");
        field(fieldId).value = "3";
        syncCwTimingControls();
        ok(!action.textContent.includes("invalid"), "repaired spacing must not still be labeled invalid");
        document.querySelector(`.cw-repair-close[data-group="${group}"]`).click();
        ok(field(action.getAttribute("aria-controls")).hidden, "repaired inactive group must close");
        equal(document.activeElement.name, "cw_spacing", "close returns focus to spacing controls");
        equal(field(fieldId).value, "3", "repair retains the entered value");
        ok(field("configSaveStatusDetail").hidden, "repair must not open the top box");
    }

    // WSPR frequency validation keeps its existing save gate and field state.
    reset();
    validatePage = validateFrequencies;
    setValue("frequencies", "not-a-frequency"); clock.tick(800);
    equal(patches.length, 0, "invalid frequency must not PATCH");
    ok(field("frequencies").classList.contains("is-invalid"), "invalid frequency stays marked");
    ok(field("configSaveStatusDetail").hidden, "invalid frequency must not open the top box");
    setValue("frequencies", "14097100"); clock.tick(800);
    equal(patches.length, 1, "corrected frequency must save");
    field("wspr_mode").checked = true;
    setValue("frequencies", ""); clock.tick(800);
    equal(patches.length, 2, "clearing Basic frequencies must autosave");
    equal(JSON.parse(patches[1].options.data).WSPR.Frequency, "0", "blank Basic list skips every slot");
    equal(field("frequencies").value, "", "autosave preserves the blank input while editing");
    validatePage = focusedValidatePage;

    reset();
    const platform = window.WSPRRYPI_PLATFORM;
    window.WSPRRYPI_PLATFORM = {...platform, rp1GpioOperatorVisible:true};
    populateRp1GpioDrive(99);
    validatePage = validateRp1GpioDrive;
    scheduleAutosave(); clock.tick(800);
    equal(patches.length, 0, "unsupported drive value must not PATCH");
    ok(field("rp1_gpio_drive_ma").classList.contains("is-invalid"), "drive value stays marked");
    ok(!field("rp1-gpio-drive-error").hidden, "drive error remains beside its control");
    ok(field("configSaveStatusDetail").hidden, "hardware validation must not open the top box");
    populateRp1GpioDrive(2); scheduleAutosave(); clock.tick(800);
    equal(patches.length, 1, "corrected drive value must save");
    window.WSPRRYPI_PLATFORM = platform;
    validatePage = focusedValidatePage;

    // Paired-plan refusal must offer the original multiline diagnostics without losing the draft.
    reset(); syncConfigAutosaveBaseline(); patchMode = "pending";
    setValue("qrss_message", "T"); clock.tick(800);
    pendingPatch.reject({status: 400, responseJSON: {plan_status: "PairedTransmissionUnavailable", message: "first reason\nsecond reason"}}, "error");
    includes(field("configSaveStatus").textContent, "Paired planning requires", "paired refusal stays concise");
    const more = field("configSaveStatusDetail").querySelector("button");
    equal(more.textContent, "More", "paired refusal exposes details");
    const selectedTab = document.querySelector('#configTabs .active').id;
    more.click();
    equal(document.querySelector('#configTabs .active').id, selectedTab, "More must not navigate to an unrelated invalid field");
    equal(dialogs.at(-1).preserveLineBreaks, true, "paired refusal requests multiline rendering");
    includes(dialogs.at(-1).message, "first reason\nsecond reason", "original backend diagnostic survives");
    equal(field("qrss_message").value, "T", "paired refusal preserves the draft");

    // Real full-page validation must not change externally disabled timing controls
    // or rewrite an unchanged timing live region on every unrelated edit.
    reset(); syncConfigModeSections();
    cwSpeedSelectionOverride = "Advanced"; syncCwTimingControls();
    field("dot_length").disabled = true;
    const changes = new MutationObserver(() => {});
    changes.observe(field("cw-mode-timing-explanation"), {childList:true});
    productionValidatePage();
    equal(field("dot_length").disabled, true, "validation must preserve externally disabled timing controls");
    equal(changes.takeRecords().length, 0, "unrelated validation must not rewrite timing live announcements");
    changes.disconnect();

    // A restored draft or load error keeps its explanation while local values
    // remain invalid; correcting and actually saving can replace it normally.
    for (const [state, label] of [["error", "Local draft restored"], ["load-error", "Load failed"]]) {
        reset();
        setConfigSaveStatus(state, label, "Review the retained local draft.");
        setValue("qrss_message", ""); clock.tick(1000);
        equal(field("configSaveStatus").textContent, label, "local invalidity must retain the recovery status");
        equal(field("configSaveStatusDetail").textContent, "Review the retained local draft.", "local invalidity must retain recovery details");
        equal(patches.length, 0, "invalid retained draft must not save");
    }

    return {
        scenarios: 24,
        assertions: "passed",
        finalPatchCount: patches.length,
        finalDialogCount: dialogs.length,
    };
}

async function main() {
    let page;
    const phpPort = await freePort();
    const profileDir = createBrowserProfile();
    let chromium;

    let client, php, failure;
    try {
        php = spawnFixtureChild("php", ["-S", `127.0.0.1:${phpPort}`, "-t", "data", "tests/browser_fixture_router.php"], {
            cwd: UI_ROOT,
        });
        await waitForSpawn(php);
        await waitForPhp(php, `http://127.0.0.1:${phpPort}/index.php?page=config`, "local PHP fixture");
        const chromiumExecutable = process.env.CHROME_BIN || (
            process.platform === "darwin"
                ? "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
                : "chromium"
        );
        ({browser: chromium, client, page} = await launchBrowser({executable: chromiumExecutable, args: [
            "--headless",
            "--no-sandbox",
            "--disable-gpu",
            ], profile: profileDir}));
        await client.send("Page.navigate", {
            url: `http://127.0.0.1:${phpPort}/index.php?page=config`,
        });
        await waitFor(async () => {
            const result = await client.send("Runtime.evaluate", {
                expression: "({ ready: typeof scheduleAutosave === 'function' && document.readyState === 'complete' && window.PicoFirmwareSafety?.locked === false, state: document.readyState, title: document.title, url: location.href, scheduleType: typeof scheduleAutosave, scripts: [...document.scripts].map((script) => script.src) })",
                returnByValue: true,
            });
            return result.result.value.ready;
        }, "Setup production scripts and idle host firmware status");

        const result = await client.send("Runtime.evaluate", {
            expression: `(${browserTest.toString()})()`,
            awaitPromise: true,
            returnByValue: true,
        });
        if (result.exceptionDetails) {
            const detail = result.exceptionDetails.exception &&
                result.exceptionDetails.exception.description;
            throw new Error(detail || result.exceptionDetails.text || "Browser test failed");
        }
        assert.deepEqual(result.result.value, {
            scenarios: 24,
            assertions: "passed",
            finalPatchCount: 0,
            finalDialogCount: 0,
        });

        for (const viewport of [
            { name: "desktop", width: 1280, height: 900 },
            { name: "mobile", width: 375, height: 812 },
            { name: "narrow-mobile", width: 320, height: 700 },
        ]) {
            await client.send("Emulation.setDeviceMetricsOverride", {
                width: viewport.width,
                height: viewport.height,
                deviceScaleFactor: 1,
                mobile: viewport.name === "mobile",
            });
            const layout = await client.send("Runtime.evaluate", {
                expression: `(() => {
                    const states = [
                        ["saved", "Saved", "", {}],
                        ["saving", "Saving...", "", {}],
                        ["error", "Save paused", "The controller could not be reached for this save. Changes stay local until retry.", {}],
                        ["warning", "Identity change not saved", "", {}],
                    ];
                    return states.map(([state, message, detail, options]) => {
                        setConfigSaveStatus(state, message, detail, options);
                        const detailNode = document.getElementById("configSaveStatusDetail");
                        const hintNode = document.getElementById("configSaveStatusHint");
                        const tabs = document.getElementById("configTabs");
                        const detailRange = document.createRange();
                        detailRange.selectNodeContents(detailNode);
                        return {
                            state,
                            tabsTop: tabs.getBoundingClientRect().top,
                            tabsBottom: tabs.getBoundingClientRect().bottom,
                            detailTop: detailNode.getBoundingClientRect().top,
                            detailHeight: detailNode.getBoundingClientRect().height,
                            detailWidth: detailNode.getBoundingClientRect().width,
                            detailScrollHeight: detailNode.scrollHeight,
                            detailTextHeight: detailRange.getBoundingClientRect().height,
                            detailLineHeight: Number.parseFloat(getComputedStyle(detailNode).lineHeight),
                            headerActionsTop: document.querySelector(".config-header-actions").getBoundingClientRect().top,
                            hintHidden: hintNode.hidden,
                            headerBottom: document.querySelector(".config-header-title-row").getBoundingClientRect().bottom,
                            detailInTabContent: detailNode.parentElement.id === "configTabsContent",
                            hasReviewAction: !!detailNode.querySelector("button"),
                            detailHidden: detailNode.hidden,
                            horizontalOverflow: document.documentElement.scrollWidth > innerWidth,
                        };
                    });
                })()`,
                returnByValue: true,
            });
            const metrics = layout.result.value;
            const tabsTop = metrics.map(({ tabsTop: value }) => value);
            assert.ok(
                Math.max(...tabsTop) - Math.min(...tabsTop) <= 0.5,
                `${viewport.name} Setup tabs must not move across save states: ${JSON.stringify(metrics)}`
            );
            metrics.forEach((metric) => {
                const hasDetail = metric.state === "error";
                assert.equal(metric.detailInTabContent, true, `${viewport.name} detail belongs above the active pane`);
                assert.equal(metric.detailHidden, !hasDetail, `${viewport.name} only detailed feedback takes space`);
                assert.equal(metric.horizontalOverflow, false, `${viewport.name} Setup must fit the viewport`);
                if (hasDetail) {
                    assert.ok(metric.detailTop >= metric.tabsBottom,
                        `${viewport.name} detailed feedback must appear below stable tabs: ${JSON.stringify(metric)}`);
                    assert.ok(metric.detailHeight + 0.5 >= metric.detailScrollHeight,
                        `${viewport.name} detail must contain ${metric.state} feedback: ${JSON.stringify(metric)}`);
                    assert.ok(metric.detailWidth > 0, `${viewport.name} detail must be visible`);
                } else {
                    assert.equal(metric.detailHeight, 0, `${viewport.name} empty detail must use no height`);
                }
            });
            assert.equal(metrics.find(({ state }) => state === "warning").hasReviewAction, false,
                `${viewport.name} identity must not have a redundant review action`);
            if (viewport.name === "desktop") {
                assert.ok(metrics[0].hintHidden, "Routine autosave hint stays hidden");
                assert.ok(metrics[0].headerActionsTop < metrics[0].headerBottom,
                    `desktop controls should share the header row: ${JSON.stringify(metrics[0])}`);
                const pausedMetric = metrics.find(({ state }) => state === "error");
                assert.ok(
                    pausedMetric.detailTextHeight <= pausedMetric.detailLineHeight + 0.5,
                    `desktop paused-save detail must use the available width: ${JSON.stringify(pausedMetric)}`
                );
            }
            if (process.env.WSPRRYPI_UI_CAPTURE_DIR) {
                fs.mkdirSync(process.env.WSPRRYPI_UI_CAPTURE_DIR, { recursive: true });
                for (const theme of ["light", "dark"]) {
                    await client.send("Runtime.evaluate", {
                        expression: `document.documentElement.setAttribute("data-bs-theme", ${JSON.stringify(theme)}); setConfigSaveStatus("error", "Save paused", "The controller could not be reached for this save. Changes stay local until retry."); window.scrollTo(0, 0);`,
                    });
                    const screenshot = await client.send("Page.captureScreenshot", {
                        format: "png",
                        captureBeyondViewport: false,
                    });
                    fs.writeFileSync(
                        path.join(process.env.WSPRRYPI_UI_CAPTURE_DIR, `${viewport.name}-${theme}-save-error.png`),
                        Buffer.from(screenshot.data, "base64")
                    );
                }
                await client.send("Runtime.evaluate", {
                    expression: `document.documentElement.setAttribute("data-bs-theme", "light"); setConfigSaveStatus("", "", "");`,
                });
            }
        }
        if (process.env.WSPRRYPI_UI_CAPTURE_DIR) {
            fs.mkdirSync(process.env.WSPRRYPI_UI_CAPTURE_DIR, { recursive: true });
            for (const viewport of [{name:"desktop",width:1280,height:900},{name:"mobile",width:375,height:812}]) {
                await client.send("Emulation.setDeviceMetricsOverride", {width:viewport.width,height:viewport.height,deviceScaleFactor:1,mobile:viewport.name==="mobile"});
                const prepared = await client.send("Runtime.evaluate", {expression:`(() => {
                    window.DeviceCatalogUi = {...window.DeviceCatalogUi,selected:()=>true,maximumJobDurationSeconds:3600,maximumJobEvents:512};
                    document.getElementById("qrss_mode").checked=true;
                    document.getElementById("mode_qrss").checked=true;
                    document.getElementById("mode_fskcw").checked=false;
                    document.getElementById("mode_dfcw").checked=false;
                    document.getElementById("dot_length").value="3";
                    document.getElementById("tx_repeat_every").value="60";
                    document.getElementById("qrss_message").value="?".repeat(32);
                    clickQRSSModeToggle();updateCwMessageLengthEstimate();validateCwMessage();
                    setConfigSaveStatus("", "", "");window.scrollTo(0,0);
                    return {overflow:document.documentElement.scrollWidth>innerWidth,valid:document.getElementById("qrss_message").checkValidity(),estimate:document.getElementById("cw_message_length_estimate").textContent};
                })()`,returnByValue:true});
                if (prepared.exceptionDetails) throw new Error(prepared.exceptionDetails.exception?.description || prepared.exceptionDetails.text);
                assert.equal(prepared.result.value.overflow,false);
                assert.equal(prepared.result.value.valid,true);
                assert.match(prepared.result.value.estimate,/32 \/ 32 characters/);
                const layout = await client.send("Page.getLayoutMetrics");
                const size = layout.cssContentSize || layout.contentSize;
                const full = await client.send("Page.captureScreenshot",{format:"png",captureBeyondViewport:true,clip:{x:0,y:0,width:size.width,height:size.height,scale:1}});
                fs.writeFileSync(path.join(process.env.WSPRRYPI_UI_CAPTURE_DIR,viewport.name+"-pi-message-32.png"),Buffer.from(full.data,"base64"));
                const bounds = await client.send("Runtime.evaluate",{expression:`(() => { const b=document.getElementById("qrss_message_set").getBoundingClientRect();return {x:Math.max(0,b.x),y:Math.max(0,b.y+scrollY),width:b.width,height:b.height,scale:1};})()`,returnByValue:true});
                const detail = await client.send("Page.captureScreenshot",{format:"png",captureBeyondViewport:true,clip:bounds.result.value});
                fs.writeFileSync(path.join(process.env.WSPRRYPI_UI_CAPTURE_DIR,viewport.name+"-pi-message-detail.png"),Buffer.from(detail.data,"base64"));
            }
        }
        // Review the changed presentation in both themes at desktop and phone sizes.
        if (process.env.WSPRRYPI_UI_CAPTURE_DIR) {
            for (const width of [1280, 375]) for (const theme of ["light", "dark"]) {
                await client.send("Emulation.setDeviceMetricsOverride", {width, height:900, deviceScaleFactor:1, mobile:width<768});
                for (const state of ["identity", "duration", "spacing"]) {
                    const prepared = await client.evaluate(`(() => {
                        document.documentElement.setAttribute('data-bs-theme', ${JSON.stringify(theme)});
                        configAutosaveSuspended = true;
                        window.DeviceCatalogUi = {...window.DeviceCatalogUi, selected:()=>false};
                        applyConfigModeSelection(${JSON.stringify(state === "identity" ? "WSPR" : "QRSS")});
                        const field = id => document.getElementById(id);
                        field('dot_length').value = ${state === "duration" ? "61" : "1"};
                        field('tx_repeat_every').value = '1'; field('qrss_message').value = 'E';
                        field('dfcw_inter_word_gap').value = ${JSON.stringify(state === "spacing" ? "0" : "3")};
                        cwRepairRevealed.dfcw = false;
                        syncCwTimingControls(); updateCwMessageLengthEstimate(); validateCwMessage();
                        if (${JSON.stringify(state)} === 'identity') {
                            field('callsign').value = ''; field('gridsquare').value = 'E';
                            for (const id of ['callsign', 'gridsquare']) {
                                setIdentityValidity(field(id)); setFieldValidationState(field(id), field(id).checkValidity());
                            }
                            setInvalidIdentitySaveStatus('Identity change not saved');
                        } else if (${JSON.stringify(state)} === 'spacing') setConfigSaveStatus('invalid','Invalid - not saved');
                        const target = ${JSON.stringify(state === "identity" ? "main-content" : state === "duration" ? "qrss_message_set" : "qrss_control")};
                        field(target).scrollIntoView();
                        return {hidden:field('configSaveStatusDetail').hidden, overflow:document.documentElement.scrollWidth>innerWidth};
                    })()`);
                    assert.equal(prepared.hidden, true, `${state}: routine box stays hidden`);
                    assert.equal(prepared.overflow, false, `${state}: viewport fits`);
                    await client.settleRendering();
                    const clip = await client.evaluate(`(() => {
                        const state = ${JSON.stringify(state)};
                        const node = document.getElementById(state === 'duration' ? 'qrss_message_set' : state === 'spacing' ? 'cw-repair-dfcw' : 'main-content');
                        const b = node.getBoundingClientRect();
                        return state === 'identity' ? {x:0,y:0,width:innerWidth,height:900,scale:1}
                            : state === 'duration' ? {x:b.x,y:b.y+scrollY,width:b.width,height:b.height,scale:1}
                            : {x:0,y:Math.max(0,b.y+scrollY-100),width:innerWidth,height:600,scale:1};
                    })()`);
                    const shot = await client.send("Page.captureScreenshot", {format:"png", captureBeyondViewport:true, clip});
                    fs.writeFileSync(path.join(process.env.WSPRRYPI_UI_CAPTURE_DIR, `${width}-${theme}-${state}.png`), Buffer.from(shot.data,"base64"));
                }
            }
        }
        console.log("cw_duration_latch_integration_test passed");
    } catch (error) { failure = error; }
    finally {
        await finishFixture({failure: failure, client, browser: chromium, php, profile: profileDir});
    }
}

main().catch((error) => {
    console.error(error);
    process.exitCode = 1;
});
