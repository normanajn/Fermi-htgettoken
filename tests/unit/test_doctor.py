import sys

import pytest

from htgettoken import doctor, tui, userconfig


EXPERIMENTS = ["dune", "eic", "lqcd", "mu2e", "nova", "novaend"]
BACK = object()


class Each(list):
    """Answers for the successive times that a screen is shown."""


class FakeUI:
    """Answers screens from {title: answer or Each(answers)}; screens without an
    answer keep the suggestion.  An answer can be a function of it."""

    def __init__(self, answers):
        self.answers = {k: Each(v) if isinstance(v, Each) else v
                        for (k, v) in answers.items()}
        self.shown = []

    def _answer(self, title, suggestion):
        self.shown.append((title, suggestion))
        answer = self.answers.get(title, suggestion)
        if isinstance(answer, Each):
            answer = answer.pop(0) if answer else suggestion
        if answer is BACK:
            raise tui.Back()
        if isinstance(answer, BaseException):
            raise answer
        return answer(suggestion) if callable(answer) else answer

    def busy(self, text):
        pass

    def view(self, title, text, lines, keys=""):
        self.lines = lines
        self._answer(title, None)

    def checklist(self, title, text, items, selected, minimum=0, add=None):
        values = [value for (value, _) in items if value is not None]
        answer = self._answer(title, [v for v in values if v in selected])
        assert len(answer) >= minimum
        assert set(answer) <= set(values), title
        return [v for v in values if v in answer]

    def choose(self, title, text, items, default=None):
        values = [value for (value, _) in items]
        answer = self._answer(title, default if default in values
                              else values[0])
        assert answer in values
        return answer

    def confirm(self, title, text, default=True):
        return self._answer(title, default)

    def text(self, title, text, default="", check=None):
        answer = self._answer(title, default or "")
        return check(answer) if check else answer


@pytest.fixture
def wizard(monkeypatch, tmp_path):
    """Run the doctor with answers.  Returns (exit code, commands, ui)."""
    for name in ("HTGETTOKENOPTS", "BEARER_TOKEN_FILE", "HTGETTOKEN_FDP_URL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(doctor, "kerberosPrincipal",
                        lambda: ("someone@FNAL.GOV", None))
    monkeypatch.setattr(doctor, "sshKeyCount", lambda: 0)
    monkeypatch.setattr(doctor, "checkServerHealth", lambda *args: True)
    monkeypatch.setattr(doctor.fdp, "listExperiments",
                        lambda *args: list(EXPERIMENTS))
    # as if requests_fermi_sso is not installed
    monkeypatch.setitem(sys.modules, "requests_fermi_sso", None)
    monkeypatch.setattr(doctor, "findHtgettoken", lambda: "htgettoken")
    for stream in (sys.stdin, sys.stdout):
        monkeypatch.setattr(stream, "isatty", lambda: True, raising=False)

    def run(answers, *args):
        commands = []
        monkeypatch.setattr(doctor.subprocess, "call",
                            lambda command: commands.append(command) or 0)
        ui = FakeUI(answers)
        monkeypatch.setattr(doctor.tui, "run",
                            lambda function, color: function(ui))
        with pytest.raises(SystemExit) as exc:
            doctor.main(["-c", str(tmp_path)] + list(args))
        return (exc.value.code, commands, ui)
    return run


def test_chosen_experiments_offer_their_roles(wizard, tmp_path):
    (code, commands, ui) = wizard({
        "experiments": ["mu2e", "novaend"],
        "roles": lambda suggested: suggested + [("amsc", "novaendwrite")],
        "default role": ("amsc", "novaendread"),
        "token files": True,
        "credkeys": "each",
        "credkey for amsc/novaendwrite": "enter",
        "credkey for amsc/mu2eread": "skip",
    })
    assert code == 0
    # only reading is suggested for new experiments
    assert dict(ui.shown)["roles"] == [("amsc", "mu2eread"),
                                       ("amsc", "novaendread")]
    config = userconfig.load(str(tmp_path))
    assert config["defaults"] == {"vaultserver": "htvaultprod.fnal.gov",
                                  "issuer": "amsc"}
    amsc = config["issuers"]["amsc"]
    assert amsc["role"] == "novaendread"
    assert sorted(amsc["roles"]) == ["mu2eread", "novaendread", "novaendwrite"]
    assert amsc["roles"]["novaendwrite"]["outfile"] == \
        "/tmp/bt_u%uid-amsc-novaendwrite"
    # the suggestion came from the kerberos principal
    assert (tmp_path / "credkey-amsc-novaendwrite").read_text() == "someone\n"
    tail = ["-c", str(tmp_path)]
    assert commands == [
        ["htgettoken", "-i", "amsc", "-r", "novaendread"] + tail,
        ["htgettoken", "-i", "amsc", "-r", "novaendwrite", "--nooidc"] + tail]


