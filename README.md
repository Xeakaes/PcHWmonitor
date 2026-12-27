<div align="center">

# PC HW Monitor

**Your PC, on your phone.** Real-time CPU, GPU, RAM, disk, network, fan and FPS stats streamed to your Android device over local Wi-Fi.

<a href="https://github.com/Xeakaes/PcHWmonitor/actions/workflows/codeql.yml" target="_blank">
  <img src="https://github.com/Xeakaes/PcHWmonitor/actions/workflows/codeql.yml/badge.svg" alt="CodeQL Status">
</a>
<a href="https://alternativeto.net/software/pc-hw-monitor/about/" target="_blank">
  <img src="https://img.shields.io/badge/AlternativeTo-Listed-blue" alt="AlternativesTo Page">
</a>
<a href="https://xeakaes.github.io/PcHWmonitor/" target="_blank">
  <img src="https://img.shields.io/badge/Website-Visit-brightgreen" alt="Project Website">
</a>
<a href="https://androidweekly.net/issues/issue-739" target="_blank">
  <img src="https://androidweekly.net/issues/issue-739/badge"
       alt="Featured in androidweekly.net Issue #739">
</a>
<a href="https://play.google.com/store/apps/details?id=com.Obscrum.pchwmonitor" target="_blank">
  <img src="https://play.google.com/intl/en_us/badges/static/images/badges/en_badge_web_generic.png" alt="Get it on Google Play" height="60">
</a>
<a href="https://f-droid.org/packages/com.Obscrum.pchwmonitor/" target="_blank">
  <img src="https://f-droid.org/badge/get-it-on.png" alt="Get it on F-Droid" height="60">
</a>

<p>
  <img src="docs/images/hero_left.jpg" width="216" alt="PC HW Monitor RAM and Disk cards">
  <img src="docs/images/main_ember.jpg" width="264" alt="PC HW Monitor CPU and GPU dashboard">
  <img src="docs/images/hero_right.jpg" width="216" alt="PC HW Monitor Settings">
</p>

<p>
  <a href="https://github.com/Xeakaes/PcHWmonitor/releases"><strong>Download</strong></a> ·
  <a href="#english">English</a> ·
  <a href="#turkce">Türkçe</a>
</p>

</div>

---

