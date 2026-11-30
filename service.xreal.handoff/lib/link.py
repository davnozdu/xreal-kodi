# -*- coding: utf-8 -*-
"""Tiny control channel between short-lived invokers (keymap, context menu,
program entry) and the always-running service, which owns the HTTP proxy and
the player monitor.

Kodi runs every script invocation in its own Python interpreter, so module
state cannot be shared; a loopback socket + a token file is the cheapest way to
hand work to the interpreter that stays alive.
"""

import json
import os
import socket
import socketserver
import threading
import uuid

import xbmc

from . import common

STATE_FILE = "control.json"


def _state_path():
    return common.profile_file(STATE_FILE)


def write_endpoint(port, token):
    path = _state_path()
    tmp = path + ".tmp"
    try:
        with open(tmp, "w") as handle:
            json.dump({"port": int(port), "token": token, "pid": os.getpid()}, handle)
        os.replace(tmp, path)
        return True
    except Exception as exc:
        common.log("cannot write control endpoint: %r" % exc, xbmc.LOGERROR)
        return False


def read_endpoint():
    try:
        with open(_state_path()) as handle:
            data = json.load(handle)
        return int(data.get("port") or 0), data.get("token") or ""
    except Exception:
        return 0, ""


def clear_endpoint():
    try:
        os.unlink(_state_path())
    except OSError:
        pass


def request(command, arg="", timeout=6.0):
    """Send a command to the service.  Returns the reply dict or None."""
    port, token = read_endpoint()
    if not port or not token:
        return None
    payload = json.dumps({"token": token, "command": command, "arg": arg}) + "\n"
    try:
        sock = socket.create_connection(("127.0.0.1", port), timeout=timeout)
    except OSError as exc:
        common.log("service not reachable: %r" % exc, xbmc.LOGWARNING)
        return None
    try:
        sock.settimeout(timeout)
        sock.sendall(payload.encode("utf-8"))
        chunks = []
        while True:
            block = sock.recv(4096)
            if not block:
                break
            chunks.append(block)
            if b"\n" in block:
                break
        if not chunks:
            return None
        return json.loads(b"".join(chunks).decode("utf-8").strip())
    except Exception as exc:
        common.log("control request failed: %r" % exc, xbmc.LOGWARNING)
        return None
    finally:
        try:
            sock.close()
        except OSError:
            pass


class _Handler(socketserver.StreamRequestHandler):
    def handle(self):
        try:
            line = self.rfile.readline(8192)
            if not line:
                return
            message = json.loads(line.decode("utf-8"))
        except Exception:
            return
        if message.get("token") != self.server.token:
            self._reply({"ok": False, "error": "token"})
            return
        command = str(message.get("command") or "")
        arg = message.get("arg") or ""
        try:
            self._reply(self.server.dispatch(command, arg))
        except Exception as exc:
            common.log("control command %s failed: %r" % (command, exc), xbmc.LOGERROR)
            self._reply({"ok": False, "error": repr(exc)})

    def _reply(self, payload):
        try:
            self.wfile.write((json.dumps(payload) + "\n").encode("utf-8"))
            self.wfile.flush()
        except OSError:
            pass


class _Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def serve(dispatch, host="127.0.0.1"):
    """Start the control socket; `dispatch(command, arg) -> dict`."""
    token = uuid.uuid4().hex
    server = _Server((host, 0), _Handler)
    server.token = token
    server.dispatch = dispatch
    thread = threading.Thread(target=server.serve_forever, name="xreal-control")
    thread.daemon = True
    thread.start()
    write_endpoint(server.server_address[1], token)
    common.log("control socket on 127.0.0.1:%d" % server.server_address[1])
    return server
