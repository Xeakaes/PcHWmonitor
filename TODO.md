# TODO — PC HW Monitor

## Distribution

- [x] F-Droid MR !44635 — CI pipeline green (2026-09-15), metadata base64 error fixed, `Binaries` removed (reproducible-build comparison would fail)
- [x] F-Droid MR merged (2026-11-04) — v1.6.3 (versionCode 11) live on F-Droid
- [x] Google Play production launch (2026-11-23) — 100% rollout, 177 countries + rest of world
- [ ] Watch install tempo toward the 12-month goal: **5,000 total downloads by 2027-11-14** (Play lifetime + GitHub APK; F-Droid invisible = bonus). ~13/day pace; check monthly around the 14th

## v1.7 — In progress (target 2026-12-28)

- [x] Android audit fixes (18 tasks): permissions, strict private-host, WS session isolation, QR token flow, corrupt-JSON hardening, hostname+TLS edit, history/backup/privacy, background image decode, test hardening — **188 unit tests** (was 146), lint 0 errors; one documented exception: finding 031 FGS `onTimeout` handler deferred pending Play policy review
- [x] Linux server support (design §6E): native `linux` sensor source (hwmon/nvidia-smi), cloudflared finder, CLI control (`status|stop|tunnel on|off`), `build_linux.sh` + GitHub Actions, tray with headless fallback, bilingual README quickstart — **142 server tests** (was 117)
- [x] Play upload-key reset effective 2026-12-25 18:00 (confirmation tracked in release chores)
- [ ] Release gate: Windows tray smoke, Android 17 flow on device/emulator (incl. instrumented MigrationTest), AMD finding-05 fixture evidence + release-note caveat
- [ ] GitHub release v1.7 + F-Droid MR (draft first, only after 1.7 ships)

## v1.6.4 — Shipped ✅ (2026-11-24, GitHub only — not on F-Droid/Play)

- [x] **[P1] Plaintext token flow**: resolved via per-server plaintext consent dialog (`pendingPlaintextConsent`, confirm/dismiss) + persistent `banner_unencrypted` warning; `AppError.PlaintextToken` kept as a code. Tests: `ConnectionPolicyTest`, `PrivateHostTest`, `ErrorMapperTest`
- [x] **[P2] `runBlocking` on the UI thread**: `ServerEditViewModel.save()` moved off Main — `1b5929a05d` (in v1.6.4)
- [x] **[P2] FPS time window**: timestamp-based real 30 s window (`window_s`) replaces frame-count cap — `cf87083b22` (in v1.6.4)
- [ ] **[P3] Hardware compatibility tests**: fixture archive of varied LibreHardwareMonitor JSON outputs, Intel/AMD × NVIDIA/AMD/Intel matrix via volunteer reports, null/missing-sensor cases must not crash the app — carried into the v1.7 release gate as the AMD finding-05 fixture evidence
- [x] **[P3] README/docs refresh**: store badges (Play + F-Droid), live store links, test counts (now 188 Android / 142 server — refreshed 2026-12-26), 15 languages
- [x] **Deferred from 1.6.3**: address error reworded as structured message `error_address_invalid` ("Server address must be a private IP or known hostname") across all locales — `c9888d5bae` (in v1.6.4)

## v1.6.3 — Shipped ✅ (2026-11-04)

- [x] **CGNAT allowlist**: `100.64.0.0/10` (RFC 6598) accepted as a valid address
- [x] **Tailscale / NetBird**: dot-boundary suffixes `.ts.net` / `.netbird.cloud` in `MonitorController.isAllowedHost`
- [x] **Portrait QR scanner**: manifest override for `com.journeyapps.barcodescanner.CaptureActivity`
- [x] **Stores**: F-Droid + GitHub + Google Play (production) all live
- [x] **Greek localization**: PR #2 by @theoasima (all base keys, format specifiers match) + `el` added to the language picker → 15 languages

## Backlog — v1.8+

### Server

- [ ] Better simulation mode: more realistic hardware profiles for `--simulate`
- [ ] FPS improvements: `--fps-process` auto game detection
- [ ] Disk I/O improvements: read/write latency metrics, SMART data
- [ ] Network enhancements: bandwidth history, per-interface statistics
- [ ] Web API v2: historical data + push notification endpoints

### Android

- [ ] In-app support links: Buy Me a Coffee (`buymeacoffee.com/Obscrum`) + Patreon entry in Settings/About
- [ ] Home screen widget: quick stats widget
- [ ] Offline mode: cache last known stats, work without the server
- [ ] Background updates: keep the connection alive while the app is backgrounded
- [ ] Custom card layouts: user-defined card position/size
- [ ] Advanced chart options: logarithmic scale, comparative charts, sensor filters

### Connectivity & Protocol

- [ ] WebRTC support: low-latency alternative to WebSocket
- [ ] QUIC protocol: experimental transport layer

### LibreHardwareMonitor

- [ ] Sensor coverage: more sensors (voltage, power phases, etc.)
- [ ] DLL updates: refresh embedded LibreHardwareMonitorLib.dll
- [ ] New sensor types: newer hardware monitoring features

### Build & Distribution

- [ ] Multiple architecture support: ARM64, x86_64 builds
- [ ] Automated testing: expand coverage (currently 188 Android + 142 server tests)

### Documentation

- [ ] Video tutorials: Windows and Android setup videos
- [ ] API documentation: complete WebSocket protocol reference
- [ ] Troubleshooting guide: expanded FAQ

### Long-term (v2.0)

- [ ] Cross-platform host: macOS server support (Linux shipped in v1.7)
- [ ] Browser-based config: web configuration UI for the PC server
- [ ] Cloud sync: optional encrypted history sync
- [ ] Plugin system: extensible sensor/plugin architecture
