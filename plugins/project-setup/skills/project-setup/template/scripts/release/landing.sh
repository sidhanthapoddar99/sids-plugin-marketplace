#!/usr/bin/env bash
# release/landing.sh — this repo's two steps of `fastgate merge`, which [merge] in fastgate.toml names.
#
#   landing.sh version <base> [--minor[=<part>]] [--major[=<part>]]
#       in the branch's worktree, before the gate: set the version of each part the branch changes
#       (versions.sh). Its edits stay unstaged, because fastgate commits them. Words after `--` on
#       the fastgate merge line arrive here.
#   landing.sh landed <commit>
#       in the main tree, once the default branch holds the gated commit: make the tag of each part
#       whose version is a git tag, such as a Go module's. fastgate shows what this step prints only
#       when it fails, so `ctl release status` holds the steps to a release.
#
# The second step must know what the first one set, so the first leaves a record in the shared git
# folder, where git status never sees it. fastgate lands one merge at a time, so one record is enough.
# It names the commit the versions were set on, and the second step refuses a record of any other
# landing, because a tag on the wrong commit is hard to take back. Neither step pushes.
set -euo pipefail
unset CTL_ROOT   # this checkout's root, never one inherited from the shell that ran the merge
source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/../common/_lib.sh"; cd "$CTL_ROOT"

usage() { echo "usage: landing.sh version <base> [--minor[=<part>]] [--major[=<part>]] | landing.sh landed <commit>"; }
record="$(git rev-parse --path-format=absolute --git-common-dir)/ctl-landing"
step="${1:-}"; [[ -n ${2:-} ]] || { usage >&2; exit 2; }

case "$step" in
  version)
    base=$2; shift 2
    rm -f "$record"
    versions=$(bash scripts/release/versions.sh --base "$base" "$@") || die "the version step failed (named above)"
    # Only the step's own lines, `<part> <old> → <new>`, count, because a wrapper may print beside them.
    versions=$(grep -E '^[^ ]+ [^ ]+ → ' <<< "$versions" || true)
    printf '%s\n%s\n' "$(git rev-parse HEAD)" "$versions" > "$record"
    printf '%s\n' "${versions:-none}" ;;
  landed)
    commit=$(git rev-parse --verify --quiet "$2^{commit}") || die "no commit $2 in this repository"
    [[ -f $record ]] || die "no record of the versions this landing set ($record), so no tag was made; $2 has landed"
    { read -r on; versions=$(cat); } < "$record"
    # The landed commit is the one the versions were set on, or the one that commits them.
    [[ $commit == "$on" || $(git rev-parse --verify --quiet "$commit^") == "$on" ]] \
      || die "the version record is for ${on:0:9}, not for $2, so no tag was made; $2 has landed"
    tag_line='^([^ ]+) [^ ]+ → ([^ ]+) \(tag ([^)]+)\)$'
    while IFS= read -r line; do
      [[ $line =~ $tag_line ]] || continue
      git tag -a "${BASH_REMATCH[3]}" -m "${BASH_REMATCH[1]} ${BASH_REMATCH[2]}" "$commit" || die "could not create the tag ${BASH_REMATCH[3]}"
      ok "tagged ${BASH_REMATCH[3]}"
    done <<< "$versions"
    rm -f "$record"
    say "landed ${commit:0:9}; ctl release status says what is new and how to release it" ;;
  *) usage >&2; exit 2 ;;
esac