def test_nothing_is_written_before_the_end(wizard, tmp_path):
    answers = {"experiments": ["eic"]}
    assert wizard(answers, "--dry-run")[:2] == (0, [])
    for title in ("experiments", "roles", "summary"):
        assert wizard(dict(answers, **{title: KeyboardInterrupt()}))[:2] == \
            (1, [])
    assert wizard({"setup check": BACK})[0] == 1
    assert list(tmp_path.iterdir()) == []


def test_going_back_keeps_the_answers(wizard, tmp_path):
    (code, _, ui) = wizard({
        "experiments": Each([["eic", "lqcd"]]),
        "other issuers": Each([BACK]),
        "roles": Each([BACK, [("amsc", "eicread"), ("amsc", "eicwrite")]]),
        "default role": Each([BACK, ("amsc", "eicwrite")]),
        "credkeys": "skip",
    })
    assert code == 0
    assert [s for (t, s) in ui.shown if t == "experiments"][1] == \
        ["eic", "lqcd"]
    assert [s for (t, s) in ui.shown if t == "roles"][-1] == \
        [("amsc", "eicread"), ("amsc", "eicwrite")]
    amsc = userconfig.load(str(tmp_path))["issuers"]["amsc"]
    assert amsc == {"role": "eicwrite", "roles": {"eicread": {},
                                                  "eicwrite": {}}}


def test_selecting_nothing_goes_back(wizard, tmp_path):
    (code, _, ui) = wizard({"experiments": Each([[], ["eic"]]),
                            "other issuers": Each([[], BACK]),
                            "credkey for amsc/eicread": "skip"})
    assert code == 0
    assert "nothing selected" in dict(ui.shown)
    assert doctor.configuredPairs(userconfig.load(str(tmp_path))) == \
        [("amsc", "eicread")]


ORIGINAL = {
    "defaults": {"vaultserver": "v.example", "issuer": "nova",
                 "nossh": True, "vaulttokenttl": "3d"},
    "issuers": {
        "nova": {"role": "b", "roles": {"a": {"scopes": "x"}, "b": {}}},
        "amsc": {"role": "AdminReadAll", "vaultserver": "w.example",
                 "roles": {"AdminReadAll": {}, "goneread": {},
                           "novawrite": {}}}}}


def test_rerun_with_suggestions_changes_nothing(wizard, tmp_path):
    userconfig.save(str(tmp_path), ORIGINAL)
    for pair in doctor.configuredPairs(ORIGINAL):
        userconfig.saveCredkey(str(tmp_path), pair[0], pair[1], "me")
    (code, _, ui) = wizard({})
    assert code == 0
    # an experiment that is in use but no longer listed is kept
    assert dict(ui.shown)["experiments"] == ["gone", "nova"]
    assert userconfig.load(str(tmp_path)) == ORIGINAL
    assert not (tmp_path / "config.yaml.bak").exists()


def test_deselected_experiment_is_removed(wizard, tmp_path):
    userconfig.save(str(tmp_path), ORIGINAL)
    (code, _, _) = wizard({"experiments": ["nova"], "other issuers": [],
                           "credkeys": "skip"})
    assert code == 0
    config = userconfig.load(str(tmp_path))
    assert list(config["issuers"]) == ["amsc"]
    assert sorted(config["issuers"]["amsc"]["roles"]) == \
        ["AdminReadAll", "novawrite"]
    assert config["defaults"]["issuer"] == "amsc"


