// SPDX-License-Identifier: MIT
// Native form bindings for the local recovery client. Only intentional field
// edits enter its draft. Backend-managed settings remain in the original candidate.
(function (root) {
    "use strict";
    const node = id => document.getElementById(id);
    const form = node("wsprform");
    if (!form) return;
    const fields = {
        Operation: {"Use LED":"use_led", "LED Pin":"ledDropdownButton", "Use Shutdown":"use_shutdown",
            "Shutdown Button":"shutdownDropdownButton", "Use Amp":"use_amp", "Amp Pin":"ampDropdownButton",
            "Amp Pin Active High":"amp_active_high", "Transmit Backend":"transmit_backend"},
        WSPR: {"Call Sign":"callsign", "Grid Square":"gridsquare", "TX Power":"dbm", Frequency:"frequencies",
            "Frequency Profile":"frequency_profile", "Planner Preference":"planner_preference", "Use Random Offset":"useoffset"},
        CW: {Message:"qrss_message", "Base Frequency":"qrss_frequency", "Shift Hz":"fsk_offset", "Dot Seconds":"dot_length",
            "Intra Element Gap":"cw_intra_element_gap", "Inter Character Gap":"cw_inter_character_gap", "Inter Word Gap":"cw_inter_word_gap",
            "DFCW Intra Element Gap":"dfcw_intra_element_gap", "DFCW Inter Character Gap":"dfcw_inter_character_gap",
            "DFCW Inter Word Gap":"dfcw_inter_word_gap", "Start Minute":"tx_start_minute", "Start Second":"tx_start_second", "Repeat Minutes":"tx_repeat_every"},
        GPIO: {"Transmit Pin":"tx_pin", "Power Level":"gpio-power-range", "RP1 Drive mA":"rp1_gpio_drive_ma",
            "Frequency Residual PPM":"gpio_frequency_residual_ppm", "Manual PPM":"gpio_manual_ppm",
            "Use System Clock Frequency Estimate":"use_system_clock_frequency_estimate", "Use Direct PPS Calibration":"use_direct_pps_calibration"},
        Si5351: {"Power Level":"si5351-power-range","Reference Source":"si5351_reference_source","Reference Frequency":"si5351_reference_frequency",
            "Crystal Load Capacitance":"si5351_crystal_load_capacitance","I2C Bus":"si5351_i2c_bus","I2C Address":"si5351_i2c_address"},
        Calibration: {PPM:"ppm"}
    };
    const bindings = new Map(), invalid = new Map(), nativeControls = new Set();
    let client, current, output, synthesizer, backend, editedInvalid = false, validation = "";
    const pins = new Set(["ledDropdownButton","shutdownDropdownButton","ampDropdownButton"]);
    const tabs = ["radio-tab","transmitter-hardware-tab","pi-hardware-tab"];
    const gpioBackend = () => output === "gpio" ? "gpio" : ["rp1-neutral","rp1-missing","rp1-inhibited","rp1-unconfirmed"].includes(output) ? "rp1-gpclk" : null;
    function showMode(mode) {
        const wspr = mode === "WSPR";
        node("wspr_mode").checked = wspr;
        node("qrss_mode").checked = !wspr && ["QRSS","DFCW","FSKCW"].includes(mode);
        form.querySelectorAll('[name="qrss_type"]').forEach(field => {field.checked = field.value === mode;});
        if (!wspr) {
            for (const field of [node("callsign"), node("gridsquare")]) {
                if (invalid.has(field)) continue;
                field.setCustomValidity("");
                clearFieldValidationState(field);
            }
        }
        node("wspr_config").hidden = !wspr;
        node("qrss_config").hidden = !node("qrss_mode").checked;
        if (node("qrss_mode").checked) syncSelectedCwModeControls();
    }
    const pinField = node("tx_pin");
    const pinHint = node("tx-pin-hint");
    const ordinaryHint = pinHint.textContent;
    const placeholder = new Option("Select a pin…", "");
    placeholder.disabled = true;
    function releasePin() {
        if (!placeholder.parentElement) return;
        placeholder.remove();
        pinField.removeAttribute("aria-required");
        pinHint.textContent = ordinaryHint;
    }
    function backendDisplay() {
        backend = client.draft.Operation["Transmit Backend"];
        if (current.validation === "initialization" && backend === "rp1-gpclk") {
            if (!placeholder.parentElement) pinField.prepend(placeholder);
            if (client.needsInitialPin) pinField.value = "";
            pinField.setAttribute("aria-required", "true");
            pinHint.textContent = "Choose GPIO4 or GPIO20 to match your wiring. Transmission stays off.";
        } else releasePin();
        const supported = backend === gpioBackend() || backend === "si5351" && synthesizer;
        root.ConfigurationRecovery.driverHelp(node("rp1DriverHelp"), output, backend === "si5351");
        const hint = node("backendPlatformHint");
        const messages = {
            "rp1-inhibited":"Onboard output is inhibited.",
            "rp1-unsupported":"This build has no RP1 output support."};
        const savedName = typeof backend === "string" ? backend : "unknown";
        const status = messages[output];
        hint.textContent = supported ? status || "" :
            "Saved output (" + savedName + ") is unavailable. " + (gpioBackend() || synthesizer ?
                "Choose an available output to change it." : "No alternative output has been verified.");
        node("transmit_backend").checked = backend === "si5351";
        node("transmit_gpio").checked = backend === "gpio" || backend === "rp1-gpclk";
        if (supported && backend !== "si5351" && !synthesizer)
            hint.textContent += " Si5351 is unavailable in this build.";
        if (backend === "si5351" && !gpioBackend())
            hint.textContent += " GPIO output is unavailable on this system.";
        hint.hidden = !hint.textContent;
        node("gpio-backend-panel").hidden = backend !== gpioBackend();
        node("si5351-backend-panel").hidden = backend !== "si5351" || !synthesizer;
        node("legacy-gpio-power-group").hidden = backend !== "gpio";
        node("rp1-gpio-drive-group").hidden = backend !== "rp1-gpclk";
        node("si5351-crystal-load-group").hidden = node("si5351_reference_source").value !== "crystal";
        node("si5351-bus-hint").textContent = "The saved adapter is retained. Discovery is available after setup.";
        node("si5351-address-hint").textContent = "The saved address is retained. Discovery is available after setup.";
    }
    function signalValidation(mode) {
        if (mode === "WSPR") {
            if (["callsign","gridsquare"].some(id => {
                const field = node(id);
                setIdentityValidity(field);
                if (field.validity.customError) setFieldValidationState(field,false);
                return field.validity.customError;
            })) return "Enter the station call sign and grid locator.";
            if (!validateFrequencies()) return node("frequencies").validationMessage || "Enter valid WSPR frequencies.";
            clearFieldValidationState(node("frequencies"));
            return "";
        }
        const message = node("qrss_message");
        const timing = currentCwDurationConstraint();
        const problem = cwMessageOrdinaryValidation(message.value).message || (timing.overLimit ? cwDurationPolicyDetail(timing) : "");
        message.setCustomValidity(problem);
        if (problem) setFieldValidationState(message,false);
        else clearFieldValidationState(message);
        return problem;
    }
    function checkCandidate() {
        const draft = client.draft;
        const unresolved = [];
        for (const [section,fields] of Object.entries(draft)) {
            for (const [key,value] of Object.entries(fields)) {
                if (value?.state === "unavailable") unresolved.push(section + " · " + key);
            }
        }
        if (unresolved.length) validation = "Resolve unavailable settings before saving: " + unresolved.join(", ") + ".";
        else if (backend !== current.draft.Operation["Transmit Backend"] && backend !== gpioBackend() && !(backend === "si5351" && synthesizer))
            validation = "The selected output is unavailable. Choose an available output before saving.";
        else if (client.needsInitialPin)
            validation = "On the Transmitter tab, choose GPIO4 or GPIO20 under Transmit Pin" +
                (synthesizer ? ", or select Si5351." : ".");
        else if (draft.Operation.Transmit !== false || draft.Operation["Enable on Boot"] !== "Never")
            validation = "Initial setup requires transmission and automatic startup to be off.";
        else if (draft.Operation["Use LED"] && draft.Operation["LED Pin"] < 0 || draft.Operation["Use Shutdown"] && draft.Operation["Shutdown Button"] < 0)
            validation = "Choose a pin for each enabled Device I/O control.";
        else if (!validateBandGpioFields() || !validateGpioConflictFields() || !validateAmpControlFields())
            validation = "Review pin assignments on Device I/O before saving.";
        else validation = signalValidation(draft.Operation.Mode);
    }
    function allowed(item) {
        if (tabs.includes(item.id)) return item === node(item.id);
        if (!nativeControls.has(item)) return false;
        if (!root.ConfigurationRecovery.initialEditable) return false;
        if (item.id === "transmit_backend") return !!synthesizer;
        if (item.id === "transmit_gpio") return !!gpioBackend() && output !== "rp1-missing" && output !== "rp1-inhibited";
        if (["si5351_i2c_bus","si5351_i2c_address"].includes(item.id)) return false;
        const toggle = {ledDropdownButton:"use_led",shutdownDropdownButton:"use_shutdown",ampDropdownButton:"use_amp",amp_active_high:"use_amp"};
        const parent = item.closest(".dropdown-menu")?.getAttribute("aria-labelledby");
        if (parent && pins.has(parent)) return node(toggle[parent]).checked;
        if (toggle[item.id]) return node(toggle[item.id]).checked;
        if (item.closest("#gpio-backend-panel") && node("gpio-backend-panel").hidden ||
            item.closest("#si5351-backend-panel") && node("si5351-backend-panel").hidden) return false;
        if (item.id === "use_direct_pps_calibration" && backend !== "rp1-gpclk") return false;
        if (item.name === "cw_speed" || item.name === "cw_spacing") return node("qrss_mode").checked;
        if (item.id === "dot_length") return node("cw_speed_advanced").checked;
        if (item.closest(".cw-shared-gap-control,.dfcw-gap-control")) return node("cw_spacing_advanced").checked;
        if (item.id === "fsk_offset" && node("mode_qrss").checked) return false;
        if (item.matches(".band-preference-custom,.band-preference-preset,.band-preference-clear")) return !item.hidden;
        if (item.matches(".band-preference-mode")) return true;
        if (item.id === "band-gpio-enabled-all" || item.id === "band-gpio-active-high-all") return true;
        if (item.matches(".band-gpio-input,.band-gpio-active-high")) return item.closest("tr").querySelector(".band-gpio-enabled").checked;
        return bindings.has(item) || item.matches('[name="mode_toggle"],[name="qrss_type"],.band-gpio-enabled');
    }
    // A late catalog updates choices in place. Rebuilding rows would replace
    // the focused input and lose partially entered custom frequencies.
    function refreshPresets() {
        for (const row of form.querySelectorAll("#band-preferences-body tr")) {
            const band = row.dataset.band, select = row.querySelector(".band-preference-preset");
            const saved = currentWsprBandPreferences[band], presets = bandPreferencePresets(band);
            select.replaceChildren(...presets.map(entry => new Option(entry.preset + " — " +
                formatBandPreferenceFrequency(entry.dial_frequency_hz),entry.preset)));
            if (typeof saved === "string") {
                if (!presets.some(entry => entry.preset === saved)) {
                    const option = new Option(saved + " (saved)",saved);
                    option.disabled = true;select.add(option);
                }
                select.value = saved;
            }
            row.querySelector('.band-preference-mode option[value="preset"]').disabled = !presets.length;
        }
        refreshBandPreferenceRows();
    }
    function hydrate(owner, onboard, si5351) {
        client = owner; output = onboard; synthesizer = si5351;
        const next = client.current;
        if (current && next.revision === current.revision && next.binding?.boot_id === current.binding?.boot_id &&
            next.binding?.device_id === current.binding?.device_id) {backendDisplay();checkCandidate();return;}
        current = next;
        bindings.clear();invalid.clear();editedInvalid = false;
        const draft = client.draft;
        for (const [section, keys] of Object.entries(fields)) {
            for (const [key,id] of Object.entries(keys)) {
                const field = node(id);
                if (!field || !Object.hasOwn(draft[section] || {},key)) continue;
                const value = draft[section][key];
                const rule = root.WsprryControl.controllerPiConfigurationField(section,key);
                const numeric = [rule,...(rule.anyOf || [])].some(option => ["integer","number"].includes(option.type));
                bindings.set(field,{section,key,numeric});
                field.setCustomValidity("");
                clearFieldValidationState(field);
                if (value?.state === "unavailable") {invalid.set(field,key + " needs a valid value.");field.value = "";continue;}
                if (pins.has(id)) setDropdownButtonPin(id,value,"Select GPIO",true);
                else if (id === "transmit_backend") continue;
                else if (field.type === "checkbox") field.checked = value;
                else {
                    if (field.tagName === "SELECT" && !Array.from(field.options).some(option => option.value === String(value))) {
                        field.add(new Option(String(value) + " (saved)",String(value)));
                    }
                    if (field.type === "range") populateDriveLevel(id,value,id === "gpio-power-range" ? renderGpioPowerLabel : renderSi5351PowerLabel);
                    else field.value = value;
                }
            }
        }
        currentWsprBandPreferences = draft.WSPR["Band Preferences"]?.state === "unavailable" ? {} : structuredClone(draft.WSPR["Band Preferences"]);
        renderBandPreferenceRows();
        for (const row of form.querySelectorAll("#bandGpioTable tr[data-band]")) {
            const value = draft["Band GPIO"][row.dataset.band];
            if (!value || value.state === "unavailable") continue;
            row.querySelector(".band-gpio-enabled").checked = value.Enabled;
            row.querySelector(".band-gpio-input").value = value.GPIO < 0 ? "" : String(value.GPIO);
            row.querySelector(".band-gpio-active-high").checked = value["Active High"];
        }
        refreshPresets();
        nativeControls.clear();
        for (const field of form.querySelectorAll("button,input,select,textarea")) nativeControls.add(field);
        syncBandGpioColumnHeaderStates();
        showMode(draft.Operation.Mode);
        backendDisplay();
        renderGpioPowerLabel();renderSi5351PowerLabel();
        checkCandidate();
    }
    function editTimingPreset(item) {
        const mode = selectedConfigMode(), group = CwTimingState.activeGroup(mode);
        const state = readCwTimingStateFromDom();
        if (item.name === "cw_speed") {
            cwSpeedSelectionOverride = item.value;
            if (item.value !== "Advanced") {
                const duration = CwTimingState.applySpeed(state,item.value).dotSeconds;
                client.set("CW","Dot Seconds",duration);node("dot_length").value = duration;invalid.delete(node("dot_length"));
            }
        } else {
            cwSpacingSelectionOverride[group] = item.value;
            if (item.value === "Standard") {
                const standard = CwTimingState.applySpacing(state,mode,item.value)[group];
                cwTimingFieldIds(group).forEach((id,index) => {
                    const field = node(id), value = standard[["intraElement","interCharacter","interWord"][index]];
                    client.set("CW",bindings.get(field).key,value);field.value = value;invalid.delete(field);
                });
            }
        }
        syncCwTimingControls();
    }

    function editBandPreference(item) {
        const row = item.closest("tr"), band = row.dataset.band, mode = row.querySelector(".band-preference-mode");
        if (item.matches(".band-preference-clear")) mode.value = "default";
        if (item === mode || item.matches(".band-preference-clear")) refreshBandPreferenceRows();
        const value = {...currentWsprBandPreferences};
        if (mode.value === "default") delete value[band];
        else if (mode.value === "preset") value[band] = row.querySelector(".band-preference-preset").value;
        else {
            const custom = row.querySelector(".band-preference-custom");custom.hidden = false;
            if (!/^[1-9]\d*$/.test(custom.value)) throw Error("Enter a positive whole-number dial frequency.");
            value[band] = Number(custom.value);
        }
        client.set("WSPR","Band Preferences",value);
        currentWsprBandPreferences = value;
        refreshBandPreferenceRows();
        for (const field of row.querySelectorAll("select,input,button")) invalid.delete(field);
    }

    function editBandGpio(item) {
        const band = item.dataset.band;
        const row = item.closest("tr");
        const original = client.draft["Band GPIO"][band];
        const value = original.state === "unavailable" ? {Enabled:false,GPIO:-1,"Active High":false} : {...original};
        const enabled = row.querySelector(".band-gpio-enabled");
        if (item === enabled || invalid.has(enabled)) value.Enabled = enabled.checked;
        if (item.matches(".band-gpio-input")) value.GPIO = item.value === "" ? -1 : Number(item.value);
        if (item.matches(".band-gpio-active-high")) value["Active High"] = item.checked;
        if (value.Enabled && value.GPIO < 0) throw Error("Select a GPIO pin for " + band + ".");
        client.set("Band GPIO",band,value);
        for (const field of row.querySelectorAll("select,input")) invalid.delete(field);
    }

    function editField(item, pin) {
        const field = pin ? node(pin) : item.id === "transmit_gpio" ? node("transmit_backend") : item;
        const binding = bindings.get(field);
        if (!binding) return;
        const {section,key} = binding;
        let value = field.value;
        field.setCustomValidity("");
        if (pin) {value = item.dataset.val ? Number(item.dataset.val.replace("GPIO","")) : -1; setDropdownButtonPin(pin,value,"Select GPIO",true);}
        else if (field.id === "transmit_backend") value = field.checked ? "si5351" : gpioBackend();
        else if (field.type === "checkbox") value = field.checked;
        else if (field.id === "qrss_frequency") value = parseFrequencyWithOptionalUnits(value);
        else if (binding.numeric) value = value.trim() === "" ? NaN : Number(value);
        if (["callsign","gridsquare"].includes(field.id)) setIdentityValidity(field);
        if (field.id === "frequencies") validateFrequencies();
        if (field.id === "qrss_message") field.setCustomValidity(cwMessageOrdinaryValidation(value).message);
        if (field.id === "gpio_manual_ppm" && isSubnormalPpm(value)) throw Error("Enter zero or a measured Fallback PPM value.");
        if (field.id === "qrss_frequency") validateCwBaseFrequency();
        if (field.id === "fsk_offset") validateCwShiftHz();
        if (!field.validity.valid || typeof value === "number" && !Number.isFinite(value)) throw Error(field.validationMessage || "Enter a valid value.");
        client.set(section,key,value);
        invalid.delete(field);
        if (["transmit_backend","si5351_reference_source"].includes(field.id)) backendDisplay();
        if (field.type === "range") {
            delete field.dataset.invalidDriveLevel;
            if (field.id === "gpio-power-range") renderGpioPowerLabel();
            else renderSi5351PowerLabel();
        }
    }

    function edit(event) {
        if (!root.ConfigurationRecovery?.active) return;
        // Reverification may withdraw native ownership between input and change.
        if (!root.ConfigurationRecovery.initializing) {
            if (event.type === "submit") event.preventDefault();
            event.stopImmediatePropagation();
            return;
        }
        const item = event.target;
        if (!form.contains(item)) return;
        if (event.type === "submit") {event.preventDefault();event.stopImmediatePropagation();return;}
        const pin = item.closest(".dropdown-menu")?.getAttribute("aria-labelledby");
        if (event.type === "click" && !(pin && pins.has(pin)) && !item.matches(".band-preference-clear")) return;
        event.stopImmediatePropagation();
        if (!allowed(item) || !root.ConfigurationRecovery.initialEditable) return;
        try {
            if (item.name === "mode_toggle" || item.name === "qrss_type") {
                const mode = item.id === "wspr_mode" ? "WSPR" : item.name === "qrss_type" ? item.value :
                    form.querySelector('[name="qrss_type"]:checked')?.value || "QRSS";
                client.set("Operation","Mode",mode);showMode(mode);
            } else if (item.name === "cw_speed" || item.name === "cw_spacing") {
                editTimingPreset(item);
            } else if (item.closest("#band-preferences-body")) {
                editBandPreference(item);
            } else if (item.id === "band-gpio-enabled-all" || item.id === "band-gpio-active-high-all") {
                const isEnable = item.id === "band-gpio-enabled-all";
                const column = form.querySelectorAll(isEnable ? ".band-gpio-enabled" : ".band-gpio-active-high");
                for (const field of column) {
                    field.checked = item.checked;
                    try {editBandGpio(field);}
                    catch (error) {invalid.set(field,error.message);}
                }
                syncBandGpioColumnHeaderStates();
            } else if (item.dataset.band && item.closest("#bandGpioTable")) {
                editBandGpio(item);
                syncBandGpioColumnHeaderStates();
            } else {
                editField(item,pin);
            }
            invalid.delete(item);
        } catch (error) {
            invalid.set(item,error.code ? "Review this value before saving." : error.message);
        }
        editedInvalid = invalid.size > 0;
        if (invalid.has(item)) setFieldValidationState(item,false);
        else clearFieldValidationState(item);
        checkCandidate();
        root.ConfigurationRecovery.render();
        root.ConfigurationRecovery.scheduleInitialAutosave();
    }
    for (const name of ["input","change","click","submit"]) form.addEventListener(name,edit,true);
    root.NativeStationSetup = {hydrate,releasePin,allowed,refreshPresets,get invalid(){return invalid.size > 0 || !!validation;},
        get error(){return invalid.values().next().value || validation;},get invalidEdit(){return editedInvalid;}};
})(window);
