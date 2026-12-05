"""Local HTTP server powering both the Fire TV Android Helper callback and the QR phone keyboard UI."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import html
import json
import queue
import secrets
import threading
import time
import urllib.parse

from resources.lib import kodi_bridge


_MOBILE_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1" />
  <title>Fire TV Kodi Keyboard</title>
  <style>
    :root {{
      --bg: #0f141c;
      --card: #1a2230;
      --border: #2c384d;
      --accent: #ff9900;
      --accent-hover: #ffad33;
      --text: #f3f6fb;
      --muted: #9aa7bd;
      --danger: #d9534f;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      padding: 18px;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: var(--bg);
      color: var(--text);
      min-height: 100vh;
      display: flex;
      justify-content: center;
      align-items: flex-start;
    }}
    .wrap {{
      width: 100%;
      max-width: 480px;
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 16px;
      padding: 20px;
      box-shadow: 0 12px 32px rgba(0,0,0,0.45);
    }}
    .badge {{
      display: inline-block;
      font-size: 12px;
      font-weight: 700;
      letter-spacing: 0.06em;
      text-transform: uppercase;
      color: var(--accent);
      margin-bottom: 6px;
    }}
    h1 {{
      margin: 0 0 6px 0;
      font-size: 20px;
      font-weight: 600;
    }}
    .hint {{
      margin: 0 0 16px 0;
      font-size: 13px;
      color: var(--muted);
    }}
    .input-row {{
      display: flex;
      gap: 8px;
      margin-bottom: 12px;
    }}
    input[type="text"] {{
      flex: 1;
      width: 100%;
      padding: 14px 16px;
      font-size: 18px;
      color: var(--text);
      background: #0c1017;
      border: 2px solid var(--border);
      border-radius: 12px;
      outline: none;
    }}
    input[type="text"]:focus {{
      border-color: var(--accent);
    }}
    .btn {{
      border: none;
      border-radius: 12px;
      padding: 13px 16px;
      font-size: 16px;
      font-weight: 600;
      cursor: pointer;
      color: var(--text);
      background: #273245;
      transition: transform 0.05s ease, background 0.15s ease;
    }}
    .btn:active {{ transform: scale(0.98); }}
    .btn-primary {{
      background: var(--accent);
      color: #111;
    }}
    .btn-primary:hover {{ background: var(--accent-hover); }}
    .btn-danger {{
      background: #3a2328;
      color: #ffb3b3;
    }}
    .btn-mic {{
      min-width: 52px;
      font-size: 20px;
      display: none;
    }}
    .btn-mic.listening {{
      background: var(--danger);
      color: #fff;
    }}
    .actions {{
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 10px;
      margin-bottom: 14px;
    }}
    .actions .full {{ grid-column: 1 / -1; }}
    .status {{
      min-height: 20px;
      font-size: 13px;
      color: #7ee787;
      text-align: center;
      margin-bottom: 14px;
    }}
    .status.err {{ color: #ff7b72; }}
    .remote-title {{
      font-size: 12px;
      text-transform: uppercase;
      letter-spacing: 0.08em;
      color: var(--muted);
      margin: 10px 0 8px 0;
      text-align: center;
    }}
    .dpad {{
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      gap: 8px;
      max-width: 240px;
      margin: 0 auto;
    }}
    .dpad .btn {{
      padding: 12px 0;
      font-size: 15px;
    }}
    .spacer {{ visibility: hidden; }}
  </style>
</head>
<body>
  <div class="wrap">
    <div class="badge">Fire TV &bull; Kodi Keyboard</div>
    <h1 id="heading">{heading}</h1>
    <p class="hint">Type with your phone keyboard or tap your keyboard's microphone to speak.</p>

    <form id="form">
      <div class="input-row">
        <input id="text" type="text" value="{initial_text}" placeholder="Type or speak here..."
               autocomplete="off" autocorrect="on" autocapitalize="sentences" enterkeyhint="search" autofocus />
        <button id="micBtn" type="button" class="btn btn-mic" title="Voice input">&#x1F3A4;</button>
      </div>
      <div class="actions">
        <button type="submit" class="btn btn-primary full">Send &amp; Search</button>
        <button id="typeOnlyBtn" type="button" class="btn">Fill Only</button>
        <button id="cancelBtn" type="button" class="btn btn-danger">Cancel</button>
      </div>
    </form>

    <div id="status" class="status"></div>

    <div class="remote-title">Quick Remote Keys</div>
    <div class="dpad">
      <button class="btn spacer" type="button"></button>
      <button class="btn" type="button" onclick="remoteKey('up')">&#9650;</button>
      <button class="btn spacer" type="button"></button>
      <button class="btn" type="button" onclick="remoteKey('left')">&#9664;</button>
      <button class="btn btn-primary" type="button" onclick="remoteKey('select')">OK</button>
      <button class="btn" type="button" onclick="remoteKey('right')">&#9654;</button>
      <button class="btn" type="button" onclick="remoteKey('back')">Back</button>
      <button class="btn" type="button" onclick="remoteKey('down')">&#9660;</button>
      <button class="btn" type="button" onclick="remoteKey('home')">Home</button>
    </div>
  </div>

  <script>
    const TOKEN = {token_json};
    const textEl = document.getElementById('text');
    const statusEl = document.getElementById('status');
    const micBtn = document.getElementById('micBtn');

    function setStatus(msg, isErr) {{
      statusEl.textContent = msg;
      statusEl.className = isErr ? 'status err' : 'status';
    }}

    async function sendSubmit(done) {{
      try {{
        const res = await fetch('/submit', {{
          method: 'POST',
          headers: {{ 'Content-Type': 'application/json' }},
          body: JSON.stringify({{ token: TOKEN, text: textEl.value, done: done }})
        }});
        const data = await res.json();
        if (res.ok && data.ok) {{
          setStatus(done ? 'Sent to Kodi!' : 'Text updated on TV', false);
        }} else {{
          setStatus(data.error || 'Failed to send', true);
        }}
      }} catch (e) {{
        setStatus('Connection error: ' + e.message, true);
      }}
    }}

    document.getElementById('form').addEventListener('submit', (e) => {{
      e.preventDefault();
      sendSubmit(true);
    }});

    document.getElementById('typeOnlyBtn').addEventListener('click', () => sendSubmit(false));

    document.getElementById('cancelBtn').addEventListener('click', async () => {{
      try {{
        await fetch('/cancel', {{
          method: 'POST',
          headers: {{ 'Content-Type': 'application/json' }},
          body: JSON.stringify({{ token: TOKEN }})
        }});
        setStatus('Cancelled', false);
      }} catch (e) {{
        setStatus('Connection error', true);
      }}
    }});

    async function remoteKey(action) {{
      try {{
        await fetch('/remote', {{
          method: 'POST',
          headers: {{ 'Content-Type': 'application/json' }},
          body: JSON.stringify({{ token: TOKEN, action: action }})
        }});
      }} catch (e) {{
        setStatus('Remote error', true);
      }}
    }}

    // Optional browser Web Speech API microphone support (works on HTTPS or Android Chrome/localhost)
    const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (SpeechRec) {{
      micBtn.style.display = 'inline-block';
      const rec = new SpeechRec();
      rec.lang = navigator.language || 'en-US';
      rec.interimResults = true;
      rec.onstart = () => {{ micBtn.classList.add('listening'); setStatus('Listening...', false); }};
      rec.onend = () => {{ micBtn.classList.remove('listening'); }};
      rec.onerror = (ev) => {{ setStatus('Voice error: ' + ev.error + ' (use your phone keyboard mic)', true); }};
      rec.onresult = (ev) => {{
        let transcript = '';
        for (let i = 0; i < ev.results.length; i++) {{
          transcript += ev.results[i][0].transcript;
        }}
        textEl.value = transcript;
        if (ev.results[ev.results.length - 1].isFinal) {{
          setStatus('Voice captured. Tap Send & Search.', false);
        }}
      }};
      micBtn.addEventListener('click', () => {{
        try {{ rec.start(); }} catch (e) {{}}
      }});
    }}

    // Focus input on load
    window.addEventListener('load', () => {{
      textEl.focus();
      textEl.setSelectionRange(textEl.value.length, textEl.value.length);
    }});
  </script>
</body>
</html>
"""


