"""htgettoken-doctor: check an htgettoken setup and, through a full-screen
guided wizard, write the user's defaults and credkey caches.

See htgettoken-doctor(1).
"""

import copy
import optparse
import os
import shutil
import stat
import subprocess
import sys
import sysconfig

import urllib3

import htgettoken
from htgettoken import fdp, userconfig
try:
    from htgettoken import tui
except ImportError:
    # native Windows has no curses; --check and --list still work
    tui = None

prog = "htgettoken-doctor"

DEFAULT_SERVER = "htvaultprod.fnal.gov"
# issuers other than the Fermi Data Platform's; their tokens are separate
OTHER_ISSUERS = ("dune", "mu2e", "nova")
KNOWN_ISSUERS = (fdp.ISSUER,) + OTHER_ISSUERS


GREEN = "32"
YELLOW = "33"
RED = "1;31"

# set by run() from --color
usecolor = False


class Quit(Exception):
    """The user ended the wizard early."""


# -- terminal output --

def wantColor(when):
    """Decide whether to color; see https://no-color.org for NO_COLOR."""
    if when != "auto":
        return when == "always"
    return (sys.stdout.isatty() and not os.getenv("NO_COLOR") and
            os.getenv("TERM") != "dumb")


def paint(text, color):
    return "\033[%sm%s\033[0m" % (color, text) if usecolor else text


def checkName(answer):
    if not userconfig.NAME_RE.match(answer):
        raise ValueError("%r is not a valid name: use letters, digits, "
                         "'_', '-' and '.'" % answer)
    return answer


def checkServer(answer):
    try:
        serverURL(answer)
    except ValueError:
        raise ValueError("%r is not a valid host name or https URL" % answer)
    return answer


def checkCredkey(answer):
    if not answer or any(c.isspace() or c in "/%?#" for c in answer):
        raise ValueError("a credkey is a single word, normally a user name")
    return answer


# -- checks --

class Report:
    """Collects check results, and prints them unless quiet."""

    def __init__(self, quiet=False):
        self.quiet = quiet
        self.results = []

    @property
    def problems(self):
        return len([level for (level, _) in self.results if level == "FAIL"])

    def _add(self, level, color, msg):
        self.results.append((level, msg))
        if not self.quiet:
            print("  " + paint("[%s]" % level.center(4), color) + " " + msg)

    def ok(self, msg):
        self._add("ok", GREEN, msg)

    def note(self, msg):
        self._add("note", YELLOW, msg)

    def bad(self, msg):
        self._add("FAIL", RED, msg)


def serverURL(server):
    """Expand a vault server name the same way htgettoken does."""
    url = server if '://' in server else 'https://' + server
    try:
        parsed = urllib3.util.parse_url(url)
    except urllib3.exceptions.LocationParseError:
        raise ValueError(server)
    if parsed.scheme != "https" or not parsed.host or ' ' in server:
        raise ValueError(server)
    return "https://%s:%d" % (parsed.host, parsed.port or 8200)


def kerberosPrincipal():
    """Return (principal, None) for a usable ticket or (None, reason)."""
    if htgettoken.gssapi is None:
        return (None, "the python gssapi module is not usable")
    try:
        creds = htgettoken.gssapi.Credentials(usage="initiate")
        if creds.lifetime is not None and creds.lifetime <= 0:
            return (None, "the ticket has expired")
        return (str(creds.name), None)
    except Exception:
        return (None, "there is no valid ticket; run kinit")


def sshKeyCount():
    try:
        agent = htgettoken.paramiko.Agent()
        count = len(agent.get_keys())
        agent.close()
        return count
    except Exception:
        return 0


