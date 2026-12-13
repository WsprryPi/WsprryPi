// SPDX-License-Identifier: MIT
(function (root) {
    "use strict";

    const identity = value => typeof value === "string" && /^[0-9a-f]{32}$/.test(value);

    function status(value) {
        if (!value || typeof value !== "object" || Array.isArray(value)) return null;
        if (value.role === "transmitter" && Object.keys(value).length === 1) return {role: value.role};
        if (Object.keys(value).length !== 5 || value.role !== "controller-only" ||
            typeof value.controller_ready !== "boolean" || !identity(value.device_id) ||
            value.local_output !== null || value.local_transmission_available !== false) return null;
        return value;
    }

    if (typeof module !== "undefined" && module.exports) module.exports = {status};
    if (!root.document) return;

    let current = null;
    let versionForDisplay = null;
    let verificationEpoch = 0;
    let phase = "checking";
    let timer, checking, parked;
    let failedChecks = 0;
    const interval = 5000;
    const budget = 45000;
    const key = "wsprrypi.host-check:" + (root.WSPRRYPI_PATHS?.versionPath || "/version");
    let started, tick, generation = 0;
    function sharedStart() {
        try {
            const value = Number(root.localStorage.getItem(key));
            if (Number.isSafeInteger(value) && value > 0 && value <= Date.now()) return value;
        } catch { /* Storage unavailable. Retain the in-page deadline. */ }
        return started;
    }
    function waiting() {
        return phase === "unavailable" || phase === "interrupted" ||
            (phase === "verified" && active() && !current.controller_ready);
    }
    function progress() {
        if (started == null || !waiting()) return;
        const elapsed = Math.max(0, Date.now() - started);
        const clock = node("hostCheckClock");
        if (clock) clock.textContent = Math.floor(Math.min(budget, elapsed) / 1000) + " s / " + budget / 1000 + " s";
        const details = node("controllerOnlyNotice")?.querySelector(".page-warning__message");
        const message = elapsed >= budget
            ? "Connection timed out. Check " + failedChecks + " could not verify the station. Retry when ready."
            : available() ? "The controller is starting. Checking again automatically."
            : "Connection attempt " + failedChecks + " failed. Retrying automatically. Device controls are paused.";
        if (details && details.textContent !== message) details.textContent = message;
        if (elapsed >= budget) {
            clearTimeout(timer);
            clearInterval(tick);
        }
    }
    const transmitterActions = new Set();
    const node = id => root.document.getElementById(id);
    const active = () => current?.role === "controller-only";
    const available = () => phase === "verified";
    const transmitter = () => current?.role === "transmitter" && available();

    function render() {
        const notice = node("controllerOnlyNotice");
        if (!notice) return;
        root.document.documentElement.dataset.hostRole = active() ? "controller-only" : transmitter() ? "transmitter" : "unknown";
        const retry = node("hostRoleRetry");
        const restoreFocus = retry === root.document.activeElement;
        notice.hidden = transmitter();
        node("hostRoleTitle").textContent = active() ? "Controller host" : "Wsprry Pi connection";
        const clock = node("hostCheckClock");
        if (clock) clock.hidden = !waiting();
        const text = phase === "invalid" ? "The host returned an invalid response. Check the service, then retry."
            : phase === "changed" ? "The host identity or role changed. Reload this page before managing devices."
            : phase === "unauthorized" ? "This browser is not authorized to verify the host. Check network access, then retry."
            : (phase === "unavailable" || phase === "interrupted") ? "Host status could not be verified. Retrying automatically. Device controls are paused."
            : !current ? "Checking the host before enabling controls."
            : active() && !current.controller_ready ? "The controller is starting. Device management is unavailable."
            : "";
        const details = notice.querySelector(".page-warning__message");
        details.hidden = !text;
        details.textContent = text;
        const host = node("controllerHostIdentity");
        host.hidden = !active();
        host.textContent = active() ? "Controller ID " + current.device_id : "";
        retry.hidden = !waiting() && !["invalid", "unauthorized"].includes(phase);
        progress();
        notice.classList.toggle("alert-warning", !retry.hidden);
        notice.classList.toggle("alert-info", retry.hidden);
        if (restoreFocus && retry.hidden) root.document.getElementById("main-content")?.focus({preventScroll: true});
        for (const panel of root.document.querySelectorAll("[data-verified-host]")) panel.inert = root.ControllerMode.blocked;
        root.syncMachinePowerControls?.();
        root.SetupTargets?.render?.();
        root.FleetOperation?.refresh?.();
        root.TargetOperation?.render?.();
        root.DeviceCatalogUi?.refreshControls?.();
    }

    function publish(nextPhase, next = current) {
        if (phase === "changed") return;
        if (next && current && (current.role !== next.role || current.device_id !== next.device_id)) {
            nextPhase = "changed";
            next = current;
        }
        if (nextPhase !== "verified") versionForDisplay = null;
        if (phase === nextPhase && current?.controller_ready === next?.controller_ready && current?.role === next?.role) {
            if (transmitter()) root.retryPendingOperationReading?.();
            return;
        }
        if (transmitter() && nextPhase !== "verified") verificationEpoch++;
        phase = nextPhase;
        current = next;
        render();
        root.dispatchEvent(new Event("wsprry-host-status"));
        if (transmitter()) {
            for (const action of transmitterActions) action();
            transmitterActions.clear();
        } else if (active()) {
            transmitterActions.clear();
        }
    }

    function connectionFailure() {
        // Only a previously verified transmitter can supply a read-only Setup view.
        // An authoritative refusal or invalid document ends that continuity.
        publish(transmitter() || phase === "interrupted" ? "interrupted" : "unavailable");
    }

    function refresh(automatic = false) {
        if (phase === "changed" || parked) return;
        if (checking) return checking;
        const request = generation;
        const until = automatic && waiting() && started != null ? started + budget : Infinity;
        if (Date.now() >= until) return progress();
        clearTimeout(timer);
        const retry = node("hostRoleRetry");
        if (retry && !retry.hidden) {
            retry.textContent = "Checking connection…";
            retry.setAttribute("aria-busy", "true");
        }
        checking = Promise.resolve().then(async () => {
            try {
                const response = await root.fetch(root.WSPRRYPI_PATHS?.versionPath || "/version", {
                    credentials: "same-origin", redirect: "error", cache: "no-store", signal: AbortSignal.timeout(Math.max(1, Math.min(interval, until - Date.now())))
                });
                if (parked || request !== generation || Date.now() >= until) return;
                if (!response.ok) {
                    if ([408, 429, 500, 502, 503, 504].includes(response.status)) connectionFailure();
                    else publish([401, 403].includes(response.status) ? "unauthorized" : "invalid");
                    return;
                }
                const data = await response.json().catch(() => null);
                if (parked || request !== generation || Date.now() >= until) return;
                const next = status(data?.host_status);
                if (next) {
                    versionForDisplay = data;
                    publish("verified", next);
                }
                else publish("invalid");
            } catch (_) {
                if (!parked && request === generation) connectionFailure();
            } finally {
                if (request !== generation) return;
                checking = null;
                if (retry) {
                    retry.textContent = "Retry connection";
                    retry.removeAttribute("aria-busy");
                }
                clearInterval(tick);
                if (waiting()) {
                    failedChecks++;
                    started = sharedStart() ?? Date.now();
                    try { root.localStorage.setItem(key, String(started)); } catch { /* in-page only */ }
                    const remaining = budget - (Date.now() - started);
                    if (remaining > 0) {
                        timer = root.setTimeout(() => void refresh(true), Math.min(interval, remaining));
                        tick = root.setInterval(progress, 1000);
                    }
                    progress();
                } else if (phase === "verified") {
                    failedChecks = 0;
                    started = undefined;
                    try {
                        if (root.localStorage.getItem(key) != null) root.localStorage.removeItem(key);
                    } catch { /* in-page only */ }
                    timer = root.setTimeout(refresh, interval);
                }
            }
        });
        return checking;
    }

    root.ControllerMode = Object.freeze({
        get verificationEpoch() { return verificationEpoch; },
        get versionForDisplay() { return versionForDisplay; },
        get active() { return active(); },
        get available() { return available(); },
        get transmitter() { return transmitter(); },
        get transmitterInterrupted() { return phase === "interrupted"; },
        get deviceId() { return active() ? current.device_id : null; },
        get ready() { return active() && available() && current.controller_ready; },
        get blocked() { return !available() || active() && !current.controller_ready; },
        onTransmitter(action) {
            if (transmitter()) action();
            else if (!active()) transmitterActions.add(action);
        },
        render,
        refresh
    });
    root.document.addEventListener("DOMContentLoaded", () => {
        node("hostRoleRetry")?.addEventListener("click", () => refresh());
        void refresh();
    });
    root.addEventListener("pagehide", () => {parked = true; generation++; checking = null; clearTimeout(timer); clearInterval(tick);});
    root.addEventListener("pageshow", event => {if (event.persisted) {parked = false; void refresh();}});
})(typeof window === "undefined" ? globalThis : window);
