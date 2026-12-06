# Fire TV Keyboard, Suggestions & QR Input for Kodi

Bring a **Fire TV-style keyboard with live autocomplete suggestions and phone QR typing** directly into Kodi—**no sideloaded APK required**. Works on **Fire TV, Google TV, Android TV, Nvidia Shield, Windows, macOS, Linux, and Raspberry Pi**.

## Features
- **Built-in Fire TV-Style Keyboard**: Automatically replaces Kodi's default virtual keyboard with a clean, full-screen dark Fire TV 10-column key grid (`1`–`0`, `a`–`z`) across all Kodi addons and skins.
- **Live Autocomplete Suggestions**: Fetches instant search suggestions as you type (press **Up** from the top row and click any suggestion pill to search immediately).
- **On-Key Remote Shortcuts**:
  - `► Search` / **Play/Pause (`▶‖`)** — Submit search
  - `« Delete` / **Rewind (`⏪`)** — Backspace
  - `» Space` / **Fast-Forward (`⏩`)** — Insert space
  - `≡ aA` / **Menu (`☰`)** — Toggle lowercase / UPPERCASE
  - `← Cancel` / **Back (`↩`)** — Cancel & close
  - **D-pad, Number Keys, & USB/Bluetooth Keyboards** — Full support
- **Phone QR Code ("Scan to Type / Speak")**: Displays a QR code beside the keyboard. Scan it with your phone to type or use your phone's voice dictation—Kodi submits and closes the keyboard automatically.

---

## Quick Install (Fire TV / Google TV / Any Kodi Device)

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

## Building & Testing from Source
- **Run Tests:** `python3 test_addon.py`
- **Build Kodi Addon ZIP:** `python3 build_kodi_zip.py`
