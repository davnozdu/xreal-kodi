# -*- coding: utf-8 -*-
"""Local HTTP server that republishes a Kodi VFS source (smb://, nfs://,
upnp://, app-private files) as http://127.0.0.1:<port>/media/<token>/<name>.

XREAL Stream only understands http(s)/content/file URIs, so network shares and
files outside shared storage have to be proxied.  Bytes are streamed straight
from xbmcvfs, with byte-range support for seeking and probing.
"""

import os
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler
from http.server import ThreadingHTTPServer
from urllib.parse import quote
from urllib.parse import unquote
from urllib.parse import urlsplit

import xbmc
import xbmcvfs

from . import common

CHUNK = 128 * 1024
MAX_AGE = 8 * 3600

TYPES = {
    ".mp4": "video/mp4",
    ".m4v": "video/mp4",
    ".mkv": "video/x-matroska",
    ".webm": "video/webm",
    ".avi": "video/x-msvideo",
    ".mov": "video/quicktime",
    ".ts": "video/mp2t",
    ".m2ts": "video/mp2t",
    ".mpg": "video/mpeg",
    ".mpeg": "video/mpeg",
    ".flv": "video/x-flv",
    ".wmv": "video/x-ms-wmv",
    ".m3u8": "application/vnd.apple.mpegurl",
    ".mp3": "audio/mpeg",
    ".aac": "audio/aac",
    ".srt": "application/x-subrip",
}


class _Entry(object):
    def __init__(self, path, name):
        self.path = path
        self.name = name
        self.size = -1
        self.added = time.time()

    def length(self):
        if self.size < 0:
            handle = xbmcvfs.File(self.path, "rb")
            try:
                self.size = handle.size()
            finally:
                handle.close()
        return self.size


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address, handler):
        ThreadingHTTPServer.__init__(self, address, handler)
        self.entries = {}
        self.lock = threading.Lock()

    def register(self, path, name):
        token = uuid.uuid4().hex[:16]
        with self.lock:
            self.entries[token] = _Entry(path, name)
        return token

    def lookup(self, token):
        with self.lock:
            return self.entries.get(token)

    def cleanup(self):
        horizon = time.time() - MAX_AGE
        with self.lock:
            for token in [t for t, e in self.entries.items() if e.added < horizon]:
                self.entries.pop(token, None)


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "XrealHandoff/0.1"

    def log_message(self, fmt, *args):
        common.log("proxy %s - %s" % (self.address_string(), fmt % args), xbmc.LOGDEBUG)

    def do_HEAD(self):
        self._serve(False)

    def do_GET(self):
        self._serve(True)

    def _serve(self, with_body):
        entry = self._entry()
        if entry is None:
            return
        size = entry.length()
        if size <= 0:
            common.log("proxy: cannot size %s" % entry.path, xbmc.LOGWARNING)
            self.send_error(500, "Cannot open source")
            return

        start, end, partial = 0, size - 1, False
        header = self.headers.get("Range")
        if header and header.lower().startswith("bytes="):
            spec = header[6:].split(",")[0].strip()
            first, _, last = spec.partition("-")
            try:
                if first:
                    start = int(first)
                    end = int(last) if last else size - 1
                elif last:
                    start = max(0, size - int(last))
                    end = size - 1
                partial = True
            except ValueError:
                self.send_error(400, "Bad range")
                return
            if start >= size or start > end:
                self.send_response(416)
                self.send_header("Content-Range", "bytes */%d" % size)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            end = min(end, size - 1)

        length = end - start + 1
        self.send_response(206 if partial else 200)
        self.send_header("Content-Type", _content_type(entry.path))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(length))
        if partial:
            self.send_header("Content-Range", "bytes %d-%d/%d" % (start, end, size))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()

        if not with_body:
            return

        handle = None
        try:
            handle = xbmcvfs.File(entry.path, "rb")
            if start:
                handle.seek(start, 0)
            left = length
            while left > 0:
                block = handle.read(min(CHUNK, left))
                if not block:
                    break
                self.wfile.write(block)
                left -= len(block)
            self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as exc:
            common.log("proxy read failed for %s: %r" % (entry.path, exc), xbmc.LOGWARNING)
        finally:
            if handle is not None:
                try:
                    handle.close()
                except Exception:
                    pass
            self.close_connection = True

    def _entry(self):
        parts = urlsplit(self.path)
        pieces = parts.path.strip("/").split("/", 2)
        if len(pieces) != 3 or pieces[0] != "media":
            self.send_error(404, "Not found")
            return None
        entry = self.server.lookup(pieces[1])
        if entry is None:
            self.send_error(404, "Unknown media")
        return entry


def _content_type(path):
    ext = os.path.splitext(path)[1].lower()
    return TYPES.get(ext, "application/octet-stream")


_server = None
_server_lock = threading.Lock()


def ensure():
    """Start the proxy in this Python interpreter (call from the service)."""
    global _server
    with _server_lock:
        if _server is None:
            try:
                _server = _Server(("127.0.0.1", 0), _Handler)
            except OSError as exc:
                common.log("proxy start failed: %r" % exc, xbmc.LOGERROR)
                return None
            thread = threading.Thread(target=_server.serve_forever, name="xreal-proxy")
            thread.daemon = True
            thread.start()
            common.log("proxy listening on 127.0.0.1:%d" % _server.server_address[1])
        _server.cleanup()
        return _server


def publish(path, name=None):
    """Register a Kodi VFS path and return the URL XREAL Stream should open."""
    server = ensure()
    if server is None:
        return None
    label = name or os.path.basename(path.rstrip("/")) or "video"
    token = server.register(path, label)
    return "http://127.0.0.1:%d/media/%s/%s" % (server.server_address[1], token, quote(label, safe=""))
