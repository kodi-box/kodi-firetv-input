"""Kodi-native Fire TV-style keyboard dialog with live autocomplete suggestions and phone QR code."""

import os
import threading
import time

from resources.lib import autocomplete, kodi_bridge, qrcode_gen

try:
    import xbmcgui
except ImportError:  # Unit testing outside Kodi
    xbmcgui = None

KEY_ROWS_LOWER = [
    list("1234567890"),
    list("abcdefghij"),
    list("klmnopqrst"),
    ["u", "v", "w", "x", "y", "z", "-", "'", ".", ":"],
]

KEY_ROWS_UPPER = [
    list("1234567890"),
    list("ABCDEFGHIJ"),
    list("KLMNOPQRST"),
    ["U", "V", "W", "X", "Y", "Z", "-", "'", ".", ":"],
]

SUGGESTION_IDS = (2001, 2002, 2003, 2004)

# Kodi action IDs (resolved from xbmcgui when running inside Kodi)
def _aid(name: str, default: int) -> int:
    return getattr(xbmcgui, name, default) if xbmcgui is not None else default


ACTION_PREVIOUS_MENU = _aid("ACTION_PREVIOUS_MENU", 10)
ACTION_NAV_BACK = _aid("ACTION_NAV_BACK", 92)
ACTION_BACKSPACE = _aid("ACTION_BACKSPACE", 110)
ACTION_PAUSE = _aid("ACTION_PAUSE", 12)
ACTION_STOP = _aid("ACTION_STOP", 13)
ACTION_NEXT_ITEM = _aid("ACTION_NEXT_ITEM", 14)
ACTION_PREV_ITEM = _aid("ACTION_PREV_ITEM", 15)
ACTION_STEP_FORWARD = _aid("ACTION_STEP_FORWARD", 20)
ACTION_STEP_BACK = _aid("ACTION_STEP_BACK", 21)
ACTION_PLAYER_FORWARD = _aid("ACTION_PLAYER_FORWARD", 77)
ACTION_PLAYER_REWIND = _aid("ACTION_PLAYER_REWIND", 78)
ACTION_PLAYER_PLAY = _aid("ACTION_PLAYER_PLAY", 79)
ACTION_PLAYER_PLAYPAUSE = _aid("ACTION_PLAYER_PLAYPAUSE", 229)
ACTION_CONTEXT_MENU = _aid("ACTION_CONTEXT_MENU", 117)
ACTION_REMOTE_0 = _aid("ACTION_REMOTE_0", 58)
ACTION_REMOTE_9 = _aid("ACTION_REMOTE_9", 67)

SUBMIT_ACTIONS = {ACTION_PLAYER_PLAYPAUSE, ACTION_PLAYER_PLAY, ACTION_PAUSE, 68}
DELETE_ACTIONS = {ACTION_BACKSPACE, ACTION_PLAYER_REWIND, ACTION_STEP_BACK, ACTION_PREV_ITEM}
SPACE_ACTIONS = {ACTION_PLAYER_FORWARD, ACTION_STEP_FORWARD, ACTION_NEXT_ITEM}
SHIFT_ACTIONS = {ACTION_CONTEXT_MENU}
CLEAR_ACTIONS = {ACTION_STOP}
CANCEL_ACTIONS = {ACTION_PREVIOUS_MENU, ACTION_NAV_BACK}


def _create_dialog_base():
    return xbmcgui.WindowXMLDialog if xbmcgui is not None else object


