"use strict";

const { reloadDocument, waitForPhp, createBrowserProfile, freePort, waitFor: sharedWaitFor, launchBrowser, finishFixture, spawnFixtureChild, waitForSpawn } = require("./browser_harness.js");
const waitFor = (check, description, timeoutMs = 12000) => sharedWaitFor(check, description, timeoutMs);

const assert = require("node:assert/strict");
const fs = require("node:fs");
const http = require("node:http");
const path = require("node:path");
const { spawnSync } = require("node:child_process");

const UI_ROOT = path.resolve(__dirname, "..");


async function removeProfileDirectory(profileDir, options = {}) {
    const remove = options.remove || fs.rmSync;
    const wait = options.wait || ((milliseconds) =>
        new Promise((resolve) => setTimeout(resolve, milliseconds)));
    const attempts = options.attempts || 10;
    let lastError;
    for (let attempt = 1; attempt <= attempts; attempt++) {
        try {
            remove(profileDir, { recursive: true, force: true });
            return;
        } catch (error) {
            lastError = error;
            if (attempt < attempts) await wait(100);
        }
    }
    throw lastError;
}

function preferredHarnessError(primaryError, cleanupError) {
    return primaryError || cleanupError;
}

function chromiumBinary() {
    if (process.env.CHROMIUM_BIN) return process.env.CHROMIUM_BIN;
    for (const candidate of ["chromium", "chromium-browser", "google-chrome"]) {
        const found = spawnSync("sh", ["-c", `command -v ${candidate}`], { encoding: "utf8" });
        if (found.status === 0 && found.stdout.trim()) return found.stdout.trim();
    }
    const macChrome = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
    if (fs.existsSync(macChrome)) return macChrome;
    throw new Error("Chromium-compatible browser not found");
}


async function networkSafetyBehavior() {
    const ok = (v, label) => { if (!v) throw Error(label); };
    const field = id => document.getElementById(id);
    const tone = field("test_tone"), toneModal = field("testToneModal");
    tone.disabled = false;
    const shown = new Promise(resolve => toneModal.addEventListener("shown.bs.modal", resolve, {once: true}));
    tone.click(); await shown;
    const hidden = new Promise(resolve => toneModal.addEventListener("hidden.bs.modal", resolve, {once: true}));
    bootstrap.Modal.getOrCreateInstance(toneModal).hide(); await hidden;
    ok(new URL(NETWORK_SAFETY_ENDPOINT.proxyUrl, location.href).origin === location.origin && NETWORK_SAFETY_ENDPOINT.directUrl === NETWORK_SAFETY_ENDPOINT.proxyUrl, "network safety has no direct-port fallback");
    const original = window.fetch; const calls = []; let release; let observed;
    const entered = new Promise(resolve => { observed = resolve; });
    const held = new Promise(resolve => { release = resolve; });
    let fail = true;
    const state = {configured_known: true, active_known: true, configured: "enforced", active: "enforced", status: "NETWORK SAFETY ACTIVE"};
    window.fetch = async (url, options = {}) => {
        if (url !== NETWORK_SAFETY_ENDPOINT.proxyUrl) return original(url, options);
        calls.push({url, method: options.method, body: options.body});
        if (options.method === "GET") return {ok: true, json: async () => state};
        ok(options.method === "POST" && options.cache === "no-store", "closed same-origin apply transport");
        if (fail) { observed(); await held; return {ok: false, json: async () => ({message: "fixture apply refusal"})}; }
        return {ok: true, json: async () => ({...state, applied: true, configured: "insecure-disabled", active: "insecure-disabled", status: "NETWORK SAFETY OFF"})};
    };
    const settled = async check => {
        const deadline = performance.now() + 5000;
        while (!check()) {
            if (performance.now() >= deadline) throw Error("network safety render deadline");
            await new Promise(resolve => requestAnimationFrame(resolve));
        }
    };
    try {
        field("networkSafetyDisabled").checked = true;
        field("networkSafetyDisabled").dispatchEvent(new Event("change", {bubbles: true}));
        for (const value of ["", "disable local-lan safety", "DISABLE LOCAL-LAN SAFETY "]) {
            field("networkSafetyDisablePhrase").value = value;
            field("networkSafetyDisablePhrase").dispatchEvent(new Event("input", {bubbles: true}));
            ok(field("applyNetworkSafetyButton").disabled, "exact phrase required");
            field("applyNetworkSafetyButton").dispatchEvent(new Event("click"));
            ok(calls.length === 0, "wrong phrase cannot reach mutation even with synthetic click");
        }
        field("networkSafetyDisablePhrase").value = "DISABLE LOCAL-LAN SAFETY";
        field("networkSafetyDisablePhrase").dispatchEvent(new Event("input", {bubbles: true}));
        ok(!field("applyNetworkSafetyButton").disabled && field("networkSafetyPhraseStatus").textContent.includes("Ready to apply"), "phrase announces enabled action");
        field("applyNetworkSafetyButton").click(); await entered;
        for (const id of ["networkSafetyEnforced", "networkSafetyDisabled", "networkSafetyDisablePhrase", "cancelNetworkSafetyButton"])
            ok(field(id).disabled, "pending apply locks " + id);
        ok(calls.length === 1 && calls[0].body === JSON.stringify({mode: "insecure-disabled"}), "one exact mode-only mutation");
        field("applyNetworkSafetyButton").click(); ok(calls.length === 1, "pending apply cannot duplicate");
        release(); await settled(() => !field("networkSafetyDisablePhrase").disabled);
        ok(field("networkSafetyResult").dataset.state === "danger", "apply failure is truthful");
        ok(field("networkSafetyDisabled").checked && field("networkSafetyDisablePhrase").value === "DISABLE LOCAL-LAN SAFETY", "failure retains the operator draft");
        ok(field("networkSafetyConfigured").textContent === "Enforced" && field("networkSafetyActive").textContent === "Enforced", "failed draft does not become configured or active");
        fail = false; field("applyNetworkSafetyButton").click();
        await settled(() => field("networkSafetyResult").dataset.state === "success");
        ok(field("networkSafetyBanner").dataset.state === "off" && field("networkSafetyBanner").textContent === "NETWORK SAFETY OFF", "active override has exact conspicuous warning");
        ok(!field("networkSafetyDisabled").checked && field("networkSafetyDisablePhrase").value === "", "successful apply clears confirmation draft");
        field("networkSafetyDisabled").checked = true; field("networkSafetyDisabled").dispatchEvent(new Event("change", {bubbles: true}));
        field("networkSafetyDisablePhrase").value = "discard"; field("cancelNetworkSafetyButton").click();
        ok(!field("networkSafetyDisabled").checked && field("networkSafetyDisablePhrase").value === "", "explicit cancel clears draft without mutation");
        ok(calls.filter(call => call.method === "POST").length === 2, "only deliberate valid applies mutate");
        ok(field("networkSafetyPhraseStatus").getAttribute("aria-live") === "polite", "phrase feedback remains accessible");
    } finally { window.fetch = original; }
    return "Rendered network safety phrase, single-flight, failure preservation and active-state distinction passed";
}