class InputSessionState:
    """Thread-safe state for the currently active keyboard input session."""

    def __init__(self):
        self._lock = threading.Lock()
        self.token = ""
        self.heading = "Enter text"
        self.initial_text = ""
        self.status = "idle"  # idle | active | completed | cancelled
        self.updated_at = 0.0
        self.events = queue.Queue()

    def start_session(self, heading: str, initial_text: str) -> str:
        token = secrets.token_hex(6)
        with self._lock:
            self.token = token
            self.heading = heading or "Enter text"
            self.initial_text = initial_text or ""
            self.status = "active"
            self.updated_at = time.time()
        return token

    def mark_finished(self, status: str):
        with self._lock:
            self.status = status
            self.updated_at = time.time()

    def get_snapshot(self) -> dict:
        with self._lock:
            return {
                "token": self.token,
                "heading": self.heading,
                "initial_text": self.initial_text,
                "status": self.status,
                "updated_at": self.updated_at,
            }

    def push_event(self, event_type: str, payload: dict):
        self.events.put((event_type, payload))


def _make_handler(state: InputSessionState):
    class FireTVInputHandler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            kodi_bridge.log("HTTP: " + (fmt % args), "debug")

        def _send_json(self, code: int, obj: dict):
            body = json.dumps(obj).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _read_json_body(self) -> dict:
            length = int(self.headers.get("Content-Length", "0") or "0")
            if length <= 0 or length > 65536:
                return {}
            raw = self.rfile.read(length)
            try:
                return json.loads(raw.decode("utf-8"))
            except Exception:
                return {}

        def _validate_token(self, token: str, snap: dict) -> bool:
            # Allow localhost helper or matching active session token
            if self.client_address[0] in ("127.0.0.1", "::1"):
                return True
            if not snap["token"]:
                return True
            return bool(token) and token == snap["token"]

        def do_GET(self):
            parsed = urllib.parse.urlparse(self.path)
            qs = urllib.parse.parse_qs(parsed.query)
            snap = state.get_snapshot()

            if parsed.path == "/status":
                req_token = (qs.get("t") or qs.get("token") or [""])[0]
                matches = (not req_token) or (req_token == snap["token"])
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "status": snap["status"] if matches else "expired",
                        "active": matches and snap["status"] == "active",
                    },
                )
                return

            if parsed.path in ("/", "/index.html"):
                page = _MOBILE_HTML.format(
                    heading=html.escape(snap["heading"]),
                    initial_text=html.escape(snap["initial_text"]),
                    token_json=json.dumps(snap["token"]),
                ).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(page)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(page)
                return

            self._send_json(404, {"ok": False, "error": "Not found"})

        def do_POST(self):
            parsed = urllib.parse.urlparse(self.path)
            data = self._read_json_body()
            snap = state.get_snapshot()
            req_token = str(data.get("token", ""))

            if not self._validate_token(req_token, snap):
                self._send_json(403, {"ok": False, "error": "Session expired. Rescan QR code."})
                return

            if parsed.path == "/submit":
                text = str(data.get("text", ""))
                done = bool(data.get("done", True))
                if done:
                    state.mark_finished("completed")
                state.push_event("submit", {"text": text, "done": done})
                self._send_json(200, {"ok": True})
                return

            if parsed.path == "/cancel":
                state.mark_finished("cancelled")
                state.push_event("cancel", {})
                self._send_json(200, {"ok": True})
                return

            if parsed.path == "/remote":
                action = str(data.get("action", ""))
                state.push_event("remote", {"action": action})
                self._send_json(200, {"ok": True})
                return

            self._send_json(404, {"ok": False, "error": "Not found"})

    return FireTVInputHandler


class LocalInputServer:
    """Background ThreadingHTTPServer bound to 0.0.0.0:<port>."""

    def __init__(self, port: int, state: InputSessionState):
        self.port = port
        self.state = state
        self._server = None
        self._thread = None

    def start(self):
        ThreadingHTTPServer.allow_reuse_address = True
        self._server = ThreadingHTTPServer(("0.0.0.0", self.port), _make_handler(self.state))
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        kodi_bridge.log(f"Local input web server listening on port {self.port}")

    def stop(self):
        if self._server is not None:
            try:
                self._server.shutdown()
                self._server.server_close()
            except Exception as exc:
                kodi_bridge.log(f"Error stopping server: {exc}", "warning")
            self._server = None
