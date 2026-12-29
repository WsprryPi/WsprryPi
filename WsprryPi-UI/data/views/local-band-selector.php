<fieldset id="local-band-selector" data-manual-save>
    <legend class="visually-hidden">Filter Selection Method</legend>
    <p class="config-panel__summary">Choose how this Pi selects a filter before transmitting.</p>
    <div class="row g-3">
        <div class="col-md-6"><label for="selector-route" class="form-label">Filter Selection Method</label>
            <select id="selector-route" aria-describedby="selector-edit-lock" class="form-select" disabled>
                <option value="native">Native Band GPIO</option><option value="manual">Manual Selection</option><option value="i2c">I²C Expander</option>
            </select>
        </div>
    </div>
    <p id="selector-edit-lock" class="form-text mt-2 mb-0" role="status" hidden></p>
    <p id="selector-inhibited" class="alert alert-warning mt-3 mb-0" role="status" hidden></p>
    <details class="mt-3" id="selector-active" hidden><summary>Compare Saved and Active Settings</summary>
        <dl id="selector-differences" class="mt-2 text-break"></dl>
    </details>
    <div class="row g-3 align-items-end" id="selector-amp" data-manual-save hidden>
        <div class="col-md-4"><label class="form-check"><input type="checkbox" id="selector-ptt-enabled" class="form-check-input"> Enable Amp Control</label></div>
        <div class="col-md-4"><label class="form-label" for="selector-ptt-pin">Amp GPIO</label><input class="form-control" type="number" id="selector-ptt-pin" min="-1" max="27" step="1"></div>
        <div class="col-md-4"><label class="form-check"><input type="checkbox" id="selector-ptt-polarity" class="form-check-input"> Amp Active High</label></div>
        <div class="col-12 form-text">Apply amplifier changes in Band Selection.</div>
    </div>
    <details class="mt-3" id="selector-details" hidden><summary>Expander and Circuit Settings</summary>
        <div class="row g-3 mt-1">
            <?php foreach ([
                'board' => ['Board Form', ['logic'=>'Logic outputs','relay'=>'Eight-channel relay board']],
                'chip' => ['Chip', ['pcf8574'=>'PCF8574','pcf8574a'=>'PCF8574A']],
                'between_jobs' => ['Between Jobs', ['idle'=>'Return to idle','hold'=>'Hold last selection']],
            ] as $key => [$label,$choices]): ?>
                <div class="col-md-4"><label class="form-label" for="selector-<?= $key ?>"><?= $label ?></label>
                    <select class="form-select" id="selector-<?= $key ?>"><?php foreach ($choices as $value=>$text): ?><option value="<?= $value ?>"><?= $text ?></option><?php endforeach ?></select>
                </div>
            <?php endforeach ?>
            <?php foreach (['adapter'=>'I2C Adapter', 'address'=>'I2C Address'] as $key=>$label): ?>
                <div class="col-md-4"><label for="selector-<?= $key ?>" class="form-label"><?= $label ?></label>
                    <select id="selector-<?= $key ?>" class="form-select"></select>
                </div>
            <?php endforeach ?>
            <?php foreach ([
                'speed'=>['Declared Bus Speed (Hz)',100000],
                'inversion_mask'=>['Inversion Mask (0–255)',255],
                'idle'=>['Idle Pattern (0–255)',255],
                'intermediate'=>['Intermediate Pattern (Blank Disables)',255],
                'release_ms'=>['PTT Release (ms)',1000],
                'dwell_ms'=>['Intermediate Dwell (ms)',1000],
                'settle_ms'=>['Filter Settling (ms)',1000],
                'lead_ms'=>['Amplifier Lead Before RF (ms)',1000],
                'tail_ms'=>['Amplifier Tail After RF (ms)',1000],
            ] as $key=>[$label,$max]): ?>
                <div class="col-md-4"><label for="selector-<?= $key ?>" class="form-label"><?= $label ?></label><input type="number" class="form-control" id="selector-<?= $key ?>" min="0" max="<?= $max ?>" step="1"><?php if ($key === "inversion_mask"): ?>
<div class="mt-2 d-flex gap-2"><button type="button" class="btn btn-sm btn-outline-secondary" data-mask="0">All normal</button><button type="button" class="btn btn-sm btn-outline-secondary" data-mask="255">All inverted</button></div>
                    <?php endif ?></div>
            <?php endforeach ?>
        </div>
        <p class="form-text" id="selector-budget" aria-live="polite"></p>
        <p class="form-text mw-100 mb-0">Confirm the idle pattern, inversion, and timing against the connected circuit. Keep the amplifier independently inhibited at power-up and during faults.</p>
    </details>
    <details class="mt-3" id="selector-assignments" hidden><summary>Band Assignments</summary>
        <div class="row g-3 mt-1">
            <div class="col-md-4"><label class="form-label" for="selector-mode">Assignment Mode</label><select class="form-select" id="selector-mode"><option value="simple">Simple</option><option value="binary">Advanced / Binary</option></select></div>
            <div class="col-md-4"><label class="form-label" for="selector-band">Band</label><select class="form-select" id="selector-band"></select></div>
            <div class="col-md-4" id="selector-simple-row"><label class="form-label" for="selector-channel">Output</label><select class="form-select" id="selector-channel"><option value="">Unassigned</option><?php for ($i=0;$i<8;++$i): ?><option value="<?= $i ?>">P<?= $i ?> · channel <?= $i+1 ?></option><?php endfor ?></select></div>
            <fieldset class="col-md-4" id="selector-binary-row" hidden>
                <legend class="form-label float-none fs-6 fw-bold">Logical Outputs</legend>
                <div class="d-flex" id="selector-bits">
                    <?php for ($i=7;$i>=0;--$i): ?>
                        <label class="d-flex flex-column align-items-center flex-fill">
                            <input class="form-check-input" type="checkbox" data-bit="<?= $i ?>">
                            P<?= $i ?><span class="small" data-relay-channel aria-label="Channel <?= $i+1 ?>">#<?= $i+1 ?></span>
                        </label>
                    <?php endfor ?>
                </div>
                <label class="form-check mt-2"><input class="form-check-input" type="checkbox" id="selector-unassigned"> Unassigned</label>
            </fieldset>
        </div>
    </details>
    <p id="selector-status" class="form-text mt-3 text-break" role="status"></p>
    <div class="d-flex flex-wrap gap-2">
        <button type="button" class="btn btn-primary" id="selector-save" hidden disabled>Confirm and Apply Settings</button>
        <button type="button" class="btn btn-outline-secondary" id="selector-retry" hidden>Retry</button>
        <button type="button" class="btn btn-outline-secondary" id="selector-reload" hidden>Reload Saved Settings</button>
    </div>
    <p id="selector-feedback" class="form-text mb-0" role="status"></p>
</fieldset>
