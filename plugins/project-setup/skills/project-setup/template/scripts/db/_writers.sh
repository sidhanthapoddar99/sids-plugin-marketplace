# db/_writers.sh — sourced by db/backup.sh and db/restore.sh, after common/_runtime.sh and
# common/_process.sh. A restore replaces the data, and a backup that copies objects must match its
# dump, so both refuse while anything that writes the data core runs.

# [ADAPT] the app services that write the data core.
DB_WRITERS=(api engine)

# require_writers_stopped <doing> — die, naming it, when a DB_WRITERS container or a host process
# that ctl dev started is running, because it could write while <doing>.
require_writers_stopped() {
  local doing="$1" running svc pidfile pid record
  running=$(runtime_running_services) || die "cannot query running services in the current Compose project"
  for svc in "${DB_WRITERS[@]}"; do
    if grep -Fxq -- "$svc" <<< "$running"; then die "$svc is running — ctl down $svc first"; fi
  done
  for pidfile in "$LOGS_DIR"/run/*.pid; do
    [[ -f $pidfile ]] || continue
    pid=$(cat -- "$pidfile")
    if [[ $pid =~ ^[1-9][0-9]*$ ]] && kill -0 "$pid" 2>/dev/null; then
      die "host dev process $pid is running ($pidfile) — stop it before $doing"
    fi
  done
  for record in "$LOGS_DIR"/run/*.process; do
    if process_running "$record"; then die "host dev process is running ($record) — stop it before $doing"; fi
  done
}

# seaweedfs_cold <command…> — stop seaweedfs, run <command…> with it stopped, then start it again and
# wait until it accepts writes. Returns the command's status, or 1 when seaweedfs does not come back.
seaweedfs_cold() {
  local rc=0
  dc stop seaweedfs < /dev/null > /dev/null || return 1
  "$@" || rc=$?
  dc start seaweedfs < /dev/null > /dev/null || { err "seaweedfs did not start again"; return 1; }
  wait_healthy seaweedfs 180 || return 1
  return "$rc"
}
