<details class="mb-3 border rounded p-3" id="insights-setup" data-verified-host inert>
    <summary class="fw-semibold">Wsprry Insights</summary>
    <p class="form-text mt-2">Each selected Pi forwards its own observations and receipts from its assigned Picos.</p>
    <form id="insights-form">
        <label for="insights-address" class="form-label">Collector HTTPS address</label>
        <input id="insights-address" type="url" class="form-control" placeholder="https://insights.example.org:8443" maxlength="320" autocomplete="off" aria-describedby="insights-address-help insights-address-error">
        <p id="insights-address-error" class="text-danger small mb-1" role="alert" hidden></p>
        <p class="form-text" id="insights-address-help">Enter the address of the Wsprry Insights host. Applying a change affects only the stations you select.</p>
        <fieldset class="my-3"><legend class="fs-6 fw-semibold">Participating stations</legend>
            <div id="insights-stations"></div>
            <p id="insights-empty" class="form-text">No eligible Pi stations are available.</p>
        </fieldset>
        <div class="d-flex flex-wrap gap-2">
            <button type="button" id="insights-read" class="btn btn-outline-primary" disabled>Read station status</button>
            <button type="button" id="insights-enable" class="btn btn-primary" disabled>Enable forwarding</button>
            <button type="button" id="insights-disable" class="btn btn-outline-secondary" disabled>Disable forwarding</button>
            <button type="button" id="insights-reassign" class="btn btn-outline-secondary" disabled>Change collector enrollment</button>
        </div>
        <div id="insights-confirmation" class="mt-3" hidden>
            <p id="insights-review" class="text-break"></p>
            <button id="insights-confirm" aria-describedby="insights-review" type="button" class="btn btn-primary">Confirm change</button>
            <button id="insights-cancel" type="button" class="btn btn-outline-secondary">Cancel</button>
        </div>
        <p id="insights-message" class="form-text mb-0" role="status" aria-live="polite"></p>
    </form>
</details>
