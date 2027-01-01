// SPDX-License-Identifier: MIT
// Station drafts must survive invalid siblings, uncertainty and late responses.
"use strict";
const assert = require("node:assert/strict");
const {browser,response,target} = require("./pico_management_fixture.js");
const base = () => ({schema:"progress",target:structuredClone(target),draft_revision:"0",config_revision:"0",profile_revision:"0",
    fields:{},last_receipt:null,last_outcomes:{},applied_station:null,station:{callsign:null,locator:null,power_dbm:null},
    station_complete:false,complete:false,apply_domains:{station:false,network:false,radio:false,all:false,drive:false},wspr_plan:null,
    schedule_enabled:false,schedule_suspended:true,matches_applied:false});
const turn = () => new Promise(resolve => setImmediate(resolve));
async function tests() {
    let state=base(), sent, delay, release, malformed=false, profileOwnedStation=true, authorityRevision='"r1"';
    const b=browser(async r=>{
        if (delay) await new Promise(resolve=>{release=resolve;});
        if (r.url.endsWith('/member/application'))
            return response({schema:'member-resources',target:structuredClone(state.target),
                carrier:'consumer_station',profile_owned_station:profileOwnedStation},200,authorityRevision);
        if (r.method === "POST") {
            sent=r.body;
            const outcomes={callsign:"saved",locator:"invalid",power_dbm:sent.fields.power_dbm===null?"cleared":"saved"};
            state={...state,draft_revision:"1",station:{callsign:sent.fields.callsign,locator:null,power_dbm:sent.fields.power_dbm},outcomes,request_id:sent.request_id};
        }
        return response(malformed ? {...state,schema:"progress9"} : structuredClone(state));
    });
    let usbInvalidations=0;
    b.root.PicoUsbSettings={invalidate(){++usbInvalidations;}};
    await b.click("pico-usb-progress-load");
    assert(!b.element("pico-member-callsign").disabled,"blank station can save progress without complete resources");
    assert.equal(b.element("pico-member-power").value,"");
    assert(b.element("pico-usb-progress-apply").disabled);
    b.element("pico-member-callsign").value="AA0NT"; b.element("pico-member-callsign").listeners.input();
    b.element("pico-member-locator").value="invalid"; b.element("pico-member-power").value="0";
    await b.click("pico-usb-progress-save");
    assert(usbInvalidations>0,"station mutations invalidate USB name/Wi-Fi revisions too");
    assert.equal(sent.fields.power_dbm,0);assert.equal(sent.fields.locator,"invalid");assert.match(sent.request_id,/^[0-9a-f]{32}$/);
    assert.match(b.element("pico-member-locator-progress").textContent,/Invalid/);
    assert.equal(b.element("pico-member-locator").value,"invalid");
    assert(b.element("pico-usb-progress-save").disabled,"readback is required after every change");
    delete state.outcomes;delete state.request_id;
    await b.click("pico-usb-progress-load");
    assert.equal(b.element("pico-member-locator").value,"invalid","readback preserves invalid draft");
    b.element("pico-member-power").value="";
    delay=true;
    const saving=b.click("pico-usb-progress-save");await turn();
    b.element("pico-member-callsign").value="K1ABC";b.element("pico-member-callsign").listeners.input();
    b.element("pico-member-callsign").value="AA0NT";b.element("pico-member-callsign").listeners.input();
    release();await saving;delay=false;
    assert.equal(sent.fields.power_dbm,null,"unset numeric field must never become zero");
    assert.equal(b.element("pico-member-callsign").value,"AA0NT");
    assert.match(b.element("pico-member-callsign-progress").textContent,/newer edit has not been saved/);
    delete state.outcomes;delete state.request_id;
    await b.click("pico-usb-progress-load");
    malformed=true;const before=b.requests.length;await b.click("pico-usb-progress-save");
    assert.equal(b.requests.length,before+1,"malformed success is never replayed");
    assert(b.element("pico-usb-progress-save").disabled);assert.match(b.element("pico-usb-progress-state").textContent,/incomplete/);
    malformed=false;delete state.outcomes;delete state.request_id;
    state.target={...target,device_id:"b".repeat(32)};await b.click("pico-usb-progress-load");
    assert(b.element("pico-usb-progress-save").disabled,"previous member drafts cannot be saved to another member");
    assert.match(b.element("pico-usb-progress-state").textContent,/different Pico/);
    await b.click("pico-usb-progress-discard");assert(!b.element("pico-usb-progress-save").disabled);
    state={...base(),target:state.target,draft_revision:"2",station:{callsign:"AA0NT",locator:"EM18",power_dbm:0},station_complete:true,
        apply_domains:{station:true,network:false,radio:false,all:false,drive:false}};
    b.root.managementState={carrier:"consumer_station",host:"192.0.2.1",connected:true,selection_id:"f".repeat(32),session:null};
    await b.click("pico-management-state");
    await b.click("pico-usb-progress-load");
    assert(b.element("pico-usb-progress-apply").disabled,"profile station application belongs to transactional Pico setup");
    assert(!b.element("pico-usb-progress-save").disabled,"independent draft saves remain available");
    profileOwnedStation=false;
    await b.click("pico-usb-progress-load");
    assert(!b.element("pico-usb-progress-apply").disabled,"live station authority permits the first complete draft after migration");
    state.applied_station=structuredClone(state.station);
    await b.click("pico-usb-progress-load");
    assert(!b.element("pico-usb-progress-apply").disabled,"established Config station can apply without recommissioning");
    const retainedDraft=b.element("pico-member-callsign").value;
    authorityRevision='"stale"';await b.click("pico-usb-progress-load");
    assert(b.element("pico-usb-progress-save").disabled,"mismatched authority/progress revisions refuse mutation");
    assert.equal(b.element("pico-member-callsign").value,retainedDraft,"authority races preserve the draft");
    authorityRevision='"r1"';await b.click("pico-usb-progress-load");
    delay=true;const pending=b.click("pico-usb-progress-load");await turn();b.root.PicoManagement.invalidate();release();await pending;
    assert(b.element("pico-usb-progress-save").disabled,"a late read cannot restore an invalidated context");
    console.log("Station progress: incomplete/null/zero, invalid siblings, late edits, malformed success, explicit review, cross-member drafts and profile authority passed");
}
if(require.main===module)tests().catch(error=>{console.error(error);process.exitCode=1;});
module.exports={base};
