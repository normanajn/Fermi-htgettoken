# Documentation status

Tracks documentation coverage for the htgettoken package. Updated
2026-12-17 (2.8.0).

## Coverage matrix

| Utility | man page (`.1`) | HTML | EXAMPLES section | In USAGE.md | `man` resolves locally |
|---|---|---|---|---|---|
| `htgettoken` | yes | yes | yes (Fermilab) | yes | yes |
| `htgettoken-doctor` | yes | yes | yes (Fermilab) | yes | yes (`make man1`) |
| `htdecodetoken` | yes | yes | yes (Fermilab) | yes | yes |
| `httokendecode` (alias) | via alias | — | via alias | yes | yes (`make man1`) |
| `htdestroytoken` | yes | yes | yes (Fermilab) | yes | yes |
| `httokensh` | yes | yes | yes (Fermilab) | yes | yes |

Guides: `GettingStarted.md`, `QuickReference.pdf` (source
`QuickReference.html`, built with `make quickref`), `USAGE.md`,
`INSTALL.md`, `BUILD.md`.

## Repository layout (src/ layout)

```
src/htgettoken/__init__.py   Python package (htgettoken program)
scripts/                     shell programs: htdecodetoken, htdestroytoken, httokensh
man/                         man-page sources (*.1)
docs/                        rendered man pages (*.html) + guides (USAGE, BUILD, status)
tests/unit/                  pytest unit suite; tests/ also holds shell regression tests
```

## Features

- **Configuration file and `htgettoken-doctor`** (2.8.0): per-issuer
  and per-role defaults in `~/.config/htgettoken/config.yaml`, and a
  full-screen wizard that writes them and the credkey files. It lists the
  experiments from the Fermi Data Platform's `/amsc` directory.

  | Tested | How | Result |
  |---|---|---|
  | Config priority, validation, save | unit tests | pass |
  | Wizard steps, going back, dry run, interruption, `--check` | unit tests, simulated screens | pass |
  | Real curses screens and keys in a pseudo-terminal | unit tests (Python 3.9, 3.12) | pass |
  | Live `/amsc` listing and vault health check | macOS, by hand | pass |
  | Role names derived from all directories exist in vault | | not verified |
  | Login through the wizard | live vault, by hand, by the maintainer, 2026-12-17 | pass |
  | Linux | by hand, by the maintainer, 2026-12-17 | pass |
  | RPM build, EL 8, 9 and 10 | CI | pass |


- **Headless OIDC** (`--headless`): runs OIDC with no local browser —
  suppresses the web-open command, keeps OIDC enabled with no TTY, prints
  the device URL to stderr, plus a QR code (the code is boxed separately only when Vault returns
  a `user_code` field; htvaultprod does not), and raises the OIDC poll timeout
  to 300s. `--polltimeout=<seconds>` makes the timeout configurable.
  `qrcode` is a regular dependency since 2.7.2. Covered by unit tests and verified end-to-end against
  htvaultprod.fnal.gov.
- **Automatic device approval** (`--ssoapprove=yubikey|password`,
  with `--ssocookiefile`, `--ssopinfile`, `--ssoidp`): after the device
  URL is shown, logs in to CILogon's Fermilab identity provider with the
  optional `requests_fermi_sso` package (0.3.0+) and approves the request.
  Implies `--headless`. No Kerberos method: Vault uses the FNAL.GOV realm,
  the SSO identity provider the separate FERMI.WIN.FNAL.GOV realm. On failure prints the reasons, then waits for a
  manual login if a terminal is attached, otherwise exits immediately.
  Unit tests cover the helper with a stand-in package. Live:
  `--ssoapprove=yubikey` end to end (tokens stored) and the no-terminal
  failure path both verified 2026-10-19 against htvaultprod.fnal.gov.

- **PyPI package**: published as `Fermi-Data-Platform-htgettoken`, first
  release 2.7.1 (2026-12-15), by `.github/workflows/pypi.yml`. `qrcode` and
  `gssapi` are regular dependencies since 2.7.2.
- **Upstream**: merged through fermitools/htgettoken v2.7.

## What was done

- Replaced the generic/example-host EXAMPLES in all four man pages with
  worked examples against the real production server
  `htvaultprod.fnal.gov` and the known issuers `nova`, `dune`, `mu2e`,
  `amsc`.
- Added `docs/USAGE.md`: a task-oriented guide (concepts, auth methods,
  issuers/roles, token inspection, `httokensh`, removal, environment
  variables, configuration precedence, troubleshooting).
- Added a `man1` / `cleanman` Makefile target to populate a local `man1/`
  directory (including the `httokendecode` alias) for in-place `man`
  reading.
- Regenerated the `ht*.html` renderings with `make man`.
- Updated `README.md` to link the usage guide and the local-man workflow.
- Converted the project to a `src/` layout (package in `src/htgettoken/`,
  shell programs in `scripts/`) and updated packaging (`setup.cfg`
  `package_dir`/`packages.find`, `MANIFEST.in`, `htgettoken.spec`) so the
  wheel, sdist, and RPM build correctly; verified with `python -m build`,
  `twine check`, editable install, and `pytest` (17 passed).
- Made `make sources` portable (`git archive`) and added `make dist` /
  `make clean` targets.
- Added `docs/BUILD.md`: build and deployment instructions for source,
  PyPI (sdist/wheel + twine), and RPM (rpmbuild, mock, koji/OSG).

## Server facts verified (non-intrusive)

- `htvaultprod.fnal.gov:8200` is reachable and healthy; Vault version
  reported as `2.3.2-2.osg24.el9` (via the public `sys/health` endpoint).

## Known roles

- Not enumerated. Role lists are maintained per issuer by each
  experiment's credential administrators and are not self-service
  listable by ordinary users. `docs/USAGE.md` documents a single-query
  method to confirm a specific role and to read granted scopes from an
  issued token, rather than scanning the production server.

## Design decisions

- **Experiments come from anonymous WebDAV**, so a new user can be offered a
  list before having any token. Role names are derived as
  `<directory>read` / `<directory>write`; vault is not probed for them.
- **The wizard uses curses**, from the standard library, to avoid another
  dependency. `--check` and `--list` work without it.
- **Only the read role is suggested** for a newly selected experiment.
- **Default role is per issuer**, so changing `-i` never carries over a role
  that the other issuer does not have.
- **The doctor makes one unauthenticated health request per vault server**
  (two if it has to retry) and never probes for roles.
- **No `.env` support**: a file in the current directory could redirect a
  login to another server.

- **No endpoint enumeration.** Scripting role/issuer name sweeps against a
  production Vault resembles reconnaissance; documentation instead relies
  on single authenticated confirmations and token introspection.
- **Man sources moved to `man/`, HTML renderings and guides to `docs/`.**
  The executable scripts remain at the repo root (where the `.spec` and
  `pyproject`/`setup.cfg` expect them); build references in `Makefile`,
  `htgettoken.spec`, and `MANIFEST.in` were updated to the `man/` path.
- **`man/man1/` is a build artifact** (in `.gitignore`, produced by
  `make man1`); the committed sources are `man/*.1` and their rendered
  `docs/*.html`.

## Open items

- Obtain and record the authoritative per-issuer role lists (`nova`,
  `dune`, `mu2e`, `amsc`) once provided by the experiments, then add them
  to `docs/USAGE.md`.
