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


def connected(force=False):
    now = time.time()
    if not force and _cache["value"] is not None and now - _cache["at"] < CACHE_SECONDS:
        return _cache["value"]
    value = False
    for host in HOSTS:
        if probe(host):
            value = True
            break
    _cache["at"] = now
    _cache["value"] = value
    common.log("glasses %s" % ("connected" if value else "not found"), xbmc.LOGDEBUG)
    return value


def forget():
    _cache["at"] = 0.0
    _cache["value"] = None