async function browserTest(direct = false) {
    const fail = (message) => { throw new Error(message); };
    const ok = (condition, message) => { if (!condition) fail(message); };
    const equal = (actual, expected, message) => {
        if (actual !== expected) fail(`${message}: expected ${JSON.stringify(expected)}, got ${JSON.stringify(actual)}`);
    };
    const field = (id) => document.getElementById(id);
    const wait = async (check, message, timeout = 5000) => {
        const deadline = Date.now() + timeout;
        while (Date.now() < deadline) {
            if (check()) return;
            await new Promise((resolve) => setTimeout(resolve, 25));
        }
        fail(`Timed out: ${message}`);
    };
    const response = (body, status = 200) => ({
        ok: status >= 200 && status < 300,
        status,
        json: async () => body,
        blob: async () => new Blob(["readable candidate"]),
        headers: { get: () => 'attachment; filename="wsprrypi-support-test.tar.gz"' },
    });

    const jobId = "a".repeat(32);
    const jobPath = "/api/support-bundles/" + jobId;
    const calls = [];
    let deleteResponse = response({});
    let finalizeCase = "A7K3-M9QF-X2DP";
    let intakeResponse = response({
        status: "active",
        generation: 32,
        expires_at: "2099-10-01T00:00:00Z",
        minimum_upload_version: "1.3.0",
        signing_key_id: "wsprrypi-intake-2026-01",
        bundle_key_id: "wsprrypi-bundle-2026-01",
        client_protocol: 2, direct_issue_upload: true,
        user_message: "Private intake is operating normally."
    });
    const directConfig = { ...await intakeResponse.json(), expires_at: "2099-01-01T00:00:00Z", direct_issue_upload: true };
    const cipher = new Blob(["fixture"]);
    const sidecar = new Blob(["receipt"]);
    if (direct) ok(!window.isSecureContext && !window.crypto.subtle, "ordinary LAN HTTP");
    if (direct) intakeResponse = response(directConfig);
    let readableDownload = response({});
    let mismatched = direct === "quick-mismatch";
    window.fetchWithEndpointFallback = async (endpoint, options = {}) => {
        const method = options.method || "GET";
        const route = `${method} ${endpoint.proxyUrl}`;
        const allowed = new Set(["POST /api/support-bundles", "GET " + jobPath, "DELETE " + jobPath,
            "GET " + jobPath + "/download", "POST " + jobPath + "/finalize", "POST " + jobPath + "/encrypt",
            "GET " + jobPath + "/encrypted", "GET " + jobPath + "/receipt", "GET /api/support-intake"]);
        ok(allowed.has(route), "strict support route: " + route);
        calls.push({ name: endpoint.name, method, url: endpoint.proxyUrl, body: options.body });
        if (endpoint.name === "support intake") {
            ok(options.signal && options.redirect === "error", "automatic checks are bounded and refuse redirects");
            return intakeResponse;
        }
        if (endpoint.name === "support bundles" && options.method === "POST" &&
            endpoint.proxyUrl.endsWith("/api/support-bundles")) {
            const payload = JSON.parse(options.body);
            equal(Object.keys(payload).sort().join(","), "probe_i2c,support_context", "closed create request");
            equal(typeof payload.probe_i2c, "boolean", "probe policy is an explicit boolean");
            return response({ id: jobId, case_id: "A7K3-M9QF-X2DP" });
        }
        if (endpoint.name === "support bundles" && options.method === "DELETE") return deleteResponse;
        if (endpoint.name === "support bundles" && endpoint.proxyUrl.endsWith("/download")) return readableDownload;
        if (endpoint.name === "support bundles" && options.method === "POST" && endpoint.proxyUrl === jobPath + "/finalize") {
            return response({ id: jobId, case_id: finalizeCase, workflow_state: "finalized" });
        }
        if (endpoint.name === "support bundles" && endpoint.proxyUrl.endsWith("/encrypt")) {
            if (direct === "quick-encryption-failure") return response({}, 503);
            return response({ workflow_state: "encrypted" });
        }
        if (endpoint.name === "support bundles" && endpoint.proxyUrl.endsWith("/encrypted")) {
            return { ...response({}), blob: async () => cipher };
        }
        if (endpoint.name === "support bundles" && endpoint.proxyUrl.endsWith("/receipt")) {
            return { ...response({}), blob: async () => sidecar };
        }
        if (endpoint.name === "support bundles" && (options.method || "GET") === "GET" && endpoint.proxyUrl === jobPath) {
            const case_id = mismatched ? "B7K3-M9QF-X2DP" : "A7K3-M9QF-X2DP";
            mismatched = false;
            return response({ id: jobId, state: "succeeded", download_available: true, case_id });
        }
        throw Error(`Unexpected support fixture request: ${options.method || "GET"} ${endpoint.proxyUrl}`);
    };
    URL.createObjectURL = () => "blob:test";
    URL.revokeObjectURL = () => {};
    const fixtureFetch = window.fetch.bind(window);
    const downloadNames = [];
    HTMLAnchorElement.prototype.click = function () { downloadNames.push(this.download); };
    let copiedText = "";
    Object.defineProperty(navigator, "clipboard", {
        configurable: true,
        value: { writeText: async (value) => { copiedText = value; } }
    });

    equal(calls.length, 0, "page load must not resolve intake");
    ok(field("supportIntakePanel").classList.contains("d-none"), "intake action starts hidden");
    ok(!field("supportBundleProbeI2c").checked, "active I2C probing is opt-in in the actual template");
    field("createSupportBundleButton").click();
    if (String(direct).startsWith("quick-")) {
        const quick = field("supportOneClick");
        const pin = field("supportOneClickPin");
        const start = field("confirmCreateSupportBundleButton");
        ok(!quick.checked && pin.disabled, "one-click starts off");
        quick.checked = true;
        quick.dispatchEvent(new Event("change"));
        ok(!quick.checked, "restored checkbox cannot authorize submission");
        quick.click();
        field("supportBundleNoGithub").click();
        ok(!quick.checked, "method change revokes one-click");
        quick.click();
        pin.value = "123";
        start.click();
        equal(calls.length, 0, "invalid PIN cannot start collection");
        field("cancelCreateSupportBundleButton").click();
        ok(!quick.checked && !pin.value, "cancel clears consent and PIN");
        field("createSupportBundleButton").click();
        const invited = direct === "quick-pin" || direct === "quick-new";
        if (invited) {
            if (direct === "quick-new") field("supportBundleNewIssue").click();
            field("supportBundleProblemDescription").value = "Local test";
            field("supportBundleContact").value = "test@example.invalid";
        } else {
            field("supportBundleExistingIssue").click();
            field("supportBundleIssueNumber").value = "414";
        }
        quick.click();
        if (invited) pin.value = "012345";
        equal(start.textContent, "Create and send", "explicit submit label");
        equal(calls.length, 0, "opting in alone never sends");
        if (direct === "quick-unavailable") intakeResponse = response({ status: "unavailable" }, 503);
        const sent = [];
        window.fetch = async (url, options) => {
            if (url === jobPath + "/submit") {
                sent.push(JSON.parse(options.body));
                return Response.json({transfer:"sending"}, {status:202});
            }
            if (url === jobPath) return Response.json({id:jobId, case_id:"A7K3-M9QF-X2DP", transfer:"delivered"});
            return fixtureFetch(url, options);
        };
        start.click();
        start.click();
        if (direct === "quick-hide") {
            window.dispatchEvent(new PageTransitionEvent("pagehide"));
            window.dispatchEvent(new PageTransitionEvent("pageshow"));
            await wait(() => !field("supportBundleReviewed").disabled, "manual review after navigation");
            equal(calls.length, 2, "restoration must not auto-approve");
        } else if (direct === "quick-mismatch") {
            await wait(() => !field("supportBundleReviewed").disabled, "manual review after mismatched status");
            equal(calls.length, 3, "a later valid poll cannot restore automatic consent");
            equal(sent.length, 0, "no submission after mismatched case");
            ok(field("supportBundleAlert").textContent.includes("case ID did not match"), "mismatch is explained");
        } else if (direct === "quick-encryption-failure") {
            await wait(() => field("supportBundleStatus").dataset.state === "stopped", "failed encryption");
            equal(sent.length, 0, "no submission after failed encryption");
            ok(!field("supportBundleReviewConsent").getClientRects().length, "no stale approval after finalization");
            ok(field("supportBundleStatus").textContent.includes("Encryption"), "failure names the stopped step");
            const rect = field("supportBundleStatus").getBoundingClientRect();
            ok(rect.top > 0 && rect.bottom < innerHeight, "recovery message is visible");
            ok(!field("supportEncryptionConsent").checked, "manual retry requires fresh consent");
        } else if (direct === "quick-unavailable") {
            await wait(() => field("supportBundleStatus").dataset.state === "stopped", "stopped automatic send");
            intakeResponse = response(directConfig);
            field("checkSupportIntakeButton").click();
            await wait(() => !field("supportEncryptionConsent").disabled, "manual recovery");
            ok(field("encryptSupportBundleButton").disabled, "rechecking never resumes automatic send");
        } else {
            await wait(() => field("supportDirectStatus").textContent.includes("Both hashes matched"), "automatic delivery");
            equal(sent.length, 1, "exactly one submission");
            if (direct === "quick-new") {
                ok(!field("supportGithubNewIssueActions").classList.contains("d-none"), "new issue offered");
                ok(!field("createSupportGithubIssueButton").href.includes("example.invalid"), "contact stays private");
            }
            ok(!field("supportBundleReviewConsent").getClientRects().length &&
                !field("supportEncryptionConsent").getClientRects().length, "completed submission hides manual approvals");
            ok(field("downloadSupportReceiptButton").getClientRects().length, "optional receipt remains available");
            equal(sent[0].consent, true, "explicit consent");
            equal(sent[0].generation, 32, "checked generation");
            equal(sent[0].invitation_pin, invited ? "012345" : undefined, "PIN only in submit");
            equal(calls.map(c => c.url).join(","), ["/api/support-bundles", jobPath, jobPath + "/finalize",
                "/api/support-intake", jobPath + "/encrypt"].join(","), "one-click steps");
        }
        if (direct === "quick-hide" || direct === "quick-unavailable") equal(sent.length, 0, "no automatic retry");
        ok(!quick.checked && !pin.value && !JSON.stringify(calls).includes("012345"), "no retained or collected PIN");
        equal(downloadNames.length, 0, "no automatic downloads");
        return {direct:true};
    }
    field("supportBundleIssueNumber").value = "414";
    field("confirmCreateSupportBundleButton").click();
    await wait(() => calls.some((call) => call.name === "support bundles" && call.method === "POST"), "create call");
    equal(JSON.parse(calls.find(call => call.url === "/api/support-bundles" && call.method === "POST").body).probe_i2c, false, "unchecked active probe is not requested");
    equal(calls.filter((call) => call.name === "support intake").length, 0,
        "collection must not resolve intake");
    await wait(() => field("downloadSupportBundleButton").dataset.available === "true", "candidate ready", 6000);
    let releaseBlob, observedBlob;
    const blobRequested = new Promise(resolve => { observedBlob = resolve; });
    const heldBlob = new Promise(resolve => { releaseBlob = resolve; });
    readableDownload = {...response({}), blob: () => { observedBlob(); return heldBlob; }};
    field("downloadSupportBundleButton").click();
    await blobRequested;
    const downloadCalls = calls.filter(call => call.url.endsWith("/download")).length;
    field("downloadSupportBundleButton").click();
    equal(calls.filter(call => call.url.endsWith("/download")).length, downloadCalls, "pending download is single-flight");
    ok(!field("supportBundleReviewConsent").classList.contains("d-none"), "approval does not depend on a download");
    field("finalizeSupportBundleButton").click();
    equal(calls.filter(call => call.url.endsWith("/finalize")).length, 0, "download cannot grant approval");
    releaseBlob(new Blob([]));
    await wait(() => field("supportBundleStatus").textContent.includes("did not complete"), "empty Blob refusal");
    equal(downloadNames.length, 0, "empty Blob never reaches browser download");
    let releaseStale, observedStale;
    const staleStarted = new Promise(resolve => { observedStale = resolve; });
    const staleBody = new Promise(resolve => { releaseStale = resolve; });
    readableDownload = {...response({}), blob: () => { observedStale(); return staleBody; }};
    field("downloadSupportBundleButton").click(); await staleStarted;
    // Model a workflow reset while an uncooperative response still owns a body promise.
    field("deleteSupportBundleButton").dispatchEvent(new Event("click"));
    await wait(() => field("supportBundleStatus").dataset.state === "deleted", "old job reset");
    releaseStale(new Blob(["stale complete bytes"]));
    await staleBody;
    equal(field("supportBundleStatus").dataset.state, "deleted", "late body leaves deletion intact");
    equal(downloadNames.length, 0, "old job bytes never reach browser download");
    ok(field("supportBundleReviewConsent").classList.contains("d-none"), "stale body cannot approve a replacement workflow");
    field("createSupportBundleButton").click();
    field("supportBundleIssueNumber").value = "414";
    field("confirmCreateSupportBundleButton").click();
    await wait(() => field("downloadSupportBundleButton").dataset.available === "true", "replacement candidate ready", 6000);
    readableDownload = {...response({}), headers: {get: () => 'attachment; filename="../../private.tar.gz"'}};
    if (!direct) {
        field("downloadSupportBundleButton").click();
        await wait(() => downloadNames.length === 1, "optional download");
        equal(downloadNames.at(-1), "wsprrypi-support-bundle.tar.gz", "unsafe server filename uses exact safe fallback");
    }
    equal(calls.filter((call) => call.name === "support intake").length, 0,
        "download must not resolve intake");
    readableDownload = response({});
    field("supportBundleReviewed").click();
    await wait(() => field("finalizeSupportBundleButton").disabled === false, "finalize action enabled");
    if (!direct) {
        finalizeCase = "ZZZZ-ZZZZ-ZZZZ";
        field("finalizeSupportBundleButton").click();
        await wait(() => field("supportBundleStatus").dataset.state === "failed", "wrong case refused");
        ok(!calls.some(call => call.name === "support intake"), "wrong case cannot unlock intake");
        finalizeCase = "A7K3-M9QF-X2DP";
    }
    field("finalizeSupportBundleButton").click();
    equal(calls.at(-1).url, jobPath + "/finalize", "review uses the exact bound finalize endpoint");
    equal(calls.at(-1).method, "POST", "finalize is an explicit mutation");
    equal(calls.at(-1).body, undefined, "finalize adds no alternate payload");
    await wait(() => !field("supportIntakePanel").classList.contains("d-none"), "intake action after finalization");
    await wait(() => field("supportIntakeMessage").textContent.includes("Private upload is available"), "active state");
    const retry = field("checkSupportIntakeButton");
    ok(retry.parentElement === field("supportIntakeMessage").parentElement &&
        getComputedStyle(retry).textDecorationLine.includes("underline"), "retry is an inline link beside the status");
    equal(calls.filter((call) => call.name === "support intake").length, 1,
        "approval automatically checks once");
    ok(!document.body.textContent.includes("secret-capability"), "Dropbox capability must not enter rendered text");
    ok(![...document.querySelectorAll("a")].some((link) => link.href.includes("secret-capability")),
        "Dropbox capability must not enter a link");
    ok(field("supportIntakeSignedMessage").textContent.includes("operating normally"),
        "active signed message must render as text");
    ok(!field("supportEncryptionPanel").classList.contains("d-none"),
        "active intake must reveal local encryption consent");
    field("supportEncryptionConsent").click();
    if (direct === "success") {
        field("checkSupportIntakeButton").click();
        await wait(() => !field("supportEncryptionConsent").disabled, "policy refresh");
        ok(!field("supportEncryptionConsent").checked && field("encryptSupportBundleButton").disabled,
            "new availability result requires fresh encryption consent");
        field("supportEncryptionConsent").click();
    }
    field("encryptSupportBundleButton").click();
    await wait(() => !field("downloadEncryptedSupportBundleButton").classList.contains("d-none"),
        "encrypted download action");
    ok(!field("downloadSupportReceiptButton").classList.contains("d-none"), "receipt available immediately");
    if (direct) {
        const consent = field("supportDirectConsent");
        const send = field("sendSupportPair");
        const status = field("supportDirectStatus");
        ok(!consent.disabled && send.disabled, "send requires consent only");
        equal(downloadNames.length, 0, "no forced downloads");
        const sent = [];
        const prefix = jobPath;
        let polls = 0;
        window.fetch = async (url, options) => {
            if (url === "/api/control/v1/status" || url === "/version" || url === "index.php?station_warning=1")
                return fixtureFetch(url, options);
            sent.push(url);
            equal(options.mode, "same-origin", "local requests only");
            equal(options.redirect, "error", "redirects refused");
            if (url === prefix + "/submit") {
                equal(options.method, "POST", "explicit submit");
                equal(options.body, JSON.stringify({consent:true, generation:directConfig.generation}), "closed body");
                if (direct === "lost") throw new TypeError("Response lost");
                return Response.json({transfer:"sending"}, {status:202});
            }
            equal(url, prefix, "only local status");
            return Response.json({id:direct === "stale" ? "b".repeat(32) : jobId, case_id:"A7K3-M9QF-X2DP",
                transfer: polls++ === 0 ? "sending" : direct === "success" ? "delivered" : "uncertain"});
        };
        send.click();
        equal(sent.length, 0, "explicit consent required");
        consent.click();
        if (direct === "success") {
            const now = Date.now;
            Date.now = () => Date.parse("2100-01-01T00:00:00Z");
            try { send.click(); } finally { Date.now = now; }
            ok(document.activeElement === field("checkSupportIntakeButton"), "focus follows expiry recovery");
            equal(sent.length, 0, "expired policy cannot start a submission");
            ok(!consent.checked && field("supportIntakeMessage").textContent.includes("expired"),
                "expiry withdraws consent and explains recovery");
            field("checkSupportIntakeButton").click();
            await wait(() => !consent.disabled, "availability restored");
            ok(document.activeElement === field("supportIntakeMessage"), "keyboard focus stays near the retry result");
            ok(send.disabled && !consent.checked, "a new check never restores consent");
            consent.click();
        }
        send.click();
        send.click();
        ok(send.getClientRects().length && send.getAttribute("aria-busy") === "true" && !send.querySelector(".spinner-border").classList.contains("d-none"),
            "send shows progress while awaiting the Pi");
        ok(send.textContent.includes("Checking files and upload permission") &&
            status.classList.contains("visually-hidden"), "only the button displays permission progress");
        if (direct === "success") {
            await wait(() => send.textContent.includes("Sending…"), "button tracks upload progress");
            ok(send.textContent.includes("won’t cancel") && send.textContent === status.textContent,
                "busy button and live region share the transfer notice");
        }
        if (direct !== "success") {
            await wait(() => status.textContent.includes("Transfer unconfirmed"), "mismatched receipt");
            ok(field("supportGithubContinuationPanel").classList.contains("d-none"), "no false success");
        } else {
            await wait(() => status.textContent.includes("Maintainer review is pending"), "direct receipt");
        }
        if (direct === "success") {
            ok(!field("supportGithubContinuationPanel").classList.contains("d-none"),
                "accepted upload report reveals the GitHub continuation");
            for (const id of ["copySupportGithubCommentButton", "openSupportGithubIssueButton"]) {
                const action = field(id);
                const label = document.createRange();
                label.selectNodeContents(action);
                const box = action.getBoundingClientRect();
                const text = label.getBoundingClientRect();
                ok(Math.abs(text.top + text.height / 2 - box.top - box.height / 2) <= 1,
                    id + " label is vertically centered");
            }
            equal(field("openSupportGithubIssueButton").getAttribute("href"),
                "https://github.com/WsprryPi/WsprryPi/issues/414",
                "existing issue link is fixed to the validated WsprryPi issue");
            ok(field("supportGithubComment").value.includes("Case ID: A7K3-M9QF-X2DP") &&
                !field("supportGithubComment").value.includes("secret-capability"),
                "prepared public comment contains correlation but no transfer capability");
            const refreshModal = field("confirmModal");
            if (refreshModal.classList.contains("show") &&
                field("confirmModalLabel").textContent.trim() === "UI refresh required") {
                field("confirmCancelBtn").click();
                await wait(() => !refreshModal.classList.contains("show") &&
                    !document.body.classList.contains("modal-open") &&
                    !document.querySelector(".modal-backdrop"),
                "UI refresh prompt cleanup before focus recovery");
            }
            field("supportGithubComment").focus();
            equal(document.activeElement && document.activeElement.id, "supportGithubComment",
                "visible public comment can receive keyboard focus");
            field("copySupportGithubCommentButton").click();
            await wait(() => field("supportGithubCopyStatus").textContent.includes("copied"),
                "clipboard success status");
            equal(copiedText, field("supportGithubComment").value,
                "clipboard receives exactly the reviewed public comment");
            const originalCommand = document.execCommand;
            document.execCommand = () => false;
            navigator.clipboard.writeText = async () => { throw new Error("denied"); };
            field("copySupportGithubCommentButton").click();
            await wait(() => field("supportGithubCopyStatus").textContent.includes("selected"),
                "clipboard failure recovery");
            equal(document.activeElement && document.activeElement.id, "supportGithubComment",
                "clipboard failure focuses the selectable public comment");
            equal(field("supportGithubComment").selectionStart, 0,
                "clipboard failure selects the public comment from its first character");
            equal(field("supportGithubComment").selectionEnd, field("supportGithubComment").value.length,
                "clipboard failure selects the complete public comment");
            document.execCommand = originalCommand;
            Object.defineProperty(navigator, "clipboard", {configurable:true, value:undefined});
            document.addEventListener("copy", event => {
                event.preventDefault();
                const area = field("supportGithubComment");
                window.copiedSelection = area.value.slice(area.selectionStart, area.selectionEnd);
            }, {once:true});
        }
        const expected = [prefix + "/submit"];
        if (direct !== "lost") expected.push(prefix);
        if (direct !== "lost" && direct !== "stale") expected.push(prefix);
        equal(sent.join(","), expected.join(","), "single send and status only");
        ok(send.disabled, "no replay");
        ok(!status.classList.contains("visually-hidden"), "final transfer result stays visible");
        equal(send.getAttribute("aria-busy"), "false", "busy state clears after transfer");
        field("supportDirectPanel").scrollIntoView({block:"center"});
        return { direct: true };
    }
    field("downloadSupportReceiptButton").click();
    await wait(() => field("supportEncryptionMessage").textContent.includes("Receipt download requested"),
        "receipt download state");

    field("downloadEncryptedSupportBundleButton").click();
    await wait(() => field("supportEncryptionMessage").textContent.includes("Encrypted bundle download requested"), "ciphertext after receipt");
    intakeResponse = response({
        status: "disabled",
        generation: 33,
        expires_at: "2099-10-02T00:00:00Z",
        signing_key_id: "wsprrypi-intake-2026-01",
        bundle_key_id: "wsprrypi-bundle-2026-01",
        user_message: "Maintenance window."
    });
    field("checkSupportIntakeButton").click();
    await wait(() => field("supportIntakeMessage").textContent.includes("temporarily disabled"), "disabled state");
    ok(!field("supportEncryptionPanel").classList.contains("d-none") && field("supportDirectConsent").disabled,
        "disabled upload retains local files and prevents sending");

    intakeResponse = response({
        status: "upgrade_required",
        minimum_upload_version: "1.4.0",
        release_url: "https://github.com/WsprryPi/WsprryPi/releases/latest",
        user_message: "A newer upload protocol is required."
    });
    field("checkSupportIntakeButton").click();
    await wait(() => field("supportIntakeMessage").textContent.includes("1.4.0"), "upgrade state");
    equal(field("supportIntakeUpgradeLink").getAttribute("href"),
        "https://github.com/WsprryPi/WsprryPi/releases/latest", "authenticated release link");

    const legacy = {...directConfig, request_url: "https://www.dropbox.com/request/fixture"};
    delete legacy.client_protocol;
    intakeResponse = response(legacy);
    field("checkSupportIntakeButton").click();
    await wait(() => field("checkSupportIntakeButton").textContent === "Try again", "malformed fallback");
    ok(field("supportIntakeUpgradeLink").classList.contains("d-none"), "failure clears prior release link");
    ok(field("supportIntakeSignedMessage").classList.contains("d-none"), "failure clears prior signed message");

    intakeResponse = response({
        status: "upgrade_required",
        minimum_upload_version: "01.4.0",
        release_url: "https://github.com/WsprryPi/WsprryPi/releases.evil/latest",
        unexpected: "must fail closed"
    });
    field("checkSupportIntakeButton").click();
    await wait(() => field("checkSupportIntakeButton").textContent === "Try again", "unsafe upgrade fallback");
    ok(!field("supportIntakeUpgradeLink").hasAttribute("href"), "unsafe release URL must be erased");

    intakeResponse = response({ status: "unavailable" }, 503);
    field("checkSupportIntakeButton").click();
    await wait(() => field("supportIntakeMessage").textContent.includes("could not be checked"), "503 unavailable state");
    deleteResponse = response({}, 503);
    field("deleteSupportBundleButton").click();
    await wait(() => field("supportBundleStatus").dataset.state === "cleanup-pending", "cleanup failure is not deletion");
    ok(!field("supportIntakePanel").classList.contains("d-none"), "failed cleanup retains workflow state");
    ok(field("supportBundleStatus").textContent.includes("24 hours"), "cleanup failure states bounded retention");
    deleteResponse = response({});
    field("deleteSupportBundleButton").click();
    await wait(() => field("supportIntakePanel").classList.contains("d-none"), "delete reset");
    equal(field("checkSupportIntakeButton").textContent, "Check again",
        "reset restores initial action");
    ok(field("supportGithubContinuationPanel").classList.contains("d-none") &&
        !field("openSupportGithubIssueButton").hasAttribute("href") &&
        !field("createSupportGithubIssueButton").hasAttribute("href"),
        "delete clears every GitHub continuation target");

    async function completeAdditionalWorkflow(kind, description, contact) {
        intakeResponse = response({
            status: "active",
            generation: 34,
            expires_at: "2099-10-03T00:00:00Z",
            minimum_upload_version: "1.3.0",
            signing_key_id: "wsprrypi-intake-2026-01",
            bundle_key_id: "wsprrypi-bundle-2026-01",
            client_protocol: 2, direct_issue_upload: true
        });
        field("createSupportBundleButton").click();
        const selector = document.querySelector(`input[name="supportBundleContextKind"][value="${kind}"]`);
        selector.checked = true;
        selector.dispatchEvent(new Event("change", { bubbles: true }));
        field("supportBundleProblemDescription").value = description;
        field("supportBundleContact").value = contact;
        field("supportBundleProbeI2c").checked = true;
        field("confirmCreateSupportBundleButton").click();
        equal(JSON.parse(calls.at(-1).body).probe_i2c, true, "explicit active-probe consent is sent");
        await wait(() => field("downloadSupportBundleButton").dataset.available === "true",
            `${kind} candidate ready`, 6000);
        field("downloadSupportBundleButton").click();
        await wait(() => !field("supportBundleReviewConsent").classList.contains("d-none"),
            `${kind} review consent`);
        field("supportBundleReviewed").click();
        field("finalizeSupportBundleButton").click();
        await wait(() => !field("supportIntakePanel").classList.contains("d-none"),
            `${kind} finalized`);
        await wait(() => !field("supportEncryptionPanel").classList.contains("d-none"),
            `${kind} intake active`);
        field("supportEncryptionConsent").click();
        field("encryptSupportBundleButton").click();
        await wait(() => !field("downloadEncryptedSupportBundleButton").classList.contains("d-none"),
            `${kind} encrypted`);
        field("downloadEncryptedSupportBundleButton").click();
        await wait(() => !field("downloadSupportReceiptButton").classList.contains("d-none"), "cipher");
        field("downloadSupportReceiptButton").click();
        await wait(() => !field("supportDirectConsent").disabled, "receipt");
        field("supportDirectConsent").click();
        const pin = field("supportInvitationPin");
        pin.value = "012345";
        pin.dispatchEvent(new Event("input"));
        window.fetch = async (url, options) => {
            if (url === "/api/control/v1/status" || url === "/version" || url === "index.php?station_warning=1")
                return fixtureFetch(url, options);
            if (url.endsWith("/submit")) {
                equal(JSON.parse(options.body).invitation_pin, "012345", "leading zero");
                return Response.json({}, {status:202});
            }
            return response({id:jobId, case_id:"A7K3-M9QF-X2DP", transfer:"delivered"});
        };
        field("sendSupportPair").click();
        await wait(() => !field("supportGithubContinuationPanel").classList.contains("d-none"),
            `${kind} continuation`);
    }

    const privateDescription = "Private callsign K0ABC at EM10 with 192.168.1.5";
    const privateContact = "private.operator@example.invalid";
    await completeAdditionalWorkflow("new_github_issue", privateDescription, privateContact);
    const newIssueHref = field("createSupportGithubIssueButton").href;
    ok(newIssueHref.startsWith("https://github.com/WsprryPi/WsprryPi/issues/new?"),
        "new issue uses the fixed WsprryPi issue composer");
    ok(newIssueHref.includes("A7K3-M9QF-X2DP") &&
        !newIssueHref.includes("K0ABC") && !newIssueHref.includes("EM10") &&
        !newIssueHref.includes("192.168.1.5") && !newIssueHref.includes("private.operator"),
        "new issue URL includes correlation but excludes private context");
    field("deleteSupportBundleButton").click();
    await wait(() => field("supportGithubContinuationPanel").classList.contains("d-none"),
        "new issue workflow reset");

    await completeAdditionalWorkflow("no_github", privateDescription, privateContact);
    ok(field("supportGithubContinuationMessage").textContent.includes("No public GitHub issue is required") &&
        field("supportGithubExistingIssueActions").classList.contains("d-none") &&
        field("supportGithubNewIssueActions").classList.contains("d-none"),
        "non-GitHub path stays private and offers no public action");
    field("deleteSupportBundleButton").click();
    await wait(() => field("supportGithubContinuationPanel").classList.contains("d-none"),
        "non-GitHub workflow reset");

    return { scenarios: 21, intakeCalls: 8, assertions: "passed" };
}