def checkEnvironment(report, config, configdir):
    defaults = config.get("defaults") or {}
    (principal, reason) = kerberosPrincipal()
    if defaults.get("nokerberos"):
        report.note("Kerberos is turned off in the configuration")
    elif principal is None:
        report.note("Kerberos: " + reason)
    else:
        report.ok("Kerberos ticket for " + principal)

    count = sshKeyCount()
    if count:
        report.ok("ssh-agent holds %d key(s)" % count)
    else:
        report.note("ssh-agent: no keys (only needed for ssh authentication)")

    for command in ("jq", "htdecodetoken"):
        if shutil.which(command) is None:
            report.note(command + " is not on PATH; htdecodetoken and " +
                        "httokensh will not work")
    if os.getenv("HTGETTOKENOPTS"):
        report.note("HTGETTOKENOPTS is set and overrides the configuration "
                    "file: " + os.environ["HTGETTOKENOPTS"])
    if os.getenv("BEARER_TOKEN_FILE"):
        report.note("BEARER_TOKEN_FILE is set and overrides outfile in the "
                    "configuration file")

    filename = userconfig.path(configdir)
    if os.path.exists(filename):
        report.ok("configuration file " + filename)
        if os.stat(filename).st_mode & stat.S_IWOTH:
            report.bad(filename + " is writable by everyone; anyone could "
                       "redirect your logins. Run: chmod 600 " + filename)
    else:
        report.note("no configuration file yet (%s)" % filename)
    return principal


def checkConfig(report, parser, config):
    """Validate every section of the configuration."""
    pairs = [(None, None)] + configuredPairs(config)
    good = True
    seen = set()
    for (issuer, role) in pairs:
        args = []
        if issuer is not None:
            args = ["--issuer=" + issuer, "--role=" + role]
        try:
            userconfig.configArgs(parser, config, args)
        except userconfig.ConfigError as e:
            good = False
            if str(e) not in seen:
                seen.add(str(e))
                report.bad("configuration: " + str(e))
    if good and config:
        report.ok("configuration is valid")
    return good


def checkServerHealth(report, server, cafile=None, capath=None):
    """Make a single unauthenticated request to vault's public health URL."""
    url = serverURL(server)
    pool = fdp.makePool(cafile, capath)
    try:
        resp = pool.request("GET", url + "/v1/sys/health", retries=1)
    except Exception as e:
        reason = getattr(e, "reason", None) or e
        report.bad("vault server %s: %s" % (url, reason))
        return False
    finally:
        pool.clear()
    # 429, 472 and 473 are healthy standby servers
    if resp.status in (200, 429, 472, 473):
        report.ok("vault server %s is reachable and healthy" % url)
        return True
    report.bad("vault server %s answered with status %d" % (url, resp.status))
    return False


def checkCredkeys(report, config, configdir):
    for (issuer, role) in configuredPairs(config):
        name = "%s/%s" % (issuer, role)
        credkey = userconfig.readCredkey(configdir, issuer, role)
        if credkey:
            report.ok("credkey for %s: %s" % (name, credkey))
        elif effective(config, issuer, role).get("credkey"):
            report.ok("credkey for %s is set in the configuration" % name)
        else:
            report.bad("no credkey for %s: only an OIDC login can work "
                       "until it is created" % name)


# -- configuration helpers --

def rolesOf(config, issuer):
    section = (config.get("issuers") or {}).get(issuer) or {}
    return [str(role) for role in section.get("roles") or {}]


def configuredPairs(config):
    """Return every (issuer, role) that the configuration mentions."""
    pairs = []
    for issuer in config.get("issuers") or {}:
        section = config["issuers"][issuer] or {}
        roles = rolesOf(config, issuer)
        role = str(section.get("role") or "default")
        if not roles or (section.get("role") and role not in roles):
            roles.append(role)
        pairs += [(str(issuer), role) for role in roles]
    return pairs


def configuredRoles(config):
    """Like configuredPairs, for a configuration made by the wizard, where
    every issuer lists its roles."""
    return [(issuer, role) for issuer in config["issuers"]
            for role in config["issuers"][issuer]["roles"]]


def effective(config, issuer, role):
    """Merge the sections that apply to issuer and role."""
    merged = dict(config.get("defaults") or {})
    section = dict((config.get("issuers") or {}).get(issuer) or {})
    roles = section.pop("roles", None) or {}
    merged.update(section)
    merged.update(roles.get(role) or {})
    return merged


def wellFormed(config):
    """True if every section is a mapping, so the helpers above can be used."""
    def isMap(value):
        return value is None or isinstance(value, dict)
    if not isMap(config.get("defaults")) or not isMap(config.get("issuers")):
        return False
    for section in (config.get("issuers") or {}).values():
        if not isMap(section) or not isMap((section or {}).get("roles")):
            return False
        if not all(isMap(v) for v in ((section or {}).get("roles") or {}).values()):
            return False
    return True


