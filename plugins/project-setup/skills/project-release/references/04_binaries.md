# Binaries — files on a GitHub Release, and the curl installer

This page owns a part that people download as a program: a CLI or a tool, built from Rust or Go for Linux, macOS and Windows, published as files on a GitHub Release, and installed with one `curl … | sh` line. A package that a registry holds is `03_packages.md`; an image is `05_images.md`.

## release-files.yml

Add it with `bash <skill folder>/scripts/add.sh files <part> TOOL=rust|go BIN=<program> DIR=<folder>`.

- **One job per system.** The matrix has a row for each file people download: linux amd64 and arm64, darwin arm64, windows amd64. Drop a row nobody needs, because a private repository pays for each.
- **Rust** builds each row on its own native runner, with `--target`, so the program prints its version with `env!("CARGO_PKG_VERSION")`. A linux build made on Ubuntu 24.04 needs glibc 2.39 or newer to run; a `*-unknown-linux-musl` target runs on any Linux, and needs `musl-tools` on the runner.
- **Go** cross-compiles with `CGO_ENABLED=0`, so every row may run on `ubuntu-24.04`, which costs a tenth of a macOS minute in a private repository. `-ldflags "-X main.version=<version>"` sets the version; the program declares `var version = "dev"` in package `main`.
- **The names are a contract.** Each file is `<part>-<version>-<os>-<arch>.tar.gz`, or `.zip` on Windows, with the program at its top, and `SHA256SUMS` lists them all. The installer finds its file by that name, so the two change together.
- **The release is the publish.** `published.sh github-release` asks whether the tag's release exists, so a version is built once, and a rerun only finishes what is missing.
- **Immutable releases.** Turn them on in the repository settings. Once a release is published, its tag cannot move, its files cannot change, and the tag name can never be used again. `github-release.sh` creates the release in one call: gh uploads the files to a draft and publishes it after, which is how immutable releases expect it.
- **A Go module with a `tag:` version** (`project-setup/references/15_releases.md`) gets its tag from `ctl merge`, pushed with `git push --follow-tags`. The Go proxy needs nothing more. Its binaries still come from this workflow, which finds the newest tag its commit holds and adds the release.

The macOS and Windows rows have not run on GitHub from this skill. Run the workflow once with a throwaway version before trusting it.

## The curl installer

`bash <skill folder>/scripts/add.sh install <part> BIN=<program>` writes `scripts/release/install-<part>.sh`, with the repository taken from the `origin` remote and the default branch filled in. People run:

```sh
curl -fsSL https://raw.githubusercontent.com/<owner>/<repo>/<branch>/scripts/release/install-<part>.sh | sh
curl -fsSL …/install-<part>.sh | sh -s -- --version 1.4.0 --dir /usr/local/bin
```

What it does, in this order, stopping at the first thing that is wrong:

1. Reads the system from `uname`: Linux or macOS, amd64 or arm64. Anything else is refused with a link to the release page, because a guess would install a program that cannot run.
2. Lists the newest 100 releases and takes the newest file named for this part and this system, or the version `--version` names. In a repo with several parts, another part's release is skipped by its name.
3. Downloads the file and the release's `SHA256SUMS`, and refuses a file whose checksum does not match, before anything is installed.
4. Puts the program in `~/.local/bin`, or `--dir`, or `INSTALL_DIR`, and says when that folder is not on `PATH`. It never asks for `sudo`.

It is POSIX `sh`, so it runs under dash and macOS's `sh`, with `curl` or `wget`. A private repository needs `GITHUB_TOKEN`, which goes to GitHub's API and never to the download host. Windows is not covered: Windows users take the `.zip` from the release page.

The script is read from the default branch, so a change to it reaches people at the next push, with no release. Keep it working with the files of older releases too.

## Not covered

- Signing binaries: cosign, Apple notarization, Windows code signing. A macOS user who downloads by hand may need to allow the program once in System Settings. The curl installer is not affected, because curl sets no quarantine flag.
- Homebrew, Scoop, winget and Linux distribution packages.
- A PowerShell installer for Windows.
