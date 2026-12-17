from types import SimpleNamespace

import pytest

from htgettoken import doctor, fdp


def entry(href, directory=True):
    kind = "<d:collection/>" if directory else ""
    return ("<d:response><d:href>%s</d:href><d:propstat><d:prop>"
            "<d:resourcetype>%s</d:resourcetype></d:prop></d:propstat>"
            "</d:response>" % (href, kind))


def listing(*entries):
    return ('<?xml version="1.0"?><d:multistatus xmlns:d="DAV:">' +
            "".join(entries) + "</d:multistatus>").encode()


LISTING = listing(
    entry("/amsc/"), entry("/amsc/nova/"), entry("/amsc/amsc.txt", False),
    entry("/amsc/public/"), entry("https://host:2880/amsc/edge%2Dai/"),
    entry("/amsc/a/b/"), entry("/amsc/..%2Fevil/"), entry("/other/x/"),
    entry("/amsc/-x/"), entry("/amsc/EIC"))


def fake_pool(monkeypatch, status, data=b""):
    requests = []

    def request(method, url, **kwargs):
        requests.append((method, url, kwargs))
        return SimpleNamespace(status=status, data=data)
    monkeypatch.setattr(fdp, "makePool", lambda *args: SimpleNamespace(
        request=request, clear=lambda: None))
    return requests


def test_only_safe_direct_subdirectories_are_experiments():
    assert fdp.parseListing(LISTING, "/amsc") == ["edge-ai", "EIC", "nova"]


def test_list_experiments_is_one_anonymous_propfind(monkeypatch):
    requests = fake_pool(monkeypatch, 207, LISTING)
    assert "nova" in fdp.listExperiments()
    [(method, url, kwargs)] = requests
    assert (method, url) == ("PROPFIND", "https://amsc.fnal.gov:2880/amsc/")
    assert kwargs["headers"]["Depth"] == "1"
    assert "Authorization" not in kwargs["headers"]


@pytest.mark.parametrize("status,data", [
    (401, b""), (302, b""), (207, b"not xml"), (207, listing())])
def test_bad_answers(monkeypatch, status, data):
    fake_pool(monkeypatch, status, data)
    with pytest.raises(fdp.DiscoveryError):
        fdp.listExperiments()


def test_plain_http_is_refused():
    with pytest.raises(fdp.DiscoveryError):
        fdp.listExperiments("http://amsc.fnal.gov/amsc")


def test_doctor_list(monkeypatch, tmp_path, capfd):
    fake_pool(monkeypatch, 207, LISTING)
    with pytest.raises(SystemExit) as exc:
        doctor.main(["--list", "-c", str(tmp_path)])
    assert exc.value.code == 0
    lines = capfd.readouterr().out.splitlines()
    assert lines[:2] == ["Experiment  Roles",
                         "----------  " + "-" * len("edge-airead edge-aiwrite")]
    assert "nova        novaread novawrite" in lines