def test_existing_credkeys_are_suggested(wizard, tmp_path):
    for (issuer, role) in (("amsc", "novaread"), ("amsc", "novawrite"),
                           ("amsc", "AdminReadAll"), ("mu2e", "default")):
        userconfig.saveCredkey(str(tmp_path), issuer, role, "me")
    (code, _, ui) = wizard({})
    assert code == 0
    shown = dict(ui.shown)
    assert shown["experiments"] == ["nova"]
    assert shown["other issuers"] == ["mu2e"]
    assert shown["roles"] == [("amsc", "novaread"), ("amsc", "novawrite"),
                              ("mu2e", "default")]


def test_works_without_the_list_of_experiments(wizard, tmp_path, monkeypatch):
    def fail(*args):
        raise doctor.fdp.DiscoveryError("unreachable")
    monkeypatch.setattr(doctor.fdp, "listExperiments", fail)
    (code, _, _) = wizard({"other issuers": ["mu2e"], "credkey for "
                           "mu2e/default": "skip"})
    assert code == 0
    assert doctor.configuredPairs(userconfig.load(str(tmp_path))) == \
        [("mu2e", "default")]


def test_other_options_apply_to_the_chosen_section(wizard, tmp_path):
    (code, _, _) = wizard({
        "experiments": ["eic"], "credkey for amsc/eicread": "skip",
        "other options": Each(["minsecs", "nokerberos"]),
        "minsecs": Each([2, "90"]),
        "nokerberos": Each([1, False])})
    assert code == 0
    amsc = userconfig.load(str(tmp_path))["issuers"]["amsc"]
    assert amsc["roles"]["eicread"] == {"minsecs": "90"}
    assert amsc["nokerberos"] is False


def check(tmp_path):
    with pytest.raises(SystemExit) as exc:
        doctor.main(["--check", "--offline", "-c", str(tmp_path)])
    return exc.value.code


def test_check_reports_missing_credkey_and_bad_config(tmp_path, capfd):
    assert check(tmp_path) == 0
    (tmp_path / "config.yaml").write_text("issuers: {amsc: {role: r}}\n")
    assert check(tmp_path) == 1
    assert "no credkey for amsc/r" in capfd.readouterr().out
    userconfig.saveCredkey(str(tmp_path), "amsc", "r", "me")
    assert check(tmp_path) == 0
    (tmp_path / "config.yaml").write_text("issuers: [amsc]\n")
    assert check(tmp_path) == 1


def test_wizard_needs_a_terminal(monkeypatch, tmp_path, capfd):
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False, raising=False)
    with pytest.raises(SystemExit) as exc:
        doctor.main(["-c", str(tmp_path)])
    assert exc.value.code == 2
    assert "needs a terminal" in capfd.readouterr().err


@pytest.mark.parametrize("server,url", [
    ("v.example", "https://v.example:8200"),
    ("https://v.example:443", "https://v.example:443"),
])
def test_server_url(server, url):
    assert doctor.serverURL(server) == url


def test_credkey_names_with_dashes(tmp_path):
    userconfig.saveCredkey(str(tmp_path), "my-exp", "a-b", "me")
    assert doctor.cachedPairs(str(tmp_path), ["my-exp"]) == [("my-exp", "a-b")]
    assert doctor.cachedPairs(str(tmp_path)) == [("my", "exp-a-b")]


def test_color_choice(monkeypatch):
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.setenv("TERM", "xterm")
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True, raising=False)
    assert doctor.wantColor("auto")
    assert not doctor.wantColor("never")
    monkeypatch.setenv("NO_COLOR", "1")
    assert not doctor.wantColor("auto")
    assert doctor.wantColor("always")
    monkeypatch.delenv("NO_COLOR")
    monkeypatch.setattr(sys.stdout, "isatty", lambda: False, raising=False)
    assert not doctor.wantColor("auto")


def test_check_colors_results(tmp_path, capfd):
    (tmp_path / "config.yaml").write_text("issuers: {amsc: {role: r}}\n")
    for (when, expected) in (("always", True), ("never", False)):
        with pytest.raises(SystemExit):
            doctor.main(["--check", "--offline", "--color", when,
                         "-c", str(tmp_path)])
        out = capfd.readouterr().out
        assert ("\033[32m[ ok ]\033[0m" in out) == expected
        assert ("\033[1;31m[FAIL]\033[0m" in out) == expected
        assert ("\033" in out) == expected
