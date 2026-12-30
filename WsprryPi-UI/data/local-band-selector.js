// Pi-local settings. A draft never operates hardware.
(() => {
    const field = key => document.getElementById("selector-" + key);
    const root = document.getElementById("local-band-selector");
    if (!root) return;
    const configPath = window.WSPRRYPI_PATHS?.configPath || "/config";
    const path = configPath + "/band-selector";
    let timer, formDeferred = false, formTag, submittedTag;
    let circuitDirty = false, retry = false, awaitingActivation = false;
    const hostTag = () => window.DeviceCatalogUi?.hostRevision;
    const expanderSelected = () => value("route") === "i2c";
    const methodChanged = () => saved && value("route") !== saved.band_selector.route;
    function cancelTimer() {
        clearTimeout(timer);
        timer = null;
    }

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
    const amp = field("amp");
    const inputs = root.querySelectorAll("input,select,button:not(#selector-reload)");
    const lockInputs = locked => { for (const input of inputs) input.disabled = locked; };
    lockInputs(true);
    const value = key => field(key).value;
    const number = key => value(key) === "" ? null : Number(value(key));
    const boundPtt = () => [saved?.status.active?.route, saved?.band_selector.route, value("route")].includes("i2c");
    const feedback = message => { field("feedback").textContent = message; };
    function updateRoute() {
        const bound = boundPtt();
        const ordinary = document.getElementById("use_amp")?.closest(".row");
        if (ordinary) { ordinary.hidden = expanderSelected(); ordinary.inert = bound; }
        if (ordinary && !recoveryEditor && ordinary.nextElementSibling !== amp) ordinary.after(amp);
        amp.hidden = !expanderSelected();
        field("save").hidden = !expanderSelected();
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
        if ((blocked || !eligible() || selectorConflict) && timer) {
            cancelTimer();
            retry = true;
            feedback("Method change paused. Retry when editing is available.");
        }
        field("retry").hidden = !retry || expanderSelected() || selectorConflict || locked;
        field("reload").hidden = !(selectorConflict || retry || blocked || circuitDirty || methodChanged() || attempted);
        lockInputs(locked || selectorConflict);
        // First-run setup owns these rows before the local selector is available.
        document.getElementById("native-band-table").disabled = !window.ConfigurationRecovery?.initializing &&
            (locked || (value("route") === "native" && methodChanged()));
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
        field("unassigned").checked = draft.binary[band] == null;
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
    let defaultIdle;
    function showAddresses(address) {
        const base = value("chip") === "pcf8574a" ? 0x38 : 0x20;
        const picker = field("address");
        picker.replaceChildren(new Option("Select an address", ""));
        for (let n = base; n < base + 8; ++n)
            picker.add(new Option("0x" + n.toString(16).toUpperCase(), String(n)));
        picker.value = address ?? "";
    }
    function populate(data) {
        cancelTimer();
        retry = circuitDirty = awaitingActivation = false;
        saved = data;
        draft = structuredClone(data.band_selector);
        for (const key of ["route","mode","board","chip","between_jobs",...numbers]) field(key).value = draft[key] ?? "";
        defaultIdle = draft.idle == null;
        if (defaultIdle) field("idle").value = draft.inversion_mask;
        showAddresses(draft.address);
        const adapter = String(draft.adapter?.identity ?? draft.adapter?.bus ?? "");
        const picker = field("adapter");
        picker.replaceChildren(new Option("Select an adapter", ""));
        const buses = window.WSPRRYPI_PLATFORM?.i2cBuses || [];
        for (const bus of buses) {
            const label = "I2C " + bus.Number + (bus.Name ? " — " + bus.Name : "");
            if (bus.Identity) picker.add(new Option(label + " (stable identity)", bus.Identity));
            picker.add(new Option(label + (bus.Identity ? " (numeric bus)" : ""), String(bus.Number)));
        }
        if (adapter && ![...picker.options].some(option => option.value === adapter))
            picker.add(new Option("Saved adapter (unavailable) — " + adapter, adapter));
        picker.value = adapter;
        field("speed").value = draft.speed?.hz ?? "";
        field("ptt-enabled").checked = data.ptt.enabled;
        field("ptt-pin").value = data.ptt.pin;
        field("ptt-polarity").checked = data.ptt.active_high;
        field("band").replaceChildren(...Object.keys(draft.simple).sort((a,b) => parseFloat(b)*(b.endsWith("cm")?.01:1) - parseFloat(a)*(a.endsWith("cm")?.01:1)).map(b => new Option(b,b)));
        renderStatus(data);
        budget(); displayBand(); updateRoute();
    }
    function renderStatus(data) {
        // Native rows autosave through the ordinary form with its own revision.
        // Keep the selector draft pinned without stranding the rows after an autosave.
        selectorConflict = saved.revision !== data.revision;
        // Discarding a draft must restore the latest observed hold, not the
        // hold that happened to be present when the editor first loaded.
        if (!selectorConflict) saved = data;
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
    async function configTag() {
        if (recoveryEditor) return null;
        const response = await fetch(configPath, {cache:"no-store",credentials:"same-origin",redirect:"error",signal:AbortSignal.timeout(5000)});
        const tag = response.headers.get("ETag");
        if (!response.ok || !tag) throw Error("Cannot verify the current Setup revision.");
        return tag;
    }
    // Read the form ETag before selector readback. A later external write must
    // never advance the ordinary form to an unreviewed revision.
    function acceptSave(data, tag) {
        if (tag && submittedTag === hostTag()) window.DeviceCatalogUi?.setHostRevision(tag);
        if (!recoveryEditor && (data.band_selector.route === "i2c" || saved.band_selector.route === "i2c")) {
            setAmpPin(data.ptt.pin);
            document.getElementById("amp_active_high").checked = data.ptt.active_high;
            setUseAmp(data.ptt.enabled);
        }
        attempted = null;
        formTag = null;
        populate(data);
        if (active(data)) feedback("Band selection saved and active.");
        else {
            retry = awaitingActivation = true;
            feedback("Settings saved but not active. " + (data.status.output.fault || "Check output status before retrying."));
            syncControls();
        }
    }
    // Only follow a form write acknowledged in this tab, with the same selector.
    async function followFormSave(data, id) {
        if (!saved || data.revision === saved.revision || !formTag || formTag !== hostTag() ||
            !same(data.band_selector,saved.band_selector) || attempted || recoveryEditor) return;
        const tag = await configTag();
        if (generation !== id || tag !== formTag || tag !== hostTag() || !eligible()) return;
        if (!same(saved.ptt,data.ptt) && (boundPtt() || circuitDirty)) return;
        if (!same(saved.ptt,data.ptt)) {
            field("ptt-enabled").checked = data.ptt.enabled;
            field("ptt-pin").value = data.ptt.pin;
            field("ptt-polarity").checked = data.ptt.active_high;
        }
        saved = {...saved,revision:data.revision,ptt:data.ptt};
        formTag = null;
    }
    async function load(replace = true) {
        if (!eligible() || pending || (reading && (!replace || !saved))) return;
        const id = ++generation;
        reading = true;
        if (replace) {
            blocked = "Reading local band settings…";
            syncControls();
            feedback("");
        }
        try {
            const tag = attempted ? await configTag() : null;
            const data = await read();
            if (!replace && id === generation) {
                if (configAutosaveInFlight && saved && data.revision !== saved.revision && !data.edit_blocked) return;
                await followFormSave(data,id);
            }
            if (id !== generation || !eligible()) return;
            if (field("feedback").textContent === readFailure) feedback("");
            if (replace || !saved) {
                attempted = null;
                populate(data);
                feedback("");
            } else {
                if (attempted && matches(data,attempted) && (data.revision === attempted.expected_revision ||
                    (!matches(saved,attempted) && /^\d+$/.test(data.revision) && BigInt(data.revision) === BigInt(attempted.expected_revision) + 1n))) {
                    acceptSave(data,tag);
                    return;
                }
                if (awaitingActivation && saved.revision === data.revision && matches(data,saved) && active(data)) {
                    awaitingActivation = retry = false;
                    feedback("Band selection saved and active.");
                }
                renderStatus(data);
            }
        } catch (error) {
            if (id === generation && eligible()) {
                markStale("Cannot confirm local output status. Check the controller connection. Retrying automatically.");
                feedback(readFailure);
            }
        } finally { if (id === generation) reading = false; }
    }
    function request() {
        if (!expanderSelected()) {
            return {expected_revision:saved.revision,band_selector:{...saved.band_selector,route:value("route"),confirmation:null},ptt:saved.ptt};
        }
        const p = structuredClone(draft);
        for (const key of ["route","mode","chip","board","between_jobs"]) p[key] = value(key);
        for (const key of numbers) p[key] = number(key);
        const adapter = value("adapter").trim();
        p.adapter = adapter === "" ? null : /^\d+$/.test(adapter) ? {bus:Number(adapter)} : {identity:adapter};
        p.speed = number("speed") === null ? null : {hz:number("speed"), adapter:p.adapter, source:"declared"};
        const ptt = boundPtt() ? {enabled:field("ptt-enabled").checked,pin:number("ptt-pin"),active_high:field("ptt-polarity").checked} : saved.ptt;
        p.confirmation = Object.fromEntries([...bound.map(key => [key,p[key]]),["ptt",ptt]]);
        return {expected_revision:saved.revision, band_selector:p, ptt};
    }
    function queueMethod() {
        cancelTimer();
        retry = false;
        if (expanderSelected() || !methodChanged()) {
            feedback(expanderSelected() && methodChanged() ? "Apply settings to activate the expander." : "");
            return;
        }
        feedback("Waiting to save band selection…");
        timer = setTimeout(() => {
            timer = null;
            void save(false);
        },CONFIG_AUTOSAVE_DELAY_MS);
    }
    async function save(explicit) {
        if (!recoveryEditor && window.SetupTargets?.solarOwnsLocal) return;
        if (explicit !== expanderSelected()) return;
        if (!saved || !eligible() || pending || blocked || selectorConflict) return;
        if (!recoveryEditor && (configAutosaveInFlight || configAutosaveTimer)) {
            if (!explicit) queueMethod();
            else feedback("Wait for Setup to finish saving, then apply settings.");
            return;
        }
        if (!recoveryEditor && (configRevisionConflict || configAutosaveDirty || configAutosaveNetworkPaused)) {
            retry = true;
            feedback("Resolve pending Setup changes before saving band selection.");
            syncControls();
            return;
        }
        const invalid = explicit && [...inputs].filter(el => el.type === "number").find(el=>!el.closest("#selector-amp[hidden]") && !el.validity.valid);
        if (invalid) {
            const group = invalid.closest("details");
            if (!group) invalid.reportValidity();
            else if (group.hidden) feedback("Select I²C Expander to correct invalid entries, or reload saved settings.");
            else { group.open = true; invalid.reportValidity(); }
            return;
        }
        if (explicit && field("lead_ms").getAttribute("aria-invalid") === "true") {
            field("details").open = true;
            feedback(field("budget").textContent);
            field("release_ms").focus(); return;
        }
        const id = ++generation;
        reading = false;
        retry = false;
        pending = true;
        root.disabled = true;
        syncControls();
        feedback("Saving band selection…");
        try {
            const latest = await read();
            if (id !== generation || !eligible()) return;
            await followFormSave(latest,id);
            if (id !== generation || !eligible()) return;
            renderStatus(latest);
            if (blocked || selectorConflict) {
                retry = true;
                feedback("Band selection was not saved.");
                return;
            }
            submittedTag = hostTag();
            const before = await configTag();
            if (id !== generation || !eligible()) return;
            if (before && (before !== submittedTag || before !== hostTag()))
                throw Error("Setup changed elsewhere. Reload Setup before saving.");
            const data = request();
            attempted = data;
            const response = await fetch(path,{method:"POST",signal:AbortSignal.timeout(15000),credentials:"same-origin",redirect:"error",
                headers:{"Content-Type":"application/json"},body:JSON.stringify(data)});
            const result = await response.json();
            if (id !== generation || !eligible()) return;
            if (!response.ok) {
                attempted = null;
                if (response.status === 412) {
                    throw Error("Settings changed elsewhere. Your draft is preserved. Reload saved settings to review.");
                }
                throw Error(result.message || "Band selection save failed.");
            }
            const tag = await configTag();
            const current = await read();
            if (id !== generation || !eligible()) return;
            if (current.revision !== result.revision || !matches(current,data))
                throw Error("Activation is unconfirmed. Check saved and active settings.");
            acceptSave(current,tag);
        } catch (error) {
            if (id === generation && eligible()) {
                retry = true;
                markStale("Checking band selection after an unconfirmed save…");
                feedback(error.message);
            }
        } finally {
            pending = false; root.disabled = false; updateRoute();
            if (formDeferred) {
                formDeferred = false;
                scheduleAutosave();
            }
        }
    }
    amp.addEventListener("change", event => event.stopPropagation());
    amp.addEventListener("input", edit);
    root.addEventListener("input", edit);
    function edit(event) {
        event.stopPropagation();
        if (!draft) return;
        if (event.target !== field("band") && event.target !== field("route")) {
            feedback("Unapplied I²C changes.");
            awaitingActivation = false;
            circuitDirty = true;
            attempted = null;
            field("reload").hidden = false;
        }
        const id = event.target.id.slice("selector-".length);
        if (id === "adapter") field("speed").value = "";
        if (id === "idle") defaultIdle = false;
        if (id === "inversion_mask" && defaultIdle) field("idle").value = value(id);
        if (holds.includes(id)) budget();
    }
    root.addEventListener("change", event => {
        event.stopPropagation();
        if (!draft) return;
        const id = event.target.id;
        if (id === "selector-band" || id === "selector-mode") displayBand();
        if (id === "selector-route") {
            const route = value("route");
            if (circuitDirty && route !== "i2c") {
                if (!window.confirm("Discard unapplied I²C changes and switch methods?")) {
                    field("route").value = "i2c";
                    return;
                }
                populate(saved);
                field("route").value = route;
            }
            attempted = null;
            awaitingActivation = false;
            queueMethod();
            updateRoute();
        }
        if (id === "selector-chip") showAddresses(null);
        if (id === "selector-unassigned") {
            draft.binary[value("band")] = event.target.checked ? null : 0;
            displayBand();
        }
        if (id === "selector-board") updateRoute();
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
    field("reload").addEventListener("click",() => {
        if ((circuitDirty || methodChanged()) && !window.confirm("Discard unapplied changes and reload saved band selection?")) return;
        cancelTimer();
        void load(true);
    });
    field("save").addEventListener("click",() => save(true));
    field("retry").addEventListener("click",() => save(false));
    window.LocalBandSelector = {
        get saving() { return pending; },
        get unsaved() { return !!(pending || timer || circuitDirty || retry || selectorConflict || methodChanged()); },
        deferFormSave() { formDeferred = true; },
        formSaved(tag) { formTag = tag; },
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
                field("details").before(amp);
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
