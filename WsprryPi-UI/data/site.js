// Debug Logging Level (via debugConsole("LEVEL", "message"))
CONSOLE_LOG_LEVEL = "log";

// Service Components
const PATHS = window.WSPRRYPI_PATHS || {};

function normalizeAppBasePath(path) {
    const raw = typeof path === "string" ? path.trim() : "";
    if (!raw || raw === "/") {
        return "";
    }

    const withLeadingSlash = raw.startsWith("/") ? raw : `/${raw}`;
    return withLeadingSlash.replace(/\/+$/, "");
}

function normalizeSameOriginPath(path, fallback) {
    const candidate = typeof path === "string" && path.trim() !== ""
        ? path.trim()
        : fallback;

    try {
        const url = new URL(candidate, window.location.origin);
        return `${url.pathname}${url.search}${url.hash}`;
    } catch {
        return fallback;
    }
}

function buildWebSocketUrl(path) {
    const url = new URL(path, window.location.href);
    url.protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    return url.toString();
}

function buildDirectRestFallbackUrl(path) {
    const protocol = window.location.protocol === "https:" ? "https:" : "http:";
    return `${protocol}//${window.location.hostname}:31415${path}`;
}

function buildDirectWebSocketFallbackUrl(path) {
    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    return `${protocol}//${window.location.hostname}:31416${path}`;
}

function createEndpointDefinition(name, proxyPath, directUrl) {
    return Object.freeze({
        name,
        proxyPath,
        proxyUrl: proxyPath,
        directUrl,
    });
}

const APP_BASE_PATH = normalizeAppBasePath(PATHS.basePath);
const SETTINGS_PATH = normalizeSameOriginPath(
    PATHS.configPath,
    `${APP_BASE_PATH}/config`
);
const VERSION_PATH = normalizeSameOriginPath(
    PATHS.versionPath,
    `${APP_BASE_PATH}/version`
);
const UI_IDENTITY_PATH = normalizeSameOriginPath(
    PATHS.uiIdentityPath,
    `${APP_BASE_PATH}/ui-version.php`
);
const REPAIR_PATH = normalizeSameOriginPath(
    PATHS.repairPath,
    `${APP_BASE_PATH}/config/repair`
);
const SI5351_ADDRESSES_PATH = `${APP_BASE_PATH}/config/si5351-addresses`;
const SUPPORT_BUNDLES_PATH = normalizeSameOriginPath(
    PATHS.supportBundlesPath,
    `${APP_BASE_PATH}/api/support-bundles`
);
const SUPPORT_INTAKE_PATH = normalizeSameOriginPath(
    PATHS.supportIntakePath,
    `${APP_BASE_PATH}/api/support-intake`
);
const NETWORK_SAFETY_PATH = normalizeSameOriginPath(
    PATHS.networkSafetyPath,
    `${APP_BASE_PATH}/api/network-safety`
);
const WEBSOCKET_PATH = normalizeSameOriginPath(
    PATHS.socketPath,
    `${APP_BASE_PATH}/socket`
);
const LOG_STREAM_PATH = normalizeSameOriginPath(
    PATHS.logStreamPath,
    `${APP_BASE_PATH}/log_stream.php`
);

const SETTINGS_ENDPOINT = createEndpointDefinition(
    "config",
    SETTINGS_PATH,
    buildDirectRestFallbackUrl("/config")
);
const VERSION_ENDPOINT = createEndpointDefinition(
    "version",
    VERSION_PATH,
    buildDirectRestFallbackUrl("/version")
);
const UI_IDENTITY_ENDPOINT = createEndpointDefinition(
    "UI identity",
    UI_IDENTITY_PATH,
    UI_IDENTITY_PATH
);
const REPAIR_ENDPOINT = createEndpointDefinition(
    "config/repair",
    REPAIR_PATH,
    buildDirectRestFallbackUrl("/config/repair")
);
const SI5351_ADDRESSES_ENDPOINT = createEndpointDefinition(
    "Si5351 address discovery",
    SI5351_ADDRESSES_PATH,
    buildDirectRestFallbackUrl("/config/si5351-addresses")
);
const SUPPORT_BUNDLES_ENDPOINT = createEndpointDefinition(
    "support bundles",
    SUPPORT_BUNDLES_PATH,
    buildDirectRestFallbackUrl("/api/support-bundles")
);
const SUPPORT_INTAKE_ENDPOINT = createEndpointDefinition(
    "support intake",
    SUPPORT_INTAKE_PATH,
    buildDirectRestFallbackUrl("/api/support-intake")
);
const NETWORK_SAFETY_ENDPOINT = createEndpointDefinition(
    "network safety",
    NETWORK_SAFETY_PATH,
    NETWORK_SAFETY_PATH
);
const WEBSOCKET_ENDPOINT = createEndpointDefinition(
    "socket",
    buildWebSocketUrl(WEBSOCKET_PATH),
    buildDirectWebSocketFallbackUrl("/socket")
);

// Service URLs
const SETTINGS_URL = SETTINGS_ENDPOINT.proxyUrl;
const VERSION_URL = VERSION_ENDPOINT.proxyUrl;
const REPAIR_URL = REPAIR_ENDPOINT.proxyUrl;
const LOG_STREAM_URL = LOG_STREAM_PATH;
const WSPRNET_URL =
    "https://www.wsprnet.org/olddb?mode=html&band=all&limit=50&findreporter=&sort=date&findcall=";
const TAB_STATE_STORAGE_PREFIX = "wsprrypi.activeTab";
const TEST_TONE_COMMAND_TIMEOUT_MS = 15000;
const WSPR_BAND_CATALOG_TIMEOUT_MS = 5000;
const CANONICAL_WSPR_BAND_NAMES = Object.freeze([
    "2200m", "630m", "160m", "80m", "60m", "40m", "30m",
    "20m", "17m", "15m", "12m", "10m", "6m", "4m", "2m", "1.25m", "70cm"
]);
const EFFECTIVE_WSPR_BAND_NAMES = Object.freeze([
    "2200m", "630m", "160m", "80m", "60m", "40m", "30m",
    "20m", "17m", "15m", "12m", "10m", "8m", "6m", "5m", "4m", "2m", "1.25m", "70cm"
]);
const TEST_TONE_SELECTION_MODES = Object.freeze({
    WSPR_BAND: "wspr_band",
    CUSTOM_RF: "custom_rf"
});
const TEST_TONE_LIFECYCLE = Object.freeze({
    IDLE: "idle",
    START_PENDING: "start_pending",
    STARTING: "starting",
    ACTIVE: "active",
    END_PENDING: "end_pending",
    UNKNOWN: "unknown"
});
const UPDATE_CHECK_DISABLED_KEY = "wsprrypi.updateCheckDisabled";
const UI_BUILD_POLL_INTERVAL_MS = 60 * 1000;
const UI_REFRESH_REQUEST_PARAM = "ui_refresh";
function warnRestFallback(endpoint, reason) {
    debugConsole(
        "warn",
        `Proxy request for ${endpoint.name} failed (${reason}).`
    );
}

function warnWebSocketFallback(endpoint, reason) {
    debugConsole(
        "warn",
        `Proxy websocket for ${endpoint.name} failed (${reason}).`
    );
}

function warnRestFallbackAttempt(endpoint) {
    debugConsole(
        "warn",
        `Attempting direct fallback for ${endpoint.name} via ${endpoint.directUrl}`
    );
}

function warnWebSocketFallbackAttempt(endpoint) {
    debugConsole(
        "warn",
        `Attempting direct websocket fallback for ${endpoint.name} via ${endpoint.directUrl}`
    );
}

function directFallbackUsesTls(endpoint) {
    return typeof endpoint?.directUrl === "string" &&
        (endpoint.directUrl.startsWith("https://") || endpoint.directUrl.startsWith("wss://"));
}

function warnRestFallbackFailure(endpoint, reason) {
    if (directFallbackUsesTls(endpoint)) {
        debugConsole(
            "warn",
            `Direct TLS fallback failed; backend does not support TLS. Proxy required. (${endpoint.name}: ${reason})`
        );
        return;
    }

    debugConsole(
        "warn",
        `Direct fallback for ${endpoint.name} failed (${reason}).`
    );
}

function warnWebSocketFallbackFailure(endpoint, reason) {
    if (directFallbackUsesTls(endpoint)) {
        debugConsole(
            "warn",
            `Direct TLS fallback failed; backend does not support TLS. Proxy required. (${endpoint.name}: ${reason})`
        );
        return;
    }

    debugConsole(
        "warn",
        `Direct websocket fallback for ${endpoint.name} failed (${reason}).`
    );
}

function cloneAjaxOptions(options) {
    return Object.assign({}, options || {});
}

function ajaxWithEndpointFallback(endpoint, options = {}) {
    const guardedWrite = endpoint === SETTINGS_ENDPOINT && isRuntimeControlView() &&
        !["GET", "HEAD"].includes(String(options.type || options.method || "GET").toUpperCase());
    const hostEpoch = window.ControllerMode?.verificationEpoch;
    const targetEpoch = window.SetupTargets?.selectionEpoch;
    const operationEpoch = window.FleetOperation?.selectionEpoch;
    const primaryOptions = cloneAjaxOptions(options);
    const fallbackOptions = cloneAjaxOptions(options);
    const deferred = $.Deferred();
    let activeRequest = null;
    let settled = false;

    function resolveDeferred(context, args) {
        if (settled) {
            return;
        }

        settled = true;
        deferred.resolveWith(context, args);
    }

    function rejectDeferred(context, args) {
        if (settled) {
            return;
        }

        settled = true;
        deferred.rejectWith(context, args);
    }

    function startRequest(requestOptions, useFallback) {
        if (guardedWrite && window.ConfigurationRecovery?.installationPending && endpoint === SETTINGS_ENDPOINT) {
            rejectDeferred(null,[{status:409},"error","Initial station settings use the setup autosave."]);
            return;
        }
        activeRequest = $.ajax(requestOptions)
            .done(function (...args) {
                resolveDeferred(this, args);
            })
            .fail(function (jqXHR, textStatus, errorThrown) {
                if (textStatus === "abort") {
                    rejectDeferred(this, [jqXHR, textStatus, errorThrown]);
                    return;
                }
                if (endpoint === SETTINGS_ENDPOINT && ([401, 403, 412, 429].includes(jqXHR.status) ||
                    (guardedWrite && [400, 409].includes(jqXHR.status)) ||
                    (typeof jqXHR.responseJSON?.contract === 'string' &&
                     jqXHR.responseJSON.contract.startsWith('Wsprry-Control/')))) {
                    // Protected recovery is an authoritative host reply, not a
                    // proxy outage. Never replace it with a direct-port peer
                    // or an older settings view, including unknown versions.
                    rejectDeferred(this,[jqXHR,textStatus,errorThrown]);return;
                }

                if (guardedWrite && (hostEpoch !== window.ControllerMode?.verificationEpoch ||
                    targetEpoch !== window.SetupTargets?.selectionEpoch || operationEpoch !== window.FleetOperation?.selectionEpoch ||
                    window.ControllerMode?.blocked || window.ControllerMode?.active || window.ConfigurationRecovery?.active ||
                    window.PicoFirmwareSafety?.locked || (isConfigView() && window.SetupTargets?.localWritable === false) ||
                    (isOperationView() && typeof localOperationBlocked === "function" && localOperationBlocked()))) {
                    rejectDeferred(this, [jqXHR, textStatus, errorThrown]);
                    return;
                }
                if (!useFallback) {
                    const reason = jqXHR && typeof jqXHR.status === "number" && jqXHR.status > 0
                        ? `HTTP ${jqXHR.status}`
                        : (textStatus || "network error");
                    warnRestFallback(endpoint, reason);
                    warnRestFallbackAttempt(endpoint);
                    startRequest(fallbackOptions, true);
                    return;
                }

                const fallbackReason = jqXHR && typeof jqXHR.status === "number" && jqXHR.status > 0
                    ? `HTTP ${jqXHR.status}`
                    : (textStatus || "network error");
                warnRestFallbackFailure(endpoint, fallbackReason);
                rejectDeferred(this, [jqXHR, textStatus, errorThrown]);
            });
    }

    primaryOptions.url = endpoint.proxyUrl;
    fallbackOptions.url = endpoint.directUrl;
    startRequest(primaryOptions, false);

    const promise = deferred.promise();
    promise.abort = function (statusText) {
        if (activeRequest && typeof activeRequest.abort === "function") {
            activeRequest.abort(statusText);
        }

        return promise;
    };

    return promise;
}

function getJsonWithEndpointFallback(endpoint) {
    return ajaxWithEndpointFallback(endpoint, {
        type: "GET",
        dataType: "json",
        cache: false,
    });
}

function cloneFetchInit(init = {}) {
    const cloned = Object.assign({}, init);
    if (init.headers !== undefined) {
        cloned.headers = init.headers;
    }
    return cloned;
}

async function fetchWithEndpointFallback(endpoint, init = {}) {
    // Creation may probe hardware. Approval and encryption also mutate the
    // retained job. Never replay a support POST after a refusal or lost reply.
    if (init.method === "POST" && endpoint.name === SUPPORT_BUNDLES_ENDPOINT.name)
        return fetch(endpoint.proxyUrl, { ...init, mode: "same-origin", redirect: "error" });
    const primaryInit = cloneFetchInit(init);
    const fallbackInit = cloneFetchInit(init);

    try {
        const response = await fetch(endpoint.proxyUrl, primaryInit);
        if (response.ok) {
            return response;
        }

        warnRestFallback(endpoint, `HTTP ${response.status}`);
        warnRestFallbackAttempt(endpoint);
    } catch (error) {
        const reason =
            error && typeof error.message === "string" && error.message.trim() !== ""
                ? error.message.trim()
                : "network error";
        warnRestFallback(endpoint, reason);
        warnRestFallbackAttempt(endpoint);
    }

    try {
        const fallbackResponse = await fetch(endpoint.directUrl, fallbackInit);
        if (!fallbackResponse.ok) {
            warnRestFallbackFailure(endpoint, `HTTP ${fallbackResponse.status}`);
        }
        return fallbackResponse;
    } catch (error) {
        const reason =
            error && typeof error.message === "string" && error.message.trim() !== ""
                ? error.message.trim()
                : "network error";
        warnRestFallbackFailure(endpoint, reason);
        throw error;
    }
}

// Allow reloading data after communication interruption
let communicationInterrupted = false;
let reloadAfterReconnectPending = false;
let backendConnectedOnce = false;
let websocketConnectedOnce = false;
let backendCurrentlyConnected = false;
let websocketCurrentlyConnected = false;
let outageBannerArmed = false;
let pageUnloading = false;
let dismissedUiRefreshBuildId = null;
let uiBuildPollTimer = null;
let uiBuildVersionCheckRunning = false;
let uiRefreshPromptActive = false;
let uiConsistencyDiagnosticActive = false;
let pendingTestToneStopDisableAction = null;
let pendingTestToneStartRequest = false;
let unresolvedTestToneStartContext = null;
let pendingTestToneStartTimeoutHandle = null;
let pendingTestToneEndTimeoutHandle = null;
let testToneLifecycleState = TEST_TONE_LIFECYCLE.IDLE;
let testToneLatestRevision = -1;
let testToneLatestStatus = null;
let testToneCommittedDetails = "";
let testToneRequestSequence = 0;
let pendingTestToneEndRequestId = "";
const testToneClientIdentity = `${Date.now()}-${Math.random().toString(36).slice(2)}`;
function nextTestToneRequestId() { return `${testToneClientIdentity}-${++testToneRequestSequence}`; }
let testToneStartQuarantinedSocket = null;
let testToneStartQuarantinedConnectionGeneration = 0;
let retainingTestToneStartContextForResponse = false;
let currentRuntimeStatus = null;
let currentRuntimeConfigStatus = {
    mode: "",
    transmitEnabled: null
};
let currentTestToneConfigContext = {
    mode: "",
    configuredFrequencyHz: 0,
    wsprFrequencyValue: "",
    cwBaseFrequencyHz: 0
};
let currentTestToneSelection = invalidTestToneSelection(
    "Select a Test Tone frequency source."
);
let wsprBandDialFrequenciesHz = Object.create(null);
let wsprAudioOffsetHz = 0;
let wsprBandCatalogConnectionGeneration = 0;
let wsprBandCatalogRequestGeneration = 0;
// The backend catalog response has no correlation ID, so one catalog request is
// intentionally supported per WebSocket connection. Same-socket refresh needs
// protocol-level correlation before it can be made safe.
let wsprBandCatalogRequestedSockets = new WeakSet();
let wsprBandCatalogPendingRequest = null;
let wsprBandCatalogAuthorized = false;
let wsprBandCatalogStatusMessage = "WSPR band catalog unavailable. Test Tone Start is disabled.";
let runtimeStatusRefreshTimer = null;
let chromeOffsetSyncHandle = null;
let lastNavbarOffset = null;
let lastFooterOffset = null;
let websocketReconnectTimer = null;

// Websocket Creation
let ws;
const WS_RECONNECT = 5000; // Retry again every 5s

// Save the last time we sent a config to avoid reload messages on WebSockets
let lastSaveTimestamp = null;
// Keep track of any scheduled reloads
let pendingPopulateConfigTimeout = null;

function currentViewKey() {
    return typeof window.WSPRRYPI_VIEW === "string" ? window.WSPRRYPI_VIEW : "";
}

function isConfigView() {
    return currentViewKey() === "config";
}

function isOperationView() {
    return currentViewKey() === "operation";
}

function isRuntimeControlView() {
    const view = currentViewKey();
    return view === "config" || view === "operation";
}

// Semaphore for singleton data load
let populateConfigRunning = false;
let configReadFailed = false;
// Semaphore to pause processing (reboot or shutdown)
let systemPaused = false;

// For "are you sure?"
let pendingSystemAction = null;  // "reboot" or "shutdown"

const loggedConfigWarnings =
    window.loggedConfigWarnings ||
    (window.loggedConfigWarnings = new Set());

// Wait for page to load
window.addEventListener("beforeunload", () => {
    pageUnloading = true;
});

window.addEventListener("pagehide", () => {
    pageUnloading = true;
});

$(window).on("load", function () {
    bindActions();
    loadPage();
});

function closeFooterMetaPanel() {
    const footerMeta = document.querySelector("footer .footer-meta");
    if (!footerMeta) {
        return;
    }

    footerMeta.open = false;
}

function initFooterMetaPanelInteractions() {
    const footerMeta = document.querySelector("footer .footer-meta");
    if (!footerMeta) {
        return;
    }

    document.addEventListener("click", function (event) {
        if (!footerMeta.open) {
            return;
        }

        if (event.target instanceof Node && footerMeta.contains(event.target)) {
            return;
        }

        closeFooterMetaPanel();
    });

    document.addEventListener("keydown", function (event) {
        if (event.key !== "Escape" || !footerMeta.open) {
            return;
        }

        closeFooterMetaPanel();
    });
}

const configSchema = {
    Operation: {
        required: false,
        keys: {
            "Mode": { required: false, type: "string" },
            "Transmit": { required: false, type: "boolean" },
            "Transmit Backend": { required: false, type: "string" },
            "Enable on Boot": { required: false, type: "string" },
            "Use LED": { required: false, type: "boolean" },
            "LED Pin": { required: false, type: "number" },
            "Web Port": { required: false, type: "number" },
            "Socket Port": { required: false, type: "number" },
            "Use Shutdown": { required: false, type: "boolean" },
            "Shutdown Button": { required: false, type: "number" },
            "Use Amp": { required: false, type: "boolean" },
            "Amp Pin": { required: false, type: "number" },
            "Amp Pin Active High": { required: false, type: "boolean" }
        }
    },
    GPIO: {
        required: false,
        keys: {
            "Transmit Pin": { required: false, type: "number" },
            "Power Level": { required: false, type: "number" },
            "RP1 Drive mA": { required: false, type: "number" },
            "Use System Clock Frequency Estimate": { required: false, type: "boolean" },
            "Use Direct PPS Calibration": { required: false, type: "boolean" },
            "Frequency Residual PPM": { required: false, type: "number" },
            "Manual PPM": { required: false, type: "number" }
        }
    },
    Platform: {
        required: false,
        keys: {
            "Model": { required: false, type: "string" },
            "Raspberry Pi Generation": { required: false, type: "number" },
            "GPIO Clock Transmission Supported": { required: false, type: "boolean" },
            "GPIO Clock Transmission Error": { required: false, type: "string" },
            "RP1 GPIO Operator Visible": { required: false, type: "boolean" },
            "I2C Buses": { required: false, type: "array" },
            "I2C Bus Discovery Error": { required: false, type: "string" },
            "Si5351 Detected": { required: false, type: "boolean", unknownWhenAbsent: true },
            "Si5351 Detection Error": { required: false, type: "string" }
        }
    },
    Si5351: {
        required: false,
        keys: {
            "I2C Bus": { required: false, type: "number" },
            "Adapter Identity": { required: false, type: "string" },
            "I2C Address": { required: false, type: "string" },
            "Reference Frequency": { required: false, type: "number" },
            "Reference Source": { required: false, type: "string" },
            "Crystal Load Capacitance": { required: false, type: "number" },
            "TX Output": { required: false, type: "string" },
            "Power Level": { required: false, type: "number" }
        }
    },
    Calibration: {
        required: false,
        keys: {
            "PPM": { required: false, type: "number" }
        }
    },
    WSPR: {
        required: false,
        keys: {
            "Call Sign": { required: false, type: "string" },
            "Grid Square": { required: false, type: "string" },
            "TX Power": { required: false, type: "number" },
            "Frequency": { required: false, type: "string" },
            "Frequency Profile": { required: false, type: "string" },
            "Band Preferences": { required: false, type: "object" },
            "Planner Preference": { required: false, type: "string" },
            "Use Random Offset": { required: false, type: "boolean" }
        }
    },
    CW: {
        required: false,
        keys: {
            "Message": { required: false, type: "string" },
            "Base Frequency": { required: false, type: "number" },
            "Shift Hz": { required: false, type: "number" },
            "Dot Seconds": { required: false, type: "number" },
            "Start Minute": { required: false, type: "number" },
            "Start Second": { required: false, type: "number" },
            "Repeat Minutes": { required: false, type: "number" }
        }
    },
    "Band GPIO": {
        required: false,
        keys: {
            "2200m": { required: false, type: "object" },
            "630m": { required: false, type: "object" },
            "160m": { required: false, type: "object" },
            "80m": { required: false, type: "object" },
            "60m": { required: false, type: "object" },
            "40m": { required: false, type: "object" },
            "30m": { required: false, type: "object" },
            "8m": { required: false, type: "object" },
            "20m": { required: false, type: "object" },
            "17m": { required: false, type: "object" },
            "15m": { required: false, type: "object" },
            "12m": { required: false, type: "object" },
            "10m": { required: false, type: "object" },
            "6m": { required: false, type: "object" },
            "5m": { required: false, type: "object" },
            "4m": { required: false, type: "object" },
            "2m": { required: false, type: "object" },
            "1.25m": { required: false, type: "object" },
            "70cm": { required: false, type: "object" }
        }
    }
};

function logConfigWarningOnce(message) {
    if (loggedConfigWarnings.has(message)) return;
    loggedConfigWarnings.add(message);
    debugConsole("warn", message);
}

function loadPage() {
    initThemeToggle();
    scheduleChromeOffsetSync();
    hideConnectionAlert();
    setConnectionState("disconnected");
    updateClocks();
    initUiBuildChangePolling();
    let transmitterStarted = false;
    function syncHostConnection() {
        if (!window.ControllerMode || window.ControllerMode.available) initPersistedTabState();
        if (!window.ControllerMode || window.ControllerMode.transmitter) {
            if (!transmitterStarted) {
                transmitterStarted = true;
                if (typeof initLogStream === "function") initLogStream();
            }
            if (!websocketCurrentlyConnected) connectWebSocket(WEBSOCKET_ENDPOINT, WS_RECONNECT);
            if (!backendCurrentlyConnected) populateConfig();
            return;
        }
        if (isRuntimeControlView() && websocketCurrentlyConnected && !window.ControllerMode.active) setConnectionState("connected");
        if (isRuntimeControlView() && !window.ControllerMode.transmitterInterrupted) {
            backendCurrentlyConnected = false;
            window.SetupTargets?.invalidateLocal?.();
        }
        if (!window.ControllerMode.active) return;
        backendCurrentlyConnected = window.ControllerMode.available;
        backendConnectedOnce ||= backendCurrentlyConnected;
        setConnectionState(backendCurrentlyConnected ? "connected" : "disconnected");
        syncConnectionAlert();
        if (backendCurrentlyConnected) updateWsprryPiVersion();
    }
    if (window.ControllerMode) window.addEventListener("wsprry-host-status", syncHostConnection, isRuntimeControlView());
    syncHostConnection();
}

// Verify a requested refresh before polling for later installed-UI changes.
checkUiRefreshConvergence();

// Start UI build polling from global script initialization as soon as site.js
// runs. The shared modal markup is already present before this script is
// included, and initUiBuildChangePolling() guards against duplicate intervals.
initUiBuildChangePolling();

function getPersistedTabStorageKey(tabList) {
    if (!(tabList instanceof Element)) {
        return "";
    }

    const pageKey =
        typeof window.currentPage === "string" && window.currentPage
            ? window.currentPage
            : "unknown";
    const tabListKey = tabList.id || tabList.getAttribute("aria-label") || "tabs";
    return `${TAB_STATE_STORAGE_PREFIX}:${pageKey}:${tabListKey}`;
}

function getPersistedTabUrlParamKey(tabList) {
    if (!(tabList instanceof Element)) {
        return "";
    }

    const configuredKey = tabList.dataset.persistTabQueryParam;
    if (typeof configuredKey === "string" && configuredKey.trim()) {
        return configuredKey.trim();
    }

    const tabListKey = tabList.id || tabList.getAttribute("aria-label") || "";
    if (!tabListKey) {
        return "";
    }

    return `tab_${tabListKey.replace(/[^A-Za-z0-9_-]+/g, "_")}`;
}

