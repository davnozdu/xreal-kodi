#!/usr/bin/env python3
"""Pack service.xreal.handoff for Kodi.

  python3 build.py            -> dist/service.xreal.handoff-<version>.zip
                                 dist/repo/addons.xml (+ .md5) for a hosted repo
  python3 build.py --deploy   -> also push to a phone over adb (if connected)
"""

import hashlib
import os
import re
import shutil
import subprocess
import sys
import zipfile

ROOT = os.path.dirname(os.path.abspath(__file__))
ADDON_ID = "service.xreal.handoff"
ADDON_DIR = os.path.join(ROOT, ADDON_ID)
DIST = os.path.join(ROOT, "dist")
REPO = os.path.join(DIST, "repo")
SKIP = {".DS_Store", "__pycache__", ".git", ".idea"}


def version():
    with open(os.path.join(ADDON_DIR, "addon.xml"), encoding="utf-8") as handle:
        found = re.search(r'<addon[^>]*version="([^"]+)"', handle.read())
    if not found:
        raise SystemExit("no version in addon.xml")
    return found.group(1)


def files():
    for base, dirs, names in os.walk(ADDON_DIR):
        dirs[:] = [d for d in dirs if d not in SKIP]
        for name in names:
            if name in SKIP or name.endswith(".pyc"):
                continue
            full = os.path.join(base, name)
            yield full, os.path.relpath(full, ROOT)


def build():
    ver = version()
    os.makedirs(DIST, exist_ok=True)
    target = os.path.join(DIST, "%s-%s.zip" % (ADDON_ID, ver))
    if os.path.exists(target):
        os.unlink(target)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for full, rel in files():
            archive.write(full, rel)
            print("  +", rel)
    print("built %s (%.1f KB)" % (target, os.path.getsize(target) / 1024.0))
    return target, ver


def repo(zip_path, ver):
    os.makedirs(REPO, exist_ok=True)
    shutil.copy2(zip_path, os.path.join(REPO, os.path.basename(zip_path)))
    with open(os.path.join(ADDON_DIR, "addon.xml"), encoding="utf-8") as handle:
        body = handle.read()
    body = re.sub(r"<\?xml[^>]*\?>", "", body).strip()
    addons = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<addons>\n'
              + body + "\n</addons>\n")
    index = os.path.join(REPO, "addons.xml")
    with open(index, "w", encoding="utf-8") as handle:
        handle.write(addons)
    with open(index + ".md5", "w", encoding="utf-8") as handle:
        handle.write(hashlib.md5(addons.encode("utf-8")).hexdigest())
    print("repo index %s (addon %s)" % (index, ver))


def deploy():
    devices = subprocess.run(["adb", "devices"], capture_output=True, text=True).stdout
    if "\tdevice" not in devices:
        print("no adb device, skipping deploy")
        return 1
    target = "/sdcard/Android/data/org.xbmc.kodi/files/.kodi/addons/" + ADDON_ID
    subprocess.run(["adb", "shell", "am", "force-stop", "org.xbmc.kodi"], check=False)
    subprocess.run(["adb", "shell", "rm", "-rf", target], check=False)
    for full, rel in files():
        remote = "/sdcard/Android/data/org.xbmc.kodi/files/.kodi/addons/" + rel.replace(os.sep, "/")
        remote_dir = os.path.dirname(remote)
        subprocess.run(["adb", "shell", "mkdir", "-p", remote_dir], check=False)
        subprocess.run(["adb", "push", full, remote], check=True,
                       stdout=subprocess.DEVNULL)
    subprocess.run(["adb", "shell", "monkey", "-p", "org.xbmc.kodi", "-c",
                    "android.intent.category.LAUNCHER", "1"], check=False,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print("deployed to %s and restarted Kodi" % target)
    return 0


def main():
    zip_path, ver = build()
    repo(zip_path, ver)
    if "--deploy" in sys.argv:
        return deploy()
    return 0


if __name__ == "__main__":
    sys.exit(main())
