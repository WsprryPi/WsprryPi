const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const source = fs.readFileSync(path.join(__dirname, '../data/site.js'), 'utf8');
const extract = (name, next) => source.slice(source.indexOf(`function ${name}(`), source.indexOf(`function ${next}(`));
const nodes = Object.fromEntries(['panel', 'value', 'detail'].map(key => [`gpio_frequency_correction_${key}`, {textContent: '', hidden: false}]));
const context = vm.createContext({document: {getElementById: id => nodes[id]}});
vm.runInContext(extract('normalizeRuntimeStatus', 'parseOperationFrequencyWithOptionalUnits') + extract('renderGpioFrequencyCorrection', 'applyRuntimeStatus'), context);
const provenance = {
    available: true, processor_profile: 'RP1', selected_parent: 'PLL_SYS',
    nominal_rate_hz: 200000000, intrinsic_ppm: -46.245,
    selected_component_ppm: 10, conducted_residual_ppm: 1.25, correction_ppm: 11.25, final_ppm: -34.995,
    correction_mode: 'qualified_estimate_plus_residual',
    provider_source_signature: '<source>', provider_snapshot_time: '2026-08-30T20:00:00Z'
};
function render(state, candidate, committed, backend = 'rp1-gpclk') {
    context.renderGpioFrequencyCorrection(context.normalizeRuntimeStatus({
        tx_state: state, transmit_backend: backend,
        gpio_correction_candidate: candidate, gpio_correction_committed: committed
    }));
}
const correction = (ppm, active = false) => ({...provenance, correction_ppm: ppm, active});
function expectText(primary, estimate = '') {
    assert.equal(nodes.gpio_frequency_correction_value.textContent, primary);
    assert.equal(nodes.gpio_frequency_correction_detail.textContent, estimate);
    assert.equal(nodes.gpio_frequency_correction_detail.hidden, estimate === '');
}
const active = correction(-1.127, true);
render('idle', active, correction(10, true));
expectText('Correction ready: -1.127 ppm');
render('transmitting', correction(-1.1266), active);
expectText('Correction in use: -1.127 ppm');
render('transmitting', correction(-1.1264), active);
expectText('Correction in use: -1.127 ppm', 'Latest estimate: -1.126 ppm');
render('transmitting', correction(-0.0002), correction(0.0002, true));
expectText('Correction in use: 0.000 ppm');
for (const invalid of [undefined, correction(null), correction(NaN), correction("1"), correction(Infinity)]) {
    render('transmitting', invalid, active);
    expectText('Correction in use: -1.127 ppm');
    render('transmitting', active, invalid);
    expectText('Correction in use: unavailable');
    render('idle', invalid, active);
    expectText('Correction ready: unavailable');
}
render('transmitting', active, correction(-1.0));
expectText('Correction in use: unavailable');
render('transmitting', correction(0), active);
expectText('Correction in use: -1.127 ppm', 'Latest estimate: 0.000 ppm');
render('waiting', correction(0), active);
expectText('Correction ready: 0.000 ppm');
render('idle', active, undefined, 'si5351');
assert.equal(nodes.gpio_frequency_correction_panel.hidden, true);
render('idle', active);
assert.equal(nodes.gpio_frequency_correction_panel.hidden, false);
console.log('GPIO correction provenance UI tests passed');