async function dismissUiRefreshPrompt(client) {
    const dismissed = await client.send("Runtime.evaluate", {
        expression: `(() => {
            const modal = document.getElementById("confirmModal");
            const heading = document.getElementById("confirmModalLabel");
            if (modal && modal.classList.contains("show") && heading &&
                heading.textContent.trim() === "UI refresh required") {
                document.getElementById("confirmCancelBtn").click();
            }
        })()`,
    });
    if (dismissed.exceptionDetails) {
        const detail = dismissed.exceptionDetails.exception && dismissed.exceptionDetails.exception.description;
        throw new Error(detail || dismissed.exceptionDetails.text || "UI refresh prompt dismissal failed");
    }
    await waitFor(async () => {
        const result = await client.send("Runtime.evaluate", {
            expression: `(() => {
                const modal = document.getElementById("confirmModal");
                return (!modal || !modal.classList.contains("show")) &&
                    !document.body.classList.contains("modal-open") &&
                    !document.querySelector(".modal-backdrop");
            })()`,
            returnByValue: true,
        });
        return result.result.value === true;
    }, "UI refresh prompt to close");
}

async function capture(client, outputPath, width, height, state, theme = "light") {
    await dismissUiRefreshPrompt(client);
    await client.send("Emulation.setDeviceMetricsOverride", {
        width, height, deviceScaleFactor: 1, mobile: width < 600,
    });
    const rendered = await client.send("Runtime.evaluate", {
        expression: `(() => {
            document.documentElement.setAttribute("data-bs-theme", ${JSON.stringify(theme)});
            document.getElementById("supportBundleSetup").classList.add("d-none");
            document.getElementById("supportBundleReview").classList.remove("d-none");
            document.getElementById("supportBundleCaseId").textContent = "A7K3-M9QF-X2DP";
            document.getElementById("supportIntakePanel").classList.remove("d-none");
            document.getElementById("createSupportBundleButton").classList.add("d-none");
            document.getElementById("supportBundleStatus").dataset.state = "finalized";
            document.getElementById("supportBundleStatus").textContent = "Candidate approved for encryption.";
            document.getElementById("supportDirectPanel").classList.add("d-none");
            document.getElementById("supportIntakeSignedMessage").classList.add("d-none");
            document.getElementById("supportBundleReviewConsent").classList.remove("d-none");
            document.getElementById("supportBundleReviewed").checked = true;
            document.getElementById("supportBundleReviewed").disabled = true;
            document.getElementById("downloadSupportBundleButton").classList.remove("d-none");
            document.getElementById("downloadSupportBundleButton").disabled = false;
            document.getElementById("deleteSupportBundleButton").classList.remove("d-none");
            document.getElementById("deleteSupportBundleButton").disabled = false;
            document.getElementById("supportEncryptionPanel").classList.add("d-none");
            document.getElementById("supportGithubContinuationPanel").classList.add("d-none");
            const state = ${JSON.stringify(state)};
            const message = document.getElementById("supportIntakeMessage");
            const button = document.getElementById("checkSupportIntakeButton");
            const link = document.getElementById("supportIntakeUpgradeLink");
            button.disabled = false;
            link.classList.add("d-none");
            if (state === "active") {
                message.textContent = "Private upload is available until Oct 1, 2099, 12:00 AM UTC. No file has been uploaded.";
                button.textContent = "Check again";
                document.getElementById("supportEncryptionPanel").classList.remove("d-none");
                document.getElementById("supportEncryptionConsent").checked = true;
                document.getElementById("supportEncryptionConsent").disabled = true;
                document.getElementById("supportEncryptionMessage").textContent = "The encrypted bundle and receipt are ready.";
                for (const id of ["downloadEncryptedSupportBundleButton", "downloadSupportReceiptButton"]) {
                    document.getElementById(id).classList.remove("d-none");
                }
                document.getElementById("encryptSupportBundleButton").classList.add("d-none");
                for (const id of ["supportDirectPanel", "supportInvitation", "supportDirectConsent", "supportInvitationPin"]) {
                    const control = document.getElementById(id);
                    control.classList.remove("d-none");
                    control.disabled = false;
                }
                document.getElementById("supportDirectConsent").checked = true;
            } else if (state === "upgrade") {
                document.getElementById("supportEncryptionPanel").classList.add("d-none");
                message.textContent = "Upgrade to WsprryPi 1.4.0 or later before uploading. Your local bundle is unchanged.";
                button.textContent = "Check again";
                link.href = "https://github.com/WsprryPi/WsprryPi/releases/latest";
                link.classList.remove("d-none");
            } else if (state === "loading") {
                message.textContent = "Checking private upload availability…";
                button.textContent = "Check again";
                button.disabled = true;
            } else {
                message.textContent = "Private upload availability could not be checked. Check the Pi’s internet connection. Your bundle stays on the Pi.";
                button.textContent = "Try again";
            }
            document.getElementById(state === "active" ? "supportDirectPanel" :
                    "supportIntakePanel").scrollIntoView({ block: "center", behavior: "instant" });
        })()`,
    });
    if (rendered.exceptionDetails) {
        const detail = rendered.exceptionDetails.exception && rendered.exceptionDetails.exception.description;
        throw new Error(detail || rendered.exceptionDetails.text || "Screenshot state rendering failed");
    }
    await client.settleRendering();
    const screenshot = await client.send("Page.captureScreenshot", { format: "png", captureBeyondViewport: false });
    fs.writeFileSync(outputPath, screenshot.data, "base64");
}