def cachedPairs(configdir, issuers=()):
    """Return the (issuer, role) pairs that have credkey files.  Both names
    may contain '-', so prefer issuers that are already known and otherwise
    split at the first one."""
    try:
        files = sorted(os.listdir(os.path.expanduser(configdir)))
    except OSError:
        return []
    known = sorted(set(issuers) | set(KNOWN_ISSUERS), key=len, reverse=True)
    pairs = []
    for file in files:
        if not file.startswith("credkey-"):
            continue
        rest = file[len("credkey-"):]
        for issuer in known:
            if rest.startswith(issuer + "-"):
                role = rest[len(issuer) + 1:]
                break
        else:
            (issuer, _, role) = rest.partition("-")
        if userconfig.NAME_RE.match(issuer) and userconfig.NAME_RE.match(role):
            pairs.append((issuer, role))
    return pairs


def setOption(section, name, value):
    """Set an option, or remove it when it has its built-in default."""
    if value in (None, False, ""):
        section.pop(name, None)
    else:
        section[name] = value


# -- running htgettoken --

def heading(text):
    print("\n== " + text + " ==")


def suggestCredkey(configdir, issuer, principal):
    """Suggest the key of another role, else the Kerberos user name."""
    pairs = cachedPairs(configdir, (issuer,))
    for (i, role) in sorted(pairs, key=lambda pair: pair[0] != issuer):
        credkey = userconfig.readCredkey(configdir, i, role)
        if credkey:
            return credkey
    if principal and "/" not in principal:
        return principal.split("@")[0]
    return None


def findHtgettoken():
    """Find the htgettoken program that belongs to this installation."""
    for dirname in (os.path.dirname(os.path.abspath(sys.argv[0])),
                    sysconfig.get_path("scripts")):
        candidate = os.path.join(dirname, "htgettoken")
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    return shutil.which("htgettoken")


def runHtgettoken(configdir, issuer, role, extra=()):
    """Run htgettoken with the saved configuration; True if it worked."""
    command = findHtgettoken()
    if command is None:
        print("  the htgettoken command was not found")
        return False
    args = [command, "-i", issuer, "-r", role] + list(extra)
    if configdir != "~/.config/htgettoken":
        args += ["-c", configdir]
    print("\n$ " + " ".join(args))
    sys.stdout.flush()
    return subprocess.call(args) == 0


# -- wizard --

