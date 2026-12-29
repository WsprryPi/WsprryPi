<?php // SPDX-License-Identifier: MIT ?>
<section id="setup-scheduling" class="mt-3" hidden role="tabpanel" tabindex="0" aria-labelledby="scheduling-tab" data-manual-save>
    <fieldset class="config-panel">
        <legend>Transmission Schedule</legend>
        <div id="schedule-fields"></div>
        <div id="schedule-status" hidden>
            <h3 class="cw-control-section__title mb-2">Station Status</h3>
            <dl id="schedule-summary" class="scheduling-summary text-break"></dl>
            <p id="schedule-hold" class="form-text"></p>
            <details>
                <summary>Station details</summary>
                <p id="schedule-identity" class="form-text text-break"></p>
                <dl id="schedule-observation" class="text-break mt-3"></dl>
            </details>
        </div>
        <p id="schedule-feedback" role="status" aria-live="polite" class="form-text mb-0">Select a Pi to view its schedule.</p>
        <div id="schedule-actions" class="d-flex flex-wrap gap-2">
            <button type="button" id="schedule-save" class="btn btn-primary" disabled>Save schedule</button>
            <button type="button" id="schedule-preview" class="btn btn-outline-secondary" disabled>Review changes</button>
            <button type="button" id="schedule-read" class="btn btn-outline-secondary">Refresh</button>
            <button type="button" id="schedule-discard" class="btn btn-outline-secondary" disabled>Discard changes</button>
            <button type="button" id="schedule-check" class="btn btn-outline-secondary" hidden>Check save status</button>
        </div>
        <p id="schedule-preview-result" class="form-text text-break mb-0" role="status"></p>
        <div id="schedule-recovery" hidden>
            <p class="form-text">The Pi hasn’t confirmed the save. Compare its current settings with your changes. Checking won’t send them again.</p>
            <button type="button" id="schedule-read-review" class="btn btn-outline-secondary">Compare settings</button>
            <pre id="schedule-review-values" class="form-text text-break scheduling-review"></pre>
            <button type="button" id="schedule-confirm-review" class="btn btn-outline-secondary" disabled>I reviewed these settings</button>
        </div>
    </fieldset>
</section>