async function main() {
    let page;
    const phpPort = await freePort();
    const profileDir = createBrowserProfile();
    let chromium;
    let client, php;
    let primaryError;
    try {
        php = spawnFixtureChild("php", ["-S", `127.0.0.1:${phpPort}`, "-t", "data", "tests/browser_fixture_router.php"], {
            cwd: UI_ROOT,
        });
        await waitForSpawn(php);
        await waitForPhp(php, `http://127.0.0.1:${phpPort}/index.php?page=maintenance`, "Maintenance fixture", 12000);
        ({browser: chromium, client, page} = await launchBrowser({executable: chromiumBinary(), args: [
            "--headless", "--no-sandbox", "--disable-gpu",
            "--host-resolver-rules=MAP wspr-test.local 127.0.0.1, MAP * ~NOTFOUND, EXCLUDE localhost, EXCLUDE 127.0.0.1",
            ], profile: profileDir, timeoutMs: 12000}));
        const {consentScenario} = require("./support_consent_browser.js");
        // Restore before the application runs as well as after initialization.
        const {identifier} = await client.send("Page.addScriptToEvaluateOnNewDocument", {
            source: `document.addEventListener("DOMContentLoaded", () => {
                document.getElementById("supportBundleReviewed").checked = true;
                for (const id of ["finalizeSupportBundleButton", "encryptSupportBundleButton", "sendSupportPair"]) {
                    document.getElementById(id).disabled = false;
                }
            }, {once: true});`
        });
        await client.send("Page.navigate", {url: `http://wspr-test.local:${phpPort}/index.php?page=maintenance`});
        await client.send("Page.bringToFront");
        const cases = [[414, "approved"], [0, "invitation"], [415, "encrypted"], [416, "submitted"], [417, "denied"], [0, "denied"], [416, "review"]];
        for (const [index, scenario] of cases.entries()) {
            if (index) await reloadDocument(client);
            await waitFor(() => client.evaluate("document.readyState === 'complete' && window.PicoFirmwareSafety?.locked === false"), "Maintenance ready");
            await dismissUiRefreshPrompt(client);
            const output = process.env.WSPRRYPI_SUPPORT_INTAKE_SCREENSHOT_DIR;
            if (output && !index) {
                fs.mkdirSync(output, {recursive: true});
                await client.evaluate('document.getElementById("createSupportBundleButton").click()');
                for (const width of [1440, 390, 320, 720]) {
                    await client.send("Emulation.setDeviceMetricsOverride", {width, height: 1000, deviceScaleFactor: 1, mobile: width < 600});
                    await client.evaluate(`applyThemePreference("${width === 390 ? "dark" : "light"}");
                        document.getElementById("supportBundleSetup").scrollIntoView({block:"center", behavior:"instant"})`);
                    await client.settleRendering();
                    const image = await client.send("Page.captureScreenshot", {format:"png"});
                    fs.writeFileSync(path.join(output, "method-" + width + ".png"), Buffer.from(image.data, "base64"));
                }
                await client.send("Emulation.clearDeviceMetricsOverride");
                await client.evaluate('document.getElementById("cancelCreateSupportBundleButton").click()');
            }
            if (!index) {
                assert(await client.evaluate(`(async () => {
                    const original = window.fetch;
                    try {
                        for (const action of ["finalize", "encrypt"]) {
                            const calls = [];
                            window.fetch = async (url, init) => {
                                calls.push({url, init});
                                if (action === "encrypt") throw Error("lost reply");
                                return Response.json({}, {status:409});
                            };
                            const endpoint = createEndpointDefinition("support bundles", "/api/support-bundles/job/" + action, "/fallback");
                            try { await fetchWithEndpointFallback(endpoint, {method:"POST"}); } catch {}
                            if (calls.length !== 1 || calls[0].url !== endpoint.proxyUrl ||
                                calls[0].init.redirect !== "error" || calls[0].init.mode !== "same-origin") return false;
                        }
                        return true;
                    } finally { window.fetch = original; }
                })()`), "support writes never replay on a second endpoint");
                await client.evaluate(`(() => {
                    document.getElementById("createSupportBundleButton").click();
                    document.getElementById("supportBundleExistingIssue").click();
                    document.getElementById("supportBundleIssueNumber").value = "495";
                    window.originalSupportFetch = window.fetch;
                    window.fetch = async (url, options) => {
                        if (!String(url).endsWith("/api/support-bundles")) return originalSupportFetch(url, options);
                        window.creationRequests.push(JSON.parse(options.body));
                        if (!window.creationStatus) throw Error("private network details");
                        return Response.json({error:window.creationCode, detail:"private server details"}, {status:window.creationStatus});
                    };
                })()`);
                for (const [status,code,message] of [
                    [409,"job_active","already in progress"], [400,"invalid_request","request details"],
                    [0,"","No response"], [503,"unavailable","service is unavailable"],
                    [503,"storage_unavailable","storage is unavailable"]
                ]) {
                    await client.evaluate(`window.creationRequests=[];window.creationStatus=${status};window.creationCode="${code}";
                        document.getElementById("supportBundleProbeI2c").checked=${status===503};
                        document.getElementById("confirmCreateSupportBundleButton").click()`);
                    await waitFor(()=>client.evaluate(`document.getElementById("supportBundleAlert").textContent.includes("${message}")`),message);
                    assert(await client.evaluate(`creationRequests.length===1 && creationRequests[0].probe_i2c===${status===503} &&
                        !document.getElementById("supportBundleAlert").textContent.includes("private") &&
                        !document.getElementById("confirmCreateSupportBundleButton").disabled`));
                }
                if (output) for (const width of [1440,390]) {
                    await client.send("Emulation.setDeviceMetricsOverride", {width,height:844,deviceScaleFactor:1,mobile:width<600});
                    await client.evaluate(`applyThemePreference("${width===390?"dark":"light"}");
                        document.getElementById("supportBundleAlert").scrollIntoView({block:"center",behavior:"instant"})`);
                    await client.settleRendering();
                    const image=await client.send("Page.captureScreenshot",{format:"png"});
                    fs.writeFileSync(path.join(output,"storage-"+width+".png"),Buffer.from(image.data,"base64"));
                }
                await client.send("Emulation.clearDeviceMetricsOverride");
                await client.evaluate(`window.probePosts=0; window.statusReads=0;
                    window.fetch = async (url,options) => {
                        if (String(url).endsWith("/api/support-bundles")) {
                            ++probePosts;
                            return Response.json({id:"cccccccccccccccccccccccccccccccc",case_id:"A7K3-M9QF-X2DP"},{status:202});
                        }
                        if (String(url).endsWith("/cccccccccccccccccccccccccccccccc")) {
                            ++statusReads;
                            return Response.json({id:"cccccccccccccccccccccccccccccccc",state:"failed",failure_category:"collector_failed"});
                        }
                        return originalSupportFetch(url,options);
                    };
                    document.getElementById("confirmCreateSupportBundleButton").click()`);
                await waitFor(()=>client.evaluate('document.getElementById("supportBundleAlert").textContent.includes("collection failed")'),"collector failure");
                assert(await client.evaluate(`probePosts===1 && statusReads===1 &&
                    !document.getElementById("createSupportBundleButton").disabled &&
                    !document.getElementById("createSupportBundleButton").classList.contains("d-none")`));
                await client.evaluate('window.fetch=originalSupportFetch');
            }
            await client.evaluate(`(${consentScenario})(${index}, ...${JSON.stringify(scenario)})`);
            console.log("Consent isolation passed", ...scenario);
        }
        await client.send("Page.removeScriptToEvaluateOnNewDocument", {identifier});
        const dir = process.env.WSPRRYPI_SUPPORT_INTAKE_SCREENSHOT_DIR;
        if (dir) {
            fs.mkdirSync(dir, {recursive: true});
            for (const width of [1440, 390]) {
                await client.send("Emulation.setDeviceMetricsOverride", {width, height: 844, deviceScaleFactor: 1, mobile: width < 600});
                await client.evaluate('document.getElementById("supportBundleReviewConsent").scrollIntoView({block:"center", behavior:"instant"})');
                await client.settleRendering();
                const image = await client.send("Page.captureScreenshot", {format: "png"});
                fs.writeFileSync(path.join(dir, "review-" + width + ".png"), Buffer.from(image.data, "base64"));
            }
            await client.send("Emulation.clearDeviceMetricsOverride");
        }
        await client.evaluate('document.getElementById("supportBundleReviewed").focus()');
        for (const type of ["keyDown", "keyUp"]) {
            await client.send("Input.dispatchKeyEvent", {type, key: " ", code: "Space", windowsVirtualKeyCode: 32});
        }
        assert.equal(await client.evaluate('!document.getElementById("finalizeSupportBundleButton").disabled'), true);
        const previous = (await client.send("Page.getFrameTree")).frameTree.frame.loaderId;
        // Pairing reloads the whole document on persisted pageshow. Inspect synchronously before navigation.
        assert.equal(await client.evaluate(`(() => {
            const review = document.getElementById("supportBundleReviewed");
            const approve = document.getElementById("finalizeSupportBundleButton");
            if (!review.checked || approve.disabled) return false;
            window.dispatchEvent(new PageTransitionEvent("pagehide", {persisted: true}));
            review.checked = true;
            approve.disabled = false;
            window.dispatchEvent(new PageTransitionEvent("pageshow", {persisted: true}));
            return !review.checked && approve.disabled;
        })()`), true);
        await waitFor(async () => (await client.send("Page.getFrameTree")).frameTree.frame.loaderId !== previous,
            "persisted return replaces Maintenance");
        await waitFor(() => client.evaluate("document.readyState === 'complete' && window.PicoFirmwareSafety?.locked === false && !document.getElementById('supportBundleCaseId').textContent"), "post-cache reload");
        for (const direct of ["quick-mismatch", "quick-encryption-failure", "quick-new", "quick-issue", "quick-pin", "quick-hide", "quick-unavailable", false, "lost", "stale", "mismatch", "success"]) {
            await client.send("Page.navigate", {url: `http://wspr-test.local:${phpPort}/index.php?page=maintenance`});
            await client.send("Page.bringToFront");
            await waitFor(async () => {
                const result = await client.send("Runtime.evaluate", {
                    expression: "document.hasFocus()",
                    returnByValue: true,
                });
                return result.result.value === true;
            }, "Maintenance page to receive browser focus");
            await waitFor(async () => {
                const result = await client.send("Runtime.evaluate", {
                    expression: "document.readyState === 'complete' && typeof SUPPORT_INTAKE_ENDPOINT === 'object' && window.PicoFirmwareSafety?.locked === false",
                    returnByValue: true,
                });
                return result.result.value === true;
            }, "Maintenance scripts and idle host firmware status");
            await dismissUiRefreshPrompt(client);
            console.log(await client.evaluate(`(${networkSafetyBehavior.toString()})()`));
            const workflow = client.send("Runtime.evaluate", {
                expression: `(${browserTest.toString()})(${JSON.stringify(direct)})`, awaitPromise: true, returnByValue: true,
            });
            if (dir && direct === "success") {
                await waitFor(() => client.evaluate('document.getElementById("sendSupportPair")?.textContent.includes("Sending…")'), "upload progress");
                for (const width of [1440, 390, 320]) {
                    await client.send("Emulation.setDeviceMetricsOverride", {width, height:844, deviceScaleFactor:1, mobile:width<600});
                    await client.evaluate('document.getElementById("supportDirectPanel").scrollIntoView({block:"center",behavior:"instant"})');
                    assert.equal(await client.evaluate(`(() => {
                        const button = document.getElementById("sendSupportPair");
                        return button.clientWidth > 0 && button.scrollWidth <= button.clientWidth &&
                            button.scrollHeight <= button.clientHeight && button.getBoundingClientRect().right <= innerWidth;
                    })()`), true, "spinner and progress fit at " + width);
                    const image = await client.send("Page.captureScreenshot", {format:"png"});
                    fs.writeFileSync(path.join(dir, "sending-" + width + ".png"), Buffer.from(image.data, "base64"));
                }
            }
            const result = await workflow;
            if (result.exceptionDetails) {
                const detail = result.exceptionDetails.exception && result.exceptionDetails.exception.description;
                throw new Error(detail || result.exceptionDetails.text || "Browser test failed");
            }
            if (direct) {
                assert.deepEqual(result.result.value, {direct:true});
                if (direct === "success") {
                    // The HTTP copy command needs a fresh browser user gesture.
                    await client.evaluate('document.getElementById("copySupportGithubCommentButton").focus()');
                    for (const type of ["keyDown", "keyUp"]) {
                        await client.send("Input.dispatchKeyEvent", {type, key:" ", code:"Space", windowsVirtualKeyCode:32});
                    }
                    assert(await client.evaluate('window.copiedSelection === document.getElementById("supportGithubComment").value && document.getElementById("supportGithubCopyStatus").textContent.includes("copied")'),
                        "HTTP copy event receives the complete public comment");
                }
                const dir = process.env.WSPRRYPI_SUPPORT_INTAKE_SCREENSHOT_DIR;
                if (dir) {
                    for (const width of [1440, 390]) {
                        await client.send("Emulation.setDeviceMetricsOverride", {width, height:844, deviceScaleFactor:1, mobile:width<600});
                        await client.evaluate(`document.getElementById("supportDirectPanel").classList.contains("d-none")
                            ? document.getElementById("supportBundleStatus").scrollIntoView({block:"center",behavior:"instant"})
                            : document.getElementById("supportDirectPanel").scrollIntoView({block:"center",behavior:"instant"})`);
                        const image = await client.send("Page.captureScreenshot", {format:"png"});
                        fs.writeFileSync(path.join(dir, direct + "-" + width + ".png"), Buffer.from(image.data, "base64"));
                    }
                    if (direct === "success") {
                        for (const [width, theme, suffix] of [[1440, "light", "desktop"], [390, "light", "mobile"], [1440, "dark", "dark-desktop"]]) {
                            await client.send("Emulation.setDeviceMetricsOverride", {width, height:width === 390 ? 844 : 1100, deviceScaleFactor:1, mobile:width === 390});
                            await client.evaluate(`document.documentElement.setAttribute("data-bs-theme", "${theme}");
                                document.getElementById("supportGithubContinuationPanel").scrollIntoView({block:"center",behavior:"instant"})`);
                            await client.settleRendering();
                            const image = await client.send("Page.captureScreenshot", {format:"png"});
                            fs.writeFileSync(path.join(dir, "support-upload-reported-" + suffix + ".png"), image.data, "base64");
                        }
                    }
                }
                continue;
            }
            assert.deepEqual(result.result.value, { scenarios: 21, intakeCalls: 8, assertions: "passed" });
            if (process.env.WSPRRYPI_SUPPORT_INTAKE_SCREENSHOT_DIR) {
                fs.mkdirSync(process.env.WSPRRYPI_SUPPORT_INTAKE_SCREENSHOT_DIR, { recursive: true });
                await capture(client, path.join(process.env.WSPRRYPI_SUPPORT_INTAKE_SCREENSHOT_DIR,
                    "support-intake-active-desktop.png"), 1440, 1100, "active");
                await capture(client, path.join(process.env.WSPRRYPI_SUPPORT_INTAKE_SCREENSHOT_DIR,
                    "support-invitation-mobile.png"), 390, 844, "active");
                await capture(client, path.join(process.env.WSPRRYPI_SUPPORT_INTAKE_SCREENSHOT_DIR,
                    "support-intake-upgrade-desktop.png"), 1440, 1100, "upgrade");
                await capture(client, path.join(process.env.WSPRRYPI_SUPPORT_INTAKE_SCREENSHOT_DIR,
                    "support-intake-loading-mobile.png"), 390, 844, "loading");
                await capture(client, path.join(process.env.WSPRRYPI_SUPPORT_INTAKE_SCREENSHOT_DIR,
                    "support-intake-unavailable-mobile.png"), 390, 844, "unavailable");
            }
        }
        console.log("support_intake_ui_integration_test passed");
    } catch (error) {
        primaryError = error;
    } finally {
        await finishFixture({failure: primaryError, client, browser: chromium, php, profile: profileDir});
    }
}

if (require.main === module) {
    main().catch((error) => {
        console.error(error);
        process.exitCode = 1;
    });
}

module.exports = { preferredHarnessError, removeProfileDirectory };
