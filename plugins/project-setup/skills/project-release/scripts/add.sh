#!/usr/bin/env bash
# add.sh — copy one add-on from this skill's template/ into a repo made from the project-setup
# template, with its values filled in. Run it on the user's word; each add-on is opt-in.
#
#   bash <skill folder>/scripts/add.sh <kind> [<part>] [KEY=value…] [--repo <path>]
#
#   kind      writes                                        needs
#   gate      .github/workflows/gate.yml                    —
#   npm       .github/workflows/release-<part>.yml          <part>; DIR=, NPM_REGISTRY= optional
#   crate     the same                                      <part>; CRATE=, DIR=
#   pypi      the same                                      <part>; DIR=, PROJECT=
#   image     the same                                      <part>; MANIFEST=, IMAGE=, CONTEXT=, DOCKERFILE=, …
#   files     the same                                      <part>; TOOL=, BIN=, DIR=
#   desktop   the same                                      <part>; BIN=, DIR=, APP_NAME=, BUNDLE_ID=
#   install   scripts/release/install-<part>.sh             <part>; BIN=; REPO= when origin is not GitHub
#
# A KEY=value sets that key of the workflow's env (or the installer's REPO, PART, BIN). The default
# branch is the repo's; BRANCH= overrides it. It refuses to overwrite a file, sets the tag
# prefix to <part>/v, which TAG_PREFIX=v overrides for the product, and prints every [ADAPT] value still left to fill.
set -euo pipefail
skill=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
die() { printf 'add: %s\n' "$*" >&2; exit 1; }

kind="" part="" repo="." sets=()
while (( $# )); do case "$1" in
  --repo) [[ -n ${2:-} ]] || die "--repo needs a path"; repo=$2; shift ;;
  -h|--help) sed -n '2,19p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;;
  *=*) [[ ${1%%=*} =~ ^[A-Z_]+$ ]] || die "'${1%%=*}' is not a KEY"; sets+=("$1") ;;
  -*) die "unknown flag $1" ;;
  *) if [[ -z $kind ]]; then kind=$1; elif [[ -z $part ]]; then part=$1; else die "one kind and one part"; fi ;;
esac; shift; done
[[ -n $kind ]] || die "usage: add.sh <gate|npm|crate|pypi|image|files|desktop|install> [<part>] [KEY=value…] [--repo <path>]"
repo=$(cd "$repo" && pwd) || die "no folder $repo"
[[ -x $repo/ctl && -d $repo/scripts/release ]] || die "$repo is not a repo made from the project-setup template (no ctl or scripts/release/)"
[[ ! -f $repo/scripts/release/versions.sh ]] || die "$repo has scripts/release/versions.sh, from an older project-setup template; take scripts/release/ from the project-setup template first, without that file"
for helper in plan.sh published.sh notes.sh github-release.sh _workflows.sh; do
  [[ -f $repo/scripts/release/$helper ]] || die "$repo lacks scripts/release/$helper; take scripts/release/ from the project-setup template first"
done

case $kind in
  gate) [[ -z $part ]] || die "gate takes no part"; src=.github/workflows/gate.yml; dest=$src ;;
  npm|crate|pypi|image|files|desktop) src=.github/workflows/release-$kind.yml; dest=.github/workflows/release-$part.yml ;;
  install) src=scripts/release/install.sh; dest=scripts/release/install-$part.sh ;;
  *) die "unknown kind $kind; one of: gate npm crate pypi image files desktop install" ;;
esac
if [[ $kind != gate ]]; then
  [[ $part =~ ^[a-z0-9][a-z0-9._-]*$ ]] || die "$kind needs the part's name, such as ui"
fi
[[ ! -e $repo/$dest ]] || die "$dest exists; edit it, or remove it first"
[[ $kind == install || -n $(find "$repo/.github/workflows" -name gate.yml 2>/dev/null) || $kind == gate ]] \
  || printf 'add: note: a release workflow starts after gate.yml passes; add the gate too (add.sh gate)\n'

