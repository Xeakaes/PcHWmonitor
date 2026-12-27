# Releasing (rotated signing keys)

The signing keystores never leave the maintainer's machine. CI does not sign
anything. Pushing a `v*` tag triggers `exe.yml` (Windows EXE) and `linux.yml`
(Linux binary); both attach their build to the GitHub release automatically
(`softprops/action-gh-release` on `refs/tags/v*`). Neither workflow signs or
re-signs the APK. The dual-signed APK is attached by hand to the same release.

## 1. Bump the version (commit: `chore:`)

The version lives only in `app/build.gradle.kts`:

```kotlin
versionCode = 13
versionName = "1.7"
```

Commit with the `chore:` prefix (design §4 — never `release:`):

```bash
git commit -m "chore: bump versionCode 13, versionName 1.7"
```

## 2. Build and dual-sign the APK (old key + new key)

Requires a local, git-ignored `key.properties` at the repo root:

```properties
storeFile=/home/xeakaes/PcHWmonitor-keystore/release-2027.keystore
storePassword=<...>
keyAlias=<new-key-alias>
keyPassword=<...>
```

Build:

```bash
./gradlew --no-daemon :app:assembleRelease
# output: app/build/outputs/apk/release/app-release.apk
```

Gradle signs with the new key from `key.properties`. Re-sign with both keys
and the pre-generated lineage so no installed device loses updates
(rotated key used on API 28+, old key below; `--rotation-min-sdk-version 28`
is the design default, §9.1):

```bash
KS=/home/xeakaes/PcHWmonitor-keystore
apksigner sign \
  --ks $KS/release-2027.keystore --ks-key-alias <new-key-alias> \
  --ks-pass file:$KS/release-2027.password --key-pass file:$KS/release-2027.password \
  --next-signer \
  --ks $KS/release.keystore --ks-key-alias <old-key-alias> \
  --ks-pass file:<old-keystore-password-file> --key-pass file:<old-key-password-file> \
  --lineage $KS/lineage.p12.bin \
  --rotation-min-sdk-version 28 \
  app/build/outputs/apk/release/app-release.apk
```

`apksigner sign` strips pre-existing signatures, so running it over the
Gradle-signed APK replaces it with the dual-signed APK. `apksigner` is at
`/home/xeakaes/android-sdk/build-tools/37.0.0/apksigner` and needs a JDK on
`PATH` (e.g. `/home/xeakaes/jdk21/bin`). Every path above except the
`<...>` password placeholders is a real file on this machine.

### Lineage verification (before uploading anything)

```bash
# fresh dual-signed APK: expect two signers (old + new). `--print-certs` prints
# signers only — it does not print the lineage entry (the lineage is what made
# the dual-sign possible, verified by the build step).
apksigner verify --print-certs app/build/outputs/apk/release/app-release.apk

# previous release signed with the old key only: download
# PcHwMonitor-v1.6.4.apk from the v1.6.4 GitHub release assets (tag v1.6.4
# exists in this repo)
apksigner verify --print-certs PcHwMonitor-v1.6.4.apk

# new Play upload certificate — must match what Play Console shows after the
# upload-key reset effective 2026-12-25 18:00
keytool -printcert -file /home/xeakaes/PcHWmonitor-keystore/upload_certificate.pem
```

`keytool` is at `/home/xeakaes/jdk21/bin/keytool`. If the fresh APK does not
show both signers, or its new-signer cert does not match
`upload_certificate.pem`, do not upload — the chain is broken.

## 3. Play AAB — new key only

```bash
./gradlew --no-daemon :app:bundleRelease
# output: app/build/outputs/bundle/release/app-release.aab
```

Sign with `release-2027.keystore` only — the Play upload key was reset
2026-12-25 18:00, so the 1.7 AAB must be new-key; an old-key AAB would be
rejected by Play Console. Upload via Play Console (draft first; the human
reviews and publishes — design §4).

## 4. What CI does on a `v*` tag (no signing)

| Workflow | Builds | Attaches on `v*` tags | Signs? |
|----------|--------|----------------------|--------|
| `exe.yml` | `dist\PcHwMonitor.exe` (Windows, `build_exe.bat`, pinned LHM/PresentMon/cloudflared with SHA-256, `--simulate` smoke test vs `/health`) | `PcHwMonitor.exe` via `softprops/action-gh-release` v3.0.2 | No |
| `linux.yml` | `dist/PcHwMonitor` (Linux, `build_linux.sh`, pinned cloudflared with SHA-256, `--simulate` smoke test vs `/health`) | `PcHwMonitor` via `softprops/action-gh-release` v3.0.2 | No |

Check both workflow runs before publishing. Attach the signed APK from step 2
to the release by hand (release page or API upload).

## 5. F-Droid — key-rotation MR after 1.7 ships

Filed only after 1.7 is out, in fdroiddata (not this repo), using the
dual-signed APK as proof of the old→new chain. Draft shown to the human before
filing, per design §4. Nothing from this repo is filed automatically.

## 6. Release checklist

- [ ] Version bump committed as `chore:` (step 1).
- [ ] Android gate green:
      `JAVA_HOME=/home/xeakaes/jdk21 ./gradlew :app:testDebugUnitTest :app:lintDebug`
      → 191 tests green, 0 errors, ≤14 warnings.
- [ ] Server gate green:
      `cd server && .venv/bin/python -m pytest tests -q`
      → 142 passed, 1 skipped.
- [ ] APK dual-signed and lineage verified (step 2); Play AAB new-key-only
      uploaded (step 3).
- [ ] Manual Windows tray smoke test by the user: tray menu, QR, tunnel
      start/stop, busy-port notification.
- [ ] Android 17 permission flow: API-37 emulator, or the on-device checklist
      if the emulator image is not available.
- [ ] Findings 05 (AMD sensors) and 42 (route-dns "already exists"): ship with
      fixture-level evidence and a release-note caveat — no AMD hardware exists
      (user-confirmed).
- [ ] Finding 031 (FGS 6-hour `onTimeout`): ships the timeout handler so Android
      17+ does not crash the app; background monitoring pauses at 6 h and a
      notification tells the user. FGS type change deferred to Play policy review.
- [ ] `v*` tag pushed; CI-attached EXE + Linux binary checked on the release
      page; dual-signed APK attached by hand; release notes curated (caveat
      above included).

## 7. Removed / replaced

- `build_release.sh` — deleted (Plan 1 Task 23, `dd2de1c65b`); not referenced anywhere.
- `release:` commit prefix — replaced by `chore:`/`fix:`/`feat:`/`docs:` per design §4.
- Stale version numbers (1.6.4, versionCode 12) — only referenced as "previous release" for the lineage comparison in step 2.
