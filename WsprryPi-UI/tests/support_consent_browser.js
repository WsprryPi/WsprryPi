"use strict";

// Run in the real Maintenance document. Keep each provider response local.
async function consentScenario(index, issue, stage, inject = true) {
    const field = id => document.getElementById(id);
    const assert = (value, label) => { if (!value) throw Error(label); };
    const wait = async (test, label) => {
        const end = performance.now() + 6000;
        while (!test()) {
            assert(performance.now() < end, label);
            await new Promise(resolve => requestAnimationFrame(resolve));
        }
    };
    const job = index.toString(16).padStart(32, "a");
    const caseId = "7K3M-9QFX-2DP" + index;
    const base = "/api/support-bundles";
    const path = base + "/" + job;
    const calls = [];
    let rejectNext = index === 0;
    const downloads = [];
    const controls = ["supportBundleReviewed", "supportEncryptionConsent", "supportDirectConsent"].map(field);
    const [review, encryption, direct] = controls;
    const approve = field("finalizeSupportBundleButton");
    const download = field("downloadSupportBundleButton");
    const pin = field("supportInvitationPin");
    const restored = controls.map(control => control.checked);
    const clear = () => controls.every(control => !control.checked);
    const json = Response.json.bind(Response);
    window.fetchWithEndpointFallback = async ({proxyUrl: url}, options) => {
        calls.push(url);
        if (url === base) {
            const context = JSON.parse(options.body).support_context;
            assert(issue ? context.kind === "existing_github_issue" && context.issue_url.endsWith("/" + issue) :
                context.kind === "no_github" && context.problem_description === job, "collection context");
            if (rejectNext) {
                rejectNext = false;
                return json({}, {status: 409});
            }
            return json({id: job, case_id: caseId});
        }
        if (url === path) return json({id: job, state: "succeeded", download_available: true, case_id: caseId});
        if (url === path + "/finalize") return json({id: job, case_id: caseId, workflow_state: "finalized"});
        if (url === path + "/encrypt") return json({workflow_state: "encrypted"});
        if (url === "/api/support-intake") return json({
            status: "active", generation: 32, expires_at: "2099-01-01T00:00:00Z",
            minimum_upload_version: "1.3.0", signing_key_id: "wsprrypi-intake-2026-01",
            bundle_key_id: "wsprrypi-bundle-2026-01",
            client_protocol: 2, direct_issue_upload: true
        });
        return new Response("synthetic bytes " + url);
    };
    // Keep the fixture host verified during status refreshes and history navigation.
    const fixtureFetch = window.fetch.bind(window);
    window.fetch = async (url, options) => {
        if (url === "/version" || url === "index.php?station_warning=1" || url === "/api/control/v1/status") {
            return fixtureFetch(url, options);
        }
        calls.push(url);
        if (url === path + "/submit") {
            const body = JSON.parse(options.body);
            assert(issue ? !("invitation_pin" in body) : body.invitation_pin === "012345", "bound invitation");
        }
        return url === path + "/submit" ? json({}, {status: 202}) :
            json({id: job, case_id: caseId, transfer: stage === "denied" ? "unavailable" : "delivered"});
    };
    URL.createObjectURL = blob => { downloads.push(blob.text()); return "blob:fixture"; };
    HTMLAnchorElement.prototype.click = () => {};
    const blocked = (control, button) => {
        const before = calls.length;
        control.checked = true;
        control.dispatchEvent(new Event("change", {bubbles: true}));
        assert(button.disabled, "restored " + control.id);
        // A browser may also restore both properties silently, after change handling.
        control.checked = true;
        button.disabled = false;
        button.dispatchEvent(new MouseEvent("click", {bubbles: true, cancelable: true}));
        assert(calls.length === before, "unauthorized " + button.id);
        control.checked = false;
        control.dispatchEvent(new Event("change"));
    };
    assert(clear() && approve.disabled && field("encryptSupportBundleButton").disabled &&
        field("sendSupportPair").disabled && !pin.value && pin.disabled, "initial consent " + JSON.stringify(restored));
    if (inject) {
        controls.forEach(control => { control.checked = true; });
        approve.disabled = false;
    }
    field("createSupportBundleButton").click();
    field("cancelCreateSupportBundleButton").click();
    assert(!calls.length, "cancel before collection");
    field("createSupportBundleButton").click();
    field("supportBundleNewIssue").click();
    assert(field("supportBundleIssueNumber").disabled && pin.disabled, "PIN only at final send");
    field("supportBundleExistingIssue").click();
    assert(!field("supportBundleIssueNumber").disabled, "initial issue number");
    assert(field("supportBundleNoGithub").labels[0].textContent.includes("PIN for a follow-up"), "follow-up choice");
    field(issue ? "supportBundleExistingIssue" : "supportBundleNoGithub").click();
    field("supportBundleIssueNumber").value = String(issue);
    field("supportBundleProblemDescription").value = job;
    field("supportBundleContact").value = "fixture@example.invalid";
    if (rejectNext) {
        field("confirmCreateSupportBundleButton").click();
        await wait(() => field("supportBundleStatus").dataset.state === "failed", "rejected admission");
        assert(calls.pop() === base && !field("supportBundleCaseId").textContent.includes(caseId), "no rejected job");
    }
    field("confirmCreateSupportBundleButton").click();
    field("confirmCreateSupportBundleButton").click();
    await wait(() => download.dataset.available === "true", "collection");
    assert(field("supportBundleSetup").classList.contains("d-none"), "method locked after collection");
    field(issue ? "supportBundleNoGithub" : "supportBundleExistingIssue").click();
    const admittedClear = clear() && approve.disabled;
    download.click();
    await wait(() => downloads.length === 1, "readable download");
    assert(await downloads[0] === "synthetic bytes " + path + "/download", "wrong archive");
    assert(!review.checked && approve.disabled, "stale review after download " +
        JSON.stringify({restored, checked: review.checked, enabled: !approve.disabled}));
    assert(admittedClear && clear(), "consent at admission");
    assert(calls.join() === [base, path, path + "/download"].join(), "single collection only");
    blocked(review, approve);
    review.click();
    assert(!approve.disabled, "fresh approval");
    field("confirmCreateSupportBundleButton").click();
    assert(calls.filter(url => url === base).length === 1 && !approve.disabled &&
        field("supportBundleCaseId").textContent === caseId, "current job survives conflicting creation");
    review.click();
    assert(approve.disabled, "revoke approval");
    review.click();
    download.click();
    await wait(() => downloads.length === 2, "repeat download");
    assert(review.checked && !approve.disabled, "same bytes keep acknowledgment");
    if (inject) {
        const before = calls.length;
        window.dispatchEvent(new PageTransitionEvent("pagehide", {persisted: true}));
        controls.forEach(control => { control.checked = true; control.disabled = true; });
        approve.disabled = false;
        window.dispatchEvent(new PageTransitionEvent("pageshow"));
        assert(clear() && approve.disabled && !review.disabled && calls.length === before, "history restoration " + JSON.stringify(calls.slice(before)));
        review.click();
    }
    if (stage === "review") {
        // A delayed finalization must not unlock intake on the replacement job.
        let release;
        const held = new Promise(resolve => { release = resolve; });
        const provider = window.fetchWithEndpointFallback;
        window.fetchWithEndpointFallback = async (endpoint, options) => {
            if (endpoint.proxyUrl === path + "/finalize") return {ok: true, json: () => held};
            if (endpoint.proxyUrl === base) return json({id: "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", case_id: "7K3M-9QFX-2DPB"});
            if (endpoint.proxyUrl === base + "/bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb") {
                return json({id: "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", state: "succeeded", download_available: true, case_id: "7K3M-9QFX-2DPB"});
            }
            return provider(endpoint, options);
        };
        approve.click();
        field("deleteSupportBundleButton").click();
        await wait(() => field("supportBundleStatus").dataset.state === "deleted", "deleted");
        field("createSupportBundleButton").click();
        field("confirmCreateSupportBundleButton").click();
        await wait(() => download.dataset.available === "true", "recollected");
        release({id: job, case_id: caseId, workflow_state: "finalized"});
        download.click();
        await wait(() => downloads.length === 3, "replacement bytes");
        assert(await downloads[2] === "synthetic bytes " + base + "/bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb/download" &&
            field("checkSupportIntakeButton").disabled && clear() && approve.disabled, "stale finalization");
        return;
    }
    approve.click();
    await wait(() => !field("checkSupportIntakeButton").disabled, "approval");
    assert(!encryption.checked && field("encryptSupportBundleButton").disabled, "independent encryption");
    if (stage === "approved") return;
    await wait(() => !field("supportEncryptionPanel").classList.contains("d-none"), "active policy");
    blocked(encryption, field("encryptSupportBundleButton"));
    encryption.click();
    field("encryptSupportBundleButton").click();
    const cipher = field("downloadEncryptedSupportBundleButton");
    await wait(() => !cipher.classList.contains("d-none"), "encryption");
    if (stage === "encrypted") return;
    cipher.click();
    await wait(() => downloads.length === 3, "ciphertext");
    {
        field("downloadSupportReceiptButton").click();
        await wait(() => !direct.disabled, "receipt");
        blocked(direct, field("sendSupportPair"));
        direct.click();
        if (!issue) {
            assert(pin.type === "password" && !pin.disabled, "masked PIN");
            for (const value of ["", "12345", "1234567", "１２３４５６", "12345x"]) {
                pin.value = value;
                pin.dispatchEvent(new Event("input"));
                assert(field("sendSupportPair").disabled, "invalid PIN");
            }
            pin.value = "012345";
            direct.click();
            assert(!pin.value && pin.disabled, "consent withdrawal");
            direct.click();
            pin.value = "012345";
            window.dispatchEvent(new Event("pageshow"));
            assert(!pin.value && !direct.checked, "restoration");
            direct.click();
            pin.value = "012345";
            pin.dispatchEvent(new Event("input"));
        }
        field("sendSupportPair").click();
        field("sendSupportPair").click();
        const expected = stage === "denied" ?
            (issue ? "Issue upload unavailable" : "Invitation unavailable") : "Both hashes matched";
        await wait(() => field("supportDirectStatus").textContent.includes(expected), expected);
        assert(calls.filter(url => url.endsWith("/submit")).length === 1, "single submission");
        assert(!pin.value, "PIN cleared");
    }
}

module.exports = {consentScenario};