class Wizard:
    """One method per step.  Each changes only self.config and the other
    attributes named in SAVED, which are restored when the user goes back.
    A step returns False if it had nothing to ask."""

    SAVED = ("config", "enter", "login")

    def __init__(self, ui, parser, config, configdir, opts):
        self.ui = ui
        self.parser = parser
        self.old = config
        self.config = copy.deepcopy(config)
        for name in ("defaults", "issuers"):
            self.config[name] = self.config.get(name) or {}
        self.configdir = configdir
        self.opts = opts
        self.principal = None
        self.experiments = []       # found, configured or added by hand
        self.chosen = None          # experiments that were selected
        self.others = None          # other issuers that were selected
        self.rolepicks = {}         # pair: whether it was selected
        self.enter = {}             # pair: credkey to write
        self.login = []             # pairs to log in to
        self.test = False

    def run(self):
        """Ask everything; returns only if the result is to be written."""
        steps = [self.status, self.askExperiments, self.askOthers,
                 self.askRoles, self.askDefaults, self.askServer,
                 self.askAuthentication, self.askTokenFiles, self.askOptions,
                 self.askCredkeys, self.askTest, self.summary]
        history = []
        position = 0
        while position < len(steps):
            saved = {name: copy.deepcopy(getattr(self, name))
                     for name in self.SAVED}
            try:
                if steps[position]() is not False:
                    history.append((position, saved))
                position += 1
            except tui.Back:
                if not history:
                    raise Quit()
                (position, saved) = history.pop()
                for (name, value) in saved.items():
                    setattr(self, name, value)

    # -- steps --

    def status(self):
        report = Report(quiet=True)
        self.ui.busy("Checking the current setup and looking for "
                     "experiments...")
        self.principal = checkEnvironment(report, self.old, self.configdir)
        checkConfig(report, self.parser, self.old)
        checkCredkeys(report, self.old, self.configdir)
        self.experiments = findExperiments(report, self.old, self.opts)
        known = [role for exp in self.experiments for role in fdp.rolesFor(exp)]
        for role in self.amscRoles():
            # an experiment that is in use but was not found
            for suffix in ("read", "write"):
                name = role[:-len(suffix)]
                if role.endswith(suffix) and role not in known and \
                        userconfig.NAME_RE.match(name) and \
                        name not in self.experiments:
                    self.experiments.append(name)
        self.experiments.sort(key=str.lower)
        self.ui.view("setup check", "The following questions start from your "
                     "current settings. Nothing is written until the end.",
                     report.results)

    def usedPairs(self):
        """Pairs in the configuration, or else with a cached credkey."""
        return configuredPairs(self.old) or cachedPairs(self.configdir)

    def amscRoles(self):
        pairs = configuredPairs(self.old) + cachedPairs(self.configdir,
                                                        self.old.get("issuers") or ())
        roles = []
        for (issuer, role) in pairs:
            if issuer == fdp.ISSUER and role not in roles:
                roles.append(role)
        return roles

    def askExperiments(self):
        if self.chosen is None:
            used = [role for (issuer, role) in self.usedPairs()
                    if issuer == fdp.ISSUER]
            self.chosen = [exp for exp in self.experiments
                           if set(fdp.rolesFor(exp)) & set(used)]

        def add(ui):
            name = ui.text("add an experiment", "Name of the experiment's "
                           "directory below /amsc.", check=checkName)
            if name not in self.experiments:
                self.experiments.append(name)
            return (name, name)

        self.chosen = self.ui.checklist(
            "experiments", "Select the experiments that you are a member of "
            "on the Fermi Data Platform. Type a letter to jump to a name.",
            [(exp, exp) for exp in self.experiments], self.chosen, add=add)

    def askOthers(self):
        configured = [str(i) for i in self.old.get("issuers") or {}]
        if self.others is None:
            self.others = [issuer for (issuer, _) in self.usedPairs()
                           if issuer != fdp.ISSUER]
        names = sorted(set(OTHER_ISSUERS) | set(configured) |
                       set(self.others) - {fdp.ISSUER})
        self.others = self.ui.checklist(
            "other issuers", "Some experiments also have a token issuer of "
            "their own, separate from the Fermi Data Platform. Select those "
            "that you need; most people who only use the platform need none.",
            [(name, name) for name in names if name != fdp.ISSUER],
            self.others, add=lambda ui: 2 * (ui.text(
                "add an issuer", "Name of the issuer in vault.",
                check=checkName),))

    def askRoles(self):
        used = self.usedPairs()
        items = []
        suggested = set()

        def addItem(pair, label, default):
            items.append((pair, label))
            if self.rolepicks.get(pair, default):
                suggested.add(pair)

        known = set()
        for exp in self.chosen:
            items.append((None, exp))
            pairs = [(fdp.ISSUER, role) for role in fdp.rolesFor(exp)]
            known.update(pairs)
            for pair in pairs:
                # suggest only reading for an experiment that is new here
                new = not set(pairs) & set(used)
                addItem(pair, pair[1], pair in used or
                        (new and pair == pairs[0]))
        unchosen = [(fdp.ISSUER, role) for exp in self.experiments
                    if exp not in self.chosen for role in fdp.rolesFor(exp)]
        rest = [(fdp.ISSUER, role) for role in self.amscRoles()]
        rest = [pair for pair in rest if pair not in known and
                pair not in unchosen]
        if rest:
            items.append((None, "Other %s roles that you have used" % fdp.ISSUER))
            for pair in rest:
                addItem(pair, pair[1], pair in configuredPairs(self.old))
        cached = cachedPairs(self.configdir, self.others)
        for issuer in self.others:
            items.append((None, "Issuer " + issuer))
            pairs = [pair for pair in configuredPairs(self.old) + cached
                     if pair[0] == issuer] or [(issuer, "default")]
            for pair in sorted(set(pairs)):
                addItem(pair, "%s/%s" % pair, pair in used or
                        issuer not in [i for (i, _) in used])
        # roles added by hand earlier
        shown = [item[0] for item in items]
        for pair in self.rolepicks:
            if pair not in shown and pair not in unchosen and \
                    pair[0] in [fdp.ISSUER] + self.others:
                addItem(pair, "%s/%s" % pair, False)

        if not items:
            self.ui.view("nothing selected", "Select at least one experiment "
                         "or issuer, with the space bar.", [],
                         "Enter goes back")
            raise tui.Back()

        def add(ui):
            issuers = [fdp.ISSUER] + self.others
            issuer = issuers[0]
            if len(issuers) > 1:
                issuer = ui.choose("add a role", "Issuer of the role:",
                                   [(i, i) for i in issuers])
            pair = (issuer, ui.text("add a role", "Name of the role at issuer "
                                    "%s." % issuer, check=checkName))
            return (pair, "%s/%s" % pair)

        pairs = self.ui.checklist(
            "roles", "Select the roles to enable. Only those that your "
            "experiment has granted to you will work.", items, suggested,
            minimum=1, add=add)
        self.rolepicks = {item[0]: False for item in items if item[0]}
        self.rolepicks.update({pair: True for pair in pairs})

        old = self.config["issuers"]
        new = {}
        for (issuer, role) in pairs:
            if issuer not in new:
                new[issuer] = dict(old.get(issuer) or {}, roles={})
            oldroles = (old.get(issuer) or {}).get("roles") or {}
            new[issuer]["roles"][role] = dict(oldroles.get(role) or {})
        self.config["issuers"] = new

    def askDefaults(self):
        defaults = self.config["defaults"]
        pairs = configuredRoles(self.config)
        issuer = defaults.get("issuer")
        default = (issuer, (self.config["issuers"].get(issuer) or {}).get("role"))
        asked = len(pairs) > 1
        if default not in pairs:
            default = pairs[0]
        if asked:
            default = self.ui.choose(
                "default role", "Which token should htgettoken get when it is "
                "run without options?", [(p, "%s/%s" % p) for p in pairs],
                default)
        defaults["issuer"] = default[0]
        for (issuer, section) in self.config["issuers"].items():
            roles = list(section["roles"])
            role = section.get("role")
            if role not in roles:
                role = "default" if "default" in roles else roles[0]
            if issuer == default[0]:
                role = default[1]
            elif len(roles) > 1:
                role = self.ui.choose(
                    "default role for " + issuer, "Which role should "
                    "htgettoken -i %s use without -r?" % issuer,
                    [(r, r) for r in roles], role)
            section["role"] = role
        return asked

    def askServer(self):
        defaults = self.config["defaults"]
        server = self.opts.vaultserver or defaults.get("vaultserver") or \
            DEFAULT_SERVER
        while True:
            server = self.ui.text("vault server", "Host name or URL of the "
                                  "vault server.", server, checkServer)
            if self.opts.offline:
                break
            self.ui.busy("Contacting %s..." % server)
            report = Report(quiet=True)
            if checkServerHealth(report, server, defaults.get("cafile"),
                                 defaults.get("capath")):
                break
            if self.ui.confirm("vault server", report.results[-1][1] +
                               ". Use it anyway?", False):
                break
        defaults["vaultserver"] = server

    def askAuthentication(self):
        defaults = self.config["defaults"]
        picked = self.ui.checklist(
            "authentication", "htgettoken first uses a cached vault token. "
            "Select what it may try next; a login in a web browser is always "
            "the last resort. A headless login shows a URL and QR code to "
            "open on another device, but then also makes jobs without a "
            "terminal wait for it.",
            [("kerberos", "Kerberos ticket"), ("ssh", "ssh-agent keys"),
             ("headless", "headless logins")],
            [name for (name, on) in (
                ("kerberos", not defaults.get("nokerberos")),
                ("ssh", not defaults.get("nossh")),
                ("headless", defaults.get("headless"))) if on])
        setOption(defaults, "nokerberos", "kerberos" not in picked)
        setOption(defaults, "nossh", "ssh" not in picked)
        setOption(defaults, "headless", "headless" in picked)
        try:
            import requests_fermi_sso  # noqa: F401
        except ImportError:
            if not defaults.get("ssoapprove"):
                return
        methods = [("", "no, I approve logins myself")]
        methods += [(m, "with " + m) for m in htgettoken.ssoapprovemethods]
        setOption(defaults, "ssoapprove", self.ui.choose(
            "automatic approval", "Approve logins automatically through "
            "Fermilab SSO?", methods, defaults.get("ssoapprove") or ""))

    def askTokenFiles(self):
        pairs = configuredRoles(self.config)
        if len(pairs) < 2:
            return False

        def names(issuer, role):
            tail = "_u%uid-" + issuer + "-" + role
            return {"outfile": "/tmp/bt" + tail,
                    "vaulttokenfile": "/tmp/vt" + tail}

        def options(issuer, role):
            return self.config["issuers"][issuer]["roles"][role]

        current = any(options(*pair).get("outfile") == names(*pair)["outfile"]
                      for pair in pairs)
        separate = self.ui.choose(
            "token files", "With one shared token file, getting a token for "
            "one role replaces that of another. With separate files you keep "
            "them all, but other programs only find a token if you set "
            "BEARER_TOKEN_FILE to its file.",
            [(False, "One shared token file"),
             (True, "A separate token file for each role")], current)
        for pair in pairs:
            for (name, value) in names(*pair).items():
                if separate:
                    options(*pair).setdefault(name, value)
                elif options(*pair).get(name) == value:
                    del options(*pair)[name]

    def askOptions(self):
        config = self.config
        pairs = configuredRoles(config)
        sections = [(config["defaults"], "every run")]
        for (issuer, section) in config["issuers"].items():
            sections.append((section, "issuer " + issuer))
        for (issuer, role) in pairs:
            sections.append((config["issuers"][issuer]["roles"][role],
                             "%s/%s" % (issuer, role)))
        names = []
        for option in self.parser.option_list:
            name = option._long_opts[0][2:]
            if name not in ("issuer", "role") + userconfig.FORBIDDEN and \
                    option.help != optparse.SUPPRESS_HELP:
                names.append((name, "%-18s %s" % (name, option.help)))
        while True:
            name = self.ui.choose(
                "other options", "Any other htgettoken option can be given a "
                "default too. Choose one to set or remove it.",
                [("", "Done")] + sorted(names), "")
            if not name:
                return
            try:
                self.askOption(name, sections)
            except tui.Back:
                pass

    def askOption(self, name, sections):
        choices = []
        for (i, (section, label)) in enumerate(sections):
            if name in section:
                label += "   (now %s)" % section[name]
            choices.append((i, label))
        section = sections[self.ui.choose(
            name, "Where should this option apply?", choices, 0)][0]

        def check(value):
            if value != "":
                try:
                    userconfig.checkOption(self.parser, name, value)
                except userconfig.ConfigError as e:
                    raise ValueError(str(e))
            return value

        option = self.parser.get_option("--" + name)
        if option.takes_value():
            value = self.ui.text(name, option.help + ". Leave it empty to "
                                 "remove the setting.",
                                 str(section.get(name, "")), check)
        else:
            value = self.ui.choose(name, option.help, [
                (True, "On"), (False, "Off"), ("", "Not set here")],
                section.get(name, ""))
        if value == "":
            section.pop(name, None)
        else:
            # an explicit false can override a less specific true
            section[name] = value

    def askCredkeys(self):
        self.enter = {}
        self.login = []
        missing = [pair for pair in configuredRoles(self.config)
                   if not userconfig.readCredkey(self.configdir, *pair) and
                   not effective(self.config, *pair).get("credkey")]
        if not missing:
            return False
        names = ", ".join("%s/%s" % pair for pair in missing)
        about = ("htgettoken needs a credkey to find your credentials in "
                 "vault. Logging in creates it. If you have logged in with a "
                 "role before, on any machine, it can be entered instead and "
                 "is normally your user name.")
        choices = [("login", "Log in now"), ("enter", "Enter the credkey"),
                   ("skip", "Skip")]
        how = choices[0][0]
        if len(missing) > 1:
            how = self.ui.choose(
                "credkeys", "%s Missing for: %s." % (about, names),
                [("login", "Log in now to each of them"),
                 ("enter", "Enter one credkey for all of them"),
                 ("each", "Decide for each of them"),
                 ("skip", "Skip")], how)
        else:
            how = "each"
        credkey = None
        for pair in missing:
            action = how
            if how == "each":
                action = self.ui.choose("credkey for %s/%s" % pair, about,
                                        choices, "login")
            if action == "login":
                self.login.append(pair)
            elif action == "enter":
                if credkey is None or how == "each":
                    credkey = self.ui.text(
                        "credkey", "Credkey for %s:" %
                        (names if how == "enter" else "%s/%s" % pair),
                        credkey or suggestCredkey(self.configdir, pair[0],
                                                  self.principal), checkCredkey)
                self.enter[pair] = credkey

    def testable(self):
        return [pair for pair in configuredRoles(self.config)
                if pair not in self.login and (
                    pair in self.enter or
                    userconfig.readCredkey(self.configdir, *pair) or
                    effective(self.config, *pair).get("credkey"))]

    def askTest(self):
        pairs = self.testable()
        self.test = False
        if not pairs or self.opts.offline or self.opts.dryrun:
            return False
        self.test = self.ui.confirm(
            "test", "Get a token for each of these roles after writing the "
            "settings, without opening a login? " +
            ", ".join("%s/%s" % pair for pair in pairs))

    def summary(self):
        import yaml
        report = Report(quiet=True)
        valid = checkConfig(report, self.parser, self.config)
        lines = list(report.results) + [(None, "")]
        text = yaml.safe_dump(self.config, default_flow_style=False)
        lines += [(None, line) for line in text.splitlines()] + [(None, "")]
        for (pair, credkey) in self.enter.items():
            lines.append((None, "Create %s: %s" % (
                userconfig.credkeyPath(self.configdir, *pair), credkey)))
        for pair in self.login:
            lines.append((None, "Log in to %s/%s" % pair))
        if not valid:
            self.ui.view("summary", "These settings cannot be used.", lines,
                         "Enter goes back")
            raise tui.Back()
        if self.opts.dryrun:
            self.ui.view("summary", "Dry run: nothing will be written.", lines,
                         "Enter ends")
        else:
            self.ui.view("summary", "These settings will be written to %s." %
                         userconfig.path(self.configdir), lines,
                         "Enter WRITES the settings")


