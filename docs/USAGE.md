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
- [Getting a token](#getting-a-token)
- [Choosing an authentication method](#choosing-an-authentication-method)
- [Issuers and roles](#issuers-and-roles)
- [Discovering which roles you can use](#discovering-which-roles-you-can-use)
- [Inspecting a token](#inspecting-a-token)
- [Keeping a token renewed: httokensh](#keeping-a-token-renewed-httokensh)
- [Removing tokens](#removing-tokens)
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
complete a browser flow.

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

Roles are defined per issuer by each experiment's credential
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

To also delete the cached **refresh token** in Vault — forcing a brand
new OIDC authentication next time — add `-f` and enough options to locate
the vault path:

```
htdestroytoken -f -a htvaultprod.fnal.gov -i nova
```

Removing only the local tokens does not clear Vault's server-side cache
of refresh and bearer tokens; a subsequent non-OIDC `htgettoken` run may
return the same cached bearer token unless you force a fresh one with
`--minsecs`.

## Environment variables

| Variable | Effect |
|---|---|
| `HTGETTOKENOPTS` | Default options; overridden by the command line, override the optserver. |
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
3. Options fetched from an `--optserver`
4. Built-in defaults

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
