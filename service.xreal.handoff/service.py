# -*- coding: utf-8 -*-
"""Background service: owns the proxy, watches playback and executes hand-offs.

Kodi's Monitor notification callbacks (onAVStarted/onPlayBackStarted) are not
delivered reliably on every build (missing entirely on 22.0-RC2 here), so the
service polls the player instead: it is one call per second and cannot be missed.
"""

import sys
import threading
import time

import xbmc

from lib import common
from lib import glasses
from lib import handoff
from lib import link
from lib import proxy

SETTLE_SECONDS = 3.0


class PlayerMonitor(xbmc.Monitor):
    def __init__(self):
        xbmc.Monitor.__init__(self)

    def onSettingsChanged(self):
        common.log("settings changed")


class Service(object):
    def __init__(self):
        self.monitor = None
        self.control = None

    # -- control channel -------------------------------------------------
    def dispatch(self, command, arg):
        if command == "handoff":
            return self._spawn(arg or None, "button")
        if command == "status":
            player = xbmc.Player()
            return {"ok": True,
                    "playing": self._safe(player),
                    "glasses": glasses.connected(force=True)}
        if command == "glasses":
            return {"ok": True, "glasses": glasses.connected(force=True)}
        return {"ok": False, "error": "unknown command"}

    @staticmethod
    def _safe(player):
        try:
            return player.isPlayingVideo()
        except Exception:
            return False

    def _spawn(self, path, source):
        thread = threading.Thread(target=self._work, args=(path, source),
                                  name="xreal-handoff")
        thread.daemon = True
        thread.start()
        return {"ok": True, "accepted": True}

    def _work(self, path=None, source="button", position=None):
        try:
            url = handoff.run(path=path, position=position, source=source)
            common.log("handoff finished: %s" % url)
        except handoff.HandoffError as exc:
            common.log("handoff refused: %s" % exc, xbmc.LOGWARNING)
            common.toast(exc.text())
        except Exception as exc:
            common.log("handoff crashed: %r" % exc, xbmc.LOGERROR)
            common.toast(common.lang(32038))

    # -- automatic mode ---------------------------------------------------
    def watch(self):
        """Follow the player and hand each new video over once."""
        player = xbmc.Player()
        current = None
        handed = None
        started = 0.0
        while not self.monitor.abortRequested():
            if self.monitor.waitForAbort(1.0):
                return
            if not self._safe(player):
                if current is not None:
                    common.log("watch: playback stopped", xbmc.LOGDEBUG)
                current = None
                handed = None
                continue
            try:
                path = player.getPlayingFile() or ""
            except Exception:
                continue
            if not path:
                continue
            if current != path:
                current = path
                started = time.time()
                common.log("watch: playback started: %s" % path, xbmc.LOGDEBUG)
                continue
            if handed == path or time.time() - started < SETTLE_SECONDS:
                continue
            if not common.sb("auto", False):
                continue
            duration = 0.0
            try:
                duration = player.getTotalTime() or 0.0
            except Exception:
                pass
            minimum = common.si("min_seconds", 0)
            if duration and minimum and duration < minimum:
                common.log("auto: %.0fs is below the %ds threshold" % (duration, minimum))
                handed = path
                continue
            if common.sb("auto_glasses_only", True) and not glasses.connected():
                common.log("auto: glasses not connected, keeping it in kodi")
                handed = path
                continue
            position = 0
            try:
                position = int(player.getTime() * 1000)
            except Exception:
                position = 0
            if handoff.is_live():
                position = 0
            handed = path
            common.log("auto: handing off %s" % path)
            thread = threading.Thread(target=self._work,
                                      args=(path, "auto", position),
                                      name="xreal-handoff")
            thread.daemon = True
            thread.start()

    # -- lifecycle --------------------------------------------------------
    def start(self):
        proxy.ensure()
        self.control = link.serve(self.dispatch)
        self.monitor = PlayerMonitor()
        common.log("service ready (kodi %s, python %s)" % (
            xbmc.getInfoLabel("System.BuildVersion"), sys.version.split()[0]))
        self.watch()


def main():
    common.log("service starting")
    service = Service()
    try:
        service.start()
    finally:
        link.clear_endpoint()
        common.log("service stopped")


if __name__ == "__main__":
    main()
