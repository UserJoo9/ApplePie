# -*- coding: utf-8 -*-
# Flask WebUI bridge for Apple Pie.
# Serves the browser UI from ./web and mirrors the engine's
# state (web_state in new_applepie.py) over a small JSON API.

import os
import socket
import threading

from flask import Flask, jsonify, request, send_from_directory

_base = os.path.dirname(os.path.abspath(__file__))
_ui = None
_state = None
_lock = threading.Lock()

app = Flask(__name__)


def _find_port(start: int = 8080, tries: int = 5) -> int:
    for p in range(start, start + tries):
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("0.0.0.0", p))
            s.close()
            return p
        except OSError:
            s.close()
            continue
    return None


def serve(ui, state, lock, port: int = 8080) -> int:
    # 'state' and 'lock' are passed by reference so Flask reads the SAME
    # dict the engine updates (importing new_applepie here would create a
    # second module instance with its own globals).
    global _ui, _state, _lock
    _ui = ui
    _state = state
    _lock = lock
    port = _find_port(port)
    if port is None:
        return None
    threading.Thread(
        target=lambda: app.run(host="0.0.0.0", port=port, debug=False,
                               use_reloader=False, threaded=True),
        daemon=True
    ).start()
    return port


@app.route("/")
def index():
    return send_from_directory(os.path.join(_base, "web"), "index.html")


@app.route("/pages")
def pages():
    # Manual WebUI page review gallery (no device needed). Every screen is
    # reachable via /?preview=home|info|loading|progress|requirements.
    return send_from_directory(os.path.join(_base, "web"), "pages.html")


@app.route("/style.css")
def style():
    return send_from_directory(os.path.join(_base, "web"), "style.css")


@app.route("/app.js")
def script():
    return send_from_directory(os.path.join(_base, "web"), "app.js")


@app.route("/img/<path:name>")
def img(name):
    return send_from_directory(os.path.join(_base, "img"), name)


@app.route("/api/status")
def api_status():
    with _lock:
        snap = dict(_state)
        snap["logs"] = list(_state["logs"])
        snap["popup"] = dict(_state["popup"])
        snap["loading"] = dict(_state["loading"])
    return jsonify(snap)


@app.route("/api/preview")
def api_preview():
    # UI-preview helper (no device needed): fills web_state with sample data
    # so each screen can be reviewed in the browser without a phone.
    #   /api/preview?screen=home|info|loading|progress
    # The real device flow overwrites these values on the next poll.
    screen = request.args.get("screen", "home")
    with _lock:
        _state.update({
            "phase": "home",
            "status": "Device connected!",
            "connected": True,
            "device_name": "iPhone 17 Pro",
            "device_info": "iOS Version: 26.1, Supported",
            "udid": "UDID: 00008130-001E14410A30001E",
            "activation": "Activation state: No",
            "ios": "iOS Version: 26.1",
            "supported": True,
            "busy": False,
            "unlock_disabled": False,
            "unlock_text": "Unlock",
            "progress": 0,
            "popup": {"visible": False, "title": "", "message": "", "button": "Close"},
            "loading": {"visible": False, "message": ""},
            "logs": [
                "[*] Device connected!",
                "[*] Checking for updates...",
                "[*] No updates found!",
                "[*] Generating payload locally...",
                "[*] Payload ready - serving over local network...",
                "[*] Uploading payload...",
                "[*] Payload successfully deployed!",
                "[*] Cleaning up files and scanning for old files...",
                "[*] Rebooting device...",
                "[*] Done! Activate your device as usual.",
            ],
        })
        if screen == "info":
            _state["popup"] = {"visible": True, "title": "Test Title",
                               "message": "This is a test message.", "button": "Close"}
        elif screen == "loading":
            _state["loading"] = {"visible": True, "message": "Please wait..."}
        elif screen == "progress":
            _state["busy"] = True
            _state["progress"] = 45
        elif screen == "intro":
            _state["phase"] = "intro"
            _state["status"] = "Waiting for device to connect"
            _state["connected"] = False
            _state["device_name"] = ""
            _state["device_info"] = ""
            _state["udid"] = ""
            _state["activation"] = ""
            _state["ios"] = ""
    return jsonify({"ok": True, "screen": screen})


@app.route("/api/unlock", methods=["POST"])
def api_unlock():
    if _ui is not None:
        _ui.StartHacktivating()
        return jsonify({"ok": True})
    return jsonify({"ok": False, "error": "engine not ready"})


@app.route("/api/check-requirements")
def api_check_requirements():
    # Pre-flight checks shown in the "Check Requirements" popup before unlock.
    if _ui is None:
        return jsonify({"ok": False, "error": "engine not ready"})
    return jsonify(_ui.check_requirements())


@app.route("/api/supported-devices")
def api_supported_devices():
    # All devices bundled in data/Maker (name, ProductType, iOS versions).
    if _ui is None:
        return jsonify({"devices": []})
    return jsonify({"devices": _ui.supported_devices()})


@app.route("/api/check-intro-requirements")
def api_check_intro_requirements():
    # Software-side checks for the intro "Check requirements" popup
    # (iTunes, 3uTools, bundled payload data / tools). No device needed.
    if _ui is None:
        return jsonify({"ok": False, "error": "engine not ready"})
    return jsonify(_ui.check_intro_requirements())


@app.route("/api/apply-firewall", methods=["POST"])
def api_apply_firewall():
    # Create the ApplePie inbound TCP <payload port> Windows Firewall rule
    # automatically. Uses the live engine instance (no duplicate module import).
    if _ui is None:
        return jsonify({"ok": False, "error": "engine not ready"})
    return jsonify(_ui.apply_firewall_rule())


@app.route("/api/pause-scan", methods=["POST"])
def api_pause_scan():
    # Intro requirements popup blocks the process: freeze the device-search
    # thread until the popup is closed (resume-scan).
    if _ui is not None:
        _ui.pause_scan()
    return jsonify({"ok": True})


@app.route("/api/resume-scan", methods=["POST"])
def api_resume_scan():
    if _ui is not None:
        _ui.resume_scan()
    return jsonify({"ok": True})


@app.route("/api/close-popup", methods=["POST"])
def api_close_popup():
    if _ui is not None:
        _ui.ClosePopup()
    return jsonify({"ok": True})
