# -*- coding: utf-8 -*-
"""Detect whether the XREAL One Pro is on the other end of the USB link.

The glasses always sit at a fixed link-local address (169.254.1.1 on usb1,
169.254.2.1 on usb0) and their launcher listens on TCP 8764.  A single short
connect answers "are the glasses plugged in" without waking anything up.
"""

import socket
import time

import xbmc

from . import common

HOSTS = ("169.254.1.1", "169.254.2.1")
PORT = 8764
ARP = "/proc/net/arp"
TIMEOUT = 0.35
CACHE_SECONDS = 5.0

_cache = {"at": 0.0, "value": None}


def probe(host, port=PORT, timeout=TIMEOUT):
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(timeout)
    try:
        sock.connect((host, port))
        return True
    except OSError:
        return False
    finally:
        try:
            sock.close()
        except OSError:
            pass


def route_present(host):
    """True when the phone has a USB route into the glasses subnet.

    A UDP connect needs no listener, so this answers "is the cable in" even while
    the glasses launcher has no listening socket yet (XREAL Stream opens it).
    /proc/net/arp is not readable from the Kodi process on recent Android."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.settimeout(0.5)
        sock.connect((host, PORT))
        local = sock.getsockname()[0]
        return local.startswith("169.254.1.") or local.startswith("169.254.2.")
    except OSError:
        return False
    finally:
        try:
            sock.close()
        except OSError:
            pass


def arp_reachable(host):
    """The glasses answer ARP as soon as the cable is in, even when their
    launcher has no listening socket yet (XREAL Stream opens the USB session)."""
    try:
        with open(ARP) as handle:
            for line in handle.readlines()[1:]:
                fields = line.split()
                if len(fields) >= 4 and fields[0] == host and fields[3] != "0x0":
                    return True
    except OSError:
        return False
    return False


def connected(force=False):
    now = time.time()
    if not force and _cache["value"] is not None and now - _cache["at"] < CACHE_SECONDS:
        return _cache["value"]
    value = False
    for host in HOSTS:
        if probe(host) or route_present(host) or arp_reachable(host):
            value = True
            break
    _cache["at"] = now
    _cache["value"] = value
    common.log("glasses %s" % ("connected" if value else "not found"), xbmc.LOGDEBUG)
    return value


def forget():
    _cache["at"] = 0.0
    _cache["value"] = None
