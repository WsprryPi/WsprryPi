// SPDX-License-Identifier: MIT
"use strict";
const assert = require("node:assert/strict");
const vm = require("node:vm");
const code = require("node:fs").readFileSync(require.resolve("../data/controller-mode.js"), "utf8");

let now = 100000;
const shared = new Map();
function tab() {
    const events = {}, elements = {}, timers = new Map();
    const node = id => elements[id] ??= {
        hidden: true, dataset:{}, classList:{toggle(){}}, querySelector:node,
        addEventListener: (name, fn) => events[name] = fn, setAttribute(){}, removeAttribute(){}
    };
    let next = 0, calls = 0, reply = 503;
    const set = (fn, ms, interval = 0) => {
        timers.set(++next, {fn, time:now+ms, interval});
        return next;
    };
    const window = {
        document:{getElementById:node, documentElement:node("root"), querySelectorAll:()=>[], addEventListener:(name,fn)=>events[name]=fn},
        dispatchEvent(){}, addEventListener:(name,fn)=>events[name]=fn,
        localStorage:{getItem:k=>shared.get(k),setItem:(k,v)=>shared.set(k,v),removeItem:k=>shared.delete(k)},
        setTimeout:set, setInterval:(fn,ms)=>set(fn,ms,ms),
        fetch:async (url,options)=>{
            assert.equal(url,"/version");
            assert.equal(options.method ?? "GET","GET");
            calls++;
            const status = await reply;
            return {status,ok:status===200,json:async()=>({host_status:{role:"transmitter"}})};
        }
    };
    const cancel = id=>timers.delete(id);
    vm.runInNewContext(code, {window,Event,AbortSignal,Date:{now:()=>now},clearTimeout:cancel,clearInterval:cancel});
    events.DOMContentLoaded();
    return {events,node,check:window.ControllerMode.refresh,mode:window.ControllerMode,
        calls:()=>calls,respond:value=>reply=value,async advance(ms) {
            const end=now+ms;
            while (timers.size) {
                const [id,t]=[...timers].sort((a,b)=>a[1].time-b[1].time)[0];
                if(t.time>end) break;
                now=t.time;
                if(t.interval) t.time+=t.interval;
                else timers.delete(id);
                t.fn();
                await new Promise(resolve=>setImmediate(resolve));
            }
            now=end;
        }};
}
(async()=>{
    const first=tab();
    await first.check();
    await first.advance(10000);
    assert.equal(first.calls(),3);
    assert.match(first.node("hostCheckClock").textContent,/10 s/);
    const second=tab();
    await second.check();
    first.events.pagehide();
    await second.advance(35000);
    assert.equal(second.calls(),7);
    assert.match(second.node(".page-warning__message").textContent,/timed out/);
    await second.advance(60000);
    assert.equal(second.calls(),7);
    assert(second.mode.blocked);
    const reload=tab();
    await reload.check();
    await reload.advance(10000);
    assert.equal(reload.calls(),1);
    const prior = reload.node(".page-warning__message").textContent;
    await reload.events.click();
    assert.notEqual(reload.node(".page-warning__message").textContent, prior);
    await reload.advance(10000);
    assert.equal(reload.calls(),2);
    let release;
    reload.respond(new Promise(resolve=>release=resolve));
    const attempt=reload.events.click();
    assert.equal(reload.events.click(),attempt);
    await new Promise(resolve=>setImmediate(resolve));
    assert.equal(reload.calls(),3);
    reload.events.pagehide();
    release(200);
    await attempt;
    assert(reload.mode.blocked);
    second.respond(200);
    await second.events.click();
    assert(second.mode.transmitter);
    assert.equal(shared.size,0);
    second.respond(503);
    await second.check();
    second.respond(200);
    await second.advance(5000);
    assert(second.mode.transmitter);
    for(const refusal of [403,404,501]) {
        second.respond(refusal);
        await second.check();
        const count=second.calls();
        await second.advance(60000);
        assert(second.mode.blocked);
        assert.equal(second.calls(),count);
    }
    console.log("PASS: bounded host checks, shared deadline, stale results and explicit retry");
})().catch(error=>{console.error(error);process.exitCode=1;});
