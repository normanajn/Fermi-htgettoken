import json
import sys
from optparse import OptionParser
from types import SimpleNamespace

import pytest
import urllib3

import htgettoken


def test_ttl2secs_accepts_supported_units():
    assert htgettoken.ttl2secs("7s", "--ttl") == 7
    assert htgettoken.ttl2secs("5m", "--ttl") == 300
    assert htgettoken.ttl2secs("2h", "--ttl") == 7200
    assert htgettoken.ttl2secs("3d", "--ttl") == 259200


@pytest.mark.parametrize("value", ["", "10", "xs", "1w"])
def test_ttl2secs_rejects_invalid_values(value, monkeypatch):
    monkeypatch.setattr(htgettoken, "options", SimpleNamespace(quiet=True))

    with pytest.raises(SystemExit) as excinfo:
        htgettoken.ttl2secs(value, "--ttl")

    assert excinfo.value.code == 1


@pytest.mark.parametrize(
    "path, expected",
    [
        ("/dev/stdout", True),
        ("/dev/stderr", True),
        ("/dev/fd/1", True),
        ("/tmp/token", False),
        ("token", False),
    ],
)
def test_is_dev_file(path, expected):
    assert htgettoken.isDevFile(path) is expected


def test_parseargs_uses_valid_x509_cert_dir(monkeypatch, tmp_path):
    parser = OptionParser()
    parser.add_option("--capath")
    monkeypatch.setenv("X509_CERT_DIR", str(tmp_path))

    htgettoken.parseargs(parser, [])

    assert htgettoken.options.capath == str(tmp_path)


def test_parseargs_ignores_invalid_x509_cert_dir(monkeypatch, tmp_path):
    parser = OptionParser()
    parser.add_option("--capath")
    missing = tmp_path / "missing"
    monkeypatch.setenv("X509_CERT_DIR", str(missing))

    htgettoken.parseargs(parser, [])

    assert htgettoken.options.capath is None


def test_parseargs_preserves_explicit_invalid_capath(monkeypatch, tmp_path):
    parser = OptionParser()
    parser.add_option("--capath")
    missing = tmp_path / "missing"
    monkeypatch.delenv("X509_CERT_DIR", raising=False)

    htgettoken.parseargs(parser, ["--capath", str(missing)])

    assert htgettoken.options.capath == str(missing)


def test_vaulthost_newpool_omits_empty_ca_directory(monkeypatch):
    captured = {}

    def fake_pool(host, **kwargs):
        captured["host"] = host
        captured["kwargs"] = kwargs
        return SimpleNamespace(close=lambda: None)

    monkeypatch.setattr(urllib3, "HTTPSConnectionPool", fake_pool)
    monkeypatch.setattr(
        htgettoken,
        "options",
        SimpleNamespace(vaultcertname=None, capath="", cafile="/tmp/cert.pem"),
    )
    host = htgettoken.vaulthost(urllib3.util.parse_url("https://vault.example:8200"))
    host.ips = ["127.0.0.1"]

    host.newpool()

    assert captured["host"] == "127.0.0.1"
    assert captured["kwargs"]["ca_cert_dir"] is None
    assert captured["kwargs"]["ca_certs"] == "/tmp/cert.pem"
    assert captured["kwargs"]["assert_hostname"] == "vault.example"
    assert captured["kwargs"]["port"] == 8200


def test_vaulthost_newpool_preserves_ca_directory(monkeypatch, tmp_path):
    captured = {}

    def fake_pool(host, **kwargs):
        captured["kwargs"] = kwargs
        return SimpleNamespace(close=lambda: None)

    monkeypatch.setattr(urllib3, "HTTPSConnectionPool", fake_pool)
    monkeypatch.setattr(
        htgettoken,
        "options",
        SimpleNamespace(vaultcertname="alias.example", capath=str(tmp_path), cafile=""),
    )
    host = htgettoken.vaulthost(urllib3.util.parse_url("https://vault.example:8200"))
    host.ips = ["127.0.0.1"]

    host.newpool()

    assert captured["kwargs"]["ca_cert_dir"] == str(tmp_path)
    assert captured["kwargs"]["assert_hostname"] == "alias.example"


