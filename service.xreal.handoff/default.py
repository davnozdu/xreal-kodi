# -*- coding: utf-8 -*-
"""Program entry point and keymap target.

    RunScript(service.xreal.handoff)              -> hand over what is playing
    RunScript(service.xreal.handoff,glasses)      -> report whether glasses are up
    RunScript(service.xreal.handoff,<kodi path>)  -> hand over that exact path
"""

import sys

import xbmc
import xbmcaddon

from lib import common
from lib import handoff
from lib import link

COMMANDS = ("handoff", "status", "glasses")


def main():
    args = [a for a in sys.argv[1:] if a]
    command = "handoff"
    arg = ""
    if args:
        if args[0] in COMMANDS:
            command = args[0]
            arg = args[1] if len(args) > 1 else ""
        else:
            arg = args[0]

    if args and args[0] in ("on", "off", "toggle"):
        addon = xbmcaddon.Addon()
        new = {"on": "true", "off": "false"}.get(args[0])
        if new is None:
            new = "false" if addon.getSettingBool("xreal_output") else "true"
        addon.setSetting("xreal_output", new)
        common.toast("XREAL: %s" % ("glasses on" if new == "true" else "phone only"))
        return

    if args and args[0] == "diag3":
        import socket
        for local in ("169.254.1.10", "169.254.2.10", "169.254.1.11", "169.254.2.11"):
            for kind in (socket.SOCK_DGRAM, socket.SOCK_STREAM):
                sock = socket.socket(socket.AF_INET, kind)
                try:
                    sock.bind((local, 0))
                    common.log("diag3 bind %s sock%d OK" % (local, kind))
                except Exception as exc:
                    common.log("diag3 bind %s sock%d failed: %r" % (local, kind, exc))
                finally:
                    sock.close()
        for host in ("169.254.1.1", "169.254.2.1"):
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            try:
                sock.settimeout(0.4)
                sock.connect((host, 8764))
                common.log("diag3 udp %s local=%s" % (host, sock.getsockname()[0]))
            except Exception as exc:
                common.log("diag3 udp %s failed: %r" % (host, exc))
            finally:
                sock.close()
        return

    if args and args[0] == "diag2":
        import glob
        import os
        for pattern in ("/sys/bus/usb/devices/*/idVendor", "/sys/class/net/*/address",
                        "/sys/class/udc/*", "/sys/class/switch/*/state",
                        "/dev/bus/usb/*/*"):
            items = sorted(glob.glob(pattern))
            common.log("diag2 %s -> %d item(s): %s" % (pattern, len(items), items[:6]))
        for probe in ("/sys/bus/usb/devices", "/proc/net/arp", "/proc/net/dev",
                      "/sys/class/net", "/proc/asound/cards"):
            try:
                with open(probe, "rb") as handle:
                    head = handle.read(200)
                common.log("diag2 read %s ok: %r" % (probe, head[:120]))
            except Exception as exc:
                common.log("diag2 read %s failed: %r" % (probe, exc))
        return

    if args and args[0] == "diag":
        from lib import glasses
        import subprocess
        for host in glasses.HOSTS:
            common.log("diag %s tcp=%s udproute=%s arp=%s" % (
                host, glasses.probe(host), glasses.route_present(host),
                glasses.arp_reachable(host)))
        for cmd in (["/system/bin/ip", "-o", "-4", "addr"],):
            try:
                out = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
                common.log("diag ip: %s%s" % (out.stdout.strip()[:600], out.stderr.strip()[:200]))
            except Exception as exc:
                common.log("diag ip failed: %r" % exc, xbmc.LOGERROR)
        try:
            with open("/sys/class/net/eth1/carrier") as handle:
                common.log("diag eth1 carrier=%s" % handle.read().strip())
        except Exception as exc:
            common.log("diag carrier failed: %r" % exc, xbmc.LOGERROR)
        return

    if args and args[0].startswith("set:"):
        addon = xbmcaddon.Addon()
        for pair in args[0][4:].split(","):
            key, _, value = pair.partition("=")
            if key.strip():
                addon.setSetting(key.strip(), value.strip())
        common.toast("XREAL Handoff: settings saved")
        return

    reply = link.request(command, arg)
    if reply is not None:
        common.log("service handled %s: %s" % (command, reply), xbmc.LOGDEBUG)
        if not reply.get("ok"):
            common.toast(common.lang(32038))
        return

    common.log("service offline, running %s locally" % command, xbmc.LOGWARNING)
    if command == "glasses":
        from lib import glasses
        common.toast("XREAL: " + ("connected" if glasses.connected(force=True)
                                  else common.lang(32033)))
        return
    try:
        handoff.run(path=arg or None, source="script", allow_proxy=False)
    except handoff.HandoffError as exc:
        common.toast(exc.text())
    except Exception as exc:
        common.log("local handoff crashed: %r" % exc, xbmc.LOGERROR)
        common.toast(common.lang(32038))


if __name__ == "__main__":
    main()
