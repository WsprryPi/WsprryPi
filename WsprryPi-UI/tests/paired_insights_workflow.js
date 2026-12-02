// SPDX-License-Identifier: MIT
'use strict';
const assert = require('node:assert/strict');

module.exports = async function pairedInsights({run, waitFor, device, writes, probeDuringReview}) {
    const replacement = 'https://replacement.example';
    await waitFor(() => run("document.querySelectorAll('#insights-stations input').length===1 && !ControllerMode.blocked"), 'paired station inventory');
    assert.match(await run("document.getElementById('insights-stations').textContent"), new RegExp(device));
    await waitFor(() => run("!document.getElementById('insights-tab').disabled"), 'Insights discovery without opening tab', 12000);
    await run("document.getElementById('insights-tab').click(); document.querySelector('#insights-stations input').click()");
    const click = name => run("document.getElementById('insights-"+name+"').click()");
    const status = () => run("document.querySelector('#insights-stations p').textContent");
    const read = async () => {
        await click('read');
        await waitFor(() => run("!document.getElementById('insights-read').disabled"), 'station readback');
        return status();
    };
    assert.match(await read(), /Enrolled collector https:\/\/old\.example/);
    await run("document.getElementById('insights-address').value="+JSON.stringify(replacement));
    await click('reassign');
    await waitFor(() => run("!document.getElementById('insights-confirmation').hidden"), 'destination review');
    assert.match(await run("document.getElementById('insights-review').textContent"),/replacement\.example.*from https:\/\/old\.example/);
    assert.equal(await writes(),0,'Reading and preview must leave the station untouched');
    await probeDuringReview();
    assert.equal(await writes(),0,'Background discovery preserves the open review');
    await click('confirm');
    await waitFor(() => run("!document.getElementById('insights-read').disabled"), 'confirmed change',25000);
    assert.match(await status(),/Destination saved\. Enrollment pending\./);
    assert.match(await read(),/Awaiting enrollment at https:\/\/replacement\.example/);
    assert.equal(await writes(),1,'Only the confirmed PUT may reach the station');
    const negative = await run(`(async () => {
        const path='/api/control/v1/targets/'+${JSON.stringify(device)}+'/insights';
        const headers={'Content-Type':'application/json','X-WsprryPico-Request':'1'};
        const session=await fetch('/api/control/v1/host/management-session',{method:'POST',headers,
            body:JSON.stringify({contract:'Wsprry-Control/1',schema:'controller-browser-session'})});
        const preview=await fetch(path);
        const {binding,ticket}=await preview.json();
        const outcomes=[];
        for(const csrf of [null,'0'.repeat(64)]){
            const response=await fetch(path,{method:'PUT',headers:csrf?{...headers,'X-WsprryPi-CSRF':csrf}:headers,
                body:JSON.stringify({action:'reassign',collector:${JSON.stringify(replacement)},binding,ticket})});
            outcomes.push([response.status,(await response.json()).error.code]);
        }
        return [session.status,preview.status,binding.device_id,outcomes];
    })()`);
    assert.deepEqual(negative,[200,200,device,[[403,'csrf_failed'],[403,'csrf_failed']]]);
    assert.match(await read(), /Awaiting enrollment at https:\/\/replacement\.example/);
    assert.equal(await writes(),1,'Rejected PUTs and refresh must preserve the confirmed station state');
    console.log('PASS shipped Setup, concurrent discovery with pending confirmation, protected GET and PUT, CSRF refusal, and exactly one confirmed station change');
};
