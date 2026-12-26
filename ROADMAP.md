# PC HW Monitor - Roadmap

> Vizyon dokümanı — sürüm bazlı görev takibi için [TODO.md](TODO.md)'ye bakın.

## Shipped — v1.5

- [x] Material You dynamic theming, 8 color palettes
- [x] Ongoing notification with live metrics + expandable details
- [x] Connection method picker: Manual (IP + port) / Network scan, dedicated Connect button
- [x] **QR quick connect**: server tray shows a QR (`pchw://connect?ip&port&token`), phone scans and fills everything automatically
- [x] LAN discovery hardening: multicast lock, subnet broadcast, real-adapter IP selection
- [x] Visible connection/auth errors, non-blocking hardware sampling on the server
- [x] PresentMon re-embedded into the packaged EXE (FPS card)

## Shipped — v1.6

- [x] Custom Background + Glassmorphism: User picks an image → auto-extract theme colors, cards become semi-transparent with blur effect
- [x] Cloudflare Named Tunnel: Persistent URL for remote access (no port forwarding needed)
- [x] TLS/SSL support: optional encrypted WebSocket connections (`wss://`) with self-signed cert trust dialog
- [x] Multi-PC support: Connect to multiple PCs simultaneously, switch via tabs on the dashboard
- [x] Security hardening: HMAC timing-safe token comparison, cert trust dialog, connection limits
- [x] 9 color palettes (Default, Ocean, Ember, Forest, Black & Gold, Material You, Midnight, Sunset, Arctic)
- [x] Dashboard edit mode: reorder, hide, pin cards; toggle half/full width
- [x] Landscape mode: compact scroll-free grid, auto-hiding nav bar
- [x] F-Droid submission: MR !44635 (CI green, merged 2026-11-04)
- [x] Bug fixes: server switch race condition, temp file race, clipboard injection, WebSocket slow client, socket leak, Room DB migration v2
- [x] Localization: 14 languages, all strings translated

## Shipped — v1.6.3 (2026-11-04)

- [x] CGNAT address allowlist: `100.64.0.0/10` (RFC 6598) accepted for RFC 6598 shared-space addresses
- [x] Tailscale / NetBird hostnames: dot-boundary suffixes `.ts.net` / `.netbird.cloud` accepted by `MonitorController.isAllowedHost`
- [x] Portrait QR scanner: manifest override for `com.journeyapps.barcodescanner.CaptureActivity`
- [x] Store launches: F-Droid live (v1.6.3, versionCode 11) + Google Play production (2026-11-23, 100% rollout) + GitHub Releases
- [x] Greek localization (community PR #2 by @theoasima) + `el` in the language picker → 15 languages

## Shipped — v1.6.4 (2026-11-24, GitHub only)

- [x] UI-thread `runBlocking` fix: `ServerEditViewModel.save()` runs off Main (`1b5929a05d`)
- [x] Structured `AppError` codes mapped to real messages incl. `error_address_invalid`, all locales (`c9888d5bae`)
- [x] FPS time window: timestamp-based real 30 s window replaces frame-count cap (`cf87083b22`)
- [x] Per-server plaintext consent dialog + persistent unencrypted-connection banner
- Not shipped to F-Droid / Google Play (next store release = v1.7)

## In progress — v1.7 (target 2026-12-28)

- [x] Android audit fixes (18 tasks): permissions, private-host strictness, WS isolation, QR token, corrupt-JSON hardening, hostname+TLS, history/backup/privacy, background decode, test hardening — 188 unit tests, lint 0 errors; documented exception: FGS `onTimeout` handler (finding 031) deferred pending Play policy review
- [x] Linux server support: native sensor source, cloudflared finder, CLI control, `build_linux.sh` + GitHub Actions, tray with headless fallback, README quickstart — 142 server tests
- [ ] Release gate: Windows tray smoke, Android 17 flow on device/emulator (incl. instrumented MigrationTest), AMD finding-05 fixture + release-note caveat
- [ ] GitHub release v1.7 + F-Droid MR (draft first)

## Vision — v1.8+

- [ ] **Better simulation mode**: Enhance `--simulate` mode with more realistic hardware profiles

### Server-Side

- [ ] **FPS improvements**: Add `--fps-process` auto-detection for common games
- [ ] **Disk I/O improvements**: Add read/write latency metrics, SMART data support
- [ ] **Network enhancements**: Add bandwidth history, per-interface statistics
- [ ] **Web API v2**: Add new endpoints for historical data, push notifications

### Android App

- [ ] **Custom widget**: Add home screen widget for quick stats
- [ ] **Offline mode**: Cache last known stats, work without server connection
- [ ] **Background updates**: Keep connection alive when app is in background
- [ ] **Custom card layouts**: User-defined card positions and sizes
- [ ] **Advanced chart options**: Logarithmic scale, comparative charts, per-sensor filtering

### Connectivity & Protocol

- [ ] **WebRTC support**: Alternative to WebSocket for lower latency
- [ ] **QUIC protocol**: Experimental transport layer

### LibreHardwareMonitor Integration

- [ ] **Sensor coverage**: Add support for more sensors (voltage, power phases, etc.)
- [ ] **DLL updates**: Update embedded LibreHardwareMonitorLib.dll to latest version
- [ ] **New sensor types**: Support for newer hardware monitoring features

### Build & Distribution

- [ ] **Multiple architecture support**: ARM64, x86_64 builds
- [ ] **Automated testing**: Expand test coverage (currently 188 Android + 142 server tests)

### Documentation

- [ ] **Video tutorials**: Setup guides for Windows and Android
- [ ] **API documentation**: Complete WebSocket protocol reference
- [ ] **Troubleshooting guide**: Expanded FAQ with common solutions

### Long-term Vision (v2.0)

- [ ] **Cross-platform host**: macOS support for the server (Linux shipped in v1.7)
- [ ] **Browser-based config**: Web interface for PC server configuration
- [ ] **Cloud sync**: Optional encrypted sync of historical data
- [ ] **Plugin system**: Extensible sensor/plugin architecture
