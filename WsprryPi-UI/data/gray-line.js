// SPDX-License-Identifier: MIT
(function(root) {
  'use strict';
  const object = v => v !== null && typeof v === 'object' && !Array.isArray(v);
  const keys = (v,names) => object(v) && Object.keys(v).sort().join(',') === names.split(',').sort().join(',');
  const integer = (v,lo,hi) => Number.isInteger(v) && v >= lo && v <= hi;
  const decimal = v => typeof v === 'string' && /^[1-9][0-9]{0,19}$/.test(v) && BigInt(v) <= 18446744073709551615n;
  const defaults = () => ({location:'manual',morning:{enabled:false,lower_mdeg:-6000,upper_mdeg:6000,wspr_dial_frequency_hz:null,message_frequency_nhz:null},evening:{enabled:false,lower_mdeg:-6000,upper_mdeg:6000,wspr_dial_frequency_hz:null,message_frequency_nhz:null}});
  function valid(v) {
    return keys(v,'location,morning,evening') && ['manual','gps'].includes(v.location) && ['morning','evening'].every(name => {
      const p=v[name];
      return keys(p,'enabled,lower_mdeg,upper_mdeg,wspr_dial_frequency_hz,message_frequency_nhz') && typeof p.enabled==='boolean' &&
        integer(p.lower_mdeg,-90000,89999) && integer(p.upper_mdeg,-89999,90000) && p.lower_mdeg<p.upper_mdeg &&
        (p.wspr_dial_frequency_hz===null || integer(p.wspr_dial_frequency_hz,6503,159998496)) &&
        (p.message_frequency_nhz===null || decimal(p.message_frequency_nhz));
    });
  }
  function readback(v,target) {
    if(object(v) && v.contract==='Wsprry-Control/1') {v={...v};delete v.contract;}
    return keys(v,'schema,target,saved,storage_healthy,runtime') && v.schema==='gray-line' &&
      keys(v.target,'scope,device_id,boot_id') && v.target.scope==='member' &&
      /^[0-9a-f]{32}$/.test(v.target.device_id) && /^[0-9a-f]{32}$/.test(v.target.boot_id) &&
      (!target || v.target.device_id===target.device_id && v.target.boot_id===target.boot_id) &&
      typeof v.storage_healthy==='boolean' && (v.saved===null || valid(v.saved)) &&
      (v.storage_healthy || v.saved===null) && keys(v.runtime,'selection,prolonged_window') && typeof v.runtime.prolonged_window==='boolean' &&
      ['disabled','ordinary','morning','evening','waiting_for_location','waiting_for_time'].includes(v.runtime.selection);
  }
  function sameSettings(a,b) {
    return valid(a) && valid(b) && a.location===b.location &&
      ['morning','evening'].every(name=>Object.keys(a[name]).every(key=>a[name][key]===b[name][key]));
  }
  let sequence=0;
  const periods=['day','night','morning','evening'];
  const owners=['basic',...periods];
  function frequencies(text) {
    if(typeof text!=='string'||text.length>512||/[\r\n]/.test(text))return false;
    if(!text.trim())return true;
    const tokens=text.split(/[ ,\t]+/).filter(Boolean);
    return tokens.length>0 && tokens.length<=32 && tokens.every(t=>{
      if(/^(?:lf|mf|(?:2200|630|160|80|60|40|30|20|17|15|12|10|6|4|2)m|60m:(?:legacy|wrc15))$/i.test(t))return true;
      const parts=/^(\d*\.?\d*)([kmg]?hz)?$/i.exec(t);
      if(!parts||!/[0-9]/.test(parts[1]))return false;
      const scale=({hz:0,khz:3,mhz:6,ghz:9})[(parts[2]||'hz').toLowerCase()];
      const [whole,frac='']=parts[1].split('.');
      if(/[1-9]/.test(frac.slice(scale)))return false;
      const hz=Number(whole+frac.slice(0,scale).padEnd(scale,'0'));
      return hz===0||hz>=6503&&hz<=159998496;
    });
  }
  function solarSettings(s,applied=false){
    return keys(s,'enabled,day,night,ordinary_gps,windows,lists,day_message_nhz,night_message_nhz')&&
      ['day_message_nhz','night_message_nhz'].every(k=>s[k]===null||decimal(s[k]))&&
      ['enabled','day','night','ordinary_gps'].every(k=>typeof s[k]==='boolean')&&
      valid(s.windows)&&['morning','evening'].every(k=>s.windows[k].wspr_dial_frequency_hz===null)&&
      keys(s.lists,'basic,day,night,morning,evening')&&owners.every(k=>
        k==='basic'&&applied&&s.lists[k]===null||frequencies(s.lists[k])&&(k!=='basic'||!!s.lists[k].trim()));
  }
  function same(a,b) {
    if(a===b)return true;
    if(!a||!b)return false;
    return ['enabled','day','night','ordinary_gps','day_message_nhz','night_message_nhz'].every(k=>a[k]===b[k])&&
      owners.every(k=>a.lists[k]===b.lists[k])&&sameSettings(a.windows,b.windows);
  }
  function mountSolar(container,{exchange,basicHost,showBasic,expectedTarget=()=>null,bootstrap=false,onPolicy=()=>{},run=fn=>fn(),afterSave=()=>{}}) {
    if(!container)return null;
    const id='solar-'+(++sequence);
    const check=(key,label)=>`<label class="${bootstrap?'d-flex align-items-center gap-2':'check'}"><input data-solar="${key}" type="checkbox"> ${label}</label>`;
    const field=(key,label,help=id+'-help')=>`<label>${label}<input type="text" data-solar="${key}" autocomplete="off" aria-describedby="${help} ${id}-status"></label>`;
    const source=(key,label)=>`<label>${label}<select data-solar="${key}"><option value="manual">Station grid</option><option value="gps">Fresh GPS position</option></select></label>`;
    container.innerHTML=`<fieldset><legend>Solar Scheduling</legend>
      <p id="${id}-help">Each list holds up to 32 bands or dial frequencies in 512 characters, including spaces and commas. For example, 20m 40m 0 30m or 14095600, 14.0956MHz. Each 0 skips one WSPR start. Rotation restarts after reboot.</p>
      <div data-basic-list>${field('basic','Basic WSPR frequencies',id+'-basic-help')}
      <small id="${id}-basic-help">Try <code>20m 20m 0</code> to transmit twice on 20 m, skip the next scheduled WSPR start, then repeat. Each 0 skips one start. Enter up to 32 bands or dial frequencies in 512 characters, including spaces or commas between entries. The list restarts at the first entry after reboot.</small>
      <p>Leaving Basic blank saves 0. A blank period uses Basic and shares its rotation.</p></div>
      ${check('enabled','Enable Solar scheduling')}
      <p data-current></p><p data-summary></p>
      <div class="fields">${source('ordinary','Day and Night location')}${source('location','Gray line location')}</div>
      <p>Enabled gray line windows take priority. Disabled windows use Day or Night. CW frequencies belong to the last applied CW modulation. Leave a frequency blank to use its Basic setting.</p>
      ${periods.map((name,i)=>`<fieldset><legend>${['Day','Night','Morning Gray Line','Evening Gray Line'][i]}</legend>
      ${check(name,'Enable '+name)}<div class="fields">${field(name+'List','WSPR frequencies')}
      ${field(name+'Mark','CW Mark (Hz, blank to inherit)')}${i<2?'':field(name+'Lower','Lower angle (°)')+field(name+'Upper','Upper angle (°)')}</div><p data-inherit="${name}"></p></fieldset>`).join('')}
      </fieldset><p>Changes save as a draft. Apply to use them for future occurrences. This does not enable either schedule. Applying replaces the single dial and beacon policy. Check inherited frequencies before applying.</p>
      <p id="${id}-status" role="status" aria-live="polite">Read Solar settings to begin.</p><div class="buttons">
      <button type="button" data-action="read">Read Solar settings</button><button type="button" data-action="migrate" hidden>Save current settings as draft</button><button type="button" data-action="save">Apply saved draft</button>
      <button type="button" data-action="discard">Discard local edits</button><button type="button" data-action="adopt" hidden>Review and save my edits</button></div>`;
    const q=selector=>container.querySelector(selector);
    const basic=q('[data-solar="basic"]');
    const input=k=>k==='basic'?basic:q('[data-solar="'+k+'"]'), button=k=>q('[data-action="'+k+'"]');
    const status=q('[role=status]'), fields=q('fieldset');
    if(bootstrap){
      for(const e of container.querySelectorAll('[data-solar]'))e.classList.add(e.type==='checkbox'?'form-check-input':e.tagName==='SELECT'?'form-select':'form-control');
      for(const e of container.querySelectorAll('.fields')){e.classList.add('row','g-3');for(const l of e.children)l.classList.add('col-md-6');}
      for(const e of container.querySelectorAll('fieldset'))e.classList.add('mb-3');
      q('.buttons').classList.add('d-flex','gap-2','flex-wrap');
      for(const e of container.querySelectorAll('button'))e.classList.add('btn',e===button('save')?'btn-primary':'btn-outline-secondary');
    }
    for(const e of container.querySelectorAll('button'))e.id=id+'-'+e.dataset.action;
    // Keep a single editor and transaction even when Basic is in WSPR Configuration.
    const inputs=[...container.querySelectorAll('[data-solar]')];
    let basicStatus;
    if(basicHost && basicHost.ownerDocument && basic?.parentElement) {
      const group=q('[data-basic-list]');
      const jump=container.ownerDocument.createElement('button');
      jump.type='button';
      jump.textContent='Edit Basic WSPR frequencies';
      jump.dataset.editBasic='';
      fields.before(jump);
      jump.onclick=()=>{
        showBasic();
        basicHost.scrollIntoView({block:'center'});
        (basic.disabled?basicHost.querySelector('button'):basic).focus();
      };
      basicHost.append(group);
      basicHost.insertAdjacentHTML('beforeend','<p>Basic and Solar Scheduling share a draft. Review both before applying.</p><div class="buttons"><button type="button">Read Basic and Solar</button> <button type="button">Apply Basic and Solar draft</button></div><p role="status"></p>');
      basicStatus=basicHost.querySelector('[role=status]');
      const [readBasic,applyBasic]=basicHost.querySelectorAll('button');
      readBasic.onclick=()=>button('read').click();
      applyBasic.onclick=()=>button('save').click();
      if(bootstrap){
        group.querySelector('label').classList.add('w-100');
        for(const control of [readBasic,applyBasic,jump])control.classList.add('btn',control===applyBasic?'btn-primary':'btn-outline-secondary');
      }
      basic.addEventListener('input',edited);
      basic.addEventListener('change',edited);
      new MutationObserver(()=>{basicStatus.textContent=status.textContent;}).observe(status,{childList:true});
    }
    let staging=false,edits=0,pending=false;
    let readable=false,writable=false,busy=false,dirty=false,conflict=false,epoch=0,timer,observed,revision='',basicEdited=false;
    const identity=t=>t.device_id+'/'+t.boot_id;
    function fill(s){
      for(const e of inputs)e.removeAttribute('aria-invalid');
      basicEdited=false;
      input('basic').value=s.lists.basic??'';
      input('enabled').checked=s.enabled;
      input('ordinary').value=s.ordinary_gps?'gps':'manual';
      input('location').value=s.windows.location;
      for(const name of periods){
        const p=s.windows[name];
        input(name).checked=p?p.enabled:s[name];
        input(name+'List').value=s.lists[name];
        if(p){
        input(name+'Lower').value=String(p.lower_mdeg/1000);
        input(name+'Upper').value=String(p.upper_mdeg/1000);
        }
        const n=p?p.message_frequency_nhz:s[name+'_message_nhz'];
        input(name+'Mark').value=n===null?'':String(BigInt(n)/1000000000n)+('.'+String(BigInt(n)%1000000000n).padStart(9,'0')).replace(/\.?0+$/,'');
      }
    }
    function draft(){
      const lists={basic:input('basic').value};
      if(!lists.basic.trim()){
        if(!basicEdited&&observed?.applied?.lists.basic===null&&!observed.draft)throw Error('Enter Basic frequencies or enter 0 to skip.');
        lists.basic='0';
      }
      const ordinary={day_message_nhz:null,night_message_nhz:null};
      const windows=defaults();windows.location=input('location').value;
      for(const name of periods){
        lists[name]=input(name+'List').value;
        const p=windows[name];
        if(p){
        p.enabled=input(name).checked;
        for(const k of ['Lower','Upper']){
          const text=input(name+k).value;
          if(!/^-?\d+(\.\d{1,3})?$/.test(text))throw Error('Enter each angle with up to three decimal places.');
          p[k.toLowerCase()+'_mdeg']=Math.round(Number(text)*1000);
        }
        }
        const text=input(name+'Mark').value;
        if(text){
          if(!/^\d{1,11}(\.\d{1,9})?$/.test(text))throw Error('Enter a positive Mark frequency in Hz.');
          const [whole,frac='']=text.split('.');
          const frequency=String(BigInt(whole)*1000000000n+BigInt(frac.padEnd(9,'0')));
          if(p)p.message_frequency_nhz=frequency;
          else ordinary[name+'_message_nhz']=frequency;
        }
      }
      const s={enabled:input('enabled').checked,day:input('day').checked,night:input('night').checked,ordinary_gps:input('ordinary').value==='gps',...ordinary,windows,lists};
      if(!solarSettings(s))throw Error('Check each list (32 entries and 512 characters maximum), positive Mark values, and angle limits. Each lower angle must be below its upper angle within −90° to 90°.');
      return s;
    }
    const reasons=new Map([
      ['unconfigured','Review the existing dial and beacon settings before applying Solar.'],
      ['waiting_for_time','Waiting for a reliable clock.'],
      ['waiting_for_location','Waiting for the required grid or a fresh GPS position.'],
      ['day_disabled','Day is disabled. Both schedules are held.'],
      ['night_disabled','Night is disabled. Both schedules are held.'],
      ['missing_dial','WSPR needs a Basic frequency list.'],
      ['frequency_refused','The current WSPR dial is outside the allowed range.']
    ]);
    function current(){
      if(!observed?.applied||!revision)return '';
      const key=observed.selection;
      if(reasons.has(key))return reasons.get(key);
      const name=key.split('_')[0],label=name[0].toUpperCase()+name.slice(1);
      const inherited=name!=='basic'&&!observed.applied.lists[name].trim();
      return 'At last read, '+label+(inherited?' used Basic':' used its own list')+
        (key.endsWith('_skip')?'. The selected entry skips WSPR.':'.');
    }
    function render(){
      q('[data-current]').textContent=current();
      fields.disabled=!readable||!observed?.applied||!revision||(busy&&!staging);
      button('read').disabled=!readable||busy;
      button('migrate').hidden=observed?.selection!=='unconfigured'||!observed?.applied?.lists.basic||!!observed.draft||dirty;
      button('migrate').disabled=busy||fields.disabled||!writable||conflict||button('migrate').hidden;
      button('save').disabled=busy||fields.disabled||!writable||dirty||!observed?.draft||conflict;
      button('discard').disabled=busy||!observed?.applied;
      button('adopt').hidden=!conflict;button('adopt').disabled=busy||!revision||!writable;
      if(basicStatus){
        input('basic').disabled=fields.disabled;
        const [readBasic,applyBasic]=basicHost.querySelectorAll('button');
        readBasic.disabled=button('read').disabled;
        applyBasic.disabled=button('save').disabled;
        basicStatus.textContent=status.textContent;
      }
      const basic=input('basic').value||(observed?.applied?.lists.basic===null&&!basicEdited?'not configured':'0');
      q('[data-summary]').textContent=!observed?.applied?'':!input('enabled').checked?'Solar off. WSPR uses Basic. Only the selected mode can transmit.':periods.some(n=>input(n).checked)?'Solar on. Only enabled periods allow scheduled starts.':'All periods are off. WSPR and keyed messages will be held.';
      for(const name of periods)q('[data-inherit="'+name+'"]').textContent=input(name+'List').value.trim()?'':basic.length>50?'Uses the Basic list.':'Uses Basic ('+basic+').';
    }
    function verify(r,target){
      const v=r.data;
      if(!r.revision||!keys(v,'schema,target,applied,draft,selection,storage_healthy')||v.schema!=='solar'||v.storage_healthy!==true||
         !keys(v.target,'scope,device_id,boot_id')||v.target.scope!=='member'||!/^([a-f0-9]{32})\/([a-f0-9]{32})$/.test(identity(v.target))||
         target&&identity(v.target)!==identity(target)||v.applied!==null&&!solarSettings(v.applied,true)||v.draft!==null&&!solarSettings(v.draft)||
         (!reasons.has(v.selection)&&!owners.some(k=>v.selection===k||v.selection===k+'_skip')))throw Error('Solar settings could not be verified for this Pico.');
      return v;
    }
    function cancel(){
      clearTimeout(timer);++epoch;pending=staging=busy=false;revision='';conflict=dirty;
      status.textContent='Read Solar settings again. Local edits are preserved.';render();
    }
    async function read(){
      if(!readable||busy)return;
      clearTimeout(timer);const ticket=++epoch;busy=true;render();
      try{
        const r=await exchange('GET');if(ticket!==epoch)return;
        const v=verify(r,expectedTarget());
        if(dirty&&observed&&identity(observed.target)!==identity(v.target)){
          revision='';status.textContent='Return to the original Pico or discard local edits before reading this Pico.';return;
        }
        // A new configuration revision can retire the staged record. Keep
        // the old entries available for explicit review on this same boot.
        if(!dirty&&observed?.draft&&identity(observed.target)===identity(v.target)&&
           !same(observed.draft,v.draft)&&!same(observed.draft,v.applied))dirty=true;
        observed=v;revision=r.revision;conflict=dirty;
        onPolicy(!!v.applied&&v.selection!=='unconfigured');
        if(!dirty&&v.applied)fill(v.draft||v.applied);
        if(!v.applied)conflict=false;
        status.textContent=!v.applied?'No standalone station configuration is applied. Apply station settings before editing Solar.'+(dirty?' Your entries are preserved.':''):dirty?'Your entries are preserved. Review them before saving.':v.draft?'Draft saved. Apply it to change scheduling.':'Showing applied settings.';
      }catch(e){if(ticket===epoch){revision='';status.textContent=e.message;}}
      finally{if(ticket===epoch){busy=false;render();}}
    }
    async function write(action,migrate=false){
      if(!revision||!writable||busy||conflict||!observed?.applied)return;
      const ticket=++epoch,target=observed.target,submitted=edits;
      try{
        const settings=draft();
        if(migrate&&(button('migrate').disabled||!same(settings,observed.applied)))return;
        if(!migrate&&action==='stage'&&same(settings,observed.draft||observed.applied)){dirty=false;status.textContent='No settings changed.';return;}
        if(action==='apply'&&(!same(settings,observed.draft)||dirty))return;
        staging=action==='stage';busy=true;render();status.textContent=action==='apply'?'Applying…':'Saving draft…';
        const r=await exchange('PUT',{schema:'solar',target,edit:{action,settings}},revision);
        if(ticket!==epoch)return;
        verify(r,target);
        const check=await exchange('GET');if(ticket!==epoch)return;
        const v=verify(check,target);
        if(check.revision!==r.revision||!same(settings,action==='apply'?v.applied:v.draft)||
            (action==='apply'?v.draft!==null:!same(v.applied,observed.applied)))throw Error('Settings changed during confirmation.');
        observed=v;revision=check.revision;
        onPolicy(v.selection!=='unconfigured');
        if(submitted!==edits)return;
        dirty=false;
        fill(v.draft||v.applied);
        status.textContent=action==='apply'?'Applied for future occurrences.':'Draft saved. Apply to use these settings.';
        await afterSave();
      }catch(e){if(ticket===epoch){revision='';conflict=dirty;status.textContent=e.message+' Read Solar settings to reconcile before retrying.';}}
      finally{
        if(ticket===epoch){
          staging=busy=false;render();
          if(pending){pending=false;timer=setTimeout(()=>stage(ticket),0);}
        }
      }
    }
    function stage(ticket){
      if(ticket!==epoch||!dirty||!container.isConnected)return;
      if(staging){pending=true;return;}
      void run(()=>write('stage'));
    }
    let last='';
    function edited(e){
      if(!e.target.dataset.solar||fields.disabled)return;
      if(e.target===input('basic'))basicEdited=true;
      const key=JSON.stringify(inputs.map(i=>i.type==='checkbox'?i.checked:i.value));
      if(dirty&&key===last)return;
      last=key;++edits;pending=false;dirty=true;clearTimeout(timer);render();
      try{draft();for(const i of inputs)i.removeAttribute('aria-invalid');}catch(err){e.target.setAttribute('aria-invalid','true');status.textContent=err.message;return;}
      if(!writable||conflict){status.textContent='Local edits preserved. Read and review before saving.';return;}
      status.textContent='Waiting to save draft…';
      const ticket=epoch;
      timer=setTimeout(()=>stage(ticket),800);
    }
    container.addEventListener('input',edited);container.addEventListener('change',edited);
    button('migrate').onclick=()=>run(()=>write('stage',true));
    button('read').onclick=()=>run(read);button('save').onclick=()=>run(()=>write('apply'));
    button('discard').onclick=()=>{clearTimeout(timer);dirty=conflict=false;fill(observed.draft||observed.applied);status.textContent='Local edits discarded.';render();};
    button('adopt').onclick=()=>{conflict=false;void run(()=>write('stage'));};
    const tab=container.ownerDocument.getElementById('scheduling-tab');
    tab?.addEventListener('hide.bs.tab',()=>{if(dirty)cancel();});
    container.closest('details')?.addEventListener('toggle',e=>{if(!e.target.open&&dirty)cancel();});
    render();
    return {load:read,read,invalidate(){readable=writable=false;cancel();},cancel,setAvailability(r,w){if(readable&&!r||writable&&!w&&dirty&&!busy)cancel();readable=r;writable=w;render();}};
  }
  const api={defaults,valid,readback,frequencies,solarSettings,mount:mountSolar};root.WsprryGrayLine=api;
  if(typeof module!=='undefined'&&module.exports)module.exports=api;
})(typeof globalThis!=='undefined'?globalThis:this);
