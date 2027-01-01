// SPDX-License-Identifier: MIT
// Exercise the shipped Setup page and browser transport with disposable HTTP peers.
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const http = require('node:http');
const os = require('node:os');
const path = require('node:path');
const h = require('./browser_harness');
const vectors = require('../../src/device_management/contract/control-controller-vectors.json').cases;
const sample = name => structuredClone(vectors.find(item => item.name === name).value);
const a = 'a'.repeat(32), b = 'b'.repeat(32), host = 'c'.repeat(32);
const collector = 'https://insights.example.org:8443';
const replacement = 'https://replacement.example.org:8443';
const ticket = 'f'.repeat(32), csrf = 'e'.repeat(64);
const stations = new Map([a,b].map(id => [id, {
    package:'installed', enrollment:'ready', requested:false, workers:'stopped',
    producer:true, startup:true, collector, pending:null, revision:"9".repeat(64), upload:false, remote:null, ack:null, ack_origin:null, reassignment:true
}]));

(async () => {
    const captures = fs.mkdtempSync(path.join(os.tmpdir(),'insights-setup-'));
    let php, proxy, browser, client, profile, failure;
    let offline = false, loseReply = false, local = false, arrived, release;
    const writes = [];
    let pairedPresence="installed";
    let busyRead = true;
    function context(id) {
        const value = sample(local && id === a ? 'Pi closed target context' : 'paired Pi context');
        value.target.device_id = id;
        value.binding.device_id = id;
        value.target.name = id === a ? 'Station A' : 'Station B';
        return value;
    }
    try {
        const port = await h.freePort();
        php = h.spawnFixtureChild('php',['-S','127.0.0.1:'+port,'-t','data','tests/browser_fixture_router.php'],
            {cwd:path.resolve(__dirname,'..')});
        await h.waitForSpawn(php);
        await h.waitForPhp(php,'http://127.0.0.1:'+port+'/index.php?page=config');
        proxy = http.createServer(async (req,res) => {
            const url = new URL(req.url,'http://fixture').pathname;
            const reply = (value, headers={}) => {
                res.writeHead(200,{'Content-Type':'application/json','Cache-Control':'no-store',...headers});
                res.end(JSON.stringify(value));
            };
            if (url === '/version') {
                const host_status = local ? {role:'transmitter'} : {role:'controller-only',controller_ready:true,
                    device_id:host,local_output:null,local_transmission_available:false};
                return reply({host_status});
            }
            if (url.endsWith('/host/devices')) {
                res.writeHead(503, {'Content-Type':'application/json'});
                return res.end(JSON.stringify({error:{code:'authority_pending'}}));
            }
            if (url.endsWith('/host/readiness')) {
                const value = sample('P209 native recovery readiness');
                return reply({...value,device_id:local ? a : host,role:local?'transmitter':'controller-only',
                    state:'ready',recovery_editable:false});
            }
            if (url.endsWith('/host/pairing/insights-presence')) return reply({device_id:local ? a : host,package:pairedPresence});
            if (url.endsWith('/'+a+'/insights-presence')) return reply({device_id:a,package:stations.get(a).package});
            if (url.endsWith('/targets')) return reply({contract:'Wsprry-Control/1',schema:'targets',
                targets:[a,b].map(id => context(id).target)});
            if (url.endsWith('/host/management-session')) return reply({contract:'Wsprry-Control/1',
                schema:'controller-browser-session'},{'X-WsprryPi-CSRF':csrf});
            const id = url.split('/').at(-2);
            if (stations.has(id) && url.endsWith('/context')) return reply(context(id));
            if (stations.has(id) && url.endsWith('/insights')) {
                if (busyRead && req.method === 'GET' && id === a) {
                    busyRead = false;
                    res.writeHead(503,{'Content-Type':'application/json'});
                    return res.end(JSON.stringify({contract:'Wsprry-Control/1',schema:'target-error',error:{code:'authority_pending',retryable:false}}));
                }
                if (offline && id === b) {res.writeHead(503);return res.end();}
                if (req.method === 'PUT') {
                    let raw = '';
                    for await (const part of req) raw += part;
                    const body = JSON.parse(raw);
                    assert.deepEqual(body.binding,context(id).binding);
                    assert.equal(body.ticket,ticket);
                    assert.equal(req.headers['x-wsprrypi-csrf'],csrf);
                    const expected = body.action === 'reassign' ? replacement : body.action === 'enable' ? collector : null;
                    assert.equal(body.collector,expected);
                    writes.push(id);
                    if (body.action === 'reassign')
                        Object.assign(stations.get(id),{pending:replacement, enrollment:'pending', upload:false, ack:1735689600, ack_origin:collector});
                    else Object.assign(stations.get(id),{requested:body.action === 'enable',
                        workers:body.action === 'enable' ? 'running' : 'stopped',upload:body.action === 'enable'});
                    if (arrived) {arrived(); await new Promise(resolve => {release=resolve;}); arrived=null;}
                    if (loseReply) {
                        loseReply=false;
                        // A gateway can lose its upstream reply after the station committed.
                        res.writeHead(504);return res.end();
                    }
                }
                return reply({binding:context(id).binding,ticket,station:stations.get(id)});
            }
            const upstream = http.request({hostname:'127.0.0.1',port,path:req.url,method:req.method,
                headers:req.headers}, response => {res.writeHead(response.statusCode,response.headers);response.pipe(res);});
            upstream.on('error',() => res.destroy());
            req.pipe(upstream);
        });
        await new Promise(resolve => proxy.listen(0,'127.0.0.1',resolve));
        const url = 'http://127.0.0.1:'+proxy.address().port+'/index.php?page=config';
        profile = h.createBrowserProfile();
        ({browser,client} = await h.launchBrowser({profile,args:['--headless=new','--no-sandbox','--disable-gpu']}));
        const js = expression => client.evaluate(expression);
        const open = async () => {
            await client.send('Page.navigate',{url});
            await h.waitFor(() => js("document.querySelectorAll('#insights-stations input').length===2 && !ControllerMode.blocked"),'verified inventory');
            await h.waitFor(() => js("!document.getElementById('insights-tab').disabled"),'independent package discovery');
            await js("window.el = name => document.getElementById('insights-'+name);el('tab').click();el('stations').querySelector('input').click()");
        };
        const click = id => js("el('"+id+"').click()");
        const confirm = () => h.waitFor(() => js("!el('confirmation').hidden"),'confirmation');
        const finished = () => h.waitFor(() => js("el('message').textContent.includes('Review the result') && !el('read').disabled"),'readback');
        const read = async () => {
            await click('read');
            await h.waitFor(() => js("el('message').textContent.includes('Status read finished') && !el('read').disabled"),'status read');
        };
        await client.send('Page.navigate',{url});
        await h.waitFor(() => js(`window.ControllerMode?.active && !ControllerMode.blocked &&
            document.getElementById('fleet-tab').matches('.active:enabled') &&
            document.getElementById('fleet-tab').getClientRects().length > 0`), 'Controller-only Setup opens Fleet');
        await h.waitFor(() => js(`document.getElementById('fleet-device').disabled &&
            document.getElementById('fleet-device').textContent === 'Device list unavailable'`), 'Catalog 503 replaces loading placeholder');
        // A deep link cannot reveal Insights during initial discovery.
        pairedPresence='unknown';
        await client.send('Page.navigate',{url:url+'&setup_tab=%23insights-pane'});
        await h.waitFor(() => js("document.readyState==='complete' && !ControllerMode.blocked"),'Setup loaded');
        assert.equal(await js("document.getElementById('insights-tab').closest('[hidden]') !== null && !document.getElementById('insights-pane').classList.contains('active')"),true);
        await h.waitFor(() => js("!document.getElementById('insights-tab').disabled"),'unknown becomes visible at the first deadline',9000);
        assert.equal(await js("document.getElementById('insights-tab').getAttribute('aria-selected')"),'false');
        pairedPresence='missing';
        await h.waitFor(() => js("document.getElementById('insights-tab').disabled"),'confirmed empty controller hides Insights',10000);
        pairedPresence='installed';
        await open();
        assert.equal(await js("el('tab').closest('li').previousElementSibling.querySelector('button').id"), 'fleet-tab');
        assert.equal(await js("el('pane').classList.contains('active') && document.getElementById('configPageTitle').textContent === 'Insights'"), true);
        await click('enable');
        assert.equal(await js("el('address').getAttribute('aria-invalid')"),'true');
        await js("el('address').value="+JSON.stringify(collector)+";el('address').dispatchEvent(new Event('input'))");
        assert.equal(await js("el('address-error').hidden"),true);
        await click('enable'); await confirm();
        assert.equal(busyRead,false);
        assert.equal(writes.length,0,'Retrying a busy preview can only read');
        await click('cancel');
        assert.equal(await js("document.activeElement===el('enable') && el('confirmation').hidden"),true);
        assert.match(await js("el('message').textContent"),/canceled/);
        await click('enable'); await confirm();
        assert.equal(writes.length,0);
        const started = new Promise(resolve => {arrived=resolve;});
        loseReply=true;
        await click('confirm'); await h.waitFor(() => typeof release === 'function','write dispatched');
        await started;
        await js("const device=document.getElementById('setup-device');device.value='pi:'+'b'.repeat(32);device.dispatchEvent(new Event('change'))");
        release(); await finished();
        assert.deepEqual(writes,[a]);
        assert.equal(stations.get(b).requested,false);
        assert.match(await js("el('stations').firstChild.textContent"),/unconfirmed response/);
        await js("el('stations').querySelectorAll('input')[1].click()");
        offline=true;
        await click('disable'); await confirm(); await click('confirm'); await finished();
        assert.deepEqual(writes,[a,a]);
        assert.match(await js("el('stations').lastChild.textContent"),/unavailable/i);
        for (const width of [1200,390]) for (const theme of ['light','dark']) {
            await client.send('Emulation.setDeviceMetricsOverride',{width,height:900,mobile:width<500,deviceScaleFactor:1});
            await js("document.documentElement.dataset.bsTheme='"+theme+"';el('setup').scrollIntoView({block:'center',behavior:'instant'})");
            await client.settleRendering();
            assert(await js("el('setup').getBoundingClientRect().height > 100 && document.documentElement.scrollWidth<=innerWidth"));
            const shot = await client.send('Page.captureScreenshot',{format:'png'});
            fs.writeFileSync(path.join(captures,theme+'-'+width+'.png'),Buffer.from(shot.data,'base64'));
        }
        await js("el('stations').querySelectorAll('input')[1].click();el('address').value="+JSON.stringify(replacement));
        await click('reassign'); await confirm();
        assert.match(await js("el('review').textContent"),/replacement\.example.*from https:\/\/insights\.example/);
        await click('confirm'); await finished();
        const moved = await js("el('stations').firstChild.textContent");
        assert.match(moved,/Enrollment pending/); assert.match(moved,/from https:\/\/insights\.example/);
        assert.equal(stations.get(b).pending,null);
        local=true;offline=false;stations.get(a).reassignment=false;stations.get(a).revision=null;
        await open();
        await js("el('read').click();PicoFirmwareSafety.begin()");
        await h.waitFor(()=>js("el('message').textContent.includes('Status read finished')"),'Insights read during maintenance');
        assert(await js("PicoFirmwareSafety.locked && el('read').disabled"));
        await js("PicoFirmwareSafety.observeFirmware({running:false,maintenance:false})");
        assert(await js("!el('read').disabled && el('stations').querySelector('input').checked"),
            'Restore selected station actions after the hold without another read');
        assert.match(await js("el('stations').firstChild.textContent"),/Current forwarding state unknown/,
            'A response that crossed the hold cannot authorize a change');
        await read();
        assert.match(await js("el('stations').firstChild.textContent"),/This Pi.*Station package installed/);
        await js("el('address').value="+JSON.stringify(collector)); await click('reassign'); await h.waitFor(() => js("el('stations').textContent.includes('does not support')"),'unsupported enrollment');
        assert.deepEqual(writes,[a,a,a]);
        const missing = Object.fromEntries(Object.keys(stations.get(a)).map(key => [key,null]));
        stations.set(a,{...missing,package:'missing',reassignment:false});
        await read(); assert.match(await js("el('stations').firstChild.textContent"),/package missing/i);
        pairedPresence='missing';
        await h.waitFor(() => js("el('tab').disabled && el('tab').parentElement.hidden && document.getElementById('fleet-tab').classList.contains('active')"),'all missing hides active tab and returns to Fleet',12000);
        pairedPresence='unknown';
        await h.waitFor(() => js("!el('tab').disabled && !el('pane').classList.contains('active')"),'offline peer reveals tab without selecting it',12000);
        console.log('PASS fleet preview, protected apply, target switch, lost response, offline peer, local status, unsupported enrollment, and desktop/mobile captures in '+captures);
    } catch (error) {
        failure=error;
        if (client) console.error(await client.evaluate("document.getElementById('insights-setup')?.innerText"));
    } finally {
        if (release) release();
        await h.finishFixture({failure,php,browser,client,profile,cleanups:proxy?[() => h.closeServer(proxy)]:[]});
    }
})().catch(error => {console.error(error);process.exitCode=1;});
