# Fermi Data Platform - htgettoken

`htgettoken` is a tool suite that gets OIDC bearer access tokens
from a Hashicorp vault server.  The tokens are specifically for 
use with the Fermi Data Platform and are linked to specific 
scientific groups or experiments that are accessing the data 
storage systems that the Fermi Data Platform provides.

The original version of htgettoken was designed to work on 
Scientific Linux platforms.  This version works across a much
wider ecosystem of computing platform including: Mac OSX, Windows,
Linux x86, Linux arm, and others.

So formally this is an independent fork of the original (see: [fermitools/htgettoken](https://github.com/fermitools/htgettoken)),
which adds a number of fixes which allow the tokens to be 
retrieved on the Mac OSX platform, Windows 10/11 (through WSL2), Linux, and even
Raspberry pi's.  This version also adds support for configuration
files with per issuer/role based settings, and full configuration
doctor to help debug your setup. This version also adds support for a number of 
"headless" modes of operation which are needed when running in 
specific batch operations modes.  There is also additional support
for external browser integration via a QR code displayed on 
the terminal (i.e. you can have it pop up a ASCII art QR code 
on your remote ssh session, snap a photo w/ your phone and auth
that way getting a token in your ssh session, instead of trying to get
a web browser to open up from a remote machine -- yes this is VERY useful)

Basically this version is designed to be "friendly" to the user and provide
support for common modes that a person would use to work with 
token based services.

This is also the behinds the scenes authentication piece of the
Fermi Data Platform tools suite and adds a bunch of functionality
that is needed by those tools to juggle multiple sets of tokens.
So you will need this version if you plan to use the FDP Browser
or any of the fdp commandline tools.

For details on how to use this see the documentation:
[man page](https://htmlpreview.github.io/?https://github.com/normanajn/Fermi-htgettoken/blob/master/docs/htgettoken.html).

For more task oriented examples take a look at guide with worked examples (getting, inspecting,
renewing and removing tokens, choosing an authentication method, and
discovering which issuer roles you can use), see
[docs/USAGE.md](https://github.com/normanajn/Fermi-htgettoken/blob/master/docs/USAGE.md). The examples there use the Fermilab
production vault server `htvaultprod.fnal.gov`.

## Getting Started

For step by step instructions see
[docs/GettingStarted.md](https://github.com/normanajn/Fermi-htgettoken/blob/master/docs/GettingStarted.md).

For the most part, install from your favorite source.  If you are doing a 
from scratch build (instead of a package install from PyPi or other sources)
you will want to run

```
./bootstrap.sh
```

After that you can run the configuration doctor to setup your config file
```
htgettoken-doctor --dry-run     # A dry run that doesn't actually write files
htgettoken-doctor               # Write actual config files
```

## Documentation

This release has complete documentation in the doc area of the repository.
If you find yourself having problems either configuring or running the
tools, take a look there, or at the
[Quick reference sheet](https://github.com/normanajn/Fermi-htgettoken/blob/master/docs/QuickReference.pdf).

In addition there are standard manpages that cover the tools.  The sources
are in the `man/ht*.1` files, so troff away!  Or just look at their HTML renderings in the docs area (`docs/ht*.html`).  These 
are checked in and regenerated with `make man`. 

A task-oriented guide lives in [docs/USAGE.md](https://github.com/normanajn/Fermi-htgettoken/blob/master/docs/USAGE.md). To read the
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
pip install Fermi-Data-Platform-htgettoken
```
On Linux, `gssapi` (for Kerberos authentication) is compiled during the
install, so first install a C compiler and the Kerberos and Python headers:
```
sudo apt install gcc libkrb5-dev python3-dev      # Debian, Ubuntu, Raspberry Pi OS
sudo dnf install gcc krb5-devel python3-devel     # RHEL, AlmaLinux, Rocky
```
The upstream project's PyPI package is
[htgettoken](https://pypi.org/project/htgettoken/); do not install both
into the same environment.

See [docs/INSTALL.md](https://github.com/normanajn/Fermi-htgettoken/blob/master/docs/INSTALL.md) for per-platform installation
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
distributions and building RPMs, see [docs/BUILD.md](https://github.com/normanajn/Fermi-htgettoken/blob/master/docs/BUILD.md). The
project uses a `src/` layout: the Python package is in `src/htgettoken/`,
the shell programs (`htdecodetoken`, `htdestroytoken`, `httokensh`) are in
`scripts/`, man-page sources in `man/`, and tests in `tests/`.

## Tests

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

## Additional Commands

In addition to `htgettoken` there are a number other commands that
ship with the package.  Each has its own documentation and manpages.

- [htgettoken-doctor](https://htmlpreview.github.io/?https://github.com/normanajn/Fermi-htgettoken/blob/master/docs/htgettoken-doctor.html) --
  checks the setup and sets default issuers, roles and options
- [htdecodetoken/httokendecode](https://htmlpreview.github.io/?https://github.com/normanajn/Fermi-htgettoken/blob/master/docs/htdecodetoken.html) --
  decodes JSON Web Tokens that it finds either according to a given
  filename or based on the
  [WLCG Bearer Token Discovery](https://zenodo.org/record/3937438#.YUDw7aBOlTY)
  standard if no filename is given.
- [htdestroytoken](https://htmlpreview.github.io/?https://github.com/normanajn/Fermi-htgettoken/blob/master/docs/htdestroytoken.html) --
  removes bearer and vault tokens
- [httokensh](https://htmlpreview.github.io/?https://github.com/normanajn/Fermi-htgettoken/blob/master/docs/httokensh.html) --
  keeps the bearer token renewed as long as a command it starts runs
