"""Drive the real curses screens of the wizard through a pseudo-terminal."""

import os
import re
import select
import sys
import time

import pytest

pytest.importorskip("curses")
pty = pytest.importorskip("pty")

from htgettoken import userconfig

CHILD = """
import sys
from htgettoken import doctor, fdp
fdp.listExperiments = lambda *args: ["eic", "lqcd", "mu2e", "novaend"]
doctor.kerberosPrincipal = lambda: ("someone@FNAL.GOV", None)
doctor.checkServerHealth = lambda *args: True
sys.modules["requests_fermi_sso"] = None
doctor.main(sys.argv[1:])
"""


class Terminal:
    def __init__(self, *args, **env):
        (self.pid, self.fd) = pty.fork()
        if self.pid == 0:
            os.environ.update(dict({"TERM": "xterm"}, **env))
            os.execv(sys.executable, [sys.executable, "-c", CHILD] + list(args))
        self.output = ""
        self.started = False

    def expect(self, text):
        """Wait until text is on the screen."""
        deadline = time.time() + 20
        while True:
            # drop the escape sequences that curses puts between words
            plain = re.sub(r"\x1b(\[[0-9;?]*[A-Za-z]|\(B|[=>])", "",
                           self.output)
            if text in plain:
                self.output = ""
                return
            assert time.time() < deadline, "no %r in %r" % (text, plain)
            if select.select([self.fd], [], [], 0.3)[0]:
                try:
                    self.output += os.read(self.fd, 65536).decode(
                        "utf-8", "replace")
                    self.started = True
                except OSError:
                    raise AssertionError("no %r in %r" % (text, plain))
            elif self.started:
                # curses only sends what changed: ask for all of it
                self.send("\x0c")

    def send(self, keys):
        os.write(self.fd, keys.encode())

    def wait(self):
        try:
            while os.read(self.fd, 65536):
                pass
        except OSError:
            pass
        return os.waitpid(self.pid, 0)[1] >> 8


def test_wizard_on_a_terminal(tmp_path):
    term = Terminal("-c", str(tmp_path))
    for (title, keys) in (
            ("setup check", "\r"),
            ("experiments", "n \r"),         # jump to novaend and select it
            ("other issuers", "\r"),
            ("roles", "\x1b[B \r"),          # also select writing
            ("default role", "\x1b"),        # back
            ("roles", "\r"),
            ("default role", "\r"),
            ("vault server", "\x15bad host\r"),
            ("vault server", "\x15v.example\r"),
            ("authentication", "\r"),
            ("token files", "\r"),
            ("other options", "\r"),
            ("credkeys", "\x1bOB\x1b[B\x1bOB\r"),  # skip; both arrow forms
            ("summary", "\r")):
        term.expect("htgettoken-doctor: " + title + " ")
        term.send(keys)
    assert term.wait() == 0
    assert userconfig.load(str(tmp_path)) == {
        "defaults": {"issuer": "amsc", "vaultserver": "v.example"},
        "issuers": {"amsc": {"role": "novaendread", "roles": {
            "novaendread": {}, "novaendwrite": {}}}}}


def test_ctrl_c_restores_the_terminal_and_writes_nothing(tmp_path):
    term = Terminal("-c", str(tmp_path))
    term.expect("Enter continues")
    term.send("\x03")
    term.expect("Stopped.")
    assert term.wait() == 1
    assert list(tmp_path.iterdir()) == []


def test_dumb_terminal_is_refused(tmp_path):
    term = Terminal("-c", str(tmp_path), TERM="dumb")
    term.expect("cannot show full-screen programs")
    assert term.wait() == 2
