// SPDX-License-Identifier: MIT
// Actual Pi UI -> protected API/runtime -> unmodified Pico persistence/crypto.
"use strict";
const assert=require("node:assert/strict"),path=require("node:path"),{spawnFixtureChild:spawn,finishChildren}=require("./browser_fixture_process.js"),readline=require("node:readline");
const {browser,response}=require("./pico_management_fixture.js");
const build=path.resolve(process.argv[2]);
function channel(child) {
    const queue=[],waiting=[];
    readline.createInterface({input:child.stdout}).on("line",line=>waiting.length?waiting.shift()(line):queue.push(line));
    return ()=>queue.length?Promise.resolve(queue.shift()):new Promise((resolve,reject)=>{
        const timer=setTimeout(()=>reject(Error(`stage=progress-pair-reply; expected=complete response line; child_exit=${child.exitCode}; child_signal=${child.signalCode}; hang_guard=45000ms`)),45000);
        waiting.push(line=>{clearTimeout(timer);resolve(line);});
    });
}

async function scenario(carrier,migrated=false) {
    let server,client,primary;
    try {
        const consumer=carrier!=="engineering_mtls";
        let serverLine;
        if(!consumer) {
            server=spawn(path.join(build,"pico_tls_server"),["0","a","settings"],{stdio:["pipe","pipe","inherit"]});
            serverLine=channel(server);assert.match(await serverLine(),/^READY /);
            client=spawn(path.join(build,"pico_management_config_client"),[path.join(build,"credentials-v3")],{stdio:["pipe","pipe","inherit"]});
        } else client=spawn(path.join(build,"consumer_interop"),["--stdio",(carrier==="consumer_ap"?"ap":"station")+(migrated?"-migrated":"")],{stdio:["pipe","pipe","inherit"]});
        const next=channel(client),calls=[];
        if(consumer)assert.match(await next(),/^READY /);
        const command=async value=>{client.stdin.write(JSON.stringify(value)+"\n");return JSON.parse(await next());};
        const dump=async()=>{
            if(consumer)return command({control:"dump"});
            server.stdin.write("DUMP\n");return JSON.parse((await serverLine()).replace(/^DUMP /,""));
        };
        const b=browser(async r=>{
            const result=await command({method:r.method,path:r.url,body:r.body?JSON.stringify(r.body):"",revision:r.headers?.["If-Match"]||"",headers:r.headers||{}});
            calls.push(result);return response(result.body,result.status,result.etag);
        });
        if(consumer) {
            b.element("pico-management-carrier").value=carrier;b.element("pico-management-host").value=carrier==="consumer_ap"?"192.168.4.1":"192.168.1.53";
            b.element("pico-management-password").value="test-password";
            await b.click("pico-management-connect");assert.equal(calls.at(-1).status,200,JSON.stringify(calls.at(-1)));
        }
        const initial=await dump();
        if(migrated) {
            assert.equal(initial.config.station.callsign,"");
            assert.equal(initial.config.enabled,false);
            assert.deepEqual(initial.config.schedules,[]);
        }
        // Preserve the established API's non-station units while the new UI
        // edits station only. Pins normalize their omitted default polarity.
        const originalProgress=await command({method:"GET",path:"/api/control/v1/member/progress",body:""});
        assert.equal(originalProgress.status,200,JSON.stringify(originalProgress));
        const pins={engine:"direct",rf_gp:28,i2c_pair:null,button_gp:14,amplifier_gp:null,lpf_gps:[],indicator:"onboard_led",indicator_gp:null};
        const independent=await command({method:"POST",path:"/api/control/v1/member/progress/update",revision:originalProgress.etag,
            body:JSON.stringify({contract:'Wsprry-Control/1',schema:"progress",target:originalProgress.body.target,request_id:"7".repeat(32),fields:{pins,enabled:false,schedules:[]}})});
        assert.equal(independent.status,200,JSON.stringify(independent));
        assert.equal(independent.body.fields.enabled,false);assert.deepEqual(independent.body.fields.schedules,[]);
        assert.equal(independent.body.fields.pins.indicator_active_high,true);
        // A valid omission preserves a prior false draft rather than defaulting true.
        for(const [id,plan] of [['8',{...pins,amplifier_active_high:false}],['9',pins]]) {
            const current=await command({method:'GET',path:'/api/control/v1/member/progress',body:''});assert.equal(current.status,200,JSON.stringify(current));
            const changed=await command({method:'POST',path:'/api/control/v1/member/progress/update',revision:current.etag,
                body:JSON.stringify({contract:'Wsprry-Control/1',schema:'progress',target:current.body.target,request_id:id.repeat(32),fields:{pins:plan}})});
            assert.equal(changed.status,200,JSON.stringify(changed));assert.equal(changed.body.fields.pins.amplifier_active_high,false);
            const emitted=changed.exchanges?.find(e=>e.method==='POST')?.body;
            if(id==='9'&&typeof emitted==='string')assert(!Object.hasOwn(JSON.parse(emitted).fields.pins,'amplifier_active_high'));
        }
        const edit=(name,value)=>{b.element("pico-member-"+name).value=value;b.element("pico-member-"+name).listeners.input();};
        await b.click("pico-usb-progress-load");assert.equal(calls.at(-1).status,200,JSON.stringify(calls.at(-1)));
        edit("callsign","K1ABC");edit("locator","");edit("power","0");
        await b.click("pico-usb-progress-save");assert.equal(calls.at(-1).status,200,JSON.stringify(calls.at(-1)));
        assert.deepEqual(calls.at(-1).body.outcomes,{callsign:"saved",locator:"cleared",power_dbm:"saved"});
        assert.equal(calls.at(-1).body.station_complete,false);assert.equal(calls.at(-1).body.station.power_dbm,0);
        const after=await dump();assert.deepEqual(after.config,initial.config);assert.equal(after.generation,initial.generation);
        await b.click("pico-usb-progress-load");edit("locator","BAD");edit("power","");
        await b.click("pico-usb-progress-save");assert.equal(calls.at(-1).status,200,JSON.stringify(calls.at(-1)));
        assert.equal(calls.at(-1).body.outcomes.locator,"invalid");assert.equal(calls.at(-1).body.outcomes.power_dbm,"cleared");
        assert.equal(b.element("pico-member-locator").value,"BAD");assert.match(b.element("pico-member-locator-progress").textContent,/Invalid/);
        await b.click("pico-usb-progress-load");edit("locator","EM18");edit("power","0");
        await b.click("pico-usb-progress-save");assert.equal(calls.at(-1).status,200,JSON.stringify(calls.at(-1)));
        await b.click("pico-usb-progress-load");assert.equal(calls.at(-1).body.station_complete,true);
        const saved=calls.at(-1);
        assert(!b.element("pico-usb-progress-apply").disabled);
        await b.click("pico-usb-progress-apply");assert.equal(calls.at(-1).status,200,JSON.stringify(calls.at(-1)));
        assert.deepEqual(calls.at(-1).body.config.station,{callsign:"K1ABC",locator:"EM18",power_dbm:0});
        assert.match(b.element("pico-usb-progress-state").textContent,/station progress applied/);
        const applied=await dump();assert.equal(applied.config.station.callsign,"K1ABC");
        if(migrated) {
            assert.equal(applied.config.enabled,false);
            assert.equal(applied.prepares,initial.prepares);
            assert.deepEqual(applied.config.station,{callsign:"K1ABC",locator:"EM18",power_dbm:0});
        }
        assert.deepEqual(applied.config.wifi,initial.config.wifi);assert.deepEqual(applied.config.pins,initial.config.pins);
        assert.deepEqual(applied.config.schedules,initial.config.schedules);
        console.log(`${carrier}${migrated?" migrated":""}: genuine UI partial/null/zero/invalid field persistence, unchanged applied configuration and explicit application/profile authority passed`);
    } catch(error){primary=error;} finally {await finishChildren({failure:primary,children:[client,server]});}
}
(async()=>{
    for(const carrier of ["consumer_station","consumer_ap"])await scenario(carrier,true);
    for(const carrier of ["engineering_mtls","consumer_station","consumer_ap"])await scenario(carrier);
})().catch(error=>{console.error(error);process.exitCode=1;});
