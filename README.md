# Fire TV Native Input & QR Keyboard for Kodi

Bring the **exact Fire TV native input experience** into Kodi automatically whenever any Kodi search box or keyboard opens:

- **Fire TV Native Keyboard & Remote Keys**: Uses a real Android `EditText` overlay so Fire TV's native keyboard, D-pad, Select, Back, and media keys work natively.
- **Alexa / Voice Remote Dictation**: Hold the Microphone button on your Fire TV remote to dictate directly into Kodi search boxes.
- **Fire TV Mobile App Integration**: Automatically triggers the Fire TV mobile app's phone keyboard prompt.
- **Fire TV-Style QR Code ("Scan to Type/Speak")**: Displays a QR code right beside the input box. Scanning it with your phone opens a local mobile page where you can type, use your phone's voice dictation, or tap quick remote keys — and the TV overlay closes automatically when you submit!
- **Works Across All Kodi Addons**: Runs as a lightweight Kodi background service (`service.firetv.input`) that watches `Window.IsVisible(virtualkeyboard)` and injects submitted text via Kodi's JSON-RPC `Input.SendText`.

---

## Quick Install on Fire TV

### Step 1: Install the Kodi Addon (Public Kodi-Box Repository)
1. Open **Kodi → Settings → File Manager → Add Source**
2. Enter **`https://kodi-box.github.io/`** and name it `kodi-box`
3. Go to **Add-ons → Install from zip file** → select `kodi-box` → install **`repository.kodibox-1.0.0.zip`**
4. Go to **Install from repository → Kodi-Box Repository → Services** → install **Fire TV Native Input & QR Keyboard**

### Step 2: Install the Fire TV Native Helper APK
Kodi only renders an OpenGL keyboard, so this tiny helper APK gives Kodi access to Fire TV's native Android keyboard and Alexa voice dictation.

#### Option A — Fire TV "Downloader" App (No PC Required)
1. On Fire TV: **Settings → My Fire TV → Developer Options → Install unknown apps** → enable **Downloader**
2. Open **Downloader** and enter:
   ```
   https://github.com/kodi-box/kodi-firetv-input/releases/download/v1.0.4/firetv-kodi-input-helper-v1.0.4.apk
   ```
3. Select **Go** → **Install** → **Done** *(you don't need to open the helper app — Kodi launches it automatically whenever a search box opens)*

#### Option B — ADB from Mac / Windows / Linux
```bash
adb connect <FIRETV_IP>:5555
curl -LO https://github.com/kodi-box/kodi-firetv-input/releases/download/v1.0.4/firetv-kodi-input-helper-v1.0.4.apk
adb install -r firetv-kodi-input-helper-v1.0.4.apk
```

> **Optional (No APK):** In Kodi addon settings, switch **Input Mode** to **QR Code Overlay Only** to type/speak from your phone without sideloading the APK.

---

## Settings (in Kodi)
Open **Settings → Add-ons → My add-ons → Services → Fire TV Native Input & QR Keyboard → Configure**:
- **Enable automatic keyboard interception** (default: On)
- **Input Mode**: `Fire TV Native Helper + QR Code` or `QR Code Overlay Only`
- **Show QR code inside Fire TV Native Helper** (default: Off)
- **Close Kodi keyboard when Back is pressed** (default: On)
- **Local Web Server Port** (default: `8765`)

---

## Building from Source
- **Kodi Addon ZIP:** `python3 build_kodi_zip.py`
- **Fire TV Helper APK:** `cd android-helper && gradle assembleDebug` (or trigger `.github/workflows/build-apk.yml` in GitHub Actions)
