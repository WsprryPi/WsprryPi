#!/usr/bin/env bash
# Installer globals and service mocks are consumed by the sourced script.
# shellcheck disable=SC2034,SC2329
set -euo pipefail
SCRIPT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
source "$SCRIPT_DIR/../install.sh"
precompiled_original_loge=$(declare -f logE)
precompiled_original_exec=$(declare -f exec_command)
fixture=$(mktemp -d)
trap 'rm -rf "$fixture"' EXIT
logI() { :; }; logE() { :; }; logW() { :; }
expect_failure() { if "$@"; then echo "Expected failure: $*" >&2; exit 1; fi; }
contains_pkg() {
    local package
    for package in "${RESOLVED_APT_PACKAGES[@]}"; do
        [[ "$package" == "$1" ]] && return 0
    done
    return 1
}
# These publication fixtures use opaque old/new markers. The real executable
# probe is covered by application_state_install_shell_test.py.
publication_storage_compatible=true
validate_application_state_executable() {
    [[ "$1" == "$BINARY_STAGE/wsprrypi" && "$publication_storage_compatible" == true ]]
}
# Automatic resolution runs before packages/resources, and explicit builds do
# not consult release metadata. Never compile as a consequence of a failed lookup.
(
    python3() { printf '%s\n' "$selection_fixture"; }
    BINARY_SOURCE=auto
    selection_fixture="release v4.0.0-beta.1 $(printf '%064d' 0)"
    resolve_binary_source
    [[ "$BINARY_SOURCE" == release && "$BINARY_RELEASE_TAG" == v4.0.0-beta.1 ]]
    [[ "$BINARY_RELEASE_SHA256" == "$(printf '%064d' 0)" ]]
    INSTALL_RP1_GPCLK_DKMS=false
    BUILD_RESOURCE_MEMINFO_PATH=/does/not/exist
    preflight_build_resources
    compile_binary() { printf called >"$fixture/unwanted-build"; }
    validate_precompiled_runtime() { :; }
    prepare_install_executable wsprrypi
    [[ ! -e "$fixture/unwanted-build" ]]
    BINARY_SOURCE=auto
    BINARY_RELEASE_TAG=
    selection_fixture=build
    resolve_binary_source
    [[ "$BINARY_SOURCE" == build ]]
    python3() { printf called >"$fixture/unwanted-lookup"; return 17; }
    BINARY_SOURCE=build
    resolve_binary_source
    [[ ! -e "$fixture/unwanted-lookup" ]]
    BINARY_SOURCE=auto
    BUILD_TYPE_OVERRIDE=DEBUG
    resolve_binary_source
    [[ "$BINARY_SOURCE" == build && ! -e "$fixture/unwanted-lookup" ]]
    BUILD_TYPE_OVERRIDE=invalid
    BINARY_SOURCE=auto
    expect_failure resolve_binary_source
    [[ "$BINARY_SOURCE" == auto && ! -e "$fixture/unwanted-lookup" ]]
    BUILD_TYPE_OVERRIDE=
    # shellcheck disable=SC2119
    set_release_build
    [[ "$BINARY_SOURCE" == build && ! -e "$fixture/unwanted-lookup" ]]
    BUILD_TYPE_OVERRIDE=
    BINARY_SOURCE=auto
    DRY_RUN=true
    resolve_binary_source
    [[ "$BINARY_SOURCE" == auto && ! -e "$fixture/unwanted-lookup" ]]
    DRY_RUN=false
    expect_failure resolve_binary_source
    [[ "$BINARY_SOURCE" == auto ]]
)