def test_display_headless_auth_shows_url_and_boxed_code(capfd, monkeypatch):
    # force the no-qrcode path so the box is deterministic
    monkeypatch.setitem(sys.modules, "qrcode", None)

    htgettoken.displayHeadlessAuth("https://issuer.example/device/abc", "WXYZ-1234")

    err = capfd.readouterr().err
    assert "https://issuer.example/device/abc" in err
    assert "WXYZ-1234" in err
    # the code is drawn in an ASCII box
    assert "+--" in err
    assert "When prompted, enter code:" in err
    # qrcode not importable -> the install hint is shown
    assert "qrcode" in err


def test_display_headless_auth_without_user_code(capfd, monkeypatch):
    monkeypatch.setitem(sys.modules, "qrcode", None)

    htgettoken.displayHeadlessAuth("https://issuer.example/device/abc", None)

    err = capfd.readouterr().err
    assert "https://issuer.example/device/abc" in err
    # no code means no box
    assert "When prompted, enter code:" not in err


def test_display_headless_auth_survives_qrcode_errors(capfd, monkeypatch):
    class BrokenQR(object):
        def QRCode(self, *args, **kwargs):
            raise RuntimeError("boom")

    monkeypatch.setitem(sys.modules, "qrcode", BrokenQR())

    # must not raise even though QR rendering blows up
    htgettoken.displayHeadlessAuth("https://issuer.example/device/abc", "CODE-9999")

    err = capfd.readouterr().err
    assert "CODE-9999" in err


def test_get_vault_token_reuses_short_enough_token(monkeypatch):
    monkeypatch.setattr(htgettoken, "vaultserver", "https://vault.example:8200")
    monkeypatch.setattr(htgettoken, "options", SimpleNamespace(quiet=True))

    token = htgettoken.getVaultToken(
        3600,
        {"auth": {"client_token": "vault-token", "lease_duration": 60}},
    )

    assert token == "vault-token"


def test_get_vault_token_exchanges_long_token(monkeypatch):
    class FakeVault(object):
        def __init__(self):
            self.requests = []

        def request(self, path, headers=None, data=None):
            self.requests.append((path, headers, json.loads(data.decode())))
            body = json.dumps({"auth": {"client_token": "exchanged-token"}})
            return SimpleNamespace(data=body.encode())

    fake_vault = FakeVault()
    monkeypatch.setattr(htgettoken, "vault", fake_vault)
    monkeypatch.setattr(htgettoken, "vaultserver", "https://vault.example:8200")
    monkeypatch.setattr(
        htgettoken,
        "options",
        SimpleNamespace(quiet=True, debug=False, vaulttokenttl="300s"),
    )

    token = htgettoken.getVaultToken(
        300,
        {"auth": {"client_token": "original-token", "lease_duration": 3600}},
    )

    assert token == "exchanged-token"
    assert fake_vault.requests == [
        (
            "/v1/auth/token/create",
            {"X-Vault-Token": "original-token"},
            {"ttl": "300s", "renewable": "false"},
        )
    ]


class _FakeResult(object):
    def __init__(self, ok, reasons=()):
        self.ok = ok
        self.reasons = list(reasons)


def _fake_fermi_sso(monkeypatch, result=None, raises=None):
    """Install a stand-in requests_fermi_sso that records its use."""
    calls = {}

    class FakeSession(object):
        def __init__(self, **kwargs):
            calls["kwargs"] = kwargs

        def approve_cilogon_device(self, url):
            calls["url"] = url
            if raises is not None:
                raise raises
            return result

    class FakeHop(object):
        def __init__(self, pin_source=None):
            calls["pin_source"] = pin_source

        def close(self):
            calls["hop_closed"] = True

    module = SimpleNamespace(FermiSSOSession=FakeSession)
    monkeypatch.setitem(sys.modules, "requests_fermi_sso", module)
    monkeypatch.setitem(sys.modules, "fermi_sso_yubikey",
                        SimpleNamespace(YubiKeyCertHop=FakeHop))
    monkeypatch.setattr(htgettoken, "options", SimpleNamespace(quiet=False))
    return calls


CILOGON_URL = "https://cilogon.org/device/?user_code=N3X-2R4-GRR"


