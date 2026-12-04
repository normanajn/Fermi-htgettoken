# htgettoken

`htgettoken` gets OIDC bearer access tokens by interacting with a
Hashicorp vault server configured for retrieving and storing OIDC
refresh tokens using the
[htvault-config package](https://github.com/fermitools/htvault-config).

> This is an independent working copy maintained at
> [normanajn/Fermi-htgettoken](https://github.com/normanajn/Fermi-htgettoken),
> derived from the upstream project
> [fermitools/htgettoken](https://github.com/fermitools/htgettoken).

For details on its usage please see the
[man page](https://htmlpreview.github.io/?https://github.com/normanajn/Fermi-htgettoken/blob/master/docs/htgettoken.html).

For a task-oriented guide with worked examples (getting, inspecting,
renewing and removing tokens, choosing an authentication method, and
discovering which issuer roles you can use), see
[docs/USAGE.md](docs/USAGE.md). The examples there use the Fermilab
production vault server `htvaultprod.fnal.gov`.

## documentation

The man-page sources are the `man/ht*.1` files; their HTML renderings
(`docs/ht*.html`) are checked in and regenerated with `make man`. A
task-oriented guide lives in [docs/USAGE.md](docs/USAGE.md). To read the
man pages in place on this checkout without installing them system-wide:

```
make man1
MANPATH="$PWD/man:$MANPATH" man htgettoken
```

`make man1` populates `man/man1/` and also installs an `httokendecode`
alias for `htdecodetoken`, matching the packaged layout.

Packaging for Red Hat Enterprise Linux systems is included.  Rpms are
distributed in the
[Open Science Grid yum repositories](https://opensciencegrid.org/docs/common/yum/#install-the-osg-repositories).
After enabling the OSG repositories, do this as root to install it:
```
yum install htgettoken
```

Alternatively, this fork can be installed from PyPI, where it is
published as
[Fermi-Data-Platform-htgettoken](https://pypi.org/project/Fermi-Data-Platform-htgettoken/)
(the commands it installs are still called `htgettoken` etc.):
```
pip install "Fermi-Data-Platform-htgettoken[all]"
```
The `all` extra adds `gssapi` for Kerberos authentication (built from
source on Linux, so it needs `gcc` and the Kerberos headers) and
`qrcode` for `--headless`. Without extras, Kerberos authentication is
skipped. The upstream project's PyPI package is
[htgettoken](https://pypi.org/project/htgettoken/); do not install both
into the same environment.

See [docs/INSTALL.md](docs/INSTALL.md) for per-platform installation
instructions (Linux, macOS, Windows via WSL2), prerequisites, pipx, and
troubleshooting.

For a checkout-based install on macOS or Linux, use the bootstrap script.
It creates a repository-local virtual environment and installs this checkout
into it:
```
./bootstrap.sh
source .venv/bin/activate
```

Use `./bootstrap.sh --help` for options, including a custom virtual
environment path and system dependency handling.

For full build and deployment instructions, including producing PyPI
distributions and building RPMs, see [docs/BUILD.md](docs/BUILD.md). The
project uses a `src/` layout: the Python package is in `src/htgettoken/`,
the shell programs (`htdecodetoken`, `htdestroytoken`, `httokensh`) are in
`scripts/`, man-page sources in `man/`, and tests in `tests/`.

## tests

Unit tests use pytest and do not require a Vault server:
```
source .venv/bin/activate
pytest
coverage run -m pytest
coverage report -m
```

The older shell regression tests still require a live Vault/token issuer
configuration in `tests/.regress-config`.

htgettoken and Vault are also integrated with 
[HTCondor](https://htcondor.readthedocs.io/en/latest/admin-manual/file-and-cred-transfer.html#using-vault-as-the-oauth-client).
It is available in HTCondor versions 9.0.6 and later.

See this
[paper](https://github.com/fermitools/htgettoken/files/6063416/CHEP21_Paper_Htgettoken.pdf)
submitted to
[vCHEP 2021](https://indico.cern.ch/event/948465/)
for a description of htgettoken, htvault-config, and their HTCondor
integration.

## additional commands

A few additional helpful commands are bundled with htgettoken.
Click on each one below to see their man pages.

- [htdecodetoken/httokendecode](https://htmlpreview.github.io/?https://github.com/normanajn/Fermi-htgettoken/blob/master/docs/htdecodetoken.html) --
  decodes JSON Web Tokens that it finds either according to a given
  filename or based on the
  [WLCG Bearer Token Discovery](https://zenodo.org/record/3937438#.YUDw7aBOlTY)
  standard if no filename is given.
- [htdestroytoken](https://htmlpreview.github.io/?https://github.com/normanajn/Fermi-htgettoken/blob/master/docs/htdestroytoken.html) --
  removes bearer and vault tokens
- [httokensh](https://htmlpreview.github.io/?https://github.com/normanajn/Fermi-htgettoken/blob/master/docs/httokensh.html) --
  keeps the bearer token renewed as long as a command it starts runs
