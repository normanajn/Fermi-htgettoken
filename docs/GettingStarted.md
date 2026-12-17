# Getting started

This guide takes you from nothing to a working token for the Fermi Data
Platform: install `htgettoken`, let `htgettoken-doctor` configure it, and
get a token. It works on Linux, macOS, and Windows 11 inside WSL2.

## Before you start

- You need a Fermilab account, and your experiment must have granted you
  access to its data on the platform. The tools cannot do that for you.
- A Kerberos ticket is optional, but lets you get tokens without a web
  browser after the first login.

## 1. Install

`htgettoken-doctor` is newer than release 2.7.2, the latest on PyPI, so for
now install from the repository.

**macOS**

```
brew install git jq pipx
```

**Debian, Ubuntu, Raspberry Pi OS, WSL2**

```
sudo apt install git jq pipx gcc libkrb5-dev python3-dev krb5-user
```

**AlmaLinux, Rocky, RHEL 9**

```
sudo dnf install git jq gcc krb5-devel python3-devel krb5-workstation
python3 -m pip install --user pipx
```

Then, on all of them and without `sudo`:

```
python3 -m pipx ensurepath || pipx ensurepath
```

Start a new shell, and install:

```
pipx install "git+https://github.com/normanajn/Fermi-htgettoken.git@master"
```

Check that it worked:

```
htgettoken --version
htgettoken-doctor --check
```

Notes marked `[note]` are fine at this point. For EL8, hosts without root
access, virtual environments and installation problems, see
[INSTALL.md](INSTALL.md).

## 2. Get a Kerberos ticket (optional)

```
kinit your_username@FNAL.GOV
```

## 3. Configure with the doctor

```
htgettoken-doctor
```

This is a full-screen wizard. Nothing is written until you accept the
summary at the end, so it is safe to look around. To try it without any
possibility of writing, use `htgettoken-doctor --dry-run`.

| Key | Action |
|---|---|
| Up, Down, PgUp, PgDn | move |
| a letter | jump to the next name that starts with it |
| Space | select or deselect |
| `*` | select all, or none |
| `+` | add a name that is not in the list |
| Enter | accept the screen |
| Esc | go back one screen |
| Ctrl-C | quit without writing |

The screens, in order. If you are unsure, press Enter to keep the
suggestion. Screens that do not apply to you are skipped.

1. **Setup check**: what was found on this computer. Green is good, yellow
   is information, red is a problem.
2. **Experiments**: select the ones that you are a member of, with Space.
3. **Other issuers**: leave this empty if you only use the Fermi Data
   Platform.
4. **Roles**: `<experiment>read` is enough to read data. Also select
   `<experiment>write` if you write data and were granted that.
5. **Default role**: the token you get when you give no options.
6. **Vault server**: keep `htvaultprod.fnal.gov`.
7. **Authentication**: keep the suggestion. Headless logins are useful on
   computers that you only reach over ssh.
8. **Token files**: choose separate files if you need tokens for several
   roles at the same time.
9. **Other options**: choose Done.
10. **Credkeys**: if you have never used these roles, choose to log in. If
    you have, on any computer, you can enter the credkey instead, which is
    normally your username.
11. **Test**: offered for roles that need no login.
12. **Summary**: Enter writes the settings.

The doctor then starts the logins you asked for, one for each role. Each
opens a web browser, or prints a URL to open yourself.

## 4. Get and use a token

```
htgettoken                          # your default role
htgettoken -i amsc -r novaendread   # a particular role
htdecodetoken -H                    # show what is in the token
```

The token is stored where other tools look for it. With separate token
files, name the one to use:

```
export BEARER_TOKEN_FILE=/tmp/bt_u$(id -u)-amsc-novaendread
```

With that set, `htgettoken` also writes to this file, whatever the role, so
set it again when you change roles.

Tokens are short-lived; run `htgettoken` again for a new one. Usually that
needs no login. To keep one renewed while a command runs:

```
httokensh -i amsc -r novaendread -- my_command
```

## 5. Change or check your setup

| To do this | Run |
|---|---|
| Add an experiment or change a setting | `htgettoken-doctor` again; it starts from your current settings |
| Check for problems | `htgettoken-doctor --check` |
| List all experiments and their roles | `htgettoken-doctor --list` |
| Ignore the settings once | `htgettoken --noconfig ...` |
| Upgrade | `pipx reinstall Fermi-Data-Platform-htgettoken` |

The settings are in `~/.config/htgettoken/config.yaml`, and the previous
version is kept as `config.yaml.bak`. Set up each computer separately unless
they share a home directory.

## If something goes wrong

| Symptom | What to do |
|---|---|
| `the credkey is not known` | Run `htgettoken-doctor` and log in or enter the credkey |
| `role "..." could not be found` | That role does not exist; check the name with your experiment |
| You log in, but get no token | Your experiment may not have granted you the role |
| Kerberos is not used | Run `klist`; you need a valid `FNAL.GOV` ticket |
| Your settings seem to be ignored | `HTGETTOKENOPTS` overrides them; `htgettoken-doctor --check` tells you if it is set |
| The list of experiments is missing | `amsc.fnal.gov` port 2880 was not reachable; add experiments with `+` |
| Anything else | `htgettoken -v` shows every step |

More detail: [USAGE.md](USAGE.md), [INSTALL.md](INSTALL.md), and the manual
pages of [htgettoken-doctor](../man/htgettoken-doctor.1) and
[htgettoken](../man/htgettoken.1).
