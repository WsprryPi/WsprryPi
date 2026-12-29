const overlay = document.getElementById("maintenanceOverlay");

function lockUI() {
    overlay.classList.remove("d-none");
}

function unlockUI() {
    overlay.classList.add("d-none");
}

document.addEventListener("DOMContentLoaded", () => {
    if (window.ControllerMode) window.ControllerMode.onTransmitter(initLocalMaintenance);
    else initLocalMaintenance();
});

function initLocalMaintenance() {
    bindTestToneControls();

    const repairButton = document.getElementById("repairConfigButton");
    const restoreButton = document.getElementById("restoreConfigButton");
    const globalToastContainer =
        document.getElementById("globalToastContainer");
    const resultPanel = document.getElementById("maintenanceResult");
    const resultTitle = document.getElementById("maintenanceResultTitle");
    const resultBody = document.getElementById("maintenanceResultBody");
    const networkSafetyBanner = document.getElementById("networkSafetyBanner");
    const networkSafetyRequested = document.getElementById("networkSafetyRequested");
    const networkSafetyConfigured = document.getElementById("networkSafetyConfigured");
    const networkSafetyActive = document.getElementById("networkSafetyActive");
    const networkSafetyEnforced = document.getElementById("networkSafetyEnforced");
    const networkSafetyDisabled = document.getElementById("networkSafetyDisabled");
    const networkSafetyDisableConfirmation = document.getElementById("networkSafetyDisableConfirmation");
    const networkSafetyDisablePhrase = document.getElementById("networkSafetyDisablePhrase");
    const networkSafetyPhraseStatus = document.getElementById("networkSafetyPhraseStatus");
    const networkSafetyResult = document.getElementById("networkSafetyResult");
    const applyNetworkSafetyButton = document.getElementById("applyNetworkSafetyButton");
    const cancelNetworkSafetyButton = document.getElementById("cancelNetworkSafetyButton");
    const NETWORK_SAFETY_DISABLE_PHRASE = "DISABLE LOCAL-LAN SAFETY";
    let networkSafetyInFlight = false;

    function selectedNetworkSafetyMode() {
        return document.querySelector('input[name="networkSafetyMode"]:checked')?.value || "";
    }

    function networkSafetyModeLabel(mode) {
        if (mode === "enforced") return "Enforced";
        if (mode === "insecure-disabled") return "Insecure disabled";
        return "Unknown";
    }

    function setNetworkSafetyResult(state, message) {
        networkSafetyResult.dataset.state = state;
        networkSafetyResult.textContent = message;
        networkSafetyResult.classList.remove("d-none");
    }

    function updateNetworkSafetyDraft() {
        const requestedMode = selectedNetworkSafetyMode();
        const disabling = requestedMode === "insecure-disabled";
        const phraseMatches = networkSafetyDisablePhrase.value === NETWORK_SAFETY_DISABLE_PHRASE;
        networkSafetyRequested.textContent = requestedMode
            ? networkSafetyModeLabel(requestedMode)
            : "No change selected";
        networkSafetyDisableConfirmation.classList.toggle("d-none", !disabling);
        cancelNetworkSafetyButton.classList.toggle("d-none", !requestedMode);
        applyNetworkSafetyButton.disabled = networkSafetyInFlight || !requestedMode ||
            (disabling && !phraseMatches);
        networkSafetyEnforced.disabled = networkSafetyInFlight;
        networkSafetyDisabled.disabled = networkSafetyInFlight;
        networkSafetyDisablePhrase.disabled = networkSafetyInFlight;
        cancelNetworkSafetyButton.disabled = networkSafetyInFlight;
        networkSafetyDisablePhrase.setAttribute(
            "aria-invalid",
            disabling && networkSafetyDisablePhrase.value !== "" && !phraseMatches ? "true" : "false"
        );
        networkSafetyPhraseStatus.textContent = networkSafetyInFlight
            ? "Applying the requested state. Controls are locked until validation finishes."
            : phraseMatches
                ? "Confirmation phrase matches. Ready to apply."
                : "Enter the exact phrase to unlock Apply.";
        applyNetworkSafetyButton.classList.toggle("btn-danger", disabling);
        applyNetworkSafetyButton.classList.toggle("btn-primary", !disabling);
    }

    function renderNetworkSafetyState(data) {
        const configured = data.configured_known ? networkSafetyModeLabel(data.configured) : "Unknown";
        const active = data.active_known ? networkSafetyModeLabel(data.active) : "Unknown";
        networkSafetyConfigured.textContent = configured;
        networkSafetyActive.textContent = active;
        networkSafetyBanner.textContent = typeof data.status === "string"
            ? data.status
            : "NETWORK SAFETY STATE UNKNOWN";
        networkSafetyBanner.dataset.state = data.active === "insecure-disabled" && data.active_known
            ? "off"
            : data.active === "enforced" && data.active_known
                ? "enforced"
                : "unknown";
    }

    async function fetchNetworkSafetyStatus(options = {}) {
        try {
            const response = await fetch(NETWORK_SAFETY_ENDPOINT.proxyUrl, {
                method: "GET",
                cache: "no-store"
            });
            const data = await response.json();
            if (!response.ok) throw new Error(data.message || "The status request failed.");
            renderNetworkSafetyState(data);
        } catch {
            renderNetworkSafetyState({
                configured_known: false,
                active_known: false,
                status: "NETWORK SAFETY STATE UNKNOWN"
            });
            if (options.reportFailure !== false) {
                setNetworkSafetyResult(
                    "danger",
                    "Network safety status could not be read through Apache. Verify the browser is using the normal port-80 site, then reload this page."
                );
            }
        }
    }

    async function applyNetworkSafety() {
        const requestedMode = selectedNetworkSafetyMode();
        if (!requestedMode || networkSafetyInFlight) return;
        if (requestedMode === "insecure-disabled" &&
            networkSafetyDisablePhrase.value !== NETWORK_SAFETY_DISABLE_PHRASE) return;

        networkSafetyInFlight = true;
        updateNetworkSafetyDraft();
        applyNetworkSafetyButton.dataset.originalText = applyNetworkSafetyButton.textContent;
        applyNetworkSafetyButton.textContent = "Applying and validating…";
        networkSafetyResult.classList.add("d-none");

        try {
            const response = await fetch(NETWORK_SAFETY_ENDPOINT.proxyUrl, {
                method: "POST",
                cache: "no-store",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ mode: requestedMode })
            });
            let data = null;
            try {
                data = await response.json();
            } catch {
                data = null;
            }
            if (!response.ok || !data || data.applied !== true) {
                const detail = data && typeof data.message === "string"
                    ? data.message
                    : "The requested state was not applied.";
                throw new Error(detail);
            }

            renderNetworkSafetyState(data);
            setNetworkSafetyResult(
                "success",
                requestedMode === "enforced"
                    ? "Network safety is active. Privileged browser operation is restricted to the directly connected LAN."
                    : "NETWORK SAFETY OFF. The insecure override is active."
            );
            networkSafetyEnforced.checked = false;
            networkSafetyDisabled.checked = false;
            networkSafetyDisablePhrase.value = "";
        } catch (error) {
            const detail = error && typeof error.message === "string" && error.message.trim()
                ? error.message.trim()
                : "The request could not be completed.";
            setNetworkSafetyResult(
                "danger",
                `${detail} The requested, configured, and active states may differ. Your selection is preserved; verify the current state before trying again.`
            );
            await fetchNetworkSafetyStatus({ reportFailure: false });
        } finally {
            networkSafetyInFlight = false;
            applyNetworkSafetyButton.textContent = applyNetworkSafetyButton.dataset.originalText || "Apply requested state";
            delete applyNetworkSafetyButton.dataset.originalText;
            updateNetworkSafetyDraft();
        }
    }

    document.querySelectorAll('input[name="networkSafetyMode"]').forEach((control) => {
        control.addEventListener("change", updateNetworkSafetyDraft);
    });
    networkSafetyDisablePhrase.addEventListener("input", updateNetworkSafetyDraft);
    applyNetworkSafetyButton.addEventListener("click", applyNetworkSafety);
    cancelNetworkSafetyButton.addEventListener("click", () => {
        networkSafetyEnforced.checked = false;
        networkSafetyDisabled.checked = false;
        networkSafetyDisablePhrase.value = "";
        networkSafetyResult.classList.add("d-none");
        updateNetworkSafetyDraft();
    });
    updateNetworkSafetyDraft();
    fetchNetworkSafetyStatus();

    /**
     * Removes any existing toasts from the global container.
     *
     * @returns {void}
     */
    function clearToasts() {
        globalToastContainer.replaceChildren();
    }

    /**
     * Builds and shows a Bootstrap toast in the global container.
     *
     * The toast includes a centered OK button and auto-hides after
     * 10 seconds.
     *
     * @param {string} message Toast message text
     * @param {string} type Bootstrap semantic type
     * @returns {void}
     */
    function showToast(message, type) {
        clearToasts();

        const typeMap = {
            success: "border-success text-success",
            danger: "border-danger text-danger",
            warning: "border-warning text-warning",
            info: "border-info text-info"
        };

        const classes = typeMap[type] || typeMap.info;

        const toastElement = document.createElement("div");
        toastElement.className = `toast ${classes} border shadow-sm bg-body text-body`;
        toastElement.setAttribute("role", "alert");
        toastElement.setAttribute("aria-live", "assertive");
        toastElement.setAttribute("aria-atomic", "true");

        const toastBody = document.createElement("div");
        toastBody.className = "toast-body text-center";

        const messageBlock = document.createElement("div");
        messageBlock.className = "mb-3";
        messageBlock.textContent = message;

        const actionRow = document.createElement("div");
        actionRow.className = "d-flex justify-content-center";

        const okButton = document.createElement("button");
        okButton.type = "button";
        okButton.className = "btn btn-outline-secondary maintenance-toast-ok";
        okButton.textContent = "OK";

        actionRow.appendChild(okButton);
        toastBody.append(messageBlock, actionRow);
        toastElement.appendChild(toastBody);
        globalToastContainer.appendChild(toastElement);

        const toast = new bootstrap.Toast(toastElement, {
            autohide: true,
            delay: 10000
        });

        okButton.addEventListener("click", () => {
            toast.hide();
        });

        toastElement.addEventListener("hidden.bs.toast", () => {
            toastElement.remove();
            unlockUI();
        });

        lockUI();
        toast.show();
    }

    /**
     * Sets both maintenance buttons enabled or disabled.
     *
     * @param {boolean} disabled True to disable buttons
     * @returns {void}
     */
    function setButtonsDisabled(disabled) {
        repairButton.disabled = disabled;
        restoreButton.disabled = disabled;
    }

    function showResult(state, title, body) {
        resultPanel.dataset.state = state;
        resultTitle.textContent = title;
        resultBody.textContent = body;
        resultPanel.classList.remove("d-none");
    }

    /**
     * Sets a temporary working label on the active button.
     *
     * @param {HTMLButtonElement} button Button being acted on
     * @param {string} text Temporary text
     * @returns {void}
     */
    function setButtonWorkingState(button, text) {
        button.dataset.originalText = button.textContent;
        button.textContent = text;
    }

    /**
     * Restores the original label on the provided button.
     *
     * @param {HTMLButtonElement} button Button to restore
     * @returns {void}
     */
    function restoreButtonText(button) {
        if (button.dataset.originalText) {
            button.textContent = button.dataset.originalText;
            delete button.dataset.originalText;
        }
    }

    /**
     * Attempts to reload the current configuration from the backend.
     *
     * @returns {Promise<boolean>} True if reload succeeded
     */
    async function refreshConfig() {
        try {
            const response = await fetchWithEndpointFallback(SETTINGS_ENDPOINT, {
                method: "GET",
                cache: "no-store"
            });

            if (!response.ok) {
                return false;
            }

            await response.json();
            return true;
        } catch {
            return false;
        }
    }

    /**
     * Sends a repair or restore request to the backend.
     *
     * @param {string} verb Requested backend verb
     * @param {HTMLButtonElement} button Button that initiated the request
     * @returns {Promise<void>}
     */
    async function postRepairVerb(verb, button) {
        const isRepair = verb === "repair";

        const workingText = isRepair
            ? "Repairing Configuration..."
            : "Restoring to Stock...";
        const successTitle = isRepair
            ? "Configuration repaired"
            : "Configuration reset to stock defaults";
        const successText = isRepair
            ? "Review the Setup page now. Confirm the repaired settings, then save any adjustments you still need."
            : "Review station, transmit mode, and hardware settings now. The stock baseline is loaded, but you still need to save your intended operating values.";
        const warningText = isRepair
            ? "The repair completed, but the updated configuration could not be reloaded automatically. Reload the page and verify the repaired values before transmitting."
            : "The reset completed, but the stock configuration could not be reloaded automatically. Reload the page before making further changes.";
        const fallbackFailureText = isRepair
            ? "Configuration repair failed."
            : "Configuration reset failed.";

        showToast("Processing request...", "info");
        showResult(
            "warning",
            isRepair ? "Repair in progress" : "Reset in progress",
            isRepair
                ? "The UI is checking the configuration and writing repaired values where possible."
                : "The UI is replacing the current configuration with the stock baseline."
        );
        setButtonWorkingState(button, workingText);
        setButtonsDisabled(true);

        try {
            const response = await fetchWithEndpointFallback(REPAIR_ENDPOINT, {
                method: "POST",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify({ verb })
            });

            let data = null;

            try {
                data = await response.json();
            } catch {
                data = null;
            }

            if (!response.ok) {
                const message =
                    data && data.message
                        ? data.message
                        : fallbackFailureText;

                showToast(message, "danger");
                showResult(
                    "danger",
                    isRepair ? "Repair did not complete" : "Reset did not complete",
                    `${message} No further changes were applied. Review the current configuration before trying again.`
                );
                return;
            }

            const configReloaded = await refreshConfig();

            if (configReloaded) {
                showToast(successTitle, "success");
                showResult("success", successTitle, successText);
            } else {
                showToast(
                    `${successTitle}. The updated configuration could not be reloaded.`,
                    "warning"
                );
                showResult("warning", successTitle, warningText);
            }
        } catch {
            showToast(
                "Unable to contact the server for the configuration operation.",
                "danger"
            );
            showResult(
                "danger",
                isRepair ? "Repair could not reach the server" : "Reset could not reach the server",
                "The request did not complete. Leave the current configuration unchanged, verify controller connectivity, then try again."
            );
        } finally {
            restoreButtonText(button);
            setButtonsDisabled(false);
        }
    }

    repairButton.addEventListener("click", () => {
        postRepairVerb("repair", repairButton);
    });

    restoreButton.addEventListener("click", () => {
        if (typeof showConfirmationDialog === "function") {
            showConfirmationDialog({
                title: "Reset configuration",
                message:
                    "Restore configuration to stock defaults? This will replace the current configuration.",
                confirmLabel: "Reset to defaults",
                confirmClass: "btn-danger",
                onConfirm: () => {
                    postRepairVerb("restore", restoreButton);
                }
            });
        } else {
            postRepairVerb("restore", restoreButton);
        }
    });

    const createSupportBundleButton = document.getElementById("createSupportBundleButton");
    const confirmCreateSupportBundleButton = document.getElementById("confirmCreateSupportBundleButton");
    const cancelCreateSupportBundleButton = document.getElementById("cancelCreateSupportBundleButton");
    const downloadSupportBundleButton = document.getElementById("downloadSupportBundleButton");
    const finalizeSupportBundleButton = document.getElementById("finalizeSupportBundleButton");
    const deleteSupportBundleButton = document.getElementById("deleteSupportBundleButton");
    const supportBundleProbeI2c = document.getElementById("supportBundleProbeI2c");
    const supportBundleStatus = document.getElementById("supportBundleStatus");
    const supportBundleAlert = document.getElementById("supportBundleAlert");
    const supportBundleSetup = document.getElementById("supportBundleSetup");
    const supportBundleReview = document.getElementById("supportBundleReview");
    const supportBundleCaseId = document.getElementById("supportBundleCaseId");
    const supportBundleReviewConsent = document.getElementById("supportBundleReviewConsent");
    const supportBundleReviewed = document.getElementById("supportBundleReviewed");
    const supportBundleExistingIssueFields = document.getElementById("supportBundleExistingIssueFields");
    const supportBundleDescriptionFields = document.getElementById("supportBundleDescriptionFields");
    const supportBundleIssueNumber = document.getElementById("supportBundleIssueNumber");
    const supportBundleProblemDescription = document.getElementById("supportBundleProblemDescription");
    const supportBundleContact = document.getElementById("supportBundleContact");
    const supportBundleIssueNumberError = document.getElementById("supportBundleIssueNumberError");
    const supportBundleProblemDescriptionError = document.getElementById("supportBundleProblemDescriptionError");
    const supportBundleContactError = document.getElementById("supportBundleContactError");
    const supportIntakePanel = document.getElementById("supportIntakePanel");
    const supportIntakeMessage = document.getElementById("supportIntakeMessage");
    const supportIntakeSignedMessage = document.getElementById("supportIntakeSignedMessage");
    const checkSupportIntakeButton = document.getElementById("checkSupportIntakeButton");
    const supportIntakeUpgradeLink = document.getElementById("supportIntakeUpgradeLink");
    const supportEncryptionPanel = document.getElementById("supportEncryptionPanel");
    const supportEncryptionMessage = document.getElementById("supportEncryptionMessage");
    const supportEncryptionConsent = document.getElementById("supportEncryptionConsent");
    const encryptSupportBundleButton = document.getElementById("encryptSupportBundleButton");
    const downloadEncryptedSupportBundleButton = document.getElementById("downloadEncryptedSupportBundleButton");
    const downloadSupportReceiptButton = document.getElementById("downloadSupportReceiptButton");
    const supportGithubContinuationPanel = document.getElementById("supportGithubContinuationPanel");
    const supportGithubContinuationMessage = document.getElementById("supportGithubContinuationMessage");
    const supportGithubExistingIssueActions = document.getElementById("supportGithubExistingIssueActions");
    const supportGithubNewIssueActions = document.getElementById("supportGithubNewIssueActions");
    const supportGithubComment = document.getElementById("supportGithubComment");
    const supportGithubCopyStatus = document.getElementById("supportGithubCopyStatus");
    const copySupportGithubCommentButton = document.getElementById("copySupportGithubCommentButton");
    const openSupportGithubIssueButton = document.getElementById("openSupportGithubIssueButton");
    const createSupportGithubIssueButton = document.getElementById("createSupportGithubIssueButton");
    const SUPPORT_BUNDLE_POLL_INTERVAL_MS = 2000;
    const SUPPORT_BUNDLE_FILENAME_FALLBACK = "wsprrypi-support-bundle.tar.gz";
    let supportBundleJobId = "";
    let currentCaseId = "";
    let supportBundlePollTimer = null;
    let supportBundleCreateInFlight = false;
    let supportBundleDownloadInFlight = false;
    let supportBundleDeleteInFlight = false;
    let supportBundleFinalizeInFlight = false;
    let supportBundlePageUnloading = false;
    let supportBundleFinalized = false;
    let supportIntakeInFlight = false;
    let supportEncryptionInFlight = false;
    let supportIntakeActive = false;
    let supportEncrypted = false;
    let supportContextKind = "";
    let supportExistingIssueNumber = "";

    function supportBundleEndpoint(suffix = "") {
        return createEndpointDefinition(
            "support bundles",
            `${SUPPORT_BUNDLES_ENDPOINT.proxyUrl}${suffix}`,
            `${SUPPORT_BUNDLES_ENDPOINT.directUrl}${suffix}`
        );
    }

    function stopSupportBundlePolling() {
        if (supportBundlePollTimer !== null) {
            window.clearTimeout(supportBundlePollTimer);
            supportBundlePollTimer = null;
        }
    }

    function setSupportBundleStatus(state, message) {
        supportBundleStatus.dataset.state = state;
        supportBundleStatus.textContent = message;
        supportBundleStatus.classList.remove("visually-hidden");
    }

    function clearSupportBundleAlert() {
        supportBundleAlert.textContent = "";
        supportBundleAlert.classList.add("d-none");
    }

    function showSupportBundleAlert(message) {
        supportBundleAlert.textContent = message;
        supportBundleAlert.classList.remove("d-none");
    }

    function selectedSupportContextKind() {
        return document.querySelector('input[name="supportBundleContextKind"]:checked')?.value ||
            "existing_github_issue";
    }

    function updateSupportContextFields() {
        const existing = selectedSupportContextKind() === "existing_github_issue";
        supportBundleExistingIssueFields.classList.toggle("d-none", !existing);
        supportBundleDescriptionFields.classList.toggle("d-none", existing);
        supportBundleIssueNumber.disabled = !existing;
        supportBundleProblemDescription.disabled = existing;
        supportBundleContact.disabled = existing;
    }

    function clearSupportContextErrors() {
        supportBundleIssueNumberError.textContent = "";
        supportBundleProblemDescriptionError.textContent = "";
        supportBundleContactError.textContent = "";
    }

    function normalizedOneLine(value) {
        return value.replace(/\s+/gu, " ").trim();
    }

    function supportContextPayload() {
        clearSupportContextErrors();
        const kind = selectedSupportContextKind();
        if (kind === "existing_github_issue") {
            const issueNumber = supportBundleIssueNumber.value.trim();
            if (!/^[1-9][0-9]{0,9}$/.test(issueNumber)) {
                supportBundleIssueNumberError.textContent = "Enter a valid WsprryPi issue number.";
                supportBundleIssueNumber.focus();
                return null;
            }
            return {
                kind,
                issue_url: `https://github.com/WsprryPi/WsprryPi/issues/${issueNumber}`
            };
        }
        const problemDescription = normalizedOneLine(supportBundleProblemDescription.value);
        const contact = normalizedOneLine(supportBundleContact.value);
        if (!problemDescription) {
            supportBundleProblemDescriptionError.textContent = "Describe the problem before collecting diagnostics.";
            supportBundleProblemDescription.focus();
            return null;
        }
        if (!contact) {
            supportBundleContactError.textContent = "Provide contact information for maintainer follow-up.";
            supportBundleContact.focus();
            return null;
        }
        return { kind, problem_description: problemDescription, contact };
    }

    const directPanel = document.getElementById("supportDirectPanel");
    const directConsent = document.getElementById("supportDirectConsent");
    const directButton = document.getElementById("sendSupportPair");
    const directStatus = document.getElementById("supportDirectStatus");
    let directPolicy = null;
    let directSending = false;
    let directFinished = false;

    // A job owns one immutable readable archive. Restored form values are never grants.
    const grants = new Map();
    const consentControls = [supportBundleReviewed, supportEncryptionConsent, directConsent];
    const pin = document.getElementById("supportInvitationPin");
    const invitation = document.getElementById("supportInvitation");

    const oneClick = document.getElementById("supportOneClick");
    const oneClickPin = document.getElementById("supportOneClickPin");
    const oneClickInvitation = document.getElementById("supportOneClickInvitation");
    const bundlePanel = document.getElementById("supportBundlePanel");
    let optedIn = false;
    let submission = null;

    function updateOneClick() {
        oneClick.checked = optedIn;
        const needsPin = optedIn && selectedSupportContextKind() !== "existing_github_issue";
        oneClickInvitation.classList.toggle("d-none", !needsPin);
        oneClickPin.disabled = !needsPin;
        if (!needsPin) oneClickPin.value = "";
        confirmCreateSupportBundleButton.textContent = optedIn ? "Create and send" : "Create readable candidate";
    }

    function clearOneClick() {
        optedIn = false;
        if (submission) submission.pin = "";
        submission = null;
        bundlePanel.classList.remove("submitting-without-review");
        updateOneClick();
    }

    function currentSubmission(request) {
        return request && submission === request && request.job === supportBundleJobId &&
            !supportBundlePageUnloading && !supportBundleDeleteInFlight;
    }

    async function submitWithoutReview(request) {
        try {
            await finalizeSupportBundle(request);
            if (!currentSubmission(request) || !supportBundleFinalized || !supportIntakeActive) return;
            setSupportBundleStatus("encrypting", "Encrypting the support bundle on this Pi…");
            await encryptSupportBundle(request);
            if (!currentSubmission(request) || !supportEncrypted) return;
            await sendSupportPair(request);
        } finally {
            if (submission === request) {
                clearOneClick();
                setSupportBundleActions();
                const reason = !supportBundleFinalized ? "Approval could not be confirmed."
                    : !supportIntakeActive ? "Check private upload availability below."
                    : "Encryption could not be confirmed.";
                setSupportBundleStatus("stopped", "Automatic submission stopped. No files were sent. " + reason);
                supportBundleStatus.scrollIntoView({ block: "center", behavior: "instant" });
            }
        }
    }

    function revoke(control) {
        if (control === directConsent) pin.value = "";
        grants.delete(control);
        control.checked = false;
    }

    function approved(control) {
        return !!supportBundleJobId && !supportBundlePageUnloading && !supportBundleDeleteInFlight &&
            grants.get(control) === supportBundleJobId && control.checked;
    }

    function directReady() {
        return directPolicy && supportEncrypted &&
            !directSending && !directFinished && !supportIntakeInFlight && !supportBundleDeleteInFlight;
    }

    function updateConsentAvailability() {
        supportBundleReviewed.disabled = downloadSupportBundleButton.dataset.available !== "true" || supportBundleFinalized || supportBundleFinalizeInFlight;
        supportEncryptionConsent.disabled = !supportBundleFinalized || !supportIntakeActive || supportEncrypted ||
            supportEncryptionInFlight || supportIntakeInFlight;
        directConsent.disabled = !directReady();
    }

    function showTransferProgress(message) {
        // Keep the live region available while the disabled button is busy.
        if (directStatus.textContent === message) return;
        directStatus.textContent = message;
        directButton.querySelector(".send-label").textContent = message;
    }

    function updateDirectActions() {
        directPanel.classList.toggle("d-none", !directPolicy || !supportEncrypted);
        directButton.setAttribute("aria-busy", String(directSending));
        directButton.querySelector(".spinner-border").classList.toggle("d-none", !directSending);
        directStatus.classList.toggle("visually-hidden", directSending);
        if (!directSending) directButton.querySelector(".send-label").textContent = "Send both files";
        const ask = !supportExistingIssueNumber && directReady() && approved(directConsent);
        pin.disabled = !ask;
        if (!ask) pin.value = "";
        invitation.classList.toggle("d-none", !ask);
        directButton.disabled = directConsent.disabled || !approved(directConsent) ||
            (!supportExistingIssueNumber && !/^[0-9]{6}$/.test(pin.value));
        directButton.parentElement.classList.toggle("d-none", directFinished);
        directConsent.parentElement.classList.toggle("d-none", directFinished);
    }

    function requireCurrentIntake() {
        if (directPolicy && Date.parse(directPolicy.expiresAt) > Date.now()) return true;
        showSupportIntakeResult({ status: "expired" });
        setSupportBundleActions();
        checkSupportIntakeButton.focus();
        return false;
    }

    async function sendSupportPair(request) {
        if (!directReady() || !(currentSubmission(request) || approved(directConsent)) || !requireCurrentIntake()) return;
        const payload = { consent: true, generation: directPolicy.generation };
        if (!supportExistingIssueNumber) {
            const code = currentSubmission(request) ? request.pin : (pin.disabled ? "" : pin.value);
            if (!/^[0-9]{6}$/.test(code)) return;
            payload.invitation_pin = code;
            pin.value = "";
        }
        const job = supportBundleJobId;
        const url = supportBundleEndpoint("/" + encodeURIComponent(job)).proxyUrl;
        const current = () => !supportBundlePageUnloading && job === supportBundleJobId;
        const options = { mode: "same-origin", redirect: "error", cache: "no-store" };
        directSending = true;
        const automatic = currentSubmission(request);
        if (automatic) {
            clearOneClick();
            bundlePanel.classList.add("one-click-sent");
            document.getElementById("supportEncryptionTitle").textContent = "Optional Downloads";
        }
        supportIntakeMessage.textContent = supportExistingIssueNumber ? "Private support for issue #" + supportExistingIssueNumber : "Private support by invitation";
        supportBundleStatus.textContent = "Candidate approved.";
        setSupportBundleActions();
        supportEncryptionMessage.textContent = "The encrypted bundle and receipt are ready.";
        showTransferProgress("Checking files and upload permission…");
        if (automatic) directButton.scrollIntoView({ block: "center", behavior: "instant" });
        const controller = new AbortController();
        const timeout = setTimeout(() => controller.abort(), 210000);
        options.signal = controller.signal;
        try {
            // A lost POST response must never cause a second reservation.
            const response = await fetch(url + "/submit", {
                ...options, method: "POST", headers: { "Content-Type": "application/json" },
                body: JSON.stringify(payload)
            });
            if (response.status !== 202) throw new Error();
            while (current() && !controller.signal.aborted) {
                const poll = await fetch(url, options);
                if (!poll.ok) throw new Error();
                const result = await poll.json();
                if (!current()) throw new Error();
                if (result.id !== job || result.case_id !== currentCaseId) throw new Error();
                if (result.transfer === "delivered") {
                    directStatus.textContent = "Dropbox received both files. Both hashes matched. Maintainer review is pending.";
                    showSupportGithubContinuation();
                    return;
                }
                if (result.transfer === "unavailable") {
                    directStatus.textContent = supportExistingIssueNumber
                        ? "Issue upload unavailable. Keep your case ID. Contact the maintainer for a private PIN if needed. Start a new bundle to use it."
                        : "Invitation unavailable. Keep your case ID. Contact the maintainer privately. Never post your PIN on GitHub.";
                    return;
                }
                if (result.transfer !== "sending") throw new Error();
                showTransferProgress("Sending… Closing this page won’t cancel the upload.");
                await new Promise(resolve => setTimeout(resolve, 1000));
            }
            throw new Error();
        } catch {
            if (job === supportBundleJobId) directStatus.textContent =
                "Transfer unconfirmed. Keep your case ID. Ask the maintainer to check your case before retrying.";
        } finally {
            clearTimeout(timeout);
            if (job === supportBundleJobId) {
                directFinished = true;
                directSending = false;
                revoke(directConsent);
                document.getElementById("supportDirectTitle").textContent = "Transfer status";
                setSupportBundleActions();
            }
        }
    }

    function setSupportBundleActions() {
        for (const control of consentControls) {
            if (!control.checked || grants.get(control) !== supportBundleJobId) revoke(control);
        }
        updateConsentAvailability();
        updateDirectActions();
        const hasReadyDownload = supportBundleJobId !== "" &&
            downloadSupportBundleButton.dataset.available === "true";
        confirmCreateSupportBundleButton.disabled = supportBundleCreateInFlight;
        cancelCreateSupportBundleButton.disabled = supportBundleCreateInFlight;
        createSupportBundleButton.disabled = directSending || supportBundleCreateInFlight ||
            supportBundleDownloadInFlight || supportBundleDeleteInFlight ||
            supportBundleFinalizeInFlight ||
            (supportBundleJobId !== "" && supportBundlePollTimer !== null);
        downloadSupportBundleButton.disabled = !hasReadyDownload || supportBundleDownloadInFlight || supportBundleDeleteInFlight;
        deleteSupportBundleButton.disabled = supportBundleJobId === "" || supportBundleDeleteInFlight || directSending;
        finalizeSupportBundleButton.disabled = supportBundleReviewed.disabled || !approved(supportBundleReviewed);
        checkSupportIntakeButton.disabled = !supportBundleFinalized || supportBundleDeleteInFlight || supportIntakeInFlight || supportEncryptionInFlight || directSending || directFinished;
        encryptSupportBundleButton.disabled = !approved(supportEncryptionConsent) || supportEncryptionConsent.disabled;
    }

    function clearSupportIntakeState() {
        directPolicy = null;
        directFinished = false;
        revoke(directConsent);
        directStatus.textContent = "";
        document.getElementById("supportDirectTitle").textContent = "Send Both Files for Review";
        directPanel.classList.add("d-none");
        supportIntakeInFlight = false;
        supportIntakePanel.classList.add("d-none");
        supportIntakeMessage.textContent = "Check whether this version can use the current private support channel.";
        supportIntakeSignedMessage.textContent = "";
        supportIntakeSignedMessage.classList.add("d-none");
        supportIntakeUpgradeLink.removeAttribute("href");
        supportIntakeUpgradeLink.classList.add("d-none");
        checkSupportIntakeButton.textContent = "Check again";
        supportEncryptionPanel.classList.add("d-none");
        revoke(supportEncryptionConsent);
        encryptSupportBundleButton.classList.remove("d-none");
        supportEncryptionMessage.textContent = "Encryption runs locally on this Pi. The readable archive remains available and no file is uploaded.";
        downloadEncryptedSupportBundleButton.classList.add("d-none");
        downloadSupportReceiptButton.classList.add("d-none");
        supportIntakeActive = false;
        supportGithubContinuationPanel.classList.add("d-none");
        supportGithubExistingIssueActions.classList.add("d-none");
        supportGithubNewIssueActions.classList.add("d-none");
        supportGithubContinuationMessage.textContent = "";
        supportGithubComment.value = "";
        supportGithubCopyStatus.textContent = "";
        openSupportGithubIssueButton.removeAttribute("href");
        createSupportGithubIssueButton.removeAttribute("href");
    }

    function githubPublicComment(caseId) {
        return `A support bundle was generated and uploaded through the private support channel.\n\nCase ID: ${caseId}\n\nNo diagnostic bundle or transfer link is attached to this public comment.`;
    }

    function showSupportGithubContinuation() {
        const caseId = currentCaseId;
        supportGithubContinuationPanel.classList.remove("d-none");
        supportGithubCopyStatus.textContent = "";
        if (supportContextKind === "existing_github_issue" &&
            /^[1-9][0-9]{0,9}$/.test(supportExistingIssueNumber)) {
            supportGithubContinuationMessage.textContent = "GitHub cannot be updated automatically. Sign in, then post the prepared case note yourself.";
            supportGithubComment.value = githubPublicComment(caseId);
            openSupportGithubIssueButton.href = `https://github.com/WsprryPi/WsprryPi/issues/${supportExistingIssueNumber}`;
            supportGithubExistingIssueActions.classList.remove("d-none");
            supportGithubNewIssueActions.classList.add("d-none");
            return;
        }
        if (supportContextKind === "new_github_issue") {
            const title = `Support request — case ${caseId}`;
            const body = `${githubPublicComment(caseId)}\n\nDescribe the problem here without including private diagnostic or contact information.`;
            const query = new URLSearchParams({ title, body });
            createSupportGithubIssueButton.href = `https://github.com/WsprryPi/WsprryPi/issues/new?${query.toString()}`;
            supportGithubContinuationMessage.textContent = "GitHub sign-in is required. The application will open a prefilled issue for you to review and submit.";
            supportGithubExistingIssueActions.classList.add("d-none");
            supportGithubNewIssueActions.classList.remove("d-none");
            return;
        }
        supportGithubContinuationMessage.textContent =
            "No public GitHub issue is required. Keep your case ID. For a follow-up, share it privately so the maintainer can link it to your issue.";
        supportGithubExistingIssueActions.classList.add("d-none");
        supportGithubNewIssueActions.classList.add("d-none");
    }

    async function copySupportGithubComment() {
        const text = supportGithubComment.value;
        if (!text || supportGithubContinuationPanel.classList.contains("d-none")) return;
        let copied = false;
        try {
            if (navigator.clipboard?.writeText) {
                await navigator.clipboard.writeText(text);
                copied = true;
            }
        } catch {
            // Local HTTP and restricted browsers may only allow selection-based copying.
        }
        if (text !== supportGithubComment.value) return;
        if (!copied) {
            supportGithubComment.focus({ preventScroll: true });
            supportGithubComment.select();
            supportGithubComment.setSelectionRange(0, text.length);
            try {
                copied = document.activeElement === supportGithubComment && document.execCommand("copy");
            } catch {
                // Keep the selection for manual copying.
            }
        }
        supportGithubCopyStatus.textContent = copied
            ? "Public comment copied. Open the issue and post it yourself."
            : "The comment is selected so you can copy it manually. Use Copy, Ctrl+C, or ⌘C.";
    }

    function hasExactKeys(value, required, optional = []) {
        if (!value || typeof value !== "object" || Array.isArray(value)) return false;
        const keys = Object.keys(value);
        const allowed = new Set([...required, ...optional]);
        return required.every((key) => Object.hasOwn(value, key)) &&
            keys.every((key) => allowed.has(key));
    }

    function validIntakeText(value, maximum) {
        return typeof value === "string" && value.length > 0 && value.length <= maximum;
    }

    function validIntakeKeyId(value, kind) {
        return typeof value === "string" &&
            new RegExp(`^wsprrypi-${kind}-[0-9]{4}-[0-9]{2}$`).test(value);
    }

    function validIntakeVersion(value) {
        if (typeof value !== "string" || value.length === 0 || value.length > 64) return false;
        const buildSplit = value.split("+");
        if (buildSplit.length > 2) return false;
        const prereleaseAt = buildSplit[0].indexOf("-");
        const core = prereleaseAt === -1 ? buildSplit[0] : buildSplit[0].slice(0, prereleaseAt);
        const prerelease = prereleaseAt === -1 ? undefined : buildSplit[0].slice(prereleaseAt + 1);
        const numeric = core.split(".");
        if (numeric.length !== 3 || !numeric.every((part) => /^(0|[1-9][0-9]*)$/.test(part))) {
            return false;
        }
        const identifiersValid = (section, rejectNumericLeadingZero) => section !== undefined &&
            section.split(".").every((part) => /^[0-9A-Za-z-]+$/.test(part) &&
                (!rejectNumericLeadingZero || !/^[0-9]+$/.test(part) || /^(0|[1-9][0-9]*)$/.test(part)));
        if (prerelease !== undefined && !identifiersValid(prerelease, true)) return false;
        return buildSplit.length !== 2 || identifiersValid(buildSplit[1], false);
    }

    function validReleaseUrl(value) {
        if (typeof value !== "string" || value.length > 2048) return false;
        try {
            const url = new URL(value);
            if (url.protocol !== "https:" || url.username || url.password || url.hash) return false;
            return url.hostname === "github.com" &&
                (url.pathname === "/WsprryPi/WsprryPi/releases" ||
                    url.pathname.startsWith("/WsprryPi/WsprryPi/releases/")) && !url.search;
        } catch {
            return false;
        }
    }

    function validIntakeExpiry(value) {
        if (typeof value !== "string" ||
            !/^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$/.test(value)) return false;
        const parsed = new Date(value);
        return Number.isFinite(parsed.getTime()) && parsed.toISOString().replace(".000Z", "Z") === value;
    }

    function formatIntakeExpiry(value) {
        return new Intl.DateTimeFormat(undefined, {
            year: "numeric",
            month: "short",
            day: "numeric",
            hour: "numeric",
            minute: "2-digit",
            timeZone: "UTC",
            timeZoneName: "short"
        }).format(new Date(value));
    }

    function parseSupportIntakeResponse(value) {
        if (!value || typeof value.status !== "string") return null;
        const optional = ["user_message"];
        const messageValid = !Object.hasOwn(value, "user_message") ||
            validIntakeText(value.user_message, 2048);
        if (!messageValid) return null;
        if (value.status === "active") {
            const required = ["status", "generation", "expires_at", "minimum_upload_version",
                "signing_key_id", "bundle_key_id", "client_protocol", "direct_issue_upload"];
            if (!hasExactKeys(value, required, optional) ||
                value.direct_issue_upload !== true ||
                !Number.isSafeInteger(value.generation) || value.generation < 1 ||
                !validIntakeExpiry(value.expires_at) ||
                Date.parse(value.expires_at) <= Date.now() ||
                !validIntakeVersion(value.minimum_upload_version) ||
                !validIntakeKeyId(value.signing_key_id, "intake") ||
                !validIntakeKeyId(value.bundle_key_id, "bundle") ||
                value.client_protocol !== 2) return null;
            return { status: value.status, expiresAt: value.expires_at, userMessage: value.user_message || "",
                direct: value.direct_issue_upload === true, generation: value.generation, key: value.bundle_key_id };
        }
        if (value.status === "disabled") {
            const required = ["status", "generation", "expires_at", "signing_key_id", "bundle_key_id"];
            if (!hasExactKeys(value, required, optional) ||
                !Number.isSafeInteger(value.generation) || value.generation < 1 ||
                !validIntakeExpiry(value.expires_at) ||
                !validIntakeKeyId(value.signing_key_id, "intake") ||
                !validIntakeKeyId(value.bundle_key_id, "bundle")) return null;
            return { status: value.status, expiresAt: value.expires_at, userMessage: value.user_message || "" };
        }
        if (value.status === "upgrade_required") {
            const required = ["status", "minimum_upload_version", "release_url"];
            if (!hasExactKeys(value, required, optional) ||
                !validIntakeVersion(value.minimum_upload_version) ||
                !validReleaseUrl(value.release_url)) return null;
            return { status: value.status, minimumVersion: value.minimum_upload_version,
                releaseUrl: value.release_url, userMessage: value.user_message || "" };
        }
        if (value.status === "unavailable" && hasExactKeys(value, ["status"])) {
            return { status: value.status };
        }
        return null;
    }

    function showSupportIntakeResult(result) {
        directPolicy = result.direct ? result : null;
        revoke(directConsent);
        directStatus.textContent = supportExistingIssueNumber
            ? "For GitHub issue #" + supportExistingIssueNumber + ". Downloads are optional."
            : "Use your private invitation PIN. Downloads are optional.";
        supportIntakeSignedMessage.textContent = result.userMessage || "";
        supportIntakeSignedMessage.classList.toggle("d-none", !result.userMessage);
        supportIntakeUpgradeLink.removeAttribute("href");
        supportIntakeUpgradeLink.classList.add("d-none");
        checkSupportIntakeButton.textContent = "Check again";
        supportIntakeActive = result.status === "active";
        supportEncryptionPanel.classList.toggle("d-none", !supportIntakeActive && !supportEncrypted);
        if (!supportEncrypted) revoke(supportEncryptionConsent);
        if (supportIntakeActive) {
            supportIntakeMessage.textContent = `Private upload is available until ${formatIntakeExpiry(result.expiresAt)}. No file has been uploaded.`;
        } else if (result.status === "expired") {
            supportIntakeMessage.textContent = "The availability check expired. No files were sent. Confirm your choice after rechecking.";
        } else if (result.status === "disabled") {
            supportIntakeMessage.textContent = "Private upload is temporarily disabled. Your bundle stays on the Pi.";
        } else if (result.status === "upgrade_required") {
            supportIntakeMessage.textContent = `Upgrade to WsprryPi ${result.minimumVersion} or later before uploading. Your local bundle is unchanged.`;
            supportIntakeUpgradeLink.href = result.releaseUrl;
            supportIntakeUpgradeLink.classList.remove("d-none");
        } else {
            supportIntakeMessage.textContent = "Private upload availability could not be checked. Check the Pi’s internet connection. Your bundle stays on the Pi.";
            checkSupportIntakeButton.textContent = "Try again";
        }
    }

    async function encryptSupportBundle(request) {
        if (!supportBundleFinalized || !supportIntakeActive || supportIntakeInFlight || supportEncrypted ||
            !(currentSubmission(request) || approved(supportEncryptionConsent)) || supportEncryptionInFlight || !requireCurrentIntake()) return;
        const jobId = supportBundleJobId;
        supportEncryptionInFlight = true;
        supportEncryptionMessage.textContent = "Encrypting the approved candidate on this Pi…";
        setSupportBundleActions();
        try {
            const response = await fetchWithEndpointFallback(
                supportBundleEndpoint(`/${encodeURIComponent(supportBundleJobId)}/encrypt`),
                { method: "POST", signal: AbortSignal.timeout(315000) });
            const value = await response.json();
            if (jobId !== supportBundleJobId) return;
            if (!response.ok || value.workflow_state !== "encrypted") throw new Error("encryption failed");
            supportEncryptionMessage.textContent = "Encrypted bundle and receipt ready. Download either file for your records. No file has been uploaded.";
            supportEncrypted = true;
            encryptSupportBundleButton.classList.add("d-none");
            downloadEncryptedSupportBundleButton.classList.remove("d-none");
            downloadSupportReceiptButton.classList.remove("d-none");
        } catch {
            if (jobId !== supportBundleJobId) return;
            supportEncryptionMessage.textContent = "Encryption could not be confirmed. The readable archive is unchanged. Check availability and try again.";
        } finally {
            if (jobId === supportBundleJobId) {
                supportEncryptionInFlight = false;
                setSupportBundleActions();
            }
        }
    }

    async function downloadPrivateArtifact(kind, button, filename) {
        if (!supportEncrypted || button.disabled || supportBundleDeleteInFlight) return;
        const downloadJob = supportBundleJobId;
        button.disabled = true;
        try {
            const response = await fetchWithEndpointFallback(
                supportBundleEndpoint(`/${encodeURIComponent(supportBundleJobId)}/${kind}`),
                { method: "GET", cache: "no-store" });
            if (!response.ok) throw new Error("download failed");
            const blob = await response.blob();
            if (downloadJob !== supportBundleJobId || supportBundlePageUnloading) return;
            if (!blob.size) throw new Error("empty download");
            invokeBrowserDownload(blob, safePrivateArtifactFilename(response.headers.get("Content-Disposition"), filename));
            supportEncryptionMessage.textContent = kind === "encrypted"
                ? "Encrypted bundle download requested." : "Receipt download requested.";
        } catch {
            if (downloadJob !== supportBundleJobId) return;
            supportEncryptionMessage.textContent = "Download did not complete. Try again if the bundle is still available.";
        } finally {
            if (downloadJob === supportBundleJobId) {
                button.disabled = false;
                setSupportBundleActions();
            }
        }
    }

    function safePrivateArtifactFilename(disposition, fallback) {
        if (typeof disposition !== "string") return fallback;
        const match = disposition.match(/(?:^|;)\s*filename="?([^";]+)"?/i);
        const value = match ? match[1].trim() : "";
        return /^[A-Za-z0-9][A-Za-z0-9._-]*\.(?:age|json)$/.test(value) ? value : fallback;
    }

    async function checkSupportIntake() {
        if (!supportBundleFinalized || supportIntakeInFlight) return;
        if (directSending || directFinished || supportEncryptionInFlight || supportBundleDeleteInFlight || supportBundlePageUnloading) return;
        const checkedJob = supportBundleJobId;
        supportIntakeInFlight = true;
        if (document.activeElement === checkSupportIntakeButton) supportIntakeMessage.focus({ preventScroll: true });
        supportIntakeMessage.textContent = "Checking private upload availability…";
        supportIntakeSignedMessage.classList.add("d-none");
        supportIntakeUpgradeLink.classList.add("d-none");
        setSupportBundleActions();
        try {
            const response = await fetchWithEndpointFallback(SUPPORT_INTAKE_ENDPOINT, {
                method: "GET",
                redirect: "error",
                signal: AbortSignal.timeout(45000),
                cache: "no-store"
            });
            const value = await response.json();
            const result = parseSupportIntakeResponse(value);
            if ((!response.ok && !(response.status === 503 && result?.status === "unavailable")) || !result) {
                throw new Error("invalid intake response");
            }
            if (checkedJob === supportBundleJobId && !supportBundlePageUnloading) showSupportIntakeResult(result);
        } catch {
            if (checkedJob === supportBundleJobId && !supportBundlePageUnloading) showSupportIntakeResult({ status: "unavailable" });
        } finally {
            if (checkedJob === supportBundleJobId) {
                supportIntakeInFlight = false;
                setSupportBundleActions();
            }
        }
    }

    function setDownloadAvailability(available) {
        downloadSupportBundleButton.dataset.available = available ? "true" : "false";
        downloadSupportBundleButton.classList.toggle("d-none", !available);
        deleteSupportBundleButton.classList.toggle("d-none", supportBundleJobId === "");
        setSupportBundleActions();
    }

    function safeSupportBundleFilename(contentDisposition) {
        if (typeof contentDisposition !== "string") {
            return SUPPORT_BUNDLE_FILENAME_FALLBACK;
        }
        const match = contentDisposition.match(/(?:^|;)\s*filename="?([^";]+)"?/i);
        const filename = match ? match[1].trim() : "";
        if (!/^[A-Za-z0-9][A-Za-z0-9._-]*\.tar\.gz$/i.test(filename)) {
            return SUPPORT_BUNDLE_FILENAME_FALLBACK;
        }
        return filename;
    }

    async function creationFailure(response) {
        // Show only recognized causes. Raw controller and proxy errors can contain private data.
        const code = (await response.json().catch(() => null))?.error;
        if (response.status === 503 && code === "storage_unavailable")
            return "Support bundle storage is unavailable. Check the WsprryPi installation and directory permissions.";
        if (response.status === 409 && code === "job_active")
            return "A support bundle is already in progress. Wait for it to finish before trying again.";
        if (response.status === 400 && code === "invalid_request")
            return "Check the support request details and try again.";
        if (response.status === 403)
            return "Access denied. Open Maintenance directly on this Pi and check network access settings.";
        if (response.status === 503)
            return "The support bundle service is unavailable. Check the controller log before retrying.";
        return genericSupportBundleFailure("create");
    }

    function genericSupportBundleFailure(action) {
        const messages = {
            create: "Support bundle creation could not be confirmed. Check the controller log before retrying.",
            collect: "Support bundle collection failed. Check the controller log and available disk space.",
            status: "Support bundle status could not be checked. Try again shortly.",
            download: "The support bundle could not be downloaded. Try the download again.",
            delete: "The Pi-side support bundle could not be removed. The Pi-side copy will expire automatically within 24 hours.",
            finalize: "The approved candidate could not be finalized. The readable archive remains available; verify it has not changed and try again."
        };
        return messages[action] || "The support bundle operation did not complete. Try again.";
    }

    function scheduleSupportBundlePoll(jobId, failures = 0) {
        stopSupportBundlePolling();
        if (supportBundlePageUnloading || jobId !== supportBundleJobId) {
            return;
        }
        supportBundlePollTimer = window.setTimeout(() => {
            supportBundlePollTimer = null;
            pollSupportBundle(jobId, failures);
        }, SUPPORT_BUNDLE_POLL_INTERVAL_MS);
        setSupportBundleActions();
    }

    async function pollSupportBundle(jobId, failures) {
        if (supportBundlePageUnloading || jobId !== supportBundleJobId) {
            return;
        }
        try {
            const response = await fetchWithEndpointFallback(
                supportBundleEndpoint(`/${encodeURIComponent(jobId)}`),
                { method: "GET", cache: "no-store", signal: AbortSignal.timeout(30000) }
            );
            if (!response.ok) {
                throw new Error("status request failed");
            }
            const snapshot = await response.json();
            if (jobId !== supportBundleJobId) return;
            if (!snapshot) throw new Error("missing status");
            if (snapshot.id !== jobId || (snapshot.case_id !== undefined && snapshot.case_id !== currentCaseId) ||
                (snapshot.state === "succeeded" && !snapshot.case_id)) {
                if (submission) {
                    clearOneClick();
                    showSupportBundleAlert("The case ID did not match. Automatic submission stopped. Check the case before continuing.");
                }
                throw new Error("unexpected support case");
            }
            if (snapshot.state === "queued") {
                setSupportBundleStatus("queued", "Support bundle queued.");
                scheduleSupportBundlePoll(jobId);
                return;
            }
            if (snapshot.state === "running") {
                setSupportBundleStatus("running", "Collecting diagnostic information.");
                scheduleSupportBundlePoll(jobId);
                return;
            }
            stopSupportBundlePolling();
            if (snapshot.state === "succeeded" && snapshot.download_available === true) {
                supportBundleReview.classList.remove("d-none");
                supportBundleReviewConsent.classList.remove("d-none");
                finalizeSupportBundleButton.classList.remove("d-none");
                setSupportBundleStatus("ready", "Candidate ready. Download it to inspect the diagnostics, or approve it here.");
                setDownloadAvailability(true);
                if (currentSubmission(submission)) void submitWithoutReview(submission);
                return;
            }
            setDownloadAvailability(false);
            setSupportBundleStatus("failed", "Support bundle collection did not complete.");
            showSupportBundleAlert(snapshot.failure_category === "shutting_down"
                ? "Collection stopped while the controller was shutting down. Try again after it restarts."
                : genericSupportBundleFailure("collect"));
            resetSupportBundleWorkflow();
        } catch {
            if (jobId !== supportBundleJobId) return;
            if (failures < 2) {
                setSupportBundleStatus("running", "Rechecking support bundle status…");
                scheduleSupportBundlePoll(jobId, failures + 1);
                return;
            }
            setSupportBundleStatus("failed", "Support bundle status unavailable.");
            showSupportBundleAlert(genericSupportBundleFailure("status"));
            resetSupportBundleWorkflow();
        }
    }

    async function createSupportBundle() {
        if (supportBundleCreateInFlight || supportBundleJobId !== "") {
            return;
        }
        clearSupportBundleAlert();
        if (supportBundlePageUnloading || optedIn !== oneClick.checked) {
            clearOneClick();
            return;
        }
        if (optedIn && selectedSupportContextKind() !== "existing_github_issue" && !/^[0-9]{6}$/.test(oneClickPin.value)) {
            showSupportBundleAlert("Enter all six digits of the invitation PIN.");
            oneClickPin.focus();
            return;
        }
        supportBundleCreateInFlight = true;
        const supportContext = supportContextPayload();
        if (!supportContext) {
            supportBundleCreateInFlight = false;
            setSupportBundleActions();
            return;
        }
        const request = optedIn ? { pin: oneClickPin.value } : null;
        submission = request;
        oneClickPin.value = "";
        supportBundleSetup.inert = true;
        setSupportBundleStatus("creating", request ? "Creating the support bundle for submission…" : "Requesting a readable support bundle…");
        let receivedResponse = false;
        const issue = supportContext.kind === "existing_github_issue" ? supportBundleIssueNumber.value.trim() : "";
        setSupportBundleActions();
        try {
            const response = await fetchWithEndpointFallback(SUPPORT_BUNDLES_ENDPOINT, {
                method: "POST", redirect: "error", signal: AbortSignal.timeout(15000),
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    probe_i2c: supportBundleProbeI2c.checked,
                    support_context: supportContext
                })
            });
            receivedResponse = true;
            if (!response.ok) {
                const message = await creationFailure(response);
                setSupportBundleStatus("failed", response.status >= 500 && response.status !== 503
                    ? "Support bundle creation is unconfirmed." : "Support bundle was not created.");
                showSupportBundleAlert(message);
                return;
            }
            const snapshot = await response.json();
            if (!snapshot || typeof snapshot.id !== "string" || !/^[A-Za-z0-9_-]{32}$/.test(snapshot.id) ||
                typeof snapshot.case_id !== "string" || !/^[0-9A-HJKMNP-TV-Z]{4}(-[0-9A-HJKMNP-TV-Z]{4}){2}$/.test(snapshot.case_id)) {
                throw new Error("invalid support case");
            }
            // Preserve only the intent that survived this exact creation request.
            resetSupportBundleWorkflow(request && submission === request ? request : null);
            supportContextKind = supportContext.kind;
            supportExistingIssueNumber = issue;
            supportBundleJobId = snapshot.id;
            if (submission) {
                submission.job = snapshot.id;
                bundlePanel.classList.add("submitting-without-review");
            }
            currentCaseId = snapshot.case_id;
            supportBundleCaseId.textContent = currentCaseId;
            supportBundleSetup.classList.add("d-none");
            supportBundleReview.classList.remove("d-none");
            createSupportBundleButton.classList.add("d-none");
            deleteSupportBundleButton.classList.remove("d-none");
            setDownloadAvailability(false);
            setSupportBundleStatus("queued", "Private support candidate queued.");
            if (submission) supportBundleStatus.scrollIntoView({ block: "center", behavior: "instant" });
            scheduleSupportBundlePoll(supportBundleJobId);
        } catch {
            setSupportBundleStatus("failed", "Support bundle creation is unconfirmed.");
            showSupportBundleAlert(receivedResponse ? genericSupportBundleFailure("create")
                : "No response from the controller. Check the connection and bundle status before retrying.");
        } finally {
            supportBundleCreateInFlight = false;
            supportBundleSetup.inert = false;
            if (!supportBundleJobId) clearOneClick();
            setSupportBundleActions();
        }
    }

    function invokeBrowserDownload(blob, filename) {
        const objectUrl = URL.createObjectURL(blob);
        const link = document.createElement("a");
        link.href = objectUrl;
        link.download = filename;
        link.style.display = "none";
        document.body.appendChild(link);
        try {
            link.click();
        } finally {
            link.remove();
            window.setTimeout(() => URL.revokeObjectURL(objectUrl), 0);
        }
    }

    function resetSupportBundleWorkflow(pending = null) {
        if (pending) {
            optedIn = false;
            updateOneClick();
        } else {
            clearOneClick();
        }
        bundlePanel.classList.remove("one-click-sent");
        document.getElementById("supportBundleReviewTitle").textContent = "Approve Candidate";
        document.getElementById("supportEncryptionTitle").textContent = "Encrypt Approved Candidate";
        stopSupportBundlePolling();
        supportBundleDownloadInFlight = false;
        supportBundleFinalizeInFlight = false;
        supportEncryptionInFlight = false;
        supportEncrypted = false;
        downloadEncryptedSupportBundleButton.disabled = false;
        downloadSupportReceiptButton.disabled = false;
        supportBundleJobId = "";
        currentCaseId = "";
        supportBundleCaseId.textContent = "";
        supportContextKind = "";
        supportExistingIssueNumber = "";
        supportBundleFinalized = false;
        revoke(supportBundleReviewed);
        supportBundleReview.classList.add("d-none");
        supportBundleReviewConsent.classList.add("d-none");
        finalizeSupportBundleButton.classList.add("d-none");
        createSupportBundleButton.classList.remove("d-none");
        clearSupportIntakeState();
        setDownloadAvailability(false);
    }

    async function deleteSupportBundle(jobId) {
        if (!jobId || directSending || supportBundleDeleteInFlight || jobId !== supportBundleJobId) {
            return false;
        }
        clearOneClick();
        supportBundleDeleteInFlight = true;
        const downloadWasAvailable = downloadSupportBundleButton.dataset.available === "true";
        setSupportBundleActions();
        try {
            const response = await fetchWithEndpointFallback(
                supportBundleEndpoint(`/${encodeURIComponent(jobId)}`),
                { method: "DELETE" }
            );
            if (!response.ok) {
                throw new Error("delete request failed");
            }
            setDownloadAvailability(false);
            deleteSupportBundleButton.classList.add("d-none");
            resetSupportBundleWorkflow();
            setSupportBundleStatus("deleted", "The Pi-side support candidate was deleted. Any browser download remains under your control.");
            return true;
        } catch {
            setDownloadAvailability(downloadWasAvailable);
            deleteSupportBundleButton.classList.remove("d-none");
            setSupportBundleStatus(
                "cleanup-pending",
                "The Pi-side support candidate is still retained and will expire automatically within 24 hours."
            );
            showSupportBundleAlert(genericSupportBundleFailure("delete"));
            return false;
        } finally {
            supportBundleDeleteInFlight = false;
            setSupportBundleActions();
        }
    }

    async function downloadSupportBundle() {
        if (supportBundleDownloadInFlight || supportBundleDeleteInFlight || supportBundleJobId === "" ||
            downloadSupportBundleButton.dataset.available !== "true") {
            return;
        }
        const jobId = supportBundleJobId;
        supportBundleDownloadInFlight = true;
        clearSupportBundleAlert();
        setSupportBundleStatus("downloading", "Downloading support bundle.");
        setSupportBundleActions();
        try {
            const response = await fetchWithEndpointFallback(
                supportBundleEndpoint(`/${encodeURIComponent(jobId)}/download`),
                { method: "GET", cache: "no-store" }
            );
            if (!response.ok) {
                throw new Error("download request failed");
            }
            const blob = await response.blob();
            if (jobId !== supportBundleJobId || supportBundlePageUnloading) return;
            if (blob.size === 0) {
                throw new Error("incomplete download");
            }
            const filename = safeSupportBundleFilename(response.headers.get("Content-Disposition"));
            invokeBrowserDownload(blob, filename);
            setSupportBundleStatus("downloaded", `Download requested for ${filename}. Check your browser’s downloads.`);
        } catch {
            if (jobId !== supportBundleJobId) return;
            setSupportBundleStatus("failed", "Support bundle download did not complete.");
            showSupportBundleAlert(genericSupportBundleFailure("download"));
        } finally {
            if (jobId === supportBundleJobId) {
                supportBundleDownloadInFlight = false;
                setSupportBundleActions();
            }
        }
    }

    async function finalizeSupportBundle(request) {
        if (supportBundleFinalized || supportBundleFinalizeInFlight || downloadSupportBundleButton.dataset.available !== "true" ||
            !(currentSubmission(request) || approved(supportBundleReviewed)) || supportBundleJobId === "") return;
        const jobId = supportBundleJobId;
        supportBundleFinalizeInFlight = true;
        clearSupportBundleAlert();
        setSupportBundleStatus("finalizing", "Preparing the approved candidate for encryption…");
        setSupportBundleActions();
        try {
            const response = await fetchWithEndpointFallback(
                supportBundleEndpoint(`/${encodeURIComponent(supportBundleJobId)}/finalize`),
                { method: "POST" }
            );
            if (!response.ok) throw new Error("finalize request failed");
            const snapshot = await response.json();
            if (jobId !== supportBundleJobId) return;
            if (snapshot.id !== jobId || snapshot.case_id !== currentCaseId || snapshot.workflow_state !== "finalized") throw new Error("finalize state missing");
            supportBundleFinalized = true;
            if (currentSubmission(request)) {
                supportBundleReviewConsent.classList.add("d-none");
                document.getElementById("supportBundleReviewTitle").textContent = "Support Bundle";
            }
            finalizeSupportBundleButton.classList.add("d-none");
            supportIntakePanel.classList.remove("d-none");
            setSupportBundleStatus("finalized", "Candidate approved for encryption.");
            if (currentSubmission(request)) {
                setSupportBundleStatus("checking", "Checking private upload availability…");
                await checkSupportIntake();
            } else {
                void checkSupportIntake();
            }
        } catch {
            if (jobId !== supportBundleJobId) return;
            setSupportBundleStatus("failed", "Candidate finalization did not complete.");
            showSupportBundleAlert(genericSupportBundleFailure("finalize"));
        } finally {
            if (jobId === supportBundleJobId) {
                supportBundleFinalizeInFlight = false;
                setSupportBundleActions();
            }
        }
    }

    document.querySelectorAll('input[name="supportBundleContextKind"]').forEach((control) => {
        control.addEventListener("change", () => {
            clearOneClick();
            updateSupportContextFields();
        });
    });
    // The host startup lock can restore a saved disabled property after pageshow.
    // Only remove access here. Never enable a control held by another owner.
    const protectedActions = new Map([
        [finalizeSupportBundleButton, supportBundleReviewed],
        [encryptSupportBundleButton, supportEncryptionConsent],
        [directButton, directConsent],
    ]);
    const restoredActions = new MutationObserver(records => {
        for (const { target } of records) {
            if (!target.disabled && !approved(protectedActions.get(target))) target.disabled = true;
        }
    });
    for (const button of protectedActions.keys()) {
        restoredActions.observe(button, { attributes: true, attributeFilter: ["disabled"] });
    }

    for (const control of consentControls) {
        // Keyboard and label activation also produce click. Restoration can emit change.
        control.addEventListener("click", () => {
            // Recompute prerequisites even if the browser restored an enabled control.
            updateConsentAvailability();
            if (control.checked && !control.disabled && supportBundleJobId && !supportBundlePageUnloading &&
                !supportBundleDeleteInFlight) {
                grants.set(control, supportBundleJobId);
            } else {
                revoke(control);
            }
            setSupportBundleActions();
        });
        control.addEventListener("change", setSupportBundleActions);
    }
    oneClick.addEventListener("click", () => {
        if (supportBundleCreateInFlight || supportBundleJobId || supportBundlePageUnloading) return;
        optedIn = oneClick.checked;
        updateOneClick();
    });
    oneClick.addEventListener("change", updateOneClick);
    createSupportBundleButton.addEventListener("click", () => {
        if (!supportBundleCreateInFlight && supportBundleJobId === "") {
            clearSupportBundleAlert();
            clearOneClick();
            clearSupportContextErrors();
            supportBundleSetup.classList.remove("d-none");
            createSupportBundleButton.classList.add("d-none");
            updateSupportContextFields();
            supportBundleIssueNumber.focus();
        }
    });
    cancelCreateSupportBundleButton.addEventListener("click", () => {
        clearOneClick();
        supportBundleSetup.classList.add("d-none");
        createSupportBundleButton.classList.remove("d-none");
        createSupportBundleButton.focus();
    });
    confirmCreateSupportBundleButton.addEventListener("click", createSupportBundle);
    downloadSupportBundleButton.addEventListener("click", downloadSupportBundle);
    finalizeSupportBundleButton.addEventListener("click", finalizeSupportBundle);
    checkSupportIntakeButton.addEventListener("click", checkSupportIntake);
    pin.addEventListener("input", updateDirectActions);
    directButton.addEventListener("click", sendSupportPair);
    copySupportGithubCommentButton.addEventListener("click", copySupportGithubComment);
    encryptSupportBundleButton.addEventListener("click", encryptSupportBundle);
    downloadEncryptedSupportBundleButton.addEventListener("click", () =>
        downloadPrivateArtifact("encrypted", downloadEncryptedSupportBundleButton, "wsprrypi-support-bundle.tar.gz.age"));
    downloadSupportReceiptButton.addEventListener("click", () =>
        downloadPrivateArtifact("receipt", downloadSupportReceiptButton, "wsprrypi-support-bundle.receipt.json"));
    deleteSupportBundleButton.addEventListener("click", () => {
        deleteSupportBundle(supportBundleJobId);
    });
    updateSupportContextFields();
    resetSupportBundleWorkflow();
    window.addEventListener("pagehide", () => {
        clearOneClick();
        supportBundlePageUnloading = true;
        stopSupportBundlePolling();
        consentControls.forEach(revoke);
        setSupportBundleActions();
    });
    window.addEventListener("pageshow", () => {
        const resume = supportBundlePageUnloading && ["queued", "running"].includes(supportBundleStatus.dataset.state);
        if (!submission) clearOneClick();
        supportBundlePageUnloading = false;
        if (resume) scheduleSupportBundlePoll(supportBundleJobId);
        consentControls.forEach(revoke);
        setSupportBundleActions();
    });
}
