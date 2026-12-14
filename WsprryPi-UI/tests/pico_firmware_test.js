// SPDX-License-Identifier: MIT
"use strict";
const assert=require("node:assert/strict"),fs=require("node:fs"),vm=require("node:vm"),path=require("node:path");
const source=fs.readFileSync(path.join(__dirname,"../data/pico-firmware.js"),"utf8");
async function main() {
    const fields=new Map(),requests=[];
    const element=id=>{if(!fields.has(id))fields.set(id,{value:id.endsWith("branch")?"main":"",listeners:{},disabled:false,hidden:false,textContent:"",setAttribute(){},addEventListener(n,f){this.listeners[n]=f;}});return fields.get(id);};
    let state={serial:"1545B6EFBF78028C",device_id:"c".repeat(32),selection_id:"fresh-selection",installed_version:"old",running:false,maintenance:false},fail=false;
    const root={document:{readyState:"complete",getElementById:element},AbortSignal,confirm:()=>true,setTimeout:()=>0,clearTimeout(){},fetch:async(url,options)=>{
        requests.push({url,...options});if(fail)throw Error("Disconnected");
        if(options.method==="POST") {const p=JSON.parse(options.body);assert.equal(p.selection_id,"fresh-selection");
            if(p.action==="plan")state={...state,operation:"plan",plan_id:"bound",result:{ok:true,version:"checked",branch:p.branch,source:"a".repeat(40),workflow:{run_id:7,attempt:1}}};
            else state={...state,operation:p.action,running:true,maintenance:true};}
        return {ok:true,json:async()=>state};}};
    root.window=root;vm.runInNewContext(source,root);root.PicoFirmware.setAvailability(true,"Pico C","fresh-selection");
    const el=name=>element("pico-firmware-"+name), click=name=>el(name).listeners.click();
    assert(el("plan").disabled);await click("read");assert.match(el("read-status").textContent,/Status read at/);
    const reads=requests.length;
    assert(el("plan").disabled);await click("plan");assert.equal(requests.length,reads);
    state={...state,operation:"plan",plan_id:"old-plan",result:{ok:true,version:"1.0.0-rc.2"}};
    await click("read");
    const oldPlanReads=requests.length;
    assert(el("upgrade").disabled);await click("upgrade");assert.equal(requests.length,oldPlanReads);
    el("source").value="version";el("source").listeners.change();
    assert(el("plan").disabled);await click("plan");assert.equal(requests.length,oldPlanReads);
    el("version").value="1.0.0-rc.3";el("version").listeners.input();
    assert.equal(el("plan").disabled,false);await click("plan");
    assert.equal(JSON.parse(requests.at(-1).body).branch,"main");assert.equal(el("upgrade").disabled,false);
    assert.equal(JSON.parse(requests.at(-1).body).version,"1.0.0-rc.3");
    for (const version of ["v1.0.0-rc.3", "  v1.0.0-rc.3  ", "1.0.0-rc.3", "vv1.0.0-rc.3"]) {
        el("version").value=version;el("version").listeners.change();await click("plan");
        const normalized=version.trim().replace(/^v/, "");
        assert.equal(JSON.parse(requests.at(-1).body).version,normalized);
        assert.equal(el("version").value,normalized);
    }
    el("source").value="latest";el("source").listeners.change();
    assert(el("upgrade").disabled);await click("plan");
    assert(!('version' in JSON.parse(requests.at(-1).body)));
    el("branch").value="devel";el("branch").listeners.change();assert(el("upgrade").disabled);
    await click("plan");assert.equal(JSON.parse(requests.at(-1).body).branch,"devel");
    root.confirm=()=>false;let count=requests.length;await click("upgrade");assert.equal(requests.length,count);
    root.confirm=()=>true;await click("upgrade");assert.equal(JSON.parse(requests.at(-1).body).plan_id,"bound");assert(el("upgrade").disabled);assert.match(el("feedback").textContent,/Keep the cable/);
    state={...state,running:false,manual_bootsel_required:true,recovery_plan_id:"bound",recovery_version:"checked",result:{ok:true,stage:"awaiting_bootsel"}};
    await click("read");assert.equal(el("recover").textContent,"Continue after BOOTSEL");
    assert.equal(el("recover").disabled,false);assert.equal(el("migration").hidden,false);
    assert.match(el("feedback").textContent,/No firmware has been written/);assert(el("plan").disabled);
    await click("recover");assert.equal(JSON.parse(requests.at(-1).body).action,"recover");
    state={...state,running:false,manual_bootsel_required:false};
    state={...state,running:false,result:{ok:false,error:"Verification failed",recovery_required:true},recovery_plan_id:"bound",recovery_version:"checked"};await click("read");assert.equal(el("recover").hidden,false);assert.match(el("feedback").textContent,/remains paused/);
    await click("recover");assert.equal(JSON.parse(requests.at(-1).body).action,"recover");
    state={...state,running:false,programming_verified:true};await click("read");assert.match(el("feedback").textContent,/without reflashing/);
    fail=true;await click("read");assert(el("plan").disabled);assert.match(el("feedback").textContent,/may already be running/);
    assert.match(el("read-status").textContent,/Status read failed/);
    root.PicoFirmware.setAvailability(true,"Pico C","another-selection");
    assert(el("upgrade").disabled);assert(el("plan").disabled);assert.match(el("feedback").textContent,/Selected Pico changed/);
    let release;
    root.fetch=()=>new Promise(resolve=>{release=resolve;});
    const pending=click("read");
    assert.equal(el("read").textContent,"Reading status…");
    assert.match(el("read-status").textContent,/Reading firmware status/);
    root.PicoFirmware.setAvailability(true,"Pico B","new-selection");
    release({ok:true,json:async()=>({...state,operation:"plan",result:{ok:true,version:"old member"}})});
    await pending;
    assert(el("upgrade").disabled);assert(el("plan").disabled);assert.match(el("identity").textContent,/Read the selected Pico/);
    assert.equal(el("read-status").textContent,"");
    let rejectOld;
    root.fetch=()=>new Promise((_,reject)=>{rejectOld=reject;});
    const oldFailure=click("read");
    root.PicoFirmware.setAvailability(true,"Pico C","latest-selection");
    rejectOld(Error("Old member timed out"));await oldFailure;
    assert.match(el("feedback").textContent,/Selected Pico changed/);
    assert(el("upgrade").disabled);assert(el("plan").disabled);
    root.PicoFirmware.setAvailability(false);assert(element("pico-firmware").hidden);
    state={serial:"1545B6EFBF78028C",device_id:"c".repeat(32),selection_id:"fresh-selection",running:false,maintenance:false};
    root.fetch=async(url,options)=>{
        requests.push({url,...options});
        if(options.method==="POST") {
            const p=JSON.parse(options.body);
            assert.equal(p.selection_id,"fresh-selection");
            if(p.action==="erase") {
                assert.equal(p.serial,state.serial);assert.equal(p.confirmed,true);assert(!('plan_id' in p));
                state={...state,operation:"erase",maintenance:true,manual_bootsel_required:true,recovery_operation:"erase",recovery_plan_id:"erase-bound",result:{ok:true,operation:"erase",stage:"awaiting_bootsel"}};
            } else {assert.equal(p.plan_id,"erase-bound");state={...state,operation:"recover",running:true};}
        }
        return {ok:true,json:async()=>state};
    };
    root.PicoFirmware.setAvailability(true,"Pico C","fresh-selection");await click("read");
    assert(!el("erase").disabled,"erase does not require an image check");
    root.confirm=message=>{assert.match(message,/1545B6EFBF78028C/);assert.match(message,/No backup/);return false;};
    count=requests.length;await click("erase");assert.equal(requests.length,count,"cancelled erase sends nothing");
    root.confirm=()=>true;await click("erase");assert(el("erase").disabled);
    assert.equal(el("recover").textContent,"Erase after BOOTSEL");assert.match(el("feedback").textContent,/No flash has been erased yet/);
    assert.equal(el("migration-action").textContent,"Erase after BOOTSEL");
    root.confirm=message=>{assert.match(message,/This cannot be undone/);assert(!message.includes('settings are retained'));return true;};
    await click("recover");assert.match(el("phase").textContent,/Erasing all flash/);
    state={serial:state.serial,device_id:state.device_id,selection_id:state.selection_id,
        operation:"recover",running:true,maintenance:true,recovery_operation:"erase",result:null};
    await click("read");assert.match(el("phase").textContent,/Erasing all flash/);
    assert.match(el("feedback").textContent,/Full erase removes firmware and all saved data/);
    state={...state,recovery_plan_id:"erase-bound"};
    state={...state,running:false,manual_bootsel_required:false,result:{ok:false,operation:"erase",error:"Full flash comparison failed",recovery_required:true}};
    await click("read");assert.equal(el("recover").textContent,"Retry full erase");assert.match(el("feedback").textContent,/Do not assume credentials/);
    state={...state,maintenance:false,result:{ok:true,operation:"erase",erase_verified:true,erased_bytes:4194304}};
    await click("read");assert.match(el("feedback").textContent,/all 4 MiB of flash is blank/);
    assert.match(el("identity").textContent,/Installed none \(flash erased\)/);
    assert(!el("feedback").textContent.includes('Pi reconnected'));assert(el("recover").hidden);
    console.log("Firmware UI branch defaults, plan invalidation, confirmation, pending, refusal and recovery passed");
}
main().catch(error=>{console.error(error);process.exitCode=1;});