function getPersistedTabRestoreScope(tabList) {
    if (!(tabList instanceof Element)) {
        return "always";
    }

    const scope = tabList.dataset.persistTabStateScope;
    return typeof scope === "string" && scope.trim() ? scope.trim() : "always";
}

function getNavigationType() {
    try {
        const entries = window.performance?.getEntriesByType?.("navigation");
        if (Array.isArray(entries) && entries.length > 0) {
            return typeof entries[0].type === "string" ? entries[0].type : "";
        }
    } catch {
    }

    try {
        if (window.performance?.navigation) {
            switch (window.performance.navigation.type) {
                case window.performance.navigation.TYPE_RELOAD:
                    return "reload";
                case window.performance.navigation.TYPE_BACK_FORWARD:
                    return "back_forward";
                default:
                    return "navigate";
            }
        }
    } catch {
    }

    return "";
}

function shouldRestorePersistedTabState(tabList) {
    const scope = getPersistedTabRestoreScope(tabList);
    if (scope !== "reload") {
        return true;
    }

    return getNavigationType() === "reload";
}

function getDefaultTabSelector(tabList) {
    if (!(tabList instanceof Element)) {
        return "";
    }

    const defaultTrigger = tabList.querySelector('[data-bs-toggle="tab"]');

    return getPersistedTabSelector(defaultTrigger);
}

function clearPersistedTabState(tabList) {
    const storageKey = getPersistedTabStorageKey(tabList);
    if (!storageKey) {
        return;
    }

    try {
        window.localStorage.removeItem(storageKey);
    } catch {
    }
}

function clearPersistedTabUrlState(tabList) {
    const queryParamKey = getPersistedTabUrlParamKey(tabList);
    if (!queryParamKey) {
        return;
    }

    try {
        const url = new URL(window.location.href);
        if (!url.searchParams.has(queryParamKey)) {
            return;
        }
        url.searchParams.delete(queryParamKey);
        window.history.replaceState(window.history.state, "", url.toString());
    } catch {
    }
}

function getPersistedTabSelector(trigger) {
    if (!(trigger instanceof Element)) {
        return "";
    }

    const target = trigger.getAttribute("data-bs-target");
    if (typeof target === "string" && target.trim()) {
        return target.trim();
    }

    const href = trigger.getAttribute("href");
    if (typeof href === "string" && href.startsWith("#")) {
        return href.trim();
    }

    return "";
}

function getPersistedTabSelectorFromUrl(tabList) {
    const queryParamKey = getPersistedTabUrlParamKey(tabList);
    if (!queryParamKey) {
        return "";
    }

    try {
        const url = new URL(window.location.href);
        return url.searchParams.get(queryParamKey) || "";
    } catch {
        return "";
    }
}

function persistTabSelectorInUrl(tabList, selector) {
    const queryParamKey = getPersistedTabUrlParamKey(tabList);
    if (!queryParamKey) {
        return;
    }

    try {
        const url = new URL(window.location.href);
        const defaultSelector = getDefaultTabSelector(tabList);
        if (!selector || (defaultSelector && selector === defaultSelector)) {
            url.searchParams.delete(queryParamKey);
        } else {
            url.searchParams.set(queryParamKey, selector);
        }
        window.history.replaceState(window.history.state, "", url.toString());
    } catch {
    }
}

function findTabTriggerBySelector(tabList, selector) {
    if (!(tabList instanceof Element) || typeof selector !== "string" || !selector.trim()) {
        return null;
    }

    const normalizedSelector = selector.trim();
    // URL/storage values name literal targets; never parse them as CSS.
    const trigger = Array.from(tabList.querySelectorAll('[data-bs-toggle="tab"]'))
        .find((candidate) => getPersistedTabSelector(candidate) === normalizedSelector);
    return trigger && !trigger.disabled && !trigger.closest("[hidden]") ? trigger : null;
}

function restorePersistedTabState(tabList) {
    if (!(tabList instanceof Element)) {
        return;
    }

    const urlSelector = getPersistedTabSelectorFromUrl(tabList);
    if (urlSelector) {
        const urlTrigger = findTabTriggerBySelector(tabList, urlSelector);
        if (urlTrigger) {
            const tabInstance = bootstrap.Tab.getOrCreateInstance(urlTrigger);
            tabInstance.show();
            return;
        }

        clearPersistedTabUrlState(tabList);
    }

    if (!shouldRestorePersistedTabState(tabList)) {
        clearPersistedTabState(tabList);
        return;
    }

    const storageKey = getPersistedTabStorageKey(tabList);
    if (!storageKey) {
        return;
    }

    let storedSelector = "";
    try {
        storedSelector = window.localStorage.getItem(storageKey) || "";
    } catch {
        storedSelector = "";
    }

    if (!storedSelector) {
        return;
    }

    const trigger = findTabTriggerBySelector(tabList, storedSelector);
    if (!trigger) {
        try {
            window.localStorage.removeItem(storageKey);
        } catch {
        }
        return;
    }

    const tabInstance = bootstrap.Tab.getOrCreateInstance(trigger);
    tabInstance.show();
}

function initPersistedTabState() {
    document
        .querySelectorAll('[data-persist-tab-state="true"]')
        .forEach((tabList) => {
            if (tabList.dataset.persistTabStateInitialized === "true") {
                return;
            }

            tabList.dataset.persistTabStateInitialized = "true";
            tabList.addEventListener("shown.bs.tab", (event) => {
                const trigger = event.target;
                const selector = getPersistedTabSelector(trigger);
                const storageKey = getPersistedTabStorageKey(tabList);

                persistTabSelectorInUrl(tabList, selector);

                if (!selector || !storageKey) {
                    return;
                }

                try {
                    window.localStorage.setItem(storageKey, selector);
                } catch {
                }
            });

            restorePersistedTabState(tabList);
        });
}

// Called after populateConfig() runs
function pageLoaded() {
    // Update items with callsign
    updateCallsign();

    // Verification already read the version document on these pages.
    updateWsprryPiVersion(isRuntimeControlView() ? window.ControllerMode?.versionForDisplay : null);

    //
    // Per-Page Loaded Actions
    //

    // If fetchSPots() exists (on view_spots.php) then run it
    if (typeof fetchSpots === "function") {
        fetchSpots();
    }
}

function bindActions() {
    initFooterMetaPanelInteractions();
    initUpdateCheckControls();

    // Tooltips only hover (no focus), so clicking into inputs still works
    $('[data-bs-toggle="tooltip"]').tooltip({
        trigger: "hover",
    });
    // Reset tooltips on buttons/switch clicks
    $(document).on(
        "click",
        'a[data-bs-toggle="tooltip"], button[data-bs-toggle="tooltip"]',
        resetToolTips
    );

    // Bind the theme toggle
    $("#themeToggle").on("click", clickThemeToggle);

    const navbar = document.getElementById("mainNavbar");
    const mainNav = document.getElementById("mainNav");
    if (navbar && mainNav) {
        mainNav.addEventListener("shown.bs.collapse", scheduleChromeOffsetSync);
        mainNav.addEventListener("hidden.bs.collapse", scheduleChromeOffsetSync);
    }
    window.addEventListener("resize", scheduleChromeOffsetSync, { passive: true });

    // Grab the modal element and its Bootstrap instance
    const systemModalEl = document.getElementById("systemModal");
    const systemModal = new bootstrap.Modal(systemModalEl, {
        backdrop: "static",
        keyboard: false,
    });

    // Confirm shutdown/reboot
    const confirmModalEl = document.getElementById('confirmModal');
    // create/get the Bootstrap modal instance:
    const confirmModal = new bootstrap.Modal(confirmModalEl, {
        backdrop: 'static',
        keyboard: false
    });
    $('#rebootButton').off('click').on('click', () => {
        openConfirmModal('reboot', confirmModal);
    });
    $('#shutdownButton').off('click').on('click', () => {
        openConfirmModal('shutdown', confirmModal);
    });

    // Hook the Reload button
    $("#systemModal").on("click", ".reload-btn", () => {
        location.reload();
    });

    // Clean up on Exit / X (just unpause, do NOT reload)
    systemModalEl.addEventListener("hidden.bs.modal", () => {
        systemPaused = false;
    });

    //
    // Per-Page Bind Actions
    //

    // Config page bindings
    if (typeof bindIndexActions === "function") {
        bindIndexActions();
    }

    if (typeof bindOperationActions === "function") {
        bindOperationActions();
    }

    // Log viewer bindings
    if (typeof bindLogViewActions === "function") {
        bindLogViewActions();
    }

    // Spot viewer bindings
    if (typeof bindViewSpotsActions === "function") {
        bindViewSpotsActions();
    }
}

function syncFixedChromeOffsets() {
    const root = document.documentElement;
    const navbar = document.getElementById("mainNavbar");
    const footer = document.querySelector("footer.fixed-bottom");

    if (navbar) {
        const navbarOffset = Math.ceil(navbar.getBoundingClientRect().height);
        if (navbarOffset !== lastNavbarOffset) {
            root.style.setProperty("--navbar-offset", `${navbarOffset}px`);
            lastNavbarOffset = navbarOffset;
        }
    }

    if (footer) {
        const footerOffset = Math.ceil(footer.getBoundingClientRect().height);
        if (footerOffset !== lastFooterOffset) {
            root.style.setProperty("--footer-offset", `${footerOffset}px`);
            lastFooterOffset = footerOffset;
        }
    }
}

function scheduleChromeOffsetSync() {
    if (chromeOffsetSyncHandle !== null) return;

    chromeOffsetSyncHandle = window.requestAnimationFrame(() => {
        chromeOffsetSyncHandle = null;
        syncFixedChromeOffsets();
    });
}

function normalizeThemePreference(value) {
    return value === "dark" ? "dark" : "light";
}

function readThemePreference() {
    try {
        const stored = localStorage.getItem("theme");
        if (stored === "light" || stored === "dark") {
            return stored;
        }
        if (stored !== null) {
            localStorage.removeItem("theme");
        }
    } catch (error) {
        // Storage can fail in private browsing or locked-down appliance browsers.
    }

    return "light";
}

function writeThemePreference(theme) {
    try {
        localStorage.setItem("theme", normalizeThemePreference(theme));
    } catch (error) {
        // Theme still applies for this page even if persistence is unavailable.
    }
}

function applyThemePreference(theme) {
    const normalizedTheme = normalizeThemePreference(theme);
    const isDark = normalizedTheme === "dark";

    $("#themeToggle").prop("checked", isDark);
    document.documentElement.setAttribute("data-bs-theme", normalizedTheme);
    updateLabel(isDark);
}

// Initialize on page load: read saved theme, set switch & label
function initThemeToggle() {
    applyThemePreference(readThemePreference());
}

// Update the theme toggle label
function updateLabel(isDark) {
    $("#themeToggleLabel").text(isDark ? "Dark" : "Light");
}

// Handler for clicking the theme toggle
function clickThemeToggle() {
    const newTheme = this.checked ? "dark" : "light";
    applyThemePreference(newTheme);
    writeThemePreference(newTheme);
}

// Helper to parse a true bool
function parseBool(val, fallback = false) {
    if (val === undefined || val === null) return fallback;
    if (typeof val === "boolean") return val;
    if (typeof val === "string") return val.toLowerCase() === "true";
    return fallback;
}

// function getConfigSection(obj, key) {
//     if (!obj || typeof obj !== "object") return {};
//     return obj[key] && typeof obj[key] === "object" ? obj[key] : {};
// }

// function getConfigValue(section, key, fallback) {
//     if (!section || typeof section !== "object") return fallback;
//     return section[key] !== undefined ? section[key] : fallback;
// }

function showLoadAlert() {
    const container = document.querySelector(".card-body");
    if (!container) return;

    const alert = document.createElement("div");
    alert.className = "alert alert-warning";
    alert.innerText =
        "Warning: Failed to fully load configuration. Defaults are in use.";

    container.prepend(alert);
}

function recoverFromPopulateConfigFailure() {
    document.querySelectorAll("input, select, button").forEach(el => {
        el.disabled = false;
    });
}

function configTypeMatches(value, expectedType) {
    if (value === undefined || value === null) return true;

    if (expectedType === "array") return Array.isArray(value);

    if (expectedType === "number") {
        if (typeof value === "number") {
            return !Number.isNaN(value);
        }

        if (typeof value === "string") {
            const trimmed = value.trim();
            if (trimmed === "") return false;
            return !Number.isNaN(Number(trimmed));
        }

        return false;
    }

    if (expectedType === "boolean") {
        return (
            typeof value === "boolean" ||
            value === "true" ||
            value === "false" ||
            value === "1" ||
            value === "0" ||
            value === 1 ||
            value === 0
        );
    }

    if (expectedType === "string") {
        return typeof value === "string";
    }

    return true;
}

function getConfigSection(configJson, name) {
    const section = configJson[name];

    if (section === undefined || section === null) {
        logConfigWarningOnce(
            'Config section "' + name + '" not found. Using defaults.'
        );
        return {};
    }

    if (typeof section !== "object" || Array.isArray(section)) {
        logConfigWarningOnce(
            'Config section "' + name + '" is not an object. Using defaults.'
        );
        return {};
    }

    return section;
}

function getConfigValue(section, sectionName, key, fallback) {
    if (!section || typeof section !== "object") {
        logConfigWarningOnce(
            'Config section "' +
            sectionName +
            '" unavailable while reading "' +
            key +
            '". Using default.'
        );
        return fallback;
    }

    const value = section[key];

    if (value === undefined || value === null) {
        logConfigWarningOnce(
            'Config key "' +
            sectionName +
            "." +
            key +
            '" missing. Using default.'
        );
        return fallback;
    }

    return value;
}

function hasConfigValue(section, key) {
    return !!(
        section &&
        typeof section === "object" &&
        section[key] !== undefined &&
        section[key] !== null
    );
}

function getConfigIntValue(section, sectionName, key, fallback) {
    const rawValue = getConfigValue(section, sectionName, key, fallback);
    const value = parseInt(rawValue, 10);

    if (Number.isNaN(value)) {
        logConfigWarningOnce(
            'Config key "' +
            sectionName +
            "." +
            key +
            '" is not a valid integer. Using default.'
        );
        return fallback;
    }

    return value;
}

function getConfigFloatValue(section, sectionName, key, fallback) {
    const rawValue = getConfigValue(section, sectionName, key, fallback);
    const value = parseFloat(rawValue);

    if (Number.isNaN(value)) {
        logConfigWarningOnce(
            'Config key "' +
            sectionName +
            "." +
            key +
            '" is not a valid number. Using default.'
        );
        return fallback;
    }

    return value;
}

function isSubnormalPpm(value) {
    return Number.isFinite(value) && value !== 0 && Math.abs(value) < 2 ** -1022;
}

function markSubnormalGpioManualPpm(field, savedValue) {
    const error = document.getElementById("gpio-manual-ppm-error");
    field.value = "";
    field.dataset.invalidSubnormalPpm = "true";
    field.setCustomValidity("Enter 0 or a measured Fallback PPM value.");
    if (typeof setFieldValidationState === "function") {
        setFieldValidationState(field, false);
    }
    if (error) {
        error.textContent = savedValue
            ? "The saved Fallback PPM is too small to use. Enter 0 or a measured value to repair it."
            : "Fallback PPM is too small to use. Enter 0 or a measured value.";
        error.hidden = false;
    }
}

function clearSubnormalGpioManualPpm(field) {
    const wasSubnormal = field.dataset.invalidSubnormalPpm === "true";
    delete field.dataset.invalidSubnormalPpm;
    field.setCustomValidity("");
    if (wasSubnormal && typeof clearFieldValidationState === "function") {
        clearFieldValidationState(field);
    }
    const error = document.getElementById("gpio-manual-ppm-error");
    if (error) {
        error.textContent = "";
        error.hidden = true;
    }
}

function populateGpioManualPpm(value) {
    const field = document.getElementById("gpio_manual_ppm");
    if (!field) return;
    if (isSubnormalPpm(Number(value))) {
        markSubnormalGpioManualPpm(field, true);
    } else {
        field.value = String(value);
        clearSubnormalGpioManualPpm(field);
    }
    $(field).trigger("change");
    if (typeof syncBackendPanelVisibility === "function") {
        syncBackendPanelVisibility();
    }
}

function getConfigTimingValue(section, sectionName, key, fallback) {
    const rawValue = getConfigValue(section, sectionName, key, fallback);
    return typeof rawValue === "number" ? rawValue : Number(String(rawValue).trim());
}

function getConfigBoolValue(section, sectionName, key, fallback) {
    const rawValue = getConfigValue(section, sectionName, key, fallback);

    if (
        rawValue === true ||
        rawValue === false ||
        rawValue === "true" ||
        rawValue === "false" ||
        rawValue === "1" ||
        rawValue === "0" ||
        rawValue === 1 ||
        rawValue === 0
    ) {
        return rawValue === true || rawValue === "true" || rawValue === 1 || rawValue === "1";
    }

    logConfigWarningOnce(
        'Config key "' +
        sectionName +
        "." +
        key +
        '" is not a valid boolean. Using default.'
    );
    return fallback;
}

function validateConfigSchema(json, schema) {
    Object.keys(schema).forEach(function (sectionName) {
        const sectionRule = schema[sectionName];
        const section = json[sectionName];
        if (sectionRule.disabled) return; // Return early if section is disabled

        if (section === undefined || section === null) {
            if (sectionRule.required) {
                logConfigWarningOnce(
                    'Missing required config section "' + sectionName + '".'
                );
            } else {
                logConfigWarningOnce(
                    'Missing optional config section "' +
                    sectionName +
                    '". Defaults will be used.'
                );
            }
            return;
        }

        if (typeof section !== "object" || Array.isArray(section)) {
            logConfigWarningOnce(
                'Invalid config section "' +
                sectionName +
                '". Expected object. Defaults will be used.'
            );
            return;
        }

        Object.keys(sectionRule.keys).forEach(function (keyName) {
            const keyRule = sectionRule.keys[keyName];
            const value = section[keyName];

            if (value === undefined || value === null) {
                if (keyRule.required) {
                    logConfigWarningOnce(
                        'Missing required config key "' +
                        sectionName +
                        "." +
                        keyName +
                        '".'
                    );
                } else if (!keyRule.unknownWhenAbsent) {
                    logConfigWarningOnce(
                        'Missing optional config key "' +
                        sectionName +
                        "." +
                        keyName +
                        '". Default will be used.'
                    );
                }
                return;
            }

            if (!configTypeMatches(value, keyRule.type)) {
                logConfigWarningOnce(
                    'Invalid type for config key "' +
                    sectionName +
                    "." +
                    keyName +
                    '". Expected ' +
                    keyRule.type +
                    ". Default may be used."
                );
            }
        });
    });
}

/**
 * Reload all UI data after communication is restored.
 */
function reloadAllData() {
    debugConsole("debug", "Reloading all UI data after communication recovery.");

    populateConfig(() => {
        if (typeof fetchSpots === "function") {
            fetchSpots();
        }

        if (typeof getTxState === "function") {
            getTxState();
        }
    });
}

function pageHasConnectionAlert() {
    return document.getElementById("connection-alert") !== null;
}

function showConnectionAlert() {
    if (!pageHasConnectionAlert()) {
        return;
    }

    const alertElement = document.getElementById("connection-alert");
    alertElement.hidden = false;
    alertElement.classList.add("show");
}

function hideConnectionAlert() {
    if (!pageHasConnectionAlert()) {
        return;
    }

    const alertElement = document.getElementById("connection-alert");
    alertElement.classList.remove("show");
    alertElement.hidden = true;
}

function shouldShowBackendLossStatus() {
    return pageHasConnectionAlert() && outageBannerArmed && !pageUnloading;
}

function shouldShowWebSocketLossStatus() {
    return pageHasConnectionAlert() && outageBannerArmed && !pageUnloading;
}

function armOutageBannerIfReady() {
    if (backendConnectedOnce && websocketConnectedOnce) {
        outageBannerArmed = true;
    }
}

function clearPendingPopulateConfigRetry() {
    if (pendingPopulateConfigTimeout) {
        clearTimeout(pendingPopulateConfigTimeout);
        pendingPopulateConfigTimeout = null;
    }
}

function schedulePopulateConfigRetry(callback = null, delayMs = 10000) {
    clearPendingPopulateConfigRetry();
    pendingPopulateConfigTimeout = setTimeout(
        function () {
            pendingPopulateConfigTimeout = null;
            populateConfig(callback);
        },
        delayMs
    );
}

function clearWebSocketReconnectTimer() {
    if (websocketReconnectTimer) {
        clearTimeout(websocketReconnectTimer);
        websocketReconnectTimer = null;
    }
}

function syncConnectionAlert() {
    if ((!backendCurrentlyConnected || !websocketCurrentlyConnected) &&
        typeof updateOperationStatusSummary === "function") {
        updateOperationStatusSummary(currentRuntimeStatus);
    }
    if (!outageBannerArmed || pageUnloading) {
        hideConnectionAlert();
        return;
    }

    if (backendCurrentlyConnected && websocketCurrentlyConnected) {
        hideConnectionAlert();
        return;
    }

    showConnectionAlert();
}

function configLoadFailureMessage() {
    if (navigator.onLine === false) {
        return "This browser is offline. Runtime controls are temporarily read-only until the controller can be reached again.";
    }

    return "The controller is temporarily unavailable. Last known values remain visible, and hardware controls are read-only while the page retries.";
}

function setConfigLoadFailureState() {
    window.ConfigurationRecovery?.readFailed?.();
    configReadFailed = true;
    if (isOperationView()) updateOperationStatusSummary(currentRuntimeStatus);
    if (!isRuntimeControlView()) {
        return;
    }

    if (typeof finishOperationRetryFeedback === "function") {
        finishOperationRetryFeedback();
    }

    const message = configLoadFailureMessage();
    if (typeof showBackendStatus === "function") {
        showBackendStatus(message, "warning", "backend");
    }
    const autosaveIsNetworkPaused =
        typeof isConfigAutosaveNetworkPaused === "function" &&
        isConfigAutosaveNetworkPaused();
    if (
        isConfigView() &&
        !autosaveIsNetworkPaused &&
        typeof setConfigSaveStatus === "function"
    ) {
        setConfigSaveStatus("load-error", "Controller unavailable", message);
    }
}

function clearConfigLoadFailureState() {
    configReadFailed = false;
    if (!isRuntimeControlView()) {
        return;
    }

    if (typeof finishOperationRetryFeedback === "function") {
        finishOperationRetryFeedback();
    }

    if (typeof clearBackendStatus === "function") {
        clearBackendStatus("backend");
    }

    const node = document.getElementById("configSaveStatus");
    if (
        isConfigView() &&
        node &&
        node.dataset &&
        node.dataset.state === "load-error" &&
        typeof setConfigSaveStatus === "function"
    ) {
        setConfigSaveStatus("", "", "");
    }
}

// Data Load
function createOperationConfigSnapshot({
    mode,
    transmit,
    transmitBackend,
    enableOnBoot,
    callsign,
    gridsquare,
    wsprFrequencyValue,
    cwBaseFrequencyHz,
    cwOffsetHz,
}) {
    return {
        mode,
        transmit,
        transmitBackend,
        enableOnBoot,
        callsign,
        gridsquare,
        wsprFrequencyHz: parseConfiguredWsprFrequencyHz(wsprFrequencyValue),
        cwBaseFrequencyHz,
        cwOffsetHz,
    };
}

let legacyDriveIdentityEpoch = 0;

function invalidateLegacyDriveIdentity() {
    ++legacyDriveIdentityEpoch;
    if (window.WSPRRYPI_PLATFORM) {
        window.WSPRRYPI_PLATFORM.legacyDriveIdentityCurrent = false;
    }
    if (isConfigView()) renderGpioPowerLabel();
}

// Only an admitted recovery GET can supply a draft. The ordinary settings
// route may report a hold that began after the readiness observation.
function readSettingsForDisplay() {
    const result = $.Deferred();
    const base = PATHS.sharedApiPath || APP_BASE_PATH + "/api/control/v1";
    let readiness;
    async function readHost(path, family) {
        const response = await fetch(base + "/host/" + path, {
            mode: "same-origin", credentials: "same-origin", cache: "no-store", redirect: "error", signal: AbortSignal.timeout(10000)
        });
        if (path === "readiness" && response.status === 404) return null;
        const value = await window.ConfigurationRecoveryClient.readControllerDocument(response, family);
        return {value, headers: response.headers};
    }
    function failed(error) {
        result.reject({status: error.status || 0}, "error", error);
    }
    async function recovery() {
        const reply = await readHost("configuration-recovery", "configuration-recovery");
        const binding = reply.value.binding;
        function verifyBinding(status) {
            if (binding && status && (binding.device_id !== status.device_id || binding.boot_id !== status.boot_id))
                throw new Error("Host changed during recovery read");
        }
        if (reply.value.validation === "initialization" && (!readiness || readiness.state === "ready")) {
            const latest = await readHost("readiness", "host-readiness");
            if (!latest || latest.value.role !== "transmitter") throw new Error("Host readiness unavailable");
            readiness = latest.value;
        }
        verifyBinding(readiness);
        if (reply.value.validation === "initialization" && reply.value.writable &&
            (!binding || !readiness.recovery_editable || readiness.state !== "configuration_recovery"))
            throw new Error("Initial setup authority changed");
        let recoveryState;
        if (binding && !reply.value.writable && reply.value.validation === "unvalidated") {
            // Starting, output recovery, and ready can all yield this read-only document.
            // Resolve the state before replacing the form or starting a reload timer.
            const current = await readHost("readiness", "host-readiness");
            if (!current) throw new Error("Host readiness unavailable");
            verifyBinding(current.value);
            if (current.value.state === "ready") {
                ordinary(false);
                return;
            }
            recoveryState = current.value.state;
        }
        result.resolve(reply.value, "success", null, reply.headers, recoveryState);
    }
    function ordinary(followHold = true) {
        getJsonWithEndpointFallback(SETTINGS_ENDPOINT)
            .done((data, status, xhr) => result.resolve(data, status, xhr, null, readiness))
            .fail((xhr, ...rest) => {
                if (followHold && xhr.status === 409 && window.WsprryControl?.validControllerDocument(xhr.responseJSON, "target-error") &&
                    xhr.responseJSON.error.code === "recovery_required") {
                    recovery().catch(failed);
                } else result.reject(xhr, ...rest);
            });
    }
    if (isConfigView() || currentViewKey() === "maintenance") {
        readHost("readiness", "host-readiness").then(reply => {
            readiness = reply?.value;
            if (readiness && readiness.role === "transmitter" && readiness.state !== "ready") return recovery();
            ordinary();
        }).catch(failed);
    } else ordinary();
    return result.promise();
}

