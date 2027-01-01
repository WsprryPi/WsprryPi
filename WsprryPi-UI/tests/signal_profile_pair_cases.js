// SPDX-License-Identifier: MIT
'use strict';
const assert = require('node:assert/strict');

module.exports = async function signalProfiles(read, write, qrss) {
    const initial = await read();
    for (const patch of [{start_minute:60}, {repeat_minutes:0}, {start_second:'5'},
                         {first_start_utc_ns:'1793001605000000000'}, {period_s:600}]) {
        const refused = await write({...qrss,...patch}, 'draft');
        assert.equal(refused.status, 400, JSON.stringify(refused));
        const unchanged = await read();
        assert.equal(unchanged.etag, initial.etag);
        for (const key of ['profiles','drafts','selection','saved'])
            assert.deepEqual(unchanged.body[key], initial.body[key]);
    }
    for (const field of ['frequency_nhz', ...Object.keys(qrss.message.timing)]) {
        const invalid = structuredClone(qrss);
        const owner = field === 'frequency_nhz' ? invalid.message : invalid.message.timing;
        owner[field] = '0';
        const refused = await write(invalid, 'draft');
        assert.equal(refused.status, 400, JSON.stringify(refused));
        assert.equal(refused.body.mutation_attempted, false);
        assert.equal((await read()).etag, initial.etag);
    }
    const profiles = {qrss};
    const drafts = {};
    for (const [mode, delta] of [['qrss', 0], ['fskcw', 1], ['dfcw', 2]]) {
        const profile = structuredClone(qrss);
        if (delta) {
            profile.message.mode = mode;
            profile.message.message = delta === 1 ? 'T' : 'A';
            profile.message.frequency_nhz = String(10140000000000000n + BigInt(delta) * 10000000000n);
            profile.message.space_frequency_nhz = String(BigInt(profile.message.frequency_nhz) + (delta === 1 ? -5000000000n : 5000000000n));
            profile.start_minute = profile.start_second = delta === 1 ? 0 : 59;
            profile.repeat_minutes = delta === 1 ? 7 : 90;
            profile.message.timing.dot_ns = String(1000000000 + delta);
            const saved = await write(profile, 'schedule');
            assert.equal(saved.status, 200, JSON.stringify(saved));
        }
        profiles[mode] = profile;
        const draft = structuredClone(profile);
        draft.message.message = ['E','I','S'][delta].repeat(32);
        const saved = await write(draft, 'draft');
        assert.equal(saved.status, 200, JSON.stringify(saved));
        drafts[mode] = draft;
    }
    const modes = Object.keys(profiles);
    assert.equal((await read()).body.selection.wspr_applied, true);
    modes.push('wspr');
    let lastCw = 'dfcw';
    async function select(mode) {
        const reply = await write({mode, stop:false}, 'select');
        assert.equal(reply.status, 200, JSON.stringify(reply));
        const {body} = await read();
        if (mode !== 'wspr') lastCw = mode;
        assert.deepEqual(body.saved, profiles[lastCw]);
        assert.equal(body.selection.wspr_applied, true);
        assert.equal(body.selection.mode, mode);
        assert.equal(body.selection.enabled, false);
        assert.deepEqual(body.profiles, profiles);
        assert.deepEqual(body.drafts, drafts);
    }
    for (const from of modes) for (const to of modes) {
        if (from === to) continue;
        await select(from);
        await select(to);
    }
    await select('qrss');
    console.log('Applied profiles and independent CW drafts preserved across', modes.length * (modes.length - 1), 'directed switches');
};
