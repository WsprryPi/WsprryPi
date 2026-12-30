// SPDX-License-Identifier: MIT
(function (root) {
    'use strict';
    if (!root.document) return;
    const node = id => root.document.getElementById(id);
    const tabs = ['radio-tab','scheduling-tab','transmitter-hardware-tab','pi-hardware-tab'];
    const localPanes = ['radio-pane','setup-scheduling','transmitter-hardware-pane','pi-hardware-pane'];
    const picoPanes = ['setup-pico-signal','setup-pico-scheduling','setup-pico-transmitter','setup-pico-io'];
    let schedulingKey=null;
    const identity = value => typeof value === 'string' && /^[0-9a-f]{32}$/.test(value);
    let choice = 'local', profiles = [], managedProfiles = [], managedPis = [], candidates = [], current = null, local = null;
    let inventoryReading = false, inventoryTimer = null, closed = false;
    const selectionValue = profile => (profile.managed ? 'managed:' : 'known:')+profile.id;
    const availableProfiles = () => [...profiles,...managedProfiles];
    let localDraft = false, sequence = 0, lastTab = tabs[0], loading = false, initialized = false, localReady = false;
    function activeTab() {return tabs.find(id => node(id)?.classList.contains('active'));}
    function retainedPis() {return [...(root.PiTargetEditors?.retainedTargets?.()||[]),...(root.SchedulingEditor?.retainedTargets?.({remoteOnly:true})||[])];}
    const connectionLabel = transport => ({usb:'USB',consumer:'Wi-Fi',network:'Network (TLS)',network_plain:'Network (unencrypted)'})[transport] || 'Connection unavailable';
    const networkHost = host => typeof host === 'string' ? host.toLowerCase().replace(/\.$/,'') : '';
    function endpointKey(settings) {
        if (settings?.Transport === 'usb') return settings['USB Serial'] && settings['USB Vendor ID'] && settings['USB Product ID']
            ? JSON.stringify(['usb',settings['USB Serial'],settings['USB Vendor ID'],settings['USB Product ID']]) : null;
        return settings?.Transport === 'network_plain' && networkHost(settings.Hostname) && settings['TCP Port']
            ? JSON.stringify(['consumer',networkHost(settings.Hostname),settings['TCP Port']]) : null;
    }
    function nearbyOptions() {
        const saved = new Set(profiles.map(profile => profile.discovery_id).filter(Boolean));
        const endpoints = new Set(profiles.map(profile => endpointKey(profile.settings)).filter(Boolean));
        const seen = new Set(), result = [];
        // Prefer the selected observation when an endpoint is seen on multiple links.
        const ordered = [...candidates].sort((a,b) => Number('nearby:'+b.id === choice)-Number('nearby:'+a.id === choice));
        for (const candidate of ordered) {
            if (candidate.state !== 'online' || typeof candidate.id !== 'string') continue;
            const key = candidate.binding === 'usb' && candidate.settings?.Transport === 'usb' ? endpointKey(candidate.settings)
                : candidate.binding === 'consumer' && networkHost(candidate.target) && candidate.port === 80
                    ? JSON.stringify(['consumer',networkHost(candidate.target),candidate.port]) : null;
            if (!key || saved.has(candidate.id) || endpoints.has(key) || seen.has(key)) continue;
            seen.add(key);
            result.push(candidate);
        }
        return result.map(candidate => {
            const name = candidate.instance || 'WsprryPico';
            const sameName = result.some(other => other !== candidate && (other.instance || 'WsprryPico') === name);
            const endpoint = candidate.binding === 'usb' ? candidate.settings['USB Serial'] : networkHost(candidate.target);
            return ['nearby:'+candidate.id,`${name} · ${connectionLabel(candidate.binding)}${sameName ? ' · '+endpoint : ''} · not enrolled`];
        });
    }
    function options() {
        const select = node('setup-device');if (!select) return;
        const focused = root.document.activeElement === select;
        const hostLabel = root.ControllerMode?.active ? 'Controller · no local transmitter'
            : root.ControllerMode?.blocked ? 'Host not verified' : 'This Pi · local settings';
        const values = [['local',hostLabel]];
        for (const profile of profiles) if (identity(profile.id) && identity(profile.settings?.['Device ID']))
            values.push(['known:'+profile.id,`${profile.name} · ${connectionLabel(profile.settings.Transport)} · ${profile.legacy_unverified ? 'unverified' : 'saved device'}`]);
        for (const profile of managedProfiles) if (!values.some(([id]) => id === selectionValue(profile))) values.push([selectionValue(profile),`${profile.name} · USB · through paired Pi`]);
        for (const profile of root.PicoTargetEditors?.retainedProfiles?.() || [])
            if (!values.some(([id]) => id === selectionValue(profile))) values.push([selectionValue(profile),`${profile.name} · unavailable source · retained draft`]);
        for (const target of managedPis) if (!values.some(([id]) => id === 'pi:'+target.device_id)) values.push(['pi:'+target.device_id,`${target.name} · Network · paired Pi`]);
        for (const target of retainedPis())
            if (!values.some(([id]) => id === 'pi:'+target.device_id)) values.push(['pi:'+target.device_id,`${target.name} · unavailable Pi · retained draft`]);
        values.push(...nearbyOptions());
        const signature = JSON.stringify(values);
        if (select.dataset.options !== signature) {
            select.replaceChildren(...values.map(([value,label]) => {const option = root.document.createElement('option');option.value = value;option.textContent = label;return option;}));
            select.dataset.options = signature;
        }
        if (values.some(([id]) => id === choice)) select.value = choice;
        else if (choice !== 'local') {
            const option = root.document.createElement('option');option.value = choice;option.textContent = `${current?.name || 'Selected device'} · unavailable`;select.append(option);select.value = choice;
        }
        if (focused && root.document.activeElement !== select) select.focus({preventScroll:true});
    }
    function canDraftOffline() {
        return choice === 'local' && localReady && root.ControllerMode?.transmitterInterrupted &&
            !root.ConfigurationRecovery?.active && !root.PicoFirmwareSafety?.locked;
    }

    function render() {
        if (!initialized || !node('setup-device')) return;
        options();
        const recovery = root.ConfigurationRecovery?.active === true, locked = root.PicoFirmwareSafety?.locked === true;
        const hostBlocked = root.ControllerMode?.blocked === true;
        const pico = choice.startsWith('known:') || choice.startsWith('managed:'), pi = choice.startsWith('pi:'), own = choice === 'local' && (!root.ControllerMode || root.ControllerMode.transmitter);
        root.LocalBandSelector?.refresh();
        const initial = own && root.ConfigurationRecovery?.initializing;
        if (initial && ['fleet-tab','insights-tab','scheduling-tab'].some(id => node(id)?.classList.contains('active'))) {
            const radio = node('radio-tab');
            radio.disabled = false;
            root.bootstrap.Tab.getOrCreateInstance(radio).show();
        }
        // The separate band selector has its own save endpoint after initialization.
        if (node('local-band-selector')) node('local-band-selector').hidden = !!initial;
        // First-run settings own the native assignments before the selector can load.
        if (node('native-band-table')) node('native-band-table').hidden = !initial && !root.LocalBandSelector?.nativeTableVisible;
        if (node('fleet-tab-item')) node('fleet-tab-item').hidden = !!initial;
        if (initial && node('insights-tab')) node('insights-tab').closest('li').hidden = true;
        const fleet = node('fleet-tab')?.classList.contains('active'), scheduling=node('scheduling-tab')?.classList.contains('active');
        const insights = node('insights-tab')?.classList.contains('active');
        const sharedTab = fleet || insights;
        const staleForm = canDraftOffline();
        const conflict = root.hasConfigRevisionConflict?.() === true;
        const showLocal = own || staleForm;
        const state = pi ? root.PiTargetEditors?.state : root.PicoTargetEditors?.state;
        node('setup-device').disabled = hostBlocked || recovery || locked || !root.DeviceCatalogUi?.catalogReady && !managedPis.length && !managedProfiles.length;
        node('wsprform').hidden = !showLocal || (!localReady && !initial) || scheduling || insights;
        const solarOwnsLocal = root.SetupTargets.solarOwnsLocal;
        node('wsprform').inert = !showLocal || !!solarOwnsLocal || (!initial && (!localReady || recovery || locked));
        node('setup-pico-workspace').hidden = !pico || sharedTab || recovery;
        node('setup-pico-workspace').inert = hostBlocked || locked || recovery;
        if(node('setup-pi-workspace')){node('setup-pi-workspace').hidden=!pi||scheduling||sharedTab||recovery;node('setup-pi-workspace').inert=hostBlocked||locked||recovery;}
        if (node('setup-local-output')) {node('setup-local-output').hidden = !own;node('setup-local-output').inert = !own || locked || recovery;}
        if (node('setup-controller-output-fields')) node('setup-controller-output-fields').inert = !own || !localReady || locked || recovery;
        node('setup-local-draft').hidden = !own || conflict || !localDraft || scheduling || insights || recovery;
        node('setup-local-resume').disabled = locked || recovery || conflict;
        node('setup-device-reconnect').hidden = !(pico || pi) || loading || !!state && !state.paused;
        node('setup-device-reconnect').disabled = locked || recovery || !!state?.pending || !(pi?managedPis.some(item=>item.device_id===current?.device_id):availableProfiles().some(item => item.id === current?.id && Boolean(item.managed) === Boolean(current?.managed)));
        for (let i=0;i<tabs.length;++i) {
            const tab = node(tabs[i]);if (!tab) continue;
            const pane = pi ? (i===1?'setup-scheduling':'setup-pi-workspace') : pico ? picoPanes[i] : localPanes[i];
            tab.setAttribute('data-bs-target','#'+pane);tab.setAttribute('aria-controls',pane);
            if (tab.id === 'scheduling-tab') tab.textContent = pico ? 'Scheduling' : 'Solar';
            const deferred = initial && tab.id === 'scheduling-tab';
            const unavailable = deferred || (hostBlocked && !staleForm) || (recovery && !initial) || !(showLocal || pi || pico && state?.profile === current?.id);
            tab.closest('li').hidden = deferred || !showLocal && !pi && !pico;
            tab.disabled = unavailable;tab.setAttribute('aria-disabled',String(unavailable));
            for (const id of [localPanes[i],picoPanes[i]]) {
                const panel = node(id);if (!panel) continue;
                const visible = !sharedTab && (pico ? id === picoPanes[i] : id === localPanes[i]) && !pi && tab.classList.contains('active');
                panel.classList.toggle('active',visible);panel.classList.toggle('show',visible);
            }
        }
        if (root.ControllerMode?.active && !pi && !pico && !sharedTab) {
            root.bootstrap.Tab.getOrCreateInstance(node('fleet-tab')).show();
        }
        const catalog = root.document.querySelector('.fleet-catalog');
        if (catalog) catalog.inert = hostBlocked || recovery;
        const detail = node('setup-device-detail'),status = node('setup-device-state');
        if (pico) {
            detail.textContent = `${current?.name || 'Saved device'} · ${state?.connected ? 'Pico' : 'Pico management not verified'} · ${current?.managed ? 'USB through paired Pi' : connectionLabel(current?.settings?.Transport)} · device ${current?.settings?.['Device ID'] || 'unavailable'}`;
            status.textContent = loading ? 'Checking the selected device. No configuration or output change was requested.'
                : state?.unconfirmed ? 'Unconfirmed change on this Pico. Read and review its saved settings before another change.'
                : state?.paused ? 'Connection or profile changed. Draft retained; reconnect before editing.'
                : state?.pending ? 'A request is finishing on this Pico. Its result stays with this device.'
                : !state ? (node('pico-target-feedback')?.textContent || 'This device has no verified Pico management context. No settings were changed.')
                : state?.connected ? 'Connected. Each resource shows its saved, draft, and restart state beside its own actions.'
                : 'Settings are unavailable until this Pico is authenticated. Open Device I/O to check its connection. Paired Pis are available from the Device selector.';
        } else if(pi) {
            detail.textContent=(current?.name||'Paired Pi')+' · '+(current?.device_id||'unavailable');
            status.textContent=loading?'Reading the selected Pi. No settings or output change was requested.':state?.pending?'A request on this Pi is unconfirmed. Check its receipt or review current settings.':state?.paused?'Draft retained. Read saved settings before another change.':scheduling?'Connected through pairing.':root.SchedulingEditor?.ownsSettings?.(current?.device_id)?'Return to Solar to finish or discard your schedule changes.':'Connected through pairing. Edits require an explicit Save on this Pi.';
        } else if (choice.startsWith('nearby:')) {
            detail.textContent = 'Nearby device · identity and management permission unverified';
            status.textContent = 'Identify and add this device in Fleet before managing settings. Selection does not enroll it.';
        } else {
            detail.textContent = '';
            status.textContent = conflict ? '' : staleForm ? 'You can edit this draft. Review and save your changes when this Pi reconnects.'
                : hostBlocked || recovery && !initial ? ''
                : root.ControllerMode?.active ? 'Select a saved Pico or a paired Pi to manage it. Use Fleet to add a Pico.'
                : root.SchedulingEditor?.hostRefresh && !scheduling ? 'Refreshing station settings after the Solar save. Reload Setup if editing stays unavailable.'
                : solarOwnsLocal && !scheduling ? 'Return to Solar to finish or discard your schedule changes.'
                : localDraft ? 'Local draft retained. Review it and choose Save retained local draft to resume saving.'
                : !initial && !localReady ? 'Reading this Pi’s saved settings. Editing remains unavailable until they load.' : '';
        }
        detail.hidden = !detail.textContent;
        status.hidden = !status.textContent;
        if(pi&&!scheduling){root.PiTargetEditors?.showTab?.([0,-1,1,2][Math.max(0,tabs.indexOf(activeTab()))]);node('setup-pi-workspace')?.setAttribute('aria-labelledby',activeTab()||tabs[0]);}
        const schedulePanel=node('setup-scheduling');
        if(schedulePanel){
            schedulePanel.hidden=!scheduling||!(showLocal||pi)||fleet||recovery;
            schedulePanel.classList.toggle('active',!schedulePanel.hidden);schedulePanel.classList.toggle('show',!schedulePanel.hidden);
            schedulePanel.inert=locked||recovery;
            if(locked||recovery||hostBlocked)root.SchedulingEditor?.hold?.();
            const target=showLocal?local:pi?current:null,key=!recovery&&!schedulePanel.hidden&&target?(showLocal?'local:':'pi:')+target.device_id:null;
            if(key!==schedulingKey){schedulingKey=key;root.SchedulingEditor?.leave?.();
                if(key){if(showLocal)retainLocal();void root.SchedulingEditor?.select?.(target,showLocal);}
                else if(own&&!localDraft)root.suspendConfigAutosave?.(false);
            }
        }
        const title = node('configPageTitle');
        if (title && (!recovery || initial)) title.textContent = insights ? 'Insights' : fleet ? 'Fleet' : (node(activeTab())?.textContent.trim() || 'Setup');
        for (const id of ['configSaveStatus','configSaveStatusHint','configSaveStatusDetail']) {
            const item = node(id);if (!item || recovery) continue;
            if (id !== 'configSaveStatusDetail') item.hidden = !own || scheduling || sharedTab || (id === 'configSaveStatusHint' && (!localReady || (!conflict && !localDraft)));
            if (id === 'configSaveStatusHint' && own) item.textContent = conflict
                ? 'Autosave is paused. Your edits are still in this tab.'
                : localDraft
                ? 'Autosave is paused. Review the retained local draft before saving it.'
                : '';
        }
    }
    function retainLocal() {
        if (choice !== 'local' || root.ControllerMode?.active) return;
        if (localReady && root.hasUnsavedLocalConfigChanges?.()) localDraft = true;
        root.suspendConfigAutosave?.(true);
    }
    function showTab(id) {
        const tab = node(id);if (tab && !tab.disabled) root.bootstrap.Tab.getOrCreateInstance(tab).show();
        render();
    }
    async function selectProfile(profile) {
        if (!node('setup-device') || root.ControllerMode?.blocked || root.ConfigurationRecovery?.active || root.PicoFirmwareSafety?.locked) return;
        if (!profile || !identity(profile.id) || !identity(profile.settings?.['Device ID'])) return;
        root.PiTargetEditors?.leave?.();
        retainLocal();current = structuredClone(profile);choice = selectionValue(profile);
        const trigger = root.document.activeElement;
        const captured = ++sequence;loading = true;render();
        if (profile.legacy_unverified || !availableProfiles().some(item => item.id === profile.id && Boolean(item.managed) === Boolean(profile.managed))) {
            root.PicoTargetEditors.leave();loading = false;render();
            if (profile.legacy_unverified) {root.DeviceCatalogUi.explore?.(choice);showTab('fleet-tab');}
            else {node('pico-target-retained').open = true;node('pico-target-feedback').textContent = 'This profile is unavailable. Retained drafts are read-only; no connection or save was attempted.';}
            return;
        }
        try {await root.PicoTargetEditors.select(profile);}
        finally {
            if (captured === sequence) {
                loading = false;render();
                if (node('fleet-tab')?.classList.contains('active')) showTab(lastTab);
                if (root.document.activeElement === trigger && trigger?.id === 'fleet-manage') node('setup-device').focus({preventScroll:true});
            }
        }
    }
    async function select(value) {
        if (root.ControllerMode?.blocked || root.ConfigurationRecovery?.active || root.PicoFirmwareSafety?.locked) {render();return;}
        if(value.startsWith('pi:')) {
            const id=value.slice(3),target=managedPis.find(item=>item.device_id===id)||retainedPis().find(item=>item.device_id===id);
            if(!target)return;retainLocal();root.PicoTargetEditors.leave();current=structuredClone(target);choice=value;const captured=++sequence;loading=true;render();
            try{await root.PiTargetEditors.select(target);}finally{if(captured===sequence){loading=false;render();if(node('fleet-tab')?.classList.contains('active'))showTab(lastTab);}}return;
        }
        if (value.startsWith('known:') || value.startsWith('managed:')) {
            const managed = value.startsWith('managed:'), id = value.slice(managed?8:6),profile = availableProfiles().find(item => item.id === id && Boolean(item.managed)===managed) || root.PicoTargetEditors.retainedProfiles().find(item => item.id === id && Boolean(item.managed)===managed);
            if (profile) await selectProfile(profile);
            return;
        }
        retainLocal();root.PiTargetEditors?.leave?.();++sequence;loading = false;choice = value;current = null;root.PicoTargetEditors.leave();
        if (value === 'local') {
            if (!localDraft && !root.ControllerMode?.active) root.suspendConfigAutosave?.(false);
            render();root.ConfigurationRecovery?.checkDriver?.();if (root.ControllerMode?.active) showTab('fleet-tab');
        } else {
            root.DeviceCatalogUi.explore?.(value);showTab('fleet-tab');
        }
    }
    async function readLocalIdentity() {
        if (inventoryReading || closed) return;inventoryReading = true;
        try {
            if (root.ControllerMode?.blocked) return;
            const controller = root.ControllerMode?.active;
            const base=root.WSPRRYPI_PATHS?.sharedApiPath || '/api/control/v1';
            const response=await root.fetch(base+'/targets',{cache:'no-store',credentials:'same-origin',redirect:'error',signal:AbortSignal.timeout(10000)});
            const value=await response.json();
            if(!response.ok||!root.WsprryControl.validControllerDocument(value,'targets'))throw Error('target_inventory_unavailable');
            let hostId = root.ControllerMode?.deviceId;
            if (!controller) {
                const ready=await root.fetch(base+'/host/readiness',{cache:'no-store',credentials:'same-origin',redirect:'error',signal:AbortSignal.timeout(10000)});
                const host=await ready.json();
                if(!ready.ok||!root.WsprryControl.validControllerDocument(host,'host-readiness'))throw Error('host_identity_unavailable');
                hostId = host.device_id;
            }
            if(closed || root.ControllerMode?.blocked)return;
            local=controller?null:value.targets.find(target=>target.device_id===hostId&&target.product==='WsprryPi')||null;
            managedPis=value.targets.filter(target=>target.product==='WsprryPi'&&target.device_id!==hostId);
            root.InsightsSetup?.inventory(local,managedPis,hostId);
            root.SchedulingEditor?.localMode?.(local);
            // Native-editor rendering can select local Scheduling immediately.
            // Publish its availability first so that selection uses this snapshot.
            root.SchedulingEditor?.targetsChanged?.([...(local?[local]:[]),...managedPis]);
            root.PiTargetEditors?.targetsChanged?.(managedPis);
            managedProfiles=value.targets.filter(target=>target.product==='WsprryPico'&&!profiles.some(profile=>profile.settings['Device ID']===target.device_id))
                .map(target=>({id:target.device_id,name:target.name,managed:true,settings:{'Device ID':target.device_id,Transport:'usb'}}));
            root.PicoTargetEditors?.managedTargetsChanged?.(managedProfiles);
            let handoff=null;
            try{handoff=JSON.parse(root.sessionStorage.getItem('wsprrypi.setup.target')||'null');}catch(_){/* Navigation hints cannot invalidate verified inventory. */}
            if(handoff&&Object.keys(handoff).join(',')==='device_id'&&identity(handoff.device_id)){
                const pi=managedPis.find(target=>target.device_id===handoff.device_id),profile=availableProfiles().find(profile=>profile.settings['Device ID']===handoff.device_id);
                if(pi||profile&&root.DeviceCatalogUi?.catalogReady){root.sessionStorage.removeItem('wsprrypi.setup.target');await select(pi?'pi:'+pi.device_id:selectionValue(profile));}
            }
        } catch (_) {
            // Discovery/absence cannot authorize an alternate owner. Retain
            // drafts, withdraw these paired observations, and await fresh data.
            root.InsightsSetup?.inventory(null,[],null);
            managedPis=[];root.PiTargetEditors?.targetsChanged?.([]);root.SchedulingEditor?.targetsChanged?.([]);
            managedProfiles=[];root.PicoTargetEditors?.managedTargetsChanged?.([]);
        } finally {
            inventoryReading=false;render();root.clearTimeout(inventoryTimer);
            if(!closed)inventoryTimer=root.setTimeout(readLocalIdentity,3000);
        }
    }
    root.SetupTargets = Object.freeze({
        get selectionEpoch() {return sequence;},
        invalidateLocal() {localReady = false;render();},
        get localSelected() {return choice === 'local' && (!root.ControllerMode || root.ControllerMode.transmitter);},
        get solarOwnsLocal() {return !!(root.SchedulingEditor?.hostRefresh || (local && root.SchedulingEditor?.ownsSettings?.(local.device_id)));},
        get localWritable() {return localReady && this.localSelected && !localDraft && !root.ConfigurationRecovery?.active && !root.PicoFirmwareSafety?.locked;},
        get retainingLocalDraft() {return localDraft;},
        get managingPi() {return choice.startsWith('pi:');},
        get managingPico() {return choice.startsWith('known:') || choice.startsWith('managed:');},
        selectProfile,render,editorChanged:render,localLoaded() {localReady = true;if(local)root.SchedulingEditor?.localMode?.(local,true);render();},
        catalogChanged(next,nearby) {
            profiles = Array.isArray(next) ? structuredClone(next.filter(item => item && identity(item.id) && identity(item.settings?.['Device ID']))) : [];
            candidates = Array.isArray(nearby) ? structuredClone(nearby.filter(item => item && typeof item.id === 'string')) : [];render();
        }
    });
    function init() {
        if (!node('setup-device')) return;initialized = true;
        // Only a real edit on a previously verified Pi creates a retained
        // draft. A connection event alone must never trigger a leave warning.
        function retainInterruptedEdit(event) {
            if (!event.isTrusted || !canDraftOffline() || !event.target.matches('input,select,textarea')) return;
            localDraft = true;
            root.suspendConfigAutosave?.(true);
            root.persistLocalConfigDraftIfPossible?.();
        }
        node('wsprform')?.addEventListener('input', retainInterruptedEdit, true);
        node('setup-device').addEventListener('change',event => {void select(event.target.value);});
        node('setup-device-reconnect').addEventListener('click',() => {if(choice.startsWith('pi:')){void select(choice);return;}const profile = availableProfiles().find(item => item.id === current?.id && Boolean(item.managed)===Boolean(current?.managed));if (profile) {node('setup-device').focus({preventScroll:true});void selectProfile(profile);}});
        node('setup-local-resume').addEventListener('click',() => {
            if (root.hasConfigRevisionConflict?.() || !root.SetupTargets.localSelected || !localReady || root.ConfigurationRecovery?.active || root.PicoFirmwareSafety?.locked) return;
            localDraft = false;root.suspendConfigAutosave?.(false);render();root.retryLocalConfigSave?.();
        });
        for (const id of [...tabs,'fleet-tab','insights-tab']) node(id)?.addEventListener('shown.bs.tab',() => {if (tabs.includes(id)) lastTab = id;render();});
        if (root.DeviceCatalogUi?.catalogReady) root.SetupTargets.catalogChanged(root.DeviceCatalogUi.savedProfiles,root.DeviceCatalogUi.nearbyDevices);
        root.addEventListener('pagehide',()=>{closed=true;root.clearTimeout(inventoryTimer);});
        root.addEventListener('pageshow',()=>{if(closed){closed=false;void readLocalIdentity();}});
        root.addEventListener('wsprry-host-status',()=>{root.clearTimeout(inventoryTimer);void readLocalIdentity();});
        render();void readLocalIdentity();
    }
    if (root.document.readyState === 'loading') root.document.addEventListener('DOMContentLoaded',init);else init();
})(typeof window === 'undefined' ? globalThis : window);
