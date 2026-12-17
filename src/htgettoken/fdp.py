"""Find the experiments on the Fermi Data Platform and their vault roles.

Every directory directly below /amsc belongs to an experiment, which has the
roles <experiment>read and <experiment>write at the amsc issuer.  The
directory can be listed over WebDAV without a token.
"""

import os
import urllib.parse
import xml.etree.ElementTree as ElementTree

import urllib3

import htgettoken
from htgettoken import userconfig

ISSUER = "amsc"
DEFAULT_URL = "https://amsc.fnal.gov:2880/amsc"
NOT_EXPERIMENTS = ("public",)

_PROPFIND = (b'<?xml version="1.0" encoding="utf-8"?>'
             b'<propfind xmlns="DAV:"><prop><resourcetype/></prop></propfind>')


class DiscoveryError(Exception):
    pass


def makePool(cafile=None, capath=None):
    """Return a connection pool with htgettoken's default certificates."""
    cafile = cafile or htgettoken.defaults["cafile"] or None
    if capath is None:
        capath = os.getenv("X509_CERT_DIR") or htgettoken.defaults["capath"]
    if not capath or not os.path.isdir(capath):
        capath = None
    return urllib3.PoolManager(ca_certs=cafile, ca_cert_dir=capath,
                               timeout=urllib3.util.Timeout(connect=5, read=20))


def rolesFor(experiment):
    return [experiment + "read", experiment + "write"]


def parseListing(data, basepath):
    """Return the names of the directories directly below basepath in a
    WebDAV multistatus response."""
    try:
        root = ElementTree.fromstring(data)
    except ElementTree.ParseError as e:
        raise DiscoveryError("invalid WebDAV response: %s" % e)
    base = basepath.rstrip("/") + "/"
    names = set()
    for response in root.iter("{DAV:}response"):
        if response.find(".//{DAV:}resourcetype/{DAV:}collection") is None:
            continue
        href = response.findtext("{DAV:}href") or ""
        path = urllib.parse.unquote(urllib.parse.urlsplit(href.strip()).path)
        if not path.startswith(base):
            continue
        name = path[len(base):].rstrip("/")
        # also rejects deeper paths, because names cannot contain a slash
        if userconfig.NAME_RE.match(name) and name not in NOT_EXPERIMENTS:
            names.add(name)
    return sorted(names, key=str.lower)


def listExperiments(url=DEFAULT_URL, cafile=None, capath=None):
    """List the experiments with one anonymous WebDAV request."""
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme != "https" or not parsed.hostname:
        raise DiscoveryError("%r is not an https URL" % url)
    pool = makePool(cafile, capath)
    try:
        resp = pool.request("PROPFIND", url.rstrip("/") + "/", body=_PROPFIND,
                            headers={"Depth": "1",
                                     "Content-Type": "application/xml"},
                            retries=1, redirect=False)
    except Exception as e:
        raise DiscoveryError("%s: %s" % (url, getattr(e, "reason", None) or e))
    finally:
        pool.clear()
    if resp.status != 207:
        raise DiscoveryError("%s answered with status %d" % (url, resp.status))
    names = parseListing(resp.data, urllib.parse.unquote(parsed.path))
    if not names:
        raise DiscoveryError("no experiments found at " + url)
    return names
