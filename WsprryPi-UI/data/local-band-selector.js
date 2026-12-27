// Pi-local settings. A draft never operates hardware.
(() => {
    const field = key => document.getElementById("selector-" + key);
    const root = document.getElementById("local-band-selector");
    if (!root) return;
    const path = (window.WSPRRYPI_PATHS?.configPath || "/config") + "/band-selector";
    const holds = ["release_ms", "dwell_ms", "settle_ms", "lead_ms", "tail_ms"];
    const numbers = ["address", "inversion_mask", "idle", "intermediate", ...holds];
    const bound = ["board", "chip", "mapping", "adapter", "address", "speed", "inversion_mask", "idle", "intermediate", ...holds];
    let recoveryEditor = false;
    const eligible = () => !window.PicoFirmwareSafety?.locked && (recoveryEditor
        ? window.ConfigurationRecovery?.active === true
        : window.SetupTargets?.localWritable === true && !window.ConfigurationRecovery?.active);
    let saved, draft, pending = false, reading = false;
    let blocked = "Reading local band settings…", generation = 0;
    let attempted = null;
    let selectorConflict = false;
    const readFailure = "Local band settings are unavailable.";
    const same = (left,right) => {
        if (left === right) return true;
        if (!left || !right || typeof left !== "object" || typeof right !== "object") return false;
        const keys = Object.keys(left);
        return keys.length === Object.keys(right).length && keys.every(key => same(left[key],right[key]));
    };
    const matches = (data,req) => same(data.band_selector,req.band_selector) && same(data.ptt,req.ptt);
    const active = data => !data.status.activation_held && !data.status.restart_required &&
        !data.status.output.fault && same(data.band_selector,data.status.active) && same(data.ptt,data.status.active_ptt);
    const inputs = root.querySelectorAll("input,select,button:not(#selector-reload)");
    const lockInputs = locked => { for (const input of inputs) input.disabled = locked; };
    lockInputs(true);
    const value = key => field(key).value;
    const number = key => value(key) === "" ? null : field(key).valueAsNumber;
    const boundPtt = () => [saved?.status.active?.route, saved?.band_selector.route, value("route")].includes("i2c");
    const feedback = message => { field("feedback").textContent = message; };
    function updateRoute() {
        const bound = boundPtt();
        const ordinary = document.getElementById("use_amp")?.closest(".row");
        if (ordinary) { ordinary.hidden = bound; ordinary.inert = bound; }
        field("amp").hidden = !bound;
        for (const label of root.querySelectorAll("[data-relay-channel]")) label.hidden = value("board") !== "relay";
        document.getElementById("native-band-table").hidden = value("route") !== "native";
        const expander = value("route") === "i2c";
        field("details").hidden = !expander;
        field("assignments").hidden = !expander;
        if (expander) field("details").open = true;
        syncControls();
    }
    function syncControls() {
        const locked = !eligible() || !saved || pending || Boolean(blocked);
        lockInputs(locked || selectorConflict);
        // First-run setup owns these rows before the local selector is available.
        document.getElementById("native-band-table").disabled = !window.ConfigurationRecovery?.initializing && locked;
        // This picker only inspects assignments in the current draft.
        field("band").disabled = !saved || !eligible() || pending;
        const lockNotice = field("edit-lock");
        const message = blocked === "Disable transmissions to edit band selection."
            ? "These settings can only be edited when transmissions are disabled."
            : blocked || (selectorConflict ? "Settings changed elsewhere. Reload saved settings to review." : "");
        if (lockNotice.textContent !== message) lockNotice.textContent = message;
        lockNotice.hidden = !message;
    }
    function displayBand() {
        const band = value("band"), simple = value("mode") === "simple";
        field("simple-row").hidden = !simple;
        field("binary-row").hidden = simple;
        field("bits").classList.toggle("d-none", simple);
        field("channel").value = draft.simple[band] ?? "";
        field("byte").value = draft.binary[band] ?? "";
        for (const bit of root.querySelectorAll("[data-bit]"))
            bit.checked = Boolean((draft.binary[band] || 0) & (1 << Number(bit.dataset.bit)));
    }
    function budget() {
        const sum = holds.slice(0,4).reduce((n,key) => n + (number(key) || 0), 0);
        field("budget").textContent = sum > 1500 ? "Preparation budget: " + (sum+500) + " ms. Release, dwell, settling, and lead exceed 1,500 ms."
            : "Preparation budget: " + (sum + 500) + " ms, including 500 ms for writes and dispatch.";
        for (const key of holds.slice(0,4)) {
            field(key).setAttribute("aria-invalid",String(sum>1500));
            field(key).setAttribute("aria-describedby","selector-budget");
        }
        field("budget").classList.toggle("text-danger-emphasis", sum > 1500);
    }
    function populate(data) {
        saved = data;
        draft = structuredClone(data.band_selector);
        for (const key of ["route","mode","board","chip","between_jobs",...numbers]) field(key).value = draft[key] ?? "";
        field("adapter").value = draft.adapter?.identity ?? draft.adapter?.bus ?? "";
        field("adapters").replaceChildren(...(window.WSPRRYPI_PLATFORM?.i2cBuses || []).map(bus =>
            new Option(bus.Name, bus.Identity || String(bus.Number))));
        field("speed").value = draft.speed?.hz ?? "";
        field("ptt-enabled").checked = data.ptt.enabled;
        field("ptt-pin").value = data.ptt.pin;
        field("ptt-polarity").checked = data.ptt.active_high;
        field("band").replaceChildren(...Object.keys(draft.simple).sort((a,b) => parseFloat(b)*(b.endsWith("cm")?.01:1) - parseFloat(a)*(a.endsWith("cm")?.01:1)).map(b => new Option(b,b)));
        field("confirm-idle").checked = field("confirm-timing").checked = Boolean(draft.confirmation);
        renderStatus(data);
        budget(); displayBand(); updateRoute();
    }
    function renderStatus(data) {
        // Native rows autosave through the ordinary form with its own revision.
        // Keep the selector draft pinned without stranding the rows after an autosave.
        selectorConflict = saved.revision !== data.revision;
        blocked = typeof data.edit_blocked === "string" ? data.edit_blocked : "Local output status is unknown.";
        if (!blocked && selectorConflict && data.band_selector.route !== saved.band_selector.route)
            blocked = "Filter selection method changed elsewhere. Reload saved settings to review.";
        const out = data.status.output, active = data.status.active_route;
        const labels = {i2c:"I²C Expander", native:"Native Band GPIO", manual:"Manual Selection"};
        const alert = field("inhibited");
        const restart = "Restart WsprryPi to resolve the existing output hold.";
        alert.hidden = !(data.status.restart_required || data.status.startup_output_recovery || out.fault);
        alert.textContent = alert.hidden ? "" : "Local transmission inhibited. " +
            (data.status.restart_required && blocked !== restart ? restart + " " : "") +
            (data.status.startup_output_recovery ? "Startup output recovery is active. " : "") + (out.fault || "");
        const differences = field("differences");
        differences.replaceChildren();
        const actual = data.status.active;
        if (actual) {
            const display = item => typeof item === "object" ? JSON.stringify(item) : String(item);
            for (const key of [...Object.keys(data.band_selector).filter(k=>k!=="confirmation"),"ptt"]) {
                const before = key === "ptt" ? data.status.active_ptt : actual[key];
                const after = key === "ptt" ? data.ptt : data.band_selector[key];
                if (display(before) === display(after)) continue;
                const dt=document.createElement("dt"), dd=document.createElement("dd");
                dt.textContent=key.replaceAll("_"," ");
                dd.textContent="Saved: "+display(after)+" · Active: "+display(before);
                differences.append(dt,dd);
            }
        }
        field("active").querySelector("summary").textContent = "Compare Saved and Active Settings";
        field("active").hidden = !differences.children.length;
        field("status").textContent = "Saved route: " + labels[data.band_selector.route] + ". Active route: " + (labels[active] || "unknown") + "." +
            (active === "i2c" ? " Intended pattern: " + (out.intended_pattern ?? "unknown") +
                ". Last written byte: " + (out.last_written_byte ?? "unknown") +
                ". Commanded state: " + (out.commanded_state_known ? "known." : "unknown.") +
                (out.ptt_configured === false ? " No Pi Amp Control output is configured." : "") +
                (out.cleanup_pending ? " Cleanup pending." : "") : "");
        syncControls();
    }
    function markStale(message) {
        blocked = message;
        syncControls();
        if (!saved) return;
        const alert = field("inhibited");
        alert.hidden = false;
        alert.textContent = "Last observation. Current output and restart status are unknown.";
        field("active").querySelector("summary").textContent = "Last Observed Saved and Active Settings";
        field("status").textContent = "Waiting for current output status.";
    }
    async function read() {
        const response = await fetch(path,{cache:"no-store",credentials:"same-origin",redirect:"error",signal:AbortSignal.timeout(5000)});
        if (!response.ok) throw Error("Local band settings are unavailable.");
        return response.json();
    }
    async function load(replace = true) {
        if (!eligible() || pending || reading) return;
        const id = ++generation;
        reading = true;
        if (replace) feedback("Reading local band settings…");
        try {
            const data = await read();
            if (id !== generation || !eligible()) return;
            if (field("feedback").textContent === readFailure) feedback("");
            if (replace || !saved) {
                populate(data);
                attempted = null;
                feedback("");
            } else {
                if (attempted && matches(data,attempted) && (data.revision === attempted.expected_revision ||
                    (/^\d+$/.test(data.revision) && BigInt(data.revision) === BigInt(attempted.expected_revision) + 1n))) {
                    saved = {...data};
                    if (active(data)) {
                        feedback("Band selection saved and active.");
                        attempted = null;
                    } else feedback(data.status.output.fault || "Settings saved. Retry activation when local output is idle.");
                }
                renderStatus(data);
            }
        } catch (error) {
            if (id === generation && eligible()) { markStale("Cannot confirm local output status. Check the controller connection. Retrying automatically."); feedback(readFailure); }
        } finally { if (id === generation) reading = false; }
    }
    function request() {
        const p = structuredClone(draft);
        for (const key of ["route","mode","chip","board","between_jobs"]) p[key] = value(key);
        for (const key of numbers) p[key] = number(key);
        const adapter = value("adapter").trim();
        p.adapter = adapter === "" ? null : /^\d+$/.test(adapter) ? {bus:Number(adapter)} : {identity:adapter};
        p.speed = number("speed") === null ? null : {hz:number("speed"), adapter:p.adapter, source:"declared"};
        const ptt = boundPtt() ? {enabled:field("ptt-enabled").checked,pin:number("ptt-pin"),active_high:field("ptt-polarity").checked} : saved.ptt;
        p.confirmation = null;
        if (field("confirm-idle").checked && field("confirm-timing").checked)
            p.confirmation = Object.fromEntries([...bound.map(key => [key,p[key]]),["ptt",ptt]]);
        return {expected_revision:saved.revision, band_selector:p, ptt};
    }
    async function save() {
        if (!saved || !eligible() || pending || blocked || selectorConflict) return;
        const invalid = [...root.querySelectorAll("input[type=number]")].find(el=>!el.closest("#selector-amp[hidden]") && !el.validity.valid);
        if (invalid) {
            const group = invalid.closest("details");
            if (!group) invalid.reportValidity();
            else if (group.hidden) feedback("Select I²C Expander to correct invalid entries, or reload saved settings.");
            else { group.open = true; invalid.reportValidity(); }
            return;
        }
        const data = request();
        if (data.band_selector.route === "i2c" && field("lead_ms").getAttribute("aria-invalid") === "true") {
            field("details").open = true;
            feedback(field("budget").textContent);
            field("release_ms").focus(); return;
        }
        if (data.band_selector.route === "i2c" && !data.band_selector.confirmation) {
            feedback("Confirm the idle outputs and timing before saving this circuit.");
            field("details").open = true; field("confirm-idle").focus(); return;
        }
        const id = ++generation;
        reading = false;
        attempted = data;
        pending = true;
        root.disabled = true;
        syncControls();
        feedback("Saving band selection…");
        try {
            const response = await fetch(path,{method:"POST",credentials:"same-origin",redirect:"error",
                headers:{"Content-Type":"application/json"},body:JSON.stringify(data)});
            const result = await response.json();
            if (id !== generation || !eligible()) return;
            if (!response.ok) {
                if (response.status === 412) {
                    attempted = null;
                    throw Error("Settings changed elsewhere. Your draft is preserved. Reload saved settings to review.");
                }
                throw Error(result.message || "Band selection save failed.");
            }
            const current = await read();
            if (id !== generation || !eligible()) return;
            if (current.revision !== result.revision || !matches(current,data) || !active(current))
                throw Error("Activation is unconfirmed. Check saved and active settings.");
            attempted = null;
            populate(current); feedback("Band selection saved and active.");
        } catch (error) {
            if (id === generation && eligible()) { markStale("Checking band selection after an unconfirmed save…"); feedback(error.message); }
        } finally {
            pending = false; root.disabled = false; updateRoute();
        }
    }
    root.addEventListener("input", event => {
        event.stopPropagation();
        if (!draft) return;
        const id = event.target.id.slice("selector-".length);
        if (bound.includes(id) || id.startsWith("ptt-")) {
            field("confirm-idle").checked = field("confirm-timing").checked = false;
            if (id === "adapter") field("speed").value = "";
        }
        if (id === "byte") {
            draft.binary[value("band")] = number("byte");
            for (const bit of root.querySelectorAll("[data-bit]"))
                bit.checked = Boolean((number("byte") || 0) & (1 << Number(bit.dataset.bit)));
        }
        if (holds.includes(id)) budget();
    });
    root.addEventListener("change", event => {
        event.stopPropagation();
        if (!draft) return;
        const id = event.target.id;
        if (id === "selector-band" || id === "selector-mode") displayBand();
        if (id === "selector-route" || id === "selector-board") updateRoute();
        if (id === "selector-channel") draft.simple[value("band")] = value("channel") === "" ? null : Number(value("channel"));
        if (event.target.hasAttribute("data-bit")) {
            draft.binary[value("band")] = [...root.querySelectorAll("[data-bit]:checked")].reduce((n,b) => n | 1 << Number(b.dataset.bit),0);
            displayBand();
        }
    });
    for (const button of root.querySelectorAll("[data-mask]")) button.addEventListener("click", () => {
        field("inversion_mask").value = button.dataset.mask;
        field("inversion_mask").dispatchEvent(new Event("input",{bubbles:true}));
    });
    field("reload").addEventListener("click",() => load(true));
    field("save").addEventListener("click",save);
    window.LocalBandSelector = {
        async openOutputRecovery(panel) {
            if (recoveryEditor || !panel || !window.ConfigurationRecovery?.active) return;
            // The local owner permits this read only for its held selector.
            // Storage and ordinary configuration recovery keep the editor closed.
            try {
                const response = await fetch(path,{cache:"no-store",credentials:"same-origin",redirect:"error",signal:AbortSignal.timeout(5000)});
                if (!response.ok) return;
                const data = await response.json();
                if (!window.ConfigurationRecovery?.active || recoveryEditor || !data.status.startup_output_recovery) return;
                recoveryEditor = true;
                panel.prepend(root);
                populate(data);
                field("reload").disabled = false;
            } catch (_) { /* General recovery remains available. */ }
        },
        refresh() {
            if (!eligible()) {
                ++generation; reading = false;
                blocked = window.PicoFirmwareSafety?.locked ? "Wait for the firmware update to finish."
                    : window.ConfigurationRecovery?.active ? "Finish configuration recovery to edit band selection."
                    : "Local settings are unavailable. Check the controller connection and select This Pi.";
                syncControls();
                return;
            }
            if (recoveryEditor || document.getElementById("pi-hardware-tab")?.classList.contains("active"))
                void load(false);
        },
        get savedPtt() { return saved && boundPtt() ? saved.ptt : null; },
        get nativeTableVisible() { return !!saved && value("route") === "native"; },
        get nativeTableActive() { return !saved || saved.band_selector.route === "native"; }
    };
    window.setInterval(() => { if (!document.hidden && eligible() && root.getClientRects().length) void load(false); }, 2000);
    document.getElementById("pi-hardware-tab")?.addEventListener("shown.bs.tab", () => window.LocalBandSelector.refresh());
})();
