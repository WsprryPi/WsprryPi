const assert = require("assert");
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const sitePath = path.resolve(__dirname, "..", "..", "WsprryPi-UI", "data", "site.js");
const siteSource = fs.readFileSync(sitePath, "utf8");

function jqueryStub() {
    const chain = {};
    for (const method of [
        "addClass",
        "attr",
        "off",
        "on",
        "one",
        "prop",
        "removeClass",
        "text",
        "toggleClass",
    ]) {
        chain[method] = () => chain;
    }
    chain.is = () => false;
    chain.length = 0;
    return chain;
}

const context = {
    URL,
    console,
    setInterval: () => 0,
    setTimeout: () => 0,
    clearInterval: () => {},
    clearTimeout: () => {},
    window: {
        WSPRRYPI_PATHS: {},
        location: {
            href: "http://localhost/",
            origin: "http://localhost",
            protocol: "http:",
            hostname: "localhost",
        },
        addEventListener: () => {},
        setInterval: () => 0,
        localStorage: {
            getItem: () => null,
            setItem: () => {},
            removeItem: () => {},
        },
        open: () => {},
    },
    document: {
        addEventListener: () => {},
        querySelector: () => null,
        querySelectorAll: () => [],
        getElementById: () => null,
        createElement: () => ({
            appendChild: () => {},
            classList: {
                add: () => {},
                remove: () => {},
                toggle: () => {},
            },
            dataset: {},
            setAttribute: () => {},
        }),
        createTextNode: () => ({}),
        documentElement: {
            classList: {
                add: () => {},
                remove: () => {},
                toggle: () => {},
            },
            style: {
                setProperty: () => {},
            },
        },
    },
    bootstrap: {
        Modal: {
            getOrCreateInstance: () => ({
                hide: () => {},
                show: () => {},
            }),
        },
    },
    $: jqueryStub,
};
context.window.document = context.document;

vm.createContext(context);
vm.runInContext(siteSource, context);

// Debian, not browser semver or branch metadata, decides eligibility.
assert(!/api\.github\.com|fetchGithub|compareSemanticVersions/.test(siteSource));
const result = {status:"available", installed:"4.0.0~rc.2.8-1+trixie.1",
    candidate:"4.0.0~rc.2.8-2+trixie.1", channel:"testing",
    published:100, checked:120, expires:180};
assert.equal(context.aptResult(result).status,"available");
for (const change of [{installed:null},{candidate:result.installed},{candidate:"<tag>"},
    {channel:"devel"},{expires:119},{published:121},{checked:"100"},{status:"update_available"}]) {
    assert.equal(context.aptResult({...result,...change}).status,"unknown");
}
for (const status of ["held","blocked","stale","configuration","unknown"])
    assert.equal(context.aptResult({...result,status}).status,status);
assert.equal(context.aptResult({updateAvailable:true, targetHeadSha:"abc"}).status,"unknown");
assert.equal(context.aptResult(null).status,"unknown");

// Retain the independent UI identity and convergence regression checks.
{
    const originalGetElementById = context.document.getElementById;
    let promptAttempts = 0;
    let promptOptions = null;
    let refreshModalVisible = false;
    context.window.WSPRRYPI_INSTALLED_UI_BUILD_ID = "loaded-build";
    context.document.getElementById = (id) => {
        if (id === "confirmModal") {
            return {
                classList: {
                    contains: () => refreshModalVisible,
                },
            };
        }
        return originalGetElementById(id);
    };
    context.showConfirmationDialog = (options) => {
        promptAttempts += 1;
        promptOptions = options;
        assert.strictEqual(options.title, "UI refresh required");
        assert.strictEqual(options.confirmLabel, "Refresh");
        refreshModalVisible = true;
        return true;
    };

    context.maybePromptForUiRefresh({
        installed_ui_build_id: "loaded-build",
    });
    assert.strictEqual(promptAttempts, 0, "a stable installed identity must not prompt");

    context.maybePromptForUiRefresh({
        ui_build_id: "service-build",
        ui_version: "9.9.9",
    });
    assert.strictEqual(promptAttempts, 0, "service version metadata must not prompt");

    context.maybePromptForUiRefresh({
        installed_ui_build_id: "changed-build",
    });
    assert.strictEqual(promptAttempts, 1, "an installed-file change must prompt once");
    context.maybePromptForUiRefresh({ installed_ui_build_id: "changed-build" });
    assert.strictEqual(promptAttempts, 1, "an active prompt must not repeat");

    let replacedUrl = "";
    context.window.location.replace = (url) => { replacedUrl = url; };
    promptOptions.onConfirm();
    assert.ok(replacedUrl.includes("ui_refresh=changed-build"), "refresh must cache-bust with the new installed identity");

    refreshModalVisible = false;
    promptOptions.onCancel();
    context.maybePromptForUiRefresh({ installed_ui_build_id: "changed-build" });
    assert.strictEqual(promptAttempts, 1, "a dismissed identity must stay suppressed while stable");

    let historyUrl = "";
    context.window.history = { replaceState: (_state, _title, url) => { historyUrl = url; } };
    context.window.location.href = "http://localhost/?ui_refresh=loaded-build";
    assert.strictEqual(context.checkUiRefreshConvergence(), true);
    assert.ok(!historyUrl.includes("ui_refresh"), "successful convergence must remove the refresh token");

    let diagnosticMessage = "";
    const diagnostic = {
        hidden: true,
        querySelector: (selector) => {
            assert.strictEqual(selector, ".page-warning__message", "the diagnostic must populate the shared warning message");
            return { set textContent(value) { diagnosticMessage = value; } };
        },
    };
    context.document.getElementById = (id) => id === "uiConsistencyDiagnostic"
        ? diagnostic
        : originalGetElementById(id);
    context.window.location.href = "http://localhost/?ui_refresh=requested-build";
    assert.strictEqual(context.checkUiRefreshConvergence(), false);
    assert.strictEqual(diagnostic.hidden, false, "failed convergence must reveal the page warning");
    assert.ok(diagnosticMessage.includes("requested-build"));
    assert.ok(diagnosticMessage.includes("loaded-build"));
    context.maybePromptForUiRefresh({ installed_ui_build_id: "another-build" });
    assert.strictEqual(promptAttempts, 1, "a convergence diagnostic must replace further prompts");

    context.document.getElementById = originalGetElementById;
}
console.log("PASS APT status validation and independent UI build refresh");