def test_sso_approve_passes_url_code_and_method(monkeypatch, capfd):
    calls = _fake_fermi_sso(monkeypatch, _FakeResult(True))

    assert htgettoken.ssoApproveDevice(
        CILOGON_URL, "N3X-2R4-GRR", "yubikey", cookiefile="~/jar",
        pinfile="~/pin", idp="https://idp.example/shib")

    assert calls["url"] == CILOGON_URL
    kwargs = calls["kwargs"]
    assert kwargs["auth_method"] == "yubikey"
    assert kwargs["cilogon_user_code"] == "N3X-2R4-GRR"
    assert kwargs["cilogon_idp"] == "https://idp.example/shib"
    assert not kwargs["cookie_file"].startswith("~")
    assert "userpass" not in kwargs
    assert not calls["pin_source"].startswith("~")
    assert calls["hop_closed"]
    assert "CILogon accepted" in capfd.readouterr().err


def test_sso_approve_reports_reasons_on_failure(monkeypatch, capfd):
    _fake_fermi_sso(monkeypatch, _FakeResult(
        False, ["CILogon reported: Error: User code not found."]))

    assert not htgettoken.ssoApproveDevice(CILOGON_URL, None, "yubikey")

    assert "User code not found" in capfd.readouterr().err


def test_sso_approve_turns_exceptions_into_failure(monkeypatch, capfd):
    _fake_fermi_sso(monkeypatch, raises=ValueError("bad jar"))

    assert not htgettoken.ssoApproveDevice(CILOGON_URL, None, "yubikey")

    assert "bad jar" in capfd.readouterr().err


def test_sso_approve_refuses_non_cilogon_urls(monkeypatch, capfd):
    calls = _fake_fermi_sso(monkeypatch, _FakeResult(True))

    assert not htgettoken.ssoApproveDevice(
        "https://issuer.example/device/abc", "X", "yubikey")

    assert "url" not in calls
    assert "only handles CILogon" in capfd.readouterr().err


def test_sso_approve_without_the_package(monkeypatch, capfd):
    monkeypatch.setitem(sys.modules, "requests_fermi_sso", None)
    monkeypatch.setattr(htgettoken, "options", SimpleNamespace(quiet=False))

    assert not htgettoken.ssoApproveDevice(CILOGON_URL, None, "yubikey")

    assert "requests_fermi_sso" in capfd.readouterr().err


def test_sso_approve_password_reads_environment(monkeypatch):
    calls = _fake_fermi_sso(monkeypatch, _FakeResult(True))
    monkeypatch.setenv("FERMI_USER", "svcacct")
    monkeypatch.setenv("FERMI_PASSWORD", "s3cret")

    assert htgettoken.ssoApproveDevice(CILOGON_URL, None, "password")

    assert calls["kwargs"]["userpass"] == "svcacct:s3cret"


def test_sso_approve_password_needs_environment(monkeypatch, capfd):
    calls = _fake_fermi_sso(monkeypatch, _FakeResult(True))
    monkeypatch.delenv("FERMI_PASSWORD", raising=False)

    assert not htgettoken.ssoApproveDevice(CILOGON_URL, None, "password")

    assert "kwargs" not in calls
    assert "FERMI_PASSWORD" in capfd.readouterr().err


def test_sso_approve_does_not_offer_kerberos():
    # vault takes FNAL.GOV tickets; the SSO identity provider is FERMI.WIN
    assert "kerberos" not in htgettoken.ssoapprovemethods


def test_missing_credkey_with_nooidc_explains_itself(monkeypatch, tmp_path, capfd):
    # an empty config dir has no credkey, so kerberos, ssh-agent and an
    #  existing vault token cannot be used; with oidc off say why
    monkeypatch.delenv("HTGETTOKENOPTS", raising=False)
    monkeypatch.setenv("BEARER_TOKEN_FILE", str(tmp_path / "bt"))

    def no_network(*args, **kwargs):
        raise AssertionError("no vault request expected")

    monkeypatch.setattr(htgettoken.vaulthost, "request", no_network)

    with pytest.raises(SystemExit) as exc:
        htgettoken.main(["-a", "vault.example", "-i", "mu2e", "--nooidc",
                         "-c", str(tmp_path / "config"),
                         "--vaulttokenfile", str(tmp_path / "vt")])

    assert exc.value.code == 1
    err = capfd.readouterr().err
    assert "credkey is not known" in err
    assert "credkey-mu2e-default" in err
    assert "--credkey" in err
    # oidc was turned off explicitly, not for lack of a terminal
    assert "no terminal" not in err


