// SPDX-License-Identifier: MIT
(function(root){
    'use strict';if(!root.document)return;
    const node=id=>root.document.getElementById('schedule-'+id),copy=value=>structuredClone(value),entries=new Map();
    let selected=null,available=new Set(),serial=0,epoch=0;
    const el=(tag,classes,text)=>{const n=root.document.createElement(tag);if(classes)n.className=classes;if(text!==undefined)n.textContent=text;return n;};
    function tell(item,text){if(item.requestEpoch!==epoch)return;item.feedback=text;if(selected===item){node('feedback').textContent=text;}}
    const advancedHint='Advanced Scheduling is enabled. Manage frequencies in Setup → Scheduling. Periods without their own list use these frequencies.';
    let localKey='',localRead=0;
    function showLocalMode(advanced){
        const field=root.document.getElementById('frequencies'),hint=root.document.getElementById('frequencies-hint');
        if(!field||!hint||root.ConfigurationRecovery?.active)return;
        if(advanced){
            if(!field.dataset.scheduleLock){
                field.dataset.scheduleLock=field.disabled?'disabled':'enabled';
                hint.dataset.basicText=hint.textContent;
            }
            field.disabled=true;
            hint.textContent=advancedHint;
        }else if(field.dataset.scheduleLock){
            field.disabled=field.dataset.scheduleLock==='disabled';
            hint.textContent=hint.dataset.basicText;
            delete field.dataset.scheduleLock;delete hint.dataset.basicText;
        }
    }
    // Signal Setup can open before Scheduling. Read only verified local settings
    // without opening an editor, taking ownership of a draft, or sending a save.
    async function localMode(target,refresh=false){
        const key=target&&[target.device_id,target.connection_generation,target.profile_generation,root.ControllerMode?.verificationEpoch].join('/');
        if(root.ConfigurationRecovery?.active||(!refresh&&key===localKey))return;
        localKey=key;const request=++localRead;
        if(!target||root.ControllerMode?.blocked)return;
        const verification=root.ControllerMode?.verificationEpoch;
        const item=entries.get(target.device_id);
        if(item?.local&&item.inputs&&item.changed){showLocalMode(item.inputs.solar.checked);return;}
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
    function summary(candidate){
        const solar=candidate.scheduling.solar,grid=stationGrid(candidate);
        if(!solar.enabled)return 'Basic Scheduling repeats the Signal Setup frequency list.';
        const periods=Object.keys(periodNames).filter(key=>solar[key].allow||solar[key].enabled);
        if(!grid)return 'Enter a valid grid locator in Station Setup before the Pi can use this schedule.';
        if(!periods.length)return 'No periods are selected. The Pi will wait until you allow a period.';
        return 'Scheduled periods for '+grid+' include '+periods.map(key=>periodNames[key]).join(', ')+'.';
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
        for(const name of ['day','night','morning','evening']){
            const period=solar[name],list=period.wspr_override||candidate.configuration.WSPR;
            lines.push(name+': '+(Object.hasOwn(period,'enabled')?(period.enabled?'on':'off')+'; elevation ['+period.lower_mdeg/1000+', '+period.upper_mdeg/1000+') degrees':period.allow?'allow':'skip'));
            lines.push('  WSPR '+(period.wspr_override?'override':'inherits')+': '+list.Frequency+'; profile '+list['Frequency Profile']+'; band preferences '+JSON.stringify(list['Band Preferences']));
            lines.push('  CW base '+(period.cw_base_hz?'override: '+period.cw_base_hz:'inherits: '+candidate.configuration.CW['Base Frequency'])+' Hz; saved shift '+candidate.configuration.CW['Shift Hz']+' Hz');
        }
        return lines.join('\n');
    }
    function render(){
        const item=selected,c=item?.client,exists=!!c,locked=root.ConfigurationRecovery?.active||root.PicoFirmwareSafety?.locked;
        const connected=exists&&!c.paused&&!c.busy&&!item.busy&&available.has(c.device)&&!locked;
        const capable=connected&&c.context?.capabilities.some(v=>v.resource==='pi-scheduling'&&v.write);
        node('fields').inert=!connected;
        const advanced=!!item?.inputs?.solar.checked;
        const dirty=!!(item?.changed||c?.dirty);
        const pending=!!c?.operation;
        if(item?.fields){
            item.fields.disabled=!capable;
            item.modeLegend.textContent=(c.paused&&dirty?'Draft mode · ':'Signal Setup mode: ')+item.mode;
            item.solarFields.hidden=!advanced;
            item.solarFields.disabled=!advanced;
            item.basic.hidden=advanced;
            item.warning.textContent=item.periods.some(period=>period.toggle.checked)?'':
                'All periods are off. Turn on at least one period to allow transmissions.';
            item.inputs.solar.setAttribute('aria-describedby',advanced?'schedule-description':'schedule-basic');
            for(const period of item.periods){
                // Let the operator repair a retained error without enabling transmissions.
                const invalid=!!period.fields.querySelector('[aria-invalid=true]');
                if(period.toggle.checked)period.repairing=false;
                else if(invalid)period.repairing=true;
                period.fields.disabled=!period.toggle.checked&&!period.repairing;
                if(period.profile)period.profile.parentElement.hidden=!period.wspr.value.trim();
                period.fields.hidden=period.fields.disabled;
                period.heading.textContent=periodNames[period.name]+': '+(period.toggle.checked?'Enabled':'Disabled');
            }
            if(item.local&&item.requestEpoch===epoch){++localRead;showLocalMode(advanced);}
        }
        // A lost receipt pauses the client. Show the selection without
        // presenting observations from before the save as current status.
        node('status').hidden=!advanced||(c.paused&&!pending);
        node('hold').hidden=pending;
        node('observation').closest('details').hidden=pending;
        if(advanced){
            const summary=node('summary');
            let mode=summary.querySelector('[data-schedule-mode]');
            if(!mode){
                const group=el('div');
                mode=el('dd');
                mode.dataset.scheduleMode='';
                group.append(el('dt','','Selected schedule'),mode);
                summary.prepend(group);
            }
            const state=pending?' (save unconfirmed)':dirty?' (unsaved changes)':'';
            mode.textContent='Advanced'+state;
            for(const group of summary.children)group.hidden=pending&&!group.contains(mode);
        }
        if(item?.fields&&c.paused&&!dirty&&!pending)item.basic.hidden=true;
        node('actions').hidden=!exists||(!advanced&&!dirty&&!pending&&!!item?.fields&&!c.paused);
        node('save').hidden=!advanced&&!dirty;
        node('preview').hidden=!advanced;
        node('read').hidden=!advanced&&!!item?.fields&&!c.paused;
        node('discard').hidden=!dirty||pending||!!item?.awaitingReadback;
        node('preview-result').hidden=!advanced||!!item?.awaitingReadback;
        node('read').disabled=!exists||c.busy||item?.busy||locked;
        node('save').disabled=!!root.ControllerMode?.blocked||!capable||!item.valid||!c.dirty||!c.context.capabilities.some(v=>v.resource==='pi-config'&&v.write);
        node('preview').disabled=!connected||!item.valid;node('discard').disabled=!exists||c.busy||item?.busy||!!c.operation||locked;
        node('check').hidden=!c?.operation;node('check').disabled=!exists||c.busy||item?.busy||locked;
        node('recovery').hidden=!c?.operation;node('read-review').disabled=!exists||c.busy||item?.busy||locked;
        node('confirm-review').disabled=!item?.review||!exists||c.busy||item?.busy||locked;
        root.SetupTargets?.editorChanged?.();
    }
    function observe(item,status){
        if(selected!==item||item.requestEpoch!==epoch)return;
        const saved=item.client.current;
        if(status?.revision!==saved.revision)status=null;
        const rows=[['Last confirmed schedule',saved.saved.scheduling.solar.enabled?'Advanced':'Basic'],
            ['Station output',saved.saved.configuration.Operation['Transmit Backend']],
            ['Frequencies (Hz)',status?.selected_frequencies_hz.join(', ')||'Unavailable']];
        const next=status?.forecast==='known'&&status.next_start_utc_ns!=null?new Date(Number(BigInt(status.next_start_utc_ns)/1000000n)).toISOString().slice(0,19).replace('T',' ')+' UTC':'Unavailable';
        const compact=[['Transmit',status?(status.transmit_effective?'On':'Off'):'Unknown'],['Next start estimate',next]];
        node('summary').replaceChildren();
        for(const [label,value]of compact){
            const group=el('div');
            group.append(el('dt','',label),el('dd','',value));
            node('summary').append(group);
        }
        node('hold').textContent=({clock:'Waiting for the station clock to synchronize.',location:'Enter a valid grid locator in Station Setup to start scheduling.',authority:'Waiting for the Pi to confirm its settings.',storage:'Check storage on the Pi.',recovery:'The Pi needs recovery before it can transmit.',solar:'Waiting for the next allowed period.',transmit_off:'Turn on Transmit when you are ready.',disabled:'The Pi is waiting to transmit.'})[status?.waiting_reason]||'';
        if(saved.pending_application==='held')node('hold').textContent='The Pi has saved the schedule but cannot apply it yet.';
        if(saved.pending_application==='next_occurrence')node('hold').textContent='The Pi will use these settings at the next scheduled start.';
        node('observation').replaceChildren();for(const [label,value]of rows)node('observation').append(el('dt','',label),el('dd','',String(value)));
    }
    function build(item){
        const draft=item.client.draft;if(!draft)return;
        item.baseline=editScope(item.client);
        node('preview-result').textContent='';
        item.panel.replaceChildren();item.inputs={};item.periods=[];
        const fields=el('fieldset');item.fields=fields;item.panel.append(fields);
        item.inputs.solar=row(fields,'Advanced Scheduling','checkbox',draft.scheduling.solar.enabled);
        const mode=draft.configuration.Operation.Mode;item.mode=mode;
        const wspr=mode==='WSPR';
        item.basic=el('p','form-text mt-2 mb-0',wspr?'Manage Basic Scheduling in Setup → Signal Setup → WSPR Transmission Plan. The station uses each frequency in order, then repeats the list.':'Manage '+mode+' frequencies and timing in Signal Setup.');
        item.basic.id='schedule-basic';fields.append(item.basic);
        const solarFields=el('fieldset','mt-3');item.solarFields=solarFields;fields.append(solarFields);
        solarFields.id='schedule-periods';
        item.inputs.solar.setAttribute('aria-controls',solarFields.id);
        item.modeLegend=el('legend','h5 mb-2');
        item.modeLegend.id='schedule-signal-mode';
        solarFields.append(item.modeLegend);
        const description=el('p','config-panel__summary mb-3','Choose when the station may transmit. The Pi calculates sunrise and sunset from the grid locator in Station Setup.');
        description.id='schedule-description';
        solarFields.append(description);
        item.warning=el('p','form-text text-warning-emphasis');
        item.warning.setAttribute('role','status');
        solarFields.append(item.warning);
        solarFields.append(el('p','form-text','Open a period to choose its frequencies. Blank frequency fields use the saved values from Signal Setup.'));
        for(const name of ['day','night','morning','evening']){
            const original=copy(draft.scheduling.solar[name]),group=el('details','py-3 border-top'),heading=el('summary','h5',name[0].toUpperCase()+name.slice(1));group.append(heading);
            const gray=Object.hasOwn(original,'enabled'),toggle=row(group,gray?'Use this period':'Allow transmissions','checkbox',gray?original.enabled:original.allow);
            const inside=el('fieldset','schedule-period-fields mt-3');group.append(inside);const values={name,original,toggle,fields:inside,heading};
            if(gray){inside.append(el('p','form-text mb-2 schedule-wide','Choose the sun’s angle above the horizon. Negative angles are below the horizon. The period includes the lower limit and ends at the upper limit.'));values.lower=row(inside,'Sun’s Lower Angle (°)','text',String(original.lower_mdeg/1000));values.upper=row(inside,'Sun’s Upper Angle (°)','text',String(original.upper_mdeg/1000));}
            if(wspr){
                values.wspr=row(inside,'WSPR Frequencies','text',original.wspr_override?.Frequency||'',wsprFrequencyHint);
                values.wspr.parentElement.classList.add('schedule-wide');
                const profileWrap=el('div','mb-3'),label=el('label','form-label','WSPR Frequency Profile'),select=el('select','form-select');select.id='schedule-profile-'+(++serial);label.htmlFor=select.id;
                for(const v of ['existing_common','wrc15']){const option=el('option','',v==='wrc15'?'WRC-15':'Existing/Common');option.value=v;select.append(option);}select.value=original.wspr_override?.['Frequency Profile']||draft.configuration.WSPR['Frequency Profile'];values.profile=select;profileWrap.append(label,select);inside.append(profileWrap);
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
                value.wspr_override=p.wspr.value.trim()?{...(copy(p.original.wspr_override)||{'Frequency Profile':p.profile.value,'Band Preferences':copy(draft.configuration.WSPR['Band Preferences'])}),Frequency:p.wspr.value,'Frequency Profile':p.profile.value}:null;
                // An unchanged stored override may have been saved with another backend.
                const original=p.original.wspr_override;
                const changed=p.wspr.value!==original?.Frequency||p.profile.value!==original?.['Frequency Profile'];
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
        if(selected!==item||item.busy||item.client.paused)return;item.changed=true;item.review=false;node('preview-result').textContent='';
        try{item.client.setSolar(parse(item));item.valid=true;item.changed=item.client.dirty;tell(item,item.changed?'Choose Save schedule to apply your changes.':'');}
        catch(error){item.valid=false;tell(item,!item.inputs.solar.checked?'Turn Advanced Scheduling back on to correct the highlighted entries, or discard changes.':error.message&&error.code===undefined?error.message:'Correct the scheduling values before saving. Disabled periods are validated too.');}
        item.panel.setAttribute('aria-invalid',String(!item.valid));render();
    }
    const unconfirmed='Select Check save status to see whether the Pi saved your changes.';
    async function run(action){const item=selected;if(!item||item.busy||root.ControllerMode?.blocked)return;const requestEpoch=epoch;item.busy=true;item.requestEpoch=requestEpoch;render();try{await action(item);}catch(error){
            if(item.awaitingReadback){
                item.client.pause();
                if(error.code==='revision_conflict'){
                    item.awaitingReadback=false;
                    tell(item,'Schedule saved, but the station settings changed again. Review your draft before discarding it.');
                }else tell(item,'Schedule saved. Select Refresh to reload the station settings.');
                return;
            }
            tell(item,({capacity:'The device is busy. Your draft and earlier request are retained. Read or check again.',management_busy:'A request is still finishing. Keep this draft and check again.',candidate_invalid:'The Pi rejected the schedule. Your changes are still here. Check the station log for the reason.',unsupported_resource:'This Pi cannot save schedules right now. Your changes are still here.',target_context_unavailable:'Reconnect to the Pi and select Refresh before editing.',revision_conflict:'Saved values changed. Your draft is retained. Discard only after reviewing it.',authority_pending:'The Pi is checking its saved configuration. Your draft is retained.',connection_changed:'Connection changed. Your draft is retained. Reconnect the selected device.'})[error.code]||(item.client.operation?unconfirmed:'The request is unconfirmed. Check the connection and try Refresh.'));}finally{item.busy=false;if(requestEpoch!==epoch||!available.has(item.client.device))item.client.pause();if(selected===item)render();}}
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
        await client.read();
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
        let status=null;
        try{status=await client.status();}
        catch(error){if(error.code==='connection_changed'){client.pause();throw error;}}
        if(selected!==item||item.requestEpoch!==epoch||!available.has(client.device))return;
        item.awaitingReadback=false;
        if(replacement){item.client=client;item.changed=false;}
        if(item.valid&&!client.operation&&!client.dirty)item.changed=false;
        if(item.valid)item.baseline=editScope(client);
        if(!item.changed)build(item);
        item.savedAdvanced=client.current.saved.scheduling.solar.enabled;
        observe(item,status);
        tell(item,client.operation?unconfirmed:!item.valid&&!item.inputs.solar.checked?'Turn Advanced Scheduling back on to correct the highlighted entries, or discard changes.':
            item.changed||client.dirty?'Your unsaved changes are still here.':'');
    }
    root.SchedulingEditor=Object.freeze({
        localMode,advancedHint,
        pairedRead(device,advanced){
            const item=entries.get(device);
            if(item&&!item.local)item.savedAdvanced=advanced;
        },
        advancedFor(device){
            const item=entries.get(device);
            return item?.changed?item.inputs.solar.checked:item?.savedAdvanced;
        },
        get state(){return selected?{device:selected.client.device,pending:!!selected.client.operation,paused:selected.client.paused,changed:selected.changed}:null;},
        retainedTargets({remoteOnly=false}={}){return [...entries.values()].filter(i=>(!remoteOnly||!i.local)&&(i.changed||i.client.dirty||i.client.operation)).map(i=>copy(i.target));},
        targetsChanged(targets){available=new Set(targets.map(t=>t.device_id));if(selected&&!available.has(selected.client.device)){selected.client.pause();tell(selected,'This Pi is unavailable. Reconnect and select Refresh to resume editing.');}render();},
        leave(){++epoch;if(selected)selected.client.pause();selected=null;},
        async select(target,local=false){
            const generation=++epoch;if(selected)selected.client.pause();let item=entries.get(target.device_id);
            if(!item){if(entries.size>=64){
                selected=null;node('fields').replaceChildren();node('identity').textContent=target.name+' · '+target.device_id+' · unavailable';node('summary').replaceChildren(el('dt','','Selected target status'),el('dd','','Unknown; this target has no editor context.'));
                for(const key of ['hold','review-values','preview-result'])node(key).textContent='';node('observation').replaceChildren();
                node('feedback').textContent='Scheduling draft limit reached for this page. All 64 target entries are retained. Return to a retained target to resolve or copy needed drafts before reloading. No settings were sent.';render();return;
            }item={target:copy(target),client:root.PiTargetClient.create({device:target.device_id,local,base:root.WSPRRYPI_PATHS?.sharedApiPath||'/api/control/v1'}),panel:el('div'),local,busy:false,changed:false,valid:false,periods:[]};entries.set(target.device_id,item);}
            selected=item;node('fields').replaceChildren(item.panel);node('identity').textContent=target.name+' · '+target.device_id+' · '+(local?'local Pi':'paired TLS');node('feedback').textContent=item.feedback||'Loading schedule…';node('preview-result').textContent='';node('observation').replaceChildren();node('summary').replaceChildren();node('hold').textContent='';node('review-values').textContent='';item.review=false;render();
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
            tell(item,'The Pi rejected the schedule. Your draft is retained. Select Refresh to resume editing.');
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
        item.savedAdvanced=item.inputs.solar.checked;
        item.changed=false;
        item.awaitingReadback=true;
        await read(item);
        if(!item.client.dirty)tell(item,'Schedule saved.');
    }
    function init(){if(!node('fields'))return;
        root.addEventListener('wsprry-host-status', render);
        node('read').addEventListener('click',()=>void run(read));
        node('save').addEventListener('click',()=>void run(async item=>{
            if(!item.valid)throw Error('Correct the schedule before saving.');
            // Mirror the station grid in the existing wire field only on explicit save.
            const draft=item.client.draft;
            draft.scheduling.solar.location.locator=stationGrid(draft);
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
        node('preview').addEventListener('click',()=>{if(selected?.valid)node('preview-result').textContent=summary(selected.client.draft);});
        node('discard').addEventListener('click',()=>void run(async item=>{
            if((item.changed||item.client.dirty)&&!root.confirm('Discard your changes and reload the saved schedule?'))return;
            const replacement=root.PiTargetClient.create({device:item.target.device_id,local:item.local,base:root.WSPRRYPI_PATHS?.sharedApiPath||'/api/control/v1'});
            await read(item,replacement);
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
