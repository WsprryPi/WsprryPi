// SPDX-License-Identifier: MIT
(() => {
    if (typeof window === 'undefined' || !window.document) return;
    const node = id => document.getElementById(id);
    // Output recovery withholds ordinary firmware status. The read-only handback
    // check remains available. The backend guards both POSTs against firmware maintenance.
    const local = () => window.ControllerMode?.transmitter && window.SetupTargets?.localSelected;
    let epoch = 0, observing = false, busy = false, switchingOutput = false;
    let selectedPin = '';
    const current = id => id === epoch && observing && local();
    class RouteRefused extends Error {}
    async function request(body) {
        const options = {cache: 'no-store', headers: {Accept: 'application/json'},
            signal: AbortSignal.timeout(20000)};
        if (body) {
            options.method = 'POST';
            options.headers['Content-Type'] = 'application/json';
            options.body = JSON.stringify(body);
        }
        const response = await fetch((window.WSPRRYPI_PATHS?.rp1RoutePath || '/api/rp1-gpclk-route') + '/handback', options);
        const reply = await response.json();
        if (reply.ok === false || (response.status >= 400 && response.status < 500))
            throw new RouteRefused(reply.message || reply.error?.message || 'The station refused the route request.');
        if (!response.ok) throw new Error();
        return reply;
    }
    function display(available) {
        if (available) window.ConfigurationRecovery?.showSavedHandback();
        const backend = node('transmit_backend');
        if (window.ConfigurationRecovery?.externalSelectable) backend.disabled = busy || switchingOutput;
        window.SetupTargets?.render();
        window.ConfigurationRecovery?.render();
        node('configurationOutputHold').hidden = available;
        node('configPageTitle').textContent = available ? document.querySelector('#configTabs .active')?.textContent.trim() || 'Setup' : 'Transmitter output is blocked';
        const pin = node('tx_pin'), applyButton = node('rp1-route-apply');
        pin.value = selectedPin;
        pin.disabled = busy || switchingOutput || !available;
        applyButton.textContent = 'Apply route';
        applyButton.hidden = false;
        applyButton.disabled = pin.disabled || !selectedPin || !!window.isRp1RouteStatusModalActive?.();
        node('rp1-route-state').hidden = true;
    }
    async function apply() {
        const id = epoch, route = 'GPIO' + selectedPin;
        if (!current(id) || busy || node('gpio-backend-panel').hidden || window.isRp1RouteStatusModalActive?.() || !['GPIO4','GPIO20'].includes(route)) return;
        busy = true;
        display(true);
        const result = node('tx-pin-error');
        result.textContent = '';
        try {
            const plan = await request({operation:'recovery-preflight', route, generation:0});
            if (!current(id)) return;
            if (!plan.preflightValidated || plan.requested !== route || !Number.isSafeInteger(plan.generation))
                throw new Error();
            const progress = window.startRp1RouteSwitchProgress(route);
            try {
                const reply = await request({operation:'recovery-switch', route, generation:plan.generation});
                if (!reply.ok || reply.state !== 'runtime_switch_queued') throw new Error();
            } catch (error) {
                if (error instanceof RouteRefused) {
                    progress.closeProgress();
                    throw error;
                }
                // The daemon can disconnect before the queued response arrives.
            }
            progress.scheduleProgressPoll();
        } catch (error) {
            if (current(id)) {
                if (error instanceof RouteRefused) {
                    result.textContent = route + ': ' + error.message + ' Choose a route and try again.';
                    result.hidden = false;
                    window.alert(result.textContent);
                } else {
                    result.hidden = false;
                    result.textContent = 'The station could not confirm the request. You can choose a route again.';
                }
            }
        } finally {
            if (current(id)) {busy = false; display(true);}
        }
    }
    async function selectExternal() {
        if (switchingOutput || busy || !local()) return;
        switchingOutput = true;
        if (observing) display(true);
        else {
            // Keep unrelated saves on the committed backend during handoff.
            node('transmit_backend').checked = false;
            node('transmit_backend').disabled = true;
        }
        try {
            try {
                await request({operation:'select-si5351'});
            } catch (error) {
                if (error instanceof RouteRefused) throw error;
                // Losing the reply during the daemon restart leaves the outcome unknown.
            }
            const deadline = Date.now() + 45000;
            while (Date.now() < deadline && window.SetupTargets?.localSelected) {
                for (const path of [(window.WSPRRYPI_PATHS?.sharedApiPath || '/api/control/v1') + '/host/configuration-recovery', window.WSPRRYPI_PATHS?.configPath || '/config']) {
                    try {
                        const reply = await fetch(path, {cache:'no-store',signal:AbortSignal.timeout(2500)});
                        if (!reply.ok) continue;
                        const data = await reply.json();
                        const operation = (data.draft || data.configuration || data).Operation;
                        if (operation?.['Transmit Backend'] === 'si5351' && operation.Transmit === false) {
                            window.location.reload();
                            return;
                        }
                    } catch (_) { /* Read again when the service returns. */ }
                }
                await new Promise(resolve => setTimeout(resolve, 750));
            }
            if (window.SetupTargets?.localSelected) throw new Error('The station could not confirm Si5351 selection. Check the saved RF Output Path and try again.');
        } catch (error) {
            if (window.SetupTargets?.localSelected) window.alert(error.message);
        } finally {
            switchingOutput = false;
            if (observing && local()) display(true);
            else if (local()) {
                node('transmit_backend').disabled = false;
                node('transmit_backend').checked = false;
            }
        }
    }
    document.addEventListener('click', event => {
        if (!observing || !local() || event.target.id !== 'rp1-route-apply') return;
        event.stopImmediatePropagation();
        void apply();
    }, true);
    document.addEventListener('change', event => {
        if (observing && local() && event.target.id === 'tx_pin') {
            event.stopImmediatePropagation();
            selectedPin = event.target.value;
            node('tx-pin-error').hidden = true;
            display(true);
            return;
        }
        if (event.target.id === 'transmit_backend' && event.target.checked && !observing && local() &&
            window.isNeutralRp1Output?.() && !window.PicoFirmwareSafety?.locked) {
            event.stopImmediatePropagation();
            void selectExternal();
            return;
        }
        if (event.target.id !== 'transmit_backend' || !observing || !local() || !window.ConfigurationRecovery?.externalSelectable) return;
        event.stopImmediatePropagation();
        if (event.target.checked) void selectExternal();
    }, true);
    function observe(held) {
        const panel = node('gpio-backend-panel');
        if (!panel) return;
        if (!held || !local()) {
            selectedPin = '';
            observing = busy = false;
            epoch++;
            return;
        }
        if (observing) {
            display(true);
            return;
        }
        observing = true;
        ++epoch;
        display(true);
    }
    let refreshOnReconnect = false;
    window.addEventListener('wsprry-host-status', () => {
        if (!local()) {
            refreshOnReconnect ||= observing || !!window.isRp1RouteStatusModalActive?.();
            observe(false);
        } else if (refreshOnReconnect) {
            refreshOnReconnect = false;
            window.populateConfig?.();
        }
    });
    document.addEventListener('shown.bs.tab', event => {
        if (observing && local() && event.target.closest('#configTabs')) display(true);
    });
    window.Rp1Handback = {observe, ownsControl(item) {
        return observing && local() && (['rp1-route-apply','tx_pin'].includes(item.id) ||
            (item.id === 'transmit_backend' && window.ConfigurationRecovery?.externalSelectable));
    }, get visible() { return observing && local(); }};
})();

