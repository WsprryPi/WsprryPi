// SPDX-License-Identifier: MIT
(function (root) {
    'use strict';
    const node = id => root.document.getElementById('insights-' + id);
    const rows = new Map();
    const fields = (object, names) => object && typeof object === 'object' &&
        Object.keys(object).length === names.length && names.every(name => Object.hasOwn(object,name));
    const stationFields = ['package','enrollment','requested','workers','producer','startup','collector','pending','revision','upload','remote','ack','ack_origin','reassignment'];
    let controllerId = null, busy = false, review = null;
    const blocked = () => root.ControllerMode?.blocked || root.ConfigurationRecovery?.active || root.PicoFirmwareSafety?.locked;
    function origin(text) {
        if (typeof text !== 'string' || text.length > 320 || !/^https:\/\/[a-z0-9.:\[\]/-]+$/i.test(text)) return null;
        try {
            const url = new URL(text);
            const authority = text.slice(8).split('/')[0];
            if (!authority || authority.endsWith(':') || !['','/', '/v1/batches'].includes(text.slice(8 + authority.length)) ||
                url.port === '0' || !url.hostname.startsWith('[') && !url.hostname.split('.').every(label =>
                    /^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/.test(label))) return null;
            return url.origin;
        } catch (_) { return null; }
    }
    function validReading(value,binding) {
        if (!fields(value,['binding','ticket','station']) || !fields(value.binding,Object.keys(binding)) ||
            !Object.keys(binding).every(key => value.binding[key] === binding[key]) || !/^[a-f0-9]{32}$/.test(value.ticket)) return false;
        const s = value.station;
        if (!fields(s,stationFields) || typeof s.reassignment !== 'boolean') return false;
        if (s.package !== 'installed') return ['missing','unavailable'].includes(s.package) && !s.reassignment &&
            stationFields.filter(key => key !== 'package' && key !== 'reassignment').every(key => s[key] === null);
        return ['pending','ready','invalid'].includes(s.enrollment) && ['running','stopped','partial'].includes(s.workers) &&
            typeof s.requested === 'boolean' && [true,false,null].includes(s.producer) && [true,false,null].includes(s.startup) &&
            ['collector','pending','ack_origin'].every(key => s[key] === null || typeof s[key] === 'string' && origin(s[key]) === s[key]) &&
            (s.revision === null ? !s.reassignment : typeof s.revision === 'string' && /^[0-9a-f]{64}$/.test(s.revision)) &&
            [true,false,null].includes(s.upload) && (!s.upload || !!s.collector && !s.pending && s.requested && s.enrollment === 'ready') &&
            ([null,'accepted','withheld'].includes(s.remote) || typeof s.remote === 'string' && /^[1-5][0-9]{2}$/.test(s.remote)) &&
            (s.ack === null || Number.isSafeInteger(s.ack) && s.ack >= 0 && s.ack <= 253402300799);
    }
    function describe(s) {
        if (s.package === 'missing') return 'Station package missing. Install the Insights station package on this Pi.';
        if (s.package !== 'installed') return 'Station control unavailable. Forwarding state unknown.';
        const flag = value => value === null ? 'unknown' : value ? 'on' : 'off';
        return ['Station package installed.', 'Enrollment '+s.enrollment+'.',
            'Forwarding requested '+flag(s.requested)+'. Workers '+s.workers+'.',
            'Observation option at startup '+flag(s.startup)+', in running process '+flag(s.producer)+'.',
            typeof s.producer === 'boolean' && typeof s.startup === 'boolean' && s.producer !== s.startup ? 'Startup change awaits a restart.' : '',
            s.collector ? 'Enrolled collector '+s.collector+'.' : 'Collector enrollment unavailable.',
            s.pending ? 'Awaiting enrollment at '+s.pending+'.' : '',
            s.upload === null ? '' : s.upload ? 'Uploads permitted.' : 'Uploads on hold.',
            s.remote ? 'Last delivery result for this enrollment was '+s.remote+'.' : '',
            s.ack === null ? 'No collector acknowledgment available.' : 'Last acknowledgment '+new Date(s.ack*1000).toISOString()+
                (s.ack_origin ? ' from '+s.ack_origin : ' (collector unknown)')+'.'
        ].filter(Boolean).join(' ');
    }
    function selected() { return Array.from(rows.values()).filter(row => row.check.checked); }
    function actions() {
        const items = selected(), locked = busy || !!review || blocked();
        for (const action of ['read','enable','disable','reassign']) node(action).disabled = locked || !items.length;
        node('address').disabled = busy || !!review;
        node('empty').hidden = rows.size > 0;
        for (const row of rows.values()) row.check.disabled = busy || !!review;
        if (!busy && !review && !dueVisible) displayAvailability(false);
    }
    // Discovery never calls the ticket-producing station status resource.
    let firstDeadline, refreshTimer, cycle = 0, parked = false, initial = true, dueVisible = false;
    let inventoryHost = null;
    function displayAvailability(visible) {
        if (root.ConfigurationRecovery?.initializing) visible = false;
        dueVisible = visible;
        const tab = node('tab'), item = tab.parentElement;
        if (!visible && (busy || review)) return;
        if (!visible && tab.classList.contains('active')) {
            const fleet = document.getElementById('fleet-tab');
            const moveFocus = document.activeElement === tab || node('pane').contains(document.activeElement);
            root.bootstrap.Tab.getOrCreateInstance(fleet).show();
            if (moveFocus) fleet.focus();
        }
        tab.disabled = !visible;
        item.hidden = !visible;
    }
    async function packageRead(path, host, signal) {
        const base = root.WSPRRYPI_PATHS?.sharedApiPath || '/api/control/v1';
        const response = await root.fetch(base + path, {credentials:'same-origin', cache:'no-store', redirect:'error', signal});
        if (!response.ok) return 'unknown';
        const value = await response.json();
        return fields(value,['device_id','package']) && value.device_id === host &&
            ['installed','missing'].includes(value.package) ? value.package : 'unknown';
    }
    async function refreshAvailability() {
        clearTimeout(refreshTimer);
        const generation = ++cycle;
        if (parked || root.ConfigurationRecovery?.initializing) return;
        let host = root.ControllerMode?.deviceId || inventoryHost;
        const local = root.ControllerMode?.transmitter;
        let station = local ? 'unknown' : 'missing', paired = 'unknown';
        const signal = AbortSignal.timeout(5000);
        const update = () => {
            if (generation !== cycle) return;
            if (station === 'installed' || paired === 'installed') displayAvailability(true);
            else if (station === 'missing' && paired === 'missing') displayAvailability(false);
            else if (!initial) displayAvailability(true);
        };
        const read = async (path, accept) => {
            let state = 'unknown';
            try { state = await packageRead(path,host,signal); } catch (_) {}
            accept(state);
            if (state === 'installed') update();
        };
        const jobs = [];
        if (!host && local) {
            // A failure to enumerate live targets must not suppress the local Pi check.
            try {
                const base = root.WSPRRYPI_PATHS?.sharedApiPath || '/api/control/v1';
                const response = await root.fetch(base+'/host/readiness',{cache:'no-store',credentials:'same-origin',redirect:'error',signal});
                const value = await response.json();
                if (response.ok && root.WsprryControl.validControllerDocument(value,'host-readiness') && value.role === 'transmitter') host = value.device_id;
            } catch (_) {}
            if (generation !== cycle) return;
        }
        if (host && !root.ControllerMode?.blocked) {
            jobs.push(read('/host/pairing/insights-presence', state => paired = state));
            if (local) jobs.push(read('/targets/'+host+'/insights-presence', state => station = state));
        }
        Promise.all(jobs).then(() => {
            if (generation !== cycle) return;
            update();
            if ((station === 'missing' && paired === 'missing') || station === 'installed' || paired === 'installed') {
                clearTimeout(firstDeadline);
                initial = false;
            }
            refreshTimer = setTimeout(refreshAvailability, 3000);
        });
    }
    function startAvailability() {
        initial = true;
        firstDeadline = setTimeout(() => { initial = false; displayAvailability(true); }, 5000);
        refreshAvailability();
    }
    function inventory(local, remote, host) {
        if (!node('setup')) return;
        if (host !== inventoryHost) {
            inventoryHost = host;
            refreshAvailability();
        }
        if (host && host !== controllerId) {
            controllerId = host;
            try { node('address').value = origin(localStorage.getItem('wsprrypi.insights.'+host)) || ''; } catch (_) {}
        }
        const live = new Set();
        for (const target of [...(local ? [local] : []), ...remote]) {
            const id = target.device_id;
            if (!/^[a-f0-9]{32}$/.test(id) || target.product !== 'WsprryPi') continue;
            live.add(id);
            let row = rows.get(id);
            if (!row) {
                const section = document.createElement('div'), label = document.createElement('label');
                const check = document.createElement('input'), name = document.createElement('span'), status = document.createElement('p');
                const labelText = document.createElement('span'), identity = document.createElement('small');
                identity.className = 'd-block font-monospace text-body-secondary';
                identity.textContent = id;
                labelText.append(name,identity);
                section.className = 'py-2 border-bottom text-break';
                label.className = 'form-check-label d-inline-flex align-items-baseline gap-2';
                check.type = 'checkbox'; check.className = 'form-check-input'; check.addEventListener('change', actions);
                status.className = 'form-text my-1'; status.setAttribute('role','status');
                label.append(check,labelText); section.append(label,status); node('stations').append(section);
                row = {id,section,check,name,status,live:true}; rows.set(id,row);
                status.textContent = 'Status has not been read.';
            }
            row.name.textContent = target === local ? 'This Pi' : target.name;
            row.local = target === local; row.live = true;
        }
        for (const row of rows.values()) {
            if (live.has(row.id)) continue;
            row.live = false;
            if (!row.check.checked && !busy && !review) { row.section.remove(); rows.delete(row.id); }
            else row.status.textContent = 'Station unavailable. Current forwarding state unknown.';
        }
        actions();
    }
    async function readOnce(row) {
        if (!row.live || blocked()) throw Error('station_unavailable');
        const api = root.ConfigurationRecoveryClient.create({base:root.WSPRRYPI_PATHS?.sharedApiPath || '/api/control/v1'});
        const {data:context} = await api.targetRequest(row.id,'context');
        if (context.target.product !== 'WsprryPi' || context.binding.device_id !== row.id || context.gateway !== null ||
            (row.local ? context.authorization !== null : !context.authorization)) throw Error('target_mismatch');
        const value = await api.insights(row.id,context.binding);
        if (!row.live || blocked()) throw Error('station_unavailable');
        return {api,value};
    }
    async function preview(action) {
        if (busy || review || blocked()) return;
        const items = selected(), collector = action === 'disable' || action === 'read' ? null : origin(node('address').value);
        if (!collector && ['enable','reassign'].includes(action)) {
            node('address').setAttribute('aria-invalid','true');
            node('address-error').hidden = false;
            node('address-error').textContent = 'Enter an HTTPS host address, such as https://insights.example.org.';
            node('address').focus(); return;
        }
        busy = true; actions();
        const prepared = [];
        for (const row of items) {
            row.status.textContent = 'Reading station status…';
            try {
                const {api,value} = await read(row), s = value.station;
                row.status.textContent = describe(s);
                if (action === 'read' || s.package !== 'installed') continue;
                if (['enable','reassign'].includes(action) && s.revision && !s.reassignment) {
                    row.status.textContent += ' Complete the local Insights Pi identity enrollment, then read status again.'; continue;
                }
                if (action === 'enable' && !s.reassignment) {
                    row.status.textContent += ' A station package with collector verification is required to enable from Setup.'; continue;
                }
                if (action === 'enable' && (s.pending || s.collector) !== collector) {
                    row.status.textContent += ' Review collector enrollment before enabling.'; continue;
                }
                if (action === 'reassign' && !s.reassignment) {
                    row.status.textContent += ' This station package does not support collector reassignment.'; continue;
                }
                if (action === 'enable' && s.producer !== true || action === 'disable' && s.producer === true)
                    row.status.textContent += ' A transmitter restart may be needed after the active frame finishes.';
                prepared.push({row,api,value});
            } catch (_) { row.status.textContent = 'Station unavailable. Current forwarding state unknown.'; }
        }
        busy = false;
        if (action !== 'read' && prepared.length) {
            review = {action,collector,prepared};
            const names = prepared.map(({row,value}) => row.name.textContent+' ('+row.id+')'+
                (action === 'reassign' ? ' from '+(value.station.collector || 'no verified collector') : '')).join(', ');
            const text = action === 'reassign' ? 'Change enrollment and send the retained backlog to '+collector :
                action === 'enable' ? 'Enable forwarding to '+collector : 'Disable forwarding and retain queued observations';
            node('review').textContent = text+' for '+names+'?';
            node('confirmation').hidden = false; node('confirm').focus();
        }
        node('message').textContent = action === 'read' ? 'Status read finished.' :
            prepared.length+' of '+items.length+' selected stations ready for confirmation.';
        actions();
    }
    async function read(row) {
        // Inventory refresh and paired management can contend for the same Pi.
        // Each retry repeats only the bound context and status reads.
        for (const delay of [0,750,2000,5000]) {
            if (delay) await new Promise(resolve => root.setTimeout(resolve,delay));
            if (blocked() || rows.get(row.id) !== row) throw Error('station_unavailable');
            try { return await readOnce(row); }
            catch (error) {
                if (blocked() || (row.live && error.message !== 'station_unavailable' &&
                    !['capacity','authority_pending','transport_unavailable'].includes(error.code))) throw error;
            }
        }
        throw Error('readback_unavailable');
    }
    async function apply() {
        if (!review || busy || blocked()) return;
        const {action,collector,prepared} = review;
        review = null; busy = true; node('confirmation').hidden = true; actions();
        if (collector && controllerId) {
            try { localStorage.setItem('wsprrypi.insights.'+controllerId,collector); } catch (_) {}
        }
        for (const {row,api,value} of prepared) {
            if (!row.live || blocked()) { row.status.textContent = 'Station unavailable. Change was not sent.'; continue; }
            let replied = false;
            try {
                await api.insights(row.id,value.binding,{binding:value.binding,ticket:value.ticket,action,collector});
                replied = true;
            } catch (_) { /* A lost reply may follow a saved change. Always read back. */ }
            try {
                const next = await read(row);
                const same = next.value.binding.boot_id === value.binding.boot_id &&
                    next.value.binding.connection_generation === value.binding.connection_generation &&
                    next.value.binding.profile_generation === value.binding.profile_generation;
                const s = next.value.station;
                const matches = action === 'reassign' ? (s.pending || s.collector) === collector :
                    s.requested === (action === 'enable') && (action !== 'enable' || (s.pending || s.collector) === collector);
                const outcome = document.createElement('strong');
                outcome.className = 'd-block text-body';
                outcome.textContent = same && matches ? (replied ? 'Change saved.' : 'Requested state observed after an unconfirmed response.') :
                    'Change unconfirmed. Review current state.';
                if (same && matches && action === 'reassign' && s.pending) outcome.textContent = 'Destination saved. Enrollment pending.';
                row.status.replaceChildren(outcome,document.createTextNode(describe(s)));
            } catch (_) { row.status.textContent = 'Change unconfirmed. Station unavailable. Read station status before trying again.'; }
        }
        busy = false; actions(); node('message').textContent = 'Review the result beside each selected station.';
        node(action).focus();
    }
    root.InsightsSetup = {inventory,validReading,refreshControls() {
        if (node('setup')) actions();
    }};
    function init() {
        if (!node('setup')) return;
        startAvailability();
        root.addEventListener('wsprry-host-status',refreshAvailability);
        root.addEventListener('pagehide',() => {parked=true; ++cycle; clearTimeout(firstDeadline); clearTimeout(refreshTimer);});
        root.addEventListener('pageshow',event => {if(event.persisted){parked=false; startAvailability();}});
        node('address').addEventListener('input',() => {
            node('address').removeAttribute('aria-invalid');
            node('address-error').hidden = true; node('address-error').textContent = '';
        });
        node('form').addEventListener('submit', event => event.preventDefault());
        for (const action of ['read','enable','disable','reassign']) node(action).addEventListener('click',() => void preview(action));
        node('confirm').addEventListener('click',() => void apply());
        node('cancel').addEventListener('click',() => {
            if (!review) return;
            const action = review.action;
            review = null; node('confirmation').hidden = true;
            node('message').textContent = 'Change canceled.'; actions(); node(action).focus();
        });
    }
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded',init); else init();
})(window);