function populateConfig(callback = null) {
    if (window.ControllerMode && !window.ControllerMode.transmitter) return;
    if (populateConfigRunning) return;
    populateConfigRunning = true;
    const requestHostEpoch = window.ControllerMode?.verificationEpoch;
    const requestIdentityEpoch = legacyDriveIdentityEpoch;
    const requestedRevision = window.DeviceCatalogUi?.hostRevision;
    const solarRefresh = window.SchedulingEditor?.hostRefresh;
    let refreshIdentity = false;

    function hostCanApplyResponse() {
        if (!window.ControllerMode ||
            (window.ControllerMode.transmitter && requestHostEpoch === window.ControllerMode.verificationEpoch)) return true;
        // The next verified connection must finish this requested settings read.
        backendCurrentlyConnected = false;
        return false;
    }

    readSettingsForDisplay()
        .done(function (configJson, textStatus, xhr, recoveryHeaders, recoveryState) {
            if (!hostCanApplyResponse()) return;
            if (recoveryHeaders) {
                invalidateLegacyDriveIdentity();
                window.ConfigurationRecovery.accept(configJson, recoveryHeaders.get("X-WsprryPi-Onboard-Output"),
                    recoveryHeaders.get("X-WsprryPi-Si5351-Build"), recoveryState, recoveryHeaders.get("X-WsprryPi-Board"));
                backendCurrentlyConnected = true;
                backendConnectedOnce = true;
                clearPendingPopulateConfigRetry();clearConfigLoadFailureState();syncConnectionAlert();pageLoaded();
                if (typeof callback === "function") callback();
                return;
            }
            if (window.ConfigurationRecovery?.normalResponse(recoveryState)) {
                invalidateLegacyDriveIdentity();
                return;
            }
            refreshIdentity = requestIdentityEpoch !== legacyDriveIdentityEpoch;
            if (refreshIdentity) return;
            try {
                if (!configJson || typeof configJson !== "object") {
                    throw new Error("Invalid JSON data received.");
                }

                backendCurrentlyConnected = true;
                backendConnectedOnce = true;
                armOutageBannerIfReady();
                syncConnectionAlert();
                clearConfigLoadFailureState();
                clearPendingPopulateConfigRetry();

                validateConfigSchema(configJson, configSchema);
                // A draft and its conditional-write baseline must move together.
                if (isConfigView() && (window.SetupTargets?.retainingLocalDraft ||
                    window.localConfigRefreshWouldLoseEdit?.() ||
                    requestedRevision !== window.DeviceCatalogUi?.hostRevision)) {
                    pageLoaded();
                    if (typeof callback === "function") callback();
                    return;
                }
                const tag = xhr?.getResponseHeader?.("ETag");
                if (solarRefresh !== window.SchedulingEditor?.hostRefresh) return;
                if (solarRefresh && !tag) throw new Error("Missing station settings revision after Solar save.");
                window.DeviceCatalogUi?.setHostRevision(tag);

                const operation = getConfigSection(configJson, "Operation");
                const gpio = getConfigSection(configJson, "GPIO");
                const calibration = getConfigSection(configJson, "Calibration");
                const si5351 = getConfigSection(configJson, "Si5351");
                const wspr = getConfigSection(configJson, "WSPR");
                const cw = getConfigSection(configJson, "CW");
                const bandGpio = getConfigSection(configJson, "Band GPIO");
                const platform = getConfigSection(configJson, "Platform");

                window.WSPRRYPI_PLATFORM = {
                    hostReadiness: recoveryState,
                    model: getConfigValue(platform, "Platform", "Model", ""),
                    raspberryPiGeneration: Number.isInteger(platform["Raspberry Pi Generation"])
                        ? platform["Raspberry Pi Generation"] : -1,
                    gpioClockTransmissionSupported: platform["GPIO Clock Transmission Supported"] === true,
                    gpioClockTransmissionError: getConfigValue(
                        platform,
                        "Platform",
                        "GPIO Clock Transmission Error",
                        ""
                    ),
                    rp1GpioOperatorVisible: platform["RP1 GPIO Operator Visible"] === true,
                    si5351Transport: platform["Si5351 Transport"],
                    si5351Adapters: platform["Si5351 Adapters"],
                    si5351AdapterDiscoveryError: platform["Si5351 Adapter Discovery Error"],
                    i2cBuses: Array.isArray(platform["I2C Buses"]) ? platform["I2C Buses"] : null,
                    i2cBusDiscoveryError: String(platform["I2C Bus Discovery Error"] || ""),
                    si5351AddressBus: getConfigIntValue(
                        platform, "Platform", "Si5351 Address Bus", -1
                    ),
                    si5351Addresses: Array.isArray(platform["Si5351 Addresses"])
                        ? platform["Si5351 Addresses"] : null,
                    si5351AddressDiscoveryError: String(
                        platform["Si5351 Address Discovery Error"] || ""
                    ),
                    si5351Detected: hasConfigValue(platform, "Si5351 Detected") ? getConfigBoolValue(
                        platform,
                        "Platform",
                        "Si5351 Detected",
                        null
                    ) : null,
                    si5351DetectionError: getConfigValue(
                        platform,
                        "Platform",
                        "Si5351 Detection Error",
                        ""
                    )
                };

                updateMachinePowerCapabilities({reboot: platform["Machine Reboot Supported"],
                    power_off: platform["Machine Power Off Supported"]});

                let mode = getConfigValue(operation, "Operation", "Mode", "WSPR");
                if (!["WSPR", "QRSS", "FSKCW", "DFCW"].includes(mode)) {
                    mode = "WSPR";
                }

                let plannerPreference = getConfigValue(
                    wspr,
                    "WSPR",
                    "Planner Preference",
                    "auto"
                );
                if (
                    plannerPreference !== "auto" &&
                    plannerPreference !== "prefer_paired" &&
                    plannerPreference !== "require_paired"
                ) {
                    plannerPreference = "auto";
                }

                let frequencyProfile = getConfigValue(
                    wspr,
                    "WSPR",
                    "Frequency Profile",
                    "existing_common"
                );
                if (!["existing_common", "wrc15"].includes(frequencyProfile)) {
                    frequencyProfile = "existing_common";
                }
                const bandPreferencesValue = getConfigValue(
                    wspr, "WSPR", "Band Preferences", {}
                );
                currentWsprBandPreferences = bandPreferencesValue &&
                    typeof bandPreferencesValue === "object" &&
                    !Array.isArray(bandPreferencesValue)
                    ? { ...bandPreferencesValue }
                    : {};
                let transmit = getConfigBoolValue(
                    operation,
                    "Operation",
                    "Transmit",
                    isOperationView() ? null : false
                );
                let transmitBackend = String(
                    getConfigValue(
                        operation,
                        "Operation",
                        "Transmit Backend",
                        "gpio"
                    ) || "gpio"
                ).toLowerCase();
                if (!["gpio", "rp1-gpclk", "si5351"].includes(transmitBackend)) {
                    throw new Error("The saved settings select an unsupported transmitter backend.");
                }
                // On Pi 5 the server skips the GPIO readiness check while Si5351 is selected.
                window.WSPRRYPI_PLATFORM.savedTransmitBackend = transmitBackend;
                let enableOnBoot = String(
                    getConfigValue(
                        operation,
                        "Operation",
                        "Enable on Boot",
                        "Never"
                    ) || "Never"
                ).trim();
                if (!["Never", "Follow", "Always"].includes(enableOnBoot)) {
                    enableOnBoot = "Never";
                }
                const callsignWasLoaded = hasConfigValue(wspr, "Call Sign");
                let callsign = String(getConfigValue(
                    wspr,
                    "WSPR",
                    "Call Sign",
                    "N0CALL"
                ) || "").trim() || "N0CALL";
                if (
                    !callsignWasLoaded &&
                    typeof callsign === "string" &&
                    ["N0CALL", "NXXX"].includes(callsign.toUpperCase())
                ) {
                    logConfigWarningOnce(
                        'Config key "WSPR.Call Sign" is placeholder (' + callsign + ').'
                    );
                }
                const gridSquareWasLoaded = hasConfigValue(wspr, "Grid Square");
                let gridsquare = String(getConfigValue(
                    wspr,
                    "WSPR",
                    "Grid Square",
                    "ZZ99"
                ) || "").trim() || "ZZ99";
                if (
                    !gridSquareWasLoaded &&
                    typeof gridsquare === "string" &&
                    gridsquare.toUpperCase() === "ZZ99"
                ) {
                    logConfigWarningOnce(
                        'Config key "WSPR.Grid Square" is placeholder (ZZ99).'
                    );
                }
                let dbm = getConfigIntValue(wspr, "WSPR", "TX Power", 20);
                let frequencies = String(getConfigValue(
                    wspr,
                    "WSPR",
                    "Frequency",
                    "20m"
                ) || "").trim() || "20m";
                let tx_pin = getConfigIntValue(
                    gpio,
                    "GPIO",
                    "Transmit Pin",
                    4
                );
                window.WSPRRYPI_PLATFORM.savedTransmitPin = tx_pin;
                let use_led = getConfigBoolValue(
                    operation,
                    "Operation",
                    "Use LED",
                    false
                );
                let led_pin = getConfigIntValue(
                    operation,
                    "Operation",
                    "LED Pin",
                    18
                );
                let use_system_clock_frequency_estimate = getConfigBoolValue(
                    gpio,
                    "GPIO",
                    "Use System Clock Frequency Estimate",
                    true
                );
                let gpio_frequency_residual_ppm = getConfigFloatValue(
                    gpio,
                    "GPIO",
                    "Frequency Residual PPM",
                    0.0
                );
                let gpio_manual_ppm = getConfigFloatValue(
                    gpio,
                    "GPIO",
                    "Manual PPM",
                    0.0
                );
                let ppm = getConfigFloatValue(calibration, "Calibration", "PPM", 0.0);
                let use_offset = getConfigBoolValue(
                    wspr,
                    "WSPR",
                    "Use Random Offset",
                    true
                );
                const rp1GpioDriveMa = Object.hasOwn(gpio, "RP1 Drive mA") ? gpio["RP1 Drive mA"] : 2;
                let si5351I2cBus = getConfigIntValue(
                    si5351,
                    "Si5351",
                    "I2C Bus",
                    1
                );
                let si5351I2cAddressRaw = getConfigValue(
                    si5351,
                    "Si5351",
                    "I2C Address",
                    "0x60"
                );
                let si5351ReferenceFrequency = getConfigIntValue(
                    si5351,
                    "Si5351",
                    "Reference Frequency",
                    27000000
                );
                let si5351ReferenceSource = String(getConfigValue(
                    si5351, "Si5351", "Reference Source", "external_tcxo"
                ) || "external_tcxo").toLowerCase();
                if (!["external_tcxo", "crystal"].includes(si5351ReferenceSource)) {
                    si5351ReferenceSource = "external_tcxo";
                }
                let si5351CrystalLoadCapacitance = getConfigIntValue(
                    si5351, "Si5351", "Crystal Load Capacitance", 10
                );
                if (![6, 8, 10].includes(si5351CrystalLoadCapacitance)) {
                    si5351CrystalLoadCapacitance = 10;
                }
                let use_shutdown = getConfigBoolValue(
                    operation,
                    "Operation",
                    "Use Shutdown",
                    false
                );
                let shutdown_pin = getConfigIntValue(
                    operation,
                    "Operation",
                    "Shutdown Button",
                    19
                );
                let amp_pin = getConfigIntValue(
                    operation,
                    "Operation",
                    "Amp Pin",
                    -1
                );
                let use_amp = getConfigBoolValue(
                    operation,
                    "Operation",
                    "Use Amp",
                    amp_pin >= 0
                );
                if (amp_pin < 0) {
                    use_amp = false;
                }
                let amp_pin_active_high = getConfigBoolValue(
                    operation,
                    "Operation",
                    "Amp Pin Active High",
                    false
                );
                let dot_length = getConfigTimingValue(cw, "CW", "Dot Seconds", 3.0);
                let fsk_offset = getConfigFloatValue(cw, "CW", "Shift Hz", 5.0);
                let cw_base_frequency = getConfigFloatValue(cw, "CW", "Base Frequency", 14096900.0);
                let cw_intra_element_gap = getConfigTimingValue(cw, "CW", "Intra Element Gap", 1.0);
                let cw_inter_character_gap = getConfigTimingValue(cw, "CW", "Inter Character Gap", 3.0);
                let cw_inter_word_gap = getConfigTimingValue(cw, "CW", "Inter Word Gap", 7.0);
                let dfcw_intra_element_gap = getConfigTimingValue(cw, "CW", "DFCW Intra Element Gap", 0.333333);
                let dfcw_inter_character_gap = getConfigTimingValue(cw, "CW", "DFCW Inter Character Gap", 1.0);
                let dfcw_inter_word_gap = getConfigTimingValue(cw, "CW", "DFCW Inter Word Gap", 3.0);
                let tx_start_minute = getConfigIntValue(cw, "CW", "Start Minute", 0);
                let tx_start_second = getConfigIntValue(cw, "CW", "Start Second", 5);
                let tx_repeat_every = getConfigIntValue(cw, "CW", "Repeat Minutes", 10);
                let cw_message = String(getConfigValue(cw, "CW", "Message", "") || "").trim();
                const cwBaseFrequencyHz = Number.isFinite(cw_base_frequency)
                    ? cw_base_frequency
                    : 0;
                updateTestToneConfigContext(mode, frequencies, cwBaseFrequencyHz);
                updateTestToneFrequencyContext();
                updateTestToneFrequencyInputDefault();

                // Operation.Web Port and Operation.Socket Port remain
                // backend-managed settings without visible controls on this
                // page. Selector polarity is modeled per band under
                // Band GPIO.<band>.Active High and per-frequency via
                // @GPIO[H|L] metadata, not as a single GPIO-wide setting.

                // A selected remote editor cannot consume or overwrite the
                // local draft retained when its autosave timer was suspended.
                if (isConfigView() && window.SetupTargets?.retainingLocalDraft) {
                    renderGpioPowerLabel();
                    return;
                }
                // If we are on the config page
                if (isConfigView()) {
                    if (typeof suspendConfigAutosave === "function") {
                        suspendConfigAutosave(true);
                    }

                    const completingSetup = window.ConfigurationRecovery?.finishing;
                    if (completingSetup && !window.ConfigurationRecovery.releaseInitialSetup()) return;
                    // Load form elements
                    //
                    if (typeof applyConfigModeSelection === "function") {
                        const lastCw = configJson.Platform?.["Last CW Modulation"];
                        if (mode === "WSPR" && ["QRSS", "FSKCW", "DFCW"].includes(lastCw)) {
                            $(`input[name="qrss_type"][value="${lastCw}"]`).prop("checked", true);
                        }
                        applyConfigModeSelection(mode);
                    } else if (mode === "WSPR") {
                        $('input[name="mode_toggle"][value="WSPR"]')
                            .prop("checked", true)
                            .trigger("change");
                    } else {
                        $('input[name="mode_toggle"][value="QRSS"]')
                            .prop("checked", true)
                            .trigger("change");
                        $(`input[name="qrss_type"][value="${mode}"]`)
                            .prop("checked", true)
                            .trigger("change");
                    }

                    if (typeof clearOfflineDefaults === "function") {
                        clearOfflineDefaults();
                    }

                    // Hardware Control
                    if (typeof setTransmitFromBackend === "function") {
                        setTransmitFromBackend(transmit);
                    } else {
                        $("#transmit").prop("checked", transmit);
                    }
                    if (typeof updateRuntimeControlConfigStatus === "function") {
                        updateRuntimeControlConfigStatus(mode, transmit);
                    }
                    $("#planner_preference").val(plannerPreference).trigger("change");
                    $("#frequency_profile").val(frequencyProfile).trigger("change");
                    if (typeof renderBandPreferenceRows === "function") {
                        renderBandPreferenceRows();
                    }
                    if (typeof setTransmitBackendSelection === "function") {
                        // Inventory starts once, after the saved bus/address are populated below.
                        setTransmitBackendSelection(transmitBackend, true, false);
                    } else {
                        $("#transmit_backend")
                            .prop("checked", transmitBackend === "si5351")
                            .trigger("change");
                    }
                    if (typeof updateBackendPlatformSupportUi === "function") {
                        updateBackendPlatformSupportUi();
                    }
                    if (typeof setTxPin === "function") {
                        setTxPin(tx_pin);
                    }
                    $("#use_led").prop("checked", use_led).trigger("change");
                    setLEDPin(led_pin);
                    $("#use_shutdown")
                        .prop("checked", use_shutdown)
                        .trigger("change");
                    setShutdownPin(shutdown_pin);
                    if (typeof setAmpPin === "function") {
                        setAmpPin(amp_pin);
                    }
                    if (typeof setUseAmp === "function") {
                        setUseAmp(use_amp);
                    } else {
                        $("#use_amp").prop("checked", use_amp).trigger("change");
                    }
                    $("#amp_active_high")
                        .prop("checked", amp_pin_active_high)
                        .trigger("change");
                    if (typeof populateBandGpioForm === "function") {
                        populateBandGpioForm(bandGpio);
                    }

                    // Operator Information
                    $("#callsign").val(callsign).trigger("change");
                    $("#gridsquare").val(gridsquare).trigger("change");

                    // Transmitter Information
                    $("#dbm").val(dbm).trigger("change");
                    $("#frequencies").val(frequencies).trigger("change");
                    $("#useoffset").prop("checked", use_offset).trigger("change");

                    // CW shared non-WSPR configuration
                    $("#dot_length").val(dot_length).trigger("change");
                    $("#fsk_offset").val(fsk_offset).trigger("change");
                    $("#qrss_frequency").val(cw_base_frequency).trigger("change");
                    $("#cw_intra_element_gap").val(cw_intra_element_gap).trigger("change");
                    $("#cw_inter_character_gap").val(cw_inter_character_gap).trigger("change");
                    $("#cw_inter_word_gap").val(cw_inter_word_gap).trigger("change");
                    $("#dfcw_intra_element_gap").val(dfcw_intra_element_gap).trigger("change");
                    $("#dfcw_inter_character_gap").val(dfcw_inter_character_gap).trigger("change");
                    $("#dfcw_inter_word_gap").val(dfcw_inter_word_gap).trigger("change");
                    if (typeof synchronizeCwTimingAfterPopulation === "function") {
                        synchronizeCwTimingAfterPopulation();
                    }
                    $("#tx_start_minute").val(tx_start_minute).trigger("change");
                    $("#tx_start_second").val(tx_start_second).trigger("change");
                    $("#tx_repeat_every").val(tx_repeat_every).trigger("change");
                    $('#qrss_message').val(cw_message).trigger("change");
                    if (typeof updateCwMessageLengthEstimate === "function") {
                        updateCwMessageLengthEstimate();
                    }

                    // Frequency Calibration
                    $("#use_system_clock_frequency_estimate").prop("checked", use_system_clock_frequency_estimate).trigger("change");
                    $("#use_direct_pps_calibration").prop("checked", getConfigBoolValue(gpio, "GPIO", "Use Direct PPS Calibration", false)).trigger("change");
                    $("#gpio_frequency_residual_ppm").val(gpio_frequency_residual_ppm).trigger("change");
                    populateGpioManualPpm(gpio_manual_ppm);
                    $("#ppm").val(ppm).trigger("change");

                    populateDriveLevel("gpio-power-range", gpio["Power Level"], renderGpioPowerLabel);
                    if (typeof populateRp1GpioDrive === "function") {
                        populateRp1GpioDrive(rp1GpioDriveMa);
                    }
                    rememberPiSi5351Endpoint(configJson);
                    populateI2cBuses(si5351I2cBus, configJson?.Si5351?.["Adapter Identity"] || "");
                    if (typeof populateSi5351Addresses === "function") {
                        populateSi5351Addresses(
                            si5351I2cBus,
                            si5351I2cAddressRaw,
                            window.WSPRRYPI_PLATFORM.si5351Addresses,
                            window.WSPRRYPI_PLATFORM.si5351AddressDiscoveryError,
                            window.WSPRRYPI_PLATFORM.si5351AddressBus
                        );
                    } else {
                        $("#si5351_i2c_address").val(si5351I2cAddressRaw).trigger("change");
                    }
                    $("#si5351_reference_frequency")
                        .val(si5351ReferenceFrequency)
                        .trigger("change");
                    $("#si5351_reference_source")
                        .val(si5351ReferenceSource)
                        .trigger("change");
                    $("#si5351_crystal_load_capacitance")
                        .val(String(si5351CrystalLoadCapacitance))
                        .trigger("change");
                    populateDriveLevel("si5351-power-range", si5351["Power Level"], renderSi5351PowerLabel);

                    if (selectedTransmitBackend() === "si5351" &&
                        typeof refreshSi5351Addresses === "function") {
                        refreshSi5351Addresses(selectedI2cBusValue(), si5351I2cAddressRaw);
                    }

                    // Enable the form
                    $("#test_tone").prop("disabled", false);
                    $("#wsprform").prop("disabled", false);

                    validatePage();
                    if (typeof syncConfigAutosaveBaseline === "function") {
                        syncConfigAutosaveBaseline();
                    }
                    if (typeof restorePersistedConfigDraft === "function") {
                        restorePersistedConfigDraft();
                    }
                    if (solarRefresh) window.SchedulingEditor.hostRefreshed(solarRefresh);
                    window.SetupTargets?.localLoaded?.();
                    if (typeof syncOutputChoices === "function") syncOutputChoices();
                    window.ConfigurationRecovery?.checkDriver?.();
                    if (typeof suspendConfigAutosave === "function") {
                        suspendConfigAutosave(false);
                    }
                    if (typeof resumeConfigAutosaveAfterControllerRecovery === "function") {
                        resumeConfigAutosaveAfterControllerRecovery();
                    }
                    if (completingSetup) window.ConfigurationRecovery.showSaved();
                } else if (isOperationView()) {
                    if (typeof setTransmitFromBackend === "function") {
                        setTransmitFromBackend(transmit);
                    } else {
                        $("#transmit").prop("checked", transmit);
                    }
                    if (typeof setSelectedRuntimeTransmitBackend === "function") {
                        setSelectedRuntimeTransmitBackend(transmitBackend);
                    }
                    if (typeof updateRuntimeControlConfigStatus === "function") {
                        updateRuntimeControlConfigStatus(mode, transmit);
                    }
                    if (typeof handleOperationConfigSnapshot === "function") {
                        handleOperationConfigSnapshot(createOperationConfigSnapshot({
                            mode,
                            transmit,
                            transmitBackend,
                            enableOnBoot,
                            callsign,
                            gridsquare,
                            wsprFrequencyValue: frequencies,
                            cwBaseFrequencyHz,
                            cwOffsetHz: fsk_offset,
                        }));
                    }
                    if (typeof clearOfflineDefaults === "function") {
                        clearOfflineDefaults();
                    }
                } else if (window.currentPage == "view_logs.php") {
                    $("#callsign").val(callsign);
                } else if (window.currentPage == "view_spots.php") {
                    $("#callsign").val(callsign);
                }

                // Do actions after page loaded
                pageLoaded();

                // Run callback if provided
                if (typeof callback === "function") {
                    callback();
                }
            } catch (error) {
                invalidateLegacyDriveIdentity();
                if (isConfigView() &&
                    typeof suspendConfigAutosave === "function") {
                    suspendConfigAutosave(false);
                }
                debugConsole("error", "Error parsing config JSON:", error);
                backendCurrentlyConnected = false;
                syncConnectionAlert();
                setConfigLoadFailureState();
                if (isOperationView() && shouldShowBackendLossStatus() && typeof setOfflineDefaults === "function") {
                    setOfflineDefaults();
                }
                // Only try to load if the system is *not* paused
                if (!systemPaused) {
                    schedulePopulateConfigRetry(callback, 10000);
                }
            }
        })
        .fail(function (jqXHR, textStatus, errorThrown) {
            if (!hostCanApplyResponse()) return;
            invalidateLegacyDriveIdentity();
            if (isConfigView() &&
                typeof suspendConfigAutosave === "function") {
                suspendConfigAutosave(false);
            }
            debugConsole(
                "error",
                "Error fetching config JSON:",
                textStatus,
                errorThrown
            );
            backendCurrentlyConnected = false;
            syncConnectionAlert();
            setConfigLoadFailureState();
            if (isOperationView() && shouldShowBackendLossStatus() && typeof setOfflineDefaults === "function") {
                setOfflineDefaults();
            }
            // Only try to load if the system is *not* paused
            if (!systemPaused) {
                schedulePopulateConfigRetry(callback, 10000);
            }
        })
        .always(function () {
            populateConfigRunning = false;
            const replacedRead = window.ControllerMode?.transmitter &&
                requestHostEpoch !== window.ControllerMode.verificationEpoch;
            if ((window.SchedulingEditor?.hostRefresh && solarRefresh !== window.SchedulingEditor.hostRefresh) || replacedRead || (refreshIdentity && websocketCurrentlyConnected)) populateConfig(callback);
        });
}

function resetToolTips(e) {
    const el = e.currentTarget;
    const inst = bootstrap.Tooltip.getInstance(el);
    if (inst) inst.hide();
}

/**
 * Update the connection-status icon, visible text, and tooltip.
 *
 * @param {'disconnected'|'connecting'|'connected'|'transmitting'} state
 * @param {string} [timestamp]  Optional timestamp for “transmitting”
 */
