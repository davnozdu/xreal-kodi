# -*- coding: utf-8 -*-
"""Background service: owns the proxy, watches playback and executes hand-offs."""

import os
import sys
import threading
import time

import xbmc

from lib import common
from lib import glasses
from lib import handoff
from lib import link
from lib import proxy


class PlayerMonitor(xbmc.Monitor):
    def __init__(self, service):
        xbmc.Monitor.__init__(self)
        self.service = service

    def onAVStart(self):
        self.service.auto_start()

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
        thread = threading.Thread(target=self._work, args=(path, source), name="xreal-handoff")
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
    def auto_start(self):
        if not common.sb("auto", False):
            return
        thread = threading.Thread(target=self._auto, name="xreal-auto")
        thread.daemon = True
        thread.start()

    def _auto(self):
        player = xbmc.Player()
        path = ""
        duration = 0.0
        deadline = time.time() + 8.0
        while time.time() < deadline:
            if self.monitor is not None and self.monitor.abortRequested():
                return
            try:
                if not player.isPlayingVideo():
                    return
                path = player.getPlayingFile() or ""
                duration = player.getTotalTime() or 0.0
            except Exception:
                path = ""
                duration = 0.0
            if path and duration > 0:
                break
            xbmc.sleep(300)

        if not path:
            common.log("auto: no playing file, skip", xbmc.LOGDEBUG)
            return
        minimum = common.si("min_seconds", 60)
        if duration and minimum and duration < minimum:
            common.log("auto: %.0fs is below the %ds threshold" % (duration, minimum))
            return
        if common.sb("auto_glasses_only", True) and not glasses.connected():
            common.log("auto: glasses not connected")
            return
        try:
            position = int(player.getTime() * 1000)
        except Exception:
            position = 0
        common.log("auto: handing off %s" % path)
        self._work(path=path, source="auto", position=position)

    # -- lifecycle --------------------------------------------------------
    def start(self):
        proxy.ensure()
        self.control = link.serve(self.dispatch)
        self.monitor = PlayerMonitor(self)
        common.log("service ready (kodi %s, python %s)" % (
            xbmc.getInfoLabel("System.BuildVersion"), sys.version.split()[0]))
        while not self.monitor.abortRequested():
            self.monitor.waitForAbort(1.0)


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
