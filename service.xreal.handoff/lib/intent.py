# -*- coding: utf-8 -*-
"""Launch XREAL Stream (org.xrealstream) with a video URI through Kodi's
StartAndroidActivity builtin.

Kodi 20+ accepts nine parameters:
    package, intent, dataType, dataURI, flags, extras, action, category, className
`extras` is a JSON array of {"type","key","value"} objects; only string,
boolean, int and long are supported by Kodi.  Kodi also rewrites a dataURI whose
path starts with /storage/ into its own FileProvider content:// URI and grants
the target package read access, so local files need no proxy.
"""

import json
import uuid

import xbmc

from . import common

PACKAGE = "org.xrealstream"
ACTIVITY = "org.xrealstream.PlayerActivity"


def _quote(value):
    return '"%s"' % str(value).replace("\\", "\\\\").replace('"', '\\"')


def _extras(title, position_ms, buffer_seconds=None):
    # A fresh id per hand-off: XREAL Stream plays an intent only once, so Android
    # relaunching its window with the same intent (after an update) does not replay it.
    extra = [{"type": "string", "key": "handoff_id", "value": uuid.uuid4().hex}]
    if title:
        extra.append({"type": "string", "key": "title", "value": str(title)})
    if position_ms and int(position_ms) > 0:
        # Kodi 21 implements only string/boolean/int extras; "long" is dropped
        # with "Intent extras data type (long) not implemented".
        extra.append({"type": "int", "key": "position", "value": int(position_ms)})
    if buffer_seconds is not None:
        extra.append({"type": "int", "key": "buffer", "value": int(buffer_seconds)})
    return json.dumps(extra, ensure_ascii=False, separators=(",", ":"))


def build(url, title=None, position_ms=0, activity=ACTIVITY, buffer_seconds=None):
    params = [
        PACKAGE,
        "android.intent.action.VIEW",
        "video/*",
        url,
        "0",
        _extras(title, position_ms, buffer_seconds),
        "",
        "",
        activity or "",
    ]
    return "StartAndroidActivity(%s)" % ",".join(_quote(p) for p in params)


def launch(url, title=None, position_ms=0, buffer_seconds=None):
    if not common.is_android():
        common.log("StartAndroidActivity needs Android", xbmc.LOGWARNING)
        return False
    command = build(url, title, position_ms, buffer_seconds=buffer_seconds)
    common.log("executing: %s" % command)
    try:
        xbmc.executebuiltin(command)
    except Exception as exc:
        common.log("executebuiltin failed: %r" % exc, xbmc.LOGERROR)
        return False
    return True
