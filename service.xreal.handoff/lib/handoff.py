# -*- coding: utf-8 -*-
"""The hand-off itself: resolve what Kodi is playing into something XREAL
Stream can open, stop local playback, launch the glasses player."""

import os
import re
import threading
import time

import xbmc
import xbmcvfs

from urllib.request import Request, urlopen

from . import common
from . import glasses
from . import intent
from . import proxy

LOCK = threading.Lock()

SHARED_ROOTS = ("/storage/", "/sdcard/", "/mnt/media_rw/")


def kodi_major():
    """Kodi 22 rewrites file:///storage/... into its FileProvider content:// URI
    (and grants read), Kodi 21 and older expose it as-is and Android then throws
    FileUriExposedException."""
    try:
        found = re.match(r"(\d+)", xbmc.getInfoLabel("System.BuildVersion") or "")
        return int(found.group(1)) if found else 0
    except Exception:
        return 0


class HandoffError(Exception):
    def __init__(self, message, string_id=None):
        Exception.__init__(self, message)
        self.string_id = string_id

    def text(self):
        if self.string_id:
            return common.lang(self.string_id)
        return str(self)


def normalize(path):
    """Return a path Kodi's FileProvider can share, or None."""
    if path.startswith("file://"):
        stripped = path[7:]
        # file:///storage/... keeps one leading slash
        path = stripped[1:] if stripped.startswith("//") else stripped
    low = path.lower()
    if low.startswith("/sdcard/"):
        return "/storage/emulated/0/" + path[len("/sdcard/"):]
    if low.startswith("/storage/"):
        return path
    return None


def media_url(path, allow_proxy=True):
    """Turn a Kodi path into something XREAL Stream can open."""
    low = path.lower()
    if low.startswith("http://") or low.startswith("https://"):
        return path
    if low.startswith("special://"):
        translated = xbmcvfs.translatePath(path)
        if translated and translated != path:
            return media_url(translated, allow_proxy)
        raise HandoffError("cannot translate %s" % path)
    if low.startswith("plugin://"):
        raise HandoffError("plugin path", 32031)
    if low.startswith("pvr://"):
        raise HandoffError("pvr path", 32031)

    shared = normalize(path)
    if shared:
        if kodi_major() >= 22 and not common.sb("proxy_always", False):
            return "file://" + shared
        # Kodi 21 and older: shared storage goes through the local proxy, see kodi_major().
        path = shared

    if low.startswith(("smb://", "nfs://", "upnp://", "dav://", "davs://", "ftp://",
                       "sftp://", "zip://", "rar://", "iso9660://")):
        url = proxy.publish(path) if allow_proxy else None
        if not url:
            raise HandoffError("proxy unavailable", 32035)
        common.log("proxying %s as %s" % (path, url))
        return url

    if os.path.isabs(path) or low.startswith("file://"):
        url = proxy.publish(path) if allow_proxy else None
        if not url:
            raise HandoffError("proxy unavailable", 32035)
        return url

    raise HandoffError("unsupported source: %s" % path, 32030)


def playing_title(player, path):
    for label in ("VideoPlayer.Title", "Player.Title"):
        try:
            value = xbmc.getInfoLabel(label)
        except Exception:
            value = ""
        if value and value.strip():
            return value.strip()
    return os.path.basename(path.rstrip("/")) or common.lang(32036)


def _hls_alive(url):
    try:
        request = urlopen(Request(url, headers={"User-Agent": "Kodi/XREAL-Handoff"}),
                          timeout=4)
        head = request.read(64)
        request.close()
        return head.startswith(b"#EXTM3U")
    except Exception:
        return False


def hls_equivalent(path):
    """DASH manifests never reach the glasses (no frames), but the same packager
    usually publishes the identical asset as HLS next to it:
    ``.../x.ism/.mpd`` -> ``.../x.ism/manifest.m3u8``, ``x.mpd`` -> ``x.m3u8``."""
    low = str(path).lower().split("?")[0]
    if not low.endswith(".mpd"):
        return None
    if low.endswith("/.mpd"):
        candidate = path[: -len("/.mpd")] + "/manifest.m3u8"
    else:
        candidate = path[: -len(".mpd")] + ".m3u8"
    return candidate if _hls_alive(candidate) else None


