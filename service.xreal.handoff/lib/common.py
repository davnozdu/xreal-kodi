# -*- coding: utf-8 -*-
"""Shared helpers: settings, strings, logging, toasts."""

import os

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

ADDON_ID = "service.xreal.handoff"
PREFIX = "[xreal-handoff] "

_addon = None


def addon():
    global _addon
    if _addon is None:
        _addon = xbmcaddon.Addon(ADDON_ID)
    return _addon


def log(message, level=xbmc.LOGINFO):
    try:
        xbmc.log(PREFIX + str(message), level)
    except Exception:
        pass


def lang(string_id):
    try:
        return addon().getLocalizedString(string_id)
    except Exception:
        return str(string_id)


def s(name, default=""):
    try:
        value = addon().getSetting(name)
    except Exception:
        value = ""
    if value is None or value == "" or value == "null":
        return default
    return value


def sb(name, default=False):
    value = s(name, "true" if default else "false").strip().lower()
    return value in ("true", "1", "yes", "on")


def si(name, default=0):
    try:
        return int(float(s(name, str(default))))
    except (TypeError, ValueError):
        return default


def profile_dir():
    path = xbmcvfs.translatePath("special://profile/addon_data/%s/" % ADDON_ID)
    try:
        if not xbmcvfs.exists(path):
            xbmcvfs.mkdirs(path)
    except Exception:
        pass
    return path


def profile_file(name):
    return os.path.join(profile_dir(), name)


def toast(message, heading=None):
    try:
        xbmcgui.Dialog().notification(heading or "XREAL", message,
                                      os.path.join(addon().getAddonInfo("path"), "icon.png"), 3000)
    except Exception as exc:
        log("toast failed: %r" % exc, xbmc.LOGWARNING)


def is_android():
    try:
        return xbmc.getCondVisibility("System.Platform.Android")
    except Exception:
        return False
