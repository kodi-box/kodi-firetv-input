#!/usr/bin/env python3
"""End-to-end tests for the Kodi addon QR generator, local HTTP server, and XML validity."""

import io
import json
import os
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.abspath(__file__))
ADDON_DIR = os.path.join(ROOT, "service.firetv.input")
sys.path.insert(0, ADDON_DIR)

from resources.lib import qrcode_gen
from resources.lib.web_server import InputSessionState, _make_handler


def _invoke_handler(handler_cls, method: str, path: str, body: dict = None, client_ip: str = "127.0.0.1"):
    """Invoke BaseHTTPRequestHandler in-process without opening a TCP socket."""
    raw_body = json.dumps(body).encode("utf-8") if body is not None else b""
    headers = {"Host": "127.0.0.1"}
    if body is not None:
        headers["Content-Type"] = "application/json"
        headers["Content-Length"] = str(len(raw_body))

    req_lines = [f"{method} {path} HTTP/1.1"] + [f"{k}: {v}" for k, v in headers.items()]
    raw_req = ("\r\n".join(req_lines) + "\r\n\r\n").encode("utf-8") + raw_body

    rfile = io.BytesIO(raw_req)
    wfile = io.BytesIO()

    class _FakeSocket:
        def makefile(self, mode, *args, **kwargs):
            return rfile if "r" in mode else wfile

        def sendall(self, data):
            wfile.write(data)

    handler_cls(_FakeSocket(), (client_ip, 54321), None)
    raw_resp = wfile.getvalue()
    head, _, resp_body = raw_resp.partition(b"\r\n\r\n")
    status_line = head.split(b"\r\n", 1)[0].decode("utf-8")
    status_code = int(status_line.split(" ")[1])
    return status_code, resp_body.decode("utf-8")


class TestFireTVKodiAddon(unittest.TestCase):
    def test_xml_files_valid(self):
        for rel in (
            "addon.xml",
            "resources/settings.xml",
            "resources/skins/default/1080i/FireTVKeyboard.xml",
        ):
            path = os.path.join(ADDON_DIR, rel)
            tree = ET.parse(path)
            self.assertIsNotNone(tree.getroot())

    def test_builtin_keyboard_logic(self):
        from resources.lib.keyboard_dialog import FireTVKeyboardDialog

        dlg = FireTVKeyboardDialog(heading="Search", initial_text="", enable_suggestions=False)
        dlg.onClick(3014)  # 'd'
        dlg.onClick(3031)  # 'u'
        dlg.onClick(3024)  # 'n'
        dlg.onClick(3015)  # 'e'
        self.assertEqual(dlg.text, "dune")
        dlg.onClick(4003)  # Delete
        self.assertEqual(dlg.text, "dun")
        dlg._suggestions = ["dune part two", "dune 2021"]
        dlg.onClick(2001)  # Pick first suggestion -> submits immediately
        self.assertEqual(dlg.result_action, "submit")
        self.assertEqual(dlg.result_text, "dune part two")

    def test_qr_matrix_and_png_generation(self):
        url = "http://192.168.1.50:8765/?t=0123456789ab"
        matrix = qrcode_gen.make_qr_matrix(url)
        self.assertGreaterEqual(len(matrix), 21)
        self.assertEqual(len(matrix), len(matrix[0]))
        # Verify top-left finder pattern outer border
        for i in range(7):
            self.assertEqual(matrix[0][i], 1)
            self.assertEqual(matrix[6][i], 1)
            self.assertEqual(matrix[i][0], 1)
            self.assertEqual(matrix[i][6], 1)

        with tempfile.TemporaryDirectory() as td:
            out = os.path.join(td, "test_qr.png")
            qrcode_gen.save_qr_png(url, out, scale=6, border=4)
            with open(out, "rb") as f:
                data = f.read()
            self.assertTrue(data.startswith(b"\x89PNG\r\n\x1a\n"))
            self.assertGreater(len(data), 200)

    def test_http_server_submit_cancel_and_status(self):
        state = InputSessionState()
        token = state.start_session("Search Movies", "dune")
        handler_cls = _make_handler(state)

        # 1. GET mobile page
        code, body = _invoke_handler(handler_cls, "GET", f"/?t={token}")
        self.assertEqual(code, 200)
        self.assertIn("Search Movies", body)
        self.assertIn('value="dune"', body)

        # 2. GET /status while active
        code, body = _invoke_handler(handler_cls, "GET", f"/status?t={token}")
        self.assertEqual(code, 200)
        status_data = json.loads(body)
        self.assertTrue(status_data["active"])
        self.assertEqual(status_data["status"], "active")

        # 3. Reject wrong token from non-localhost phone IP
        code, body = _invoke_handler(
            handler_cls,
            "POST",
            "/submit",
            {"token": "wrong", "text": "hack", "done": True},
            client_ip="192.168.1.99",
        )
        self.assertEqual(code, 403)

        # 4. POST /submit with valid token
        code, body = _invoke_handler(
            handler_cls,
            "POST",
            "/submit",
            {"token": token, "text": "Dune Part Two", "done": True},
            client_ip="192.168.1.99",
        )
        self.assertEqual(code, 200)
        self.assertTrue(json.loads(body)["ok"])

        event_type, payload = state.events.get(timeout=1.0)
        self.assertEqual(event_type, "submit")
        self.assertEqual(payload["text"], "Dune Part Two")
        self.assertTrue(payload["done"])

        # 5. GET /status should now report inactive (triggers Android helper auto-close)
        code, body = _invoke_handler(handler_cls, "GET", f"/status?t={token}")
        self.assertEqual(code, 200)
        status_data = json.loads(body)
        self.assertFalse(status_data["active"])
        self.assertEqual(status_data["status"], "completed")


if __name__ == "__main__":
    unittest.main()
