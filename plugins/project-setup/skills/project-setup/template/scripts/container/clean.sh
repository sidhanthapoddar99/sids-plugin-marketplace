#!/usr/bin/env bash
# container/clean.sh — `ctl clean`. Tear down the stack and wipe build caches. Data in data/ is
# NEVER touched here — the bind mounts are the database; wiping them is `rm -rf data/<svc>` by hand.
set -euo pipefail
source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/../common/_lib.sh"; cd "$CTL_ROOT"

usage() { print_help "clean" "Tear down the stack and wipe build caches (data/ is kept)." \
  'clean [-y|--yes] [-h]' \
"Options
  -y, --yes       skip the confirmation prompt
  -h, --help      show this help

Removes: the containers + network, node_modules/ dist/ .next/ per JS app, target/ per Rust app,
__pycache__, apps/example-tui-go/bin/. Keeps: data/, logs/, the .env.* files, every lockfile. The containers' logs are copied to
logs/containers/ before they go.
For Rust debug builds and managed Rust dev logs alone, run \`ctl clean rust\`."; }

is_help "${1:-}" && { usage; exit 0; }
yes=0; [[ "${1:-}" == -y || "${1:-}" == --yes ]] && yes=1
if (( ! yes )); then
  warn "this stops the stack and deletes every build cache (data/ is kept)."
  confirm "continue" || { say "aborted."; exit 0; }
fi
require_env
# cargo clean, not rm -rf target/: it also finds a target folder that .cargo/config.toml or
# CARGO_TARGET_DIR moved. Checked before anything is removed, so a missing cargo stops the clean
# at the start with the install step, not halfway through and silently.
rust_dirs=()
for d in apps/*/ apps/packages/*/; do [[ -f "$d/Cargo.toml" ]] && rust_dirs+=("$d"); done
(( ${#rust_dirs[@]} == 0 )) || require_tools cargo
# down removes the containers, and Docker deletes their logs with them: copy them first.
source "$CTL_ROOT/scripts/common/_container-logs.sh"; container_logs_archive "$(compose_project_name)" || true
dc down --remove-orphans 2>/dev/null || true
for d in apps/*/ apps/packages/*/; do
  [[ -f "$d/package.json" ]] && rm -rf "$d/node_modules" "$d/dist" "$d/.next" "$d/.vite"
done
for d in "${rust_dirs[@]}"; do
  ( cd "$d" && cargo clean --quiet ) || die "cargo clean failed in $d"
done
rm -rf apps/example-tui-go/bin
find apps -name __pycache__ -type d -prune -exec rm -rf {} + 2>/dev/null || true
ok "clean"
