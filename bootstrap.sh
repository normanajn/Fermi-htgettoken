#!/usr/bin/env bash
#
# Bootstrap a local development/runtime environment for htgettoken.
#
# Defaults:
#   - creates .venv in the repository root
#   - installs missing system packages when the package manager is known
#     and the user confirms
#   - installs this checkout into the venv in editable mode

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_DIR="$ROOT_DIR/.venv"
SYSTEM_DEPS="auto"
ASSUME_YES=false

usage() {
    cat <<EOF
Usage: ./bootstrap.sh [options]

Options:
  --venv DIR             Virtual environment path [default: .venv]
  --system-deps MODE     Install/check OS packages: auto, yes, no [default: auto]
  -y, --yes              Assume yes for prompts
  -h, --help             Show this help

After bootstrap:
  source "$VENV_DIR/bin/activate"
  htgettoken -v -a <vault-server> -i <issuer>
EOF
}

while [ $# -gt 0 ]; do
    case "$1" in
        --venv)
            [ $# -ge 2 ] || { echo "missing value for --venv" >&2; exit 2; }
            VENV_DIR="$2"
            shift 2
            ;;
        --venv=*)
            VENV_DIR="${1#--venv=}"
            shift
            ;;
        --system-deps)
            [ $# -ge 2 ] || { echo "missing value for --system-deps" >&2; exit 2; }
            SYSTEM_DEPS="$2"
            shift 2
            ;;
        --system-deps=*)
            SYSTEM_DEPS="${1#--system-deps=}"
            shift
            ;;
        -y|--yes)
            ASSUME_YES=true
            shift
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        *)
            echo "unknown option: $1" >&2
            usage >&2
            exit 2
            ;;
    esac
done

case "$SYSTEM_DEPS" in
    auto|yes|no) ;;
    *)
        echo "--system-deps must be one of: auto, yes, no" >&2
        exit 2
        ;;
esac

if [[ "$VENV_DIR" != /* ]]; then
    VENV_DIR="$ROOT_DIR/$VENV_DIR"
fi

command_exists() {
    command -v "$1" >/dev/null 2>&1
}

run_with_sudo_if_needed() {
    if [ "$(id -u)" -eq 0 ]; then
        "$@"
    else
        sudo "$@"
    fi
}

confirm() {
    local prompt="$1"

    if $ASSUME_YES; then
        return 0
    fi
    if [ "$SYSTEM_DEPS" = "yes" ]; then
        return 0
    fi
    if [ ! -t 0 ]; then
        return 1
    fi

    read -r -p "$prompt [y/N] " reply
    case "$reply" in
        y|Y|yes|YES) return 0 ;;
        *) return 1 ;;
    esac
}

install_system_deps_macos() {
    if ! command_exists brew; then
        cat >&2 <<EOF
Homebrew was not found. Install Homebrew first, or install these manually:
  python jq krb5 pkg-config
EOF
        return 1
    fi

    local missing=()
    if ! command_exists python3; then
        missing+=(python)
    fi
    for pkg in jq krb5 pkg-config; do
        if ! brew list --versions "$pkg" >/dev/null 2>&1; then
            missing+=("$pkg")
        fi
    done

    if [ ${#missing[@]} -eq 0 ]; then
        return 0
    fi

    if [ "$SYSTEM_DEPS" = "no" ]; then
        echo "Missing Homebrew packages: ${missing[*]}" >&2
        return 1
    fi

    if confirm "Install Homebrew packages: ${missing[*]}?"; then
        brew install "${missing[@]}"
    else
        echo "Skipping Homebrew package installation." >&2
    fi
}

install_system_deps_linux() {
    local install_cmd=()

    if command_exists apt-get; then
        install_cmd=(run_with_sudo_if_needed apt-get install -y
            python3 jq gcc pkg-config python3-venv python3-dev libkrb5-dev)
        if [ "$SYSTEM_DEPS" != "no" ] && confirm "Install apt packages for htgettoken?"; then
            run_with_sudo_if_needed apt-get update
            "${install_cmd[@]}"
            return 0
        fi
        echo "Required apt packages: python3 jq gcc pkg-config python3-venv python3-dev libkrb5-dev" >&2
    elif command_exists dnf; then
        install_cmd=(run_with_sudo_if_needed dnf install -y
            python3 jq gcc pkgconf-pkg-config python3-devel krb5-devel krb5-workstation)
        if [ "$SYSTEM_DEPS" != "no" ] && confirm "Install dnf packages for htgettoken?"; then
            "${install_cmd[@]}"
            return 0
        fi
        echo "Required dnf packages: python3 jq gcc pkgconf-pkg-config python3-devel krb5-devel krb5-workstation" >&2
    elif command_exists yum; then
        install_cmd=(run_with_sudo_if_needed yum install -y
            python3 jq gcc pkgconfig python3-devel krb5-devel krb5-workstation)
        if [ "$SYSTEM_DEPS" != "no" ] && confirm "Install yum packages for htgettoken?"; then
            "${install_cmd[@]}"
            return 0
        fi
        echo "Required yum packages: python3 jq gcc pkgconfig python3-devel krb5-devel krb5-workstation" >&2
    else
        cat >&2 <<EOF
No supported Linux package manager found. Install these manually:
  Python 3, jq, gcc, pkg-config, Python venv/development headers, Kerberos development headers/tools
EOF
        return 1
    fi
}

install_system_deps() {
    if [ "$SYSTEM_DEPS" = "no" ]; then
        return 0
    fi

    case "$(uname -s)" in
        Darwin)
            install_system_deps_macos || true
            ;;
        Linux)
            install_system_deps_linux || true
            ;;
        *)
            echo "Unsupported OS for automatic system package installation: $(uname -s)" >&2
            ;;
    esac
}

configure_macos_krb5_env() {
    if [ "$(uname -s)" != "Darwin" ] || ! command_exists brew; then
        return 0
    fi

    local krb5_prefix
    krb5_prefix="$(brew --prefix krb5 2>/dev/null || true)"
    if [ -n "$krb5_prefix" ]; then
        export PATH="$krb5_prefix/bin:$PATH"
        export PKG_CONFIG_PATH="$krb5_prefix/lib/pkgconfig:${PKG_CONFIG_PATH:-}"
        export LDFLAGS="-L$krb5_prefix/lib ${LDFLAGS:-}"
        export CPPFLAGS="-I$krb5_prefix/include ${CPPFLAGS:-}"
    fi
}

check_commands() {
    local missing=()

    for cmd in python3 jq; do
        if ! command_exists "$cmd"; then
            missing+=("$cmd")
        fi
    done

    if [ ${#missing[@]} -gt 0 ]; then
        echo "Missing required commands after bootstrap checks: ${missing[*]}" >&2
        echo "Install them and re-run ./bootstrap.sh." >&2
        exit 1
    fi
}

install_system_deps
configure_macos_krb5_env
check_commands

echo "Creating virtual environment: $VENV_DIR"
python3 -m venv "$VENV_DIR"

# shellcheck source=/dev/null
source "$VENV_DIR/bin/activate"

python -m pip install --upgrade pip setuptools wheel
python -m pip install -e "$ROOT_DIR[test]"

cat <<EOF

Bootstrap complete.

Activate the environment:
  source "$VENV_DIR/bin/activate"

Smoke test:
  printf '%s\n' 'eyJhbGciOiJub25lIn0.eyJleHAiOjAsInN1YiI6InRlc3QifQ.' | htdecodetoken -s -

Run htgettoken:
  htgettoken -v -a <vault-server> -i <issuer>
EOF
