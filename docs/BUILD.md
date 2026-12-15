# Building and deploying htgettoken

This document covers building `htgettoken` from source, running its tests,
producing PyPI distributions, and building RPMs. It assumes the `src/`
project layout:

```
htgettoken/
├── src/htgettoken/__init__.py   # Python package (the htgettoken program)
├── scripts/                     # shell programs: htdecodetoken, htdestroytoken, httokensh
├── man/                         # man-page sources (*.1)
├── docs/                        # rendered man pages (*.html) and guides
├── tests/                       # pytest unit tests (tests/unit) + shell regression tests
├── setup.cfg / setup.py / pyproject.toml
├── htgettoken.spec              # RPM spec
└── Makefile
```

## 1. Prerequisites

| Purpose | Needs |
|---|---|
| Build / run | Python >= 3.9 (project targets 3.5+), `pip`, `build` |
| Runtime deps | `paramiko`, `urllib3`, `qrcode` (installed automatically); `gssapi` via the `kerberos`/`all` extra |
| System deps for `gssapi` | Kerberos dev headers + a C toolchain (see below) |
| `--ssoapprove` (optional) | `requests_fermi_sso` 0.3.0 or later, which needs Python >= 3.8 |
| Man pages | `groff` (for `make man`) |
| PyPI upload | `twine` |
| RPM build | `rpm-build`, `rpmdevtools`, and the Python build macros (`python3-devel`, `pyproject-rpm-macros`) |

System Kerberos / build headers:

- RHEL / Alma / Rocky: `dnf install krb5-devel gcc python3-devel`
- Debian / Ubuntu: `apt install libkrb5-dev gcc python3-dev`
- macOS: Kerberos ships with the OS; install `groff` via Homebrew for man
  pages. The `bootstrap.sh` script handles macOS setup.

### Enterprise Linux 8 (Alma / Rocky / RHEL 8)

The system `python3` on EL8 is 3.6, with no `gssapi` or `paramiko`
packages and, unless `python3-devel` is installed, no headers to build
`gssapi`. It is also too old for `requests_fermi_sso` (`--ssoapprove`),
which needs Python 3.8 or later. Use Python 3.9 instead.

With root, from AppStream:

```
dnf install python39 python39-devel krb5-devel gcc
python3.9 -m venv venv && venv/bin/pip install .
```

Without root, a user-space Python works; this is how htgettoken was
tested on AlmaLinux 8.10 (`krb5-devel` and `gcc` must already be
installed, since `gssapi` is built from source):

```
curl -sSL https://github.com/astral-sh/uv/releases/download/0.12.21/uv-x86_64-unknown-linux-gnu.tar.gz \
    | tar -xz --strip-components=1 -C ~/bin
UV_PYTHON_INSTALL_DIR=~/pythons ~/bin/uv python install 3.9
~/bin/uv venv --python 3.9 venv && ~/bin/uv pip install --python venv/bin/python .
```

## 2. Build from source (developer setup)

The bootstrap script creates a repository-local virtual environment in
`.venv`, installs system dependencies where it can, and installs this
checkout in editable mode:

```
./bootstrap.sh
source .venv/bin/activate
```

Equivalent manual steps:

```
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip setuptools wheel build
python -m pip install -e ".[test,all]"
```

Editable install works with the `src/` layout: `import htgettoken`
resolves to `src/htgettoken`, the `htgettoken` command is generated from
the `console_scripts` entry point, and the three shell programs in
`scripts/` are installed onto `PATH`.

## 3. Run the tests

Unit tests (no Vault server required):

```
source .venv/bin/activate
pytest                      # or: python -m pytest -q
coverage run -m pytest
coverage report -m
```

`setup.cfg` sets `testpaths = tests/unit`, so `pytest` with no arguments
runs the unit suite. The older shell regression tests in `tests/`
(`001-oidcauth` … `015-checkgroupsub`, driven by `tests/regress-check`)
require a live Vault / token-issuer configuration in
`tests/.regress-config` and are not part of the unit run.

## 4. Man pages

```
make man          # regenerate docs/*.html from man/*.1 (needs groff)
make man1         # populate man/man1/ for local `man` reading
MANPATH="$PWD/man:$MANPATH" man htgettoken
```

## 5. Build PyPI distributions

Build the sdist and wheel (PEP 517) into `dist/`:

```
make dist                   # == python -m build
```

Validate metadata before uploading:

```
python -m twine check dist/*
```

The PyPI distribution name is `Fermi-Data-Platform-htgettoken`
(set in `setup.cfg`), so the expected artifacts are:

