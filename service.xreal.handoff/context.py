# -*- coding: utf-8 -*-
"""Context menu entry: "Играть в очках XREAL".

Kodi hands the selected item to context scripts as sys.listitem, so the file can
be sent even when Kodi is not playing anything.
"""

import sys

import xbmc

from lib import common
from lib import handoff
from lib import link


def item_path():
    item = getattr(sys, "listitem", None)
    if item is None:
        return None, None
    try:
        path = item.getPath()
    except Exception:
        path = None
    try:
        label = item.getLabel()
    except Exception:
        label = None
    return path, label


def main():
    path, label = item_path()
    reply = link.request("handoff", path or "")
    if reply is not None and reply.get("ok"):
        return
    common.log("service offline, running handoff locally", xbmc.LOGWARNING)
    try:
        handoff.run(path=path, title=label, source="context", allow_proxy=False)
    except handoff.HandoffError as exc:
        common.toast(exc.text())
    except Exception as exc:
        common.log("context handoff crashed: %r" % exc, xbmc.LOGERROR)
        common.toast(common.lang(32038))


if __name__ == "__main__":
    main()
