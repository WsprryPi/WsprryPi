<?php // SPDX-License-Identifier: MIT ?>
<section id="setup-scheduling" class="mt-3" hidden role="tabpanel" tabindex="0" aria-labelledby="scheduling-tab" data-manual-save>
    <fieldset class="config-panel">
        <legend>Solar Scheduling</legend>
        <div id="schedule-fields"></div>
        <p id="schedule-feedback" role="status" aria-live="polite" class="form-text mb-0">Select a Pi to view its schedule.</p>
        <div id="schedule-actions" class="d-flex flex-wrap gap-2">
            <button type="button" id="schedule-resume" class="btn btn-primary" hidden>Resume saving</button>
            <button type="button" id="schedule-cancel" class="btn btn-outline-secondary" disabled>Discard changes</button>
            <button type="button" id="schedule-forget" class="btn btn-outline-danger" hidden>Forget unsaved draft</button>
            <button type="button" id="schedule-retry" class="btn btn-outline-secondary" hidden>Retry read</button>
            <button type="button" id="schedule-check" class="btn btn-outline-secondary" hidden>Check save status</button>
        </div>
        <div id="schedule-recovery" hidden>
            <p class="form-text">The Pi hasn’t confirmed the save. Compare its current settings with your changes. Checking won’t send them again.</p>
            <button type="button" id="schedule-read-review" class="btn btn-outline-secondary">Compare settings</button>
            <pre id="schedule-review-values" class="form-text text-break scheduling-review"></pre>
            <button type="button" id="schedule-confirm-review" class="btn btn-outline-secondary" disabled>I reviewed these settings</button>
        </div>
    </fieldset>
</section>
