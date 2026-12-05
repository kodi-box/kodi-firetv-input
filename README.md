# Fire TV Native Input & QR Keyboard for Kodi

Bring the **exact Fire TV native input experience** into Kodi automatically whenever any Kodi search box or keyboard opens:

- **Fire TV Native Keyboard & Remote Keys**: Uses a real Android `EditText` overlay so Fire TV's native keyboard, D-pad, Select, Back, and media keys work natively.
- **Alexa / Voice Remote Dictation**: Hold the Microphone button on your Fire TV remote to dictate directly into Kodi search boxes.
- **Fire TV Mobile App Integration**: Automatically triggers the Fire TV mobile app's phone keyboard prompt.
- **Fire TV-Style QR Code ("Scan to Type/Speak")**: Displays a QR code right beside the input box. Scanning it with your phone opens a local mobile page where you can type, use your phone's voice dictation, or tap quick remote keys — and the TV overlay closes automatically when you submit!
- **Works Across All Kodi Addons**: Runs as a lightweight Kodi background service (`service.firetv.input`) that watches `Window.IsVisible(virtualkeyboard)` and injects submitted text via Kodi's JSON-RPC `Input.SendText`.

---

## Architecture

1. **`service.firetv.input/` (Kodi Service Addon)**
   - Detects when Kodi's virtual keyboard opens.
   - Hosts a local HTTP server (default port `8765`) for the QR phone keyboard UI and helper callback.
   - Launches the Fire TV Android helper (`com.kodi.firetvinput`) via `StartAndroidActivity` with a `kodiinput://open?...` URI.
   - Includes a **QR-Only fallback mode** (no APK required) that renders a crisp QR code directly inside Kodi.

2. **`android-helper/` (Tiny Fire TV Helper APK)**
   - Zero-dependency Kotlin + Android SDK app (`minSdk 22`, Fire OS 5/6/7/8 compatible).
   - Translucent dark Fire TV overlay with a native `EditText`, remote-focused action buttons, and a pure-Kotlin QR code side panel.
   - Polls Kodi's `/status` endpoint on `127.0.0.1` so submitting from your phone via QR code closes the TV overlay automatically.

---

## Installation

### Step 1: Install the Kodi Addon
1. Build (or use the pre-built) ZIP:
   ```bash
   python3 build_kodi_zip.py
   ```
   This creates `dist/service.firetv.input-1.0.0.zip`.
2. Copy `dist/service.firetv.input-1.0.0.zip` to your Fire TV (e.g., via ADB):
   ```bash
   adb connect <FIRETV_IP>:5555
   adb push dist/service.firetv.input-1.0.0.zip /sdcard/Download/
   ```
3. In Kodi: **Settings → Add-ons → Install from zip file** → select `/sdcard/Download/service.firetv.input-1.0.0.zip`.

> **Note:** Even before installing the Android Helper APK, you can switch the addon setting **Input Mode** to **QR Code Overlay Only** to use phone typing/voice via QR code immediately.

### Step 2: Build & Sideload the Fire TV Android Helper APK
For the full native Fire TV keyboard + Alexa voice dictation + remote key experience:

**Option A — Build locally (requires Android SDK + Gradle):**
```bash
cd android-helper
gradle assembleDebug
```
The APK will be at `android-helper/app/build/outputs/apk/debug/app-debug.apk`.

**Option B — Build via GitHub Actions (no local Android Studio needed):**
Push this folder to a GitHub repo and run the **Build Fire TV Helper APK** workflow (`.github/workflows/build-apk.yml`), then download the `firetv-kodi-input-helper-apk` artifact.

**Install on Fire TV via ADB:**
```bash
adb connect <FIRETV_IP>:5555
adb install -r android-helper/app/build/outputs/apk/debug/app-debug.apk
```

---

## Settings (in Kodi)
Open **Settings → Add-ons → My add-ons → Services → Fire TV Native Input & QR Keyboard → Configure**:
- **Enable automatic keyboard interception** (default: On)
- **Input Mode**: `Fire TV Native Helper + QR Code` or `QR Code Overlay Only`
- **Show QR code inside Fire TV Native Helper** (default: On)
- **Close Kodi keyboard when Back is pressed** (default: On)
- **Local Web Server Port** (default: `8765`)
