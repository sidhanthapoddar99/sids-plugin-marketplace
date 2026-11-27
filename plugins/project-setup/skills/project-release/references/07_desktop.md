# Desktop — a signed app on a GitHub Release, and its updates

This page owns shipping a GPUI desktop app: `release-desktop.yml`, signing on macOS and Windows, what people download, and how they learn of a new version. Which framework, the app's shape, its dev loop and its tests: `project-setup/references/17_desktop.md`. A CLI is `04_binaries.md`.

## release-desktop.yml

Add it with:

```sh
bash <skill folder>/scripts/add.sh desktop <part> BIN=<program> DIR=apps/desktop APP_NAME="<App Name>" BUNDLE_ID=<com.example.app>
```

It follows the shape every release workflow shares (`01_releases.md` § Adding a workflow): the plan asks whether the tag's GitHub Release exists, three jobs build, and the release job attaches every file with `SHA256SUMS`. A release needs all three systems built, so a version never ships without one.

| System | Runner | People download | How it is built |
|---|---|---|---|
| macOS | `macos-15` | `<part>-<version>-darwin-universal.dmg` | Both Apple Silicon and Intel, joined by `lipo` into one program, in an `.app` with its `Info.plist` and icon, signed, put in a `.dmg` with a link to `/Applications`, notarized and stapled |
| Windows | `windows-2025` | `<part>-<version>-windows-amd64.zip` | The `.exe` alone, zipped |
| Linux | `ubuntu-24.04`, `ubuntu-24.04-arm` | `<part>-<version>-linux-<arch>.tar.gz` | The program at the top, with `<program>.desktop` and `<program>.png` beside it when `bundle/linux/` holds them |

- **One macOS file.** A universal app runs on every Mac, so nobody picks the wrong download. Both halves build on the arm64 runner. `MACOS_MIN` sets the oldest macOS the app runs on, in the build and in `Info.plist` alike.
- **Linux needs a recent glibc.** GPUI links the system's windowing libraries, so it cannot be a static musl program the way a CLI is (`04_binaries.md`). Built on Ubuntu 24.04, it needs glibc 2.39 or newer: Ubuntu 24.04, Debian 13, Fedora 40 and later. Reaching older systems means building in an older container, which this workflow does not do.
- **Linux build packages.** `build-essential pkg-config cmake clang libxkbcommon-x11-dev libwayland-dev libx11-xcb-dev libfontconfig-dev libfreetype-dev libvulkan1`, taken from what Zed builds with. The gate needs them too: uncomment the step in `gate.yml`. A developer on Linux installs the same list once.
- **The curl installer works on Linux.** The `.tar.gz` names follow `04_binaries.md`, so `add.sh install <part> BIN=<program>` gives Linux users the `curl … | sh` line. It installs the program only; the menu entry is the person's to copy into `~/.local/share/applications`. On macOS and Windows people download from the release page.
- **Nothing here has run on GitHub from this skill.** The plist, the signing and notarization steps, and the Linux package list are written from Apple's, GitHub's and Zed's documentation. Run the workflow once by hand with a throwaway version, and open the app on each system, before the first real release.

## macOS signing and notarization

Without both, macOS refuses to open an app downloaded from the internet, and the person must find the override in System Settings. With them, it opens on a double-click. The workflow signs with the hardened runtime, notarizes the `.dmg` and staples the ticket to it, so it opens offline too.

One-time setup, by the person who owns the Apple account:

1. Join the Apple Developer Program: US$99 a year, for a person or an organization. An organization needs a D-U-N-S number.
2. Create a **Developer ID Application** certificate (Certificates, IDs & Profiles), install it in Keychain Access, and export it with its private key as a `.p12` with a password.
3. Create an **App Store Connect API key** with the Developer role (Users and Access → Integrations). Note its key ID and the issuer ID, and download the `.p8`; Apple offers the download once.
4. Add five repository secrets: `APPLE_CERTIFICATE_P12` (the `.p12` as base64: `base64 -i cert.p12 | pbcopy`), `APPLE_CERTIFICATE_PASSWORD`, `APPLE_API_KEY_P8` (the `.p8` file's text), `APPLE_API_KEY_ID` and `APPLE_API_ISSUER`.

Only the one step that signs reads them. A run without them stops with the name of the missing secret. `MACOS_SIGN: "no"` builds an unsigned `.dmg` on purpose, with a warning, for a first test before the account exists. An app that needs an entitlement, such as the microphone, passes `--entitlements` to `codesign` at the `[ADAPT]` point. The certificate lasts five years; put its expiry in the tracker.

## Windows signing

An unsigned `.exe` shows SmartScreen's "Windows protected your PC" until enough people have run it. A signed one names its publisher, and builds its reputation faster.

The workflow does not sign yet; its `[ADAPT]` point marks where. The way to add it:

- **Azure Artifact Signing** (Microsoft's service, called Trusted Signing until January 2026): Basic is US$9.99 a month for 5,000 signatures. Microsoft checks the publisher's identity once. Microsoft publishes a GitHub Action for it, which signs with the job's OIDC identity, so no certificate file is stored.
- A certificate bought from a certificate authority lives on a hardware token or in a cloud HSM since 2023, so it cannot be a repository secret.

Adding it is the user's call, because it costs money and needs an Azure account. Pin its actions to commits, like every other.

## Updates

GPUI has no updater. Each person runs the version they installed until they install another.

- **Tell people.** The app asks for the newest release once a day at most, and shows a quiet "version X is out" with a link to its page. For a public repository it asks GitHub's API (`GET /repos/<owner>/<repo>/releases?per_page=100`, the first release whose tag starts `<part>/v`; 60 requests an hour per address without a token). For a private one, the backend answers (`GET /api/desktop/latest`), because the app holds no GitHub token.
- **Refuse what the backend no longer serves.** When the backend drops an API the app uses, it answers with an error the app shows as "update the app" (`project-setup/references/17_desktop.md` § Talking to the backend).
- **Not covered: installing an update for the person.** It means replacing a signed app while it runs, which differs per system: a new `.app` on macOS, a locked `.exe` on Windows, a package or a file on Linux, each checked against its signature. Zed's `auto_update` crate shows one way. Tauri apps get Tauri's updater instead.

## Not covered

- The Mac App Store and the Microsoft Store, which have their own review and signing.
- An `.msi` or `MSIX` installer for Windows, a Linux `.deb`, `.rpm`, AppImage or Flatpak.
- Windows on arm64, and Linux systems older than glibc 2.39.
- Tauri and Electron: `tauri-action` and Tauri's updater, `electron-builder`.
