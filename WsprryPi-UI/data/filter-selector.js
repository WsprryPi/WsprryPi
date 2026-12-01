// SPDX-License-Identifier: MIT
// Shared member-local editor. A save never tests GPIOs or starts a job.
(function(root) {
  'use strict';
  const control = root.WsprryControl || (typeof module !== 'undefined' && module.exports ? require('./control-contract.js') : null);
  if (!control) throw new Error('The control definitions could not be loaded. Reload the Pico page.');
  const descriptor = control.descriptors.filter_selector;
  const keys=(v,names)=>v && typeof v==='object' && !Array.isArray(v) && Object.keys(v).sort().join(',')===names.split(',').sort().join(',');
  const gp=n=>Number.isInteger(n) && (n>=0 && n<=22 || n>=26 && n<=28);
  const integer=(n,low,high)=>Number.isInteger(n) && n>=low && n<=high;
  const named=s=>typeof s==='string' && /^[A-Za-z0-9_/-](?:[A-Za-z0-9 _/-]{0,14}[A-Za-z0-9_/-])?$/.test(s);
  const supported=value=>control.supported('filter_selector',value);
  function validation(s,reserved=[]) {
    const bad=(message,fields=[])=>({message,fields});
    if(s?.backend==='i2c') return validateExpander(s,reserved);
    if(s?.backend!=='gpio' || !keys(s,'backend,policy,release_ms,settle_ms,selectors,ranges') || !Array.isArray(s.selectors) || s.selectors.length>5 || !Array.isArray(s.ranges) || s.ranges.length>10) return bad('Use at most five selectors and ten frequency ranges.');
    if(!['fixed_manual','required'].includes(s.policy))return bad('Choose fixed / manual filtering or required automatic selection.',['policy']);
    for(const key of ['release_ms','settle_ms'])if(!integer(s[key],0,250))return bad('Use whole release and settling milliseconds from 0 to 250.',[key]);
    for(let i=0;i<s.selectors.length;i++) {
      const o=s.selectors[i],path='selectors.'+i+'.';
      if(!keys(o,'id,name,gp,active_high') || !integer(o.id,1,5) || typeof o.active_high!=='boolean')return bad('A selector entry has an unsupported shape.');
      if(!named(o.name))return bad('Use a selector name of 1–16 ASCII letters, numbers, spaces, /, _ or -, without leading or trailing spaces.',[path+'name']);
      if(!gp(o.gp))return bad('Choose an exposed Pico GPIO: GP0–GP22 or GP26–GP28.',[path+'gp']);
      for(let j=0;j<i;j++) {
        const other=s.selectors[j],before='selectors.'+j+'.';
        if(other.id===o.id)return bad('Selector IDs must be unique.',[before+'name',path+'name']);
        if(other.name===o.name)return bad('Selector names must be unique.',[before+'name',path+'name']);
        if(other.gp===o.gp)return bad('Each GPIO can belong to only one selector.',[before+'gp',path+'gp']);
      }
      const owner=reserved.find(p=>p.gp===o.gp);
      if(owner)return bad(`GP${o.gp} is assigned to ${owner.role}. Read and change Radio pins before using it here.`,[path+'gp']);
    }
    for(let i=0;i<s.ranges.length;i++) {
      const r=s.ranges[i],path='ranges.'+i+'.';
      if(!keys(r,'name,selector,low_hz,high_hz'))return bad('A frequency range has an unsupported shape.');
      if(!named(r.name))return bad('Use a range name of 1–16 ASCII letters, numbers, spaces, /, _ or -, without leading or trailing spaces.',[path+'name']);
      if(!s.selectors.some(o=>o.id===r.selector))return bad('Choose an existing selector for this frequency range.',[path+'selector']);
      if(!integer(r.low_hz,1,1000000000))return bad('Enter a whole-Hz lower limit from 1 to 1,000,000,000.',[path+'low_hz']);
      if(!integer(r.high_hz,1,1000000000))return bad('Enter a whole-Hz upper limit from 1 to 1,000,000,000.',[path+'high_hz']);
      if(r.high_hz<r.low_hz)return bad('The upper frequency must be at least the lower frequency.',[path+'low_hz',path+'high_hz']);
      for(let j=0;j<i;j++) {
        const other=s.ranges[j],before='ranges.'+j+'.';
        if(other.name===r.name)return bad('Range names must be unique.',[before+'name',path+'name']);
        if(other.selector!==r.selector && r.low_hz<=other.high_hz && other.low_hz<=r.high_hz)return bad('Ranges for different selectors must not overlap, including their endpoints.',[before+'low_hz',before+'high_hz',path+'low_hz',path+'high_hz']);
      }
    }
    if(new TextEncoder().encode(JSON.stringify(s)).length>1536)return bad('Selector settings exceed 1,536 bytes. Shorten names or remove unused ranges.');
    return bad('');
  }
  const pairs=[0,4,8,12,16,20,2,6,10,14,18,26];
  const byte=n=>integer(n,0,255);
  function validateExpander(s,reserved) {
    const bad=(message,fields=[])=>({message,fields});
    if (!keys(s,'backend,policy,release_ms,settle_ms,sda,scl,variant,address,mode,inversion_mask,idle,intermediate,labels,ranges')) return bad('Read the complete expander settings again.');
    if (!['required','fixed_manual'].includes(s.policy) || !['simple','binary'].includes(s.mode)) return bad('Choose a selection policy and mode.');
    if (!integer(s.release_ms,0,250) || !integer(s.settle_ms,0,250)) return bad('Enter whole milliseconds from 0 to 250.',['release_ms','settle_ms']);
    if (!pairs.includes(s.sda) || s.scl!==s.sda+1) return bad('Choose an available SDA and SCL pair.',['pair']);
    for(const pin of reserved) {
      for(const role of ['sda','scl']) {
        if(pin.gp===s[role] && pin.role!=='i2c_'+role) return bad('GP'+pin.gp+' is already assigned to '+pin.role+'.',['pair']);
        if(pin.role==='i2c_'+role && pin.gp!==s[role] && (pin.gp>>1)%2===(s[role]>>1)%2) return bad('Use the existing clock bus pair or the other controller.',['pair']);
      }
    }
    const base=s.variant==='pcf8574'?32:s.variant==='pcf8574a'?56:-1;
    if(base<0 || !integer(s.address,base,base+7)) return bad('Choose the seven-bit address matching the fitted chip.',['address']);
    for (const key of ['idle','inversion_mask','intermediate']) {
      if(!(key==='intermediate' && s[key]===null) && !byte(s[key])) return bad('Enter a whole byte from 0 to 255 for '+key.replace('_',' ')+'.',[key]);
    }
    if (!Array.isArray(s.labels) || s.labels.length!==8 || !s.labels.every(named)) return bad('Give each logical channel a name of 1–16 characters.');
    if (!Array.isArray(s.ranges) || s.ranges.length>16) return bad('Use at most sixteen frequency ranges.');
    for(let i=0;i<s.ranges.length;i++) {
      const r=s.ranges[i];
      if(!keys(r,'name,low_hz,high_hz,channel,binary') || !named(r.name) ||
        !integer(r.low_hz,1,1000000000) || !integer(r.high_hz,r.low_hz,1000000000) ||
        !(r.channel===null || integer(r.channel,1,8)) || !(r.binary===null || byte(r.binary))) return bad('Check the name, endpoints, and assignments for range '+(i+1)+'.');
      for(const other of s.ranges.slice(0,i)) {
        if(other.name===r.name)return bad('Give each range a unique name.');
        if(other.low_hz<=r.high_hz && r.low_hz<=other.high_hz && ['channel','binary'].some(k=>r[k]!==null && other[k]!==null && other[k]!==r[k])) return bad('Overlapping ranges must agree in each assigned mode.');
      }
    }
    return bad('');
  }
  function runtimeValid(r,b,active) {
    if(!b)return r===null;
    if(!r || r.backend!==b.backend)return false;
    if(b.backend==='gpio')return keys(r,'backend,stage,id') && (r.stage==='selected'?active && b.policy==='required' && b.selectors.some(o=>o.id===r.id):['idle','unknown'].includes(r.stage) && r.id===null);
    if(!keys(r,'backend,stage,logical,last_ack,fault') || typeof r.fault!=='boolean' || !(r.last_ack===null || byte(r.last_ack)))return false;
    if(r.stage==='unknown')return r.logical===null;
    if(!byte(r.logical) || (r.logical^b.inversion_mask)!==r.last_ack)return false;
    return r.stage==='idle'?r.logical===b.idle:b.policy==='required' && active && (r.stage==='selected' || r.stage==='intermediate' && r.logical===b.intermediate);
  }
  function problem(s,reserved=[]) {return validation(s,reserved).message;}
  const identity=t=>keys(t,'scope,device_id,boot_id') && t.scope==='member' && ['device_id','boot_id'].every(k=>typeof t[k]==='string' && /^[0-9a-f]{32}$/.test(t[k]));
  const targetKey=t=>identity(t)?JSON.stringify([t.scope,t.device_id,t.boot_id]):'';
  const ordered=v=>Array.isArray(v)?v.map(ordered):v && typeof v==='object'?Object.fromEntries(Object.keys(v).sort().map(k=>[k,ordered(v[k])])):v;
  const same=(a,b)=>JSON.stringify(ordered(a))===JSON.stringify(ordered(b));
  function valid(v) {
    if(!keys(v,'schema,target,saved,boot_active,pending_restart,runtime,cleanup_pending,admission_error,output_active,rf_active,storage_healthy,reserved') ||
       v.schema!==descriptor.schema || !identity(v.target) || !Array.isArray(v.reserved) || v.reserved.length>26 ||
       v.reserved.some(o=>!keys(o,'gp,role') || !gp(o.gp) || !['rf','button','amplifier','indicator','i2c_sda','i2c_scl','loopback','si5351_gate','gps_rx','gps_pps','gps_tx'].includes(o.role)) ||
       new Set(v.reserved.map(o=>o.gp)).size!==v.reserved.length ||
       ['pending_restart','cleanup_pending','output_active','rf_active','storage_healthy'].some(k=>typeof v[k]!=='boolean') ||
       v.rf_active && (!v.output_active || v.cleanup_pending) ||
       ![null,'filter_coverage_required'].includes(v.admission_error)) return false;
    if(v.saved!==null && problem(v.saved,v.reserved) || v.boot_active!==null && problem(v.boot_active)) return false;
    if(v.storage_healthy !== (v.saved!==null && v.boot_active!==null)) return false;
    if(v.saved && v.boot_active && !v.pending_restart && !same(v.saved,v.boot_active)) return false;
    if(!runtimeValid(v.runtime,v.boot_active,v.output_active) || v.cleanup_pending && v.boot_active?.backend!=='i2c')return false;
    return true;
  }
  function mount(host,{exchange,run=fn=>fn(),expectedTarget=()=>null,afterSave=()=>{},onRead=()=>{},pi=false}={}) {
    if(!host) return null;
    const doc=host.ownerDocument;
    const node=(tag,text)=>{const n=doc.createElement(tag);if(text!==undefined)n.textContent=text;return n;};
    const field=(label,input)=>{const wrap=node('label',label);if(pi)wrap.className='form-label col-12 col-lg-4';wrap.append(input);return wrap;};
    const control=(tag,type)=>{const n=node(tag);if(type)n.type=type;if(pi)n.className=tag==='select'?'form-select':'form-control';return n;};
    const button=(text,primary=false)=>{const n=node('button',text);n.type='button';n.className=pi?'btn '+(primary?'btn-primary':'btn-outline-primary'):primary?'primary':'';return n;};
    const option=(text,value)=>{const n=node('option',text);n.value=String(value);return n;};
    const status=node('p','Automatic filter selection is unavailable until supported settings have been read.');status.setAttribute('role','status');status.setAttribute('aria-live','polite');
    const settings=node('fieldset'),legend=node('legend','LPF / band selector');settings.append(legend);
    const help=node('p','Declare the usable frequency range of each physical filter path. Declared coverage and GPIO readback do not measure filtering or relay position. Save, then restart to activate. Verify wiring and filtering on the actual board.');
    help.id=host.id+'-help';status.id=host.id+'-status';settings.setAttribute('aria-describedby',help.id+' '+status.id);
    const backend=control('select');backend.append(option('GPIO pins','gpio'),option('I²C expander','i2c'));backend.value='gpio';
    const policy=control('select');policy.append(option('Fixed / manual filtering','fixed_manual'),option('Require an automatic selection','required'));
    const release=control('input','number'),settle=control('input','number');
    for(const input of [release,settle]) {input.min='0';input.max='250';input.step='1';}
    const fields=node('div');fields.className=pi?'row g-3':'fields';
    fields.append(field('Control method',backend),field('Selection policy',policy),field('Release old selection (ms)',release),field('Settle new selection (ms)',settle));
    const timingHelp=node('p','Release and settling each accept 0–250 whole milliseconds (20 ms defaults). Both finish before the independent amplifier lead. Required selection refuses a complete job without one suitable path. Fixed / manual filtering holds the configured idle state.');
    const outputList=node('div'),rangeList=node('div'),addOutput=button('Add selector'),addRange=button('Add frequency range');
    const outputTitle=node('h4','Selector outputs'),rangeTitle=node('h4','Declared frequency ranges');
    const read=button('Read saved selectors'),save=button('Save selectors',true),discard=button('Discard selector entries'),adopt=button('Use entries for this Pico');adopt.hidden=true;
    const summary=node('p');
    summary.id=host.id+'-validation';summary.setAttribute('role','status');summary.setAttribute('aria-live','polite');summary.setAttribute('aria-atomic','true');
    const actions=node('div');if(pi){actions.className='d-flex flex-wrap gap-2 mt-3';addOutput.className+=' mb-3';addRange.className+=' mb-3';rangeTitle.className='mt-4';}actions.append(read,save,discard,adopt);
    settings.append(help,fields,timingHelp,outputTitle,outputList,addOutput,rangeTitle,rangeList,addRange,summary,actions);
    const chip=node('fieldset');chip.append(node('legend','I²C expander'));
    const layout=()=>{const row=node('div');row.className=pi?'row g-3':'fields';return row;};
    const select=options=>{const input=control('select');for(const [text,value] of options)input.append(option(text,value));input.value=String(options[0][1]);return input;};
    const numeric=(max,value='')=>{const n=control('input','number');n.min='0';n.max=String(max);n.step='1';n.value=String(value);return n;};
    const pair=select(pairs.map(n=>['GP'+n+' SDA / GP'+(n+1)+' SCL',n]));pair.value='4';
    const variant=select([['PCF8574','pcf8574'],['PCF8574A','pcf8574a']]);
    const address=control('select'),mode=select([['Simple · one channel','simple'],['Binary · eight bits','binary']]);
    function addresses(n){const base=variant.value==='pcf8574'?32:56;address.replaceChildren();for(let i=base;i<base+8;i++)address.append(option('0x'+i.toString(16).toUpperCase(),i));address.value=String(n??base);}
    addresses();
    const inversion=numeric(255,0),idle=numeric(255),intermediate=numeric(255);
    const bus=layout();bus.append(field('Bus pins',pair),field('Chip variant',variant),field('I²C address',address),field('Selection mode',mode));
    const levels=layout();levels.append(field('Inversion mask',inversion),field('Idle byte',idle),field('Intermediate byte (optional)',intermediate));
    const labelRow=layout(),labels=[];
    for(let i=0;i<8;i++){const n=control('input','text');n.value='Channel '+(i+1);labels.push(n);labelRow.append(field('Channel '+(i+1)+' · P'+i,n));}
    const chipRanges=node('div'),addChipRange=button('Add expander range');
    const confirm=control('input','checkbox');const replacement=field('Replace the saved control method on restart',confirm);
    replacement.className='selector-replacement';if(pi)confirm.className='form-check-input';
    chip.append(bus,levels,node('p','Idle can assert outputs. An empty intermediate field skips that command. P0 is channel 1. Check the board wiring before use.'),labelRow,node('h4','Declared frequency ranges'),chipRanges,addChipRange);
    settings.replaceChildren(help,fields,timingHelp,outputTitle,outputList,addOutput,rangeTitle,rangeList,addRange,chip,replacement,summary,actions);
    host.replaceChildren(status,settings);
    let chipRows=[];
    const bits=n=>Number.isInteger(n)&&byte(n)?n.toString(2).padStart(8,'0')+' ('+n+')':'Unassigned';
    function addChipMapping(value={}) {
      const row=node('fieldset'),m=layout(),name=control('input','text'),low=numeric(1000000000),high=numeric(1000000000),binary=numeric(255),pattern=node('output');
      const channel=select([['Unassigned',''],...Array.from({length:8},(_,i)=>['Channel '+(i+1),i+1])]),remove=button('Remove expander range');
      name.value=value.name??'';low.value=String(value.low_hz??'');high.value=String(value.high_hz??'');channel.value=String(value.channel??'');binary.value=String(value.binary??'');
      const simpleField=field('Simple channel',channel),binaryField=field('Binary byte (optional)',binary);
      const show=()=>{simpleField.hidden=mode.value!=='simple';binaryField.hidden=mode.value!=='binary';pattern.hidden=binaryField.hidden;pattern.textContent='P7 … P0  '+bits(binary.value===''?null:number(binary));};
      m.append(field('Range name',name),field('From (Hz)',low),field('Through (Hz)',high),simpleField,binaryField,pattern);
      row.append(node('legend','Frequency range'),m,remove);chipRanges.append(row);
      const entry={name,low,high,binary,channel,remove,show};chipRows.push(entry);show();
      for(const input of [name,low,high,binary,channel])input.oninput=()=>{show();changed();};
      remove.onclick=()=>{row.remove();chipRows=chipRows.filter(x=>x!==entry);changed();addChipRange.focus();};
      return name;
    }
    let outputs=[],ranges=[],readable=false,writable=false,busy=false,edited=false,review=false,epoch=0,observed=null,revision='',draftTarget='',unavailable=false;
    const number=input=>/^(0|[1-9][0-9]{0,9})$/.test(input.value)?Number(input.value):NaN;
    const common=()=>({backend:backend.value,policy:policy.value,release_ms:number(release),settle_ms:number(settle)});
    const nullable=n=>n.value===''?null:number(n);
    const draft=()=>backend.value==='i2c'?{...common(),sda:number(pair),scl:number(pair)+1,variant:variant.value,address:number(address),mode:mode.value,inversion_mask:number(inversion),idle:number(idle),intermediate:nullable(intermediate),labels:labels.map(n=>n.value),ranges:chipRows.map(r=>({name:r.name.value,low_hz:number(r.low),high_hz:number(r.high),channel:nullable(r.channel),binary:nullable(r.binary)}))}:({backend:'gpio',policy:policy.value,release_ms:number(release),settle_ms:number(settle),selectors:outputs.map(o=>({id:o.id,name:o.name.value,gp:number(o.gp),active_high:o.polarity.value==='true'})),ranges:ranges.map(r=>({name:r.name.value,selector:number(r.selector),low_hz:number(r.low),high_hz:number(r.high)}))});
    function render() {
      const i2c=backend.value==='i2c', replacing=!!observed?.saved && backend.value!==observed.saved.backend;
      chip.hidden=!i2c;replacement.hidden=!replacing;
      for(const n of [outputTitle,outputList,addOutput,rangeTitle,rangeList,addRange])n.hidden=i2c;
      const locked=busy || !writable || !observed || !revision;
      for(const input of [backend,pair,variant,address,mode,inversion,idle,intermediate,...labels,confirm,...chipRows.flatMap(r=>[r.name,r.low,r.high,r.binary,r.channel,r.remove])])input.disabled=locked;
      addChipRange.disabled=locked || chipRows.length>=16;
      settings.hidden=!readable;
      settings.disabled=busy || !readable;
      for(const input of [policy,release,settle,...outputs.flatMap(o=>[o.name,o.gp,o.polarity,o.remove]),...ranges.flatMap(r=>[r.name,r.selector,r.low,r.high,r.remove])]) input.disabled=busy || !writable || !observed || !revision;
      read.disabled=busy || !readable;
      const check=validation(draft(),observed?.reserved||[]),error=check.message;
      save.disabled=busy || !writable || !edited || review || !revision || !observed?.storage_healthy || observed.runtime?.fault || observed.cleanup_pending || replacing && !confirm.checked || !!error;
      discard.disabled=busy || !observed?.saved || !revision;
      adopt.hidden=!review;adopt.disabled=discard.disabled || !writable;
      addOutput.disabled=busy || !writable || !observed || !revision || outputs.length>=5;
      addRange.disabled=busy || !writable || !observed || !revision || ranges.length>=10;
      const explanation=edited && error?error:observed?.reserved?.length?'Other saved pin owners: '+observed.reserved.map(o=>`GP${o.gp} (${o.role})`).join(', '):'';
      if(summary.textContent!==explanation)summary.textContent=explanation;
      summary.className=pi?'form-text mt-2 mb-3'+(edited && error?' text-danger':''):edited && error?'error':'';
      const invalid=new Set(edited?check.fields:[]),fields=new Map([['policy',policy],['release_ms',release],['settle_ms',settle]]);
      outputs.forEach((o,i)=>{fields.set('selectors.'+i+'.name',o.name);fields.set('selectors.'+i+'.gp',o.gp);fields.set('selectors.'+i+'.active_high',o.polarity);});
      ranges.forEach((r,i)=>{fields.set('ranges.'+i+'.name',r.name);fields.set('ranges.'+i+'.selector',r.selector);fields.set('ranges.'+i+'.low_hz',r.low);fields.set('ranges.'+i+'.high_hz',r.high);});
      for(const [path,input] of fields){input.setAttribute('aria-invalid',String(invalid.has(path)));input.setAttribute('aria-describedby',invalid.has(path)?summary.id:help.id);}
    }
    function changed() {edited=true;if(observed && !review)draftTarget=targetKey(observed.target);render();}
    function mappingChoices() {
      for(const r of ranges) {
        const selected=r.selector.value;
        const choices=outputs.map(o=>option(o.name.value||`Selector ${o.id}`,o.id));
        if(selected && !outputs.some(o=>String(o.id)===selected)) choices.push(option(`Missing selector ${selected}`,selected));
        r.selector.replaceChildren(...choices);r.selector.value=selected;
      }
    }
    function addSelector(value) {
      const id=value?.id ?? [1,2,3,4,5].find(id=>!outputs.some(o=>o.id===id));
      if(!id || outputs.length>=5)return;
      const row=node('fieldset'),title=node('legend',`Selector ${id}`),name=control('input','text'),pin=control('select'),polarity=control('select'),remove=button(`Remove selector ${id}`);
      name.value=value?.name||'';
      pin.append(option('Choose a Pico GPIO',''));
      for(let gp=0;gp<=28;gp++)if(gp<=22 || gp>=26){const owner=observed?.reserved?.find(o=>o.gp===gp),choice=option(`GP${gp}${owner?' — '+owner.role:''}`,gp);choice.disabled=!!owner;pin.append(choice);}
      pin.value=value?String(value.gp):'';polarity.append(option('Active-high','true'),option('Active-low','false'));polarity.value=String(value?.active_high??true);
      const group=node('div');group.className=pi?'row g-3':'fields';group.append(field('Selector name',name),field('Pico GPIO',pin),field('Polarity',polarity));if(pi)row.className='mt-3 mb-3';row.append(title,group,remove);outputList.append(row);
      const entry={id,name,gp:pin,polarity,remove};outputs.push(entry);
      remove.onclick=()=>{outputs=outputs.filter(o=>o!==entry);row.remove();mappingChoices();changed();addOutput.focus();};
      for(const input of [name,pin,polarity])input.oninput=()=>{mappingChoices();changed();};mappingChoices();
      return name;
    }
    function addMapping(value) {
      if(ranges.length>=10)return;
      const row=node('fieldset'),title=node('legend','Frequency range'),name=control('input','text'),selector=control('select'),low=control('input','number'),high=control('input','number'),remove=button('Remove range');
      name.value=value?.name||'';for(const input of [low,high]){input.min='1';input.max='1000000000';input.step='1';}
      low.value=value?String(value.low_hz):'';high.value=value?String(value.high_hz):'';
      selector.append(option('Choose a selector',value?.selector??''));selector.value=String(value?.selector??'');
      const group=node('div');group.className=pi?'row g-3':'fields';group.append(field('Range name',name),field('Selector',selector),field('From (Hz)',low),field('Through (Hz)',high));if(pi)row.className='mt-3 mb-3';row.append(title,group,remove);rangeList.append(row);
      const entry={name,selector,low,high,remove};ranges.push(entry);mappingChoices();
      remove.onclick=()=>{ranges=ranges.filter(r=>r!==entry);row.remove();changed();addRange.focus();};for(const input of [name,selector,low,high])input.oninput=changed;
      return name;
    }
    function fill(s) {
      backend.value=s.backend;confirm.checked=false;
      if(s.backend==='i2c') {
        policy.value=s.policy;release.value=String(s.release_ms);settle.value=String(s.settle_ms);
        pair.value=String(s.sda);variant.value=s.variant;addresses(s.address);mode.value=s.mode;inversion.value=String(s.inversion_mask);idle.value=String(s.idle);intermediate.value=String(s.intermediate??'');
        labels.forEach((n,i)=>n.value=s.labels[i]);chipRows=[];chipRanges.replaceChildren();s.ranges.forEach(addChipMapping);return;
      }
      policy.value=s.policy;release.value=String(s.release_ms);settle.value=String(s.settle_ms);outputs=[];ranges=[];outputList.replaceChildren();rangeList.replaceChildren();for(const o of s.selectors)addSelector(o);for(const r of s.ranges)addMapping(r);}
    function checked(r) {
      const expected=expectedTarget();
      if(!valid(r?.data) || typeof r.revision!=='string' || !/^"[0-9a-f]{64}"$/.test(r.revision) || expected && targetKey(expected)!==targetKey(r.data.target))throw Error('Selector readback is malformed or belongs to a different Pico or boot.');
      return r.data;
    }
    function observedMessage(v) {
      if(!v.storage_healthy)return 'Saved selector settings and current selection are unavailable. Recover configuration storage before transmitting.';
      const saved=v.saved?.policy==='required'?'automatic selection required':'fixed / manual filtering';
      const r=v.runtime;
      const active=r.backend==='gpio'?(r.stage==='selected'?'GPIO selector '+r.id:'GPIO '+r.stage):
        'I²C '+r.stage+(r.logical===null?'':' · logical '+bits(r.logical))+' · last acknowledged physical byte '+(r.last_ack??'unknown');
      return 'Saved '+v.saved.backend.toUpperCase()+' · '+saved+'. Active control on this boot: '+active+'. '+
        (v.pending_restart?'Restart required. ':'')+(v.cleanup_pending?'Waiting for the idle command. ':'')+
        (r.fault?'Selector fault. Check bus power, wiring, and address before restarting. ':'')+
        (v.admission_error?'No single selection covers the complete RF job. ':'')+
        'RF '+(v.rf_active?'active.':'inactive.');

    }
    async function load() {
      if(read.disabled)return;busy=true;revision='';const ticket=++epoch;render();
      try {const r=await exchange('GET'),v=checked(r);if(ticket!==epoch)return;observed=v;revision=r.revision;
        if(!edited && v.saved){fill(v.saved);draftTarget=targetKey(v.target);}review=edited && draftTarget!==targetKey(v.target);
        status.textContent=observedMessage(v)+(edited?' Entries preserved.':'')+(review?' Review this Pico, then use the entries explicitly.':'');onRead(v);
      }catch(e){if(ticket===epoch){if(e.code==='filter_selector_unavailable'){unavailable=true;readable=false;}status.textContent=e.message;}}finally{if(ticket===epoch){busy=false;render();}}
    }
    async function commit() {
      if(save.disabled)return;const value=draft(),target=observed.target,match=revision,ticket=++epoch;busy=true;revision='';render();
      try {const result=await exchange('PUT',{schema:descriptor.schema,target,settings:value},match),v=checked(result),reply=await exchange('GET'),after=checked(reply);if(ticket!==epoch)return;
        if(targetKey(v.target)!==targetKey(target) || targetKey(after.target)!==targetKey(target) || result.revision!==reply.revision || [v.saved,after.saved].some(s=>!same(s,value)))throw Error('Saved selectors did not confirm the entries.');
        observed=after;revision=reply.revision;edited=review=false;draftTarget=targetKey(after.target);status.textContent='Selectors saved. '+observedMessage(after);onRead(after);await afterSave(reply);
      }catch(e){if(ticket===epoch)status.textContent=e.message+' Read saved selectors before another save; entries are preserved.';}finally{if(ticket===epoch){busy=false;render();}}
    }
    addOutput.onclick=()=>{const focus=addSelector();changed();focus?.focus();};addRange.onclick=()=>{const focus=addMapping();changed();focus?.focus();};
    addChipRange.onclick=()=>{const n=addChipMapping();changed();n.focus();};
    backend.oninput=()=>{confirm.checked=false;changed();};
    variant.oninput=()=>{addresses();changed();};
    mode.oninput=()=>{chipRows.forEach(r=>r.show());changed();};
    for(const input of [policy,release,settle,pair,address,inversion,idle,intermediate,confirm,...labels])input.oninput=changed;
    read.onclick=()=>run(load);save.onclick=()=>run(commit);discard.onclick=()=>{if(!observed?.saved)return;fill(observed.saved);edited=review=false;draftTarget=targetKey(observed.target);status.textContent=observedMessage(observed);render();};adopt.onclick=()=>{if(!observed || !revision || !writable)return;draftTarget=targetKey(observed.target);review=false;status.textContent='Entries bound to this Pico. Review them, then save explicitly.';render();};
    render();return {load,root:host,setAvailability(r,w=r){readable=!!r && !unavailable;writable=!!w;if(!readable)status.textContent='Automatic selector controls are unavailable on this firmware or connection.';render();},invalidate(){++epoch;busy=false;revision='';review=edited;unavailable=false;status.textContent=observed || edited ? 'Selector observation unavailable. Entries preserved; read saved selectors before saving.' : 'Automatic filter selection has not been read. Confirm the Pico connection, then read supported settings.';render();}};
  }
  root.WsprryFilters=Object.freeze({descriptor,supported,problem,valid,mount});
  if(typeof module==='object' && module.exports)module.exports=root.WsprryFilters;
})(globalThis);