def fdpURL(config, opts):
    return (opts.fdpurl or os.getenv("HTGETTOKEN_FDP_URL") or
            (config.get("doctor") or {}).get("fdpurl") or fdp.DEFAULT_URL)


def findExperiments(report, config, opts):
    """List the experiments, or return [] with a note if that fails."""
    if opts.offline:
        return []
    url = fdpURL(config, opts)
    defaults = config.get("defaults") or {}
    try:
        names = fdp.listExperiments(url, defaults.get("cafile"),
                                    defaults.get("capath"))
    except fdp.DiscoveryError as e:
        report.note("could not list the experiments, they have to be added by "
                    "hand: %s" % e)
        return []
    report.ok("%d experiments found at %s" % (len(names), url))
    return names


def finish(wizard, configdir, opts):
    """Write what the wizard decided, log in and test."""
    config = wizard.config
    if opts.dryrun:
        print("Dry run: nothing was written.")
        return 0
    if config != wizard.old:
        print("Wrote " + userconfig.save(configdir, config))
    else:
        print("The configuration did not change.")
    for (pair, credkey) in wizard.enter.items():
        print("Wrote " + userconfig.saveCredkey(configdir, pair[0], pair[1],
                                                credkey))
    failed = [pair for pair in wizard.login
              if not runHtgettoken(configdir, *pair)]
    if wizard.test:
        failed += [pair for pair in wizard.testable()
                   if not runHtgettoken(configdir, pair[0], pair[1],
                                        ["--nooidc"])]

    heading("Done")
    report = Report()
    for (issuer, role) in failed:
        report.bad("no token for %s/%s. To log in again: "
                   "htgettoken -i %s -r %s" % (issuer, role, issuer, role))
    issuer = config["defaults"]["issuer"]
    print("htgettoken                     gets a token for %s/%s" %
          (issuer, config["issuers"][issuer]["role"]))
    print("htgettoken -i ISSUER -r ROLE   selects another one")
    return 1 if failed else 0