function setConnectionState(state, timestamp = "") {
    const icon = document.getElementById("connIcon");
    const textElement = document.getElementById("connStatusText");
    if (!icon) return;

    // Remove old state classes
    icon.classList.remove(
        "state-disconnected",
        "state-connecting",
        "state-connected",
        "state-transmitting"
    );

    // Add the new one
    icon.classList.add(`state-${state}`);

    // Choose the tooltip text
    let text;
    switch (state) {
        case "disconnected":
            text = "Disconnected.";
            break;
        case "connecting":
            text = "Connecting…";
            break;
        case "connected":
            text = "Connected.";
            break;
        case "transmitting":
            text = "Transmitting.";
            break;
        default:
            text = "";
    }

    if (textElement) {
        textElement.textContent = text.replace(/\.$/, "");
    }

    // Update Bootstrap’s tooltip data attr (do NOT set title)
    icon.setAttribute("data-bs-original-title", text);

    // Remove the native title so the browser never shows it
    icon.removeAttribute("title");

    // (Re)initialize or fetch the Tooltip instance, then update its content
    let inst = bootstrap.Tooltip.getInstance(icon);
    if (!inst) {
        inst = new bootstrap.Tooltip(icon, { trigger: "hover" });
    }
    inst.setContent({ ".tooltip-inner": text });
}

function normalizeRuntimeStatus(msg) {
    if (!msg || typeof msg !== "object") {
        return null;
    }

    const planType = typeof msg.plan_type === "string" ? msg.plan_type : "";
    const frameCount = Number.isFinite(Number(msg.frame_count))
        ? Number(msg.frame_count)
        : 0;
    const currentFrame = Number.isFinite(Number(msg.current_frame))
        ? Number(msg.current_frame)
        : 0;
    const cwActiveCharIndex = Number.isInteger(Number(msg.cw_active_char_index))
        ? Number(msg.cw_active_char_index)
        : -1;

    const normalizeCorrectionProvenance = (value) => {
        const source = value && typeof value === "object" ? value : {};
        return {
            available: source.available === true &&
                [source.selected_component_ppm, source.conducted_residual_ppm,
                 source.correction_ppm].every(value => typeof value === "number" && Number.isFinite(value)),
            active: source.active === true,
            processorProfile: typeof source.processor_profile === "string" ? source.processor_profile : "",
            selectedParent: typeof source.selected_parent === "string" ? source.selected_parent : "",
            nominalRateHz: Number.isFinite(Number(source.nominal_rate_hz)) ? Number(source.nominal_rate_hz) : 0,
            selectedComponentPpm: Number.isFinite(Number(source.selected_component_ppm)) ? Number(source.selected_component_ppm) : 0,
            conductedResidualPpm: Number.isFinite(Number(source.conducted_residual_ppm)) ? Number(source.conducted_residual_ppm) : 0,
            correctionPpm: Number.isFinite(Number(source.correction_ppm)) ? Number(source.correction_ppm) : 0,
            correctionMode: typeof source.correction_mode === "string" ? source.correction_mode : "",
            providerName: typeof source.provider_name === "string" ? source.provider_name : "",
            providerSourceSignature: typeof source.provider_source_signature === "string" ? source.provider_source_signature : "",
            providerSnapshotTime: typeof source.provider_snapshot_time === "string" ? source.provider_snapshot_time : "",
            executionIdentity: typeof source.execution_identity === "string" ? source.execution_identity : ""
        };
    };
    return {
        eventState: typeof msg.state === "string" ? msg.state : "",
        txState:
            typeof msg.tx_state === "string"
                ? msg.tx_state
                : (typeof msg.state === "string" ? msg.state : ""),
        runtimeMode:
            typeof msg.runtime_mode === "string" ? msg.runtime_mode : "",
        transmitBackend:
            typeof msg.transmit_backend === "string" ? msg.transmit_backend : "",
        nextTransmissionAt:
            typeof msg.next_transmission_at === "string"
                ? msg.next_transmission_at
                : "",
        frequencyHz: Number.isFinite(Number(msg.frequency_hz))
            ? Number(msg.frequency_hz)
            : 0,
        offsetHz: Number.isFinite(msg.offset_hz) ? msg.offset_hz : null,
        frequencyIsSkip: msg.frequency_is_skip === true,
        selectorGpioEnabled: msg.selector_gpio_enabled === true,
        selectorGpio: Number.isInteger(Number(msg.selector_gpio))
            ? Number(msg.selector_gpio)
            : -1,
        selectorGpioActiveHigh: msg.selector_gpio_active_high === true,
        planType,
        powerDbm: Number.isFinite(Number(msg.power_dbm))
            ? Number(msg.power_dbm)
            : 0,
        frameCount,
        currentFrame,
        callsignRaw: typeof msg.callsign_raw === "string" ? msg.callsign_raw : "",
        callsignNormalized:
            typeof msg.callsign_normalized === "string" ? msg.callsign_normalized : "",
        locatorRaw: typeof msg.locator_raw === "string" ? msg.locator_raw : "",
        locatorNormalized:
            typeof msg.locator_normalized === "string" ? msg.locator_normalized : "",
        frequencyEstimateQualification:
            typeof msg.frequency_estimate_qualification === "string"
                ? msg.frequency_estimate_qualification
                : "unavailable",
        frequencyEstimateProvider:
            typeof msg.frequency_estimate_provider === "string"
                ? msg.frequency_estimate_provider
                : "",
        frequencyEstimateProvenance:
            typeof msg.frequency_estimate_provenance === "string"
                ? msg.frequency_estimate_provenance
                : "",
        frequencyCorrectionMode:
            typeof msg.frequency_correction_mode === "string"
                ? msg.frequency_correction_mode
                : "uncalibrated",
        frequencyEstimateReason:
            typeof msg.frequency_estimate_reason === "string"
                ? msg.frequency_estimate_reason
                : "",
        frequencyEstimatePpm:
            msg.frequency_estimate_ppm !== null && Number.isFinite(Number(msg.frequency_estimate_ppm))
                ? Number(msg.frequency_estimate_ppm)
                : null,
        gpioFrequencyResidualPpm: Number.isFinite(Number(msg.gpio_frequency_residual_ppm))
            ? Number(msg.gpio_frequency_residual_ppm)
            : 0,
        effectiveGpioPpm: Number.isFinite(Number(msg.effective_gpio_ppm))
            ? Number(msg.effective_gpio_ppm)
            : 0,
        frequencyEstimateAgeSeconds: typeof msg.frequency_estimate_age_seconds === "number" &&
            Number.isFinite(msg.frequency_estimate_age_seconds) && msg.frequency_estimate_age_seconds >= 0
            ? msg.frequency_estimate_age_seconds
            : null,
        gpioCorrectionCandidate: normalizeCorrectionProvenance(msg.gpio_correction_candidate),
        gpioCorrectionCommitted: normalizeCorrectionProvenance(msg.gpio_correction_committed),
        frameCallsign: typeof msg.frame_callsign === "string" ? msg.frame_callsign : "",
        frameLocator: typeof msg.frame_locator === "string" ? msg.frame_locator : "",
        cwMessage: typeof msg.cw_message === "string" ? msg.cw_message : "",
        cwActiveCharIndex,
        timestamp: typeof msg.timestamp === "string" ? msg.timestamp : ""
    };
}

function parseOperationFrequencyWithOptionalUnits(rawValue) {
    const raw = String(rawValue || "").trim();
    if (!raw) {
        return Number.NaN;
    }

    const numericRx = /^((?:(?:\d+(?:\.\d*)?)|(?:\.\d+)))(hz|khz|mhz|ghz)?$/i;
    const match = raw.match(numericRx);
    if (!match) {
        return Number.NaN;
    }

    const numericPart = match[1];
    const value = Number.parseFloat(numericPart);
    if (!Number.isFinite(value)) {
        return Number.NaN;
    }

    const unit = (match[2] || "").toLowerCase();
    if (!unit && numericPart.includes(".")) {
        return Number.NaN;
    }

    let normalizedValue = value;
    if (unit === "ghz") {
        normalizedValue = value * 1e9;
    } else if (unit === "mhz") {
        normalizedValue = value * 1e6;
    } else if (unit === "khz") {
        normalizedValue = value * 1e3;
    }

    const roundedValue = Math.round(normalizedValue);
    if (normalizedValue <= 0 || Math.abs(normalizedValue - roundedValue) > 1e-6) {
        return Number.NaN;
    }

    return roundedValue;
}

function parseConfiguredWsprFrequencyHz(rawValue) {
    const tokens = String(rawValue || "")
        .replace(/,/g, " ")
        .trim()
        .split(/\s+/)
        .filter((token) => token.length > 0);

    for (const token of tokens) {
        const baseToken = token.split("@", 1)[0].trim();
        if (!baseToken || baseToken === "0") {
            continue;
        }

        const numericFrequency = parseOperationFrequencyWithOptionalUnits(baseToken);
        if (Number.isFinite(numericFrequency) && numericFrequency > 0) {
            return numericFrequency;
        }

        const normalizedAlias = baseToken.toLowerCase();
        const canonicalAlias = normalizedAlias === "lf"
            ? "2200m"
            : normalizedAlias === "mf"
                ? "630m"
                : normalizedAlias;
        const aliasFrequency = wsprBandDialFrequenciesHz[canonicalAlias];
        if (Number.isFinite(aliasFrequency) && aliasFrequency > 0) {
            return aliasFrequency;
        }
    }

    return 0;
}

function validateWsprBandCatalog(response) {
    if (!response || typeof response !== "object" || Array.isArray(response) ||
        response.command !== "wspr_band_catalog" || response.status !== "ok") {
        return null;
    }

    const audioOffsetHz = response.audio_offset_hz;
    if (typeof audioOffsetHz !== "number" ||
        !Number.isSafeInteger(audioOffsetHz) || audioOffsetHz < 0) {
        return null;
    }

    if (!["existing_common", "wrc15"].includes(response.frequency_profile)) {
        return null;
    }

    if (!Array.isArray(response.bands) || !Array.isArray(response.presets) ||
        !response.band_preferences || typeof response.band_preferences !== "object" ||
        Array.isArray(response.band_preferences)) {
        return null;
    }

    const nextCatalog = Object.create(null);
    let previousBandIndex = -1;
    for (let index = 0; index < response.bands.length; index += 1) {
        const entry = response.bands[index];
        const bandIndex = EFFECTIVE_WSPR_BAND_NAMES.indexOf(entry?.band);
        if (!entry || typeof entry !== "object" || Array.isArray(entry) ||
            bandIndex <= previousBandIndex ||
            typeof entry.dial_frequency_hz !== "number" ||
            !Number.isSafeInteger(entry.dial_frequency_hz) || entry.dial_frequency_hz <= 0 ||
            typeof entry.tone_frequency_hz !== "number" ||
            !Number.isSafeInteger(entry.tone_frequency_hz) || entry.tone_frequency_hz <= 0 ||
            !["built_in_preset", "profile_preset", "band_preference_preset", "band_preference_numeric"].includes(entry.resolution_source) ||
            !(entry.preset === null || typeof entry.preset === "string")) {
            return null;
        }
        previousBandIndex = bandIndex;

        const expectedToneFrequencyHz = entry.dial_frequency_hz + audioOffsetHz;
        if (!Number.isSafeInteger(expectedToneFrequencyHz) ||
            entry.tone_frequency_hz !== expectedToneFrequencyHz) {
            return null;
        }

        nextCatalog[entry.band] = entry.dial_frequency_hz;
    }

    if (CANONICAL_WSPR_BAND_NAMES.some((band) => !Number.isSafeInteger(nextCatalog[band]))) {
        return null;
    }

    for (const preset of response.presets) {
        if (!preset || typeof preset !== "object" || Array.isArray(preset) ||
            typeof preset.preset !== "string" || !/^[a-z0-9.]+(?::[a-z0-9_]+)?$/.test(preset.preset) ||
            !CANONICAL_WSPR_BAND_NAMES.includes(preset.band) ||
            !Number.isSafeInteger(preset.dial_frequency_hz) || preset.dial_frequency_hz <= 0 ||
            typeof preset.existing_common !== "boolean") {
            return null;
        }
    }

    return {
        audioOffsetHz,
        dialFrequenciesHz: nextCatalog,
        bands: response.bands.map((entry) => ({ ...entry })),
        presets: response.presets.map((entry) => ({ ...entry })),
        bandPreferences: { ...response.band_preferences }
    };
}

function invalidTestToneSelection(error) {
    return Object.freeze({
        valid: false,
        error
    });
}

function createWsprBandTestToneSelection(band, catalog) {
    if (typeof band !== "string" || !EFFECTIVE_WSPR_BAND_NAMES.includes(band)) {
        return invalidTestToneSelection("Select a canonical WSPR band.");
    }
    if (!catalog || typeof catalog !== "object" ||
        !Number.isSafeInteger(catalog.audioOffsetHz) || catalog.audioOffsetHz < 0 ||
        !catalog.dialFrequenciesHz || typeof catalog.dialFrequenciesHz !== "object") {
        return invalidTestToneSelection("A validated WSPR band catalog is required.");
    }

    const dialFrequencyHz = catalog.dialFrequenciesHz[band];
    if (!Number.isSafeInteger(dialFrequencyHz) || dialFrequencyHz <= 0) {
        return invalidTestToneSelection("The selected WSPR band is unavailable in the catalog.");
    }

    const toneFrequencyHz = dialFrequencyHz + catalog.audioOffsetHz;
    if (!Number.isSafeInteger(toneFrequencyHz) || toneFrequencyHz <= 0) {
        return invalidTestToneSelection("The selected WSPR band produces an unsafe tone frequency.");
    }

    return Object.freeze({
        valid: true,
        mode: TEST_TONE_SELECTION_MODES.WSPR_BAND,
        band,
        dialFrequencyHz,
        audioOffsetHz: catalog.audioOffsetHz,
        toneFrequencyHz,
        payload: Object.freeze({
            command: "tone_start",
            frequency_source: TEST_TONE_SELECTION_MODES.WSPR_BAND,
            band
        })
    });
}

function createCustomRfTestToneSelection(rawFrequencyHz) {
    if (typeof rawFrequencyHz !== "string" || !/^[1-9]\d*$/.test(rawFrequencyHz)) {
        return invalidTestToneSelection("Enter a positive whole-number RF frequency in Hz.");
    }

    const frequencyHz = Number(rawFrequencyHz);
    if (!Number.isSafeInteger(frequencyHz) || frequencyHz <= 0) {
        return invalidTestToneSelection("The RF frequency must be a safe whole-number Hz value.");
    }

    return Object.freeze({
        valid: true,
        mode: TEST_TONE_SELECTION_MODES.CUSTOM_RF,
        frequencyHz,
        payload: Object.freeze({
            command: "tone_start",
            frequency_source: TEST_TONE_SELECTION_MODES.CUSTOM_RF,
            frequency_hz: frequencyHz
        })
    });
}

function createTestToneSelection(mode, value, catalog) {
    if (mode === TEST_TONE_SELECTION_MODES.WSPR_BAND) {
        return createWsprBandTestToneSelection(value, catalog);
    }
    if (mode === TEST_TONE_SELECTION_MODES.CUSTOM_RF) {
        return createCustomRfTestToneSelection(value);
    }
    return invalidTestToneSelection("Select a Test Tone frequency source.");
}

function createTestToneSelectionPreview(selection) {
    if (!selection || selection.valid !== true) {
        return Object.freeze({
            valid: false,
            text: selection && selection.error
                ? selection.error
                : "Select a valid Test Tone frequency source."
        });
    }

    if (selection.mode === TEST_TONE_SELECTION_MODES.WSPR_BAND) {
        return Object.freeze({
            valid: true,
            mode: selection.mode,
            band: selection.band,
            dialFrequencyHz: selection.dialFrequencyHz,
            audioOffsetHz: selection.audioOffsetHz,
            toneFrequencyHz: selection.toneFrequencyHz,
            text: `${selection.band}: WSPR dial ${selection.dialFrequencyHz} Hz + ${selection.audioOffsetHz} Hz placement = ${selection.toneFrequencyHz} Hz RF center / steady carrier. No random placement.`
        });
    }

    if (selection.mode === TEST_TONE_SELECTION_MODES.CUSTOM_RF) {
        return Object.freeze({
            valid: true,
            mode: selection.mode,
            frequencyHz: selection.frequencyHz,
            text: `${selection.frequencyHz} Hz requested carrier. No WSPR or random placement; the backend validates the target at start.`
        });
    }

    return Object.freeze({
        valid: false,
        text: "Select a valid Test Tone frequency source."
    });
}

function currentValidatedTestToneCatalog() {
    if (!wsprBandCatalogAuthorized) {
        return null;
    }

    return Object.freeze({
        audioOffsetHz: wsprAudioOffsetHz,
        dialFrequenciesHz: wsprBandDialFrequenciesHz
    });
}

function displayTestToneCatalog() {
    if (!Number.isSafeInteger(wsprAudioOffsetHz) || wsprAudioOffsetHz < 0 ||
        !wsprBandDialFrequenciesHz || typeof wsprBandDialFrequenciesHz !== "object") {
        return null;
    }

    return Object.freeze({
        audioOffsetHz: wsprAudioOffsetHz,
        dialFrequenciesHz: wsprBandDialFrequenciesHz
    });
}

function configuredWsprCatalogBand(rawValue, catalog) {
    if (!catalog || !catalog.dialFrequenciesHz) {
        return "";
    }

    const tokens = String(rawValue || "")
        .replace(/,/g, " ")
        .trim()
        .split(/\s+/)
        .filter((token) => token.length > 0);
    for (const token of tokens) {
        const baseToken = token.split("@", 1)[0].trim();
        const normalized = baseToken.toLowerCase();
        const canonical = normalized === "lf"
            ? "2200m"
            : normalized === "mf"
                ? "630m"
                : normalized;
        if (EFFECTIVE_WSPR_BAND_NAMES.includes(canonical) &&
            Number.isSafeInteger(catalog.dialFrequenciesHz[canonical])) {
            return canonical;
        }

        const numericFrequencyHz = parseOperationFrequencyWithOptionalUnits(baseToken);
        if (!Number.isSafeInteger(numericFrequencyHz) || numericFrequencyHz <= 0) {
            continue;
        }
        for (const band of EFFECTIVE_WSPR_BAND_NAMES) {
            if (catalog.dialFrequenciesHz[band] === numericFrequencyHz) {
                return band;
            }
        }
    }

    return "";
}

function populateTestToneBandOptions(catalog) {
    const select = document.getElementById("testToneBand");
    if (!select) {
        return;
    }

    const previousValue = select.value;
    select.replaceChildren();
    const placeholder = document.createElement("option");
    placeholder.value = "";
    placeholder.textContent = "Select a WSPR band";
    select.appendChild(placeholder);
    if (catalog && catalog.dialFrequenciesHz) {
        for (const band of EFFECTIVE_WSPR_BAND_NAMES) {
            if (!Number.isSafeInteger(catalog.dialFrequenciesHz[band])) {
                continue;
            }
            const option = document.createElement("option");
            option.value = band;
            option.textContent = band;
            select.appendChild(option);
        }
    }
    select.value = previousValue;
}

function selectedTestToneMode() {
    if (document.getElementById("testToneSourceBand")?.checked) {
        return TEST_TONE_SELECTION_MODES.WSPR_BAND;
    }
    if (document.getElementById("testToneSourceCustom")?.checked) {
        return TEST_TONE_SELECTION_MODES.CUSTOM_RF;
    }
    return "";
}

function setSelectedTestToneMode(mode) {
    const bandRadio = document.getElementById("testToneSourceBand");
    const customRadio = document.getElementById("testToneSourceCustom");
    if (bandRadio) {
        bandRadio.checked = mode === TEST_TONE_SELECTION_MODES.WSPR_BAND;
    }
    if (customRadio) {
        customRadio.checked = mode === TEST_TONE_SELECTION_MODES.CUSTOM_RF;
    }
}

function renderTestToneSelection() {
    const catalog = currentValidatedTestToneCatalog();
    const mode = selectedTestToneMode();
    const band = document.getElementById("testToneBand");
    const frequency = document.getElementById("testToneFrequencyHz");
    const previewNode = document.getElementById("testToneSelectionPreview");
    const errorNode = document.getElementById("testToneSelectionError");

    if (band) {
        band.disabled = mode !== TEST_TONE_SELECTION_MODES.WSPR_BAND || !catalog;
    }
    if (frequency) {
        frequency.disabled = mode !== TEST_TONE_SELECTION_MODES.CUSTOM_RF;
    }

    currentTestToneSelection = createTestToneSelection(
        mode,
        mode === TEST_TONE_SELECTION_MODES.WSPR_BAND ? band?.value : frequency?.value,
        catalog
    );
    const preview = createTestToneSelectionPreview(currentTestToneSelection);
    if (previewNode) {
        previewNode.textContent = preview.valid ? preview.text : "";
    }
    if (errorNode) {
        errorNode.textContent = currentTestToneSelection.valid
            ? ""
            : (!catalog ? "" : currentTestToneSelection.error);
    }
    syncTestToneControlState(isTestToneRuntimeActive());
    return currentTestToneSelection;
}

function initializeTestToneSelectionControls() {
    const catalog = currentValidatedTestToneCatalog();
    populateTestToneBandOptions(catalog || displayTestToneCatalog());
    if (!catalog) {
        setSelectedTestToneMode("");
        return renderTestToneSelection();
    }

    const configuredBand = currentTestToneConfigContext.mode === "WSPR"
        ? configuredWsprCatalogBand(currentTestToneConfigContext.wsprFrequencyValue, catalog)
        : "";
    const band = document.getElementById("testToneBand");
    const frequency = document.getElementById("testToneFrequencyHz");
    if (configuredBand) {
        setSelectedTestToneMode(TEST_TONE_SELECTION_MODES.WSPR_BAND);
        if (band) {
            band.value = configuredBand;
        }
    } else {
        const configuredFrequencyHz = testToneDefaultTransmitFrequencyHz();
        if (Number.isSafeInteger(configuredFrequencyHz) && configuredFrequencyHz > 0) {
            setSelectedTestToneMode(TEST_TONE_SELECTION_MODES.CUSTOM_RF);
            if (frequency) {
                frequency.value = String(configuredFrequencyHz);
            }
        } else {
            setSelectedTestToneMode("");
        }
    }
    return renderTestToneSelection();
}

function updateWsprBandCatalog(response) {
    const validatedCatalog = validateWsprBandCatalog(response);
    if (!validatedCatalog) {
        debugConsole("warn", "WSPR band catalog response was invalid:", response);
        return false;
    }

    wsprBandDialFrequenciesHz = validatedCatalog.dialFrequenciesHz;
    wsprAudioOffsetHz = validatedCatalog.audioOffsetHz;
    if (typeof updateBandPreferenceCatalog === "function") {
        updateBandPreferenceCatalog(validatedCatalog);
    }
    updateTestToneConfigContext(
        currentTestToneConfigContext.mode,
        currentTestToneConfigContext.wsprFrequencyValue,
        currentTestToneConfigContext.cwBaseFrequencyHz
    );
    updateTestToneFrequencyContext();
    updateTestToneFrequencyInputDefault();
    return true;
}

function updateWsprBandCatalogUiState() {
    updateTestToneFrequencyContext();
    const modal = document.getElementById("testToneModal");
    if (modal?.classList?.contains("show")) {
        initializeTestToneSelectionControls();
        return;
    }
    syncTestToneControlState(isTestToneRuntimeActive());
}

function clearWsprBandCatalogPendingRequest(request = wsprBandCatalogPendingRequest) {
    if (!request || wsprBandCatalogPendingRequest !== request) {
        return false;
    }

    window.clearTimeout(request.timeoutHandle);
    wsprBandCatalogPendingRequest = null;
    return true;
}

function invalidateWsprBandCatalogAuthorization(
    message,
    request = wsprBandCatalogPendingRequest
) {
    clearWsprBandCatalogPendingRequest(request);
    wsprBandCatalogAuthorized = false;
    wsprBandCatalogStatusMessage = message;
    updateWsprBandCatalogUiState();
}

function isCurrentWsprBandCatalogRequest(request, socket) {
    return !!request &&
        wsprBandCatalogPendingRequest === request &&
        request.socket === socket &&
        ws === socket &&
        request.connectionGeneration === wsprBandCatalogConnectionGeneration &&
        socket.readyState === WebSocket.OPEN;
}

function requestWsprBandCatalog(socket = ws) {
    if (!socket || socket.readyState !== WebSocket.OPEN ||
        wsprBandCatalogRequestedSockets.has(socket)) {
        debugConsole("debug", "WSPR band catalog request is already settled for this connection.");
        return false;
    }

    wsprBandCatalogConnectionGeneration += 1;
    wsprBandCatalogRequestGeneration += 1;
    wsprBandCatalogRequestedSockets.add(socket);

    let request;
    const timeoutHandle = window.setTimeout(() => {
        if (!isCurrentWsprBandCatalogRequest(request, socket)) {
            return;
        }
        invalidateWsprBandCatalogAuthorization(
            "WSPR band catalog request timed out. Test Tone Start is disabled.",
            request
        );
    }, WSPR_BAND_CATALOG_TIMEOUT_MS);
    request = Object.freeze({
        socket,
        connectionGeneration: wsprBandCatalogConnectionGeneration,
        requestGeneration: wsprBandCatalogRequestGeneration,
        timeoutHandle
    });
    wsprBandCatalogPendingRequest = request;
    wsprBandCatalogAuthorized = false;
    wsprBandCatalogStatusMessage = "Loading WSPR band catalog. Test Tone Start is disabled.";
    updateWsprBandCatalogUiState();

    try {
        socket.send(JSON.stringify({ command: "wspr_band_catalog" }));
    } catch (error) {
        debugConsole("warn", "Unable to request WSPR band catalog:", error);
        invalidateWsprBandCatalogAuthorization(
            "WSPR band catalog request could not be sent. Test Tone Start is disabled.",
            request
        );
        return false;
    }
    return request;
}

