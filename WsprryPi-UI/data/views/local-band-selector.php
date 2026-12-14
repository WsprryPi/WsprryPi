<fieldset class="config-panel" id="local-band-selector">
    <legend tabindex="-1">Band selection</legend>
    <p class="config-panel__summary">Choose how this Pi selects a filter before transmitting. Disable transmissions to edit these settings.</p>
    <aside id="selector-save-notice" class="alert alert-info col-lg-6" aria-label="How band selection is saved" hidden>
        <p>The selection route, filter assignments, and timing work together, so this section saves them as a group. Once local output is idle, choose <strong>Save band selection</strong> to apply your changes. Transmissions stay disabled until you enable them.</p>
        <button type="button" id="selector-dismiss-notice" class="btn btn-link text-body-emphasis ps-0">Got it</button>
    </aside>
    <div class="row g-3">
        <div class="col-md-6"><label for="selector-route" class="form-label">Selection route</label>
            <select id="selector-route" class="form-select" disabled>
                <option value="native">Native Band GPIO</option><option value="manual">Manual selection</option><option value="i2c">I²C expander</option>
            </select>
        </div>
    </div>
    <p id="selector-edit-lock" role="status" hidden></p>
    <p id="selector-inhibited" class="alert alert-warning mt-3 mb-0" role="status" hidden></p>
    <details class="mt-3" id="selector-active" hidden><summary>Compare saved and active settings</summary>
        <dl id="selector-differences" class="mt-2 text-break"></dl>
    </details>
    <details class="mt-3" id="selector-details"><summary>Expander and circuit settings</summary>
        <div class="row g-3 mt-1">
            <?php foreach ([
                'board' => ['Board form', ['logic'=>'Logic outputs','relay'=>'Eight-channel relay board']],
                'chip' => ['Chip', ['pcf8574'=>'PCF8574','pcf8574a'=>'PCF8574A']],
                'between_jobs' => ['Between jobs', ['idle'=>'Return to idle','hold'=>'Hold last selection']],
            ] as $key => [$label,$choices]): ?>
                <div class="col-md-4"><label class="form-label" for="selector-<?= $key ?>"><?= $label ?></label>
                    <select class="form-select" id="selector-<?= $key ?>"><?php foreach ($choices as $value=>$text): ?><option value="<?= $value ?>"><?= $text ?></option><?php endforeach ?></select>
                </div>
            <?php endforeach ?>
            <div class="col-md-6"><label for="selector-adapter" class="form-label">Adapter bus number or durable USB identity</label><input id="selector-adapter" class="form-control" list="selector-adapters" autocomplete="off"><datalist id="selector-adapters"></datalist></div>
            <?php foreach ([
                'address'=>['Seven-bit address (decimal)',127],
                'speed'=>['Declared bus speed (Hz)',100000],
                'inversion_mask'=>['Inversion mask (0–255)',255],
                'idle'=>['Idle pattern (0–255)',255],
                'intermediate'=>['Intermediate pattern (blank disables)',255],
                'release_ms'=>['PTT release (ms)',1000],
                'dwell_ms'=>['Intermediate dwell (ms)',1000],
                'settle_ms'=>['Filter settling (ms)',1000],
                'lead_ms'=>['Amplifier lead before RF (ms)',1000],
                'tail_ms'=>['Amplifier tail after RF (ms)',1000],
            ] as $key=>[$label,$max]): ?>
                <div class="col-md-4"><label for="selector-<?= $key ?>" class="form-label"><?= $label ?></label><input type="number" class="form-control" id="selector-<?= $key ?>" min="0" max="<?= $max ?>" step="1"><?php if ($key === "inversion_mask"): ?>
<div class="mt-2 d-flex gap-2"><button type="button" class="btn btn-sm btn-outline-secondary" data-mask="0">All normal</button><button type="button" class="btn btn-sm btn-outline-secondary" data-mask="255">All inverted</button></div>
                    <?php endif ?></div>
            <?php endforeach ?>
        </div>
        <p class="form-text" id="selector-budget" aria-live="polite"></p>
        <div class="row g-3 align-items-end" id="selector-amp">
            <div class="col-md-4"><label class="form-check"><input type="checkbox" id="selector-ptt-enabled" class="form-check-input"> Enable Amp Control</label></div>
            <div class="col-md-4"><label class="form-label" for="selector-ptt-pin">Amp GPIO</label><input class="form-control" type="number" id="selector-ptt-pin" min="-1" max="27" step="1"></div>
            <div class="col-md-4"><label class="form-check"><input type="checkbox" id="selector-ptt-polarity" class="form-check-input"> Amp active high</label></div>
        </div>
        <p class="form-text">Confirm the idle pattern, inversion, and timing against the connected circuit. Keep the amplifier independently inhibited at power-up and during faults.</p>
        <label class="form-check"><input class="form-check-input" type="checkbox" id="selector-confirm-idle"> I confirmed the idle outputs for this circuit.</label>
        <label class="form-check"><input class="form-check-input" type="checkbox" id="selector-confirm-timing"> I confirmed release, settling, lead, and tail timing.</label>
    </details>
    <details class="mt-3" id="selector-assignments"><summary>Band assignments</summary>
        <div class="row g-3 mt-1">
            <div class="col-md-4"><label class="form-label" for="selector-mode">Assignment mode</label><select class="form-select" id="selector-mode"><option value="simple">Simple</option><option value="binary">Advanced / Binary</option></select></div>
            <div class="col-md-4"><label class="form-label" for="selector-band">Band</label><select class="form-select" id="selector-band"></select></div>
            <div class="col-md-4" id="selector-simple-row"><label class="form-label" for="selector-channel">Output</label><select class="form-select" id="selector-channel"><option value="">Unassigned</option><?php for ($i=0;$i<8;++$i): ?><option value="<?= $i ?>">P<?= $i ?> · channel <?= $i+1 ?></option><?php endfor ?></select></div>
            <div class="col-md-4" id="selector-binary-row" hidden><label class="form-label" for="selector-byte">Logical byte (blank is unassigned)</label><input id="selector-byte" class="form-control" type="number" min="0" max="255" step="1"></div>
        </div>
        <div id="selector-bits" class="d-flex flex-wrap gap-3 mt-3"><?php for ($i=7;$i>=0;--$i): ?><label class="form-check"><input class="form-check-input" type="checkbox" data-bit="<?= $i ?>"> P<?= $i ?><span data-relay-channel> / channel <?= $i+1 ?></span></label><?php endfor ?></div>
    </details>
    <p id="selector-status" class="form-text mt-3 text-break" role="status"></p>
    <button type="button" class="btn btn-primary" id="selector-save" disabled>Save band selection</button>
    <button type="button" class="btn btn-outline-secondary" id="selector-reload">Reload saved settings</button>
    <p id="selector-feedback" class="form-text mb-0" role="status"></p>
</fieldset>
