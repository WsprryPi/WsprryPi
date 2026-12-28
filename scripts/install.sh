#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Copyright © 2023 - 2026 Lee C. Bussy
# The controller path must work with macOS Bash 3.2.
if [[ -n ${BASH_SOURCE[0]:-} && ${BASH_SOURCE[0]} != "$0" ]]; then
    echo 'Run install.sh directly.' >&2
    return 1
fi
set -euo pipefail

fail() { echo "$1" >&2; exit 1; }

main() {
    local directory=- user home digest entry arg
    local -a build_flags=()
    if [[ -n $1 ]]; then
        directory=$(cd -- "$(dirname -- "$1")" && pwd -P)
    fi
    shift
    [[ ${DRY_RUN:-false} == false && ${ACTION:-install} == install ]] ||
        fail 'No changes made. Use APT for removal or a simulated transaction.'
    [[ -z ${BINARY_RELEASE_TAG:-} && ${BINARY_SOURCE:-auto} == auto ]] ||
        fail 'Historical release pins and BINARY_SOURCE are unsupported. Use station options.'
    [[ ${NO_WEB:-false} == false ]] || fail 'Use --core-only instead of NO_WEB.'
    if [[ ${1:-} == --controller-only ]]; then
        shift
        [[ $directory != - ]] || fail 'Controller installation requires a local checkout.'
        case $(uname -s) in
            Darwin) entry=controller_macos.py ;;
            Linux)  entry=controller_linux.py ;;
            *) fail 'Use the native controller installer for this platform.' ;;
        esac
        exec /usr/bin/python3 -B "$directory/$entry" "$@"
    fi
    for arg in "$@"; do
        case $arg in
            --controller-only) fail '--controller-only must be the first installer argument.' ;;
            --release-tag|--release-tag=*|--binary-source=release|release)
                fail 'Historical release pins are unsupported. Use a station channel or ordinary APT.' ;;
            --uninstall) fail 'Use APT to remove station packages.' ;;
        esac
    done
    case ${1:-} in
        -h|--help)
            cat <<'HELP'
Enroll new stations or convert script installations on Raspberry Pi OS.
Usage: install.sh [--full | --core-only | --repository-only] [--no-rp1]
                  [--channel stable|testing|development]
Full includes the web service. --no-web is an alias for --core-only.
Fresh installations default to testing. Existing channels are preserved.
Fresh supported Pi 5 and CM5 stations install RP1 and matching headers.
Use --no-rp1 to skip driver setup. Conversions leave RP1 unchanged.
Conversion stops services, disables transmission and automatic startup,
and removes imported INI and obsolete files without a backup.
Use APT for subsequent updates. Services may restart.
Local checkout: install.sh --controller-only --help (Linux or macOS)
                install.sh --binary-source build [--debug] (build only)
HELP
            return ;;
        -v|--version) echo 'v4.0.0-rc.2.8 (development)'; return ;;
    esac
    [[ $(uname -s) == Linux ]] || fail 'Use --controller-only from a local checkout.'
    if [[ ${1:-} == --binary-source && ${2:-} == build ]]; then
        shift 2
        if [[ $# == 1 && $1 == --debug ]]; then build_flags+=(--debug); shift; fi
        user=${SUDO_USER:-}
        if [[ $# != 0 || $directory == - || $EUID != 0 || ! ${SUDO_UID:-} =~ ^[1-9][0-9]*$ ||
              -z $user || $(id -u -- "$user") != "$SUDO_UID" ]]; then
            printf '%s\n' 'Build from a local checkout using sudo as a non-root user.' >&2
            return 1
        fi
        home=$(getent passwd "$SUDO_UID" | cut -d: -f6)
        [[ $home == /* && $home != / ]] || return 1
        printf '%s\n' "Building and testing as $user in $home/wsprrypi-packages. No installation."
        exec runuser -u "$user" -- env -i HOME="$home" USER="$user" LOGNAME="$user" PATH=/usr/bin:/bin \
            /usr/bin/python3 -B "$directory/build_station_debs.py" --output "$home/wsprrypi-packages" "${build_flags[@]}" </dev/null
    fi
    [[ -e /etc/rpi-issue || ( -r /proc/device-tree/model && $(head -c 12 /proc/device-tree/model) == 'Raspberry Pi' ) ]] ||
        fail 'Station installation requires Raspberry Pi OS. For a controller use --controller-only.'
    if [[ $EUID != 0 ]]; then
        printf '%s\n' 'Run the Raspberry Pi station bootstrap with sudo.' >&2
        return 1
    fi
    # The EXIT trap runs after this function returns.
    staged=$(mktemp -d /var/tmp/wsprrypi-bootstrap.XXXXXXXX)
    trap 'rm -f -- "$staged/bootstrap.py"; rmdir -- "$staged"' EXIT
    if [[ $directory == - ]]; then
        case ${REPO_BRANCH:-devel} in
            main|devel) ;;
            *) fail 'Use main or devel for the installer source and --channel for APT.' ;;
        esac
        curl -q --proto '=https' --proto-redir '=https' -fsSL --max-time 120 \
            "https://raw.githubusercontent.com/WsprryPi/WsprryPi/refs/heads/${REPO_BRANCH:-devel}/scripts/station_bootstrap.py" \
            -o "$staged/bootstrap.py"
    else
        cp -- "$directory/station_bootstrap.py" "$staged/bootstrap.py"
    fi
    digest=0b68a4ef0f78f2d5feb278d4ce6502f0eef2a137b6e1930f81e2751caa78632e
    if ! printf '%s  %s\n' "$digest" "$staged/bootstrap.py" | sha256sum --check --status; then
        printf '%s\n' 'Station bootstrap checksum mismatch. Obtain a matching installer.' >&2
        return 1
    fi
    /usr/bin/python3 -IB "$staged/bootstrap.py" "$@" </dev/null
}

main "${BASH_SOURCE[0]:-}" "$@"