def is_live(path=None):
    """True for IPTV/live streams, where the play time is not a file offset.

    Kodi reports a rolling window as TotalTime for live HLS, so the duration alone is
    not enough: the URL is the only other hint a plain plugin stream gives us."""
    try:
        if xbmc.getInfoLabel("VideoPlayer.IsLiveTV") == "true":
            return True
        total = (xbmc.getInfoLabel("VideoPlayer.TotalTime") or "").strip()
        if total in ("", "00:00:00", "0"):
            return True
        if path:
            low = str(path).lower().split("?")[0]
            if "live" in low or low.endswith((".m3u8", ".mpd", ".ts")):
                return True
    except Exception:
        pass
    return False


def resume_in_kodi(path, position_ms=0):
    """Put playback back into Kodi after a failed hand-off, same position."""
    try:
        command = 'PlayMedia("%s")' % str(path).replace('"', "")
        common.log("resuming in kodi: %s" % command, xbmc.LOGWARNING)
        xbmc.executebuiltin(command)
        player = xbmc.Player()
        deadline = time.time() + 12.0
        while time.time() < deadline:
            xbmc.sleep(250)
            try:
                if player.isPlayingVideo():
                    if position_ms and position_ms > 2000:
                        xbmc.sleep(300)
                        player.seekTime(position_ms / 1000.0)
                    return True
            except Exception:
                pass
    except Exception as exc:
        common.log("resume in kodi failed: %r" % exc, xbmc.LOGERROR)
    return False


def run(path=None, position=None, title=None, source="manual", force=False,
        allow_proxy=True):
    """Hand the current or given item over to XREAL Stream."""
    if not LOCK.acquire(False):
        common.log("handoff already running", xbmc.LOGWARNING)
        return None
    try:
        player = xbmc.Player()
        playing = False
        try:
            playing = player.isPlayingVideo()
        except Exception:
            playing = False

        if not path and playing:
            try:
                path = player.getPlayingFile()
            except Exception as exc:
                common.log("getPlayingFile failed: %r" % exc, xbmc.LOGWARNING)
                path = None
        if not path:
            raise HandoffError("nothing to play", 32032)

        if position is None and playing:
            try:
                position = int(player.getTime() * 1000)
            except Exception:
                position = 0
        if title is None:
            title = playing_title(player, path)

        if not force and not common.sb("xreal_output", True):
            raise HandoffError("xreal output is switched off", 32041)

        # No glasses gate: Kodi only tells the player what to play, the player decides
        # whether to stream to the glasses or play locally. The probe is for logs only.
        common.log("glasses %s (not a blocker)" % ("up" if glasses.connected() else "quiet"),
                   xbmc.LOGDEBUG)

        url = media_url(path, allow_proxy)
        if url.lower().startswith("http"):
            alt = hls_equivalent(url)
            if alt:
                common.log("dash manifest has no frames on the glasses, using hls: %s" % alt)
                url = alt
        common.log("%s handoff: %s -> %s (%.1fs)" % (
            source, path, url, (position or 0) / 1000.0))

        if playing:
            try:
                player.stop()
            except Exception as exc:
                common.log("player.stop failed: %r" % exc, xbmc.LOGWARNING)
            deadline = time.time() + 3.0
            while time.time() < deadline:
                try:
                    if not player.isPlaying():
                        break
                except Exception:
                    break
                xbmc.sleep(100)
            xbmc.sleep(300)

        resume_at = position if common.sb("resume", True) else 0
        if is_live(path):
            # A live playlist has no stable offset: seeking into it desyncs audio.
            resume_at = 0
        try:
            buffer_seconds = int(common.ss("buffer", "-1") or "-1")
        except ValueError:
            buffer_seconds = -1
        if not intent.launch(url, title, resume_at, buffer_seconds=buffer_seconds):
            if playing:
                resume_in_kodi(path, position)
            raise HandoffError("launch failed", 32034)
        if common.sb("notify", True):
            common.toast(common.lang(32037))
        return url
    finally:
        LOCK.release()
