"""Bridge between the background service/HTTP server and Kodi's Python & JSON-RPC APIs."""

import json
import socket
import urllib.parse

try:
    import xbmc
    import xbmcvfs
except ImportError:  # Allows unit testing outside Kodi
    xbmc = None
    xbmcvfs = None


def log(msg: str, level: str = "info"):
    prefix = "[service.firetv.input] "
    if xbmc is None:
        print(f"[{level.upper()}] {prefix}{msg}")
        return
    level_map = {
        "debug": xbmc.LOGDEBUG,
        "info": xbmc.LOGINFO,
        "warning": xbmc.LOGWARNING,
        "error": xbmc.LOGERROR,
    }
    xbmc.log(prefix + msg, level_map.get(level, xbmc.LOGINFO))


def get_lan_ip() -> str:
    """Return the device's LAN IPv4 address without making external network traffic."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("10.255.255.255", 1))
        ip = sock.getsockname()[0]
        if ip and not ip.startswith("127."):
            return ip
    except Exception:
        pass
    finally:
        sock.close()

    try:
        ip = socket.gethostbyname(socket.gethostname())
        if ip and not ip.startswith("127."):
            return ip
    except Exception:
        pass
    return "127.0.0.1"


def is_android() -> bool:
    if xbmc is None:
        return False
    return bool(xbmc.getCondVisibility("System.Platform.Android"))


def is_keyboard_visible() -> bool:
    if xbmc is None:
        return False
    return bool(xbmc.getCondVisibility("Window.IsVisible(virtualkeyboard)"))


def get_keyboard_context() -> tuple:
    """Read the current virtual keyboard heading and existing text."""
    if xbmc is None:
        return ("Search", "")
    heading = xbmc.getInfoLabel("Control.GetLabel(311)") or "Enter text"
    # Control 312 is the edit box on Estuary/default skins; 310 on some older skins
    current_text = xbmc.getInfoLabel("Control.GetLabel(312)") or xbmc.getInfoLabel("Control.GetLabel(310)") or ""
    return (heading.strip(), current_text)


def execute_jsonrpc(method: str, params: dict = None) -> dict:
    if xbmc is None:
        return {"result": "OK", "mock": True, "method": method, "params": params}
    payload = {"jsonrpc": "2.0", "method": method, "id": 1}
    if params is not None:
        payload["params"] = params
    raw = xbmc.executeJSONRPC(json.dumps(payload))
    try:
        return json.loads(raw)
    except Exception as exc:
        log(f"JSON-RPC parse error for {method}: {exc}", "warning")
        return {}


def send_text(text: str, done: bool = True) -> dict:
    """Inject text into Kodi's active virtual keyboard via JSON-RPC."""
    return execute_jsonrpc("Input.SendText", {"text": text, "done": bool(done)})


def send_remote_action(action: str) -> dict:
    """Execute a Fire TV / Kodi remote navigation action via JSON-RPC."""
    allowed = {
        "up": "Input.Up",
        "down": "Input.Down",
        "left": "Input.Left",
        "right": "Input.Right",
        "select": "Input.Select",
        "back": "Input.Back",
        "home": "Input.Home",
        "context": "Input.ContextMenu",
        "info": "Input.Info",
    }
    method = allowed.get(action.lower())
    if not method:
        return {"error": f"Unsupported action: {action}"}
    return execute_jsonrpc(method)


def launch_android_helper(
    package_name: str,
    port: int,
    token: str,
    heading: str,
    initial_text: str,
    qr_url: str,
    show_qr: bool,
) -> bool:
    """Launch the Fire TV native Android input overlay over Kodi."""
    if xbmc is None:
        return False

    query = urllib.parse.urlencode(
        {
            "port": str(port),
            "token": token,
            "heading": heading,
            "text": initial_text,
            "qr": qr_url,
            "show_qr": "1" if show_qr else "0",
        }
    )
    data_uri = f"kodiinput://open?{query}"
    # Escape double quotes just in case
    safe_uri = data_uri.replace('"', "%22")
    builtin = f'StartAndroidActivity("{package_name}","android.intent.action.VIEW","","{safe_uri}")'
    log(f"Launching Android helper: {package_name} (port={port}, show_qr={show_qr})")
    xbmc.executebuiltin(builtin)
    return True


def get_temp_qr_path() -> str:
    if xbmcvfs is not None:
        return xbmcvfs.translatePath("special://temp/firetv_input_qr.png")
    return "/tmp/firetv_input_qr.png"