# The default branch: BRANCH=, else origin's HEAD, else the branch the main checkout holds.
branch=""
for s in ${sets[@]+"${sets[@]}"}; do [[ ${s%%=*} == BRANCH ]] && branch=${s#*=}; done
[[ -n $branch ]] || branch=$(git -C "$repo" symbolic-ref --short refs/remotes/origin/HEAD 2>/dev/null | sed 's|^origin/||') || true
[[ -n $branch ]] || branch=$(git -C "$repo" symbolic-ref --short HEAD 2>/dev/null) || true
[[ -n $branch ]] || die "cannot tell the default branch; give BRANCH=<name>"

text=$(cat "$skill/template/$src")
# set_line <regex of the line's start> <new value> — replace the value after it, keep its comment.
set_line() {
  local key=$1 value=$2 found
  found=$(grep -cE "^${key}" <<<"$text" || true)
  (( found )) || return 1
  text=$(KEY=$key VALUE=$value awk '
    BEGIN { key = ENVIRON["KEY"]; value = ENVIRON["VALUE"] }
    !done && $0 ~ "^" key {
      match($0, "^" key "[[:space:]]*"); head = substr($0, 1, RLENGTH); rest = substr($0, RLENGTH + 1)
      comment = ""; if (match(rest, /[[:space:]]+#.*/)) comment = substr(rest, RSTART)
      $0 = head value comment; done = 1 } { print }' <<<"$text")
}
quote_sh() { printf '"%s"' "$1"; }

if [[ $kind == install ]]; then
  origin=$(git -C "$repo" remote get-url origin 2>/dev/null || true)
  gh_repo=""; [[ $origin =~ github\.com[:/]([^/]+)/([^/]+)$ ]] && gh_repo="${BASH_REMATCH[1]}/${BASH_REMATCH[2]%.git}"
  set_line 'PART=' "$(quote_sh "$part")"
  [[ -z $gh_repo ]] || set_line 'REPO=' "$(quote_sh "$gh_repo")"
  for s in ${sets[@]+"${sets[@]}"}; do
    key=${s%%=*}; [[ $key == BRANCH ]] && continue
    set_line "$key=" "$(quote_sh "${s#*=}")" || die "the installer has no $key; it takes REPO, PART and BIN"
  done
  bin=$(sed -n 's/^BIN="\([^"]*\)".*/\1/p' <<<"$text")
  text=${text//<part>/"$part"}
  [[ $bin == '<program>' ]] || text=${text//<program>/"$bin"}
  text=${text//<branch>/"$branch"}
  [[ -z $gh_repo ]] || text=${text//<owner>\/<repo>/"$gh_repo"}
else
  # index and substr, not sub: a branch name may hold & or \, which sub would read as its own.
  text=$(B=$branch awk '/^    branches: \[main\]/ { i = index($0, "[main]"); $0 = substr($0, 1, i - 1) "[" ENVIRON["B"] "]" substr($0, i + 6) } { print }' <<<"$text")
  # Each release workflow is named for its part, because GitHub shows runs by name, and two parts of
  # one kind must not look alike.
  [[ $kind == gate ]] || text=$(sed -E "s/^name: release-$kind\$/name: release-$part/" <<<"$text")
  [[ -z $part ]] || { set_line '  PART:' "$part"; set_line '  TAG_PREFIX:' "$part/v"; }
  for s in ${sets[@]+"${sets[@]}"}; do
    key=${s%%=*}; [[ $key == BRANCH ]] && continue
    set_line "  $key:" "${s#*=}" || die "$src has no env key $key"
  done
fi

mkdir -p "$(dirname "$repo/$dest")"
printf '%s\n' "$text" > "$repo/$dest"
[[ $kind != install ]] || chmod 755 "$repo/$dest"
printf 'add: wrote %s\n' "$dest"
# A value still to fill: a placeholder on an env key, an installer setting, or a line marked [ADAPT];
# XML or HTML a script writes is not one.
left=$(grep -nE '<[A-Za-z][^<>]*>' "$repo/$dest" | grep -vE '^[0-9]+:[[:space:]]*#' \
  | grep -E '^[0-9]+:(  [A-Z_]+: |[A-Z_]+=|.*\[ADAPT\])' | cut -c1-110 || true)
if [[ -n $left ]]; then printf 'add: still to fill in %s:\n%s\n' "$dest" "$(sed 's/^/  /' <<<"$left")"; fi
printf 'add: record it in the "CI and releases" row of AGENTS.md; the one-time registry setup is in the project-release skill\n'
