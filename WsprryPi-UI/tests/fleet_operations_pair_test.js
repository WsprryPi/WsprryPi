// SPDX-License-Identifier: MIT
// Production coordinator -> selected actual Pico
// TLS/USB handler. No execution backend, device nodes, or RF.
"use strict";
const assert = require("node:assert/strict");
const {spawnFixtureChild, stopIsolatedProcess} = require("./browser_fixture_process.js"), readline = require("node:readline");
const [driver, ...peerArguments] = process.argv.slice(2);
const [carrier, peer, credentials] = peerArguments;
if (!driver || !peer || !((carrier === "usb" && [2, 3].includes(peerArguments.length))
        || (carrier === "network" && credentials && peerArguments.length === 3))) {
    throw new Error("Expected Fleet driver, network|usb, actual Pico driver, and credentials for network");
}
async function main() {
    const child = spawnFixtureChild(driver, peerArguments, {detached: process.platform !== "win32", stdio: ["pipe", "pipe", "pipe"]});
    const replies = [], waiters = [];let stderr = "", failed, ready, rejectReady, readySeen = false;
    child.stderr.on("data", data => {stderr = (stderr + data).slice(-8192);});
    const readyPromise = new Promise((resolve, reject) => {ready = resolve;rejectReady = reject;});
    readline.createInterface({input: child.stdout}).on("line", line => {
        if (line === "READY") {readySeen = true;ready();return;}
        if (!line.startsWith("{")) return;
        const value = JSON.parse(line);const next = waiters.shift();if (next) next.resolve(value);else replies.push(value);
    });
    child.on("error", error => {failed = error;if (!readySeen) rejectReady(error);for (const next of waiters.splice(0)) next.reject(error);});
    child.on("exit", code => {if (code) failed = new Error(`Fleet driver exit ${code}: ${stderr}`);if (!readySeen) rejectReady(failed || new Error("Fleet driver exited before readiness"));for (const next of waiters.splice(0)) next.reject(failed || new Error("Fleet driver exited"));});
    const deadline = setTimeout(() => {failed = new Error("Fleet pair watchdog: " + stderr);for (const next of waiters.splice(0)) next.reject(failed);if (!readySeen) rejectReady(failed);void stopIsolatedProcess(child).catch(() => {});}, 120000);

    function exchange(request) {
        if (failed) return Promise.reject(failed);
        const response = replies.length ? Promise.resolve(replies.shift()) : new Promise((resolve, reject) => waiters.push({resolve, reject}));
        child.stdin.write(JSON.stringify(request) + "\n");return response;
    }
    try {
        await readyPromise;
        const read=()=>exchange({method:'GET',resource:'operations',ids:'',body:'',etag:''});
        const first=await read();
        assert.equal(first.status,200);
        const before=first.body;
        assert.equal(before.assignments[0].name,before.assignments[1].name,'duplicate display names retain distinct IDs');
        for(const output of Object.values(before.outputs)) {
            assert.equal(output.state,'migration_required');
            assert.equal(output.can_resume,false);assert.equal(output.can_pause,false);assert.equal(output.can_reconcile,false);
        }
        for(const operation of ['assign','enable','pause','schedule','recover','remove']) {
            const result=await exchange({method:'POST',body:JSON.stringify({operation,device_id:'a'.repeat(32)}),etag:first.etag,resource:'fleet'});
            assert.equal(result.status,409);assert.equal(result.body.error.code,'migration_required');
        }
        assert.deepEqual((await read()).body.assignments,before.assignments);
        const peerStatus=await exchange({peer_status:true});assert.equal(peerStatus.status,200);
        assert.equal(peerStatus.body.job.owner_id,null);assert.equal(peerStatus.body.job.output_active,false);
        assert.equal(peerStatus.legacy_contacts,0);assert.equal(peerStatus.saved_unchanged,true);
        const incarnation=before.controller_incarnation;
        const failedReplacement=await exchange({fail_replace:true});assert.equal(failedReplacement.status,503);
        assert.equal(failedReplacement.body.error.code,'fleet_unavailable');
        assert.equal((await read()).status,503);
        await exchange({replace:true});
        const restored=await read();assert.equal(restored.status,200);assert.notEqual(restored.body.controller_incarnation,incarnation);
        assert.deepEqual(restored.body.assignments,before.assignments);
        const final=await exchange({peer_status:true});assert.equal(final.legacy_contacts,0);assert.equal(final.saved_unchanged,true);
        assert.equal(final.body.job.owner_id,null);assert.equal(final.body.job.output_active,false);
        console.log(`Fleet ${carrier}: shipped read coordinator, duplicate names, preserved legacy duties, refused actions, no carrier reconnect, corrupt/replaced owner, and actual Pico management status passed.`);
    } finally {
        clearTimeout(deadline);child.stdin.end();
        if (child.exitCode === null && child.signalCode === null) {
            let grace;
            await Promise.race([new Promise(resolve => child.once("exit", resolve)), new Promise(resolve => {grace = setTimeout(resolve, 1000);})]);clearTimeout(grace);
        }
        await stopIsolatedProcess(child);
    }
}
main().catch(error => {console.error(error);process.exitCode = 1;});