def makeParser():
    parser = optparse.OptionParser(
        usage="usage: %prog [options]", prog=prog, version=htgettoken.version,
        description="Check the htgettoken setup, then ask for the default "
        "experiments, roles, vault server and other options and write them to "
        "the configuration file, along with any missing credkey files.")
    parser.add_option("--check", action="store_true", default=False,
                      help="only check the current setup: ask and write "
                      "nothing; the exit value is 1 if there are problems")
    parser.add_option("-l", "--list", action="store_true", default=False,
                      help="only list the experiments on the Fermi Data "
                      "Platform and their roles")
    parser.add_option("-n", "--dry-run", dest="dryrun", action="store_true",
                      default=False,
                      help="go through the questions but write nothing")
    parser.add_option("--offline", action="store_true", default=False,
                      help="do not contact any server in checks")
    parser.add_option("--fdpurl", metavar="URL",
                      help="WebDAV URL of the directory that has one "
                      "subdirectory for each experiment [default: "
                      "$HTGETTOKEN_FDP_URL or %s]" % fdp.DEFAULT_URL)
    parser.add_option("--color", type="choice", metavar="when",
                      choices=["auto", "always", "never"], default="auto",
                      help="color check results: auto, always or never; auto "
                      "means on a terminal unless $NO_COLOR is set "
                      "[default: %default]")
    parser.add_option("-a", "--vaultserver", metavar="HostOrURL",
                      help="vault server to suggest, or to check with --check")
    parser.add_option("-c", "--configdir", metavar="path",
                      default="~/.config/htgettoken",
                      help="htgettoken configuration directory "
                      "[default: %default]")
    return parser