function handleWsprBandCatalogResponse(response, socket, request) {
    if (!isCurrentWsprBandCatalogRequest(request, socket)) {
        debugConsole("debug", "Ignoring stale or duplicate WSPR band catalog response.");
        return false;
    }

    if (!updateWsprBandCatalog(response)) {
        invalidateWsprBandCatalogAuthorization(
            response && response.status !== "ok"
                ? "WSPR band catalog is unavailable from the controller. Test Tone Start is disabled."
                : "WSPR band catalog response is invalid. Test Tone Start is disabled.",
            request
        );
        return false;
    }

    clearWsprBandCatalogPendingRequest(request);
    wsprBandCatalogAuthorized = true;
    wsprBandCatalogStatusMessage = "";
    updateWsprBandCatalogUiState();
    return true;
}

function normalizeTestToneMode(mode) {
    return ["WSPR", "QRSS", "FSKCW", "DFCW"].includes(mode) ? mode : "";
}

function configuredTestToneFrequencyForMode(mode, wsprFrequencyHz, cwBaseFrequencyHz) {
    const normalizedMode = normalizeTestToneMode(mode);
    const frequencyHz = normalizedMode === "WSPR"
        ? Number(wsprFrequencyHz)
        : Number(cwBaseFrequencyHz);

    return Number.isFinite(frequencyHz) && frequencyHz > 0 ? frequencyHz : 0;
}

function updateTestToneConfigContext(mode, wsprFrequencyValue, cwBaseFrequencyHz) {
    const wsprFrequencyHz = parseConfiguredWsprFrequencyHz(wsprFrequencyValue);
    currentTestToneConfigContext = {
        mode: normalizeTestToneMode(mode),
        configuredFrequencyHz: configuredTestToneFrequencyForMode(
            mode,
            wsprFrequencyHz,
            cwBaseFrequencyHz
        ),
        wsprFrequencyValue: String(wsprFrequencyValue || ""),
        cwBaseFrequencyHz: Number.isFinite(Number(cwBaseFrequencyHz))
            ? Number(cwBaseFrequencyHz)
            : 0
    };
}

function testToneDefaultTransmitFrequencyHz() {
    const configuredFrequencyHz = Number(
        currentTestToneConfigContext.configuredFrequencyHz
    );
    if (!Number.isFinite(configuredFrequencyHz) || configuredFrequencyHz <= 0) {
        return 0;
    }

    const transmitFrequencyHz = currentTestToneConfigContext.mode === "WSPR"
        ? configuredFrequencyHz + wsprAudioOffsetHz
        : configuredFrequencyHz;

    return Number.isFinite(transmitFrequencyHz) && transmitFrequencyHz > 0
        ? Math.round(transmitFrequencyHz)
        : 0;
}

function updateTestToneFrequencyInputDefault() {
    const input = document.getElementById("testToneFrequencyHz");
    if (!input) {
        return;
    }

    const frequencyHz = testToneDefaultTransmitFrequencyHz();
    input.value = frequencyHz > 0 ? String(frequencyHz) : "";
}

function formatTestToneFrequencyMhz(frequencyHz) {
    const numericFrequencyHz = Number(frequencyHz);
    if (!Number.isFinite(numericFrequencyHz) || numericFrequencyHz <= 0) {
        return "";
    }

    const fixedMhz = (numericFrequencyHz / 1e6).toFixed(6);
    const parts = fixedMhz.split(".");
    const whole = parts[0];
    return `${whole}.${parts[1]} MHz`;
}

function testToneFrequencyContextText() {
    if (!wsprBandCatalogAuthorized) {
        return wsprBandCatalogStatusMessage ||
            "WSPR band catalog unavailable. Test Tone Start is disabled.";
    }

    const configured = formatTestToneFrequencyMhz(
        currentTestToneConfigContext.configuredFrequencyHz
    );
    if (!configured) {
        return "Configured frequency: unavailable.";
    }

    if (currentTestToneConfigContext.mode === "WSPR") {
        const detected = formatTestToneFrequencyMhz(
            currentTestToneConfigContext.configuredFrequencyHz + wsprAudioOffsetHz
        );
        if (detected) {
            return `Configured frequency: ${configured}. USB dial + ${wsprAudioOffsetHz} Hz gives the Test Tone carrier target ${detected}, without random placement.`;
        }
    }

    return `Configured frequency: ${configured}.`;
}

function updateTestToneFrequencyContext() {
    const node = document.getElementById("testToneFrequencyContext");
    if (!node) {
        return;
    }

    node.textContent = testToneFrequencyContextText();
}

function testToneFrequencyOverridePayload() {
    if (!currentTestToneSelection || currentTestToneSelection.valid !== true ||
        !currentTestToneSelection.payload) {
        return {};
    }

    const payload = currentTestToneSelection.payload;
    if (payload.frequency_source === TEST_TONE_SELECTION_MODES.WSPR_BAND &&
        typeof payload.band === "string") {
        return {
            frequency_source: TEST_TONE_SELECTION_MODES.WSPR_BAND,
            band: payload.band
        };
    }
    if (payload.frequency_source === TEST_TONE_SELECTION_MODES.CUSTOM_RF &&
        Number.isSafeInteger(payload.frequency_hz) && payload.frequency_hz > 0) {
        return {
            frequency_source: TEST_TONE_SELECTION_MODES.CUSTOM_RF,
            frequency_hz: payload.frequency_hz
        };
    }
    return {};
}

function setTestToneExecutionResult(message, state = "") {
    const node = document.getElementById("testToneExecutionResult");
    if (!node) {
        return;
    }

    node.textContent = typeof message === "string" ? message : "";
    const textState = { info: "body", success: "success-emphasis",
        warning: "warning-emphasis", danger: "danger-emphasis" }[state] || state;
    node.className = textState
        ? `small mb-0 mt-2 text-${textState}`
        : "small mb-0 mt-2";
}

function clearTestToneExecutionResult() {
    setTestToneExecutionResult("");
}

function validCommittedToneFrequency(value) {
    return typeof value === "number" && Number.isSafeInteger(value) && value > 0;
}

function committedTestToneSelectorText(response) {
    if (response.selector_gpio_enabled === false) {
        return { valid: true, text: "Selector: disabled." };
    }
    if (response.selector_gpio_enabled !== true ||
        !Number.isSafeInteger(response.selector_gpio) || response.selector_gpio < 0 ||
        typeof response.selector_gpio_active_high !== "boolean") {
        return { valid: false };
    }

    return {
        valid: true,
        text: `Selector: GPIO ${response.selector_gpio}, ${response.selector_gpio_active_high ? "active high" : "active low"}.`
    };
}

function committedTestToneExecutionText(
    response,
    expectedFrequencySource = "",
    expectedRequest = null
) {
    if (!response || typeof response !== "object" || response.started !== true ||
        !Object.values(TEST_TONE_SELECTION_MODES).includes(expectedFrequencySource)) {
        return { applicable: false, valid: false };
    }

    if (response.frequency_source !== expectedFrequencySource) {
        return { applicable: true, valid: false };
    }

    const selector = committedTestToneSelectorText(response);
    if (expectedFrequencySource === TEST_TONE_SELECTION_MODES.WSPR_BAND) {
        const expectedRf = response.dial_frequency_hz + response.audio_offset_hz;
        if (!EFFECTIVE_WSPR_BAND_NAMES.includes(response.band) ||
            !validCommittedToneFrequency(response.dial_frequency_hz) ||
            !Number.isSafeInteger(response.audio_offset_hz) || response.audio_offset_hz < 0 ||
            !validCommittedToneFrequency(response.actual_rf_frequency_hz) ||
            !Number.isSafeInteger(expectedRf) || expectedRf !== response.actual_rf_frequency_hz ||
            !selector.valid) {
            return { applicable: true, valid: false };
        }
        const requestedBand = expectedRequest?.band;
        const requestedDial = expectedRequest?.preview_dial_frequency_hz ?? (requestedBand
            ? wsprBandDialFrequenciesHz[requestedBand]
            : 0);
        const requestedOffset = expectedRequest?.preview_audio_offset_hz ?? wsprAudioOffsetHz;
        const requestedRf = requestedDial + requestedOffset;
        const matchedRequest = requestedBand === response.band &&
            requestedDial === response.dial_frequency_hz &&
            requestedOffset === response.audio_offset_hz &&
            requestedRf === response.actual_rf_frequency_hz;
        return {
            applicable: true,
            valid: true,
            text: matchedRequest
                ? `Requested frequency committed. ${selector.text}`
                : `Committed on ${response.band} at ${formatTestToneFrequencyMhz(response.actual_rf_frequency_hz)} RF (requested values differed). ${selector.text}`
        };
    }

    if (expectedFrequencySource === TEST_TONE_SELECTION_MODES.CUSTOM_RF) {
        if (!EFFECTIVE_WSPR_BAND_NAMES.includes(response.band) ||
            !validCommittedToneFrequency(response.actual_rf_frequency_hz) || !selector.valid) {
            return { applicable: true, valid: false };
        }
        const matchedRequest = expectedRequest?.frequency_hz ===
            response.actual_rf_frequency_hz;
        return {
            applicable: true,
            valid: true,
            text: matchedRequest
                ? `Requested exact RF frequency committed. ${selector.text}`
                : `Committed on ${response.band} at exact ${formatTestToneFrequencyMhz(response.actual_rf_frequency_hz)} RF (different from the request). ${selector.text}`
        };
    }

    return { applicable: false, valid: false };
}

function renderRuntimeStatus(status) {
    renderRuntimeControlStatus();
}

function renderGpioFrequencyCorrection(status) {
    const ppsStatus = document.getElementById("direct-pps-status");
    if (ppsStatus && status) {
        const text = status.frequencyEstimateProvider === "RP1 PPS"
            ? `Direct PPS: ${status.frequencyEstimateQualification}. ${status.frequencyEstimateReason || ""}`
            : "";
        if (ppsStatus.textContent !== text) ppsStatus.textContent = text;
    }
    const panelNode = document.getElementById("gpio_frequency_correction_panel");
    const valueNode = document.getElementById("gpio_frequency_correction_value");
    const detailNode = document.getElementById("gpio_frequency_correction_detail");
    if (!panelNode || !valueNode || !detailNode || !status) {
        return;
    }
    panelNode.hidden = status.transmitBackend === "si5351";
    if (panelNode.hidden) {
        return;
    }

    const displayPpm = correction => {
        if (!correction.available) return null;
        const rounded = correction.correctionPpm.toFixed(3);
        return rounded === "-0.000" ? "0.000" : rounded;
    };
    const transmitting = status.txState === "transmitting";
    const ready = displayPpm(status.gpioCorrectionCandidate);
    const inUse = status.gpioCorrectionCommitted.active ? displayPpm(status.gpioCorrectionCommitted) : null;
    const primary = transmitting ? inUse : ready;
    const label = transmitting ? "Correction in use" : "Correction ready";
    const summary = label + ": " + (primary === null ? "unavailable" : primary + " ppm");
    if (valueNode.textContent !== summary) valueNode.textContent = summary;

    const showEstimate = transmitting && inUse !== null && ready !== null && ready !== inUse;
    detailNode.hidden = !showEstimate;
    const detail = showEstimate ? "Latest estimate: " + ready + " ppm" : "";
    if (detailNode.textContent !== detail) detailNode.textContent = detail;
}

function applyRuntimeStatus(msg) {
    const status = normalizeRuntimeStatus(msg);
    if (!status) {
        return;
    }

    currentRuntimeStatus = status;
    reconcileTestToneStatus(msg.test_tone);
    renderGpioFrequencyCorrection(status);
    const selectedMode =
        typeof selectedConfigMode === "function" ? selectedConfigMode() : "";
    if (status.runtimeMode && !selectedMode) {
        currentRuntimeConfigStatus.mode = status.runtimeMode;
    }
    renderRuntimeStatus(currentRuntimeStatus);
    if (typeof handleRuntimeStatusUpdate === "function") {
        handleRuntimeStatusUpdate(currentRuntimeStatus);
    }
}

function queueRuntimeStatusRefresh(delayMs = 100) {
    if (runtimeStatusRefreshTimer !== null) {
        window.clearTimeout(runtimeStatusRefreshTimer);
    }

    runtimeStatusRefreshTimer = window.setTimeout(() => {
        runtimeStatusRefreshTimer = null;
        getTxState();
    }, delayMs);
}

function updateRuntimeControlConfigStatus(mode, transmitEnabled) {
    if (typeof mode === "string" && mode) {
        currentRuntimeConfigStatus.mode = mode;
    }

    if (transmitEnabled !== undefined) {
        currentRuntimeConfigStatus.transmitEnabled = transmitEnabled;
    }

    renderRuntimeControlStatus();
}

function renderRuntimeControlStatus() {
    const modeNode = document.getElementById("runtime_mode_value");
    const frequencyNode = document.getElementById("runtime_frequency_value");
    const planLabelNode = document.getElementById("runtime_plan_label");
    const planNode = document.getElementById("runtime_wspr_plan_value");

    if (typeof syncStopButtonState === "function") {
        syncStopButtonState();
    }

    if (modeNode) {
        modeNode.textContent = currentRuntimeConfigStatus.mode || "Unknown";
    }

    if (!planNode) {
        return;
    }

    const selectedMode =
        typeof selectedConfigMode === "function" ? selectedConfigMode() : "";
    const currentMode =
        selectedMode ||
        currentRuntimeConfigStatus.mode ||
        (currentRuntimeStatus && currentRuntimeStatus.runtimeMode) ||
        "";

    renderRuntimeFrequencyPane(frequencyNode, currentMode, currentRuntimeStatus);

    if (currentMode === "QRSS" || currentMode === "FSKCW" || currentMode === "DFCW") {
        const configuredMessage = document.getElementById("qrss_message");
        const fallbackMessage =
            configuredMessage && typeof configuredMessage.value === "string"
                ? configuredMessage.value.trim()
                : "";
        const message =
            currentRuntimeStatus && currentRuntimeStatus.cwMessage
                ? currentRuntimeStatus.cwMessage
                : fallbackMessage;
        const nextTransmissionAt =
            currentRuntimeStatus && currentRuntimeStatus.nextTransmissionAt
                ? currentRuntimeStatus.nextTransmissionAt
                : "";
        const transmitEnabled =
            currentRuntimeConfigStatus &&
            currentRuntimeConfigStatus.transmitEnabled === true;
        const isTransmitting =
            currentRuntimeStatus &&
            currentRuntimeStatus.txState === "transmitting";
        const activeCharIndex =
            isTransmitting &&
                Number.isInteger(currentRuntimeStatus.cwActiveCharIndex)
                ? currentRuntimeStatus.cwActiveCharIndex
                : -1;

        if (isTransmitting) {
            if (planLabelNode) {
                planLabelNode.textContent = "Message progression";
            }
            renderCwRuntimeMessage(planNode, message, activeCharIndex);
            planNode.setAttribute("title", message || "No CW message configured.");
        } else {
            if (planLabelNode) {
                planLabelNode.textContent = "Next message at:";
            }
            const idleValue = transmitEnabled
                ? (nextTransmissionAt || "Not scheduled")
                : "Disabled";
            planNode.textContent = idleValue;
            planNode.setAttribute("title", idleValue);
        }
        return;
    }

    if (planLabelNode) {
        planLabelNode.textContent = "Current WSPR plan";
    }

    if (
        currentMode !== "WSPR" ||
        !currentRuntimeStatus ||
        !currentRuntimeStatus.planType
    ) {
        planNode.textContent = "Not available";
        planNode.setAttribute("title", "");
        return;
    }

    let summary = currentRuntimeStatus.planType;
    if (currentRuntimeStatus.frameCount > 1 && currentRuntimeStatus.currentFrame > 0) {
        summary += ` F${currentRuntimeStatus.currentFrame}/${currentRuntimeStatus.frameCount}`;
    }

    const frameIdentity = [
        currentRuntimeStatus.frameCallsign,
        currentRuntimeStatus.frameLocator
    ]
        .filter(Boolean)
        .join(" ");
    if (frameIdentity) {
        summary += ` ${frameIdentity}`;
    }
    if (Number.isFinite(currentRuntimeStatus.powerDbm) && currentRuntimeStatus.powerDbm > 0) {
        summary += ` ${currentRuntimeStatus.powerDbm}dBm`;
    }

    const overallIdentity = [
        currentRuntimeStatus.callsignNormalized,
        currentRuntimeStatus.locatorNormalized
    ]
        .filter(Boolean)
        .join(" ");
    const titleParts = [summary];
    if (overallIdentity) {
        titleParts.push(`Overall: ${overallIdentity}`);
    }
    if (
        currentRuntimeStatus.callsignRaw &&
        currentRuntimeStatus.locatorRaw &&
        (currentRuntimeStatus.callsignRaw !== currentRuntimeStatus.callsignNormalized ||
            currentRuntimeStatus.locatorRaw !== currentRuntimeStatus.locatorNormalized)
    ) {
        titleParts.push(`Raw: ${currentRuntimeStatus.callsignRaw} ${currentRuntimeStatus.locatorRaw}`);
    }
    if (currentRuntimeStatus.timestamp) {
        titleParts.push(`Updated: ${currentRuntimeStatus.timestamp}`);
    }

    planNode.textContent = summary;
    planNode.setAttribute("title", titleParts.join(" | "));
}

function renderRuntimeFrequencyPane(node, currentMode, status) {
    if (!node) {
        return;
    }

    const primaryLabelNode = document.getElementById("runtime_frequency_primary_label");
    const secondaryLabelNode = document.getElementById("runtime_frequency_secondary_label");
    const items = buildRuntimeFrequencyItems(currentMode, status);
    node.replaceChildren();
    node.classList.remove("operation-panel__stack--split");

    if (primaryLabelNode) {
        primaryLabelNode.textContent = runtimeFrequencyPrimaryLabel(currentMode, status);
    }

    if (secondaryLabelNode) {
        secondaryLabelNode.hidden = true;
        secondaryLabelNode.textContent = "";
    }

    if (!items.length) {
        const fallbackNode = document.createElement("div");
        fallbackNode.className = "operation-panel__value";
        fallbackNode.textContent = "Not available";
        node.appendChild(fallbackNode);
        return;
    }

    if (items.length > 1) {
        node.classList.add("operation-panel__stack--split");
        if (secondaryLabelNode) {
            secondaryLabelNode.hidden = false;
            secondaryLabelNode.textContent = currentMode === "WSPR" ? "Randomization" : "Positive shift";
        }
    }

    items.forEach((item) => {
        const itemNode = document.createElement("div");
        itemNode.className = "operation-panel__item";

        const valueNode = document.createElement("div");
        valueNode.className = "operation-panel__item-value";
        valueNode.textContent = item.value;

        itemNode.append(valueNode);
        node.appendChild(itemNode);
    });
}

function runtimeFrequencyPrimaryLabel(currentMode, status) {
    const normalizedMode = typeof currentMode === "string" ? currentMode : "";
    if (normalizedMode !== "WSPR") {
        return ({QRSS: "Carrier", FSKCW: "Space", DFCW: "Dot", TONE: "Carrier target"})[normalizedMode] || "Frequency";
    }

    const txState = status && typeof status.txState === "string"
        ? status.txState
        : "";
    const eventState = status && typeof status.eventState === "string"
        ? status.eventState
        : "";

    if (
        txState === "transmitting" ||
        eventState === "starting" ||
        (status && status.frequencyIsSkip === true && eventState === "skipped")
    ) {
        return "USB dial";
    }

    return "Next USB dial";
}

function buildRuntimeFrequencyItems(currentMode, status) {
    const normalizedMode = typeof currentMode === "string" ? currentMode : "";
    const fallback = typeof getOperationFrequencyFallback === "function"
        ? getOperationFrequencyFallback(normalizedMode)
        : { frequencyHz: 0, offsetHz: 0 };
    const isSkipWindow = status && status.frequencyIsSkip === true;
    const frequencyValue = formatDisplayFrequencyWithSelector(
        isSkipWindow
            ? 0
            : (status && Number.isFinite(status.frequencyHz) && status.frequencyHz > 0
                ? status.frequencyHz
                : fallback.frequencyHz),
        status,
        { skipWindow: isSkipWindow }
    );
    const offsetValue = formatDisplayFrequency(
        status && Number.isFinite(status.offsetHz) && status.offsetHz > 0
            ? status.offsetHz
            : fallback.offsetHz,
        { forceUnit: "Hz" }
    );

    if (normalizedMode === "WSPR") {
        const items = [{ label: "", value: frequencyValue }];
        if (isSkipWindow) return items;

        let placement = "Not available";
        if (currentRuntimeConfigStatus.transmitEnabled === false) {
            placement = "Transmissions disabled";
        } else if (status?.runtimeMode === "WSPR" && status.planType &&
            status.frequencyHz > 0 && Number.isFinite(status.offsetHz)) {
            const offset = status.offsetHz;
            placement = `${offset > 0 ? "+" : ""}${offset.toLocaleString(undefined, {maximumFractionDigits: 4})} Hz`;
        }
        items.push({ label: "", value: placement });
        return items;
    }
    if (normalizedMode === "QRSS") {
        return frequencyValue === "Not available"
            ? []
            : [{ label: "", value: frequencyValue }];
    }
    if (normalizedMode === "FSKCW" || normalizedMode === "DFCW") {
        return [
            { label: "", value: frequencyValue },
            { label: "", value: offsetValue }
        ];
    }

    return [];
}

function formatDisplayFrequency(valueHz, options = {}) {
    if (options.skipWindow === true) {
        return "(Skip)";
    }

    if (!Number.isFinite(valueHz) || valueHz <= 0) {
        return "Not available";
    }

    const forcedUnit = typeof options.forceUnit === "string"
        ? options.forceUnit
        : "";
    const units = [
        { suffix: "Hz", divisor: 1 },
        { suffix: "kHz", divisor: 1e3 },
        { suffix: "MHz", divisor: 1e6 },
        { suffix: "GHz", divisor: 1e9 },
        { suffix: "THz", divisor: 1e12 }
    ];

    let selectedUnit = units[0];
    if (forcedUnit) {
        const matchedUnit = units.find((unit) => unit.suffix === forcedUnit);
        if (matchedUnit) {
            selectedUnit = matchedUnit;
        }
    } else {
        for (const unit of units) {
            if (valueHz / unit.divisor < 1000) {
                selectedUnit = unit;
                break;
            }
            selectedUnit = unit;
        }
    }

    const value = valueHz / selectedUnit.divisor;
    const formatted = value.toLocaleString(undefined, {
        minimumFractionDigits: 0,
        maximumFractionDigits: selectedUnit.suffix === "Hz" ? 4 : 6,
        useGrouping: false
    });
    return `${formatted} ${selectedUnit.suffix}`;
}

function formatSelectorGpioSuffix(status) {
    if (
        !status ||
        status.selectorGpioEnabled !== true ||
        !Number.isInteger(status.selectorGpio) ||
        status.selectorGpio < 0
    ) {
        return "";
    }

    return ` @ GPIO${status.selectorGpio}${status.selectorGpioActiveHigh ? "H" : "L"}`;
}

function formatDisplayFrequencyWithSelector(valueHz, status, options = {}) {
    const frequency = formatDisplayFrequency(valueHz, options);
    if (frequency === "Not available" || frequency === "(Skip)") {
        return frequency;
    }

    return `${frequency}${formatSelectorGpioSuffix(status)}`;
}

function renderCwRuntimeMessage(node, message, activeCharIndex) {
    node.replaceChildren();

    const container = document.createElement("div");
    container.className = "config-runtime-cw-message";

    if (!message) {
        const emptyNode = document.createElement("div");
        emptyNode.className = "config-runtime-cw-message__empty";
        emptyNode.textContent = "No CW message configured.";
        container.appendChild(emptyNode);
        node.appendChild(container);
        return;
    }

    const messageNode = document.createElement("div");
    messageNode.className = "config-runtime-cw-message__text";

    Array.from(message).forEach((character, index) => {
        const charNode = document.createElement("span");
        charNode.className = "config-runtime-cw-message__char";
        const isActive = index === activeCharIndex;
        if (isActive) {
            charNode.classList.add("is-active");
        }
        charNode.textContent = character;
        messageNode.appendChild(charNode);
    });

    container.appendChild(messageNode);
    node.appendChild(container);
}

function getCallerLocation() {
    try {
        const err = new Error();
        const stack = err.stack?.split('\n');

        if (!stack || stack.length < 3) return '';

        // stack[0] = "Error"
        // stack[1] = this function (getCallerLocation)
        // stack[2] = debugConsole
        // stack[3] = actual caller
        const callerLine = stack[3] || stack[2];

        // Chrome format: "    at func (file:line:col)"
        // Firefox: "func@file:line:col"
        const match = callerLine.match(/(?:at\s+)?(.*?)(?:\s+\(|@)(.*):(\d+):\d+\)?/);

        if (!match) return '';

        const func = match[1];
        const file = match[2].split('/').pop();
        const line = match[3];

        return `${func} ${file}:${line}`;
    } catch {
        return '';
    }
}

const CALLER_LOCATION_WIDTH = 36;

const LOG_LEVEL_STYLES = {
    debug: "color: #1f6feb; font-weight: 600;",
    log: "color: #57606a; font-weight: 600;",
    warn: "color: #9a6700; font-weight: 600;",
    error: "color: #cf222e; font-weight: 700;"
};

function normalizeCallerLocation(location) {
    const normalized = typeof location === "string" ? location.trim() : "";

    if (!normalized) {
        return "";
    }

    const lowered = normalized.toLowerCase();
    if (
        lowered === "<anonymous>" ||
        lowered.includes("debugger eval code:") ||
        lowered.includes("eval code:") ||
        lowered.includes("eval at ")
    ) {
        return "";
    }

    return normalized;
}

function formatCallerLocation(location, width = CALLER_LOCATION_WIDTH) {
    const normalized = normalizeCallerLocation(location);

    if (!normalized) {
        return "";
    }

    if (normalized.length > width) {
        if (width <= 3) {
            return normalized.slice(-width);
        }

        return "..." + normalized.slice(-(width - 3));
    }
    return normalized.padEnd(width, " ");
}

