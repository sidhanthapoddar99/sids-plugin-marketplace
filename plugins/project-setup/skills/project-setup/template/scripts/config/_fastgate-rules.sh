# shellcheck shell=bash
# config/_fastgate-rules.sh — the fastgate rules of `ctl check`, sourced by check.sh, which gives it
# fail, pass, exception_recorded and source_manifests. The config itself is fastgate's: its skill says
# how to write it. These rules hold only what this repo's ctl needs of it.

# toml_section <file> <table> — the lines of one table, without comments
toml_section() {
  awk -v want="[$2]" '/^[[:space:]]*\[/ { here = $0; sub(/^[[:space:]]+/, "", here); sub(/[[:space:]]*(#.*)?$/, "", here); on = (here == want); next }
    on { sub(/[[:space:]]*#.*/, ""); print }' "$1"
}

if [[ ! -f fastgate.toml ]]; then fail "fastgate.toml missing — copy it from the template and follow the steps in its comments"
elif ! fastgate_set_up; then fail "$FASTGATE_NOT_SET_UP"
else
  contract="" contract_file=""
  for f in fastgate.toml .fastgate/boundaries/*.toml; do
    [[ -f $f ]] || continue
    while IFS= read -r target; do
      body=$(toml_section "$f" "$target")
      ! grep -qE 'command[[:space:]]*=[[:space:]]*\[[^]]*"(\./)?ctl"[[:space:]]*,[[:space:]]*"check"' <<< "${body//$'\n'/ }" || { contract=$body; contract_file="$f [$target]"; }
    done < <(sed -nE 's/^[[:space:]]*\[(target\.[^]]+)\].*/\1/p' "$f")
  done
  if [[ -z $contract_file ]]; then fail "no fastgate target runs ctl check, so the gate never proves this contract — the fastgate skill's starter has one"
  else
    # ctl check reads the ignored .env, Docker and the storage folders, which no stored pass can notice
    grep -qE '^cache-inputs[[:space:]]*=[[:space:]]*"never"' <<< "$contract" \
      || fail "$contract_file runs ctl check, which reads what no stored pass can notice — give it cache-inputs = \"never\""
  fi
  if (( ${#source_manifests[@]} )); then
    without=$(toml_section fastgate.toml gate | tr '\n' ' ' | sed -nE 's/.*without[[:space:]]*=[[:space:]]*\[([^]]*)\].*/\1/p')
    for rung in lint typecheck; do
      [[ $without == *"\"$rung\""* ]] || continue
      exception_recorded "gate-without $rung" || fail "fastgate.toml: [gate] without names $rung, but apps/ holds code — add each app's $rung unit (the fastgate skill's templates), then take $rung out"
    done
    [[ -z $contract_file ]] || grep -qE '^rung[[:space:]]*=[[:space:]]*"check"' <<< "$contract" \
      || fail "$contract_file stands in for the tests — add the apps' test targets, then give it rung = \"check\""
  fi
  pass "ctl check is a fastgate target that keeps no pass · no app goes unlinted or unchecked"
fi
