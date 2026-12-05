"""Kodi-native QR code overlay used in QR-Only mode or when the Android helper APK is not used."""

import os

from resources.lib import kodi_bridge, qrcode_gen

try:
    import xbmcgui
except ImportError:
    xbmcgui = None


class QROverlayDialog:
    """Shows a Fire TV-style QR code card on the right side of Kodi's virtual keyboard."""

    def __init__(self):
        self._window = None
        self._controls = []

    def show(self, url: str, heading: str):
        if xbmcgui is None:
            return
        self.close()

        qr_path = kodi_bridge.get_temp_qr_path()
        try:
            qrcode_gen.save_qr_png(url, qr_path, scale=8, border=4)
        except Exception as exc:
            kodi_bridge.log(f"Failed to generate QR PNG: {exc}", "error")
            return

        win = xbmcgui.WindowDialog()
        # Coordinate space in Kodi Python WindowDialog is 1280x720
        panel_x, panel_y, panel_w, panel_h = 910, 120, 330, 460

        bg = xbmcgui.ControlImage(panel_x, panel_y, panel_w, panel_h, "")
        title = xbmcgui.ControlLabel(
            panel_x + 15,
            panel_y + 16,
            panel_w - 30,
            34,
            "Scan to Type / Speak",
            font="font14",
            textColor="0xFFFF9900",
            alignment=2,
        )
        subtitle = xbmcgui.ControlLabel(
            panel_x + 15,
            panel_y + 52,
            panel_w - 30,
            30,
            heading[:28],
            font="font12",
            textColor="0xFFE0E6F0",
            alignment=2,
        )
        qr_img = xbmcgui.ControlImage(
            panel_x + 35,
            panel_y + 92,
            260,
            260,
            qr_path,
            aspectRatio=2,
        )
        url_lbl = xbmcgui.ControlLabel(
            panel_x + 10,
            panel_y + 365,
            panel_w - 20,
            30,
            url.split("?")[0],
            font="font12",
            textColor="0xFF9AA7BD",
            alignment=2,
        )
        hint_lbl = xbmcgui.ControlLabel(
            panel_x + 10,
            panel_y + 400,
            panel_w - 20,
            40,
            "Use phone keyboard or mic\nPress Back to dismiss",
            font="font10",
            textColor="0xFF9AA7BD",
            alignment=2,
        )

        self._controls = [bg, title, subtitle, qr_img, url_lbl, hint_lbl]
        for ctrl in self._controls:
            win.addControl(ctrl)
        win.show()
        self._window = win

    def close(self):
        if self._window is not None:
            try:
                self._window.close()
            except Exception:
                pass
            self._window = None
            self._controls = []
        qr_path = kodi_bridge.get_temp_qr_path()
        if os.path.exists(qr_path):
            try:
                os.remove(qr_path)
            except OSError:
                pass
