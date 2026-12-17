# htgettoken usage guide

This guide collects task-oriented examples for `htgettoken` and its
companion commands. All examples use the Fermilab production vault server
`htvaultprod.fnal.gov` and the issuer names `nova`, `dune`, `mu2e`, and
`amsc`, which are known to be configured there. Substitute the issuer for
the experiment or project you belong to.

For the exhaustive option reference, see the man pages
(`man htgettoken`, `man httokensh`, `man htdecodetoken`,
`man htdestroytoken`) or their HTML renderings in the repository root.

## Contents

- [Concepts](#concepts)
- [Setting your defaults: htgettoken-doctor](#setting-your-defaults-htgettoken-doctor)
- [Getting a token](#getting-a-token)
- [Choosing an authentication method](#choosing-an-authentication-method)
- [Headless / unattended use](#headless--unattended-use)
- [Issuers and roles](#issuers-and-roles)
- [Discovering which roles you can use](#discovering-which-roles-you-can-use)
- [Inspecting a token](#inspecting-a-token)
- [Keeping a token renewed: httokensh](#keeping-a-token-renewed-httokensh)
- [Removing tokens](#removing-tokens)
- [Resetting so it prompts you again](#resetting-so-it-prompts-you-again)
- [Environment variables](#environment-variables)
- [Configuration precedence](#configuration-precedence)
- [Troubleshooting](#troubleshooting)

## Concepts

`htgettoken` obtains an OIDC **bearer access token** by talking to a
HashiCorp Vault server configured with
[htvault-config](https://github.com/fermitools/htvault-config). The flow:

1. You authenticate to Vault (kerberos, ssh-agent, or OIDC-in-a-browser).
2. Vault returns a **vault token**, saved locally (default
   `/tmp/vt_u<uid>`) so you do not re-authenticate every time. It lasts a
   week by default.
3. Using the vault token, `htgettoken` fetches a short-lived **bearer
   token** from Vault's OAuth secrets path and writes it to a file
   discoverable via the WLCG Bearer Token Discovery standard (default
   `$XDG_RUNTIME_DIR/bt_u<uid>` or `/tmp/bt_u<uid>`).

A **vault token** is long-lived and lets you mint bearer tokens without
re-authenticating. A **bearer token** is the short-lived credential you
actually present to services.

## Setting your defaults: htgettoken-doctor

`htgettoken-doctor` is a full-screen wizard that writes your defaults to
`~/.config/htgettoken/config.yaml`:

1. It checks your setup and lists the experiments on the Fermi Data
   Platform, which are the directories below `/amsc` (read over WebDAV,
   without a token).
2. You select the experiments that you are a member of.
3. You select which of their roles to enable: `<experiment>read` and
   `<experiment>write` at the `amsc` issuer.
4. It asks for the default role, vault server, authentication methods,
   token files and other options, and creates missing credkey files by an
   OIDC login or from a key you enter.

Space selects, Enter accepts, Esc goes back, `+` adds an entry that is not
in the list, and Ctrl-C quits without writing anything.

```
htgettoken-doctor              # guided setup; run again to change it
htgettoken-doctor --dry-run    # ask, but write nothing
htgettoken-doctor --check      # only check; exit value 1 on problems
htgettoken-doctor --list       # list the experiments and their roles
```

Check results are green (ok), yellow (note) or red (failure) on a
terminal. Set `NO_COLOR` or use `--color=never` to turn that off.

Afterwards `htgettoken` alone gets a token for your default issuer and
role, `-i nova` uses nova's own default role, and
`-i amsc -r novaendwrite` selects one explicitly. The file can also be
edited by hand:

```yaml
defaults:                     # for every run
  vaultserver: htvaultprod.fnal.gov
  issuer: amsc                # when there is no -i
issuers:
  amsc:                       # when the issuer is amsc
    role: novaendread         # when there is no -r
    roles:
      novaendread: {}
      novaendwrite:           # when the role is novaendwrite
        outfile: /tmp/bt_u%uid-amsc-novaendwrite
```

Any long option of `htgettoken` can be used in any section, with `true` or
`false` for options that take no value. `--noconfig` ignores the file.

If you choose separate token files, point other programs at the one you
want, for example
`export BEARER_TOKEN_FILE=/tmp/bt_u$(id -u)-amsc-novaendwrite`.
`htdestroytoken` likewise only removes the standard files unless
`BEARER_TOKEN_FILE` and `VAULT_TOKEN_FILE` are set.

## Getting a token

Simplest form — let `htgettoken` pick an authentication method:

```
htgettoken -a htvaultprod.fnal.gov -i dune
```

Verbose, which prints every vault path and step. Use this whenever
something is not working:

```
htgettoken -v -a htvaultprod.fnal.gov -i dune
```

Set the server and issuer once per shell so later commands are short:

```
export HTGETTOKENOPTS="-a htvaultprod.fnal.gov -i nova"
htgettoken
```

Get a token and immediately inspect what you received:

```
htgettoken -a htvaultprod.fnal.gov -i mu2e
htdecodetoken -H
```

Request a non-default role, and write the token to an explicit location
instead of the default discovery path:

```
htgettoken -a htvaultprod.fnal.gov -i mu2e -r production -o /tmp/mu2e.token
```

On a machine with no browser, use `--headless` (see
[Headless / unattended use](#headless--unattended-use)):

```
htgettoken -a htvaultprod.fnal.gov -i dune --headless
```

## Choosing an authentication method

By default `htgettoken` tries, in order: **kerberos** (if a ticket is
cached), then **ssh-agent** (if `SSH_AUTH_SOCK` is set with a registered
key), then **OIDC** (opens a browser / prints a URL and device code).

| To do this | Use |
|---|---|
| Skip kerberos | `--nokerberos` |
| Skip ssh-agent | `--nossh` |
| Skip OIDC | `--nooidc` |
| Force OIDC only | `--nokerberos --nossh` |
| Register ssh-agent keys for future passwordless use | `--registerssh` (forces OIDC once) |

Example — register your ssh-agent keys with the `amsc` issuer so later
runs can authenticate without a browser:

```
htgettoken -a htvaultprod.fnal.gov -i amsc --registerssh
```

OIDC is automatically disabled when `htgettoken` detects it is running in
the background (no TTY on stdin/stdout/stderr), since no one could
complete a browser flow. The `--headless` option (below) overrides this.

## Headless / unattended use

"Headless" here means running on a machine with **no local web browser**
(a worker node, a container, an ssh session). There are two distinct
cases.

### No browser on the machine, but a human is available elsewhere

Use `--headless`. It never tries to launch a browser, keeps OIDC enabled
even with no terminal, and prints the device URL and code to **stderr** so
you can complete the login from any other device (phone, laptop):

```
htgettoken -a htvaultprod.fnal.gov -i dune --headless
```

Output from htvaultprod.fnal.gov:

```
Complete the authentication from any browser (for example on
your phone) by opening this URL:

    https://cilogon.org/device/?user_code=NK3-PKM-QG7

Or scan this QR code:
...
Waiting up to 300 seconds for the authentication to be completed
```

The user code is part of the URL, so opening the URL is all that is
needed. Only a Vault server that returns the code as a separate
`user_code` field gets it repeated in a box:

```
+-----------------------------------------+
|  When prompted, enter code:  NK3-PKM-QG7  |
+-----------------------------------------+
```

htvaultprod.fnal.gov does not, so the box does not appear there.

A scannable QR code of the URL is also printed. Version 2.7.1 shows it
only if you add the `qrcode` module yourself; from 2.7.2 it is always
installed.

`--headless` raises the OIDC poll timeout to 300 seconds (from the default
120) to allow time to finish on the other device. Tune it with
`--polltimeout=<seconds>`.

### Approving the device request automatically (`--ssoapprove`)

With the optional [`requests_fermi_sso`](https://github.com/normanajn/Fermilab-SSO-AccessLib)
package (0.3.0 or later, which needs Python 3.8 or later) installed,
htgettoken can approve its own device
request: after printing the URL it logs in to CILogon's Fermilab identity
provider itself, and the poll completes a few seconds later.

```
htgettoken -a htvaultprod.fnal.gov -i mu2e --ssoapprove=yubikey
```

| method | credential | notes |
|---|---|---|
| `yubikey` | PIV certificate | prompts for the PIN, or `--ssopinfile=FILE` (mode 600) |
| `password` | `$FERMI_USER`, `$FERMI_PASSWORD` | service accounts only; MFA-enrolled accounts cannot use it |

Kerberos is deliberately not a method. Fermilab has two separate
Kerberos realms: Vault accepts the usual **FNAL.GOV** ticket, but the SSO
identity provider (pingprod) is in **FERMI.WIN.FNAL.GOV**, so the ticket
that logs you in to Vault cannot approve the CILogon request.

Other options: `--ssocookiefile=FILE` reuses a live identity provider
session from a cookie jar, and `--ssoidp=ENTITYID` selects a different
CILogon identity provider. `--ssoapprove` implies `--headless`, so the URL
is still printed: if the approval fails, its reasons are shown, and with a
terminal attached you can still finish by hand. With no terminal,
htgettoken exits with an error immediately instead of waiting out
`--polltimeout`.

OIDC only runs when the cached vault token, Kerberos and ssh-agent all
fail, so in normal use `--ssoapprove` only takes effect once the refresh
token stored in Vault has expired. To exercise it on purpose without
touching your normal token files:

```
htgettoken -a htvaultprod.fnal.gov -i mu2e --ssoapprove=yubikey \
    --nokerberos --nossh --vaulttokeninfile /nonexistent \
    --vaulttokenfile /tmp/vt_test -o /tmp/bt_test
```

Approving a device request is a login in your name. htgettoken only
approves the request it started itself.

### No human at all (service accounts, cron, CI)

A fully non-interactive run cannot use OIDC — the identity provider
requires a human in a browser. The model is: **bootstrap once
interactively, then renew non-interactively.**

1. **One-time bootstrap** (establishes the cached *credkey* in
   `~/.config/htgettoken/credkey-<issuer>-<role>`): run `--headless` once,
   or supply `--credkey=<key>` if the account's credkey is known, which
   skips OIDC entirely.
2. **Non-interactive renewal** with a Kerberos keytab (the standard
   service-account path):

   ```
   kinit -kt /path/to/service.keytab <principal>
   htgettoken -a htvaultprod.fnal.gov -i mu2e        # no browser, no TTY
   ```

   Once a credkey is cached, kerberos (or ssh-agent) authentication needs
   no terminal and no browser. `httokensh` can then keep a long job's
   token renewed (see below).

## Issuers and roles

- `-i` / `--issuer` selects the OIDC token issuer configured in Vault
  (e.g. `nova`, `dune`, `mu2e`, `amsc`). Default is `default`.
- `-r` / `--role` selects the issuer **role**. Different roles map to
  different token scopes, as configured in Vault by the experiment.
  Default is `default`.

```
htgettoken -a htvaultprod.fnal.gov -i mu2e -r production
```

## Discovering which roles you can use

For the Fermi Data Platform (issuer `amsc`), `htgettoken-doctor --list`
shows the experiments and the roles that follow from their names. It does
not know which of them were granted to you.

For other issuers, roles are defined by each experiment's credential
administrators, and Vault does not offer regular users a self-service
listing. Do **not** probe the production server by scripting requests
across many guessed role names — on a production endpoint that pattern
looks like reconnaissance. Instead, use one of these methods:

1. **Ask `htgettoken` to confirm a specific role.** Request the role you
   believe you have with `-v`. If the role exists you will authenticate
   and the verbose output shows the vault paths used; if it does not,
   Vault returns a clear error naming the role:

   ```
   htgettoken -v -a htvaultprod.fnal.gov -i dune -r production
   ```

   A missing role produces an error like
   `role "production" could not be found`, so a single check tells you
   whether a given role is valid for you — no enumeration needed.

2. **Inspect the token you receive.** The scopes granted by your role are
   embedded in the issued bearer token. Decode it to see exactly what the
   role gave you (see the next section):

   ```
   htgettoken -a htvaultprod.fnal.gov -i dune
   htdecodetoken -H
   ```

   Look at the `scope` and `wlcg.groups` claims.

3. **Ask the experiment.** The authoritative, complete list of roles for
   an issuer lives in that experiment's `htvault-config` and is
   maintained by its credential administrators. For Fermilab issuers,
   contact the relevant experiment computing / Service Desk channel.

## Inspecting a token

`htdecodetoken` (also installed as `httokendecode`) decodes a JSON Web
Token and prints its claims. With no filename it follows WLCG Bearer
Token Discovery, so it decodes whatever `htgettoken` just produced.

```
htgettoken -a htvaultprod.fnal.gov -i dune
htdecodetoken            # decode the discovered token
htdecodetoken -H         # show nbf/iat/exp as human-readable dates
htdecodetoken -a -       # read token from stdin, also show the alg header
htdecodetoken -H /tmp/bt_u$(id -u)   # decode a specific file
```

If `scitokens-verify` is on your `PATH`, `htdecodetoken` also validates
the token and reports if it is not currently valid.

## Keeping a token renewed: httokensh

`httokensh` runs `htgettoken`, starts a command, and renews the bearer
token in the background for as long as that command runs. A `--`
separator between the `htgettoken` options and the command is **required**.

Interactive shell with a continuously renewed token:

```
httokensh -a htvaultprod.fnal.gov -i dune -- $SHELL
```

A single long-running job:

```
httokensh -a htvaultprod.fnal.gov -i mu2e -r production -- \
    my_long_running_job --input data.root
```

With server/issuer in the environment:

```
export HTGETTOKENOPTS="-a htvaultprod.fnal.gov -i amsc"
httokensh -- ./submit_jobs.sh
```

Notes:

- The renewal log is written to `$BEARER_TOKEN_FILE.log`.
- `httokensh` is intended for **interactive** use. It adds
  `--vaulttokenminttl=6d` by default, so it cannot run longer than the
  6 days remaining on the vault token.
- The vault token is left in place on exit so it can be reused; the
  bearer token and log are removed if the background renewer is still
  running.

## Removing tokens

`htdestroytoken` removes the local bearer and vault tokens:

```
htdestroytoken
```

This deletes the local files only. Because you may still have a Kerberos
ticket or ssh-agent key, the next `htgettoken` run can re-authenticate
**silently** through those — it will not necessarily prompt you.

To delete by hand instead:

```
rm -f "${BEARER_TOKEN_FILE:-${XDG_RUNTIME_DIR:-/tmp}/bt_u$(id -u)}"   # bearer token
rm -f "${VAULT_TOKEN_FILE:-/tmp/vt_u$(id -u)}"                        # vault token
```

## Resetting so it prompts you again

"Prompt again" means forcing a fresh OIDC (browser) login. The browser
flow is only reused when nothing else can mint a token, so you need to
clear the **server-side refresh token** in Vault, not just the local
files.

Cleanest reset — removes the refresh token and the local tokens, so the
next run drops into the OIDC flow:

```
htdestroytoken -f -a htvaultprod.fnal.gov -i mu2e
htgettoken -a htvaultprod.fnal.gov -i mu2e --headless
```

`-f` runs `htgettoken` to find the vault path, so pass enough options to
locate it (`-a`/`-i`, plus `-r` for a non-default role), or set them in
`$HTGETTOKENOPTS`.

To guarantee the browser prompt even when a Kerberos ticket or ssh-agent
key is present, disable those methods for the fresh login:

```
htdestroytoken -f -a htvaultprod.fnal.gov -i mu2e
htgettoken -a htvaultprod.fnal.gov -i mu2e --nokerberos --nossh --headless
```

You can also force htgettoken to re-learn its credentials by deleting the
cached credkey, which makes the next run do OIDC:

```
rm -f ~/.config/htgettoken/credkey-mu2e-default
```

**Caveat:** without `-f`, Vault may still hand back a *cached* bearer
token on the next non-OIDC run. If you cleared only local files and get a
token that looks stale, force a fresh mint with a large `--minsecs`:

```
htgettoken -a htvaultprod.fnal.gov -i mu2e --minsecs=600
```

## Environment variables

| Variable | Effect |
|---|---|
| `HTGETTOKENOPTS` | Default options; overridden by the command line, override the configuration file and the optserver. |
| `BEARER_TOKEN_FILE` | Default bearer token location. |
| `VAULT_TOKEN_FILE` | Vault token location used by `htdestroytoken`. |
| `XDG_RUNTIME_DIR` | Base for the default bearer token path if `BEARER_TOKEN_FILE` is unset. |
| `X509_CERT_DIR` | Default CA certificate directory (`--capath`). |
| `KRB5CCNAME` | Kerberos credential cache location. |
| `SSH_AUTH_SOCK` | ssh-agent socket for ssh-agent authentication. |
| `SSH_CLIENT` | If set, there is no default web-open command. |
| `BROWSER` | Browser list used by `xdg-open` where applicable. |

## Configuration precedence

From highest to lowest priority:

1. Command-line options
2. `HTGETTOKENOPTS` environment variable
3. `~/.config/htgettoken/config.yaml` (role, then issuer, then defaults
   section)
4. Options fetched from an `--optserver`
5. Built-in defaults

`BEARER_TOKEN_FILE` and `X509_CERT_DIR` also override `outfile` and
`capath` in the configuration file. A `.env` file is deliberately not read:
one in the current directory could send your login to another server.

## Troubleshooting

- **`role "..." could not be found`** — the role is not configured for
  that issuer and your credentials. Confirm the role name (see
  [Discovering which roles you can use](#discovering-which-roles-you-can-use)).
- **Browser does not open** — set `--web-open-command`, or copy the URL
  and device code printed by `htgettoken` into a browser manually. Over
  SSH (`SSH_CLIENT` set) no browser is opened by default.
- **TLS / certificate errors** — point `--cafile` at a CA bundle or
  `--capath` at a CA directory. On macOS the bootstrap script configures
  a working bundle; `X509_CERT_DIR` overrides `--capath`.
- **OIDC silently skipped** — you are running without a TTY (e.g. in a
  batch job); complete an interactive `htgettoken` first, or use
  kerberos / ssh-agent.
- **Diagnose anything** — rerun with `-v` (verbose) or `-d` (debug, very
  noisy). Debug reports go to stdout unless stdout is in use for token
  output, in which case they go to stderr.
