// SPDX-License-Identifier: MIT
(function(root){
    'use strict';if(!root.document)return;
    const node=id=>root.document.getElementById('schedule-'+id),copy=value=>structuredClone(value),entries=new Map();
    let selected=null,available=new Set(),serial=0,epoch=0;
    const el=(tag,classes,text)=>{const n=root.document.createElement(tag);if(classes)n.className=classes;if(text!==undefined)n.textContent=text;return n;};
    function tell(item,text){if(item.requestEpoch!==epoch)return;item.feedback=text;if(selected===item){node('feedback').textContent=text;}}
    const solarHint='Solar scheduling is enabled. Periods without frequencies use this Basic list. Leave it blank to save 0 and skip those periods.';
    let localKey='',localRead=0,localSolar=false;
    function showLocalMode(solarEnabled){
        const field=root.document.getElementById('frequencies'),hint=root.document.getElementById('frequencies-hint');
        if(!field||!hint||root.ConfigurationRecovery?.active)return;
        localSolar=!!solarEnabled;
        field.required=!localSolar;
        if(solarEnabled){
            hint.dataset.basicText??=hint.textContent;
            hint.textContent=solarHint;
        }else if(hint.dataset.basicText!==undefined){
            hint.textContent=hint.dataset.basicText;
            delete hint.dataset.basicText;
        }
    }
    // Signal Setup can open before Scheduling. Read only verified local settings
    // without opening an editor, taking ownership of a draft, or sending a save.
    async function localMode(target,refresh=false){
        const key=target&&[target.device_id,target.connection_generation,target.profile_generation,root.ControllerMode?.verificationEpoch].join('/');
        if(root.ConfigurationRecovery?.active||(!refresh&&key===localKey))return;
        localKey=key;const request=++localRead;
        showLocalMode(false);
        if(!target||root.ControllerMode?.blocked)return;
        const verification=root.ControllerMode?.verificationEpoch;
        const item=entries.get(target.device_id);
        if(item?.local&&item.inputs&&item.changed){showLocalMode(item.savedSolar);return;}
        try{
            const client=root.PiTargetClient.create({device:target.device_id,local:true,base:root.WSPRRYPI_PATHS?.sharedApiPath||'/api/control/v1'});
            const settings=await client.read();
            if(request===localRead&&!root.ControllerMode?.blocked&&verification===root.ControllerMode?.verificationEpoch)
                showLocalMode(settings.saved.scheduling.solar.enabled);
        }catch{if(request===localRead)localKey='';}
    }
    const periodNames={day:'Day',night:'Night',morning:'Morning Gray Line',evening:'Evening Gray Line'};
    function stationGrid(candidate){
        const grid=candidate.configuration.WSPR['Grid Square'];
        const match=/^[ \t\r\n\f\v]*([A-R]{2}[0-9]{2}(?:[A-X]{2}(?:[0-9]{2})?)?)[ \t\r\n\f\v]*$/i.exec(grid);
        return match?match[1].toUpperCase():null;
    }
    function row(parent,label,type,value,hint=''){
        const wrap=el('div','mb-3'),l=el('label','form-label',label),input=el('input',type==='checkbox'?'form-check-input ms-2':'form-control'),help=el('div','form-text',hint),id='schedule-field-'+(++serial);
        input.id=id;l.htmlFor=id;input.type=type;if(type==='checkbox')input.checked=value;else input.value=value??'';
        if(type==='checkbox'){
            wrap.className='form-check form-switch';
            input.className='form-check-input';input.setAttribute('role','switch');
            l.className='form-check-label';
        }
        help.id=id+'-hint';input.setAttribute('aria-describedby',help.id);input.autocomplete='off';if(type==='checkbox')wrap.append(input,l,help);else wrap.append(l,input,help);parent.append(wrap);return input;
    }
    function validSolar(item,solar){
        const context=item.client.context,candidate=item.client.draft;candidate.scheduling.solar=solar;
        return root.WsprryControl.validControllerDocument({contract:root.WsprryControl.contract,schema:'target-save',binding:context.binding,capability_revision:context.capability_revision,expected_revision:item.client.current.revision,operation_id:'0'.repeat(32),candidate},'target-save');
    }
    function policyText(candidate){
        const schedule=candidate.scheduling,solar=schedule.solar,lines=['Signal Setup mode: '+candidate.configuration.Operation.Mode,'Solar selection: '+(solar.enabled?'on':'off'),'Target locator: '+(stationGrid(candidate)||'not set')];
        lines.push('Station frequency profile '+candidate.configuration.WSPR['Frequency Profile']);
        for(const name of ['day','night','morning','evening']){
            const period=solar[name],list=period.wspr_override||candidate.configuration.WSPR;
            lines.push(name+': '+(Object.hasOwn(period,'enabled')?(period.enabled?'on':'off')+'; elevation ['+period.lower_mdeg/1000+', '+period.upper_mdeg/1000+') degrees':period.allow?'allow':'skip'));
            lines.push('  WSPR '+(period.wspr_override?'override':'inherits')+': '+list.Frequency+'; band preferences '+JSON.stringify(list['Band Preferences']));
            lines.push('  CW base '+(period.cw_base_hz?'override: '+period.cw_base_hz:'inherits: '+candidate.configuration.CW['Base Frequency'])+' Hz; saved shift '+candidate.configuration.CW['Shift Hz']+' Hz');
        }
        return lines.join('\n');
    }
    function render(){
        const item=selected,c=item?.client,exists=!!c,locked=root.ConfigurationRecovery?.active||root.PicoFirmwareSafety?.locked;
        const connected=exists&&!c.paused&&!c.busy&&!item.busy&&available.has(c.device)&&!locked;
        const capable=connected&&c.context?.capabilities.some(v=>v.resource==='pi-scheduling'&&v.write);
        node('fields').inert=!connected;
        const solarEnabled=!!item?.inputs?.solar.checked;
        const dirty=!!(item?.changed||c?.dirty);
        const pending=!!c?.operation;
        if(item?.fields){
            item.fields.disabled=!capable;
            item.modeLegend.textContent=(c.paused&&dirty?'Draft mode · ':'Signal Setup mode: ')+item.mode;
            item.solarFields.hidden=!solarEnabled;
            item.solarFields.disabled=!solarEnabled;
            item.basic.hidden=solarEnabled;
            item.basicLabel.classList.toggle('fw-bold',!solarEnabled);
            item.inputs.solar.labels[0].classList.toggle('fw-normal',!solarEnabled);
            item.warning.textContent=item.periods.some(period=>period.toggle.checked)?'':
                'All periods are off. Turn on at least one period to allow transmissions.';
            item.inputs.solar.setAttribute('aria-describedby',solarEnabled?'schedule-description':'schedule-basic');
            for(const period of item.periods){
                // Let the operator repair a retained error without enabling transmissions.
                const invalid=!!period.fields.querySelector('[aria-invalid=true]');
                if(period.toggle.checked)period.repairing=false;
                else if(invalid)period.repairing=true;
                period.fields.disabled=!period.toggle.checked&&!period.repairing;
                period.fields.hidden=period.fields.disabled;
                period.heading.textContent=periodNames[period.name]+': '+(period.toggle.checked?'Enabled':'Disabled');
            }
            if(item.local&&item.requestEpoch===epoch){++localRead;showLocalMode(item.savedSolar);}
        }
        if(item?.fields&&c.paused&&!dirty&&!pending)item.basic.hidden=true;
        node('actions').hidden=!exists||(!solarEnabled&&!dirty&&!pending&&!!item?.fields&&!c.paused);
        node('save').hidden=!solarEnabled&&!dirty;
        node('cancel').disabled=!exists||pending||c.busy||item.busy||locked||!available.has(c.device);
        node('save').disabled=!!root.ControllerMode?.blocked||!capable||!item.valid||!c.dirty||!c.context.capabilities.some(v=>v.resource==='pi-config'&&v.write);
        node('check').hidden=!c?.operation;node('check').disabled=!exists||c.busy||item?.busy||locked;
        node('recovery').hidden=!c?.operation;node('read-review').disabled=!exists||c.busy||item?.busy||locked;
        node('confirm-review').disabled=!item?.review||!exists||c.busy||item?.busy||locked;
        root.SetupTargets?.editorChanged?.();
    }
    function build(item){
        const draft=item.client.draft;if(!draft)return;
        item.baseline=editScope(item.client);
        item.panel.replaceChildren();item.inputs={};item.periods=[];
        const fields=el('fieldset');item.fields=fields;item.panel.append(fields);
        item.inputs.solar=row(fields,'Solar','checkbox',draft.scheduling.solar.enabled);
        const toggle=item.inputs.solar.parentElement;
        toggle.classList.add('mb-0');
        const modes=el('div','d-flex align-items-center gap-2');
        fields.prepend(modes);
        item.basicLabel=el('span','form-check-label','Basic');
        modes.append(item.basicLabel,toggle);
        const mode=draft.configuration.Operation.Mode;item.mode=mode;
        const wspr=mode==='WSPR';
        item.basic=el('p','form-text mt-2 mb-0',wspr?'Edit Basic frequencies in Setup → Signal Setup → WSPR Transmission Plan. The station uses each frequency in order, then repeats the list.':'Manage '+mode+' frequencies and timing in Signal Setup.');
        item.basic.id='schedule-basic';fields.append(item.basic);
        const solarFields=el('fieldset','mt-3');item.solarFields=solarFields;fields.append(solarFields);
        solarFields.id='schedule-periods';
        item.inputs.solar.setAttribute('aria-controls',solarFields.id);
        item.modeLegend=el('legend','h5 mb-2');
        item.modeLegend.id='schedule-signal-mode';
        solarFields.append(item.modeLegend);
        const description=el('p','config-panel__summary mb-3',
            'The Pi calculates sunrise and sunset from the grid locator in Station Setup. '+
            (wspr?'All periods use Frequency Profile, Random Offset, and Planning Mode from Signal Setup. ':'')+
            'Open a period to set its frequencies, or leave them blank to use the saved Signal Setup values.');
        description.id='schedule-description';
        solarFields.append(description);
        item.warning=el('p','form-text text-warning-emphasis');
        item.warning.setAttribute('role','status');
        solarFields.append(item.warning);
        for(const name of ['day','night','morning','evening']){
            const original=copy(draft.scheduling.solar[name]),group=el('details','py-3 border-top'),heading=el('summary','h5',name[0].toUpperCase()+name.slice(1));group.append(heading);
            const gray=Object.hasOwn(original,'enabled'),toggle=row(group,gray?'Use this period':'Allow transmissions','checkbox',gray?original.enabled:original.allow);
            const inside=el('fieldset','schedule-period-fields mt-3');group.append(inside);const values={name,original,toggle,fields:inside,heading};
            if(gray){inside.append(el('p','form-text mb-2 schedule-wide','Choose the sun’s angle above the horizon. Negative angles are below the horizon. The period includes the lower limit and ends at the upper limit.'));values.lower=row(inside,'Sun’s Lower Angle (°)','text',String(original.lower_mdeg/1000));values.upper=row(inside,'Sun’s Upper Angle (°)','text',String(original.upper_mdeg/1000));}
            if(wspr){
                values.wspr=row(inside,'WSPR Frequencies','text',original.wspr_override?.Frequency||'',wsprFrequencyHint);
                values.wspr.parentElement.classList.add('schedule-wide');
            }else{
                const hint={QRSS:'Set the QRSS carrier frequency.',FSKCW:'Set the space frequency. Signal Setup supplies the shift.',DFCW:'Set the dot frequency. Signal Setup supplies the shift.'};
                values.cw=row(inside,'CW Base Frequency (Hz)','text',original.cw_base_hz||'',hint[mode]);
            }
            item.periods.push(values);solarFields.append(group);
        }
        item.panel.removeAttribute('aria-invalid');item.changed=false;item.valid=true;item.panel.oninput=()=>update(item);item.panel.onchange=()=>update(item);
    }
    function parse(item){
        const draft=item.client.draft,baseline=draft.scheduling.solar,solar=copy(baseline),errors=[];
        for(const input of item.panel.querySelectorAll('input,select')){input.removeAttribute('aria-invalid');const old=item.panel.querySelector('#'+input.id+'-error');old?.remove();input.setAttribute('aria-describedby',input.getAttribute('aria-describedby')?.split(' ').filter(id=>!id.endsWith('-error')).join(' ')||'');}
        const invalid=(input,message)=>{
            input.setAttribute('aria-invalid','true');const error=el('div','form-text scheduling-field-error',message);error.id=input.id+'-error';input.after(error);input.setAttribute('aria-describedby',(input.getAttribute('aria-describedby')+' '+error.id).trim());
            const group=input.closest('details');if(group)group.open=true;errors.push(message);
        };
        const check=(input,message,apply)=>{const probe=copy(baseline);apply(probe);if(!validSolar(item,probe))invalid(input,message);};
        solar.enabled=item.inputs.solar.checked;
        // A stale location alone is not an operator edit, even after a rejected save.
        solar.location.locator=item.client.current.saved.scheduling.solar.location.locator;
        for(const p of item.periods){const value=solar[p.name],label=periodNames[p.name];if(Object.hasOwn(value,'enabled')){
            value.enabled=p.toggle.checked;
            const number=input=>{
                if(!/^-?(?:0|[1-9][0-9]*)(?:\.[0-9]{1,3})?$/.test(input.value)||Math.abs(Number(input.value))>90){invalid(input,label+': use elevation degrees from −90 through +90, with up to three decimals.');return null;}
                return Math.round(Number(input.value)*1000);
            };
            value.lower_mdeg=number(p.lower);value.upper_mdeg=number(p.upper);
            if(value.lower_mdeg!==null&&value.upper_mdeg!==null&&value.lower_mdeg>=value.upper_mdeg){invalid(p.lower,label+': lower elevation must be below upper elevation.');invalid(p.upper,label+': upper elevation must be above lower elevation.');}
        }else value.allow=p.toggle.checked;
            // The copied period retains the inactive mode's complete saved override.
            if(p.wspr){
                const original=p.original.wspr_override,station=draft.configuration.WSPR;
                const changed=p.wspr.value!==(original?.Frequency??'');
                if(!changed)value.wspr_override=copy(original);
                else value.wspr_override=p.wspr.value.trim()?{
                    Frequency:p.wspr.value,'Frequency Profile':station['Frequency Profile'],
                    'Band Preferences':copy((original||station)['Band Preferences'])
                }:null;
                const error=value.wspr_override&&changed
                    ? wsprFrequencyError(p.wspr.value,draft.configuration.Operation['Transmit Backend'],
                        value.wspr_override['Band Preferences'],draft.configuration.GPIO['Use Direct PPS Calibration']) : '';
                if(error)invalid(p.wspr,label+' WSPR Frequencies — '+error);
                else check(p.wspr,label+': check the WSPR frequencies or leave the list blank.',probe=>probe[p.name].wspr_override=value.wspr_override);
            }else{
                value.cw_base_hz=p.cw.value||null;
                check(p.cw,label+': use positive CW base Hz with up to nine decimal places and no trailing fractional zeros, or leave blank.',probe=>probe[p.name].cw_base_hz=value.cw_base_hz);
            }
        }
        if(errors.length)throw Error(errors[0]);return solar;
    }
    function update(item){
        if(selected!==item||item.busy||item.client.paused)return;item.changed=true;item.review=false;
        try{item.client.setSolar(parse(item));item.valid=true;item.changed=item.client.dirty;tell(item,item.changed?'Choose Save schedule to apply your changes.':'');}
        catch(error){item.valid=false;tell(item,!item.inputs.solar.checked?'Turn Solar back on to correct the highlighted entries, or select Cancel to reload saved settings.':error.message&&error.code===undefined?error.message:'Correct the scheduling values before saving. Disabled periods are validated too.');}
        item.panel.setAttribute('aria-invalid',String(!item.valid));render();
    }
    const unconfirmed='Select Check save status to see whether the Pi saved your changes.';
    async function run(action){const item=selected;if(!item||item.busy||root.ControllerMode?.blocked)return;const requestEpoch=epoch;item.busy=true;item.requestEpoch=requestEpoch;render();try{await action(item);}catch(error){
            if(item.awaitingReadback){
                item.client.pause();
                if(error.code==='revision_conflict'){
                    item.awaitingReadback=false;
                    tell(item,'Schedule saved, but the station settings changed again. Review your draft before discarding it.');
                }else tell(item,'Schedule saved. Could not reload station settings. Reconnect and reopen Scheduling.');
                return;
            }
            tell(item,({capacity:'The device is busy. Your draft and earlier request are retained. Try again.',management_busy:'A request is still finishing. Keep this draft and check again.',candidate_invalid:'The Pi rejected the schedule. Your changes are still here. Check the station log for the reason.',unsupported_resource:'This Pi cannot save schedules right now. Your changes are still here.',target_context_unavailable:'Reconnect to the Pi and reopen Scheduling before editing.',revision_conflict:'Saved values changed. Your draft is retained. Select Cancel to replace it with saved settings.',authority_pending:'The Pi is checking its saved configuration. Your draft is retained.',connection_changed:'Connection changed. Your draft is retained. Reconnect the selected device.'})[error.code]||(item.client.operation?unconfirmed:'Could not load station settings. Check the connection and reopen Scheduling.'));}finally{item.busy=false;if(requestEpoch!==epoch||!available.has(item.client.device))item.client.pause();if(selected===item)render();}}
    function editScope(client){
        const {binding,capability_revision,authorization}=client.context;
        return JSON.stringify([binding.device_id,binding.boot_id,binding.connection_generation,
            binding.profile_generation,capability_revision,authorization?.pair_id,
            authorization?.authorization_generation,client.current.revision]);
    }
    // A schedule PUT includes the entire station configuration and the other
    // mode's overrides. Comparing a prior receipt never authorizes replacing them.
    function protectedSettings(candidate){
        const inactive=candidate.configuration.Operation.Mode==='WSPR'?'cw_base_hz':'wspr_override';
        const overrides=Object.keys(periodNames).map(name=>candidate.scheduling.solar[name][inactive]);
        return JSON.stringify([candidate.configuration,overrides],(_,value)=>
            value&&typeof value==='object'&&!Array.isArray(value)
                ? Object.fromEntries(Object.keys(value).sort().map(key=>[key,value[key]])) : value);
    }
    async function read(item,replacement=null){
        const client=replacement||item.client;
        await client.read({useConfirmedSettings:!!item.awaitingReadback&&!replacement});
        // Cancel uses a fresh client, so it cannot see the previous save receipt.
        if(replacement&&item.awaitingReadback&&client.current.revision!==item.awaitingReadback&&
            client.current.revision===item.client.current.revision){
            throw Object.assign(Error('connection_changed'),{code:'connection_changed'});
        }
        if(!replacement&&client.dirty&&protectedSettings(client.draft)!==protectedSettings(client.current.saved)){
            client.pause();
            throw Object.assign(Error('revision_conflict'),{code:'revision_conflict'});
        }
        // Invalid text only lives in the form. Never rebase it on another
        // station revision just because the last parsed draft was clean.
        if(!replacement&&item.changed&&!item.valid&&item.baseline!==editScope(client)){
            client.pause();
            throw Object.assign(Error('revision_conflict'),{code:'revision_conflict'});
        }
        // Keep the target binding check before unlocking a retained draft.
        if(!item.awaitingReadback)try{await client.status();}
        catch(error){if(error.code==='connection_changed'){client.pause();throw error;}}
        if(selected!==item||item.requestEpoch!==epoch||!available.has(client.device))return;
        item.awaitingReadback=false;
        if(replacement){item.client=client;item.changed=false;item.review=false;}
        if(item.valid&&!client.operation&&!client.dirty)item.changed=false;
        if(item.valid)item.baseline=editScope(client);
        if(!item.changed)build(item);
        item.savedSolar=client.current.saved.scheduling.solar.enabled;
        tell(item,client.operation?unconfirmed:!item.valid&&!item.inputs.solar.checked?'Turn Solar back on to correct the highlighted entries, or select Cancel to reload saved settings.':
            item.changed||client.dirty?'Your unsaved changes are still here.':'');
    }
    root.SchedulingEditor=Object.freeze({
        localMode,solarHint,
        localSolarEnabled(){
            return localSolar&&!root.ConfigurationRecovery?.active&&!root.ControllerMode?.blocked;
        },
        pairedRead(device,solarEnabled){
            const item=entries.get(device);
            if(item&&!item.local)item.savedSolar=solarEnabled;
        },
        solarFor(device){
            const item=entries.get(device);
            return item?.savedSolar;
        },
        get state(){return selected?{device:selected.client.device,pending:!!selected.client.operation,paused:selected.client.paused,changed:selected.changed}:null;},
        retainedTargets({remoteOnly=false}={}){return [...entries.values()].filter(i=>(!remoteOnly||!i.local)&&(i.changed||i.client.dirty||i.client.operation)).map(i=>copy(i.target));},
        targetsChanged(targets){available=new Set(targets.map(t=>t.device_id));if(selected&&!available.has(selected.client.device)){selected.client.pause();tell(selected,'This Pi is unavailable. Reconnect and reopen Scheduling to resume editing.');}render();},
        leave(){++epoch;if(selected)selected.client.pause();selected=null;},
        async select(target,local=false){
            const generation=++epoch;if(selected)selected.client.pause();let item=entries.get(target.device_id);
            if(!item){if(entries.size>=64){
                selected=null;node('fields').replaceChildren();
                node('review-values').textContent='';
                node('feedback').textContent='Scheduling draft limit reached for this page. All 64 target entries are retained. Return to a retained target to resolve or copy needed drafts before reloading. No settings were sent.';render();return;
            }item={target:copy(target),client:root.PiTargetClient.create({device:target.device_id,local,base:root.WSPRRYPI_PATHS?.sharedApiPath||'/api/control/v1'}),panel:el('div'),local,busy:false,changed:false,valid:false,periods:[]};entries.set(target.device_id,item);}
            selected=item;node('fields').replaceChildren(item.panel);node('feedback').textContent=item.feedback||'Loading schedule…';node('review-values').textContent='';item.review=false;render();
            if(!available.has(target.device_id)){item.requestEpoch=generation;item.client.pause();tell(item,'This Pi is unavailable. Its scheduling draft and earlier request are retained read-only. Selection does not reconnect or send settings.');render();return;}
            await run(read);if(generation!==epoch)item.client.pause();
        }
    });
    async function resumeRejected(item){
        // Revalidate the binding and revision before unlocking the retained draft.
        if(item.client.operation||selected!==item||item.requestEpoch!==epoch||!available.has(item.client.device))return;
        try{await read(item);}
        catch(error){
            if(error.code==='revision_conflict')throw error;
            tell(item,'The Pi rejected the schedule. Your draft is retained. Reopen Scheduling to resume editing.');
            return;
        }
        tell(item,'The Pi rejected the schedule. Your changes are still here. Check the station log for the reason.');
    }
    async function handleSaveResult(item,result,checking=false){
        if(checking&&item.client.operation?.foreign){
            tell(item,'This result belongs to an earlier request. Your draft was not saved. Select Compare settings before continuing.');
            return;
        }
        if(result.state==='rejected'){
            await resumeRejected(item);
            return;
        }
        if(result.state!=='committed'){
            tell(item,checking?'The earlier save is still unconfirmed. Select Compare settings to review it.':unconfirmed);
            return;
        }
        // The receipt confirms the write even if the following read fails.
        item.savedSolar=item.inputs.solar.checked;
        item.changed=false;
        item.awaitingReadback=result.revision;
        // Retry only the read, never the write. A committed receipt remains
        // authoritative even when the controller is briefly unavailable.
        for(let attempt=0;attempt<3;++attempt){
            if(selected!==item||item.requestEpoch!==epoch||!available.has(item.client.device))return;
            try{await read(item);break;}
            catch(error){
                if(attempt===2||!(error instanceof TypeError)&&!['transport_unavailable','management_busy','connection_changed'].includes(error.code))throw error;
                tell(item,'Schedule saved. Loading station settings…');
                await new Promise(resolve=>setTimeout(resolve,250*(attempt+1)));
            }
        }
        if(!item.client.dirty)tell(item,'Schedule saved.');
    }
    function init(){if(!node('fields'))return;
        root.addEventListener('wsprry-host-status', render);
        node('save').addEventListener('click',()=>void run(async item=>{
            if(!item.valid)throw Error('Correct the schedule before saving.');
            // Mirror the station grid in the existing wire field only on explicit save.
            const draft=item.client.draft;
            draft.scheduling.solar.location.locator=stationGrid(draft);
            // Mirror the shared profile only on explicit WSPR saves. Older
            // station software still reads this field from each period.
            if(item.mode==='WSPR')for(const {name} of item.periods){
                const list=draft.scheduling.solar[name].wspr_override;
                if(list)list['Frequency Profile']=draft.configuration.WSPR['Frequency Profile'];
            }
            item.client.setSolar(draft.scheduling.solar);
            let result;
            try{result=await item.client.save();}
            catch(error){
                if(error.code==='candidate_invalid'&&error.status>=400&&error.status<500&&!item.client.operation)
                    return resumeRejected(item);
                throw error;
            }
            await handleSaveResult(item,result);
        }));
        node('check').addEventListener('click',()=>void run(async item=>{
            await handleSaveResult(item,await item.client.check(),true);
        }));
        node('cancel').addEventListener('click',()=>void run(async item=>{
            if(item.client.operation||!available.has(item.client.device))return;
            const replacement=root.PiTargetClient.create({device:item.target.device_id,local:item.local,base:root.WSPRRYPI_PATHS?.sharedApiPath||'/api/control/v1'});
            try{await read(item,replacement);}
            catch(error){
                if(item.awaitingReadback)throw error;
                if(error.code==='connection_changed'||error.code==='target_context_unavailable')item.client.pause();
                tell(item,'Could not reload the saved settings. Your entries are unchanged. Reconnect and try Cancel again.');
            }
        }));
        node('read-review').addEventListener('click',()=>void run(async item=>{
            const requestEpoch=epoch,value=await item.client.readRecovery();
            if(selected!==item||requestEpoch!==epoch)return;
            const raw=[...item.panel.querySelectorAll('input,select')].map(input=>{
                const period=input.closest('details')?.querySelector('summary')?.textContent||'Solar policy',label=item.panel.querySelector('label[for="'+input.id+'"]')?.textContent||input.id;
                return period+' / '+label+': '+(input.type==='checkbox'?(input.checked?'on':'off'):input.value||'(blank)');
            }).join('\n');
            node('review-values').textContent=value.saved?('Current saved revision: '+value.revision+'\n'+policyText(value.saved)+'\n\nLast valid parsed draft:\n'+policyText(item.client.draft)+'\n\nRetained raw entries (including invalid values; editor above):\n'+raw):'Current output '+value.phase+'.';item.review=true;
        }));
        node('confirm-review').addEventListener('click',()=>void run(async item=>{await item.client.review();item.review=false;await read(item);tell(item,'Current scheduling reviewed. Historical outcome may remain unknown; your draft was not sent.');}));
    }
    if(root.document.readyState==='loading')root.document.addEventListener('DOMContentLoaded',init);else init();
})(typeof window==='undefined'?globalThis:window);
