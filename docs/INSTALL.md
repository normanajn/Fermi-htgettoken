# Installing htgettoken

This document covers installing `htgettoken` and its companion commands
(`htdecodetoken`/`httokendecode`, `htdestroytoken`, `httokensh`) on
Linux, macOS and Windows. For building from source, producing
distributions and building RPMs, see [BUILD.md](BUILD.md). For using the
tools once installed, see [USAGE.md](USAGE.md).

The package is published on PyPI as **`Fermi-Data-Platform-htgettoken`**.
That is only the distribution name used by `pip`; the commands it
installs are still `htgettoken`, `htdecodetoken`, `htdestroytoken` and
`httokensh`, and the Python module is still `htgettoken`.

```
pip install "Fermi-Data-Platform-htgettoken[all]"
```

> Do not install it into the same environment as the upstream PyPI
> package `htgettoken`. Both provide the same commands and the same
> `htgettoken` module, so whichever is installed last silently replaces
> the other's files, and uninstalling one breaks the other.

## Contents

1. [What gets installed](#1-what-gets-installed)
2. [Platform support at a glance](#2-platform-support-at-a-glance)
3. [Prerequisites](#3-prerequisites)
4. [Linux](#4-linux)
5. [macOS](#5-macos)
6. [Windows](#6-windows)
7. [Optional features](#7-optional-features)
8. [Man pages after a pip install](#8-man-pages-after-a-pip-install)
9. [Verifying an install](#9-verifying-an-install)
10. [Upgrading and uninstalling](#10-upgrading-and-uninstalling)
11. [Troubleshooting](#11-troubleshooting)

## 1. What gets installed

| Component | Type | Installed by RPM | Installed by pip / pipx |
|---|---|---|---|
| `htgettoken` | Python console script (`htgettoken:main`) | yes | yes |
| `htdecodetoken` | bash script (needs `jq`) | yes | yes (as a wheel data script) |
| `httokendecode` | symlink to `htdecodetoken` | yes | **no** |
| `htdestroytoken` | bash script | yes | yes |
| `httokensh` | bash script | yes | yes |
| man pages (`man1`) | troff | yes | **no** (see [section 8](#8-man-pages-after-a-pip-install)) |

Python dependencies:

| Package | Needed for | Required? | Binary wheels on PyPI |
|---|---|---|---|
| `paramiko` | ssh-agent authentication to Vault | always | all platforms (via `cryptography`, `bcrypt`, `pynacl`) |
| `urllib3` | HTTPS | always | pure Python |
| `gssapi` | Kerberos authentication to Vault | extra `kerberos` (or `all`) | macOS and Windows only. **On Linux it always builds from source** (needs a C compiler and Kerberos headers). |
| `qrcode` | QR code on `--headless` | always (since 2.7.2) | pure Python |

Without `gssapi`, `htgettoken` skips Kerberos authentication (with
`-v` it says so) and goes on to ssh-agent and OIDC. A plain
`pip install Fermi-Data-Platform-htgettoken` therefore needs no compiler
on any platform. Use the `kerberos` or `all` extra if you get tokens
with a Kerberos ticket (`kinit`): that is the normal case on Fermilab
interactive nodes and in batch jobs.

Extras: `kerberos` = gssapi; `all` = every optional dependency
(currently just gssapi). `qr` is empty and kept only so that older
install commands still work.

## 2. Platform support at a glance

| Platform | Recommended method | Status |
|---|---|---|
| EL9 (Alma/Rocky/RHEL 9) | OSG RPM, or pip in a venv | Supported, tested (Python 3.9) |
| EL8 (Alma/Rocky/RHEL 8) | OSG RPM, or pip with Python 3.9 in a venv | Supported, tested (Python 3.9; system 3.6 is too old for `--ssoapprove`) |
| Debian / Ubuntu / Raspberry Pi OS | pipx, or pip in a venv | Supported |
| macOS (arm64 and x86_64) | `./bootstrap.sh`, or pipx | Supported, tested (Python 3.12) |
| Windows 11, WSL2 | Follow the Linux instructions inside WSL | Supported |
| Windows 11, native | none | **Not supported yet** (see [section 6](#6-windows)) |

Python: 3.9 or later is recommended on every platform. The package
declares `python_requires >= 3.6`, which is the true floor of the code
and what the EL8 RPM runs on. Current `gssapi` releases need 3.9 or
later, and `--ssoapprove` needs 3.8 or later.

## 3. Prerequisites

System packages are needed only for the `kerberos` (or `all`) extra on
Linux, plus `jq` everywhere for `htdecodetoken`.

| Platform | System packages | Notes |
|---|---|---|
| EL8 / EL9 | `gcc krb5-devel python3-devel jq` (EL8: `python39 python39-devel`) | `krb5-workstation` gives you `kinit`/`klist` |
| Debian / Ubuntu | `gcc libkrb5-dev python3-dev python3-venv jq` | `krb5-user` gives you `kinit`/`klist` |
| macOS | `jq` (Homebrew); optionally `krb5` | The system Heimdal GSS framework is enough for the binary `gssapi` wheel. Homebrew `krb5` is only needed if pip falls back to a source build. |
| Windows (WSL2) | as Debian/Ubuntu above, inside WSL | |

`jq` is only needed by `htdecodetoken`, but `htdestroytoken -f` and
`httokensh` are commonly used alongside it, so install it everywhere.

## 4. Linux

### 4a. From the OSG RPM repositories (EL8/EL9, system-wide, root)

This is the production route for Fermilab-managed hosts. It installs
into `/usr/bin`, installs the man pages, and pulls in `jq`.

```
# enable the OSG repos first: https://osg-htc.org/docs/common/yum/
dnf install htgettoken
```

The OSG RPM is built from upstream
[fermitools/htgettoken](https://github.com/fermitools/htgettoken), not
from this fork. To install this fork's version as an RPM, build it
yourself (BUILD.md section 6) and install the result:

```
dnf install ~/rpmbuild/RPMS/noarch/htgettoken-2.7.2-1.el9.noarch.rpm
```

The RPM is still named `htgettoken`, and it always requires
`python3-gssapi`, so Kerberos authentication works out of the box.

### 4b. With pip in a virtual environment (any distribution, no root)

EL9:

```
sudo dnf install gcc krb5-devel python3-devel jq        # once, as root
python3 -m venv ~/venvs/htgettoken
~/venvs/htgettoken/bin/pip install --upgrade pip
~/venvs/htgettoken/bin/pip install "Fermi-Data-Platform-htgettoken[all]"
```

Debian / Ubuntu:

```
sudo apt install gcc libkrb5-dev python3-dev python3-venv jq
python3 -m venv ~/venvs/htgettoken
~/venvs/htgettoken/bin/pip install "Fermi-Data-Platform-htgettoken[all]"
```

EL8 (system Python is 3.6, use 3.9):

```
sudo dnf install python39 python39-devel gcc krb5-devel jq
python3.9 -m venv ~/venvs/htgettoken
~/venvs/htgettoken/bin/pip install "Fermi-Data-Platform-htgettoken[all]"
```

Then put the venv's `bin` on `PATH` (or symlink the four commands into
`~/bin`):

```
export PATH="$HOME/venvs/htgettoken/bin:$PATH"
```

Without Kerberos (no compiler or headers needed):

```
~/venvs/htgettoken/bin/pip install Fermi-Data-Platform-htgettoken
```

To install an unreleased version straight from the repository:

```
pip install "Fermi-Data-Platform-htgettoken[all] @ git+https://github.com/normanajn/Fermi-htgettoken.git@master"
```

or from a checkout: `pip install ".[all]"`.

### 4c. With pipx (isolated command-line install, no root)

`pipx` creates and manages a private venv per application and links its
commands into `~/.local/bin`. It is the cleanest per-user install.

Install pipx itself with the system package manager where there is one:

```
sudo apt install pipx          # Debian / Ubuntu / Raspberry Pi OS
brew install pipx              # macOS
python3 -m pip install --user pipx    # elsewhere, e.g. EL8 / EL9
```

Then, without `sudo`:

```
pipx ensurepath                # or: python3 -m pipx ensurepath
pipx install "Fermi-Data-Platform-htgettoken[all]"
```

With `[all]` or `[kerberos]` the system prerequisites of
[section 3](#3-prerequisites) are needed, because `gssapi` is built from
source on Linux. `pipx install Fermi-Data-Platform-htgettoken` without
extras needs none.

pipx names the environment after the distribution, so the management
commands use `Fermi-Data-Platform-htgettoken`, e.g.
`pipx upgrade Fermi-Data-Platform-htgettoken`.

**`error: externally-managed-environment`**: current Debian, Ubuntu and
Raspberry Pi OS refuse `pip install` into the system Python (PEP 668),
with or without `sudo`. Use pipx as above, or a virtual environment
([section 4b](#4b-with-pip-in-a-virtual-environment-any-distribution-no-root)),
rather than `--break-system-packages`.

### 4d. Without root and without system headers

If `gcc`/`krb5-devel` are already present but you cannot install a
newer Python, a user-space Python from `uv` works (this is how the EL8
test host was set up):

```
mkdir -p ~/bin
curl -sSL https://github.com/astral-sh/uv/releases/download/0.12.21/uv-x86_64-unknown-linux-gnu.tar.gz \
    | tar -xz --strip-components=1 -C ~/bin
UV_PYTHON_INSTALL_DIR=~/pythons ~/bin/uv python install 3.9
~/bin/uv venv --python 3.9 ~/venvs/htgettoken
~/bin/uv pip install --python ~/venvs/htgettoken/bin/python "Fermi-Data-Platform-htgettoken[all]"
```

If `krb5-devel` is **not** available, `gssapi` cannot be built. Either
install without the `kerberos` extra (Kerberos authentication is then
skipped), or use conda/mamba, because conda-forge ships prebuilt `krb5`
and `gssapi`:

```
mamba create -n htgettoken -c conda-forge python=3.11 gssapi paramiko urllib3 qrcode jq
mamba activate htgettoken
pip install --no-deps Fermi-Data-Platform-htgettoken
```

### 4e. From a checkout with the bootstrap script (developers)

```
git clone https://github.com/normanajn/Fermi-htgettoken.git
cd htgettoken
./bootstrap.sh            # creates .venv, offers to install system packages
source .venv/bin/activate
```

`./bootstrap.sh --help` lists the options (`--venv DIR`,
`--system-deps auto|yes|no`, `-y`). The install is editable and includes
the `test` extra, so it is meant for development rather than for end
users.

## 5. macOS

macOS ships Heimdal Kerberos and `/usr/bin/kinit`. The `gssapi` package
publishes binary wheels for both arm64 and x86_64 that link against the
system GSS framework, so no compiler is normally required.

### 5a. pipx (end users)

```
brew install pipx jq
pipx ensurepath
pipx install "Fermi-Data-Platform-htgettoken[all]"
```

### 5b. venv

```
brew install jq
python3 -m venv ~/venvs/htgettoken
~/venvs/htgettoken/bin/pip install "Fermi-Data-Platform-htgettoken[all]"
export PATH="$HOME/venvs/htgettoken/bin:$PATH"
```

### 5c. From a checkout

```
./bootstrap.sh            # installs jq, krb5, pkg-config via Homebrew if missing
source .venv/bin/activate
```

Notes specific to macOS:

- Use a python.org, Homebrew, or uv Python. The Xcode
  `/usr/bin/python3` works but is often old and lacks a writable
  site-packages.
- If your Python is an x86_64 build running under Rosetta on Apple
  silicon, `cryptography` (used by `paramiko`) may have no matching
  wheel and pip will try to compile it. Use a native arm64 Python.
- `htgettoken` opens the OIDC URL with `open`; under an ssh session it
  prints the URL instead.

## 6. Windows

### 6a. Windows 11 with WSL2 (supported)

Install a Linux distribution under WSL and follow
[section 4](#4-linux) inside it:

```
wsl --install -d Ubuntu-24.04
# then, inside the Ubuntu shell:
sudo apt install gcc libkrb5-dev python3-dev python3-venv jq pipx
pipx install "Fermi-Data-Platform-htgettoken[all]"
```

Browser launch for the OIDC flow goes through `xdg-open`, which in WSL
needs `wslu` (`sudo apt install wslu`) to hand the URL to the Windows
browser. Alternatively use `--headless`, which prints the URL and code
for you to open yourself.

Tokens are written inside the WSL filesystem (`/tmp/vt_u<uid>`,
`$XDG_RUNTIME_DIR/bt_u<uid>`). Native Windows programs that need the
bearer token must be pointed at it explicitly, for example via
`\\wsl$\Ubuntu-24.04\run\user\1000\bt_u1000`.

### 6b. Native Windows (not supported yet)

`pip install` itself succeeds on native Windows (the `gssapi` Windows
wheel installs; at run time it additionally needs
[MIT Kerberos for Windows](https://web.mit.edu/kerberos/dist/)), but
`htgettoken` does not run there today:

| Problem | Where | Effect |
|---|---|---|
| `os.geteuid()` does not exist on Windows | `src/htgettoken/__init__.py` (token path `%uid` substitution) | `AttributeError` on every real invocation (only `--help`/`--version` work) |
| Default paths hard-coded to `/tmp/vt_u%uid`, `/tmp/bt_u%uid` | same | wrong location on Windows |
| `/dev/stdout`, `/dev/fd/*` used as output targets | `isDevFile()`, `--vaulttokenfile` default for long TTLs | not valid paths on Windows |
| Browser launch uses `xdg-open` | `web_open_command` default | should use `webbrowser` / `os.startfile` |
| `htdecodetoken`, `htdestroytoken`, `httokensh` are bash scripts | `scripts/` | installed as non-executable files; need Git Bash, or Python ports |

Until these are addressed, use WSL2.

## 7. Optional features

| Feature | Extra / package | Install |
|---|---|---|
| Kerberos authentication | `gssapi` (extra `kerberos`) | `pip install "Fermi-Data-Platform-htgettoken[kerberos]"` |
| `--ssoapprove` (approve the CILogon device request through Fermilab SSO) | `requests_fermi_sso` >= 0.3.0 (Python >= 3.8); for `--ssoapprove=yubikey` also its YubiKey helper | not on PyPI; `pip install "git+https://github.com/normanajn/Fermilab-SSO-AccessLib.git"` into the **same** environment (with pipx: `pipx inject Fermi-Data-Platform-htgettoken "git+https://github.com/normanajn/Fermilab-SSO-AccessLib.git"`) |
| `--ssoapprove`, why not an extra | | PyPI rejects packages whose dependencies are git URLs, so this can become an extra only once `requests_fermi_sso` is itself on PyPI |
| Token validation in `htdecodetoken` | `scitokens-verify` from `scitokens-cpp` | EL: `dnf install scitokens-cpp`; otherwise optional |
| Tests | extra `test` (`pytest`, `coverage`) | `pip install -e ".[test]"` |

## 8. Man pages after a pip install

Wheels cannot install into `/usr/share/man`, so pip and pipx installs do
not carry man pages. From a checkout:

```
make man1
mkdir -p ~/.local/share/man/man1
cp man/man1/*.1 ~/.local/share/man/man1/
man htgettoken            # ~/.local/share/man is on the default MANPATH on most systems
```

or read them in place: `MANPATH="$PWD/man:$MANPATH" man htgettoken`.
HTML renderings are in `docs/*.html`.

## 9. Verifying an install

```
htgettoken --version                         # prints 2.7.2 for this fork
htgettoken --help | head -3
python -c "import paramiko, urllib3; print('deps ok')"
python -c "import gssapi; print('kerberos ok')"   # only with the kerberos/all extra
printf '%s\n' 'eyJhbGciOiJub25lIn0.eyJleHAiOjAsInN1YiI6InRlc3QifQ.' | htdecodetoken -s -
```

A live end-to-end test against the Fermilab production Vault:

```
htgettoken -a htvaultprod.fnal.gov -i mu2e
htdecodetoken -H
```

## 10. Upgrading and uninstalling

| Method | Upgrade | Uninstall |
|---|---|---|
| RPM | `dnf upgrade htgettoken` | `dnf remove htgettoken` |
| venv | `~/venvs/htgettoken/bin/pip install --upgrade "Fermi-Data-Platform-htgettoken[all]"` | `rm -rf ~/venvs/htgettoken` |
| pipx | `pipx upgrade Fermi-Data-Platform-htgettoken` | `pipx uninstall Fermi-Data-Platform-htgettoken` |
| bootstrap | `git pull && ./bootstrap.sh` | `rm -rf .venv` |

Uninstalling does not remove cached tokens; run `htdestroytoken`
first if you want them gone.

## 11. Troubleshooting

**`gssapi` build fails with `krb5-config: command not found` or
`gssapi/gssapi.h: No such file`.** Kerberos development headers are
missing. If you do not need Kerberos authentication, install without
the `kerberos`/`all` extra instead. Otherwise Install `krb5-devel` (EL) or `libkrb5-dev` (Debian/Ubuntu). On
macOS, `brew install krb5` and export the paths before retrying:

```
export PATH="$(brew --prefix krb5)/bin:$PATH"
export LDFLAGS="-L$(brew --prefix krb5)/lib" CPPFLAGS="-I$(brew --prefix krb5)/include"
```

**`error: command 'gcc' failed` / `Python.h: No such file`.** Install
`gcc` and the Python development headers matching the interpreter
(`python3-devel`, `python39-devel`, `python3-dev`).

**`cryptography` tries to build from source and needs Rust.** pip is too
old to recognise the current wheel tags, or the interpreter
architecture has no wheel (x86_64 Python on Apple silicon). Run
`pip install --upgrade pip` and use a native interpreter.

**`htgettoken -v` says "Skipping kerberos authentication: the python
gssapi module is not installed".** Reinstall with the `kerberos` or
`all` extra.

**`htgettoken: command not found` after a pipx install.** Run
`pipx ensurepath` and start a new shell.

**`--ssoapprove needs the requests_fermi_sso package`.** It was installed
into a different environment. See [section 7](#7-optional-features).
