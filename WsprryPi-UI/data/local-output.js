// SPDX-License-Identifier: MIT
// Local operator workflow. Direct configuration writes retain immediate abort semantics.
(function (root) {
    "use strict";
    const byId = id => root.document.getElementById(id);
    const url = suffix => (root.WSPRRYPI_PATHS?.sharedApiPath || "/api/control/v1") + "/host/" + suffix;
    let busy = false, parked = false, timer, observer, initialized = false;
    const canObserve = () => !parked && (!root.ControllerMode || root.ControllerMode.transmitter);
    const canChange = () => canObserve() && !root.PicoFirmwareSafety?.locked &&
        !root.ConfigurationRecovery?.active && !root.FleetOperation?.remote() && root.SetupTargets?.localSelected !== false;
    const canEnable = () => canChange() && !root.localOperationBlocked?.();
    function pauseStatus() {
        clearTimeout(timer);
        const previous = observer;
        observer = null;
        previous?.abort();
    }
    let previousRequest;
    function render(state) {
        if (typeof state.local_requested === "boolean" && previousRequest !== state.local_requested) {
            previousRequest = state.local_requested;
            root.LocalBandSelector?.refresh();
        }
        const panel = byId("local-output-control");
        if (!panel) return;
        const message = state.output_unknown ? "Local output is inhibited: output-off is unconfirmed. Reconcile before transmitting."
            : state.revocation_unavailable ? "Local output is inhibited: the saved output safety record is unavailable."
            : state.local_requested && !state.local_effective ? "Local Enable is saved; local output is waiting for safe admission."
            : "";
        panel.hidden = !message;
        byId("local-output-status").textContent = message;
        byId("local-output-recover").hidden = !state.output_unknown;
        byId("local-output-recover").disabled = busy;
    }
    async function readStatus() {
        if (!canObserve() || busy || observer) return;
        clearTimeout(timer);
        const request = new AbortController();
        observer = request;
        try {
            const response = await root.fetch(url("local-output"), {
                cache: "no-store", signal: AbortSignal.any([request.signal, AbortSignal.timeout(5000)])
            });
            if (!response.ok) throw new Error("Status unavailable");
            const data = await response.json();
            if (observer === request && canObserve()) render(data);
        } catch (_) {
            if (observer !== request || !canObserve()) return;
            const status = byId("local-output-status");
            if (status?.textContent && !status.textContent.startsWith("Last observation"))
                status.textContent = "Last observation (connection unavailable): " + status.textContent;
        } finally {
            if (observer === request) {
                observer = null;
                if (canObserve()) timer = setTimeout(readStatus, 3000);
            }
        }
    }
    function enable() {
        const result = root.jQuery.Deferred();
        if (!canEnable())
            return result.reject({status: 409, responseJSON: {message: "Local output is unavailable."}}, "error").promise();
        if (busy) return result.reject({status: 409, responseJSON: {message: "A local control action is already pending."}}, "error").promise();
        busy = true;
        pauseStatus();
        const hostEpoch = root.ControllerMode?.verificationEpoch;
        const targetEpoch = root.FleetOperation?.selectionEpoch;
        (async () => {
            const current = await root.fetch(url("config"), {cache: "no-store", signal: AbortSignal.timeout(5000)});
            if (!current.ok) throw new Error("Could not read the local configuration. Refresh before enabling.");
            const revision = current.headers.get("ETag");
            if (!revision || !canEnable() || hostEpoch !== root.ControllerMode?.verificationEpoch || targetEpoch !== root.FleetOperation?.selectionEpoch) throw new Error("Local settings could not be verified. Refresh before enabling.");
            const response = await root.fetch(url("local-output/enable"), {
                method: "POST", cache: "no-store", signal: AbortSignal.timeout(30000),
                headers: {"Content-Type": "application/json", "X-WsprryPico-Request": "1", "If-Match": revision},
                body: "{}"
            });
            const data = await response.json();
            if (!response.ok) throw new Error(response.status === 412
                ? "Local settings changed. Review them and select Enable again."
                : data.error?.message || data.error?.code || "Local Enable was not accepted.");
            const savedRevision = response.headers.get("ETag");
            if (canObserve()) render(data);
            result.resolve(data, "success", {getResponseHeader: name => name === "ETag" ? savedRevision : null});
        })().catch(error => result.reject({status: 409, responseJSON: {message: error.name === "TimeoutError"
            ? "Local Enable result is unconfirmed. Read status before retrying." : error.message}}, "error"))
            .finally(() => {
                busy = false;
                root.setTimeout(() => {
                    if (!canObserve()) return;
                    const trigger = byId("transmit");
                    if (trigger && !trigger.disabled && trigger.getClientRects().length) trigger.focus();
                    else {
                        const heading = [...root.document.querySelectorAll("h1,h2")].find(node => node.getClientRects().length);
                        if (heading) {heading.setAttribute("tabindex", "-1");heading.focus();}
                    }
                    readStatus();
                }, 0);
            });
        return result.promise();
    }
    async function recover() {
        if (busy || !canChange() || !root.confirm("Check that this Pi's output is off and clear the hold?")) return;
        busy = true;
        pauseStatus();
        const button = byId("local-output-recover");
        button.disabled = true;
        byId("local-output-status").textContent = "Reconciling local output…";
        try {
            const response = await root.fetch(url("local-output/recover"), {method: "POST", cache: "no-store",
                signal: AbortSignal.timeout(30000), headers: {"Content-Type": "application/json", "X-WsprryPico-Request": "1"},
                body: JSON.stringify({confirmed: true})});
            const data = await response.json();
            if (canObserve()) render(data);
            if (!response.ok) throw new Error(data.error?.message || "Output-off is still unconfirmed.");
        } catch (error) {
            if (canObserve()) {
                byId("local-output-control").hidden = false;
                byId("local-output-status").textContent = error.message;
            }
        } finally {
            busy = false;
            button.disabled = false;
            if (canObserve()) timer = root.setTimeout(readStatus, 3000);
        }
    }
    function init() {
        if (!byId("local-output-control")) return;
        initialized = true;
        byId("local-output-recover").addEventListener("click", recover);
        readStatus();
        root.addEventListener("pagehide", () => {parked = true; pauseStatus();});
        root.addEventListener("pageshow", event => {
            if (event.persisted) {
                parked = false;
                void readStatus();
            }
        });
    }
    root.addEventListener("wsprry-host-status", () => {
        if (!canObserve()) pauseStatus();
        else if (initialized) void readStatus();
    });
    root.LocalOutput = {enable};
    function start() {
        if (root.ControllerMode) root.ControllerMode.onTransmitter(init);
        else init();
    }
    if (root.document.readyState === "loading") root.document.addEventListener("DOMContentLoaded", start); else start();
})(window);