def run(args=None):
    global usecolor
    optparser = makeParser()
    (opts, extra) = optparser.parse_args(args)
    if extra:
        optparser.error("no non-option arguments expected")
    usecolor = wantColor(opts.color)
    if opts.vaultserver:
        try:
            checkServer(opts.vaultserver)
        except ValueError as e:
            optparser.error(str(e))
    if opts.list and opts.offline:
        optparser.error("--list needs to contact a server")
    if not opts.check and not opts.list and \
            not (sys.stdin.isatty() and sys.stdout.isatty()):
        optparser.error("the wizard needs a terminal; use --check or --list "
                        "without one")

    configdir = opts.configdir
    parser = htgettoken.makeParser()
    report = Report()

    try:
        config = userconfig.load(configdir)
        if not wellFormed(config):
            raise userconfig.ConfigError(
                userconfig.path(configdir) + ": every section, issuer and "
                "role must be a mapping")
        if not isinstance((config.get("doctor") or {}).get("fdpurl", ""), str):
            raise userconfig.ConfigError("doctor.fdpurl must be a string")
    except userconfig.ConfigError as e:
        report.bad(str(e))
        print("Fix or move away that file first.")
        return 1

    if opts.list:
        defaults = config.get("defaults") or {}
        try:
            names = fdp.listExperiments(fdpURL(config, opts),
                                        defaults.get("cafile"),
                                        defaults.get("capath"))
        except fdp.DiscoveryError as e:
            report.bad(str(e))
            return 1
        title = "Experiment"
        width = max(len(name) for name in names + [title]) + 2
        rows = [(name, " ".join(fdp.rolesFor(name))) for name in names]
        print(title.ljust(width) + "Roles")
        print("-" * (width - 2) + "  " + "-" * max(len(r) for (_, r) in rows))
        for (name, roles) in rows:
            print(name.ljust(width) + roles)
        return 0

    if not opts.check:
        def ask(ui):
            wizard = Wizard(ui, parser, config, configdir, opts)
            wizard.run()
            return wizard
        if tui is None:
            optparser.error("the wizard needs the python curses module")
        try:
            wizard = tui.run(ask, usecolor)
        except tui.Unavailable as e:
            optparser.error(str(e))
        return finish(wizard, configdir, opts)

    heading("Checking the current setup")
    checkEnvironment(report, config, configdir)
    checkConfig(report, parser, config)
    checkCredkeys(report, config, configdir)
    if not opts.offline:
        servers = {}
        if opts.vaultserver:
            servers[opts.vaultserver] = config.get("defaults") or {}
        else:
            sections = [config.get("defaults") or {}]
            sections += [effective(config, *p) for p in configuredPairs(config)]
            for section in sections:
                if section.get("vaultserver"):
                    servers.setdefault(section["vaultserver"], section)
        for (server, section) in servers.items():
            try:
                checkServerHealth(report, server, section.get("cafile"),
                                  section.get("capath"))
            except ValueError:
                report.bad("%r is not a valid vault server" % server)
    print("\n" + paint("%d problem(s) found" % report.problems,
                       RED if report.problems else GREEN))
    return 1 if report.problems else 0


def main(args=None):
    try:
        status = run(args)
    except (Quit, KeyboardInterrupt):
        print("\nStopped.")
        status = 1
    sys.exit(status)


if __name__ == '__main__':
    main()