class FireTVKeyboardDialog(_create_dialog_base()):
    """Full-screen Fire TV-style keyboard dialog inside Kodi with live suggestions + QR."""

    def __init__(self, *args, **kwargs):
        self.heading = kwargs.pop("heading", "New Search") or "New Search"
        self.text = kwargs.pop("initial_text", "") or ""
        self.qr_url = kwargs.pop("qr_url", "") or ""
        self.state = kwargs.pop("state", None)
        self.enable_suggestions = kwargs.pop("enable_suggestions", True)

        self.uppercase = False
        self.result_action = "cancel"  # "submit" | "cancel" | "phone_submit"
        self.result_text = self.text
        self._suggestions = []
        self._closed = False
        self._suggest_seq = 0
        self._lock = threading.Lock()
        self._qr_path = ""

        if xbmcgui is not None:
            super().__init__(*args)

    def onInit(self):
        self._set_label(1001, self.heading)
        self._refresh_key_case()
        self._refresh_input_display()
        self._refresh_suggestions_ui([])
        self._setup_qr()
        self._start_phone_watcher()
        if self.text and self.enable_suggestions:
            self._schedule_suggestions(self.text)

    def _setup_qr(self):
        if not self.qr_url:
            return
        self._set_label(5002, self.qr_url.split("?")[0])
        qr_path = kodi_bridge.get_temp_qr_path()
        try:
            qrcode_gen.save_qr_png(self.qr_url, qr_path, scale=8, border=4)
            self._qr_path = qr_path
            self.getControl(5001).setImage(qr_path, False)
        except Exception as exc:
            kodi_bridge.log(f"QR generation failed: {exc}", "warning")

    def _start_phone_watcher(self):
        if self.state is None:
            return

        def _watch():
            while not self._closed:
                time.sleep(0.15)
                if self._closed:
                    break
                snap = self.state.get_snapshot()
                if snap.get("status") != "active":
                    self.result_action = "phone"
                    self.result_text = snap.get("text", self.text)
                    self._close_safe()
                    break

        t = threading.Thread(target=_watch, name="firetv-kb-phone-watch", daemon=True)
        t.start()

    def _set_label(self, control_id: int, value: str):
        try:
            self.getControl(control_id).setLabel(value)
        except Exception:
            pass

    def _refresh_input_display(self):
        if self.text:
            display = f"{self.text}|"
        else:
            display = f"[COLOR FF8896AB]Type with remote or scan QR...[/COLOR]"
        self._set_label(1002, display)

    def _refresh_key_case(self):
        rows = KEY_ROWS_UPPER if self.uppercase else KEY_ROWS_LOWER
        for r_idx, row in enumerate(rows):
            for c_idx, ch in enumerate(row):
                self._set_label(3001 + r_idx * 10 + c_idx, ch)
        self._set_label(4001, "≡  ABC" if self.uppercase else "≡  aA")

    def _refresh_suggestions_ui(self, items: list):
        self._suggestions = list(items[: len(SUGGESTION_IDS)])
        for idx, cid in enumerate(SUGGESTION_IDS):
            try:
                ctrl = self.getControl(cid)
                if idx < len(self._suggestions):
                    ctrl.setLabel(self._suggestions[idx])
                    ctrl.setVisible(True)
                else:
                    ctrl.setLabel("")
                    ctrl.setVisible(False)
            except Exception:
                pass

    def _schedule_suggestions(self, query: str):
        if not self.enable_suggestions:
            return
        with self._lock:
            self._suggest_seq += 1
            seq = self._suggest_seq

        q = query.strip()
        if len(q) < 2:
            self._refresh_suggestions_ui([])
            return

        def _worker():
            time.sleep(0.18)
            with self._lock:
                if seq != self._suggest_seq or self._closed:
                    return
            items = autocomplete.fetch_suggestions(q, limit=len(SUGGESTION_IDS), timeout=2.0)
            with self._lock:
                if seq != self._suggest_seq or self._closed:
                    return
            self._refresh_suggestions_ui(items)

        t = threading.Thread(target=_worker, name="firetv-kb-suggest", daemon=True)
        t.start()

    def _append_char(self, ch: str):
        self.text += ch
        self._refresh_input_display()
        self._schedule_suggestions(self.text)

    def _backspace(self):
        if self.text:
            self.text = self.text[:-1]
            self._refresh_input_display()
            self._schedule_suggestions(self.text)

    def _clear(self):
        self.text = ""
        self._refresh_input_display()
        self._refresh_suggestions_ui([])

    def _submit(self, text_override: str = None):
        final_text = self.text if text_override is None else text_override
        self.result_action = "submit"
        self.result_text = final_text
        self._close_safe()

    def _cancel(self):
        self.result_action = "cancel"
        self._close_safe()

    def _close_safe(self):
        if self._closed:
            return
        self._closed = True
        try:
            self.close()
        except Exception:
            pass
        if self._qr_path and os.path.exists(self._qr_path):
            try:
                os.remove(self._qr_path)
            except OSError:
                pass

    def onClick(self, controlId: int):
        # Autocomplete suggestion pills (2001..2004)
        if controlId in SUGGESTION_IDS:
            idx = controlId - SUGGESTION_IDS[0]
            if 0 <= idx < len(self._suggestions):
                self._submit(self._suggestions[idx])
            return

        # 10x4 key grid (3001..3040)
        if 3001 <= controlId <= 3040:
            offset = controlId - 3001
            r_idx, c_idx = divmod(offset, 10)
            rows = KEY_ROWS_UPPER if self.uppercase else KEY_ROWS_LOWER
            self._append_char(rows[r_idx][c_idx])
            return

        if controlId == 4001:  # Shift
            self.uppercase = not self.uppercase
            self._refresh_key_case()
        elif controlId == 4002:  # Space
            self._append_char(" ")
        elif controlId == 4003:  # Delete
            self._backspace()
        elif controlId == 4004:  # Clear
            self._clear()
        elif controlId == 4010:  # Cancel
            self._cancel()
        elif controlId == 4011:  # Search / Done
            self._submit()

    def onAction(self, action):
        aid = action.getId()
        if aid in CANCEL_ACTIONS:
            self._cancel()
        elif aid in SUBMIT_ACTIONS:
            self._submit()
        elif aid in DELETE_ACTIONS:
            self._backspace()
        elif aid in SPACE_ACTIONS:
            self._append_char(" ")
        elif aid in SHIFT_ACTIONS:
            self.uppercase = not self.uppercase
            self._refresh_key_case()
        elif aid in CLEAR_ACTIONS:
            self._clear()
        elif ACTION_REMOTE_0 <= aid <= ACTION_REMOTE_9:
            self._append_char(str(aid - ACTION_REMOTE_0))
        else:
            # Support direct USB/Bluetooth/Fire TV app keyboard typing via buttonCode
            code = action.getButtonCode() if hasattr(action, "getButtonCode") else 0
            ascii_code = code & 0xFF
            if (code & 0xF000) == 0xF000 and 32 <= ascii_code <= 126:
                self._append_char(chr(ascii_code))
