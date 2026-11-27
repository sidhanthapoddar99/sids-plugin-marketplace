#!/bin/sh
# install-<part>.sh — install <program> from this repository's GitHub Releases, for people who run:
#
#   curl -fsSL https://raw.githubusercontent.com/<owner>/<repo>/<branch>/scripts/release/install-<part>.sh | sh
#   curl -fsSL …/install-<part>.sh | sh -s -- --version 1.4.0 --dir /usr/local/bin
#
# It picks the file built for this system, <part>-<version>-<os>-<arch>.tar.gz, from the newest
# release that has one (or the version named), checks it against that release's SHA256SUMS, and puts
# <program> in ~/.local/bin, or --dir, or INSTALL_DIR. Linux and macOS, amd64 and arm64. Windows
# users take the .zip from the release page.
#
# A private repository needs GITHUB_TOKEN and curl: the files then come through GitHub's API, the
# only place that serves a private release's files to a token, and the token goes to the API alone.
# With only wget, a set GITHUB_TOKEN is not used, because wget would send it on to the storage host.
#
# The release-files workflow names the files this way; the two change together. POSIX sh only, so it
# runs under dash and macOS's sh alike. Everything runs from main at the last line, so a download cut
# short runs nothing.
set -eu

REPO="<owner>/<repo>"   # [ADAPT] filled in by the project-release skill's scripts/add.sh
PART="<part>"
BIN="<program>"
API="${INSTALL_API:-https://api.github.com}"

die() { printf 'install: %s\n' "$*" >&2; exit 1; }
say() { printf 'install: %s\n' "$*"; }

# fetch <url> <file> [<accept>] — download. A token goes only to a URL under $API; curl drops it when
# the API redirects to the storage host.
fetch() {
  if command -v curl >/dev/null 2>&1; then
    if [ -n "${GITHUB_TOKEN:-}" ] && [ "${1#"$API"}" != "$1" ]; then
      curl -fsSL --retry 3 -H "Authorization: Bearer $GITHUB_TOKEN" -H "Accept: ${3:-application/vnd.github+json}" -o "$2" "$1"
    else curl -fsSL --retry 3 -o "$2" "$1"; fi
  elif command -v wget >/dev/null 2>&1; then
    wget -q -O "$2" "$1"
  else die "needs curl or wget"; fi
}
sha256() {
  if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1" | cut -d' ' -f1
  elif command -v shasum >/dev/null 2>&1; then shasum -a 256 "$1" | cut -d' ' -f1
  else die "needs sha256sum or shasum to check the download"; fi
}
# get <browser url> <file> — a release file: by its public link, or through the API with a token.
get() {
  if [ -n "${GITHUB_TOKEN:-}" ]; then
    api_url=$(awk -v u="$1" '$1 == u { print $2; exit }' "$tmp/assets")
    [ -n "$api_url" ] || return 1
    fetch "$api_url" "$2" application/octet-stream
  else fetch "$1" "$2"; fi
}

