# Fire TV Keyboard, Suggestions & QR Input for Kodi

Bring a **Fire TV-style keyboard with live autocomplete suggestions and phone QR typing** directly into Kodi—**no sideloaded APK required**:

- **Built-in Fire TV-Style Keyboard**: Automatically replaces Kodi's virtual keyboard with a clean, full-screen dark Fire TV 10-column key grid across all Kodi addons.
- **Live Search Suggestions**: Fetches instant autocomplete suggestions as you type (press **Up** from the top row and click any suggestion to search immediately).
- **Full Fire TV Remote Key Support**:
  - **Play/Pause (`▶‖`)**: Search / Submit
  - **Rewind (`⏪`)**: Delete / Backspace
  - **Fast-Forward (`⏩`)**: Space
  - **Menu (`☰`)**: Toggle `aA` / `ABC` case
  - **Back (`↩`)**: Cancel & close
  - **USB / Bluetooth / Number Keys**: Direct typing
- **Phone QR Code ("Scan to Type / Speak")**: Displays a QR code beside the keyboard. Scan it with your phone to type or use your phone's voice dictation—Kodi submits and closes the keyboard automatically.

---

## Quick Install on Fire TV / Kodi

1. Open **Kodi → Settings → File Manager → Add Source**
2. Enter **`https://kodi-box.github.io/`** and name it `kodi-box`
3. Go to **Add-ons → Install from zip file** → select `kodi-box` → install **`repository.kodibox-1.0.0.zip`**
4. Go to **Install from repository → Kodi-Box Repository → Services** → install **Fire TV Native Input & QR Keyboard**

That's it—no extra app or APK needed.

---

## Settings (in Kodi)
Open **Settings → Add-ons → My add-ons → Services → Fire TV Native Input & QR Keyboard → Configure**:
- **Enable automatic keyboard interception** (default: On)
- **Input Mode**:
  - `Built-in Fire TV Keyboard + Suggestions + QR (Recommended)` (default)
  - `QR Code Overlay Only`
  - `Android Helper APK (Fire TV System Keyboard)` *(optional legacy mode)*
- **Show live search autocomplete suggestions** (default: On)
- **Close Kodi keyboard when Back is pressed** (default: On)
- **Local Web Server Port** (default: `8765`)

---

## Building from Source
- **Kodi Addon ZIP:** `python3 build_kodi_zip.py`
- **Tests:** `python3 test_addon.py`