// SPDX-License-Identifier: MIT
(function (root) {
    'use strict';
    if (!root.document) return;
    const control = root.WsprryControl, client = root.ConfigurationRecoveryClient.create({base:root.WSPRRYPI_PATHS?.sharedApiPath || '/api/control/v1'});
    const node = id => root.document.getElementById(id);
    let active = false, built = false, busy = false, ready = false, blocked = false, polling = false, observer = null, serial = 0, actionRevision = 0;
    const unknown = value => !!value && typeof value === 'object' && value.state === 'unavailable';
    const element = (tag,className,text) => {const item = root.document.createElement(tag);if (className) item.className = className;if (text !== undefined) item.textContent = text;return item;};
    function savedHint(value) {
        if(!unknown(value) || typeof value.saved_text !== 'string') return null;
        let text = value.saved_text;try {const parsed = JSON.parse(text);text = typeof parsed === 'string' ? parsed : JSON.stringify(parsed);} catch (_) {}
        return element('p','form-text text-break','Saved value: ' + text);
    }
    let boardReview = false;
    let installing = false, initialEpoch, initialDocument, discarding = false;
    function initialOwner() {
        return installing && initialDocument?.binding && root.ControllerMode?.transmitter && root.ControllerMode.verificationEpoch === initialEpoch &&
            root.SetupTargets?.localSelected && !!node('initialSettings');
    }
    function initialAction(item) {
        return ['initialRetry','initialReturn'].includes(item.id) && item === node(item.id);
    }
    function initialEditable() { return initialOwner() && !blocked && !ready && !busy && !client.operation && initialDocument?.writable; }
    function feedback(text) { for(const id of ['configurationRecoveryFeedback','configurationRecoveryFeedbackBottom','initialFeedback']) if(node(id)) node(id).textContent = text; }
    function lockOrdinaryControls() {
        if (!active) return;
        root.renderLastOperationObservation?.();
        root.suspendConfigAutosave?.(true);
        root.document.querySelectorAll('#main-content input,#main-content select,#main-content textarea,#main-content button').forEach(item => {
            if (root.Rp1Handback?.ownsControl(item)) return;
            if (root.Rp1Handback?.visible && ['radio-tab','transmitter-hardware-tab','pi-hardware-tab'].includes(item.id)) {
                if (item.disabled) item.disabled = false;
                return;
            }
            if (initialOwner() && (initialAction(item) || root.NativeStationSetup?.allowed(item))) {
                if (!initialAction(item) && item.disabled) item.disabled = false;
                return;
            }
            if (installing && item === node('initialReturn')) return;
            if (!item.closest('#rp1-route-progress') && !item.closest('#configurationRecoveryPanel') && !item.closest('#backupRestore') && !item.disabled) item.disabled = true;
        });
        for (const id of ['wsprform','configTabs','operationLocalView']) {
            const item = node(id);if (item) {
                const otherTab = id === 'wsprform' && ['scheduling-tab','fleet-tab','insights-tab'].some(tab => node(tab)?.classList.contains('active'));
                const hide = (!initialOwner() && !root.Rp1Handback?.visible) || id === 'operationLocalView' || otherTab;
                item.hidden = hide;item.inert = hide;
            }
        }
        if (installing && node('initialSettings')) {
            node('initialRetry').hidden = !client.operation;
            if (node('initialReturn').disabled !== busy) node('initialReturn').disabled = busy;
            const disableRetry = busy || !initialOwner() || blocked;
            if (node('initialRetry').disabled !== disableRetry) node('initialRetry').disabled = disableRetry;
            const validation = root.NativeStationSetup?.error || '';
            if (node('initialValidation').textContent !== validation) node('initialValidation').textContent = validation;
        }
        root.document.querySelectorAll('.config-header-actions').forEach(item => {item.hidden = true;});
    }
    function buttons() {
        const writable = !!client.current?.writable && !ready && !blocked, pending = !!client.operation;
        for (const id of ['configurationRecoverySave','configurationRecoverySaveBottom','configurationRecoveryRepair','configurationRecoveryReset']) {
            const item = node(id);if (item) item.disabled = installing || !writable || busy || pending;
        }
        const retry = node('configurationRecoveryRetry');
        if (retry) {retry.hidden = !pending;retry.disabled = busy;}
        if(node('configurationRecoveryReturn')) node('configurationRecoveryReturn').disabled = busy;
        const fields = node('configurationRecoveryFields');
        if (fields) fields.querySelectorAll('input,select,textarea,button').forEach(item => {
            if (item.tagName === 'INPUT' || item.tagName === 'TEXTAREA') {item.readOnly = !writable;item.disabled = false;}
            else item.disabled = !writable;
            if (boardReview && item.dataset.recoverySection === 'Operation' &&
                ['Transmit','Enable on Boot'].includes(item.dataset.recoveryKey)) item.disabled = true;
        });
        if (installing) lockOrdinaryControls();
        node('configurationRecoveryPanel')?.setAttribute('aria-busy',String(busy));
    }
    const onboardHints = {
        'rp1-neutral':'RP1 is installed. No onboard output route is active.',
        'rp1-missing':'The RP1 provider is unavailable. You can save settings with transmission off.',
        'rp1-inhibited':'Wsprry Pi is inhibiting onboard output. You can save settings with transmission off.',
        'rp1-unconfirmed':'RP1 route readiness is unconfirmed during setup.',
        'rp1-unsupported':'This Pi 5 build has no RP1 output support.',
        unsupported:'This build has no onboard output for this Pi.',
        unknown:'Onboard output support could not be verified.'
    };
    let onboard = 'unknown', si5351Built = false;
    function field(section,key,rule,value,parent,onChange) {
        const variants = rule.anyOf || [rule];
        const objectRule = variants.find(item => item.type === 'object');
        const invalid = unknown(value), actual = invalid ? undefined : value;
        if (objectRule && (actual === undefined || actual && typeof actual === 'object' && !Array.isArray(actual))) {
            const group = element('fieldset','mt-3'), legend = element('legend','h6',key);
            group.append(legend);parent.append(group);
            const original = savedHint(value);if(original) group.append(original);
            const keys = objectRule.required?.length ? objectRule.required : Object.keys(actual || {}).filter(name => Object.hasOwn(objectRule.properties || {},name));
            if (!keys.length) {
                group.append(element('p','form-text',invalid ? 'The saved value is unavailable. Repair it or explicitly remove its overrides.' : 'No saved overrides.'));
                if (invalid && !(objectRule.required || []).length) {
                    const empty = element('button','btn btn-outline-secondary btn-sm','Use no overrides');empty.type = 'button';
                    empty.addEventListener('click',() => {onChange({});empty.disabled = true;});group.append(empty);
                }
                return;
            }
            const values = actual ? structuredClone(actual) : {};
            for (const child of keys) field(section,child,objectRule.properties[child],actual?.[child],group,next => {
                values[child] = next;onChange(structuredClone(values));
                group.querySelectorAll('[aria-invalid="true"]').forEach(item => {
                    item.setAttribute('aria-invalid','false');
                    const message = node(item.getAttribute('aria-describedby').split(/\s+/)[0]);if (message) message.textContent = 'Unsaved recovery edit.';
                });
            });
            return;
        }
        let choice = variants.find(item => item.type === typeof actual) || variants.find(item => item.type === 'string') ||
            variants.find(item => ['integer','number','boolean'].includes(item.type)) || rule;
        let labels = null;
        const backendField = section === 'Operation' && key === 'Transmit Backend';
        let unavailableChoice;
        if (backendField) {
            labels = {};
            if (onboard === 'gpio') labels.gpio = 'Raspberry Pi GPIO';
            if (['rp1-neutral','rp1-missing','rp1-inhibited','rp1-unconfirmed'].includes(onboard))
                labels['rp1-gpclk'] = 'Raspberry Pi 5 GPIO (RP1)';
            if (si5351Built) labels.si5351 = 'Si5351';
            if (typeof actual === 'string' && !Object.hasOwn(labels, actual)) {
                unavailableChoice = actual;
                const name = {gpio:'Raspberry Pi GPIO','rp1-gpclk':'Raspberry Pi 5 GPIO (RP1)',si5351:'Si5351'}[actual] || actual;
                labels[actual] = name + ' (saved, unavailable)';
            }
            choice = {...choice,enum:Object.keys(labels)};
        }
        const row = element('div','mb-3'), id = 'recovery-field-' + (++serial), label = element('label','form-label',key);
        label.htmlFor = id;row.append(label);parent.append(row);
        const original = savedHint(value);if(original) {original.id = id + '-saved';row.append(original);}
        let input;
        if (choice.enum || choice.type === 'boolean') {
            input = element('select','form-select');
            const values = choice.enum || [true,false];
            const placeholder = element('option','',invalid || actual === undefined ? 'Choose a value' : 'Choose another value');placeholder.value = '';input.append(placeholder);
            values.forEach((option,index) => {const item = element('option','',typeof option === 'boolean' ? option ? 'Yes' : 'No' : labels?.[option] || String(option));item.value = String(index);item.disabled = option === unavailableChoice;input.append(item);});
            input.value = values.findIndex(option => option === actual) < 0 ? '' : String(values.findIndex(option => option === actual));
            input.addEventListener('change',() => {if (input.value !== '') commit(values[Number(input.value)]);});
        } else {
            input = element('input','form-control');input.type = ['integer','number'].includes(choice.type) ? 'number' : 'text';
            if (input.type === 'number') {input.step = choice.type === 'integer' ? '1' : 'any';if (choice.minimum !== undefined) input.min = choice.minimum;if (choice.maximum !== undefined) input.max = choice.maximum;}
        if (choice.maxLength) input.maxLength = choice.maxLength;
            input.value = actual !== undefined && ['string','number'].includes(typeof actual) ? String(actual) : '';
            if (invalid && typeof value.saved_text === 'string') {
                try {const saved = JSON.parse(value.saved_text);if (['string','number'].includes(typeof saved)) input.value = String(saved);} catch (_) {}
            }
            input.addEventListener('input',() => {
                if (input.type === 'number' && (input.value === '' || !input.checkValidity())) {mark('Enter a supported number.');return;}
                commit(input.type === 'number' ? Number(input.value) : input.value);
            });
            if (Array.isArray(actual)) row.append(element('p','form-text','The saved list is retained until you enter a replacement. Enter bands or frequencies separated by spaces.'));
        }
        input.id = id;input.autocomplete = 'off';input.dataset.recoverySection = section;input.dataset.recoveryKey = key;
        row.insertBefore(input,row.children[1] || null);
        const message = element('div','form-text');message.id = id + '-feedback';input.setAttribute('aria-describedby',message.id + (original ? ' ' + original.id : ''));row.append(message);
        if (backendField && onboardHints[onboard]) {
            const hint = element('p','form-text',onboardHints[onboard]);
            hint.id = id + '-onboard'; row.append(hint);
            input.setAttribute('aria-describedby',input.getAttribute('aria-describedby') + ' ' + hint.id);
        }
        if (invalid || actual === undefined) mark('Saved value unavailable. Enter or choose a value explicitly.');
        function mark(text) {message.textContent = text;input.setAttribute('aria-invalid','true');}
        function commit(next) {
            try {onChange(next);message.textContent = 'Unsaved recovery edit.';input.setAttribute('aria-invalid','false');}
            catch (_) {mark('This value is not supported. Your edit is retained.');}
        }
    }
    function build() {
        const container = node('configurationRecoveryFields');if (!container || built) return;
        built = true;
        if(client.current.validation === 'storage_unavailable') {
            container.append(element('p','form-text','No verified saved settings are available. The saved history has been retained.'));return;
        }
        for (const [section,values] of Object.entries(client.draft)) {
            const group = element('details','py-3 border-bottom'), title = element('summary','h5 mb-0',section), fields = element('div','mt-3');
            group.open = (boardReview && section === 'Operation') || Object.values(values).some(unknown);group.append(title,fields);container.append(group);
            for (const [key,value] of Object.entries(values)) {
                const rule = control.controllerPiConfigurationField(section,key);
                if (!rule) throw new Error('unavailable_configuration_shape');
                field(section,key,rule,value,fields,next => {client.set(section,key,next);buttons();});
            }
        }
    }
    async function pollReady(startedWhileStarting = false) {
        if (polling) return;polling = true;
        const observedAction = actionRevision;
        const mayReport = () => observedAction === actionRevision || client.operation?.receipt?.state === 'committed';
        try {
            for (let attempt = 0; attempt < 15; ++attempt) {
                let status;
                try {status = await client.readiness();}
                catch(error) {
                    const startupUnavailable = installing && client.operation &&
                        (error.code === 'authority_pending' || error.name === 'TypeError' || error.name === 'TimeoutError');
                    if (!startupUnavailable && !['capacity','rate_limited'].includes(error.code)) throw error;
                    await new Promise(resolve => root.setTimeout(resolve,2000));
                    continue;
                }
                if (status.state === 'ready') {
                    if (installing && node('initialSettings') && !initialOwner()) return;
                    ready = true;buttons();
                    if(client.operation && client.operation.receipt?.state !== 'committed') {
                        feedback('Startup is ready, but this save is not confirmed. Check the saved result before leaving this draft.');return;
                    }
                    if ((!installing || !root.NativeStationSetup?.invalidEdit) && (client.operation ? !client.laterEdits : !client.dirty)) {
                        reloadSetup();return;
                    }
                    feedback('Startup is ready. Your later edits are retained here and have not been saved.');
                    const back = node(installing && node('initialSettings') ? 'initialReturn' : 'configurationRecoveryReturn');if (back) {back.hidden = false;back.textContent = 'Return to Setup and discard later edits';}return;
                }
                if (installing && !client.operation && initialDocument.writable &&
                    (status.state === 'configuration_recovery' && !status.recovery_editable || status.state === 'starting')) {
                    blocked = true;feedback('Editing is paused. Reload Setup to verify current station settings.');
                    if (node('initialReturn')) node('initialReturn').hidden = false;return;
                }
                if (['storage_recovery','output_recovery'].includes(status.state)) {
                    const reconciled = client.operation ? client.operation.receipt?.state === 'committed' && !client.laterEdits : !client.dirty;
                    if ((installing || startedWhileStarting && status.state === 'output_recovery') && reconciled && !root.NativeStationSetup?.invalidEdit) {
                        reloadSetup();return;
                    }
                    blocked = true;
                    if (installing && node('initialReturn')) node('initialReturn').hidden = false;
                    feedback('Startup remains blocked. Settings are read-only until saved history and output can be verified.');return;
                }
                await new Promise(resolve => root.setTimeout(resolve,2000));
            }
            if(mayReport() && (!installing || client.operation)) feedback(client.operation?.receipt?.state === 'committed'
                ? 'Settings were saved. Startup is taking longer than expected; check the saved result again.'
                : client.operation ? 'This save is unconfirmed. Check the saved result before another action.'
                    : 'Startup remains blocked. Your recovery edits have not been saved.');
        } catch (error) {if (installing) {
            blocked = true;const reload = node('initialReturn');if (reload) reload.hidden = false;
        }
        if(mayReport()) feedback('The connection could not be verified. Your draft is retained; check again before another action.');}
        finally {polling = false;buttons();}
    }
    function reloadSetup() {
        if (root.isRp1RouteStatusModalActive?.()) return;
        discarding = true;
        if (installing && ready) root.suppressNextPersistedConfigDraftRestore?.();
        root.location.reload();
    }
    let initialAutosaveTimer, resumeInitialAutosave = false;
    function pauseInitialAutosave() {
        if (initialAutosaveTimer !== undefined) resumeInitialAutosave = true;
        root.clearTimeout(initialAutosaveTimer);
        initialAutosaveTimer = undefined;
    }
    function scheduleInitialAutosave() {
        root.clearTimeout(initialAutosaveTimer);
        initialAutosaveTimer = undefined;
        resumeInitialAutosave = false;
        if (!initialEditable()) return;
        if (!client.dirty || root.NativeStationSetup.invalid) {feedback('');return;}
        const epoch = initialEpoch;
        const revision = initialDocument.revision;
        feedback('Changes pending…');
        initialAutosaveTimer = root.setTimeout(() => {
            initialAutosaveTimer = undefined;
            if (client.dirty && initialEpoch === epoch && initialDocument.revision === revision && initialEditable() && !root.NativeStationSetup.invalid) void submit();
        }, CONFIG_AUTOSAVE_DELAY_MS);
    }
    async function submit(action) {
        if (installing && (!initialOwner() || (action === 'retry' ? blocked || !client.operation :
            action || !initialEditable() || !root.NativeStationSetup || root.NativeStationSetup.invalid))) return;
        if (busy) return;busy = true;++actionRevision;buttons();feedback(action === 'retry' ? 'Checking the saved result…' : 'Saving settings. Your draft is retained until the result is confirmed.');
        try {
            const epoch = initialEpoch;
            const stillAuthorized = installing ? () => initialOwner() && initialEpoch === epoch && !blocked &&
                (action === 'retry' || initialDocument.writable && !ready && !root.NativeStationSetup.invalid) : undefined;
            const result = action === 'retry' ? await client.retry(stillAuthorized) : action ? await client.action(action) : await client.save(stillAuthorized, boardReview);
            if (result.state === 'committed') {feedback('Settings saved. Checking normal startup…');await pollReady();}
            else if (['refused','rejected'].includes(result.state)) feedback('Settings were not saved. Review the draft and correct the settings.');
            else feedback('The save result is unconfirmed. Check the saved result before another action.');
        } catch (error) {
            // Loss of authority during session acquisition can cancel an unsent PUT.
            // An ambiguous or dispatched operation stays with the recovery client.
            if (installing && error.code === 'authority_pending' && !client.operation && client.dirty)
                resumeInitialAutosave = true;
            const messages = {candidate_invalid:boardReview ? 'Check that the selected output is available on this Pi and review the saved settings.' : 'Some settings are still invalid. Correct the draft, use Repair, or restore defaults.',
                revision_conflict:'Saved settings changed. Your draft is retained; reload only when you are ready to discard it.',
                authority_pending:'Settings cannot be changed while startup history or output is unverified.',
                boot_changed:'The device restarted. Your draft is retained; reload to review its current settings.'};
            feedback(installing && error.code === 'candidate_invalid' ? 'Review the station settings and correct invalid values before saving again.' : messages[error.code] || 'The save result is unconfirmed. Your draft is retained; check the saved result before another action.');
            if (['revision_conflict','boot_changed','profile_changed','connection_changed','target_mismatch'].includes(error.code)) {
                if (installing) blocked = true;
                const back = node(installing && node('initialSettings') ? 'initialReturn' : 'configurationRecoveryReturn');if (back) {back.hidden = false;back.textContent = 'Reload and discard this draft';}
            }
        } finally {
            busy = false;
            buttons();
            if (resumeInitialAutosave && initialEditable() && !root.NativeStationSetup.invalid) scheduleInitialAutosave();
        }
    }
    function accept(value, onboardState, si5351Support, recoveryState, boardState) {
        if (!control.validControllerDocument(value,'configuration-recovery')) return false;
        const oldOnboard = onboard, oldSi5351 = si5351Built;
        const wasInstalling = installing, wasWritable = initialDocument?.writable;
        try {
            if (installing && (root.NativeStationSetup?.invalidEdit || client.operation || client.dirty) &&
                (value.validation !== initialDocument.validation || value.revision !== initialDocument.revision || value.capability_revision !== initialDocument.capability_revision ||
                    Object.keys(initialDocument.binding || {}).some(key => initialDocument.binding[key] !== value.binding?.[key])))
                throw new Error('draft_changed');
            boardReview = ['changed','unconfirmed','unavailable'].includes(boardState) && value.writable;
            if (boardReview) {
                value = structuredClone(value);
                value.draft.Operation.Transmit = false;
                value.draft.Operation['Enable on Boot'] = 'Never';
            }
            client.accept(value);
        } catch (_) {
            blocked = true;buttons();
            feedback('Saved settings changed. Reload when you are ready to discard this draft.');
            const reload = node(installing && node('initialSettings') ? 'initialReturn' : 'configurationRecoveryReturn');
            if (reload) {reload.hidden = false;reload.textContent = 'Reload and discard this draft';}
            return true;
        }
        onboard = onboardState === 'gpio' || Object.hasOwn(onboardHints, onboardState) ? onboardState : 'unknown';
        si5351Built = si5351Support === 'yes';
        installing = value.validation === 'initialization';
        initialEpoch = root.ControllerMode?.verificationEpoch;
        initialDocument = value;
        active = true;
        if (built && (oldOnboard !== onboard || oldSi5351 !== si5351Built)) {
            const section = 'Operation', key = 'Transmit Backend';
            const previous = node('configurationRecoveryFields')?.querySelector('[data-recovery-key="Transmit Backend"]');
            if (previous) {
                const focused = previous === root.document.activeElement;
                const holder = root.document.createElement('div');
                field(section,key,control.controllerPiConfigurationField(section,key),client.draft[section][key],holder,
                    next => {client.set(section,key,next);buttons();});
                const replacement = holder.firstElementChild;
                previous.parentElement.replaceWith(replacement);
                if (focused) replacement.querySelector('select').focus();
            }
        }
        if (!installing) {
            if (node('initialSettings')) node('initialSettings').hidden = true;
            const heading = node('configurationRecoveryNotice')?.querySelector('h2');
            if (heading) heading.textContent = 'Transmitter startup is blocked';
            const link = node('configurationRecoveryNotice')?.querySelector('a');
            if (link) link.textContent = 'Review saved settings in Setup.';
        }
        const notice = node('configurationRecoveryNotice');if (notice) notice.hidden = false;
        const panel = node('configurationRecoveryPanel');if (panel) panel.hidden = false;
        const outputHeld = recoveryState === 'output_recovery' && !value.writable && value.validation === 'unvalidated' && !client.operation && !client.dirty;
        if (outputHeld && notice) {
            notice.querySelector('h2').textContent = 'Transmitter output is blocked';
            notice.querySelector('a').textContent = 'Review output status in Setup.';
        }
        if (node('configurationOutputHold')) {
            node('configurationOutputHold').hidden = !outputHeld;
            node('configurationSettingsReview').hidden = outputHeld;
        }
        if(panel && notice?.querySelector('a')) notice.querySelector('a').setAttribute('href','#configurationRecoveryPanel');
        if (installing) {
            const link = notice?.querySelector('a');
            const title = notice?.querySelector('h2');if(title) title.textContent = 'Initial setup required';
            if (link) {link.textContent = 'Review initial settings';link.href = (root.WSPRRYPI_PATHS?.basePath || '') + '/index.php?page=config';}
            if (panel) panel.hidden = true;
            if (node('initialSettings') && root.SetupTargets?.localSelected) {
                if (notice) notice.hidden = true;
                node('initialSettings').hidden = false;
                for (const id of ['configSaveStatus','configSaveStatusHint','configSaveStatusDetail']) node(id).hidden = true;
                if (initialOwner() && root.NativeStationSetup) {
                    try {
                        if (!wasInstalling) root.suppressNextPersistedConfigDraftRestore?.();
                        root.NativeStationSetup.hydrate(client,onboard,si5351Built);
                    }
                    catch (_) {blocked = true;feedback('The station settings could not be displayed. Reload Setup to verify the draft.');}
                } else feedback('Waiting for verified local station settings.');
                if (!value.writable) feedback('Station settings are read-only until startup is verified.');
                else if ((!wasInstalling || !wasWritable) && !blocked) feedback('');
                if (!value.writable || root.NativeStationSetup?.invalid) pauseInitialAutosave();
                else if (resumeInitialAutosave && initialEditable()) scheduleInitialAutosave();
                root.SetupTargets.render();
            }
        }
        if (!installing && node('configPageTitle')) node('configPageTitle').textContent = outputHeld ? 'Transmitter output is blocked' : 'Recover saved settings';
        if (!installing && node('configSaveStatusHint')) node('configSaveStatusHint').textContent = 'Reviewing settings does not save them. Recovery changes require Save.';
        if (!installing && node('configSaveStatus')) node('configSaveStatus').textContent = 'Unconfirmed draft';
        lockOrdinaryControls();
        if (outputHeld && panel) {
            if (notice) notice.hidden = true;
            root.SetupTargets?.render();
        }
        try {if(!installing && !outputHeld) build();} catch (_) {blocked = true;feedback('The recovery editor is unavailable. Reload to verify the page before making changes.');}
        root.Rp1Handback?.observe(outputHeld && (client.draft?.Operation?.['Transmit Backend'] === 'rp1-gpclk' ||
            ['rp1-missing','rp1-inhibited','rp1-unconfirmed'].includes(onboard)));
        buttons();
        root.PicoFirmwareSafety?.render?.();
        if (boardReview) {
            const unavailable = boardState === 'unavailable';
            const title = unavailable ? 'Raspberry Pi identity unavailable' :
                boardState === 'changed' ? 'Different Raspberry Pi detected' : 'Confirm this Raspberry Pi';
            if (notice?.querySelector('h2')) notice.querySelector('h2').textContent = title;
            if (node('configPageTitle')) node('configPageTitle').textContent = 'Review transmitter settings';
            if (node('configurationRecoveryTitle')) node('configurationRecoveryTitle').textContent = 'Check the output and wiring';
            if (node('configurationRecoveryExplanation')) node('configurationRecoveryExplanation').textContent =
                unavailable ? 'Transmission is blocked. Check the board model and hardware serial, then restart WsprryPi.' :
                'Transmission is blocked until you confirm this board. Review the transmitter and GPIO settings before saving.';
            if (node('configurationRecoveryStartupHint')) node('configurationRecoveryStartupHint').textContent =
                'Saving keeps Transmit off and sets Enable on Boot to Never. You can enable transmission separately later.';
            for (const id of ['configurationRecoveryRepair','configurationRecoveryRepairHint','configurationRecoveryResetSection'])
                if (node(id)) node(id).hidden = true;
            for (const id of ['configurationRecoverySave','configurationRecoverySaveBottom']) {
                if (node(id)) {node(id).textContent = 'Confirm board and save';node(id).hidden = unavailable;}
            }
            if (onboard === 'rp1-missing') feedback('Install the RP1 provider before confirming GPIO output, or select an attached Si5351.');
        } else if (value.validation === 'migration_required') {
            if (node('configurationRecoveryExplanation')) node('configurationRecoveryExplanation').textContent = 'Startup could not verify the saved state. Keep Transmit off and use the recovery status to identify the affected record.';
        } else if (outputHeld) {
            for (const id of ['configSaveStatus','configSaveStatusHint','configSaveStatusDetail'])
                if (node(id)) node(id).hidden = true;
        } else if (!value.writable) {
            if (node('configurationRecoveryExplanation')) node('configurationRecoveryExplanation').textContent = 'Saved history or startup could not be verified. These settings are read-only; Reset cannot erase that history.';
            if (!installing && node('configSaveStatus')) node('configSaveStatus').textContent = 'Read-only recovery';
            if (!installing && node('configSaveStatusHint')) node('configSaveStatusHint').textContent = 'Saved history and startup must be verified before settings can change.';
            for(const id of ['configurationRecoveryStartupHint','configurationRecoveryRepairHint','configurationRecoveryBottomActions'])
                if(node(id)) node(id).hidden = true;
        }
        if (!observer && node('main-content')) {
            observer = new MutationObserver(lockOrdinaryControls);observer.observe(node('main-content'),{subtree:true,childList:true,attributes:true,attributeFilter:['disabled']});
        }
        if (outputHeld && panel && !panel.hidden)
            void root.LocalBandSelector?.openOutputRecovery(panel);
        if ((value.writable || recoveryState === 'starting') && !blocked && !polling) void pollReady(recoveryState === 'starting');
        return true;
    }
    for (const [id,action] of [['configurationRecoverySave',undefined],['configurationRecoverySaveBottom',undefined],['configurationRecoveryRepair','repair'],['configurationRecoveryReset','reset'],['configurationRecoveryRetry','retry']])
        node(id)?.addEventListener('click',() => {if (!installing) void submit(action);});
    node('configurationRecoveryReturn')?.addEventListener('click',() => root.location.reload());
    node('initialRetry')?.addEventListener('click',() => void submit('retry'));
    node('initialReturn')?.addEventListener('click',reloadSetup);
    root.addEventListener('wsprry-host-status',() => {
        if (!installing || !node('initialSettings')) return;
        if (!initialOwner()) {
            pauseInitialAutosave();
            feedback('The connection changed. Editing is paused until this Pi is verified again.');
        }
        if (root.ControllerMode?.transmitter && initialEpoch !== root.ControllerMode.verificationEpoch) root.populateConfig?.();
        lockOrdinaryControls();
    });
    root.ConfigurationRecovery = Object.freeze({
        get externalSelectable() { return si5351Built && client.draft?.Operation?.['Transmit Backend'] === 'rp1-gpclk'; },
        showSavedHandback() {
            if (!active || blocked || busy || !initialDocument?.binding || initialDocument.writable || !root.NativeStationSetup ||
                !root.ControllerMode?.transmitter || initialEpoch !== root.ControllerMode.verificationEpoch || !root.SetupTargets?.localSelected) return false;
            try { root.NativeStationSetup.hydrate(client,'rp1-inhibited',si5351Built); return true; }
            catch (_) { return false; }
        },
        get installationPending(){return installing;},get initializing(){return initialOwner();},get initialEditable(){return initialEditable();},
        get unsaved(){return installing && !discarding && (client.dirty || !!client.operation || root.NativeStationSetup?.invalidEdit);},
        initialControl(item){return initialOwner() && (initialAction(item) || root.NativeStationSetup?.allowed(item));},get active(){return active;},accept,scheduleInitialAutosave,render:lockOrdinaryControls,
        normalResponse(){if (!active) return false;if (!root.isRp1RouteStatusModalActive?.()) void pollReady();return true;}});
})(typeof window === 'undefined' ? globalThis : window);
