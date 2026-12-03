// SPDX-License-Identifier: MIT
(function (root) {
    "use strict";
    const el = id => root.document.getElementById(id), text = (id, value) => {const n = el(id);if (n.textContent !== value) n.textContent = value;};
    let selectionEpoch = 0;
    function render() {
        const selector = el("operationDevice");
        if (!selector) return;
        const target = root.TargetOperation?.selected;
        {
            const options = [{id: "", label: root.ControllerMode?.active ? "Controller (no local output)" : "This Pi (controller)"}];
            options.push(...(root.TargetOperation?.options() || []));
            if (target && !options.some(o => o.id === 'target:'+target.target.device_id)) options.push({id:'target:'+target.target.device_id,label:target.target.name+' (unavailable)'});
            const next = options.map(o => [o.id, o.label]);
            if (JSON.stringify([...selector.options].map(o => [o.value, o.textContent])) !== JSON.stringify(next)) {
                selector.replaceChildren(...options.map(o => {const n = root.document.createElement("option");n.value = o.id;n.textContent = o.label;return n;}));
            }
            selector.value = target ? 'target:'+target.target.device_id : "";
            el("operationDeviceField").hidden = options.length === 1 && !root.ControllerMode?.active;
        }
        const hostBlocked = root.ControllerMode?.blocked === true;
        selector.disabled = hostBlocked || !!root.TargetOperation?.busy;
        const remote = !!target;
        const noLocalOutput = root.ControllerMode?.active === true;
        root.renderLastOperationObservation?.(remote || noLocalOutput);
        el("operationLocalView").hidden = remote || noLocalOutput;el("operationLocalView").inert = remote || noLocalOutput;
        root.document.body.classList.toggle("fleet-remote-selected", remote || noLocalOutput);
        const controllerView = el("operationControllerView");
        if (controllerView) {
            controllerView.hidden = !noLocalOutput || remote;
            const inventory = root.TargetOperation?.inventoryState;
            text("operationControllerHeading", hostBlocked ? "Device management unavailable"
                : inventory === "loading" ? "Checking for managed devices"
                : inventory === "unavailable" ? "Device list unavailable"
                : root.TargetOperation?.options().length ? "Select a device" : "No managed devices");
            text("operationControllerDetail", inventory === "unavailable" ? "Refresh status to check for managed devices again."
                : hostBlocked || inventory === "loading" ? ""
                : root.TargetOperation?.options().length ? "Select a managed device above to read its status."
                : "Add a Pico in Setup or pair a Pi in Maintenance.");
            controllerView.setAttribute("aria-busy", String(!hostBlocked && inventory === "loading"));
        }
        for (const label of root.document.querySelectorAll(".times-wrapper .time-label")) {
            const original = label.dataset.localLabel || label.textContent;label.dataset.localLabel = original;
            label.textContent = remote || noLocalOutput ? "Controller " + original : original;
        }
    }
    function choose() {
        if (root.ControllerMode?.blocked || root.TargetOperation?.busy) { render(); return; }
        const value = el("operationDevice").value;
        ++selectionEpoch;
        if (value.startsWith("target:")) void root.TargetOperation.select(value.slice(7));
        else root.TargetOperation?.leave();
        render();
    }
    function init() {
        if (!el("operationDevice")) return;
        el("operationDevice").addEventListener("change", choose);
        el("operationControllerRefresh")?.addEventListener("click", () => root.TargetOperation?.refresh());
        render();
    }
    root.FleetOperation = {
        get selectionEpoch() { return selectionEpoch; },
        remote: () => !!root.TargetOperation?.selected,
        refresh: render
    };
    if (root.document.readyState === "loading") root.document.addEventListener("DOMContentLoaded", init); else init();
})(window);
