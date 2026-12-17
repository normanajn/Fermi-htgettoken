import os
import stat

import pytest

import htgettoken
from htgettoken import userconfig

CONFIG = {
    "defaults": {"vaultserver": "vault.example", "issuer": "amsc",
                 "nossh": True},
    "issuers": {
        "amsc": {
            "role": "read",
            "roles": {"read": {},
                      "write": {"outfile": "/tmp/w", "nossh": False}}},
        "nova": {"vaultserver": "other.example"},
    },
}


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch):
    for name in ("HTGETTOKENOPTS", "BEARER_TOKEN_FILE", "X509_CERT_DIR"):
        monkeypatch.delenv(name, raising=False)


def resolve(given=(), server=(), config=CONFIG):
    parser = htgettoken.makeParser()
    args = userconfig.configArgs(parser, config, given, server)
    return parser.parse_args(list(server) + args + list(given))[0]


def test_defaults_choose_issuer_and_its_role():
    values = resolve()
    assert (values.vaultserver, values.issuer, values.role) == \
        ("vault.example", "amsc", "read")
    assert values.nossh is True


def test_role_section_overrides_defaults():
    values = resolve(["-r", "write"])
    assert values.outfile == "/tmp/w"
    assert values.nossh is False


def test_default_role_does_not_leak_to_another_issuer():
    values = resolve(["-i", "nova"])
    assert values.role == "default"
    assert values.vaultserver == "other.example"


def test_explicit_default_issuer_is_respected():
    assert resolve(["-i", "default"]).issuer == "default"


def test_command_line_beats_config_beats_optserver():
    assert resolve(["-a", "cli"], ["-a", "srv"]).vaultserver == "cli"
    assert resolve([], ["-a", "srv"]).vaultserver == "vault.example"


def test_optserver_issuer_selects_section_when_nothing_else_does():
    config = {"issuers": CONFIG["issuers"]}
    assert resolve([], ["-i", "amsc"], config).role == "read"


def test_bearer_token_file_beats_configured_outfile(monkeypatch):
    # httokensh depends on this
    monkeypatch.setenv("BEARER_TOKEN_FILE", "/tmp/env")
    assert resolve(["-r", "write"]).outfile is None


@pytest.mark.parametrize("defaults", [
    {"nosuchoption": "x"}, {"configdir": "/x"}, {"nossh": "yes"},
    {"issuer": True}, {"minsecs": "soon"}, {"ssoapprove": "kerberos"},
    {"scopes": ["a", "b"]},
])
def test_bad_options_are_rejected(defaults):
    with pytest.raises(userconfig.ConfigError):
        resolve(config={"defaults": defaults})


def test_load_errors(tmp_path):
    assert userconfig.load(str(tmp_path)) == {}
    for text in ("a: [", "- list", "default: {}"):
        (tmp_path / "config.yaml").write_text(text)
        with pytest.raises(userconfig.ConfigError):
            userconfig.load(str(tmp_path))


def test_save_round_trip_with_backup_and_mode(tmp_path):
    configdir = str(tmp_path / "new")
    filename = userconfig.save(configdir, {"defaults": {"issuer": "one"}})
    userconfig.save(configdir, CONFIG)
    assert userconfig.load(configdir) == CONFIG
    assert "one" in open(filename + ".bak").read()
    if os.name == "posix":
        assert stat.S_IMODE(os.stat(filename).st_mode) == 0o600


def run_main(monkeypatch, tmp_path, *args):
    def stop(parser):
        raise RuntimeError("parsed")
    monkeypatch.setattr(htgettoken, "checkRequiredOptions", stop)
    with pytest.raises(RuntimeError):
        htgettoken.main(["-c", str(tmp_path)] + list(args))
    return htgettoken.options


def test_main_reads_config_and_noconfig_skips_it(monkeypatch, tmp_path):
    userconfig.save(str(tmp_path), CONFIG)
    assert run_main(monkeypatch, tmp_path).role == "read"
    assert run_main(monkeypatch, tmp_path, "--noconfig").vaultserver is None


def test_environment_beats_config(monkeypatch, tmp_path):
    userconfig.save(str(tmp_path), CONFIG)
    monkeypatch.setenv("HTGETTOKENOPTS", "-a env.example -i nova")
    options = run_main(monkeypatch, tmp_path)
    assert (options.vaultserver, options.issuer) == ("env.example", "nova")


def test_main_reports_bad_config(tmp_path, capfd):
    (tmp_path / "config.yaml").write_text("defaults: {bogus: 1}\n")
    with pytest.raises(SystemExit) as exc:
        htgettoken.main(["-c", str(tmp_path)])
    assert exc.value.code == 1
    assert "unknown option 'bogus'" in capfd.readouterr().err