# Streamed installs delete their temporary checkout before the exit trap.
# Render the result once while the helper exists, including the missing-result
# diagnostic; an exit report must not try to reopen the deleted helper.
(
    FGGLD='' RESET='' FGGRN='' FGRED='' MOVE_UP='' CLEAR_LINE=''
    IS_REPO=false
    DRY_RUN=false
    UI_PUBLICATION_ATTEMPTED=true
    for result_exists in true false; do
        LOCAL_REPO_DIR="$fixture/publication-$result_exists"
        mkdir -p "$LOCAL_REPO_DIR/scripts"
        cat >"$LOCAL_REPO_DIR/scripts/copy_ui.py" <<'PYTHON'
import sys
from pathlib import Path
assert sys.argv[1] == '--render-result'
assert Path(sys.argv[2]).is_file()
print('Fixture publication report')
PYTHON
        UI_PUBLICATION_RESULT_FILE="$fixture/result-$result_exists.json"
        [[ "$result_exists" == false ]] || printf '{}' >"$UI_PUBLICATION_RESULT_FILE"
        UI_PUBLICATION_REPORTED=false
        if ! cleanup_files_in_directories >"$fixture/report-$result_exists" 2>"$fixture/report-error-$result_exists"; then
            cat "$fixture/report-error-$result_exists" >&2
            exit 1
        fi
        [[ ! -d "$LOCAL_REPO_DIR" && "$UI_PUBLICATION_REPORTED" == true ]]
        report_ui_publication_result >>"$fixture/report-$result_exists" 2>>"$fixture/report-error-$result_exists"
        if [[ -s "$fixture/report-error-$result_exists" ]]; then
            cat "$fixture/report-error-$result_exists" >&2
            exit 1
        fi
        if [[ "$result_exists" == true ]]; then
            [[ $(grep -c 'Fixture publication report' "$fixture/report-$result_exists") == 1 ]]
        else
            [[ $(grep -c 'UI replacement issue' "$fixture/report-$result_exists") == 1 ]]
        fi
    done
)

# An outside-checkout invocation must not use an existing directory as its
# selected source. In particular, the nonempty string "false" is not consent
# to reuse its helper, UI, configuration, or service templates.
(
    LOCAL_REPO_DIR="$fixture/existing-source"
    mkdir "$LOCAL_REPO_DIR"
    printf preserved >"$LOCAL_REPO_DIR/sentinel"
    IS_REPO=true
    git_clone
    [[ $(cat "$LOCAL_REPO_DIR/sentinel") == preserved ]]
    IS_REPO=false
    SUDO_USER='fixture-user'
    REPO_BRANCH=selected-branch
    GIT_CLONE=https://example.invalid/selected-source.git
    runuser() { command mktemp -d "$fixture/source.XXXXXXXX"; }
    exec_command() {
        shift
        [[ "$1" == runuser && "$2" == -u && "$3" == fixture-user &&
           "$4" == -- && "$5" == git && "$6" == clone && "$7" == -b &&
           "$8" == selected-branch && "$9" == "$GIT_CLONE" &&
           "${10}" == "$LOCAL_REPO_DIR" ]] || return 1
        mkdir -p "$LOCAL_REPO_DIR"
        printf invoked >"$fixture/clone-invoked"
    }
    git_clone
    [[ -f "$fixture/clone-invoked" && "$INSTALL_SOURCE_READY" == true ]]
    [[ $(cat "$fixture/existing-source/sentinel") == preserved ]]
    staging="$INSTALL_SOURCE_DIR"
    git_clone
    cleanup_install_source
    [[ ! -e "$staging" && -f "$fixture/existing-source/sentinel" ]]

)
INSTALL_RP1_GPCLK_DKMS=false
NO_WEB=true
BINARY_SOURCE=local
for runtime_packages in 'libgpiod2 libssl3' 'libgpiod3 libssl3t64'; do
    read -r -a BINARY_RUNTIME_PACKAGES <<<"$runtime_packages"
    resolve_apt_package_list
    for bad in build-essential libssl-dev libsystemd-dev libgpiod-dev libavahi-client-dev libavahi-common-dev apache2 php; do
        ! contains_pkg "$bad" || exit 1
    done
    for good in python3 age chrony binutils libavahi-client3 "${BINARY_RUNTIME_PACKAGES[@]}"; do
        contains_pkg "$good" || exit 1
    done
