"""Kodi background service that intercepts Kodi's virtual keyboard and invokes Fire TV native input + QR typing."""

import queue
import time

import xbmc
import xbmcaddon

from resources.lib import kodi_bridge
from resources.lib.keyboard_dialog import FireTVKeyboardDialog
from resources.lib.qr_overlay import QROverlayDialog
from resources.lib.web_server import InputSessionState, LocalInputServer


class FireTVInputMonitor(xbmc.Monitor):
    def __init__(self, on_settings_changed):
        super().__init__()
        self._on_settings_changed = on_settings_changed

    def onSettingsChanged(self):
        self._on_settings_changed()


class FireTVInputService:
    def __init__(self):
        self.addon = xbmcaddon.Addon()
        self.state = InputSessionState()
        self.overlay = QROverlayDialog()
        self.server = None
        self._settings_dirty = False
        self._load_settings()

        self.monitor = FireTVInputMonitor(self._mark_settings_dirty)
        self._kb_was_visible = False
        self._cooldown_until = 0.0
        self._pending_submit = None

    def _mark_settings_dirty(self):
        self._settings_dirty = True

    def _load_settings(self):
        self.enabled = self.addon.getSettingBool("enabled")
        # 0=Built-in Fire TV Keyboard + Suggestions + QR, 1=Android Helper APK, 2=QR Only
        self.input_mode = self.addon.getSettingInt("input_mode")
        self.enable_suggestions = self.addon.getSettingBool("enable_suggestions")
        self.show_qr_in_helper = self.addon.getSettingBool("show_qr_in_helper")
        self.close_kodi_on_cancel = self.addon.getSettingBool("close_kodi_on_cancel")
        self.port = self.addon.getSettingInt("server_port") or 8765
        self.trigger_delay_ms = self.addon.getSettingInt("trigger_delay_ms")
        self.cooldown_seconds = max(1, self.addon.getSettingInt("cooldown_seconds") or 2)
        self.helper_package = (self.addon.getSettingString("helper_package") or "com.kodi.firetvinput").strip()

    def _start_server(self):
        if self.server is not None:
            self.server.stop()
        self.server = LocalInputServer(self.port, self.state)
        try:
            self.server.start()
        except OSError as exc:
            kodi_bridge.log(f"Could not bind port {self.port}: {exc}", "error")
            self.server = None

    def _handle_keyboard_opened(self):
        if self.trigger_delay_ms > 0:
            if self.monitor.waitForAbort(self.trigger_delay_ms / 1000.0):
                return
            if not kodi_bridge.is_keyboard_visible():
                return

        heading, initial_text = kodi_bridge.get_keyboard_context()
        token = self.state.start_session(heading, initial_text)
        lan_ip = kodi_bridge.get_lan_ip()
        qr_url = f"http://{lan_ip}:{self.port}/?t={token}"

        if self.input_mode == 0:
            self._open_builtin_keyboard(heading, initial_text, qr_url)
        elif self.input_mode == 1 and kodi_bridge.is_android():
            kodi_bridge.launch_android_helper(
                package_name=self.helper_package,
                port=self.port,
                token=token,
                heading=heading,
                initial_text=initial_text,
                qr_url=qr_url,
                show_qr=self.show_qr_in_helper,
            )
        else:
            self.overlay.show(qr_url, heading)

    def _open_builtin_keyboard(self, heading: str, initial_text: str, qr_url: str):
        addon_path = self.addon.getAddonInfo("path")
        kodi_bridge.log(f"Opening built-in Fire TV keyboard (suggestions={self.enable_suggestions})")
        dialog = FireTVKeyboardDialog(
            "FireTVKeyboard.xml",
            addon_path,
            "default",
            "1080i",
            heading=heading,
            initial_text=initial_text,
            qr_url=qr_url,
            state=self.state,
            enable_suggestions=self.enable_suggestions,
        )
        dialog.doModal()
        action = dialog.result_action
        text = dialog.result_text
        del dialog

        if action == "submit":
            self.state.mark_finished("completed")
            kodi_bridge.log(f"Built-in keyboard submit (len={len(text)})")
            resp = kodi_bridge.send_text(text, done=True)
            kodi_bridge.log(f"Input.SendText response: {resp}")
        elif action == "phone":
            self._drain_events()
            self._flush_pending_submit()
        else:
            self.state.mark_finished("cancelled")
            if self.close_kodi_on_cancel and kodi_bridge.is_keyboard_visible():
                kodi_bridge.send_remote_action("back")

        # Wait briefly for Kodi's underlying virtual keyboard to finish closing
        # so reopening Search right after Back/Submit never gets swallowed by cooldown.
        deadline = time.time() + 0.8
        while time.time() < deadline and kodi_bridge.is_keyboard_visible():
            if self.monitor.waitForAbort(0.05):
                break
        self._kb_was_visible = kodi_bridge.is_keyboard_visible()
        self._cooldown_until = time.time() + 0.25

    def _drain_events(self):
        while True:
            try:
                event_type, payload = self.state.events.get_nowait()
            except queue.Empty:
                break

            if event_type == "submit":
                text = payload.get("text", "")
                done = bool(payload.get("done", True))
                self.overlay.close()
                # Wait for Kodi to regain foreground focus after Android helper finishes (with retries)
                self._pending_submit = (text, done, time.time() + 0.35, 4)
                if done:
                    self._cooldown_until = time.time() + self.cooldown_seconds

            elif event_type == "cancel":
                self.overlay.close()
                self._cooldown_until = time.time() + self.cooldown_seconds
                if self.close_kodi_on_cancel and kodi_bridge.is_keyboard_visible():
                    kodi_bridge.send_remote_action("back")

            elif event_type == "remote":
                action = payload.get("action", "")
                if action:
                    kodi_bridge.send_remote_action(action)

    def _flush_pending_submit(self):
        if self._pending_submit is None:
            return
        text, done, ready_at, attempts_left = self._pending_submit
        if time.time() < ready_at:
            return
        if not kodi_bridge.is_keyboard_visible() and attempts_left > 1:
            self._pending_submit = (text, done, time.time() + 0.25, attempts_left - 1)
            return
        self._pending_submit = None
        kodi_bridge.log(f"Injecting text into Kodi (len={len(text)}, done={done})")
        resp = kodi_bridge.send_text(text, done=done)
        kodi_bridge.log(f"Input.SendText response: {resp}")
        if resp.get("result") != "OK" and attempts_left > 1:
            self._pending_submit = (text, done, time.time() + 0.25, attempts_left - 1)

    def run(self):
        kodi_bridge.log("Service starting")
        self._start_server()

        while not self.monitor.abortRequested():
            if self._settings_dirty:
                self._settings_dirty = False
                old_port = self.port
                self._load_settings()
                if self.port != old_port:
                    self._start_server()

            self._drain_events()
            self._flush_pending_submit()

            kb_visible = kodi_bridge.is_keyboard_visible()
            now = time.time()

            if self.enabled and kb_visible and not self._kb_was_visible:
                if now >= self._cooldown_until:
                    self._handle_keyboard_opened()
                    # Re-read state after blocking dialog (built-in keyboard already updated _kb_was_visible)
                    kb_visible = kodi_bridge.is_keyboard_visible()
                else:
                    # Don't mark _kb_was_visible=True while cooling down so a quick reopen still triggers
                    if self.monitor.waitForAbort(0.1):
                        break
                    continue

            if not kb_visible and self._kb_was_visible:
                # Keyboard closed natively (e.g. user finished or pressed Back)
                self.overlay.close()
                if self.state.get_snapshot()["status"] == "active":
                    self.state.mark_finished("cancelled")

            self._kb_was_visible = kb_visible

            if self.monitor.waitForAbort(0.15):
                break

        self.overlay.close()
        if self.server is not None:
            self.server.stop()
        kodi_bridge.log("Service stopped")


if __name__ == "__main__":
    FireTVInputService().run()
