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
    const eligible = () => recoveryEditor || (window.SetupTargets?.localWritable === true &&
        !window.PicoFirmwareSafety?.locked && !window.ConfigurationRecovery?.active);
    let saved, draft, pending = false, reading = false;
    const notice = field("save-notice");
    const dismissalKey = "wsprrypi.bandSelector.saveNoticeDismissed";
    if (notice) {
        try {
            notice.hidden = window.localStorage.getItem(dismissalKey) === "true";
        } catch {
            notice.hidden = false;
        }
        field("dismiss-notice").addEventListener("click", () => {
            notice.hidden = true;
            try {
                window.localStorage.setItem(dismissalKey, "true");
            } catch { /* The dismissal still applies to this page. */ }
            const route = field("route");
            const next = route.matches(":disabled") ? root.querySelector("legend") : route;
            next.focus({preventScroll:true});
        });
    }
    const inputs = root.querySelectorAll("input,select,button:not(#selector-reload, #selector-dismiss-notice)");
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
        if (value("route") === "i2c") field("details").open = true;
        field("save").disabled = !eligible() || !saved || pending;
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
        const out = data.status.output, active = data.status.active_route;
        const labels = {i2c:"I²C expander", native:"Native Band GPIO", manual:"Manual selection"};
        const alert = field("inhibited");
        alert.hidden = !(data.status.restart_required || out.fault);
        alert.textContent = alert.hidden ? "" : "Local transmission inhibited. " +
            (data.status.restart_required ? "Restart WsprryPi to activate the saved settings. " : "") + (out.fault || "");
        const differences = field("differences");
        differences.replaceChildren();
        const actual = data.status.active;
        if (actual) {
            const display = item => typeof item === "object" ? JSON.stringify(item) : String(item);
            for (const key of [...Object.keys(draft).filter(k=>k!=="confirmation"),"ptt"]) {
                const before = key === "ptt" ? data.status.active_ptt : actual[key];
                const after = key === "ptt" ? data.ptt : draft[key];
                if (display(before) === display(after)) continue;
                const dt=document.createElement("dt"), dd=document.createElement("dd");
                dt.textContent=key.replaceAll("_"," ");
                dd.textContent="Saved: "+display(after)+" · Active: "+display(before);
                differences.append(dt,dd);
            }
        }
        field("active").querySelector("summary").textContent = "Compare saved and active settings";
        field("active").hidden = !differences.children.length;
        field("status").textContent = "Saved route: " + labels[draft.route] + ". Active route: " + (labels[active] || "unknown") + "." +
            (active === "i2c" ? " Intended pattern: " + (out.intended_pattern ?? "unknown") +
                ". Last written byte: " + (out.last_written_byte ?? "unknown") +
                ". Commanded state: " + (out.commanded_state_known ? "known." : "unknown.") +
                (out.ptt_configured === false ? " No Pi Amp Control output is configured." : "") +
                (out.cleanup_pending ? " Cleanup pending." : "") : "");
        lockInputs(false);
        budget(); displayBand(); updateRoute();
    }
    function markStale() {
        if (!saved) return;
        const alert = field("inhibited");
        alert.hidden = false;
        alert.textContent = "Last observation. Current output and restart status are unknown. Reload saved settings to check.";
        field("active").querySelector("summary").textContent = "Last observed saved and active settings";
        field("status").textContent = "Last observation is stale. Reload to check the current output state.";
    }
    async function load() {
        if (!eligible() || reading || pending) return;
        reading = true;
        feedback("Reading local band settings…");
        try {
            const response = await fetch(path,{cache:"no-store",credentials:"same-origin",redirect:"error"});
            if (!response.ok) throw Error("Local band settings are unavailable.");
            const data = await response.json();
            if (eligible()) { populate(data); feedback(""); }
        } catch (error) {
            markStale();
            feedback(error.message);
        }
        finally { reading = false; }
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
        if (!saved || !eligible() || pending) return;
        const invalid = [...root.querySelectorAll("input[type=number]")].find(el=>!el.validity.valid);
        if (invalid) { invalid.closest("details").open = true; invalid.reportValidity(); return; }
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
        pending = true;
        root.disabled = true;
        feedback("Saving band selection…");
        try {
            const response = await fetch(path,{method:"POST",credentials:"same-origin",redirect:"error",
                headers:{"Content-Type":"application/json"},body:JSON.stringify(data)});
            const result = await response.json();
            if (!response.ok) throw Error(response.status === 412 ? "Settings changed elsewhere. Your draft is preserved. Reload saved settings to review." : result.message);
            const read = await fetch(path,{cache:"no-store",credentials:"same-origin",redirect:"error"});
            if (!read.ok) throw Error("Save outcome is uncertain. Reload saved settings to verify.");
            const current = await read.json();
            if (current.revision !== result.revision) throw Error("Saved settings changed again. Reload to review.");
            populate(current); feedback("Band selection saved.");
        } catch (error) { markStale(); feedback(error.message); }
        finally { pending = false; root.disabled = false; updateRoute(); }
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
    field("reload").addEventListener("click",load);
    field("save").addEventListener("click",save);
    window.LocalBandSelector = {
        async openOutputRecovery(panel) {
            if (recoveryEditor || !panel || !window.ConfigurationRecovery?.active) return;
            // The local owner permits this read only for its held selector.
            // Storage and ordinary configuration recovery keep the editor closed.
            try {
                const response = await fetch(path,{cache:"no-store",credentials:"same-origin",redirect:"error"});
                if (!response.ok) return;
                const data = await response.json();
                if (recoveryEditor || data.status.active_route !== "i2c" || !data.status.output.fault) return;
                recoveryEditor = true;
                panel.prepend(root);
                populate(data);
                field("reload").disabled = false;
            } catch (_) { /* General recovery remains available. */ }
        },
        refresh() {
            if (!eligible()) return;
            if (saved) field("save").disabled = pending;
            else if (document.getElementById("pi-hardware-tab")?.classList.contains("active")) void load();
        },
        get savedPtt() { return saved && boundPtt() ? saved.ptt : null; },
        get nativeTableActive() { return !saved || saved.band_selector.route === "native"; }
    };
    document.getElementById("pi-hardware-tab")?.addEventListener("shown.bs.tab", () => window.LocalBandSelector.refresh());
})();