done
BUILD_RESOURCE_MEMINFO_PATH=/does/not/exist
preflight_build_resources
BINARY_SOURCE=build
resolve_apt_package_list
contains_pkg build-essential
BINARY_SOURCE=local
INSTALL_RP1_GPCLK_DKMS=true
resolve_apt_package_list
contains_pkg build-essential
contains_pkg dkms
INSTALL_RP1_GPCLK_DKMS=false
BINARY_SOURCE=bad
expect_failure validate_binary_options
BINARY_SOURCE=local
BINARY_RELEASE_TAG=v1
expect_failure validate_binary_options
BINARY_SOURCE=release
BINARY_RELEASE_TAG='../../bad'
expect_failure validate_binary_options
BINARY_RELEASE_TAG=v1
BINARY_PATH=/local
expect_failure validate_binary_options
BINARY_PATH=""; BINARY_RELEASE_TAG=""; BINARY_SOURCE=local
validate_binary_options
ACTION=uninstall
expect_failure validate_binary_options
ACTION=install
# Real file replacement in a fixture, with only service and root-ownership calls mocked.
BINARY_INSTALL_DIR="$fixture/bin"; BINARY_STAGE="$fixture/stage"
LOCAL_REPO_DIR="$fixture/repo"
mkdir -p "$BINARY_INSTALL_DIR" "$BINARY_STAGE" "$LOCAL_REPO_DIR/docs/licenses/botan"
cp "$SCRIPT_DIR/../../docs/licenses/botan/BSD-2-Clause.txt" "$LOCAL_REPO_DIR/docs/licenses/botan/BSD-2-Clause.txt"
printf old > "$BINARY_INSTALL_DIR/wsprrypi"
printf WSPRRYPI_UPGRADE_IDLE > "$BINARY_STAGE/wsprrypi"
LOCAL_SYSTEMD_DIR="$SCRIPT_DIR/../../systemd"
eval "$(declare -f arm_upgrade_idle | sed '1s/arm_upgrade_idle/test_arm_upgrade_idle/')"
arm_upgrade_idle() { test_arm_upgrade_idle "$fixture/upgrade-unit"; }
systemctl() {
    printf '%s ' "$@" >> "$fixture/services"; printf '\n' >> "$fixture/services"
    [[ "$1" != is-active || "${!#}" == "$WSPR_SERVICE" ]]
}
install() {
    local args=("$@") destination="${!#}"
    # Notice installation stays inside this fixture too; never touch /usr/local.
    destination="${destination//\/usr\/local\/share\/licenses\/wsprrypi/$fixture/licenses}"
    if [[ "$1" == -d ]]; then command mkdir -p "$destination"
    else command cp "${args[${#args[@]}-2]}" "$destination"; fi
}
exec_command() {
    shift
    local args=() arg
    for arg in "$@"; do
        [[ -z "$arg" || "$arg" == "debug" ]] || args+=("$arg")
    done
    "${args[@]}"
}
DRY_RUN=true
manage_exe wsprrypi
[[ $(cat "$BINARY_INSTALL_DIR/wsprrypi") == old ]]
[[ ! -e "$fixture/services" ]]
DRY_RUN=false
publication_storage_compatible=false
expect_failure manage_exe wsprrypi
[[ $(cat "$BINARY_INSTALL_DIR/wsprrypi") == old && ! -e "$fixture/services" ]]
publication_storage_compatible=true
mv "$LOCAL_REPO_DIR/docs/licenses/botan/BSD-2-Clause.txt" "$fixture/held-notice"
expect_failure manage_exe wsprrypi
[[ $(cat "$BINARY_INSTALL_DIR/wsprrypi") == old && ! -e "$fixture/services" ]]
mv "$fixture/held-notice" "$LOCAL_REPO_DIR/docs/licenses/botan/BSD-2-Clause.txt"
printf WSPRRYPI_ROUTE_RESTORE_IDLE > "$BINARY_STAGE/wsprrypi"
expect_failure manage_exe wsprrypi
[[ $(cat "$BINARY_INSTALL_DIR/wsprrypi") == old && ! -e "$fixture/services" ]]
[[ -z "$BINARY_PREVIOUS" ]]
printf WSPRRYPI_UPGRADE_IDLE > "$BINARY_STAGE/wsprrypi"
mkdir -p "$fixture/upgrade-unit"
policy="$fixture/upgrade-unit/90-wsprrypi-upgrade-idle.conf"
printf '[Service]\nEnvironment=CUSTOM=1\n' > "$policy"
expect_failure test_arm_upgrade_idle "$fixture/upgrade-unit"
grep -Fxq 'Environment=CUSTOM=1' "$policy"
printf '%s\n' '[Service]' 'Environment=WSPRRYPI_UPGRADE_IDLE=1 WSPRRYPI_ROUTE_RESTORE_IDLE=1' > "$policy"
test_arm_upgrade_idle "$fixture/upgrade-unit"
cmp "$policy" "$LOCAL_SYSTEMD_DIR/upgrade-idle.conf"
(
    LOCAL_SYSTEMD_DIR="$fixture/removed-checkout"
    printf 'Environment=CUSTOM=1\n' >> "$policy"
    expect_failure finish_upgrade_idle
    grep -Fxq 'Environment=CUSTOM=1' "$policy"
    cp "$SCRIPT_DIR/../../systemd/upgrade-idle.conf" "$policy"
    finish_upgrade_idle
    [[ ! -e "$policy" && -z "$UPGRADE_IDLE_POLICY" ]]
)
manage_exe wsprrypi
cmp "$fixture/licenses/BOTAN-LICENSE.txt" "$LOCAL_REPO_DIR/docs/licenses/botan/BSD-2-Clause.txt"
[[ $(cat "$BINARY_INSTALL_DIR/wsprrypi") == WSPRRYPI_UPGRADE_IDLE ]]
[[ "$WAS_RUNNING" == true ]]
rollback_executable
[[ $(cat "$BINARY_INSTALL_DIR/wsprrypi") == old ]]
# Failed publication preserves the old file and keeps it stopped.
mv() { return 1; }
expect_failure manage_exe wsprrypi
[[ $(cat "$BINARY_INSTALL_DIR/wsprrypi") == old ]]
! grep -q '^start ' "$fixture/services"
unset -f mv
# A failed rollback must retain the only recovery copy.
BINARY_INSTALLED=true
systemctl() { [[ "$1" == is-active && "${!#}" == "$WSPR_SERVICE" ]]; }
expect_failure rollback_executable
[[ "$BINARY_INSTALLED" == recovery-failed ]]
expect_failure restore_daemon_state
previous="$BINARY_PREVIOUS"
cleanup_precompiled_executable
[[ -f "$previous" ]]
BINARY_INSTALLED=false
cleanup_precompiled_executable
[[ ! -e "$BINARY_STAGE/wsprrypi" ]]
REBOOT=true
DRY_RUN=false
flag_need_reboot </dev/null >"$fixture/reboot-notice" 2>"$fixture/reboot-errors"
[[ ! -s "$fixture/reboot-errors" ]]
grep -q 'sudo reboot' "$fixture/reboot-notice"
# Real wrapper output must track actual executable publication and recovery.
# Only ownership installation and service calls are mocked; file movement is real.
(
    eval "$precompiled_original_exec"
    FGGLD='' RESET='' FGGRN='' FGRED='' MOVE_UP='' CLEAR_LINE=''
    ACTION=install
    DRY_RUN=false
    BINARY_SOURCE=local
    BINARY_STAGE="$fixture/logging-stage"
    BINARY_INSTALL_DIR="$fixture/logging-bin"
    BINARY_INSTALLED=false
    mkdir -p "$BINARY_STAGE" "$BINARY_INSTALL_DIR"
    printf WSPRRYPI_UPGRADE_IDLE >"$BINARY_STAGE/wsprrypi"
    printf old >"$BINARY_INSTALL_DIR/wsprrypi"
    systemctl() {
        printf '%s\n' "$1" >>"$fixture/logging-services"
        [[ "$1" != is-active || "${!#}" == "$WSPR_SERVICE" ]]
    }
    manage_exe wsprrypi >"$fixture/publication-console"
    [[ $(cat "$BINARY_INSTALL_DIR/wsprrypi") == WSPRRYPI_UPGRADE_IDLE && "$BINARY_INSTALLED" == true ]]
    grep -Fq "Complete: Stage executable for $BINARY_INSTALL_DIR/wsprrypi." "$fixture/publication-console"
    grep -Fq "Complete: Back up existing executable at $BINARY_INSTALL_DIR/wsprrypi." "$fixture/publication-console"
    grep -Fq "Complete: Install executable at $BINARY_INSTALL_DIR/wsprrypi." "$fixture/publication-console"
    rollback_executable >"$fixture/recovery-console"
    [[ $(cat "$BINARY_INSTALL_DIR/wsprrypi") == old && "$BINARY_INSTALLED" == false ]]
    grep -Fq "Complete: Restore previous executable at $BINARY_INSTALL_DIR/wsprrypi." "$fixture/recovery-console"
    # A failed rename must report failure without claiming publication.
    mv() { return 27; }
    restore_daemon_state() { printf restored >"$fixture/logging-restored"; }
    expect_failure manage_exe wsprrypi >"$fixture/publication-failure" 2>"$fixture/publication-error"
    [[ $(cat "$BINARY_INSTALL_DIR/wsprrypi") == old && "$BINARY_INSTALLED" == false ]]
    [[ -f "$fixture/logging-restored" ]]
    grep -Fq "Failed: Install executable at $BINARY_INSTALL_DIR/wsprrypi." "$fixture/publication-failure"
    if grep -Fq "Complete: Install executable at $BINARY_INSTALL_DIR/wsprrypi." "$fixture/publication-failure"; then
        echo 'Failed publication claimed completion' >&2
        exit 1
    fi
    unset -f mv
    cleanup_precompiled_executable
)
# Exercise helper failures through the real logger, without running the
# installer, package manager, application, or system services.
(
    eval "$precompiled_original_loge"
    LOG_FILE="$fixture/precompiled.log"
    LOG_OUTPUT=both
    LOG_LEVEL=INFO
    USE_CONSOLE=true
    export TERM=xterm
    init_log() { :; }
    setup_log
    BINARY_SOURCE=local
    BINARY_STAGE="$fixture/stage"
    LOCAL_REPO_DIR="$fixture/repo"
    SUDO_USER=pi
    DRY_RUN=false
    python3() {
        printf 'partial result\n'
        printf 'Precompiled executable rejected: unsupported libraries for bookworm: [libunknown.so.1]\nsecond diagnostic\n' >&2
        return 23
    }
    BINARY_VERSION=stale
    if validate_precompiled_runtime >"$fixture/helper-console" 2>"$fixture/helper-stderr"; then
        echo 'Expected runtime validation failure' >&2
        exit 1
    fi
    [[ -z "$BINARY_VERSION" && ! -s "$fixture/helper-stderr" ]]
    for destination in "$fixture/helper-console" "$LOG_FILE"; do
        grep -Eq '\[ERROR\].*unsupported libraries for bookworm' "$destination"
        grep -Eq '\[ERROR\].*second diagnostic' "$destination"
    done
    # Dry-run basic checks use the same error route.
    mkdir -p "$LOCAL_REPO_DIR/scripts"
    touch "$LOCAL_REPO_DIR/scripts/precompiled_binary.py"
    DRY_RUN=true
    if prepare_precompiled_executable >"$fixture/dry-console" 2>"$fixture/dry-stderr"; then
        echo 'Expected dry-run validation failure' >&2
        exit 1
    fi
    [[ ! -s "$fixture/dry-stderr" ]]
    grep -Eq '\[ERROR\].*unsupported libraries' "$fixture/dry-console"
    # Successful multiline fields retain exact argv and contain no log text.
    python3() {
        [[ "$1" == 'helper path' && "$2" == 'argument with spaces' ]]
        printf 'libgpiod2\nlibssl3\n'
    }
    packages=''
    run_precompiled_helper packages 'helper path' 'argument with spaces' >"$fixture/success-console" 2>"$fixture/success-stderr"
    [[ "$packages" == $'libgpiod2\nlibssl3' ]]
    [[ ! -s "$fixture/success-console" && ! -s "$fixture/success-stderr" ]]
    # Silent helper failures still produce a logged explanation and preserve
    # their status while clearing any stale result.
    python3() { return 23; }
    helper_status=0
    run_precompiled_helper packages helper >"$fixture/silent-console" || helper_status=$?
    [[ "$helper_status" == 23 && -z "$packages" ]]
    grep -Eq '\[ERROR\].*helper failed \(status 23\)' "$fixture/silent-console"
)
printf 'precompiled installer tests: PASS\n'
