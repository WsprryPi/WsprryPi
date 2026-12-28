"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const path = require("node:path");
const source = fs.readFileSync(path.join(__dirname, "../data/index.js"), "utf8");
const siteSource = fs.readFileSync(path.join(__dirname, "../data/site.js"), "utf8");
const begin = source.indexOf("function refreshSi5351Addresses(");
const end = source.indexOf("\nfunction ", begin + 1);
let backend = "gpio", bus = 1;
const field = { value: "0x61", disabled: false, replaceChildren() {}, setAttribute() {} };
const hint = { textContent: "" };
const requests = [], populations = [];
const context = {
    document: { getElementById: id => id === "si5351_i2c_address" ? field : hint },
    selectedTransmitBackend: () => backend,
    selectedI2cBusValue: () => bus,
    nativeSi5351Transport: () => false, availableI2cBuses: () => [{Number:1},{Number:2}],
    updateBackendPlatformSupportUi() {},
    selectedAdapterIdentity: () => "",
    formatSi5351Address: String,
    normalizedSi5351Addresses: list => Array.isArray(list) ? list : [],
    Option: function () {},
    si5351AddressDiscoverySequence: 0,
    si5351AddressInventoryState: {},
    SI5351_ADDRESSES_ENDPOINT: "/inventory",
    CONFIG_REQUEST_TIMEOUT_MS: 5000,
    window: { WSPRRYPI_PLATFORM: {} },
    validateTransmitterHardwareFields() {}, validatePage() {}, scheduleAutosave() {},
    populateSi5351Addresses: (...args) => populations.push(args),
    ajaxWithEndpointFallback(endpoint, options) {
        const request = { endpoint, options };
        requests.push(request);
        return { done(callback) { request.done = callback; return this; },
                 fail(callback) { request.fail = callback; return this; } };
    },
};
vm.createContext(context);
vm.runInContext(source.slice(begin, end), context);
// Execute the actual selection handler and population calls: loading an active
// Si5351 config must not scan the old bus before its saved settings are ready.
let backendChange;
context.clickTransmitBackend = () => {};
context.transmitBackendForUi = value => value === "si5351" ? "si5351" : "gpio";
context.$ = () => ({
    on(event, callback) { backendChange = callback; },
    prop(name, checked) { backend = checked ? "si5351" : "gpio"; return this; },
    trigger(event, extra) { backendChange({}, ...(extra || [])); },
});
const handlerStart = source.indexOf('    $("#transmit_backend, #transmit_gpio").on("change"');
vm.runInContext(source.slice(handlerStart, source.indexOf('    $("#tx_pin").on', handlerStart)), context);
const selectionStart = source.indexOf("function setTransmitBackendSelection(");
vm.runInContext(source.slice(selectionStart, source.indexOf("\nfunction ", selectionStart + 1)), context);
context.transmitBackend = "si5351";
context.si5351I2cBus = 1;
context.si5351I2cAddressRaw = "0x61";
bus = 0;
vm.runInContext(siteSource.match(/setTransmitBackendSelection\(transmitBackend[^;]*;/)[0], context);
assert.equal(requests.length, 0, "configuration population defers inventory until saved bus/address are ready");
bus = 1;
const refreshStart = siteSource.indexOf('                    if (selectedTransmitBackend() === "si5351" &&');
vm.runInContext(siteSource.slice(refreshStart, siteSource.indexOf("                    // Enable the form", refreshStart)), context);
assert.equal(requests.length, 1, "active Si5351 configuration starts exactly one inventory scan");
assert.equal(requests[0].options.data.bus, 1);
requests.length = 0;
context.setTransmitBackendSelection("si5351", true);
assert.equal(requests.length, 1, "operator backend selection still refreshes inventory");
requests.length = 0;
for (backend of ["gpio", "rp1-gpclk"]) context.refreshSi5351Addresses(1);
assert.equal(requests.length, 0, "inactive Si5351 never scans during configuration population");
assert.equal(field.value, "0x61", "inactive saved address is preserved");
backend = "si5351";
context.refreshSi5351Addresses(1);
assert.equal(requests.length, 1);
backend = "gpio";
requests[0].done({ "I2C Bus": 1, Addresses: ["0x60"], "Discovery Error": "" });
assert.equal(populations.length, 0, "reply after switching to GPIO cannot overwrite its draft");
backend = "si5351";
context.refreshSi5351Addresses(1);
bus = 2;
context.refreshSi5351Addresses(2);
requests[1].fail();
assert.equal(populations.length, 0, "older failure cannot replace newer bus state");
requests[2].done({ "I2C Bus": 2, Addresses: [], "Discovery Error": "Si5351 address discovery timed out" });
assert.equal(populations.length, 1);
assert.match(populations[0][3], /timed out/);
context.refreshSi5351Addresses(2);
requests.at(-1).done({"I2C Bus":1, Addresses:["0x61"], "Discovery Error":""});
assert.match(populations.at(-1)[3], /mismatched/);
assert.deepEqual(Array.from(populations.at(-1)[2]), []);
assert.equal(populations[0][1], "0x61", "timeout preserves the saved address");
console.log("Si5351 single-load scan, inactive-backend, late-reply and timeout UI tests passed");
const warnings=[];
const optionalContext={logConfigWarningOnce:message=>warnings.push(message),parseBool:value=>value===true||value==="true"||value===1||value==="1"};
vm.createContext(optionalContext);
for(const name of ["configTypeMatches","validateConfigSchema","getConfigValue","getConfigBoolValue","hasConfigValue"]) {
    const start=siteSource.indexOf(`\nfunction ${name}(`)+1,end=siteSource.indexOf("\nfunction ",start+1);
    vm.runInContext(siteSource.slice(start,end),optionalContext);
}
vm.runInContext(siteSource.slice(siteSource.indexOf("const configSchema ="),siteSource.indexOf("function logConfigWarningOnce")),optionalContext);
vm.runInContext("validateConfigSchema({Platform:{}},configSchema)",optionalContext);
assert(!warnings.some(message=>message.includes("Si5351 Detected")),"an unqueried inventory is expected unknown state");
const fieldStart=siteSource.indexOf("si5351Detected:"),fieldEnd=siteSource.indexOf("si5351DetectionError:",fieldStart);
for(const [platform,expected] of [[{},null],[{"Si5351 Detected":false},false],[{"Si5351 Detected":true},true]]) {
    optionalContext.platform=platform;
    assert.equal(vm.runInContext(`({${siteSource.slice(fieldStart,fieldEnd)}}).si5351Detected`,optionalContext),expected);
}
assert(!warnings.some(message=>message.includes("Si5351 Detected")));
console.log("Si5351 absent inventory stays unknown without console warnings; explicit detection is retained");

// Native responses must identify the exact transport and selected endpoint.
context.window.WSPRRYPI_PLATFORM.si5351Transport = "mcp2221a-hid";
context.formatSi5351Address = value => "0x" + Number(value).toString(16).toUpperCase();
context.selectedAdapterIdentity = () => "usb:04d8:00dd:serial:61";
bus = 1; backend = "si5351"; field.value = "0x60";
context.refreshSi5351Addresses(1);
const nativeRequest = requests.at(-1);
nativeRequest.done({"I2C Bus":1,Addresses:["0x60"],"Discovery Error":"",Transport:"mcp2221a-hid","Adapter Identity":"usb:04d8:00dd:serial:62"});
assert.match(populations.at(-1)[3], /mismatched/);
assert(!populations.at(-1)[2].length);
context.refreshSi5351Addresses(1);
requests.at(-1).done({"I2C Bus":1,Addresses:["0x60"],"Discovery Error":"",Transport:"mcp2221a-hid","Adapter Identity":"usb:04d8:00dd:serial:61"});
assert.equal(populations.at(-1)[3], "");
console.log("Native selected-address replies reject mismatched identities before accepting inventory");