/**
 * Logs at the specified level, if it meets or exceeds the
 * configured CONSOLE_LOG_LEVEL.
 *
 * @param {'debug'|'log'|'warn'|'error'} method
 *   The console method to invoke.
 * @param  {...any} args
 *   The message (or messages) to log.
 */
function debugConsole(method, ...args) {
    const levels = ["debug", "log", "warn", "error"];
    const threshold = String(CONSOLE_LOG_LEVEL || "debug").toLowerCase();
    const thresholdIndex = levels.indexOf(threshold);
    const currentLevelIndex = thresholdIndex >= 0 ? thresholdIndex : 0;
    const m = String(method).toLowerCase();
    const methodIndex = levels.indexOf(m);
    const validMethod = methodIndex >= 0 ? m : "log";

    if (methodIndex < currentLevelIndex) {
        return;
    }

    const tags = {
        debug: "[DEBUG]",
        log: "[LOG  ]",
        warn: "[WARN ]",
        error: "[ERROR]"
    };

    const tag = tags[validMethod];
    const consoleMethod =
        typeof console.log === 'function'
            ? console.log.bind(console)
            : null;

    if (!consoleMethod) {
        return;
    }

    const includeLocation =
        validMethod === "debug" ||
        validMethod === "warn" ||
        validMethod === "error";
    let location = "";

    if (includeLocation) {
        try {
            location = normalizeCallerLocation(getCallerLocation());
        } catch {
            location = "";
        }
    }

    const callerField = formatCallerLocation(location);
    const prefix = callerField ? `${callerField} ` : "";
    const style = LOG_LEVEL_STYLES[validMethod] || "";
    const normalizedArgs = args.map((arg) => {
        if (typeof arg === "string") {
            return arg;
        }

        if (arg instanceof Error) {
            return arg.stack || arg.message || String(arg);
        }

        if (arg === null || arg === undefined) {
            return String(arg);
        }

        if (typeof arg === "object") {
            try {
                return JSON.stringify(arg);
            } catch {
                return Object.prototype.toString.call(arg);
            }
        }

        return String(arg);
    });

    try {
        consoleMethod(`%c${tag}%c ${prefix}`, style, "", ...normalizedArgs);
    } catch {
        const fallbackArgs =
            prefix ? [tag, callerField, ...normalizedArgs] : [tag, ...normalizedArgs];
        consoleMethod(...fallbackArgs);
    }
}

/**
 * connectWebSocket
 * ----------------
 * Opens a WebSocket to the configured same-origin proxy path, falls back to
 * the direct backend port if the proxy socket never opens, updates the UI
 * connection state via setConnectionState(), and automatically reconnects if
 * the socket closes or errors out.
 *
 * @param {{proxyUrl: string, directUrl: string, name: string}|string} endpoint
 *   The websocket endpoint definition or URL.
 * @param {number} [reconnectDelay=5000]
 *   Milliseconds to wait before trying to reconnect after a close or error.
 */
function connectWebSocket(endpoint, reconnectDelay = 5000, attemptIndex = 0) {
    if (window.ControllerMode && !window.ControllerMode.transmitter) return null;
    if (attemptIndex === 0) {
        clearWebSocketReconnectTimer();
    }

    if (ws && (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING)) {
        return ws;
    }

    const endpointConfig =
        typeof endpoint === "string"
            ? createEndpointDefinition("socket", endpoint, endpoint)
            : endpoint;
    const usingFallback = attemptIndex > 0;
    const url = usingFallback ? endpointConfig.directUrl : endpointConfig.proxyUrl;
    let opened = false;
    let fallbackStarted = false;

    function getWebSocketFailureReason(errorLike, defaultReason) {
        if (errorLike && typeof errorLike.message === "string" && errorLike.message.trim() !== "") {
            return errorLike.message.trim();
        }

        if (errorLike && typeof errorLike.code === "number") {
            return `close code ${errorLike.code}`;
        }

        return defaultReason;
    }

    function beginWebSocketFallback(reason) {
        if (usingFallback || fallbackStarted) {
            return false;
        }

        fallbackStarted = true;
        warnWebSocketFallback(endpointConfig, reason);
        warnWebSocketFallbackAttempt(endpointConfig);
        ws = null;
        connectWebSocket(endpointConfig, reconnectDelay, 1);
        return true;
    }

    function handleFallbackFailure(reason, errorLike) {
        warnWebSocketFallbackFailure(endpointConfig, reason);

        if (errorLike) {
            debugConsole("error", "WebSocket ❌ error", errorLike);
        } else {
            debugConsole("error", `WebSocket ❌ ${reason}`);
        }

        communicationInterrupted = true;
        reloadAfterReconnectPending = true;
        websocketCurrentlyConnected = false;
        setConnectionState("disconnected");
        syncConnectionAlert();
    }

    function scheduleReconnectFromProxy() {
        if (systemPaused || websocketReconnectTimer !== null) {
            return;
        }

        websocketReconnectTimer = setTimeout(() => {
            websocketReconnectTimer = null;
            connectWebSocket(endpointConfig, reconnectDelay, 0);
        }, reconnectDelay);
    }

    // Notify the UI we’re attempting to connect
    setConnectionState("connecting");
    debugConsole("debug", `WebSocket ▶️ connecting to ${url}`);

    // Create the WebSocket
    try {
        ws = new WebSocket(url);
    } catch (error) {
        if (!usingFallback) {
            const reason = getWebSocketFailureReason(error, "constructor error");
            beginWebSocketFallback(reason);
            return ws;
        }

        handleFallbackFailure(getWebSocketFailureReason(error, "constructor error"), error);
        ws = null;
        scheduleReconnectFromProxy();
        return ws;
    }
    const socket = ws;
    let catalogRequest = null;

    // On open: update UI and log
    socket.addEventListener("open", () => {
        opened = true;
        debugConsole("debug", "WebSocket ▶️ open");
        websocketCurrentlyConnected = true;
        testToneLatestRevision = -1;
        testToneLatestStatus = null;
        websocketConnectedOnce = true;
        armOutageBannerIfReady();
        setConnectionState("connected");
        syncTestToneControlState(isTestToneRuntimeActive());
        const requestedCatalog = !window.ControllerMode || window.ControllerMode.transmitter ? requestWsprBandCatalog(socket) : null;
        if (requestedCatalog) {
            catalogRequest = requestedCatalog;
        }

        const $reload = $("#systemModal .reload-btn");
        if ($reload.is(":visible")) {
            $("#systemModalBody").text("System has restarted, reload page.");
            $reload.prop("disabled", false);
        }

        if (reloadAfterReconnectPending) {
            reloadAfterReconnectPending = false;
            communicationInterrupted = false;
            reloadAllData();
        } else if (communicationInterrupted) {
            communicationInterrupted = false;
            reloadAllData();
        } else {
            getTxState();
            syncConnectionAlert();
            if (isOperationView() && typeof clearOfflineDefaults === "function") {
                clearOfflineDefaults();
            }
        }
    });

    // On message: Try to parse JSON and react to “transmitting” or
    // "tx_state" state
    socket.addEventListener("message", (ev) => {
        if (socket !== ws) return;
        debugConsole("debug", "WebSocket ◀️ message:", ev.data);
        let msg;
        try {
            msg = JSON.parse(ev.data);
        } catch (err) {
            debugConsole("warn", "WebSocket ⚠️ invalid JSON:", err);
            return;
        }

        if (msg.role === "controller-only") {
            void window.ControllerMode?.refresh();
            return;
        }

        if (String(msg.command || "").toLowerCase() === "stop") {
            if (typeof handleStopCommandResponse === "function") {
                handleStopCommandResponse(msg);
            }
            handleTestToneStopDisableResponse(msg);
            return;
        }

        if (msg.command === "reboot" || msg.command === "shutdown") {
            handleMachinePowerResponse(msg);
            return;
        }
        if (msg.machine_power !== undefined) updateMachinePowerCapabilities(msg.machine_power);

        if (msg.command === "tone_start" || msg.command === "tone_end") {
            if (typeof handleTestToneCommandResponse === "function") {
                handleTestToneCommandResponse(msg, socket);
            }
            return;
        }

        if (msg.command === "test_tone_status") {
            reconcileTestToneStatus(msg.test_tone);
            return;
        }

        if (msg.command === "wspr_band_catalog") {
            handleWsprBandCatalogResponse(msg, socket, catalogRequest);
            return;
        }

        if ((msg.type === "transmit" || msg.tx_state !== undefined) && isRuntimeControlView() &&
            window.ControllerMode && !window.ControllerMode.transmitter) return;

        // If the server pushes a “transmit” event:
        if (msg.type === "transmit") {
            applyRuntimeStatus(msg);
            if (msg.state === "starting" || msg.tx_state === "transmitting") {
                const ts = new Date(msg.timestamp);
                setConnectionState("transmitting", ts);
                debugConsole(
                    "debug",
                    "Received transmit event:",
                    msg.state,
                    "tx_state=",
                    msg.tx_state,
                    "at",
                    ts.toString()
                );
            } else if (msg.state === "finished") {
                setConnectionState("connected");
                queueRuntimeStatusRefresh();
                debugConsole(
                    "debug",
                    "Transmit finished at:",
                    new Date(msg.timestamp).toString()
                );
            } else if (
                msg.state === "canceled" ||
                msg.state === "skipped" ||
                msg.state === "stopped"
            ) {
                setConnectionState("connected");
                queueRuntimeStatusRefresh();
                debugConsole(
                    "debug",
                    "Received transmit event:",
                    msg.state,
                    "tx_state=",
                    msg.tx_state
                );
            }
            return;
        }

        // If the server is replying to our get_tx_state command:
        if (msg.tx_state !== undefined) {
            applyRuntimeStatus(msg);
            setConnectionState(msg.tx_state === "transmitting" ? "transmitting" : "connected");
            debugConsole("debug", "Received tx_state reply:", msg.tx_state);
            return;
        }
        // {"state":"reload","timestamp":"2025-04-27T22:25:43Z","type":"configuration"}
        if (msg.type === "configuration" && msg.state === "reload") {
            // Clear any pending retry
            clearPendingPopulateConfigRetry();

            // Reload if it’s been more than 2 min since our last save
            const now = Date.now();
            if (!lastSaveTimestamp || now - lastSaveTimestamp > 2 * 60 * 1000) {
                debugConsole("debug", "Reloading config by notification.");
                populateConfig();
            }
        }

        if (msg.type === "configuration" && msg.state === "reload_failed") {
            const message =
                typeof msg.message === "string" && msg.message.trim()
                    ? msg.message.trim()
                    : "Configuration reload failed.";
            const formattedMessage =
                typeof formatReloadFailureMessage === "function"
                    ? formatReloadFailureMessage(message)
                    : message;
            if (
                typeof shouldSuppressDisabledModeSwitchReloadFailure === "function" &&
                shouldSuppressDisabledModeSwitchReloadFailure(message)
            ) {
                debugConsole(
                    "debug",
                    "Suppressed disabled mode-switch reload failure:",
                    message
                );
                return;
            }
            if (
                typeof handleCwDurationPolicyFailure === "function" &&
                handleCwDurationPolicyFailure(message)
            ) {
                debugConsole(
                    "debug",
                    "Routed CW duration reload failure to Setup validation:",
                    message
                );
                return;
            }
            if (typeof showBackendStatus === "function") {
                showBackendStatus(formattedMessage, "danger", "runtime");
            }
            if (typeof showMessageDialog === "function") {
                showMessageDialog({
                    title: "Configuration Reload Failed",
                    message: formattedMessage,
                    confirmClass: "btn-danger"
                });
            }
        }

        // …any other message types…
    });

    // On error: Log and treat as a disconnection
    socket.addEventListener("error", (err) => {
        if (!opened && beginWebSocketFallback(getWebSocketFailureReason(err, "network error"))) {
            return;
        }

        if (!opened && usingFallback) {
            handleFallbackFailure(getWebSocketFailureReason(err, "network error"), err);
            ws = null;
            scheduleReconnectFromProxy();
            return;
        }

        if (ws !== socket) {
            return;
        }
        debugConsole("error", "WebSocket ❌ error", err);
        if (testToneLifecycleState !== TEST_TONE_LIFECYCLE.IDLE) {
            markTestToneOutcomeUnknown(
                "Controller connection lost. The Test Tone outcome is unknown; End will remain available for recovery after reconnect."
            );
        }
        clearPendingTestToneStartRequest();
        communicationInterrupted = true;
        reloadAfterReconnectPending = true;
        websocketCurrentlyConnected = false;
        invalidateLegacyDriveIdentity();
        if (ws === socket) {
            invalidateWsprBandCatalogAuthorization(
                "WSPR band catalog unavailable while reconnecting. Test Tone Start is disabled."
            );
        }
        setConnectionState("disconnected");
        syncConnectionAlert();
    });

    // On close: Schedule a reconnect
    socket.addEventListener("close", (ev) => {
        const reason = getWebSocketFailureReason(ev, "close before open");

        if (!opened && beginWebSocketFallback(reason)) {
            return;
        }

        if (!opened && usingFallback) {
            handleFallbackFailure(reason);
            ws = null;
            scheduleReconnectFromProxy();
            return;
        }

        if (ws !== socket) {
            return;
        }
        updateMachinePowerCapabilities(null);
        debugConsole(
            "debug",
            `WebSocket 🔌 closed (code=${ev.code}), reconnecting in ${reconnectDelay}ms`
        );
        if (testToneLifecycleState !== TEST_TONE_LIFECYCLE.IDLE) {
            markTestToneOutcomeUnknown(
                "Controller connection lost. The Test Tone outcome is unknown; End will remain available for recovery after reconnect."
            );
        }
        if (ws === socket) {
            invalidateWsprBandCatalogAuthorization(
                "WSPR band catalog unavailable while disconnected or reconnecting. Test Tone Start is disabled."
            );
        }
        clearPendingTestToneStartRequest();
        communicationInterrupted = true;
        reloadAfterReconnectPending = true;
        websocketCurrentlyConnected = false;
        invalidateLegacyDriveIdentity();
        setConnectionState("disconnected");
        syncConnectionAlert();

        scheduleReconnectFromProxy();
    });

    // Return the socket in case the caller wants to send or inspect it
    return ws;
}

/**
 * Request the current transmit state from the server.
 * Server should reply with JSON: { tx_state: true|false }
 */
function getTxState() {
    if (window.ControllerMode && !window.ControllerMode.transmitter) return;
    if (ws && ws.readyState === WebSocket.OPEN) {
        ws.send(JSON.stringify({ command: "get_tx_state" }));
    } else {
        debugConsole("warn", "WebSocket not open; cannot request TX state.");
    }
}

function updateCallsign(forceCallsign) {
    // This function is used across multiple pages. Not all pages include the
    // callsign input, so guard all DOM access to avoid exceptions.
    const $link = $("#wsprnet-link");
    if (!$link.length) {
        return;
    }

    const $text = $link.find(".ms-2");
    const $cs = $("#callsign");
    const isLightweightCallsign = function (value) {
        const trimmed = typeof value === "string" ? value.trim() : "";
        if (!trimmed || /\s/.test(trimmed)) {
            return false;
        }

        return /^(?:[A-Za-z0-9\/]+|<[A-Za-z0-9\/]+>)$/.test(trimmed);
    };

    let callsign = "";

    if (typeof forceCallsign === "string") {
        callsign = forceCallsign.trim();
    } else if ($cs.length && typeof $cs.val() === "string") {
        callsign = $cs.val().trim();
    } else if (window.config && typeof window.config.callsign === "string") {
        callsign = window.config.callsign.trim();
    }

    const isValid = isLightweightCallsign(callsign);

    if ((isValid || !$cs.length) && callsign !== "") {
        $link
            .attr("href", WSPRNET_URL + encodeURIComponent(callsign))
            .attr("title", `${callsign} on WSPRNet`);

        if ($text.length) {
            $text.text(`${callsign} on WSPRNet`);
        }
    } else {
        $link.attr("href", WSPRNET_URL).attr("title", "WSPRNet Database");
        if ($text.length) {
            $text.text("WSPRNet Database");
        }
    }

    // Update Spots For page card header
    if (typeof refreshSpotsHeader === "function") {
        refreshSpotsHeader();
    }
}

function updateWsprryPiVersion(verifiedVersion = null) {
    let versionElement = document.getElementById("versionText");

    if (!versionElement) {
        debugConsole("error", "Version element not found.");
        return;
    }

    function display(response) {
        if (response && response.wspr_version) {
            versionElement.textContent = response.wspr_version;
            versionElement.title = response.wspr_version;
        } else {
            versionElement.textContent = "Service unavailable";
            versionElement.removeAttribute("title");
            debugConsole("error", "Invalid JSON format from version.");
        }
        syncFixedChromeOffsets();
    }
    if (verifiedVersion?.wspr_version) {
        display(verifiedVersion);
        return;
    }
    getJsonWithEndpointFallback(VERSION_ENDPOINT)
        .done(display)
        .fail(function (jqXHR, textStatus, errorThrown) {
            versionElement.textContent = "Service unavailable";
            versionElement.removeAttribute("title");

            debugConsole(
                "error",
                "Error fetching WSPR version: "
                + textStatus
                + (errorThrown ? " (" + errorThrown + ")" : "")
            );
            syncFixedChromeOffsets();
        });
}

function checkUiBuildVersion() {
    if (uiBuildVersionCheckRunning) {
        return;
    }

    uiBuildVersionCheckRunning = true;
    getJsonWithEndpointFallback(UI_IDENTITY_ENDPOINT)
        .done(function (response) {
            if (response && response.installed_ui_build_id) {
                maybePromptForUiRefresh(response);
            }
        })
        .always(function () {
            uiBuildVersionCheckRunning = false;
        });
}

function initUiBuildChangePolling() {
    if (uiBuildPollTimer !== null) {
        return;
    }

    uiBuildPollTimer = window.setInterval(
        checkUiBuildVersion,
        UI_BUILD_POLL_INTERVAL_MS
    );

    document.addEventListener("visibilitychange", () => {
        if (!document.hidden) {
            checkUiBuildVersion();
        }
    });
}

const APT_DISMISSED_KEY = "wsprrypi.aptDismissed";
const APT_MESSAGES = Object.freeze({
    current: "Up to date in the local APT indexes.",
    ahead: "Installed version is newer than the APT candidate.",
    available: "Software update available.",
    held: "A station package is on hold. Review APT holds.",
    blocked: "Update blocked. Review package versions, pins, and dependencies.",
    stale: "Package information is missing or expired. Refresh APT indexes on the station.",
    configuration: "Review the station’s APT subscription and installed packages.",
    unknown: "Unable to determine update status. Check APT on the station.",
    checking: "Checking local APT indexes…",
    disabled: "Automatic checks are off."
});
let aptRequest = null;
const aptLocalOverrides = new Map();
let aptModalVersion = "";
let aptNoticePending = false;

function aptStorage(key) {
    if (aptLocalOverrides.has(key)) return aptLocalOverrides.get(key);
    try { return localStorage.getItem(key) || ""; } catch { return ""; }
}

function setAptStorage(key, value) {
    try {
        localStorage.setItem(key, value);
        aptLocalOverrides.delete(key);
    } catch {
        aptLocalOverrides.set(key, value);
    }
}

function isUpdateCheckDisabled() {
    return aptStorage(UPDATE_CHECK_DISABLED_KEY) === "true";
}

function setUpdateCheckDisabled(disabled) {
    setAptStorage(UPDATE_CHECK_DISABLED_KEY, String(disabled));
    syncAptPreference();
}

function releaseUpdateCheckModalOwnership(modalEl) {
    if (!modalEl) return;
    delete modalEl.dataset.updateCheckActive;
    aptModalVersion = "";
    $(modalEl).off("hidden.bs.modal.updateCheck");
}

function closeAptNotice() {
    const modal = document.getElementById("confirmModal");
    if (modal?.dataset.updateCheckActive === "true") bootstrap.Modal.getInstance(modal)?.hide();
}

function showAptNotice(result) {
    const modal = document.getElementById("confirmModal");
    if (!modal || document.hidden || document.querySelector(".modal.show, .modal-backdrop") ||
        aptStorage(APT_DISMISSED_KEY) === result.candidate) return;
    resetConfirmationDialogState();
    aptModalVersion = result.candidate;
    modal.dataset.updateCheckActive = "true";
    document.getElementById("confirmModalLabel").textContent = "Software Update Available";
    const body = document.getElementById("confirmModalBody");
    const summary = document.createElement("p");
    summary.className = "text-break";
    summary.textContent = `WsprryPi ${result.candidate} is available on the ${result.channel} channel. You have ${result.installed} installed. Use APT on the station to update.`;
    const instructions = document.createElement("a");
    instructions.href = document.getElementById("versionUpdateLink").href;
    instructions.textContent = "Update Instructions";
    instructions.target = "_blank";
    instructions.rel = "noopener";
    const disable = document.createElement("button");
    disable.type = "button";
    disable.id = "disableUpdateChecks";
    disable.className = "btn btn-link btn-sm d-block update-modal__disable-action mt-2";
    disable.textContent = "Never check again (re-enable in About)";
    disable.onclick = () => setUpdateCheckDisabled(true);
    body.replaceChildren(summary, instructions, disable);
    $("#confirmActionBtn").addClass("d-none");
    $("#confirmCancelBtn").text("Dismiss");
    $(modal).one("hidden.bs.modal.updateCheck", () => {
        if (aptModalVersion && !isUpdateCheckDisabled()) {
            setAptStorage(APT_DISMISSED_KEY, aptModalVersion);
        }
        releaseUpdateCheckModalOwnership(modal);
        resetConfirmationDialogState();
    });
    bootstrap.Modal.getOrCreateInstance(modal).show();
}

function aptSummary(result) {
    const text = [APT_MESSAGES[result.status]];
    if (result.channel) text.push("Channel: " + result.channel[0].toUpperCase() + result.channel.slice(1));
    if (result.installed) text.push("Installed: " + result.installed);
    if (result.status === "available") text.push("Available: " + result.candidate);
    if (result.checked) text.push("Checked: " + new Date(result.checked * 1000).toLocaleString());
    return text.join("\n");
}

function renderAptStatus(result) {
    aptNoticePending = false;
    const available = result.status === "available";
    const summary = aptSummary(result);
    for (const el of document.querySelectorAll("#updateCheckStatus, #aboutUpdateStatus")) {
        el.dataset.state = result.status;
        el.textContent = summary;
    }
    document.getElementById("versionUpdateLink").classList.toggle("d-none", !available);
    document.getElementById("versionText").classList.toggle("update-available", available);
    document.getElementById("updateCheckAction")?.classList.toggle("d-none", !available);
    const details = document.getElementById("updateCheckTechnicalList");
    if (details) {
        details.replaceChildren();
        for (const [name, value] of [["Installed", result.installed], ["APT Candidate", result.candidate],
            ["Index Published", result.published && new Date(result.published * 1000).toLocaleString()],
            ["Index Expires", result.expires && new Date(result.expires * 1000).toLocaleString()]]) {
            if (!value) continue;
            const label = document.createElement("dt"), item = document.createElement("dd");
            label.textContent = name;
            item.textContent = value;
            details.append(label, item);
        }
        document.getElementById("updateCheckTechnical").classList.toggle("d-none", !details.children.length);
    }
    if (aptModalVersion && (!available || aptModalVersion !== result.candidate)) {
        aptModalVersion = "";
        closeAptNotice();
    }
    syncFixedChromeOffsets();
}

function aptResult(data) {
    const unknown = {status:"unknown"};
    if (!data || !["current","ahead","available","held","blocked","stale","configuration","unknown"].includes(data.status)) return unknown;
    if (data.status === "unknown") return unknown;
    const version = text => typeof text === "string" && /^[0-9][0-9a-zA-Z.+:~-]{0,127}$/.test(text);
    if (!Number.isSafeInteger(data.checked) || data.checked <= 0 ||
        (data.installed != null && !version(data.installed)) ||
        (data.candidate != null && !version(data.candidate)) ||
        (data.status !== "configuration" || data.channel != null) && !["stable","testing","development"].includes(data.channel)) return unknown;
    if (["current","ahead","available"].includes(data.status) &&
        (!version(data.installed) || !version(data.candidate) ||
        (data.status === "current") !== (data.installed === data.candidate) ||
        !Number.isSafeInteger(data.published) || !Number.isSafeInteger(data.expires) ||
        data.published > data.checked || data.checked >= data.expires)) return unknown;
    return data;
}

async function checkAptUpdates(manual = false) {
    if (!manual && (isUpdateCheckDisabled() || aptRequest)) return;
    aptRequest?.abort();
    const request = new AbortController();
    aptRequest = request;
    const timer = setTimeout(() => request.abort(), 15000);
    if (manual) renderAptStatus({status:"checking"});
    let result = {status:"unknown"};
    try {
        const response = await fetch(APP_BASE_PATH + "/apt-status.php" + (manual ? "?manual=1" : ""),
            {cache:"no-store", credentials:"same-origin", redirect:"error", signal:request.signal});
        if (response.ok) result = aptResult(await response.json());
    } catch { /* The station may be offline. */ }
    finally { clearTimeout(timer); }
    if (aptRequest !== request) return;
    aptRequest = null;
    renderAptStatus(result);
    if (!manual && !isUpdateCheckDisabled() && result.status === "available") {
        aptNoticePending = document.hidden;
        if (!aptNoticePending) showAptNotice(result);
    }
}

function syncAptPreference() {
    const disabled = isUpdateCheckDisabled();
    for (const toggle of document.querySelectorAll("#updateCheckToggle, #updateCheckToggleBtn")) {
        toggle.textContent = disabled ? "Enable automatic checks" : "Disable automatic checks";
    }
    if (disabled) {
        aptRequest?.abort();
        aptRequest = null;
        renderAptStatus({status:"disabled"});
    } else void checkAptUpdates();
}

