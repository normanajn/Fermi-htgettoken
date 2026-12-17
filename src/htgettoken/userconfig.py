"""Per-user htgettoken defaults, read from %configdir/config.yaml.

Schema (every option name is an htgettoken long option without the --):

    defaults:                   # apply to every run
      vaultserver: htvaultprod.fnal.gov
      issuer: amsc              # issuer used when -i is not given
    issuers:
      amsc:                     # apply when the issuer is amsc
        role: novaendread       # role used when -r is not given
        roles:
          novaendread: {}
          novaendwrite:         # apply when the role is novaendwrite
            outfile: /tmp/bt_u%uid-amsc-novaendwrite

More specific sections override less specific ones.
"""

import optparse
import os
import re
import tempfile

FILENAME = "config.yaml"

# names become part of file names and vault paths
NAME_RE = re.compile(r'^[A-Za-z0-9_][A-Za-z0-9_.-]*$')

# options that make no sense in the file that they would have to locate
FORBIDDEN = ("configdir", "noconfig", "help", "version")

# environment variables that outrank the file for a particular option
_ENV_OVERRIDES = {"outfile": "BEARER_TOKEN_FILE", "capath": "X509_CERT_DIR"}


class ConfigError(Exception):
    pass


def path(configdir):
    return os.path.join(os.path.expanduser(configdir), FILENAME)


def credkeyPath(configdir, issuer, role):
    return os.path.join(os.path.expanduser(configdir),
                        "credkey-" + issuer + "-" + role)


def _mapping(value, where):
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ConfigError(where + " must be a mapping")
    return value


def load(configdir):
    """Return the parsed configuration, or {} if there is no file."""
    filename = path(configdir)
    try:
        with open(filename, 'r', encoding='utf-8') as file:
            text = file.read()
    except FileNotFoundError:
        return {}
    except (OSError, UnicodeDecodeError) as e:
        raise ConfigError("could not read %s: %s" % (filename, e))
    try:
        import yaml
    except ImportError:
        raise ConfigError(filename + " exists but the python yaml module " +
                          "is not installed; install PyYAML or use --noconfig")
    try:
        config = yaml.safe_load(text)
    except yaml.YAMLError as e:
        raise ConfigError("could not parse %s: %s" % (filename, e))
    config = _mapping(config, filename)
    for key in config:
        if key not in ("defaults", "issuers", "doctor"):
            raise ConfigError("%s: unknown section %r" % (filename, key))
    return config


def save(configdir, config):
    """Atomically write the configuration, keeping the previous one as
    config.yaml.bak.  Returns the file name."""
    import yaml
    filename = path(configdir)
    dirname = os.path.dirname(filename)
    os.makedirs(dirname, exist_ok=True)
    header = ("# htgettoken defaults, written by htgettoken-doctor.\n"
              "# Option names are htgettoken long options; see htgettoken(1).\n")
    text = header + yaml.safe_dump(config, default_flow_style=False)
    if os.path.exists(filename):
        with open(filename, 'r', encoding='utf-8') as file:
            _writeFile(filename + ".bak", file.read())
    _writeFile(filename, text)
    return filename


def saveCredkey(configdir, issuer, role, credkey):
    """Write a credkey cache file in the form htgettoken itself uses."""
    filename = credkeyPath(configdir, issuer, role)
    os.makedirs(os.path.dirname(filename), exist_ok=True)
    _writeFile(filename, credkey + '\n')
    return filename


def readCredkey(configdir, issuer, role):
    """Return the cached credkey, or None if missing, unreadable or empty."""
    try:
        with open(credkeyPath(configdir, issuer, role), 'r') as file:
            return file.read().strip() or None
    except (OSError, UnicodeDecodeError):
        return None


def _writeFile(filename, text):
    # write through a symlink, e.g. into a dotfiles repository
    filename = os.path.realpath(filename)
    # mkstemp creates the file with mode 600
    (fd, tmpname) = tempfile.mkstemp(dir=os.path.dirname(filename),
                                     prefix=".htgettoken-")
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as file:
            file.write(text)
        os.replace(tmpname, filename)
    except BaseException:
        if os.path.exists(tmpname):
            os.remove(tmpname)
        raise


def checkOption(parser, name, value, where="config"):
    """Validate one option and return it as a list of command line args."""
    option = parser.get_option("--" + str(name))
    if option is None or name in FORBIDDEN:
        raise ConfigError("%s: unknown option %r" % (where, name))
    if not option.takes_value():
        if not isinstance(value, bool):
            raise ConfigError("%s: %s must be true or false" % (where, name))
        return ["--" + name] if value else []
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise ConfigError("%s: %s must be a string or a number" % (where, name))
    try:
        option.convert_value("--" + name, str(value))
    except optparse.OptionValueError as e:
        raise ConfigError("%s: %s" % (where, e))
    return ["--%s=%s" % (name, value)]


def _explicit(parser, args):
    """Return only the options that are really present in args, as opposed
    to the parser's defaults."""
    (values, _) = parser.parse_args(list(args), optparse.Values())
    return values


def configArgs(parser, config, givenargs, serverargs=()):
    """Translate the sections of config that apply to this run into
    command line args.  givenargs are the higher priority options, from the
    environment and command line, and serverargs the lower priority ones
    from the optserver; both take part in choosing the issuer and role.
    """
    given = _explicit(parser, givenargs)
    server = _explicit(parser, serverargs)

    defaults = _mapping(config.get("defaults"), "defaults")
    issuer = (getattr(given, "issuer", None) or defaults.get("issuer") or
              getattr(server, "issuer", None) or "default")
    issuers = _mapping(config.get("issuers"), "issuers")
    where = "issuers." + str(issuer)
    section = dict(_mapping(issuers.get(issuer), where))
    roles = _mapping(section.pop("roles", None), where + ".roles")
    if "issuer" in section:
        raise ConfigError(where + ": issuer can only be set in defaults")

    merged = dict(defaults)
    merged.update(section)
    role = (getattr(given, "role", None) or merged.get("role") or
            getattr(server, "role", None) or "default")
    where += ".roles." + str(role)
    rolesection = _mapping(roles.get(role), where)
    for name in ("issuer", "role"):
        if name in rolesection:
            raise ConfigError("%s: %s cannot be set here" % (where, name))
    merged.update(rolesection)

    args = []
    for name, value in merged.items():
        if os.getenv(_ENV_OVERRIDES.get(name, "")):
            continue
        args += checkOption(parser, name, value)
    return args
