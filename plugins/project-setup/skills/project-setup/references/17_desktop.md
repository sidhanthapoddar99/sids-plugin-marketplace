# Desktop — a native app beside the web app

This page owns a product's desktop app: which framework, where it lives, how it is built and tested, how it reaches the backend, and how a person signs in. How it is signed, published and updated is the `project-release` skill (`project-release/references/07_desktop.md`). Mobile and the terminal stay in `04_stack.md` § Desktop and mobile.

## Which framework

| Choose | When | Because |
|---|---|---|
| **GPUI**, the default | the desktop app is its own product surface, and speed and memory matter | It draws every frame on the GPU, with no browser engine inside: Metal on macOS, DirectX 11 on Windows, wgpu (Vulkan, or OpenGL ES as the fallback) on Linux. The app starts fast, scrolls at the screen's refresh rate, and uses a fraction of a web view's memory. It is the framework Zed is built on |
| **Tauri** | the desktop app is mostly the web app's screens, a screen reader must work today, or nobody on the team writes Rust UI | It loads the built web app in the system's web view and reuses the `ui` and `types` packages, so a screen is written once, and the web view brings the browser's accessibility |
| **Electron** | the shell needs a Node runtime, or the same rendering on every system matters more than size | It bundles all of Chromium, so every system renders alike, and every download carries a browser |

Never two of them in one repo, because each brings its own build, its own release workflow and its own update path. Record the choice in the `Stack` row of `AGENTS.md`.

What GPUI costs, said plainly:

- **It is before 1.0.** Its API changes between releases, and most of what there is to learn is in Zed's source, the `gpui-component` examples and the Zed Discord, not in a book.
- **Every screen is written in Rust.** A screen that exists in the web app too is written twice, because GPUI renders neither HTML nor React.
- **Accessibility is new.** GPUI now builds on AccessKit, but screen-reader support in a released app is not proven. A product that must meet an accessibility requirement on its desktop app takes Tauri, or tests GPUI with a screen reader on each system first.

## Taking GPUI

Take GPUI through GPUI Kit (`gpui-kit` on crates.io, from Longbridge), never from Zed's repository by hand. GPUI Kit brings the widgets (`gpui-component`) and one GPUI snapshot (`gpui-pre`), pinned exactly, so the widgets and GPUI always compile together. A second GPUI from Zed's repository would be a second copy of every GPUI type, and the two do not mix. The `gpui` 0.2.2 on crates.io is from October 2025 and far behind both.

```toml
[dependencies]
gpui-kit = "=0.11.0"   # exact: each release moves GPUI to a newer snapshot
```

- **Pin it exactly**, and record the version in `AGENTS.md`. Move it on purpose, in a change of its own, after reading its release notes, because a new release can change GPUI's API under every screen.
- **Latest stable Rust.** GPUI needs it, so `.mise.toml` pins the newest stable `rust`, and the pin moves when GPUI Kit's does.
- **GPUI Fast** (`features = ["gpui-fast"]`) is Longbridge's GPUI with a layout engine that keeps what did not change between frames. Try it when a screen measures slow, not before.
- **For the agent.** GPUI Kit publishes skills for coding agents (`npx skills add longbridge/gpui-kit`, or the `gpui-kit` Claude Code plugin). They cover its widgets and GPUI's entities, async and tests. Installing them is the user's call, like any plugin.

Checked on 2026-11-28: `gpui-kit` and `gpui-component` 0.11.0, on `gpui-pre` 0.3.14. Check again before pinning.

## Shape

```text
apps/desktop/
├── Cargo.toml          # [package] version is the part's version; its own Cargo.lock
├── src/
│   ├── main.rs         # starts the application, opens the first window; nothing else
│   ├── app/            # state: GPUI entities, one per thing that changes (the session, a document, a list)
│   ├── views/          # screens: one view per screen, built from gpui-component widgets
│   ├── api/            # the backend client and its types; the only code that knows a URL
│   └── settings.rs     # the person's settings, in the system's config folder
├── assets/             # fonts and icons the app embeds
└── bundle/             # what packaging needs: macos/AppIcon.icns, linux/<program>.desktop and <program>.png
```

- **A view never calls the backend.** It asks an entity in `app/`, which calls `api/`, so a test drives the entity without a server, and a screen never waits on the network to draw.
- **`main.rs` stays short.** On Windows it starts with `#![cfg_attr(windows, windows_subsystem = "windows")]` in release builds, or a console window opens beside the app.
- **Shared Rust** lives in `packages/<name>/` (`01_layout.md`) and joins by path, never by copy: the types a Rust backend and the app both use, or an engine both run.
- **The theme.** GPUI Kit has its own theme. Set its colours from the product's tokens once (`05_frontend.md` § Theme), and record the mapping in `AGENTS.md`, so the desktop app and the web app look like one product.