<sup><strong>License:</strong> [AGPL-3.0](LICENSE) — the Windows EXE bundles
[LibreHardwareMonitor](https://github.com/LibreHardwareMonitor/LibreHardwareMonitor)
(`LibreHardwareMonitorLib.dll`), also AGPL-3.0, plus
[cloudflared](https://github.com/cloudflare/cloudflared) (Apache-2.0) and
[PresentMon](https://github.com/GameTechDev/PresentMon) (MIT).
<strong>Support:</strong> [Patreon](https://www.patreon.com/cw/Obscrum) · [Buy Me a Coffee](https://buymeacoffee.com/Obscrum)</sup>

<a id="english"></a>
## English

### 1. Features

- **Android** (Kotlin, Jetpack Compose, Material 3):
   - CPU / GPU / iGPU / RAM cards — temperatures, usage, clock speeds, power, VRAM/RAM, core loads
   - Disk, Network, Fan, and FPS cards — disk usage & throughput, net up/down, fan RPM, game FPS with 1% low
   - Live charts, configurable chart window (30s / 60s / 300s), 1-hour history (Room DB), custom logo
   - **9 color palettes** (Default, Ocean, Ember, Forest, Black & Gold, Material You, Midnight, Sunset, Arctic) — light/dark variants, two-tone swatch picker, applies instantly from Settings
   - **Simplified settings**: two-tone palette swatches (primary/accent split), segmented theme picker, and a battery hint for background connect
   - **Dashboard edit mode**: reorder cards, hide/unhide cards, pin cards to the first screen, and toggle each card between half/full width
   - **Landscape mode: compact scroll-free grid on one screen**, with the nav bar auto-hiding and reappearing on tap; tablets get a wider multi-column layout
   - **Custom Background**: set any image as app background; Material You palette auto-extracted via Palette API for full theme override
   - **Glassmorphism cards**: semi-transparent card surfaces with blurred background image behind (toggleable)
   - **Multi-PC support**: connect to multiple PCs simultaneously, switch between them via tabs on the dashboard
   - **TLS/SSL**: optional encrypted WebSocket connections (`wss://`) with self-signed cert trust dialog
   - **Notification**: persistent notification shows active server's hardware stats; title reflects the active PC name
   - 15 languages (selectable in Settings)
- **Flexible connection setup**: tap **Scan QR code** on the Servers screen — the server tray displays a QR code that fills IP, port and token on the phone with a single scan — or tap **Add manually** to enter the IP + port + access token yourself
- **Windows EXE** (single file): zero-install hardware reading via an embedded `LibreHardwareMonitorLib.dll`; FastAPI + WebSocket streams data to your phone. The EXE also embeds `cloudflared` (tunnels work out of the box) and `PresentMon64.exe` for FPS. No PC hardware? `--simulate` mode generates realistic fake data. Disk/Network stats come from `psutil` (see Building the EXE).
- **Server SSL/TLS**: optional `--ssl-cert`/`--ssl-key` flags for encrypted connections; `--ssl-cert auto` generates a self-signed certificate automatically

### 2. Screenshots

| | |
|---|---|
| ![Dashboard (dark)](docs/images/main_ember.jpg) | ![Dashboard (light)](docs/images/main_light.jpg) |
| ![Dashboard (landscape)](docs/images/main_landscape.jpg) | ![Settings](docs/images/settings_light.jpg) |

### 3. Download

- **Android:** [Google Play](https://play.google.com/store/apps/details?id=com.Obscrum.pchwmonitor) · [F-Droid](https://f-droid.org/packages/com.Obscrum.pchwmonitor/) · [GitHub Releases](https://github.com/Xeakaes/PcHWmonitor/releases) — latest APK.
- **Windows:** `PcHwMonitor.exe` — single-file server. Release builds are produced by CI on every tag (cloudflared, LibreHardwareMonitor and PresentMon embedded); rebuild locally with `build_exe.bat` (see Getting Started).

### 4. Architecture

```
Windows PC(s)
  PcHwMonitor.exe (port 8765)
    ├─ default: embedded LibreHardwareMonitorLib (in-process reading, --uac-admin manifest)
    ├─ or: LibreHardwareMonitor Remote Web Server (8085) → --source http
    │ WebSocket ws://<pc-ip>:8765/ws  (or wss:// with --ssl-cert)
    │ CPU/GPU/RAM/igpu from LHM; Disk/Network from psutil; FPS from PresentMon64
    │
    ├─ Optional: Cloudflare Tunnel → persistent URL (e.g. https://abc123.trycloudflare.com)
    │   Enables remote access without port forwarding or firewall changes
    │
Android app (same Wi-Fi or internet via Cloudflare Tunnel)
  └─ Multi-PC: connect to multiple servers, switch via dashboard tabs
     TLS: wss:// with self-signed cert trust dialog
```

The Android app only talks to the server; it never touches LibreHardwareMonitor directly.

### 5. Getting Started

#### Windows EXE (recommended)

1. Run `dist\PcHwMonitor.exe`, accept the UAC prompt (admin rights are needed for CPU temperature). If Windows shows a SmartScreen warning, click **More info**, then **Run anyway** — no installation is needed. The console prints an **access token**, and the tray menu can display it again (Info) or show a **QR code** (Show QR).
2. On your phone, open the **Settings** tab and tap **Fill via QR** to scan the code — IP, port and token fill automatically; or enter them manually (IP e.g. `192.168.1.50`, port `8765`) and press **Connect**.
3. The EXE sits in the system tray (next to the clock); its menu offers **Show QR**, **Copy connection info**, **Info**, a tunnel submenu (start/stop a quick or named tunnel, copy/show the URL, Cloudflare login, auto-start) and **Exit**, which shuts the server down. The phone shows "Bağlantı yok" (No connection) when it is offline.

To rebuild, run `build_exe.bat` at the project root on Windows (needs pythonnet + pyinstaller; it copies the DLLs into `server\vendor` and bundles them). In packaged mode, errors are logged to `dist\pchw.log`.

`psutil` (used for Disk and Network sensors) is listed in `server/requirements.txt`. Packaged FPS support additionally requires `server/presentmon/PresentMon64.exe`; `build_exe.bat` bundles it into the EXE when present and disables FPS otherwise. `cloudflared.exe` is downloaded into `server\vendor` automatically at build time when missing.

#### Server Setup (development)

**Windows (real data):**

```bash
cd server
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt -r requirements-dev.txt   # pythonnet via requirements-dev
.venv\Scripts\python main.py
```

Options: `--port <8765>` · `--source <auto|http|lib>` · `--lhm-url <http://127.0.0.1:8085/data.json>` · `--interval <ms>` · `--simulate` · `--fps-process <name>` · `--token <key>` · `--ssl-cert <file|auto>` · `--ssl-key <file>` · `--tunnel <quick|name>` · `--tunnel-hostname <host>`

- `--source auto` (default): uses the embedded DLL if present (`lib`), falls back to the LHM web server.
- `--source lib`: reads `LibreHardwareMonitorLib.dll` in-process (DLL path can be set via the `LHMDIR` env var).
- `--source http`: reads the JSON API of an external LibreHardwareMonitor (Options → Remote Web Server, port 8085).
- `--fps-process <name>`: targets a specific process for frame capture (e.g. `--fps-process game.exe`). Omit it (or pass empty) and PresentMon auto-follows the active fullscreen process. Requires `server/presentmon/PresentMon64.exe`; if missing, FPS is disabled and `fps` comes back as `null`.

**Simulation mode (for testing, any OS):**

```bash
cd server
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python main.py --simulate --port 8765
```

**Verify the server:**

```bash
curl http://localhost:8765/health          # {"ok":true}
.venv/bin/python smoke_test.py             # verifies welcome + 3 status messages
.venv/bin/python -m pytest tests -v        # 142 server tests
```

#### Linux server

**Packaged binary:** download `PcHwMonitor` from [GitHub Releases](https://github.com/Xeakaes/PcHWmonitor/releases) — CI attaches `dist/PcHwMonitor` on every `v*` tag (the release asset is `PcHwMonitor`, not `PcHwMonitor-linux-x86_64`):

```bash
chmod +x PcHwMonitor
./PcHwMonitor --port 8765
```

**From source:**

```bash
cd server
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python main.py
```

**First run.** The console prints an **access token** (also saved to `~/.config/pchwmonitor/token`):

```
--------------------------------------------------
  ACCESS TOKEN: <token>
  Enter this in the Android app's Access Key field
--------------------------------------------------
```

On your phone, tap **Fill via QR** and scan the tray QR, or enter IP (e.g. `192.168.1.50`), port `8765` and the token, then **Connect**.

**Tray / QR.** The frozen Linux build opens the tray on desktop sessions and keeps the Windows-style menu (**Show QR**, **Copy connection info**, **Info**, tunnel controls). It falls back to headless automatically over SSH or when no display is available. Headless startup prints an ASCII QR for immediate phone pairing plus the access token. Debian/Ubuntu users can install `pchwmonitor_1.7_amd64.deb`; it provides a normal double-clickable GUI app and keeps the tray-first launch behavior.

With the tray available, its menu shows the QR code. Without it, confirm the server with:

```bash
python main.py status   # source=linux port=8765 tunnel=off
python main.py stop
python main.py tunnel on|off   # quick tunnel (needs cloudflared)
```

Control subcommands are POSIX-only; on Windows they print "use the tray".

**Sensors.** `--source auto` (default) on Linux uses the native `linux` source: CPU/RAM/disk/net from `psutil`, temperatures and fans from `/sys/class/hwmon`, and NVIDIA GPU via `nvidia-smi` when installed (optional). It never touches LibreHardwareMonitor. **FPS is Windows-only** (PresentMon); on Linux `fps` is `null`.

**cloudflared.** A system `cloudflared` found on `PATH` (`shutil.which`) works, or place it next to the executable / in `server/vendor`. Tunnel flags: `--tunnel quick | --tunnel <name> --tunnel-hostname <host>`.

**TLS.** `--ssl-cert auto` generates a self-signed certificate on Linux as well.

#### Android Setup

```bash
./gradlew :app:assembleDebug
adb install app/build/outputs/apk/debug/app-debug.apk
```

Tests: `./gradlew :app:testDebugUnitTest` (188 unit tests)

**Something not working?** Report it on the [GitHub Issues](https://github.com/Xeakaes/PcHWmonitor/issues) page.

### 5b. Remote Access via Cloudflare Tunnel

By default, PC HW Monitor works on your local Wi-Fi network only. If you want to access your PC's stats from outside your home network (e.g. from work, while traveling), you can use a **Cloudflare Tunnel** — a free, secure way to expose your server to the internet without opening ports on your router.

#### Why Cloudflare Tunnel?

- **No port forwarding**: your router's firewall stays closed
- **No static IP needed**: works even if your ISP gives you a dynamic IP
- **Encrypted**: traffic goes through Cloudflare's edge network (HTTPS/WSS)
- **Persistent URL**: unlike Quick Tunnels, a Named Tunnel gives you the same URL every time
- **Free**: Cloudflare's free tier supports unlimited tunnels

#### How it works

1. The server runs `cloudflared` as a sidecar process
2. `cloudflared` connects to Cloudflare's edge network
3. Cloudflare assigns a persistent URL (e.g. `https://abc123.trycloudflare.com`)
4. The Android app connects to this URL instead of the local IP
5. Traffic flows: Android → Cloudflare Edge → your PC

#### Setup (one-time, ~5 minutes)

**Step 1: Install cloudflared**

Nothing to do on v1.6.1+ — the EXE embeds `cloudflared` automatically (downloaded at build time). For manual setups or older builds, download it from https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/ and place `cloudflared.exe` next to `PcHwMonitor.exe`.

**Step 2: Authenticate with Cloudflare**

```bash
cloudflared tunnel login
```

This opens a browser. Log in to your Cloudflare account and authorize.

**Step 3: Run the server with a named tunnel**

```bash
PcHwMonitor.exe --tunnel pc-monitor --tunnel-hostname stats.example.com
```

The server will:
1. Start the WebSocket server on port 8765
2. Create the tunnel (id, ingress config and DNS route) automatically on first run — no manual `cloudflared tunnel create`
3. Start `cloudflared` as a child process and print the tunnel URL in the console

Flags:

- `--tunnel quick` — temporary trycloudflare URL, no login or domain needed
- `--tunnel <name>` — named tunnel with a persistent URL (requires `cloudflared tunnel login` first; the cert lives at `~/.cloudflared/cert.pem`)
- `--tunnel-hostname <host>` — public hostname for the named tunnel; falls back to the hostname saved in the config

Tunnel state (tunnel id, hostname, auto-start flag) persists in `%APPDATA%\PcHwMonitor\tunnel.json` on Windows or `~/.config/pchwmonitor/tunnel.json` elsewhere, so a named tunnel keeps the same URL across restarts.

**Step 4: Connect from the app**

In the Android app's Settings:
1. Add a new server
2. Scan the tray QR code (**Show QR**), or paste the hostname into the **Cloudflare Tunnel URL** field — the app sets TLS automatically for hostnames
3. Enter your access token
4. Tap **Connect**

#### Tunnel menu in the tray

The tray's tunnel submenu manages tunnels without a console:

- **Start Quick Tunnel** — temporary URL, no Cloudflare account needed
- **Start Named Tunnel...** — prompts for the tunnel name and the public hostname (the saved hostname is reused when it matches)
- **Stop Tunnel**
- **Copy Tunnel URL** / **Show Tunnel URL**
- **Cloudflare Login** — runs `cloudflared tunnel login` for you
- **Auto-start named tunnel** — reconnects the last named tunnel in the background every time the tray starts

Named tunnels started from the menu get their ingress and DNS route set up automatically and persist across restarts.

#### Quick Tunnel (no account required)

For a temporary tunnel without any Cloudflare account:

```bash
python server/cli.py --tunnel quick --port 8080
```

This generates a random trycloudflare URL that expires when you stop the process. Good for testing, not for daily use.

#### Troubleshooting

| Problem | Solution |
|---|---|
| Tunnel URL not appearing | v1.6.1+ embeds cloudflared automatically; on older builds make sure `cloudflared.exe` is in the same folder as `PcHwMonitor.exe` |
| Connection refused | Check that the server is running on port 8765 before starting the tunnel |
| SSL errors | The tunnel uses its own certificate; the app turns TLS on for hostnames — trust the cert dialog on first connect |

### 6. WebSocket Protocol

One `status` message per second from server to client; `welcome` comes first on connect:

```json
{"type":"welcome","intervalMs":1000,"serverName":"DESKTOP-ABC","source":"lhm-lib","pcName":"DESKTOP-ABC"}

 {"type":"status","timestamp":1754150000,
  "cpu":{"name":"...","usagePct":34.5,"tempC":61.2,"clockMhz":5100,"powerW":125,"loads":[12,45,33]},
  "gpu":{"name":"...","usagePct":78.3,"tempC":71.4,"hotspotC":84.1,"vramUsedMb":6112,"vramTotalMb":12288,
         "coreClockMhz":2745,"memClockMhz":10500,"powerW":182},
  "igpu":{"name":"Intel(R) UHD Graphics","usagePct":5.2,"tempC":null,"hotspotC":null,
          "vramUsedMb":null,"vramTotalMb":null,"coreClockMhz":300,"memClockMhz":null,
          "powerW":null},
  "ram":{"usedGb":11.2,"totalGb":32,"usagePct":35,"clockMhz":3600},
  "disk":{"usagePct":40.3,"readMbPerSec":142.7,"writeMbPerSec":18.3},
  "net":{"downloadMbPerSec":8.1,"uploadMbPerSec":1.6},
  "fans":[{"label":"CPU Fan","rpm":2150},{"label":"GPU Fan","rpm":1900}],
  "fps":{"name":"Counter-Strike 2","current":142.3,"avg":138.7,"onePercentLow":97}}

{"type":"status","timestamp":1754150001,
  "cpu":{"name":"...","usagePct":56.2,"tempC":63.0,"clockMhz":5050,"powerW":118,"loads":[22,61,40]},
  "gpu":{"name":"...","usagePct":65.1,"tempC":72.8,"hotspotC":85.3,"vramUsedMb":6890,"vramTotalMb":12288,
         "coreClockMhz":2685,"memClockMhz":10500,"powerW":164},
  "igpu":{"name":"Intel(R) UHD Graphics","usagePct":8.7,"tempC":null,"hotspotC":null,
          "vramUsedMb":null,"vramTotalMb":null,"coreClockMhz":350,"memClockMhz":null,
          "powerW":null},
  "ram":{"usedGb":14.8,"totalGb":32,"usagePct":46.3,"clockMhz":3600},
  "disk":{"usagePct":87.1,"readMbPerSec":124.5,"writeMbPerSec":82.0},
  "net":{"downloadMbPerSec":21.4,"uploadMbPerSec":3.2},
  "fans":[{"label":"CPU Fan","rpm":1350},{"label":"Case Fan","rpm":920}],
  "fps":{"name":"game.exe","current":112.4,"avg":108.7,"onePercentLow":74.3}}
 ```

Missing sensors arrive as `null` (the UI shows "—"). Disk/Network/Fans/FPS fields are `null` (and their dashboard cards are hidden) when the server reports an old payload without them; this keeps the phone app compatible with older server builds. If the server cannot reach the hardware it broadcasts `"available": false` plus an `error`.

- **FPS card:** real-time frame capture via embedded `PresentMon64.exe` (built by `build_exe.bat`). The card shows current FPS, 30s average and 1% low (P99 frame time); tap a card for the min/avg/max summary. `--fps-process <name>` targets a game, or leave it empty to auto-follow the active fullscreen process. FPS is `null` if PresentMon is missing.

### 7. Troubleshooting

| Problem | Solution |
|---|---|
| "Bağlantı yok" (no connection) | Make sure both devices are on the same Wi-Fi; open port 8765 (TCP) in the Windows firewall. |
| `available:false` (EXE) | Check `dist\pchw.log`; verify the DLLs in `server\vendor` are intact. |
| `available:false` (`--source http`) | Is LHM running with Remote Web Server enabled? Is `--lhm-url` correct? |
| CPU temperature "—" | Run the EXE as administrator (required by the manifest). |
| Unknown IP | Run `ipconfig` (Windows) / `ip a` (Linux) on the PC. |

### 8. FAQ

**Does it work over the internet?**
Yes! v1.6 adds optional remote access via Cloudflare Tunnel. By default, both devices must be on the same Wi-Fi. With a Cloudflare Tunnel, you can access your PC from anywhere — no port forwarding, no static IP needed. See [Remote Access via Cloudflare Tunnel](#5b-remote-access-via-cloudflare-tunnel).

**Why does the Windows EXE need administrator rights?**
Reading CPU temperature requires hardware access that Windows only grants to elevated processes (UAC). Accept the prompt once when starting.

**Can I try it without a PC?**
Yes. The server has a `--simulate` mode that generates realistic fake data — works on any OS, ideal for testing.

**Can I connect to multiple PCs?**
Yes. v1.6 adds multi-PC support — add multiple servers in Settings, then switch between them via tabs on the dashboard. Each PC gets its own history and connection.

**Is the connection encrypted?**
Optional. v1.6 adds TLS/SSL support — run the server with `--ssl-cert auto` for a self-signed certificate, or use a Cloudflare Tunnel which provides HTTPS automatically.

**Which languages does the app support?**
15 languages, selectable in Settings.

**Is it free?**
Yes, AGPL-3.0. Development is supported by Patreon patrons and Buy Me a Coffee supporters.

### 9. License

[GNU AGPL v3](LICENSE) (GNU Affero General Public License, version 3).

- The Windows EXE bundles [LibreHardwareMonitor](https://github.com/LibreHardwareMonitor/LibreHardwareMonitor) (`LibreHardwareMonitorLib.dll`), also AGPL-3.0. When distributing the EXE, the corresponding source and license must be made available (see section 13 of the AGPL). It also bundles [cloudflared](https://github.com/cloudflare/cloudflared) (Apache-2.0) and [PresentMon](https://github.com/GameTechDev/PresentMon) (MIT).
- The Android app and server source code are licensed under AGPL-3.0.

---


<a id="turkce"></a>
## Türkçe

### 1. Özellikler

- **Android** (Kotlin, Jetpack Compose, Material 3):
   - CPU / GPU / iGPU / RAM kartları — sıcaklık, kullanım, saat hızları, güç, VRAM/RAM, çekirdek yükleri
   - Disk, Ağ, Fan ve FPS kartları — disk kullanımı ve aktarım, ağ gönderim/alan, fan RPM, oyun FPS'yi ve 1% düşük değeri (1% low)
   - Canlı grafikler, grafik penceresi (30s / 60s / 300s), 1 saatlik geçmiş (Room DB), özel logo
   - **9 renk paleti** (Default, Ocean, Ember, Forest, Black & Gold, Material You, Midnight, Sunset, Arctic) — açık/koyu varyantlarla, iki renkli daire seçiciyle, ayarlardan anında uygulanır
   - **Sadeleştirilmiş ayarlar**: iki renkli palet daireleri (primary/accent ayrımı), segmentli tema seçici ve arka plan bağlantısı için pil ipucu
   - **Dashboard düzenleme modu**: kartları yeniden sırala, gizle/göster, ilk ekranda sabitle (pin) ve her kartı yarım/tam genişlik arasında değiştir
   - **Yatay modda (landscape) kompakt, kaydırmasız ızgara** — nav bar otomatik gizlenir, dokununca tekrar görünür; tabletlerde daha geniş çok sütunlu düzen
   - 15 dil (ayarlardan seçilebilir)
- **Esnek bağlantı kurulumu**: Sunucular ekranında **QR kodu tara**'ya dokunun — sunucu tepsisindeki QR kodu IP, port ve anahtarı tek okutmayla telefona doldurur — ya da **Elle ekle** ile IP + port + erişim anahtarını kendiniz girin
- **Windows EXE** (tek dosya): Gömülü `LibreHardwareMonitorLib.dll` ile sıfır kurulum veri okuma; FastAPI + WebSocket ile telefona yayın. EXE ayrıca `cloudflared` (tunnel'lar kutudan çıkar çıkmaz çalışır) ve FPS için `PresentMon64.exe` paketler. PC yoksa `--simulate` modu sahte ama gerçekçi veri üretir. Disk/Ağ sensörleri `psutil` ile okunur (bkz. Derleme).

### 2. Ekran Görüntüleri

| | |
|---|---|
| ![Dashboard (koyu)](docs/images/main_ember.jpg) | ![Dashboard (açık)](docs/images/main_light.jpg) |
| ![Dashboard (yatay)](docs/images/main_landscape.jpg) | ![Ayarlar](docs/images/settings_light.jpg) |

### 3. İndirme

- **Android:** [Google Play](https://play.google.com/store/apps/details?id=com.Obscrum.pchwmonitor) · [F-Droid](https://f-droid.org/packages/com.Obscrum.pchwmonitor/) · [GitHub Releases](https://github.com/Xeakaes/PcHWmonitor/releases) — en güncel APK.
- **Windows:** `PcHwMonitor.exe` — tek dosyalık sunucu. Release sürümleri her tag'da CI tarafından üretilir (cloudflared, LibreHardwareMonitor ve PresentMon gömülü); lokalde `build_exe.bat` ile yeniden derleyebilirsin (bkz. Başlarken).

### 4. Mimari

```
Windows PC
  PcHwMonitor.exe (port 8765)
    ├─ varsayılan: gömülü LibreHardwareMonitorLib (işlem içi okuma, --uac-admin manifest)
    └─ veya: LibreHardwareMonitor Remote Web Server (8085) → --source http
        │ WebSocket ws://<pc-ip>:8765/ws  (her 1 sn status mesajı)
        │ CPU/GPU/RAM/igpu LHM'den; Disk/Ağ psutil'den; FPS PresentMon64'ten
Android uygulaması (aynı Wi-Fi)
```

Android yalnızca sunucuyla konuşur; LibreHardwareMonitor ile doğrudan teması yoktur.

### 5. Başlarken

#### Windows EXE (önerilen yol)

1. `dist\PcHwMonitor.exe`'yi çalıştır, UAC istemini onayla (CPU sıcaklığı için yönetici gerekir). Windows bir SmartScreen uyarısı gösterirse: **Daha fazla bilgi**, ardından **Yine de çalıştır** — kurulum gerekmez. Konsol bir **erişim anahtarı** yazdırır; tepsi menüsünden tekrar görebilirsin (Info) veya **QR kod** görüntüleyebilirsin (Show QR).
2. Telefonda **Ayarlar** sekmesini aç, **QR ile doldur**'a dokunup kodu okut — IP, port ve token otomatik dolar; ya da elle gir (IP örn. `192.168.1.50`, port `8765`) ve **Bağlan**'a bas.
3. EXE sistem tepsisinde (saatin yanı) simge olarak durur; menüsünde **Show QR**, **Copy connection info**, **Info**, tunnel alt menüsü (quick veya named tunnel başlat/durdur, URL kopyala/göster, Cloudflare girişi, otomatik başlatma) ve sunucuyu kapatan **Exit** bulunur. İşlem yokken telefonda "Bağlantı yok" görünür.

Yeniden derlemek için Windows'ta proje kökünde `build_exe.bat` (pythonnet + pyinstaller gerektirir; DLL'leri `server\vendor` içine kopyalar ve paketler). Paketli modda hata logu `dist\pchw.log` dosyasına yazılır.

`psutil` (Disk ve Ağ sensörleri için) `server/requirements.txt`'de listelenir. Paketli FPS desteği ayrıca `server/presentmon/PresentMon64.exe` gerektirir; `build_exe.bat` bulursa EXE'ye paketler, yoksa FPS devre dışı kalır. `cloudflared.exe` derleme sırasında eksikse otomatik olarak `server\vendor` içine indirilir.

#### Sunucu Kurulumu (geliştirme)

**Windows (gerçek veri):**

```bash
cd server
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt -r requirements-dev.txt   # pythonnet için requirements-dev
.venv\Scripts\python main.py
```

Seçenekler: `--port <8765>` · `--source <auto|http|lib>` · `--lhm-url <http://127.0.0.1:8085/data.json>` · `--interval <ms>` · `--simulate` · `--fps-process <name>` · `--token <anahtar>` · `--ssl-cert <dosya|auto>` · `--ssl-key <dosya>` · `--tunnel <quick|name>` · `--tunnel-hostname <host>`

- `--source auto` (varsayılan): gömülü DLL varsa `lib`, yoksa LHM web sunucusuna düşer.
- `--source lib`: `LibreHardwareMonitorLib.dll`'yi süreç içinde okur (DLL yolu `LHMDIR` env değişkeniyle verilebilir).
- `--source http`: harici LibreHardwareMonitor'un JSON API'sini okur (Options → Remote Web Server, port 8085).
- `--fps-process <name>`: kare yakalama için belirli bir sürece hedefler (örn. `--fps-process game.exe`). Boş bırakılırsa veya verilmezse PresentMon aktif tam ekran süreci takip eder. `server/presentmon/PresentMon64.exe` gerektirir; eksikse FPS devre dışıdır ve `fps` `null` gelir.

**Simülasyon modu (test için, herhangi bir OS):**

```bash
cd server
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python main.py --simulate --port 8765
```

**Sunucuyu doğrula:**

```bash
curl http://localhost:8765/health          # {"ok":true}
.venv/bin/python smoke_test.py             # welcome + 3 status mesajı doğrular
.venv/bin/python -m pytest tests -v        # 142 sunucu testi
```

#### Linux sunucu

**Paketli ikili dosya:** [GitHub Releases](https://github.com/Xeakaes/PcHWmonitor/releases) sayfasından `PcHwMonitor`'ü indirin — CI her `v*` tag'inde `dist/PcHwMonitor`'yi ekler (yayın varlığı `PcHwMonitor`dır, `PcHwMonitor-linux-x86_64` değildir):

```bash
chmod +x PcHwMonitor
./PcHwMonitor --port 8765
```

**Kaynaktan çalıştırma:**

```bash
cd server
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python main.py
```

**İlk çalıştırma.** Konsol bir **erişim anahtarı** yazdırır (ayrıca `~/.config/pchwmonitor/token` dosyasına kaydedilir):

```
--------------------------------------------------
  ERIŞİM ANAHTARI: <token>
  Bunu Android uygulamasının Erişim Anahtarı alanına girin
--------------------------------------------------
```

Telefonda **QR ile doldur**'a dokunup tepsideki QR kodunu okutun, ya da IP (örn. `192.168.1.50`), port `8765` ve token'ı girip **Bağlan**'a basın.

**Tepsi / QR.** Dondurulmuş Linux derlemesi masaüstü oturumunda tepsi simgesini açar ve Windows'taki menüyle aynı işlevleri verir (**Show QR**, **Copy connection info**, **Info**, tunnel kontrolleri). SSH veya görüntü sistemi bulunmuyorsa otomatik olarak headless moda düşer. Headless açılışta telefon eşlemesi için ASCII QR ve erişim anahtarı konsola yazdırılır. Debian/Ubuntu kullanıcıları `pchwmonitor_1.7_amd64.deb` paketini kurabilir; bu paket normal çift tıklanabilir GUI uygulaması ve tepsi öncelikli açılış sağlar.

Tepsi mevcut olduğunda menüsü QR kodu gösterir. Değilse sunucuyu şu şekilde doğrulayın:

```bash
python main.py status   # source=linux port=8765 tunnel=off
python main.py stop
python main.py tunnel on|off   # hızlı tunnel (cloudflared gerektirir)
```

Kontrol alt komutları yalnızca POSIX'te çalışır; Windows'da "use the tray" mesajı yazar.

**Sensörler.** `--source auto` (varsayılan) Linux'ta yerel `linux` kaynağını kullanır: CPU/RAM/disk/ağ `psutil` ile, sıcaklık ve fanlar `/sys/class/hwmon`'dan, NVIDIA GPU ise kuruluysa `nvidia-smi` üzerinden (isteğe bağlı). LibreHardwareMonitor'a asla dokunmaz. **FPS yalnızca Windows'tadır** (PresentMon); Linux'ta `fps` değeri `null`'dır.

**cloudflared.** Sistemde `PATH` üzerindeki `cloudflared` (`shutil.which`) çalışır, ya da ikili dosyanın yanına / `server/vendor` klasörüne koyun. Tunnel bayrakları: `--tunnel quick | --tunnel <name> --tunnel-hostname <host>`.

**TLS.** `--ssl-cert auto` Linux'ta da kendinden imzalı bir sertifika oluşturur.

#### Android Kurulumu

```bash
./gradlew :app:assembleDebug
adb install app/build/outputs/apk/debug/app-debug.apk
```

Testler: `./gradlew :app:testDebugUnitTest` (188 birim testi)

**Sorun mu var?** [GitHub Issues](https://github.com/Xeakaes/PcHWmonitor/issues) sayfasından bildir.

### 5b. Cloudflare Tunnel ile Uzaktan Erişim

Varsayılan olarak PC HW Monitor yalnızca yerel Wi-Fi ağında çalışır. PC'nizin istatistiklerini ev ağınızın dışından (örn. iş yerinden, seyahat sırasında) erişmek istiyorsanız, **Cloudflare Tunnel** kullanabilirsiniz — router'da port açmadan sunucunuzu internete açmanın ücretsiz ve güvenli bir yoludur.

#### Neden Cloudflare Tunnel?

- **Port yönlendirme yok**: router'ınızın güvenlik duvarı kapalı kalır
- **Statik IP gerekmez**: ISP'niz dinamik IP verse bile çalışır
- **Şifreli**: trafik Cloudflare'in kenar ağı üzerinden gider (HTTPS/WSS)
- **Kalıcı URL**: Quick Tunnel'ların aksine, Named Tunnel her seferinde aynı URL'yi verir
- **Ücretsiz**: Cloudflare'in ücretsiz katmanı sınırsız tunnel destekler

#### Nasıl çalışır?

1. Sunucu `cloudflared`'ı yan süreç olarak çalıştırır
2. `cloudflared`, Cloudflare'in kenar ağına bağlanır
3. Cloudflare kalıcı bir URL atar (örn. `https://abc123.trycloudflare.com`)
4. Android uygulaması yerel IP yerine bu URL'ye bağlanır
5. Trafik akışı: Android → Cloudflare Edge → PC'niz

#### Kurulum (tek seferlik, ~5 dakika)

**Adım 1: cloudflared'ı yükleyin**

v1.6.1+ için bir şey yapmanıza gerek yok — EXE `cloudflared`'ı otomatik paketler (derleme sırasında indirilir). Manuel kurulumlar veya eski sürümler için https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/ adresinden indirip `cloudflared.exe`'yi `PcHwMonitor.exe`'nin yanına koyun.

**Adım 2: Cloudflare ile kimlik doğrulama**

```bash
cloudflared tunnel login
```

Bu komut tarayıcıyı açar. Cloudflare hesabınıza giriş yapın ve yetkilendirin.

**Adım 3: Sunuyu named tunnel ile çalıştırın**

```bash
PcHwMonitor.exe --tunnel pc-monitor --tunnel-hostname stats.example.com
```

Sunucu şunları yapar:
1. 8765 portunda WebSocket sunucusunu başlatır
2. Tunnel'ı (id, ingress yapılandırması ve DNS rotasını) ilk çalıştırmada otomatik oluşturur — manuel `cloudflared tunnel create` gerekmez
3. `cloudflared`'ı alt süreç olarak başlatır ve tunnel URL'sini konsola yazdırır

Seçenekler:

- `--tunnel quick` — geçici trycloudflare URL'si, giriş veya alan adı gerekmez
- `--tunnel <name>` — kalıcı URL'li named tunnel (önce `cloudflared tunnel login` gerekir; sertifika `~/.cloudflared/cert.pem` yolundadır)
- `--tunnel-hostname <host>` — named tunnel için genel hostname; kayıtlı config hostname'ine düşer

Tunnel durumu (tunnel id, hostname, otomatik başlatma bayrağı) Windows'ta `%APPDATA%\PcHwMonitor\tunnel.json`, diğer yerlerde `~/.config/pchwmonitor/tunnel.json` dosyasında saklanır; böylece named tunnel yeniden başlatmalarda aynı URL'yi korur.

**Adım 4: Uygulamadan bağlanın**

Android uygulamasının Ayarlar sekmesinde:
1. Yeni sunucu ekleyin
2. Tepsi QR kodunu (**Show QR**) okutun veya hostname'i **Cloudflare Tunnel URL** alanına yapıştırın — uygulama hostname'ler için TLS'i otomatik açar
3. Erişim anahtarınızı girin
4. **Bağlan**'a dokunun

#### Tepsideki tunnel menüsü

Tepsi ikonunun tunnel alt menüsü tunnel'ları konsolsuz yönetir:

- **Start Quick Tunnel** — geçici URL, Cloudflare hesabı gerekmez
- **Start Named Tunnel...** — tunnel adı ve genel hostname'ini sorar (kayıtlı hostname aynı tunnel adıyla eşleşirse yeniden kullanılır)
- **Stop Tunnel**
- **Copy Tunnel URL** / **Show Tunnel URL**
- **Cloudflare Login** — `cloudflared tunnel login` komutunu sizin yerinize çalıştırır
- **Auto-start named tunnel** — tepsi her açıldığında son named tunnel'ı arka planda yeniden bağlar

Menüden başlatılan named tunnel'ların ingress ve DNS rotası otomatik kurulur ve yeniden başlatmalarda kalıcıdır.

#### Quick Tunnel (hesap gerekmez)

Cloudflare hesabı gerektirmeyen geçici bir tunnel için:

```bash
python server/cli.py --tunnel quick --port 8080
```

Bu, süreci durdurduğunuzda sona eren rastgele bir trycloudflare URL'si oluşturur. Test için idealdir, günlük kullanım için değil.

#### Sorun Giderme

| Sorun | Çözüm |
|---|---|
| Tunnel URL'si görünmüyor | v1.6.1+ cloudflared'ı otomatik paketler; eski sürümlerde `cloudflared.exe`'nin `PcHwMonitor.exe` ile aynı klasörde olduğundan emin olun |
| Bağlantı reddedildi | Tunnel'ı başlatmadan önce sunucunun 8765 portunda çalıştığından emin olun |
| SSL hataları | Tunnel kendi sertifikasını kullanır; uygulama hostname'ler için TLS'i otomatik açar — ilk bağlantıda sertifika diyaloğunu onaylayın |

### 6. WebSocket Protokolü

Sunucu → istemci, her saniye tek `status` mesajı; bağlantıda önce `welcome`:

```json
{"type":"welcome","intervalMs":1000,"serverName":"DESKTOP-ABC","source":"lhm-lib","pcName":"DESKTOP-ABC"}

 {"type":"status","timestamp":1754150000,
  "cpu":{"name":"...","usagePct":34.5,"tempC":61.2,"clockMhz":5100,"powerW":125,"loads":[12,45,33]},
  "gpu":{"name":"...","usagePct":78.3,"tempC":71.4,"hotspotC":84.1,"vramUsedMb":6112,"vramTotalMb":12288,
         "coreClockMhz":2745,"memClockMhz":10500,"powerW":182},
  "igpu":{"name":"Intel(R) UHD Graphics","usagePct":5.2,"tempC":null,"hotspotC":null,
          "vramUsedMb":null,"vramTotalMb":null,"coreClockMhz":300,"memClockMhz":null,
          "powerW":null},
  "ram":{"usedGb":11.2,"totalGb":32,"usagePct":35,"clockMhz":3600},
  "disk":{"usagePct":40.3,"readMbPerSec":142.7,"writeMbPerSec":18.3},
  "net":{"downloadMbPerSec":8.1,"uploadMbPerSec":1.6},
  "fans":[{"label":"CPU Fan","rpm":2150},{"label":"GPU Fan","rpm":1900}],
  "fps":{"name":"Counter-Strike 2","current":142.3,"avg":138.7,"onePercentLow":97}}

{"type":"status","timestamp":1754150001,
  "cpu":{"name":"...","usagePct":56.2,"tempC":63.0,"clockMhz":5050,"powerW":118,"loads":[22,61,40]},
  "gpu":{"name":"...","usagePct":65.1,"tempC":72.8,"hotspotC":85.3,"vramUsedMb":6890,"vramTotalMb":12288,
         "coreClockMhz":2685,"memClockMhz":10500,"powerW":164},
  "igpu":{"name":"Intel(R) UHD Graphics","usagePct":8.7,"tempC":null,"hotspotC":null,
          "vramUsedMb":null,"vramTotalMb":null,"coreClockMhz":350,"memClockMhz":null,
          "powerW":null},
  "ram":{"usedGb":14.8,"totalGb":32,"usagePct":46.3,"clockMhz":3600},
  "disk":{"usagePct":87.1,"readMbPerSec":124.5,"writeMbPerSec":82.0},
  "net":{"downloadMbPerSec":21.4,"uploadMbPerSec":3.2},
  "fans":[{"label":"CPU Fan","rpm":1350},{"label":"Case Fan","rpm":920}],
  "fps":{"name":"game.exe","current":112.4,"avg":108.7,"onePercentLow":74.3}}
 ```

Eksik sensörler `null` gelir (UI "—" gösterir). Disk/Ağ/Fan/FPS alanları eski sunucu payloadlarında `null` gelirse (ve o kartlar gizlenir); telefon uygulaması bu nedeniyle eski sunucu sürümleriyle uyumludur. Sunucu donanıma ulaşamazsa `"available": false` + `error` yayınlar.

- **FPS kartı:** gömülü `PresentMon64.exe` ile (build_exe.bat inşa eder). Kart anlık FPS, 30s ortalama ve 1% düşük (1% low) değerini gösterir; min/avg/max özet için karta dokunun. `--fps-process <name>` bir oyuna hedefler, boş bırakılırsa aktif tam ekran süreci takip eder. PresentMon yoksa FPS `null`'dir.

### 7. Sorun Giderme

| Sorun | Çözüm |
|---|---|
| "Bağlantı yok" | Aynı Wi-Fi ağında olduğunuzdan emin olun; Windows güvenlik duvarında 8765 portunu açın (TCP). |
| `available:false` (EXE) | `dist\pchw.log` dosyasına bakın; `server\vendor` klasöründeki DLL'ler sağlam mı kontrol edin. |
| `available:false` (`--source http`) | LHM çalışıyor ve Remote Web Server açık mı? `--lhm-url` doğru mu? |
| CPU sıcaklığı "—" | EXE'yi yönetici olarak çalıştırın (manifest gerektirir). |
| IP bilinmiyor | Bilgisayarda `ipconfig` (Windows) / `ip a` (Linux) çalıştırın. |

### 8. SSS

**İnternet üzerinden çalışır mı?**
Evet! v1.6, Cloudflare Tunnel ile opsiyonel uzaktan erişim desteği ekledi. Varsayılan olarak her iki cihaz da aynı Wi-Fi'de olmalıdır. Cloudflare Tunnel ile her yerden PC'nize erişebilirsiniz — port yönlendirme veya statik IP gerekmez. Bkz. [Cloudflare Tunnel ile Uzaktan Erişim](#5b-cloudflare-tunnel-ile-uzaktan-erisim).

**Windows EXE neden yönetici hakları istiyor?**
CPU sıcaklığını okumak, Windows'un yalnızca yükseltilmiş süreçlere (UAC) verdiği donanım erişimini gerektirir. Başlatırken istemi bir kez onaylayın.

**PC'siz deneyebilir miyim?**
Evet. Sunucunun `--simulate` modu gerçekçi sahte veri üretir — her işletim sisteminde çalışır, test için idealdir.

**Birden fazla PC'ye bağlanabilir miyim?**
Evet. v1.6 çoklu PC desteği ekledi — Ayarlar'da birden fazla sunucu ekleyin, ardından dashboard'daki sekmeler arasında geçiş yapın. Her PC kendi geçmişine ve bağlantısına sahiptir.

**Bağlantı şifreli mi?**
Opsiyonel. v1.6 TLS/SSL desteği ekledi — sunucuyu `--ssl-cert auto` ile çalıştırarak self-signed sertifika kullanın veya otomatik HTTPS sağlayan Cloudflare Tunnel kullanın.

**Uygulama kaç dil destekliyor?**
Ayarlardan seçilebilen 15 dil.

**Ücretsiz mi?**
Evet, AGPL-3.0 lisanslı. Geliştirme Patreon destekçileri ve Buy Me a Coffee katkılarıyla sürüyor.

### 9. Lisans

[GNU AGPL v3](LICENSE) (GNU Affero General Public License, sürüm 3).

- Windows EXE, yine AGPL-3.0 olan [LibreHardwareMonitor](https://github.com/LibreHardwareMonitor/LibreHardwareMonitor) (`LibreHardwareMonitorLib.dll`) dosyasını paketler. EXE dağıtımında karşılık gelen kaynak kod ve lisansın sunulması gerekir (AGPL madde 13). Ayrıca [cloudflared](https://github.com/cloudflare/cloudflared) (Apache-2.0) ve [PresentMon](https://github.com/GameTechDev/PresentMon) (MIT) paketlenir.
- Android uygulaması ve sunucu kaynak kodu AGPL-3.0 ile lisanslıdır.
