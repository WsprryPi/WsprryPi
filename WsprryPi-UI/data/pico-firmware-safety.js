// SPDX-License-Identifier: MIT
(function(root) {
    "use strict";
    if (!root.document) return;
    let maintenance = null, localPending = false, timer = null, closed = false, polling = false, setupLock;
    let maintenanceEpoch = 0;
    const held = new Map();
    let observer;
    function rememberEditorState(records) {
        for (const {type, target} of records) {
            if (type === "attributes" && held.has(target)) {
                held.set(target, target.disabled);
            }
        }
    }
    const safeIds = new Set(["pico-firmware-read", "pico-firmware-recover", "fleet-refresh", "updateCheckToggle", "aboutCheckNow", "updateCheckToggleBtn", "updateCheckNowBtn", "hostRoleRetry"]);
    function allowed(control) {
        if(control.closest('#backupRestore')) {
            // Independent maintenance remains reachable through backend loss.
            // Its own protected owner validates capture, restore, and review;
            // these controls cannot dispatch Pico firmware or output commands.
            held.delete(control);return true;
        }
        if(control.closest('#controllerAccess')) {
            // Pairing/removal has its own protected host owner and cannot
            // dispatch Pico settings, firmware, or output work.
            held.delete(control);return true;
        }
        if(root.ConfigurationRecovery?.active && (control.closest('#configurationRecoveryPanel') || root.ConfigurationRecovery.initialControl?.(control))) {
            // Native startup recovery has its own protected owner. Keep the
            // Pico hold intact without retaining/restoring its controls.
            held.delete(control);return true;
        }
        // Only the two preference actions are safe during an update check.
        // The shared confirmation button can dispatch hardware actions.
        if ((control.id === "confirmCancelBtn" || control.id === "disableUpdateChecks") &&
            control.closest("#confirmModal")?.dataset?.updateCheckActive === "true") {
            if (held.has(control)) {
                control.disabled = held.get(control);
                held.delete(control);
            }
            return true;
        }
        // The shared dialog can also confirm machine actions. Only this use
        // navigates to a new UI build or dismisses the refresh prompt.
        if ((control.id === "confirmActionBtn" || control.id === "confirmCancelBtn") &&
            root.document.getElementById("confirmActionBtn")?.classList.contains("ui-refresh-action")) {
            if (held.has(control)) {
                control.disabled = held.get(control);
                held.delete(control);
            }
            return true;
        }
        return safeIds.has(control.id) || !!control.closest("nav") ||
            control.matches('[role="tab"], [data-bs-toggle="tab"], .navbar-toggler, .btn-close');
    }
    function locked() { return maintenance !== false || localPending; }
    function render() {
        // A pending editor request can settle during the hold, including in
        // the same task that releases it, before the observer callback runs.
        rememberEditorState(observer?.takeRecords?.() || []);
        const active = locked();
        const banner = root.document.getElementById("pico-firmware-safety");
        if (banner) {
            banner.hidden = !active || root.ConfigurationRecovery?.active === true ||
                !!root.ControllerMode && !root.ControllerMode.transmitter;
            banner.classList?.toggle("alert-info", maintenance !== true && !localPending);
            banner.classList?.toggle("alert-warning", maintenance === true || localPending);
            const text = active ? maintenance === true || localPending
                ? "Pico firmware maintenance is active. Settings, device selection, transmission, reboot and shutdown are disabled. Use Pico firmware over USB to continue or recover the update."
                : "Checking controller status before enabling changes." : "";
            const message = banner.querySelector('.page-warning__message');
            if (message && message.textContent !== text) message.textContent = text;
        }
        if (active) {
            root.document.querySelectorAll("button, input, select, textarea").forEach(control => {
                if (allowed(control)) return;
                if (!held.has(control)) held.set(control, control.disabled);
                if (!control.disabled) control.disabled = true;
            });
            // These synchronous disabled writes belong to the guard itself.
            observer?.takeRecords?.();
        } else if (held.size) {
            for (const [control, disabled] of held) control.disabled = disabled;
            held.clear();
            root.DeviceCatalogUi?.refreshControls?.();
            root.syncBackendPanelVisibility?.();
            root.syncBackendControlAvailability?.();
            root.syncTransmitAvailabilityUi?.();
            root.syncMachinePowerControls?.();
            root.ControllerMode?.render?.();
            // Owners that include the hold in their own eligibility checks
            // must recompute it. Restoring their last DOM value alone would
            // retain a temporary lock after pending work has settled.
            root.PiTargetEditors?.refreshControls?.();
            root.SchedulingEditor?.refreshControls?.();
            root.InsightsSetup?.refreshControls?.();
            root.refreshOperationControlsAfterMaintenance?.();
        }
        if (setupLock !== active) {setupLock = active;root.SetupTargets?.render?.();}
    }
    async function poll() {
        if (polling || closed || root.ControllerMode && !root.ControllerMode.transmitter) return;
        if(root.ConfigurationRecovery?.active) {
            clearTimeout(timer);render();timer = root.setTimeout(poll,1500);return;
        }
        polling = true;
        const requestEpoch = root.ControllerMode?.verificationEpoch;
        const holdEpoch = maintenanceEpoch;
        clearTimeout(timer);
        try {
            const response = await root.fetch((root.WSPRRYPI_PATHS?.sharedApiPath || "/api/control/v1") + "/status",
                {cache:"no-store", signal:AbortSignal.timeout(5000)});
            if (!response.ok) throw Error("Status unavailable");
            const status = await response.json();
            if ((!root.ControllerMode || root.ControllerMode.transmitter) && requestEpoch === root.ControllerMode?.verificationEpoch &&
                typeof status.host?.firmware_maintenance === "boolean" && (status.host.firmware_maintenance || holdEpoch === maintenanceEpoch)) {
                maintenance = status.host.firmware_maintenance;
            }
        } catch (_) { /* Retain a known hold when a status read fails. */ }
        polling = false;
        render();
        if (!closed && !root.ControllerMode?.active) timer = root.setTimeout(poll, 1500);
    }
    root.PicoFirmwareSafety = {
        render,
        get locked() { return locked(); },
        begin() { maintenanceEpoch++; localPending = true; render(); },
        observeFirmware(state) {
            if (!state) return;
            localPending = state.maintenance === true || (state.running === true && state.operation !== "plan");
            // A selected member cannot clear another member's global hold.
            // Only the host-wide status poll releases a known maintenance state.
            if (state.maintenance === true) {maintenanceEpoch++; maintenance = true;}
            render();
        }
    };
    function init() {
        render();
        // Keep the editor's latest requested state, then enforce the hold.
        observer = new root.MutationObserver(records => {
            if (!locked()) return;
            rememberEditorState(records || []);
            render();
        });
        observer.observe(root.document.body,
            {subtree:true, childList:true, attributes:true, attributeFilter:["disabled"]});
        for (const type of ["click", "input", "change", "submit"]) root.document.addEventListener(type, event => {
            // Submit targets the form, including implicit submission without
            // a submitter. Apply the exemption to the form's own context.
            const control = event.target.closest?.(type === "submit" ? "form" : "button, input, select, textarea");
            if (locked() && control && !allowed(control)) {
                event.preventDefault(); event.stopImmediatePropagation();
            }
        }, true);
        root.addEventListener("pagehide", () => { closed = true; clearTimeout(timer); });
        root.addEventListener("pageshow", () => { closed = false; void poll(); });
        const hostChanged = () => {
            if (root.ControllerMode?.active) {
                clearTimeout(timer);
                maintenance = false;
                render();
            } else {
                if (root.ControllerMode?.blocked && !root.ControllerMode.transmitterInterrupted && maintenance !== true) maintenance = null;
                render();
                void poll();
            }
        };
        root.addEventListener("wsprry-host-status", hostChanged);
        hostChanged();
    }
    if (root.document.readyState === "loading") root.document.addEventListener("DOMContentLoaded", init);
    else init();
})(typeof window === "undefined" ? globalThis : window);