## Settings and environments

A desktop app runs on a person's machine, where there is no `.env` and no `config.yaml`.

- **The backend's URL is built in.** `api/` reads `option_env!("API_URL")` at build time, with the production URL as its default, so a release build points at production and nothing on the person's machine can move it. A development build gets `API_URL` from the root `.env`, which `ctl` loads.
- **No secret is built in.** A key in the binary is published (`07_security.md`). The app holds only what the person's sign-in gives it.
- **The person's settings** go in the system's config folder (`dirs::config_dir()`: `~/Library/Application Support/<app>` on macOS, `%APPDATA%\<app>` on Windows, `~/.config/<app>` on Linux), never next to the program, because the program's folder may be read-only and is replaced by an update.

## Talking to the backend

- **Full URLs, over HTTPS.** The app is not a browser, so the single-origin rule (`03_routing.md`) and CORS do not apply to it. The backend still checks every request from it as it would a browser's, because anyone can send what the app sends.
- **The HTTP client** is the one GPUI Kit's snapshot ships (`gpui-pre-reqwest-client`), at the version GPUI Kit pins, so requests run beside GPUI's executor without a second runtime to manage.
- **One contract.** When the backend is Rust, its request and response types live in a shared crate in `packages/`. Otherwise the client is generated from the backend's OpenAPI file, and a check fails when the two drift, as for mobile (`04_stack.md`).
- **Versions meet.** An installed app can be months old. The backend keeps old fields working until the oldest supported app version is gone, and returns an error the app can show ("update the app") for a version it no longer serves.

## Signing in

- **Development** follows `14_development-sign-in.md`: with `AUTH_ENABLED=false` the backend treats the app as the reserved `default` user, so a developer runs the app without signing in.
- **Production** signs in through the system browser, never a login form inside the app: OAuth 2.0 with PKCE and a loopback redirect (`http://127.0.0.1:<port>/callback`), as RFC 8252 sets out for native apps. The browser already holds the person's password manager and second factor, and the app never sees a password. The app holds no client secret, because a secret in a binary is published.
- **Tokens** go in the system's keychain (the `keyring` crate: Keychain on macOS, Credential Manager on Windows, the Secret Service on Linux), never in the settings file.

## Developing it

- The backend runs as usual (`ctl dev`). The app runs with `cargo run` in `apps/desktop/`. A project with a desktop app adds `ctl dev desktop` (`08_ctl.md` § Extending the copied router), a worker that loads the env and runs it, so nobody types the `API_URL` by hand.
- GPUI has no hot reload. A change rebuilds and restarts the app, so keep the app's own crate small, and let dependencies build optimized once:

  ```toml
  [profile.dev.package."*"]
  opt-level = 2   # dependencies, GPUI among them, built once and fast to run; the app's own code stays quick to rebuild
  ```

- Linux needs GPUI's system packages to build (Wayland, X11, xkbcommon, fontconfig). `ctl setup` does not install system packages, so a developer on Linux installs the list in `project-release/references/07_desktop.md` once, and the CI gate installs it too.

## Testing it

- The app gets a boundary file with `language: rust`, as any Rust app does (the `fastgate` skill): rustfmt, clippy, the type check and the tests come with the language.
- `#[gpui::test]` runs a test with a `TestAppContext`, a GPUI with no window and no GPU, so a test drives entities and views and simulates keys on any CI runner.
- Test the entities in `app/` hardest, because the behaviour lives there. A view's test checks what it shows for a given state and which action a key sends.
- The CI gate builds for Linux only. The macOS and Windows builds first compile in the release workflow, so run it by hand (`gh workflow run release-desktop.yml`) after a change to platform code, before the version that carries it.

## Tauri, when it is chosen

- `apps/desktop/` holds `src-tauri/` only. The screens are the web app's, built by its own build, and Tauri loads the result.
- In development Tauri's `devUrl` points at the web app's Vite server, which proxies the backend as always (`03_routing.md`), so development stays single-origin.
- In production the app's origin is Tauri's own (`tauri://localhost`, `http://tauri.localhost` on Windows), not the backend's. Send API calls through Tauri's HTTP plugin, from Rust, so the backend needs no CORS rule. Record that in `AGENTS.md` as the app's exception to the single origin.
- Tauri's web view differs per system (WebKit, WebView2, WebKitGTK), so test the screens on each.
- It ships with `tauri-action` and Tauri's own updater, not this skill set's `release-desktop.yml` (`project-release/references/07_desktop.md`).
