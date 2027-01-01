// SPDX-License-Identifier: MIT
'use strict';
const assert = require('node:assert/strict');
module.exports = async function solarCases(request) {
    const path = '/api/control/v1/member/solar';
    async function read() {
        const r = await request({path, method:'GET', body:''});
        assert.equal(r.status,200,JSON.stringify(r).slice(0,500));
        assert(r.body.applied && r.body.storage_healthy && r.etag);
        return r;
    }
    const before = await read();
    const target = before.body.target;
    const settings = structuredClone(before.body.applied);
    settings.enabled = true;
    settings.day_message_nhz = '10140000000000000';
    settings.night_message_nhz = '14096900000000000';
    settings.day = false;
    settings.night = true;
    settings.windows.morning.enabled = false;
    settings.windows.evening.enabled = true;
    settings.lists = {basic:'0', day:'', night:'', morning:'', evening:'20m'};
    function put(action, value, revision, patch={}) {
        const body = JSON.stringify({contract:'Wsprry-Control/1',schema:'solar',target,
            edit:{action,settings:value},...patch});
        return request({path,method:'PUT',body,revision});
    }
    // Use 160 distinct in-band dials. Every list also fills its text budget.
    const mixed = i => Array.from({length:32}, (_,j)=>{
        const hz=14095600+i*32+j;
        return [String(hz)+'Hz','14095.'+(hz%1000)+'kHz','14.095'+(hz%1000)+'MHz',
            '0.014095'+(hz%1000)+'GHz'][j%4];
    }).join(', ').padEnd(512);
    const full = Array(32).fill('20m').join(' ');
    for (const invalid of [full+' 0',mixed(0)+' ','20m@5H','1.1Hz','1e9']) {
        const refused = await put('stage',{...settings,lists:{...settings.lists,day:invalid}},before.etag);
        assert(refused.status>=400);
        assert.equal((await read()).etag,before.etag);
    }
    for (const patch of [{contract:'Wsprry-Control/0'},{contract:'Wsprry-Control/2'},
        {target:{...target,boot_id:'e'.repeat(32)}},{extra:true}]) {
        assert((await put('stage',settings,before.etag,patch)).status>=400);
        assert.equal((await read()).etag,before.etag);
    }
    const capacity = {...settings,lists:Object.fromEntries(Object.keys(settings.lists).map((k,i)=>[k,mixed(i)]))};
    const staged = await put('stage',capacity,before.etag);
    assert.equal(staged.status,200,JSON.stringify(staged).slice(0,500));
    const confirmed = await read();
    assert.deepEqual(confirmed.body.draft,capacity);
    assert.deepEqual(confirmed.body.applied,before.body.applied);
    assert((await put('apply',settings,confirmed.etag)).status>=400);
    assert.equal((await read()).etag,confirmed.etag);
    const duplicate = await put('stage',capacity,confirmed.etag);
    assert.equal(duplicate.status,200,JSON.stringify(duplicate).slice(0,500));
    assert.equal((await read()).etag,confirmed.etag);
    const activated = await put('apply',capacity,confirmed.etag);
    assert.equal(activated.status,200,JSON.stringify(activated).slice(0,500));
    assert.deepEqual((await read()).body.applied,capacity);
    const saved = await put('stage',settings,(await read()).etag);
    assert.equal(saved.status,200,JSON.stringify(saved).slice(0,500));
    assert((await put('apply',settings,before.etag)).status>=400);
    const applied=await put('apply',settings,(await read()).etag);
    assert.equal(applied.status,200,JSON.stringify(applied).slice(0,500));
    const result=await read();
    assert.deepEqual(result.body.applied,settings);
    assert.equal(result.body.draft,null);
    assert.equal(before.body.selection,'unconfigured');
    const baseline=before.body.applied;
    assert((await put('restore_unconfigured',baseline,result.etag)).status>=400);
    assert.equal((await read()).etag,result.etag);
    assert.equal((await put('stage',baseline,result.etag)).status,200);
    const review=await read();
    const restored=await put('restore_unconfigured',baseline,review.etag);
    assert.equal(restored.status,200,JSON.stringify(restored).slice(0,350));
    assert.deepEqual((await read()).body,before.body);
    console.log('Solar protected stage, refusal, 5 x 32 mixed-unit exact readback and explicit Apply passed');
};