- `dist/fermi_data_platform_htgettoken-<version>-py3-none-any.whl`
- `dist/fermi_data_platform_htgettoken-<version>.tar.gz`

Package metadata stays in `setup.cfg` and not in a PEP 621
`[project]` table in `pyproject.toml`, on purpose: the RPM build uses
the distribution's own setuptools without build isolation (setuptools
53 on EL9, 39 on EL8), and `[project]` needs setuptools 61 or later.

The wheel contains the `htgettoken` package, the three shell programs as
wheel data scripts, and the `htgettoken` console-script entry point. The
sdist additionally carries `man/`, `docs/`, the spec, and bootstrap.

### Upload (automated)

`.github/workflows/pypi.yml` publishes with PyPI Trusted Publishing
(OIDC, no stored API token):

| Trigger | Result |
|---|---|
| push a tag `vX.Y` / `vX.Y.Z` (optionally `-N` rpm release suffix) | check tag == `setup.cfg` version, build, `twine check --strict`, smoke-test the wheel, upload to TestPyPI, then to PyPI |
| *Run workflow* (workflow_dispatch) | same, TestPyPI only |

One-time setup:

1. On https://test.pypi.org and https://pypi.org, under *Your account >
   Publishing*, add a **pending publisher**: PyPI project name
   `Fermi-Data-Platform-htgettoken`, owner `normanajn`, repository
   `htgettoken`, workflow `pypi.yml`, environment `testpypi` (on
   TestPyPI) or `pypi` (on PyPI). The first successful upload creates
   the project.
2. In the GitHub repository settings, create environments `testpypi`
   and `pypi`. Add yourself as a required reviewer on `pypi` so a tag
   cannot publish without an approval click.

A pushed tag cannot be re-released under the same version: PyPI refuses
re-uploads of an existing version even after deletion.

### Upload (manual)

Test first against TestPyPI, then release to PyPI:

```
python -m twine upload --repository testpypi dist/*
# verify install from TestPyPI, then:
python -m twine upload dist/*
```

Use an API token (`__token__` as the username) configured in
`~/.pypirc` or via `TWINE_USERNAME` / `TWINE_PASSWORD`.

## 6. Build RPMs

The RPM is driven by `htgettoken.spec`, which builds the wheel with the
Fedora/EL Python macros (`%py3_build_wheel` / `%py3_install_wheel`),
installs the man pages from `man/`, creates the `httokendecode` symlink,
and ships `README.md` and `docs/USAGE.md` as package docs.

### 6a. Local rpmbuild

Produce the source tarball expected by the spec's
`%autosetup -n htgettoken-<version>` (built from committed HEAD, so commit
or tag first):

```
make sources                # git archive -> htgettoken-<version>.tar.gz
```

Then build:

```
VERSION=$(sed -n 's/^Version: //p' htgettoken.spec)
mkdir -p ~/rpmbuild/SOURCES
cp htgettoken-$VERSION.tar.gz ~/rpmbuild/SOURCES/
rpmbuild -ba htgettoken.spec
```

Results land in `~/rpmbuild/RPMS/noarch/` (binary) and
`~/rpmbuild/SRPMS/` (source RPM). Install locally with:

```
dnf install ~/rpmbuild/RPMS/noarch/htgettoken-$VERSION-*.noarch.rpm
```

### 6b. Clean-room build with mock

To build against a specific target distribution in an isolated chroot,
build the SRPM first, then hand it to `mock`:

```
rpmbuild -bs htgettoken.spec
mock -r alma+epel-9-x86_64 ~/rpmbuild/SRPMS/htgettoken-$VERSION-*.src.rpm
```

### 6c. Koji / OSG

The `make sources` tarball is the input used by koji builds. Released
RPMs are distributed through the OSG yum repositories; after enabling the
OSG repos a user installs with `yum install htgettoken` (see README).

## 7. Release checklist

See `RELEASE_PROCEDURE` for the authoritative steps. In summary:

1. Bump the version in `src/htgettoken/__init__.py` **and** `setup.cfg`.
2. Bump the version and add a changelog entry in `htgettoken.spec`.
3. `make man` if any man-page source changed.
4. Commit, open a PR, merge.
5. Tag `vX.Y` (or `vX.Y-Z` if the spec release is not 1) and push tags.
6. Pushing the tag publishes to TestPyPI and PyPI (section 5); approve
   the `pypi` environment deployment, then draft a GitHub release.

## 8. Clean up

```
make clean        # remove dist/, build/, egg-info, man/man1, source tarball
```