function initUpdateCheckControls() {
    const about = document.getElementById("aboutUpdates");
    if (about?.dataset.apt !== "yes" || about.dataset.bound) return;
    about.dataset.bound = "true";
    about.classList.remove("d-none");
    document.getElementById("updateCheckPanel")?.classList.remove("d-none");
    for (const id of ["updateCheckToggle", "updateCheckToggleBtn"]) {
        document.getElementById(id)?.addEventListener("click", () => setUpdateCheckDisabled(!isUpdateCheckDisabled()));
    }
    for (const id of ["aboutCheckNow", "updateCheckNowBtn"]) {
        document.getElementById(id)?.addEventListener("click", () => checkAptUpdates(true));
    }
    window.addEventListener("storage", event => {
        if (event.key === UPDATE_CHECK_DISABLED_KEY) syncAptPreference();
        if (event.key === APT_DISMISSED_KEY && event.newValue === aptModalVersion) closeAptNotice();
    });
    syncAptPreference();
    document.addEventListener("visibilitychange", () => {
        if (!document.hidden && aptNoticePending) void checkAptUpdates();
    });
    window.setInterval(() => checkAptUpdates(), 60 * 60 * 1000);
}

function normalizeUiBuildId(value) {
    return typeof value === "string" ? value.trim() : "";
}

function sharedConfirmModalIsVisible() {
    const modalEl = document.getElementById("confirmModal");
    return Boolean(modalEl?.classList.contains("show"));
}

function maybePromptForUiRefresh(versionResponse) {
    const loadedBuildId = normalizeUiBuildId(window.WSPRRYPI_INSTALLED_UI_BUILD_ID);
    const installedBuildId = normalizeUiBuildId(
        typeof versionResponse === "object" && versionResponse !== null
            ? versionResponse.installed_ui_build_id
            : versionResponse
    );

    if (uiRefreshPromptActive && !sharedConfirmModalIsVisible()) {
        uiRefreshPromptActive = false;
    }

    if (
        uiRefreshPromptActive ||
        uiConsistencyDiagnosticActive ||
        !loadedBuildId ||
        !installedBuildId ||
        installedBuildId === loadedBuildId ||
        installedBuildId === dismissedUiRefreshBuildId
    ) {
        return;
    }

    const modalEl = document.getElementById("confirmModal");
    if (!modalEl) {
        debugConsole("warn", "UI refresh prompt deferred because the shared confirmation modal is not available.");
        return;
    }

    const promptShown = showConfirmationDialog({
        title: "UI refresh required",
        message: "The WsprryPi web interface has been updated. Refresh this page to load the new web pages, CSS, and JavaScript.",
        confirmLabel: "Refresh",
        confirmClass: "btn-primary ui-refresh-action",
        cancelLabel: "Cancel",
        onConfirm: () => {
            refreshUiForIdentity(installedBuildId);
        },
        onCancel: () => {
            dismissedUiRefreshBuildId = installedBuildId;
            uiRefreshPromptActive = false;
        },
        onHidden: () => {
            if (uiRefreshPromptActive) {
                dismissedUiRefreshBuildId = installedBuildId;
                uiRefreshPromptActive = false;
            }
        }
    });

    uiRefreshPromptActive = promptShown === true;
}

function refreshUiForIdentity(installedBuildId) {
    const url = new URL(window.location.href);
    const normalizedBuildId = normalizeUiBuildId(installedBuildId);

    if (!normalizedBuildId) {
        return;
    }

    url.searchParams.set(UI_REFRESH_REQUEST_PARAM, normalizedBuildId);

    window.location.replace(url.toString());
}

function showUiConsistencyDiagnostic(expectedBuildId, loadedBuildId) {
    const diagnostic = document.getElementById("uiConsistencyDiagnostic");
    const message = diagnostic?.querySelector(".page-warning__message");

    uiConsistencyDiagnosticActive = true;
    if (!diagnostic || !message) {
        debugConsole("error", "UI consistency could not be confirmed after refresh.");
        return;
    }

    const expected = normalizeUiBuildId(expectedBuildId) || "unavailable";
    const loaded = normalizeUiBuildId(loadedBuildId) || "unavailable";
    message.textContent = `The requested UI identity (${expected}) did not match the page that loaded (${loaded}). The installation may still be changing. Wait for it to finish, then reload this page once.`;
    diagnostic.hidden = false;
}

function checkUiRefreshConvergence() {
    const url = new URL(window.location.href);
    const expectedBuildId = normalizeUiBuildId(
        url.searchParams.get(UI_REFRESH_REQUEST_PARAM)
    );

    if (!expectedBuildId) {
        return true;
    }

    const loadedBuildId = normalizeUiBuildId(window.WSPRRYPI_INSTALLED_UI_BUILD_ID);
    if (!loadedBuildId || loadedBuildId !== expectedBuildId) {
        showUiConsistencyDiagnostic(expectedBuildId, loadedBuildId);
        return false;
    }

    url.searchParams.delete(UI_REFRESH_REQUEST_PARAM);
    if (window.history?.replaceState) {
        window.history.replaceState(null, "", url.toString());
    }
    return true;
}

function updateClocks() {
    const now = new Date();
    // Format HH:MM:SS
    const pad = (n) => String(n).padStart(2, "0");
    const local = [now.getHours(), now.getMinutes(), now.getSeconds()]
        .map(pad)
        .join(":");
    const utc = [now.getUTCHours(), now.getUTCMinutes(), now.getUTCSeconds()]
        .map(pad)
        .join(":");

    // only write the times themselves
    document.getElementById("localTime").textContent = local;
    document.getElementById("utcTime").textContent = utc;

    // schedule next update right after the next full second
    const delay = 1000 - now.getMilliseconds();
    setTimeout(updateClocks, delay);
}

/**
 * toggleButtonLoading
 * -------------------
 * Show just a spinner in the button without changing its width,
 * then restore original text & width when done.
 *
 * @param {HTMLButtonElement} btn
 * @param {boolean} isLoading
 */
function toggleButtonLoading(btn, isLoading) {
    if (isLoading) {
        // first time only: save original content and width
        if (!btn._origNodes) {
            btn._origNodes = Array.from(btn.childNodes).map((node) => node.cloneNode(true));
            btn.dataset.origWidth = btn.offsetWidth;
        }

        // freeze the width so it doesn't collapse
        btn.style.width = btn.dataset.origWidth + "px";
        btn.disabled = true;

        // show only the spinner
        const spinner = document.createElement("span");
        spinner.className = "spinner-border spinner-border-sm";
        spinner.setAttribute("role", "status");
        spinner.setAttribute("aria-hidden", "true");
        btn.replaceChildren(spinner);
    } else {
        // restore text, unfreeze width, re-enable
        if (btn._origNodes) {
            btn.replaceChildren(...btn._origNodes.map((node) => node.cloneNode(true)));
        }
        btn.style.width = ""; // clear the inline width
        btn.disabled = false;

        // clean up our temporary data
        delete btn._origNodes;
        delete btn.dataset.origWidth;
    }
}

function bindTestToneControls() {
    const $modalEl = $("#testToneModal");
    if (!$modalEl.length) {
        return;
    }

    $("#test_tone").off(".testTone").on("click.testTone", clickTestTone);
    $("#testToneStart").off(".testTone").on("click.testTone", onTestToneStart);
    $("#testToneEnd").off(".testTone").on("click.testTone", onTestToneEnd);
    $("#testToneSourceBand, #testToneSourceCustom")
        .off("change.testTone")
        .on("change.testTone", renderTestToneSelection);
    $("#testToneBand").off("change.testTone").on("change.testTone", renderTestToneSelection);
    $("#testToneFrequencyHz").off("input.testTone").on("input.testTone", renderTestToneSelection);
    $modalEl.off("hidden.bs.modal.testTone").on("hidden.bs.modal.testTone", onTestToneEnd);
}

function isTestToneRuntimeActive() {
    return testToneLifecycleState === TEST_TONE_LIFECYCLE.STARTING ||
        testToneLifecycleState === TEST_TONE_LIFECYCLE.ACTIVE ||
        testToneLifecycleState === TEST_TONE_LIFECYCLE.END_PENDING ||
        testToneLifecycleState === TEST_TONE_LIFECYCLE.UNKNOWN;
}

function hasActiveManagedTransmissionForTestTone() {
    if (!currentRuntimeStatus || typeof currentRuntimeStatus !== "object") {
        return false;
    }

    const txState =
        typeof currentRuntimeStatus.txState === "string"
            ? currentRuntimeStatus.txState
            : "";
    const eventState =
        typeof currentRuntimeStatus.eventState === "string"
            ? currentRuntimeStatus.eventState
            : "";

    if (isTestToneRuntimeActive()) {
        return false;
    }

    return txState === "transmitting" || eventState === "starting";
}

function hasEnabledManagedTransmissionForTestTone() {
    return !!(
        currentRuntimeConfigStatus &&
        currentRuntimeConfigStatus.transmitEnabled === true
    );
}

function clearUnresolvedTestToneStartContext() {
    unresolvedTestToneStartContext = null;
    testToneStartQuarantinedSocket = null;
    testToneStartQuarantinedConnectionGeneration = 0;
}

function clearPendingTestToneEndTimeout() {
    if (pendingTestToneEndTimeoutHandle) {
        window.clearTimeout(pendingTestToneEndTimeoutHandle);
        pendingTestToneEndTimeoutHandle = null;
    }
}

function markTestToneOutcomeUnknown(message) {
    clearPendingTestToneEndTimeout();
    for (const id of ["testToneStart", "testToneEnd"]) {
        const button = document.getElementById(id);
        if (button) toggleButtonLoading(button, false);
    }
    testToneLifecycleState = TEST_TONE_LIFECYCLE.UNKNOWN;
    setTestToneExecutionResult(message, "warning");
    syncTestToneControlState(true);
}

function clearPendingTestToneStartRequest() {
    const discardUnresolvedContext = arguments[0] !== false &&
        retainingTestToneStartContextForResponse !== true;
    const wasPending = pendingTestToneStartRequest;
    pendingTestToneStartRequest = false;
    if (pendingTestToneStartTimeoutHandle) {
        window.clearTimeout(pendingTestToneStartTimeoutHandle);
        pendingTestToneStartTimeoutHandle = null;
    }
    if (discardUnresolvedContext) {
        clearUnresolvedTestToneStartContext();
    }
    if (wasPending) {
        syncTestToneControlState(isTestToneRuntimeActive());
    }
}

function quarantineTimedOutTestToneStartRequest() {
    const context = unresolvedTestToneStartContext;
    if (!context || context.socket !== ws ||
        context.connectionGeneration !== wsprBandCatalogConnectionGeneration) {
        clearUnresolvedTestToneStartContext();
        return;
    }

    // Legacy controllers do not echo request IDs. After an unknown timeout,
    // this socket cannot safely issue another Start until it reconnects or replies.
    testToneStartQuarantinedSocket = context.socket;
    testToneStartQuarantinedConnectionGeneration = context.connectionGeneration;
    markTestToneOutcomeUnknown(
        "Test Tone start timed out and the controller outcome is unknown. Wait for a response or reconnect before trying again."
    );
}

function isTestToneStartQuarantinedForCurrentSocket() {
    return testToneStartQuarantinedSocket === ws &&
        testToneStartQuarantinedConnectionGeneration === wsprBandCatalogConnectionGeneration;
}

function markPendingTestToneStartRequest() {
    const payload = arguments[0] || null;
    clearPendingTestToneStartRequest();
    pendingTestToneStartRequest = true;
    const frequencySource = payload &&
        Object.values(TEST_TONE_SELECTION_MODES).includes(payload.frequency_source)
        ? payload.frequency_source
        : "";
    unresolvedTestToneStartContext = Object.freeze({
        frequencySource,
        clientRequestId: payload?.client_request_id || "",
        request: payload && typeof payload === "object"
            ? Object.freeze({ ...payload,
                preview_dial_frequency_hz: wsprBandDialFrequenciesHz[payload.band],
                preview_audio_offset_hz: wsprAudioOffsetHz,
            })
            : null,
        socket: ws,
        connectionGeneration: wsprBandCatalogConnectionGeneration,
    });
    if (frequencySource) {
        pendingTestToneStartTimeoutHandle = window.setTimeout(() => {
            clearPendingTestToneStartRequest(false);
            quarantineTimedOutTestToneStartRequest();
        }, TEST_TONE_COMMAND_TIMEOUT_MS);
        return;
    }
    pendingTestToneStartTimeoutHandle = window.setTimeout(() => {
        clearPendingTestToneStartRequest();
    }, TEST_TONE_COMMAND_TIMEOUT_MS);
}

function setTestToneModalActionBusy(busy) {
    const action = pendingTestToneStopDisableAction;
    const button = action && action.button;
    if (!button) {
        return;
    }

    if (busy) {
        toggleButtonLoading(button, true);
    } else {
        toggleButtonLoading(button, false);
    }
}

function finishTestToneStopDisableAction(success, message = "") {
    setTestToneModalActionBusy(false);
    if (pendingTestToneStopDisableAction &&
        pendingTestToneStopDisableAction.timeoutHandle) {
        window.clearTimeout(pendingTestToneStopDisableAction.timeoutHandle);
    }
    pendingTestToneStopDisableAction = null;

    if (success) {
        if (typeof setTransmitFromBackend === "function") {
            setTransmitFromBackend(false);
        } else {
            $("#transmit").prop("checked", false);
        }
        updateRuntimeControlConfigStatus(null, false);
        if (typeof getTxState === "function") {
            getTxState();
        }
        return;
    }

    const failureMessage = message || "The controller could not stop or disable scheduled transmissions.";
    if (typeof showMessageDialog === "function") {
        showMessageDialog({
            title: "Unable to disable transmissions",
            message: failureMessage,
            acknowledgeLabel: "Close",
            confirmClass: "btn-danger",
        });
    } else {
        debugConsole("error", failureMessage);
    }
}

function testToneRuntimeConnectionUnavailableMessage() {
    if (navigator.onLine === false) {
        return "This browser is offline, so runtime controls cannot reach the controller.";
    }

    return "The controller connection is unavailable right now, so the action could not be completed.";
}

function testToneTransientRuntimeActionMessage(textStatus = "") {
    const normalizedStatus = typeof textStatus === "string"
        ? textStatus.trim().toLowerCase()
        : "";

    if (navigator.onLine === false) {
        return testToneRuntimeConnectionUnavailableMessage();
    }

    if (normalizedStatus === "timeout") {
        return "The controller did not respond before the action timed out. Check connectivity and try again.";
    }

    return testToneRuntimeConnectionUnavailableMessage();
}

function isTestToneTransientNetworkFailure(xhr, textStatus = "") {
    if (navigator.onLine === false) {
        return true;
    }

    const normalizedStatus = typeof textStatus === "string"
        ? textStatus.trim().toLowerCase()
        : "";

    if ((normalizedStatus === "timeout" || normalizedStatus === "error") &&
        (!xhr || typeof xhr.status !== "number" || xhr.status === 0)) {
        return true;
    }

    return !!xhr && typeof xhr.status === "number" && xhr.status === 0;
}

function handleTestToneStopDisableResponse(message) {
    if (!pendingTestToneStopDisableAction ||
        pendingTestToneStopDisableAction.reason !== "active") {
        return;
    }

    const response = message && typeof message === "object" ? message : {};
    const stopSucceeded =
        response.transmit_disabled === true || response.stop_performed === true;
    const responseMessage =
        typeof response.message === "string" && response.message.trim()
            ? response.message.trim()
            : "";

    finishTestToneStopDisableAction(stopSucceeded, responseMessage);
}

function requestTestToneTransmitDisable() {
    return ajaxWithEndpointFallback(SETTINGS_ENDPOINT, {
        type: "PATCH",
        contentType: "application/merge-patch+json",
        timeout: TEST_TONE_COMMAND_TIMEOUT_MS,
        data: JSON.stringify({
            Operation: {
                "Transmit": false,
            },
        }),
    });
}

function disableScheduledTransmissionsForTestTone(reason, actionButton = null) {
    if (globalThis.ConfigurationRecovery?.installationPending) return;
    if (pendingTestToneStopDisableAction) {
        return;
    }

    pendingTestToneStopDisableAction = {
        reason,
        button: actionButton,
    };
    setTestToneModalActionBusy(true);

    if (reason === "active") {
        if (!ws || ws.readyState !== WebSocket.OPEN) {
            finishTestToneStopDisableAction(false, testToneRuntimeConnectionUnavailableMessage());
            return;
        }

        pendingTestToneStopDisableAction.timeoutHandle = window.setTimeout(() => {
            finishTestToneStopDisableAction(
                false,
                "Stop command timed out before the controller confirmed it. Check controller connectivity and runtime state, then try again."
            );
        }, TEST_TONE_COMMAND_TIMEOUT_MS);
        ws.send(
            JSON.stringify({
                command: "stop",
                persist_transmit: true,
            })
        );
        return;
    }

    requestTestToneTransmitDisable()
        .done(function () {
            finishTestToneStopDisableAction(true);
        })
        .fail(function (xhr, textStatus) {
            let message = "Failed to disable scheduled transmissions.";

            if (isTestToneTransientNetworkFailure(xhr, textStatus)) {
                message = testToneTransientRuntimeActionMessage(textStatus);
            } else if (xhr && xhr.responseJSON && typeof xhr.responseJSON.message === "string") {
                message = xhr.responseJSON.message.trim() || message;
            }

            finishTestToneStopDisableAction(false, message);
        });
}

function canStartTestTone() {
    if (globalThis.ConfigurationRecovery?.installationPending) return false;
    return !!(
        ws &&
        ws.readyState === WebSocket.OPEN &&
        websocketCurrentlyConnected === true &&
        wsprBandCatalogAuthorized === true &&
        wsprBandCatalogPendingRequest === null &&
        pendingTestToneStartRequest === false &&
        !isTestToneStartQuarantinedForCurrentSocket() &&
        !isTestToneRuntimeActive() &&
        currentTestToneSelection &&
        currentTestToneSelection.valid === true &&
        currentTestToneSelection.payload &&
        !hasActiveManagedTransmissionForTestTone() &&
        !hasEnabledManagedTransmissionForTestTone()
    );
}

function syncTestToneControlState(toneActive) {
    const shouldEnableStart = toneActive !== true && canStartTestTone();
    $("#testToneStart").prop("disabled", !shouldEnableStart);
    $("#testToneEnd").prop("disabled", toneActive !== true ||
        testToneLifecycleState === TEST_TONE_LIFECYCLE.END_PENDING);
    $("#testToneClose").prop("disabled", false);
}

function showTestToneBlockedModal(reason = "active") {
    const blockedByActive = reason === "active";
    const title = blockedByActive
        ? "Stop and disable transmissions"
        : "Disable transmissions";
    const message =
        "Test tones require scheduled transmissions to be stopped and disabled first.";
    const confirmLabel = blockedByActive ? "Stop and Disable" : "Disable";

    if (typeof showModeChangeGuardModal === "function") {
        showModeChangeGuardModal({
            title,
            message,
            confirmLabel,
            confirmClass: "btn btn-primary",
            cancelLabel: "Cancel",
            onConfirm() {
                const modal = typeof modeChangeGuardModalInstance === "function"
                    ? modeChangeGuardModalInstance()
                    : null;
                if (modal) {
                    modal.hide();
                }
                disableScheduledTransmissionsForTestTone(
                    reason,
                    null
                );
            },
            onCancel() {
            },
        });
        return;
    }

    if (typeof showMessageDialog === "function") {
        showConfirmationDialog({
            title,
            message,
            confirmLabel,
            confirmClass: "btn-primary",
            cancelLabel: "Cancel",
            onConfirm(event) {
                disableScheduledTransmissionsForTestTone(
                    reason,
                    event && event.currentTarget instanceof HTMLElement
                        ? event.currentTarget
                        : null
                );
            },
            onCancel() {
            },
        });
    }
}

function clickTestTone(e) {
    e.preventDefault();
    const btn = this;
    toggleButtonLoading(btn, true);
    setTimeout(() => {
        toggleButtonLoading(btn, false);
    }, 500);
    initializeTestToneSelectionControls();
    updateTestToneFrequencyContext();
    const modalEl = document.getElementById("testToneModal");
    const modal = bootstrap.Modal.getOrCreateInstance(modalEl);
    modalEl.addEventListener("hidden.bs.modal", () => {
        toggleButtonLoading(btn, false);
        if (btn.isConnected) btn.focus();
    }, { once: true });
    modal.show(btn);
}

function onTestToneStart(e) {
    e.preventDefault();
    renderTestToneSelection();
    if (!canStartTestTone()) {
        syncTestToneControlState(false);
        return;
    }
    if (hasActiveManagedTransmissionForTestTone()) {
        showTestToneBlockedModal("active");
        syncTestToneControlState(false);
        return;
    }
    if (hasEnabledManagedTransmissionForTestTone()) {
        showTestToneBlockedModal("enabled");
        syncTestToneControlState(false);
        return;
    }

    const btn = this;
    testToneCommittedDetails = "";
    setTestToneExecutionResult("Sending Test Tone Start; awaiting acceptance.", "info");
    testToneLifecycleState = TEST_TONE_LIFECYCLE.START_PENDING;
    toggleButtonLoading(btn, true);
    syncTestToneControlState(false);
    $("#testToneStart").prop("disabled", true);
    $("#testToneEnd").prop("disabled", true);
    const toneStartPayload = {
        command: "tone_start",
        client_request_id: nextTestToneRequestId(),
        ...testToneFrequencyOverridePayload()
    };
    markPendingTestToneStartRequest(toneStartPayload);

    // Retain the existing shared-sender false-return path for the narrow race
    // where the socket closes after Start gating but before the local send
    // boundary below. It cannot transmit because the socket is already closed.
    if (!ws || ws.readyState !== WebSocket.OPEN) {
        try {
            if (!sendCommand(toneStartPayload)) {
                testToneLifecycleState = TEST_TONE_LIFECYCLE.IDLE;
                clearPendingTestToneStartRequest();
                toggleButtonLoading(btn, false);
                setTestToneExecutionResult(
                    "Test Tone start could not be sent. Check the controller connection and try again.",
                    "danger"
                );
                syncTestToneControlState(false);
                return;
            }
        } catch (error) {
            testToneLifecycleState = TEST_TONE_LIFECYCLE.IDLE;
            clearPendingTestToneStartRequest();
            toggleButtonLoading(btn, false);
            setTestToneExecutionResult(
                "Test Tone start could not be sent. Check the controller connection and try again.",
                "danger"
            );
            syncTestToneControlState(false);
            return;
        }
    }

    const sent = sendTestToneStartPayload(toneStartPayload);
    if (!sent.accepted) {
        testToneLifecycleState = TEST_TONE_LIFECYCLE.IDLE;
        debugConsole("warn", "Test Tone start could not be sent:", sent.error);
        clearPendingTestToneStartRequest();
        toggleButtonLoading(btn, false);
        setTestToneExecutionResult(
            "Test Tone start could not be sent. Check the controller connection and try again.",
            "danger"
        );
        syncTestToneControlState(false);
        return;
    }

    try {
        debugConsole("debug", "Test tone start.", sent.json);
    } catch (error) {
        // Sending already succeeded. Diagnostic failures must not relabel or
        // clear this pending controller request.
    }
}

/**
 * Send a Test Tone Start request with an explicit acceptance boundary.
 *
 * Serialization and WebSocket.send() are the only operations that can make a
 * Start request definitely unsent. Once send() returns, callers must retain
 * their pending request context even if later diagnostics fail.
 */
function sendTestToneStartPayload(payload) {
    if (globalThis.ConfigurationRecovery?.installationPending) return {accepted:false};
    let json;
    try {
        json = JSON.stringify(payload);
    } catch (error) {
        return { accepted: false, error };
    }

    const socket = ws;
    if (!socket || socket.readyState !== WebSocket.OPEN) {
        return { accepted: false };
    }

    try {
        socket.send(json);
    } catch (error) {
        return { accepted: false, error };
    }

    return { accepted: true, json };
}

function onTestToneEnd(e) {
    e.preventDefault();
    if (!isTestToneRuntimeActive() || testToneLifecycleState === TEST_TONE_LIFECYCLE.END_PENDING) {
        syncTestToneControlState(isTestToneRuntimeActive());
        return;
    }

    const btn = this;
    clearPendingTestToneEndTimeout();
    testToneLifecycleState = TEST_TONE_LIFECYCLE.END_PENDING;
    toggleButtonLoading(btn, true);
    $("#testToneStart").prop("disabled", true);
    $("#testToneEnd").prop("disabled", true);
    setTestToneExecutionResult("Ending Test Tone; awaiting cleanup and restoration.", "info");
    pendingTestToneEndRequestId = nextTestToneRequestId();
    let sent = false;
    try { sent = sendCommand({ command: "tone_end", client_request_id: pendingTestToneEndRequestId }); }
    catch (error) { debugConsole("warn", "Test Tone End send failed:", error); }
    if (!sent) {
        testToneLifecycleState = TEST_TONE_LIFECYCLE.UNKNOWN;
        toggleButtonLoading(btn, false);
        setTestToneExecutionResult(
            "Test Tone End could not be sent. The tone may still be active; try End again.",
            "danger"
        );
        syncTestToneControlState(true);
        return;
    }
    pendingTestToneEndTimeoutHandle = window.setTimeout(() => {
        toggleButtonLoading(btn, false);
        markTestToneOutcomeUnknown(
            "Test Tone End timed out and the controller outcome is unknown. End remains available for recovery."
        );
    }, TEST_TONE_COMMAND_TIMEOUT_MS);
}

function validTestToneStatus(status) {
    return status && Number.isSafeInteger(status.generation) && status.generation >= 0 &&
        Number.isSafeInteger(status.revision) && status.revision >= 0 &&
        typeof status.owned === "boolean" &&
        ["idle", "starting", "active", "completed", "failed", "cancelled", "ended", "unknown"].includes(status.state);
}