def test_missing_credkey_without_terminal_blames_the_terminal(
        monkeypatch, tmp_path, capfd):
    # with no terminal on stdin, stdout or stderr, oidc is turned off
    #  automatically; the credkey error must say so rather than leave the
    #  user wondering why oidc was not tried
    monkeypatch.delenv("HTGETTOKENOPTS", raising=False)
    monkeypatch.setenv("BEARER_TOKEN_FILE", str(tmp_path / "bt"))
    for stream in ("stdin", "stdout", "stderr"):
        monkeypatch.setattr(getattr(sys, stream), "isatty", lambda: False,
                            raising=False)

    def no_network(*args, **kwargs):
        raise AssertionError("no vault request expected")

    monkeypatch.setattr(htgettoken.vaulthost, "request", no_network)

    with pytest.raises(SystemExit) as exc:
        htgettoken.main(["-a", "vault.example", "-i", "mu2e",
                         "-c", str(tmp_path / "config"),
                         "--vaulttokenfile", str(tmp_path / "vt")])

    assert exc.value.code == 1
    err = capfd.readouterr().err
    assert "credkey is not known" in err
    assert "no terminal is attached" in err
    assert "--headless" in err


def test_saved_credkey_passes_the_credkey_check(monkeypatch, tmp_path, capfd):
    monkeypatch.delenv("HTGETTOKENOPTS", raising=False)
    monkeypatch.setenv("BEARER_TOKEN_FILE", str(tmp_path / "bt"))
    config = tmp_path / "config"
    config.mkdir()
    (config / "credkey-mu2e-default").write_text("someone\n")

    def stop(*args, **kwargs):
        raise RuntimeError("reached vault")

    monkeypatch.setattr(htgettoken.vaulthost, "request", stop)
    # no vault token and no kerberos/ssh: the run ends at the final failure,
    #  not at the credkey check
    with pytest.raises(SystemExit):
        htgettoken.main(["-a", "vault.example", "-i", "mu2e", "--nooidc",
                         "--nokerberos", "--nossh", "-c", str(config),
                         "--vaulttokenfile", str(tmp_path / "vt")])

    err = capfd.readouterr().err
    assert "credkey is not known" not in err
    assert "Failure getting token" in err


# -- packaging --

import configparser
import importlib
import os
import re

_REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


def test_version_matches_setup_cfg_and_spec():
    # the version is kept by hand in three places; a release must
    #  bump all of them together (see RELEASE_PROCEDURE)
    cfg = configparser.ConfigParser()
    cfg.read(os.path.join(_REPO, "setup.cfg"))
    assert cfg["metadata"]["version"] == htgettoken.version

    with open(os.path.join(_REPO, "htgettoken.spec")) as f:
        spec = re.search(r"^Version:\s*(\S+)", f.read(), re.M).group(1)
    assert spec == htgettoken.version


def test_imports_without_gssapi(monkeypatch):
    # e.g. installed with --no-deps where gssapi cannot be built; the
    #  module must still load
    monkeypatch.setitem(sys.modules, "gssapi", None)
    try:
        mod = importlib.reload(htgettoken)
        assert mod.gssapi is None
    finally:
        monkeypatch.undo()
        importlib.reload(htgettoken)


class _RaisingGssapiFinder:
    # mimics gssapi on Windows without MIT Kerberos for Windows, whose
    #  import raises OSError rather than ImportError
    def find_spec(self, name, path=None, target=None):
        if name == "gssapi":
            raise OSError("Could not find KfW installation")
        return None


def test_imports_when_gssapi_raises_oserror(monkeypatch):
    monkeypatch.delitem(sys.modules, "gssapi", raising=False)
    monkeypatch.setattr(sys, "meta_path", [_RaisingGssapiFinder()] + sys.meta_path)
    try:
        mod = importlib.reload(htgettoken)
        assert mod.gssapi is None
    finally:
        monkeypatch.undo()
        importlib.reload(htgettoken)