main() {
  if [ -n "${GITHUB_TOKEN:-}" ] && ! command -v curl >/dev/null 2>&1; then
    say "GITHUB_TOKEN is not used without curl, so only a public repository installs"
    unset GITHUB_TOKEN
  fi
  version="${INSTALL_VERSION:-}"
  dir="${INSTALL_DIR:-${HOME:?HOME is not set}/.local/bin}"
  while [ $# -gt 0 ]; do
    case $1 in
      --version) [ $# -ge 2 ] || die "--version needs a version, such as 1.4.0"; version=$2; shift 2 ;;
      --dir) [ $# -ge 2 ] || die "--dir needs a folder"; dir=$2; shift 2 ;;
      -h|--help) printf 'usage: install-%s.sh [--version x.y.z] [--dir <folder>]\n' "$PART"; exit 0 ;;
      *) die "unknown argument $1; the options are --version and --dir" ;;
    esac
  done
  version=${version#v}
  case $version in ''|[0-9]*.[0-9]*.[0-9]*) ;; *) die "'$version' is not a version such as 1.4.0" ;; esac

  case $(uname -s) in
    Linux) os=linux ;;
    Darwin) os=darwin ;;
    *) die "this installer covers Linux and macOS; take the file for $(uname -s) from https://github.com/$REPO/releases" ;;
  esac
  case $(uname -m) in
    x86_64|amd64) arch=amd64 ;;
    aarch64|arm64) arch=arm64 ;;
    *) die "no build for $(uname -m); see https://github.com/$REPO/releases" ;;
  esac

  tmp=$(mktemp -d)
  trap 'rm -rf "$tmp"' EXIT
  trap 'exit 130' INT TERM

  # The newest 100 releases, newest first. Each file has a public link (browser_download_url) and an
  # API link (the asset's url); $tmp/assets holds one "<public> <api>" line per file. A draft, which a
  # token with write access sees while a release is being made, and a pre-release are skipped. [ \t],
  # not [[:space:]], because mawk 1.3.3 (Debian 10, Ubuntu 18.04) has no character classes.
  fetch "$API/repos/$REPO/releases?per_page=100" "$tmp/releases.json" \
    || die "cannot read the releases of $REPO (a private repository needs GITHUB_TOKEN and curl; a token that has expired is refused; without one GitHub allows 60 requests an hour)"
  tr ',' '\n' < "$tmp/releases.json" | awk '
    /"(draft|prerelease)"[ \t]*:[ \t]*true/ { skip = 1 }
    /"tag_name"[ \t]*:/ { skip = 0 }
    /"url"[ \t]*:[ \t]*"[^"]*\/releases\/assets\/[0-9]+"/ { match($0, /https?:[^"]*/); api = substr($0, RSTART, RLENGTH) }
    /"browser_download_url"[ \t]*:/ { if (!skip) { match($0, /https?:[^"]*/); print substr($0, RSTART, RLENGTH), api }; api = "" }
  ' > "$tmp/assets"
  suffix="-$os-$arch.tar.gz"
  if [ -n "$version" ]; then
    url=$(cut -d' ' -f1 "$tmp/assets" | grep -F "/$PART-$version$suffix" | head -n 1 || true)
    [ -n "$url" ] || die "no $PART $version for $os-$arch in the newest 100 releases of $REPO"
  else
    url=$(cut -d' ' -f1 "$tmp/assets" | grep -E "/$PART-[0-9]+\.[0-9]+\.[0-9]+$suffix\$" | head -n 1 || true)
    [ -n "$url" ] || die "no release of $REPO has a $PART file for $os-$arch"
    version=${url##*/"$PART"-}; version=${version%"$suffix"}
  fi
  file=${url##*/}

  say "downloading $PART $version for $os-$arch"
  get "$url" "$tmp/$file" || die "cannot download $url"
  get "${url%/*}/SHA256SUMS" "$tmp/SHA256SUMS" || die "the release has no SHA256SUMS, so $file cannot be checked"
  want=$(awk -v f="$file" '$2 == f || $2 == "*" f { print $1; exit }' "$tmp/SHA256SUMS")
  [ -n "$want" ] || die "SHA256SUMS does not list $file"
  [ "$(sha256 "$tmp/$file")" = "$want" ] || die "$file does not match its checksum; nothing was installed"

  mkdir -p "$tmp/x"
  tar -xzf "$tmp/$file" -C "$tmp/x"
  [ -f "$tmp/x/$BIN" ] || die "$file holds no $BIN at its top"
  mkdir -p "$dir" || die "cannot create $dir"
  chmod 755 "$tmp/x/$BIN"
  mv -f "$tmp/x/$BIN" "$dir/$BIN" || die "cannot write $dir/$BIN; choose another folder with --dir"
  say "installed $BIN $version to $dir/$BIN"
  case ":$PATH:" in *":$dir:"*) ;; *) say "$dir is not on PATH; add it to your shell's profile" ;; esac
}

main "$@"
