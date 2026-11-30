#!/usr/bin/env python3
"""Pack service.xreal.handoff and the Kodi repository that serves it.

  python3 build.py            -> dist/service.xreal.handoff-<version>.zip
                                 dist/repository.xreal.handoff-<version>.zip
                                 docs/ (addons.xml, addons.xml.md5, zips/) for GitHub Pages
  python3 build.py --deploy   -> also push the service add-on to a phone over adb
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
REPO_ID = "repository.xreal.handoff"
DIST = os.path.join(ROOT, "dist")
DOCS = os.path.join(ROOT, "docs")
ZIPS = os.path.join(DOCS, "zips")
SKIP = {".DS_Store", "__pycache__", ".git", ".idea"}
PAGES_URL = "https://davnozdu.github.io/xreal-kodi"


def version(addon_id=ADDON_ID):
    path = os.path.join(ROOT, addon_id, "addon.xml")
    with open(path, encoding="utf-8") as handle:
        found = re.search(r'<addon[^>]*version="([^"]+)"', handle.read())
    if not found:
        raise SystemExit("no version in %s" % path)
    return found.group(1)


def files(addon_id=ADDON_ID):
    base_dir = os.path.join(ROOT, addon_id)
    for base, dirs, names in os.walk(base_dir):
        dirs[:] = [d for d in dirs if d not in SKIP]
        for name in names:
            if name in SKIP or name.endswith(".pyc"):
                continue
            full = os.path.join(base, name)
            yield full, os.path.relpath(full, ROOT)


def pack(addon_id, target_dir):
    ver = version(addon_id)
    os.makedirs(target_dir, exist_ok=True)
    target = os.path.join(target_dir, "%s-%s.zip" % (addon_id, ver))
    if os.path.exists(target):
        os.unlink(target)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for full, rel in files(addon_id):
            archive.write(full, rel)
    print("built %s (%.1f KB)" % (target, os.path.getsize(target) / 1024.0))
    return target, ver


def addons_xml(target_dir, addon_ids):
    """addons.xml plus .md5, the pair a Kodi repository reads."""
    chunks = []
    for addon_id in addon_ids:
        with open(os.path.join(ROOT, addon_id, "addon.xml"), encoding="utf-8") as handle:
            body = handle.read()
        chunks.append(re.sub(r"<\?xml[^>]*\?>", "", body).strip())
    text = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<addons>\n'
            + "\n".join(chunks) + "\n</addons>\n")
    index = os.path.join(target_dir, "addons.xml")
    with open(index, "w", encoding="utf-8") as handle:
        handle.write(text)
    with open(index + ".md5", "w", encoding="utf-8") as handle:
        handle.write(hashlib.md5(text.encode("utf-8")).hexdigest())
    print("index %s (%s)" % (index, ", ".join(
        "%s %s" % (i, version(i)) for i in addon_ids)))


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
        subprocess.run(["adb", "shell", "mkdir", "-p", os.path.dirname(remote)], check=False)
        subprocess.run(["adb", "push", full, remote], check=True,
                       stdout=subprocess.DEVNULL)
    subprocess.run(["adb", "shell", "monkey", "-p", "org.xbmc.kodi", "-c",
                    "android.intent.category.LAUNCHER", "1"], check=False,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print("deployed to %s and restarted Kodi" % target)
    return 0


def main():
    os.makedirs(DIST, exist_ok=True)
    if os.path.isdir(ZIPS):
        shutil.rmtree(ZIPS)
    os.makedirs(ZIPS)
    # Kodi resolves zips as <datadir>/<addonid>/<addonid>-<version>.zip when the
    # repository declares datadir zip="true".
    service_zip, _ = pack(ADDON_ID, os.path.join(ZIPS, ADDON_ID))
    shutil.copy2(service_zip, os.path.join(DIST, os.path.basename(service_zip)))
    repo_zip, _ = pack(REPO_ID, os.path.join(ZIPS, REPO_ID))
    shutil.copy2(repo_zip, os.path.join(DIST, os.path.basename(repo_zip)))
    addons_xml(DOCS, [ADDON_ID, REPO_ID])
    for addon_id, path in ((ADDON_ID, service_zip), (REPO_ID, repo_zip)):
        shutil.copy2(path, os.path.join(ZIPS, os.path.basename(path)))
    print("GitHub Pages source: %s - install %s once, Kodi updates the rest"
          % (PAGES_URL, os.path.basename(repo_zip)))
    if "--deploy" in sys.argv:
        return deploy()
    return 0


if __name__ == "__main__":
    sys.exit(main())