function reconcileTestToneStatus(status, acceptEqual = false) {
    if (!validTestToneStatus(status) || status.revision < testToneLatestRevision ||
        (!acceptEqual && status.revision === testToneLatestRevision)) return false;
    testToneLatestRevision = status.revision;
    testToneLatestStatus = Object.freeze({ ...status });
    // Keep the operator's End pending until its reply or timeout settles it.
    // Runtime observations remain available for reconciliation after the reply.
    if (testToneLifecycleState === TEST_TONE_LIFECYCLE.END_PENDING && pendingTestToneEndRequestId) return true;
    testToneLifecycleState = status.state === "active" && status.owned
        ? TEST_TONE_LIFECYCLE.ACTIVE
        : status.state === "starting" && status.owned ? TEST_TONE_LIFECYCLE.STARTING
        : status.state === "unknown" || (status.owned && status.state !== "active")
            ? TEST_TONE_LIFECYCLE.UNKNOWN : TEST_TONE_LIFECYCLE.IDLE;
    const text = status.state === "active" ? "Test Tone active (controller runtime confirmed)."
        : status.state === "starting" ? "Test Tone accepted; waiting for runtime confirmation."
        : status.owned && ["completed", "failed", "cancelled"].includes(status.state)
            ? `Test Tone execution ${status.state}; cleanup pending.${status.message ? ` ${status.message}` : ""}`
            : status.message || (status.state === "idle" ? "" : `Test Tone ${status.state}.`);
    if (text) setTestToneExecutionResult(
        `${text}${status.owned && testToneCommittedDetails ? ` ${testToneCommittedDetails}` : ""}`,
        status.state === "failed" ? "danger" : status.state === "unknown" ? "warning"
            : status.state === "active" ? "success" : "info"
    );
    syncTestToneControlState(isTestToneRuntimeActive());
    return true;
}

function handleTestToneCommandResponse(message) {
    const responseSocket = arguments[1] || ws;
    if (responseSocket !== ws) return;
    const response = message && typeof message === "object" ? message : {};
    const command = typeof response.command === "string" ? response.command : "";
    const hasStatus = validTestToneStatus(response.test_tone);
    const pendingStartContext = unresolvedTestToneStartContext &&
        unresolvedTestToneStartContext.socket === responseSocket &&
        unresolvedTestToneStartContext.connectionGeneration === wsprBandCatalogConnectionGeneration
        ? unresolvedTestToneStartContext : null;
    const correlatedStart = pendingStartContext && (!response.client_request_id ||
        response.client_request_id === pendingStartContext.clientRequestId);
    const correlatedEnd = !response.client_request_id ||
        response.client_request_id === pendingTestToneEndRequestId;
    if (command === "tone_start" && testToneLifecycleState === TEST_TONE_LIFECYCLE.END_PENDING) {
        reconcileTestToneStatus(response.test_tone);
        return;
    }
    // Runtime evidence can arrive before this tab's acknowledgment. Settle
    // the correlated request without rolling back the newer observed state.
    if (hasStatus && response.test_tone.revision < testToneLatestRevision) {
        if (command === "tone_start" && correlatedStart) {
            if (response.started === true && response.test_tone.generation === testToneLatestStatus?.generation) {
                const committed = committedTestToneExecutionText(response,
                    pendingStartContext.frequencySource, pendingStartContext.request);
                testToneCommittedDetails = committed.applicable
                    ? committed.valid ? committed.text : "Committed execution details were unavailable or invalid."
                    : "";
            }
            clearPendingTestToneStartRequest();
            const button = document.getElementById("testToneStart");
            if (button) toggleButtonLoading(button, false);
        } else if (command === "tone_end" && correlatedEnd) {
            clearPendingTestToneEndTimeout();
            pendingTestToneEndRequestId = "";
            const button = document.getElementById("testToneEnd");
            if (button) toggleButtonLoading(button, false);
        }
        if (testToneLatestStatus) reconcileTestToneStatus(testToneLatestStatus, true);
        return;
    }
    if (hasStatus && response.test_tone.revision === testToneLatestRevision &&
        !correlatedStart && !(command === "tone_end" && pendingTestToneEndRequestId && correlatedEnd)) return;
    // Other clients' results may carry current runtime evidence, but cannot
    // consume this tab's pending request or open an unsolicited guard dialog.
    if ((command === "tone_start" && !correlatedStart && pendingStartContext) ||
        (command === "tone_end" && !correlatedEnd)) {
        reconcileTestToneStatus(response.test_tone);
        return;
    }
    const startButton = document.getElementById("testToneStart");
    const endButton = document.getElementById("testToneEnd");
    if (!hasStatus && command === "tone_end" && !response.client_request_id && testToneLatestStatus) {
        // A legacy broadcast cannot invalidate newer versioned evidence.
        return;
    }
    if (!hasStatus && command === "tone_start" && response.started !== true &&
        !response.client_request_id && pendingStartContext?.clientRequestId) {
        clearPendingTestToneStartRequest(false);
        testToneStartQuarantinedSocket = responseSocket;
        testToneStartQuarantinedConnectionGeneration = wsprBandCatalogConnectionGeneration;
        markTestToneOutcomeUnknown(`${response.message || "Test Tone Start was rejected."} ` +
            "This response cannot be correlated; use End to recover.");
        return;
    }
    if (command === "tone_start") {
        const locallyRequested = pendingTestToneStartRequest === true && Boolean(correlatedStart);
        if (!correlatedStart && response.started !== true) {
            reconcileTestToneStatus(response.test_tone);
            debugConsole("debug", "Passive test tone start rejection received:", response);
            return;
        }
        if (!correlatedStart && !hasStatus && isTestToneRuntimeActive()) return;
        retainingTestToneStartContextForResponse = true;
        clearPendingTestToneStartRequest();
        if (startButton) toggleButtonLoading(startButton, false);
        if (response.started === true) {
            const committed = committedTestToneExecutionText(response,
                pendingStartContext?.frequencySource, pendingStartContext?.request);
            testToneCommittedDetails = committed.applicable
                ? committed.valid ? committed.text : "Committed execution details were unavailable or invalid."
                : "";
            // Legacy started=true acknowledges a request; it does not establish
            // worker activity. Keep End available until runtime evidence arrives.
            testToneLifecycleState = TEST_TONE_LIFECYCLE.STARTING;
            setTestToneExecutionResult(
                `Test Tone accepted; waiting for runtime confirmation.${testToneCommittedDetails ? ` ${testToneCommittedDetails}` : ""}`,
                committed.applicable && !committed.valid ? "warning" : "info"
            );
            reconcileTestToneStatus(response.test_tone, true);
            syncTestToneControlState(isTestToneRuntimeActive());
        } else {
            testToneLifecycleState = response.already_active === true
                ? TEST_TONE_LIFECYCLE.UNKNOWN : TEST_TONE_LIFECYCLE.IDLE;
            const rejectionMessage = typeof response.message === "string" && response.message.trim()
                ? response.message.trim() : "Test Tone start was rejected by the controller.";
            setTestToneExecutionResult(rejectionMessage, "danger");
            reconcileTestToneStatus(response.test_tone);
            syncTestToneControlState(isTestToneRuntimeActive());
            if (locallyRequested && response.blocked_by_active_transmission === true) {
                showTestToneBlockedModal("active");
            } else if (locallyRequested && response.blocked_by_enabled_transmission === true) {
                showTestToneBlockedModal("enabled");
            }
        }
        clearUnresolvedTestToneStartContext();
        retainingTestToneStartContextForResponse = false;
    } else if (command === "tone_end") {
        // An uncorrelated legacy End arriving during a newer Start cannot prove
        // which transaction it ended. Preserve recovery instead of declaring idle.
        if (!hasStatus && pendingStartContext && !pendingTestToneEndRequestId) {
            markTestToneOutcomeUnknown("An uncorrelated End result arrived during Start. Use End to recover.");
            return;
        }
        clearPendingTestToneEndTimeout();
        pendingTestToneEndRequestId = "";
        if (endButton) toggleButtonLoading(endButton, false);
        if (response.stopped === true || (hasStatus && !response.test_tone.owned &&
            ["idle", "ended", "completed", "cancelled"].includes(response.test_tone.state))) {
            testToneLifecycleState = response.restoration_failed === true
                ? TEST_TONE_LIFECYCLE.UNKNOWN : TEST_TONE_LIFECYCLE.IDLE;
            clearPendingTestToneStartRequest();
            if (startButton) toggleButtonLoading(startButton, false);
            currentRuntimeStatus = null;
            testToneCommittedDetails = "";
            setTestToneExecutionResult(response.message || "Test Tone transaction ended; restoration details unavailable.",
                response.restoration_failed === true || response.status === "error" ? "danger" : "success");
            reconcileTestToneStatus(hasStatus ? {
                ...response.test_tone,
                message: response.test_tone.message || response.message || "Test Tone transaction ended; restoration details unavailable.",
            } : null, true);
            syncTestToneControlState(isTestToneRuntimeActive());
        } else {
            markTestToneOutcomeUnknown(response.message ||
                "Test Tone End was not confirmed. The tone may still be active; use End to recover.");
        }
    }
    if (typeof getTxState === "function") getTxState();
}


/**
 * Send a JSON “command” message over the WebSocket.
 *
 * @param {any} payload
 *   Anything serializable — e.g. a string, object, number, etc.
 */
function sendCommand(payload) {
    if (ws && ws.readyState === WebSocket.OPEN) {
        const msg =
            payload && typeof payload === "object" && !Array.isArray(payload)
                ? payload
                : { command: payload };
        if (globalThis.ConfigurationRecovery?.installationPending &&
            ["tone_start","tone_end","stop","reboot","shutdown"].includes(msg.command)) return false;
        const json = JSON.stringify(msg);
        ws.send(json);
        debugConsole("debug", "WebSocket ▶️ command sent:", json);
        return true;
    } else {
        debugConsole("warn", "WebSocket not open; cannot send command:", payload);
        return false;
    }
}

let machinePowerCapabilities = { reboot: false, power_off: false };
let machinePowerRequestTimer = null;
let machinePowerRequestId = null;
let machinePowerCapabilitiesKnown = false;
function updateMachinePowerCapabilities(value) {
    const valid = value && typeof value === "object" && !Array.isArray(value) &&
        Object.keys(value).sort().join(",") === "power_off,reboot" &&
        typeof value.reboot === "boolean" && typeof value.power_off === "boolean";
    machinePowerCapabilitiesKnown = Boolean(valid);
    machinePowerCapabilities = valid ? value : { reboot: false, power_off: false };
    syncMachinePowerControls();
}
function machinePowerContextBlocked() {
    return window.ControllerMode?.blocked || window.ControllerMode?.active || window.ConfigurationRecovery?.active ||
        window.FleetOperation?.remote();
}
function syncMachinePowerControls(message = "") {
    const busy = pendingSystemAction !== null || window.PicoFirmwareSafety?.locked === true || machinePowerContextBlocked();
    for (const [id, key] of [["rebootButton", "reboot"], ["shutdownButton", "power_off"]]) {
        const button = document.getElementById(id);
        if (button) {
            button.disabled = busy || machinePowerCapabilities[key] !== true;
            button.setAttribute("aria-disabled", String(button.disabled));
        }
    }
    const hint = document.getElementById("machine-power-status");
    if (hint) {
        hint.textContent = window.ControllerMode?.active ? "Machine power controls are unavailable in controller-only mode."
            : message || (machinePowerCapabilities.reboot && machinePowerCapabilities.power_off
            ? "" : machinePowerCapabilitiesKnown ? "Machine reboot and power-off are unavailable on this host." : "Machine power controls are unavailable until host support is confirmed.");
        hint.hidden = !hint.textContent;
    }
}
function handleMachinePowerResponse(reply) {
    if (!["reboot", "shutdown"].includes(reply.command) || reply.command !== pendingSystemAction || reply.client_request_id !== machinePowerRequestId) return;
    clearTimeout(machinePowerRequestTimer);
    pendingSystemAction = null;
    machinePowerRequestId = null;
    if (reply.status === "ok" && reply.requested === true) showSystemModal(reply.command);
    else syncMachinePowerControls(typeof reply.message === "string" ? reply.message : "The machine power request was rejected. WsprryPi remains running.");
}

// Show the system modal for reboot
function handleRebootClick() {
    showSystemModal("reboot");
}

// Show the system modal for shutdown
function handleShutdownClick() {
    showSystemModal("shutdown");
}

// Reload the page
function handleSystemReload() {
    location.reload();
}

// When the system modal finishes hiding
function handleSystemModalHidden() {
    systemPaused = false;
    connectWebSocket(WEBSOCKET_ENDPOINT, WS_RECONNECT);
    schedulePopulateConfigRetry(null, 10000);
}

/**
 * showSystemModal
 * ----------------
 * Shows the “shutdown” or “reboot” modal.
 * - On shutdown: hides Reload button; Exit/X closes the tab.
 * - On reboot: shows Reload button, disabled until WS reconnects; Exit/X hides modal and restarts services.
 *
 * @param {'shutdown'|'reboot'} action
 * @param {boolean} [pause=true]
 */
function showSystemModal(action, pause = true) {
    const msgs = {
        shutdown: "System shutdown has been initiated.",
        reboot: "System reboot has been initiated.",
    };
    const message = msgs[action] || "Action initiated.";

    if (pause) systemPaused = true;
    $("#systemModalBody").text(message);

    const modalEl = document.getElementById("systemModal");
    const sysModal = bootstrap.Modal.getOrCreateInstance(modalEl, {
        backdrop: "static",
        keyboard: !pause,
    });

    const $reloadBtn = $(modalEl).find(".reload-btn");

    if (action === "shutdown") {
        $reloadBtn.hide();
    } else {
        $reloadBtn
            .show()
            .prop("disabled", true) // start disabled
            .off("click")
            .on("click", (e) => {
                e.preventDefault();
                location.reload();
            });
    }

    // Exit button handler
    $(modalEl)
        .off("click", ".exit-btn")
        .on("click", ".exit-btn", () => {
            if (action === "shutdown") {
                window.close();
            } else {
                sysModal.hide();
            }
        });

    // X (hidden) handler
    $(modalEl)
        .off("hidden.bs.modal")
        .on("hidden.bs.modal", () => {
            if (action === "shutdown") {
                window.close();
            } else {
                systemPaused = false;
                connectWebSocket(WEBSOCKET_ENDPOINT, WS_RECONNECT);
                schedulePopulateConfigRetry(null, 10000);
            }
        });

    sysModal.show();
}

// Show the “Are you sure?” question
function openConfirmModal(action, confirmModal) {
    if (machinePowerContextBlocked()) return;
    if (window.PicoFirmwareSafety?.locked === true || pendingSystemAction !== null || machinePowerCapabilities[action === "reboot" ? "reboot" : "power_off"] !== true) {
        syncMachinePowerControls();
        return;
    }
    const hostEpoch = window.ControllerMode?.verificationEpoch;
    const targetEpoch = window.FleetOperation?.selectionEpoch;
    showConfirmationDialog({
        title: "Please Confirm",
        message: action === "reboot"
            ? "Are you sure you want to reboot the system?"
            : "Are you sure you want to shut down the system?",
        confirmLabel: "Yes, proceed",
        confirmClass: "btn-danger",
        onConfirm: () => {
            if (machinePowerContextBlocked() || hostEpoch !== window.ControllerMode?.verificationEpoch ||
                targetEpoch !== window.FleetOperation?.selectionEpoch) return;
            if (window.PicoFirmwareSafety?.locked === true || pendingSystemAction !== null ||
                machinePowerCapabilities[action === "reboot" ? "reboot" : "power_off"] !== true) return;
            machinePowerRequestId = nextTestToneRequestId();
            if (!sendCommand({command: action, client_request_id: machinePowerRequestId})) {
                machinePowerRequestId = null;
                syncMachinePowerControls("The controller is disconnected. No machine power request was sent.");
                return;
            }
            pendingSystemAction = action;
            syncMachinePowerControls("Waiting for the controller to accept the machine power request…");
            machinePowerRequestTimer = setTimeout(() => {
                pendingSystemAction = null;
                machinePowerRequestId = null;
                syncMachinePowerControls("The machine power request is unconfirmed. Check the host before trying again.");
            }, 5000);
        }
    }, confirmModal);
}

function resetConfirmationDialogState() {
    const label = document.getElementById("confirmModalLabel");
    const body = document.getElementById("confirmModalBody");
    const $cancelBtn = $("#confirmCancelBtn");
    const $confirmBtn = $("#confirmActionBtn");

    if (label) {
        label.textContent = "Please Confirm";
    }

    if (body) {
        body.textContent = "";
        body.classList.remove("confirm-modal-body--preformatted");
    }

    $cancelBtn
        .text("Cancel")
        .removeClass("d-none")
        .off("click");
    $confirmBtn
        .attr("class", "btn btn-danger")
        .text("Yes, proceed")
        .off("click");
}

function showConfirmationDialog(options = {}, modalInstance = null) {
    const modalEl = document.getElementById("confirmModal");
    if (!modalEl) {
        if (typeof options.onConfirm === "function") {
            options.onConfirm();
        }
        return false;
    }

    const confirmModal = modalInstance || bootstrap.Modal.getOrCreateInstance(modalEl, {
        backdrop: "static",
        keyboard: false
    });
    const title = typeof options.title === "string" && options.title.trim()
        ? options.title.trim()
        : "Please Confirm";
    const message = typeof options.message === "string" ? options.message : "";
    const preserveLineBreaks = options.preserveLineBreaks === true;
    const confirmLabel = typeof options.confirmLabel === "string" && options.confirmLabel.trim()
        ? options.confirmLabel.trim()
        : "Continue";
    const cancelLabel = typeof options.cancelLabel === "string" && options.cancelLabel.trim()
        ? options.cancelLabel.trim()
        : "Cancel";
    const confirmClass = typeof options.confirmClass === "string" && options.confirmClass.trim()
        ? options.confirmClass.trim()
        : "btn-primary";
    const showCancel = options.showCancel !== false;

    releaseUpdateCheckModalOwnership(modalEl);
    document.getElementById("confirmModalLabel").textContent = title;
    const confirmModalBody = document.getElementById("confirmModalBody");
    confirmModalBody.textContent = message;
    confirmModalBody.classList.toggle(
        "confirm-modal-body--preformatted",
        preserveLineBreaks
    );

    const $cancelBtn = $("#confirmCancelBtn");
    const $confirmBtn = $("#confirmActionBtn");
    $cancelBtn
        .text(cancelLabel)
        .toggleClass("d-none", !showCancel)
        .off("click")
        .on("click", () => {
            if (typeof options.onCancel === "function") {
                options.onCancel();
            }
        });
    $confirmBtn
        .attr("class", `btn ${confirmClass}`)
        .text(confirmLabel)
        .off("click")
        .on("click", () => {
            confirmModal.hide();
            if (typeof options.onConfirm === "function") {
                options.onConfirm();
            }
        });

    $(modalEl)
        .off("hidden.bs.modal.confirmation")
        .one("hidden.bs.modal.confirmation", () => {
            if (typeof options.onHidden === "function") {
                options.onHidden();
            }
        });

    try {
        confirmModal.show();
        return true;
    } catch (error) {
        debugConsole(
            "warn",
            `Unable to show confirmation modal: ${error && typeof error.message === "string" ? error.message : "unknown error"}`
        );
        return false;
    }
}

function showMessageDialog(options = {}) {
    showConfirmationDialog({
        title: options.title || "Notice",
        message: options.message || "",
        confirmLabel: options.acknowledgeLabel || "OK",
        confirmClass: options.confirmClass || "btn-primary",
        preserveLineBreaks: options.preserveLineBreaks === true,
        showCancel: false,
        onConfirm: options.onConfirm
    });
}

// This bridge is intentionally installed only by the focused Node harness. It
// closes over the live script state so tests exercise the production functions
// without recreating a parallel Test Tone state model.
function installWsprryPiTestHooks() {
    if (typeof globalThis === "undefined") {
        return;
    }

    const hooks = globalThis.WSPRRYPI_TEST_HOOKS;
    if (!hooks || hooks.enabled !== true) {
        return;
    }

    const functions = Object.freeze({
        createOperationConfigSnapshot,
        parseConfiguredWsprFrequencyHz,
        validateWsprBandCatalog,
        createTestToneSelection,
        createTestToneSelectionPreview,
        updateWsprBandCatalog,
        requestWsprBandCatalog,
        connectWebSocket,
        initializeTestToneSelectionControls,
        renderTestToneSelection,
        updateTestToneConfigContext,
        testToneDefaultTransmitFrequencyHz,
        testToneFrequencyContextText,
        clickTestTone,
        onTestToneStart,
        onTestToneEnd,
        handleTestToneCommandResponse,
        bindTestToneControls,
        syncTestToneControlState,
        clearPendingTestToneStartRequest,
        markPendingTestToneStartRequest,
        clearTestToneExecutionResult,
        getTxState,
        setConnectionState,
        syncConnectionAlert,
        armOutageBannerIfReady,
        reloadAllData,
        toggleButtonLoading,
        debugConsole,
        showTestToneBlockedModal,
    });

    const inspect = () => Object.freeze({
        catalog: Object.freeze({
            authorized: wsprBandCatalogAuthorized,
            pending: wsprBandCatalogPendingRequest !== null,
            message: wsprBandCatalogStatusMessage,
            offset: wsprAudioOffsetHz,
            dialFrequenciesHz: Object.freeze({ ...wsprBandDialFrequenciesHz }),
            connectionGeneration: wsprBandCatalogConnectionGeneration,
            requestGeneration: wsprBandCatalogRequestGeneration,
            pendingRequestGeneration: wsprBandCatalogPendingRequest?.requestGeneration ?? null,
            timeoutHandle: wsprBandCatalogPendingRequest?.timeoutHandle ?? null,
        }),
        testToneStart: Object.freeze({
            pending: pendingTestToneStartRequest,
            source: unresolvedTestToneStartContext?.frequencySource || "",
            hasUnresolvedContext: unresolvedTestToneStartContext !== null,
            quarantined: ws !== null && isTestToneStartQuarantinedForCurrentSocket(),
            timeoutHandle: pendingTestToneStartTimeoutHandle,
        }),
        testToneLifecycle: Object.freeze({
            state: testToneLifecycleState,
            endTimeoutHandle: pendingTestToneEndTimeoutHandle,
        }),
        selection: currentTestToneSelection,
    });

    const reset = () => {
        clearPendingTestToneStartRequest();
        clearPendingTestToneEndTimeout();
        clearWebSocketReconnectTimer();
        clearWsprBandCatalogPendingRequest();
        if (pendingTestToneStopDisableAction?.timeoutHandle) {
            window.clearTimeout(pendingTestToneStopDisableAction.timeoutHandle);
        }
        pendingTestToneStopDisableAction = null;
        testToneLifecycleState = TEST_TONE_LIFECYCLE.IDLE;
        testToneLatestRevision = -1;
        testToneLatestStatus = null;
        testToneCommittedDetails = "";
        pendingTestToneEndRequestId = "";
        CONSOLE_LOG_LEVEL = "log";
        ws = null;
        websocketCurrentlyConnected = false;
        currentRuntimeStatus = null;
        currentRuntimeConfigStatus = { mode: "", transmitEnabled: null };
        currentTestToneConfigContext = {
            mode: "",
            configuredFrequencyHz: 0,
            wsprFrequencyValue: "",
            cwBaseFrequencyHz: 0,
        };
        currentTestToneSelection = invalidTestToneSelection(
            "Select a Test Tone frequency source."
        );
        wsprBandDialFrequenciesHz = Object.create(null);
        wsprAudioOffsetHz = 0;
        wsprBandCatalogConnectionGeneration = 0;
        wsprBandCatalogRequestGeneration = 0;
        wsprBandCatalogRequestedSockets = new WeakSet();
        wsprBandCatalogPendingRequest = null;
        wsprBandCatalogAuthorized = false;
        wsprBandCatalogStatusMessage =
            "WSPR band catalog unavailable. Test Tone Start is disabled.";
        retainingTestToneStartContextForResponse = false;
    };

    Object.defineProperty(hooks, "bridge", {
        value: Object.freeze({
            functions,
            inspect,
            reset,
            setRuntimeInterlocks(active, enabled) {
                currentRuntimeStatus = active ? { txState: "transmitting" } : null;
                currentRuntimeConfigStatus = {
                    mode: "WSPR",
                    transmitEnabled: enabled === true,
                };
            },
            setConfiguration(mode, wsprFrequencyValue, cwBaseFrequencyHz) {
                updateTestToneConfigContext(mode, wsprFrequencyValue, cwBaseFrequencyHz);
            },
            clearConnectionRecoveryState() {
                communicationInterrupted = false;
                reloadAfterReconnectPending = false;
            },
            setConsoleLogLevelForTest(level) {
                CONSOLE_LOG_LEVEL = typeof level === "string" ? level : "log";
            },
            hasCurrentSocket() {
                return ws !== null && ws !== undefined;
            },
            currentSocketReadyState() {
                return ws && typeof ws.readyState === "number"
                    ? ws.readyState
                    : null;
            },
        }),
        enumerable: false,
        configurable: false,
        writable: false,
    });
}

installWsprryPiTestHooks();


// The PHP shell stays available when the station daemon cannot start.
(function watchStationWarnings() {
    const warnings = document.getElementById('stationWarnings');
    if (!warnings) return;
    let pending = false;
    async function refresh() {
        if (pending || document.hidden) return;
        pending = true;
        try {
            const response = await fetch('index.php?station_warning=1', {
                cache: 'no-store', signal: AbortSignal.timeout(5000)
            });
            if (!response.ok || !response.headers.get('content-type')?.startsWith('text/plain')) return;
            const value = await response.text();
            if (!['', 'route', 'reboot', 'unverified'].includes(value)) return;
            warnings.hidden = value === '';
            for (const section of warnings.querySelectorAll('[data-station-warning]')) {
                section.hidden = section.dataset.stationWarning !== value;
            }
        } catch {
            // Keep the last verified notice across an outage.
        } finally {
            pending = false;
        }
    }
    document.addEventListener('visibilitychange', refresh);
    window.addEventListener('pageshow', refresh);
    window.setInterval(refresh, 15000);
})();
