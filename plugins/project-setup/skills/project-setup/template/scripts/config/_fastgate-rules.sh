# shellcheck shell=bash
# config/_fastgate-rules.sh — the fastgate rules of `ctl check`, sourced by check.sh, which gives it fail
# and pass. The config's shape is fastgate's own: its skill says how to write it, and `fastgate check`
# proves it. ctl asks only that it is set up and new enough for the steps in the template's fastgate.toml.

FASTGATE_OLDEST=0.7.0   # the oldest a new project should start on

if [[ ! -f fastgate.toml ]]; then fail "fastgate.toml missing — copy it from the template and follow the steps in its comments"
elif ! fastgate_set_up; then fail "$FASTGATE_NOT_SET_UP"
else
  need=$(sed -nE 's/^min-version[[:space:]]*=[[:space:]]*"([0-9.]+)".*/\1/p' fastgate.toml | head -1)
  if [[ -z $need ]]; then fail "fastgate.toml sets no min-version — set [general] min-version to $FASTGATE_OLDEST or newer"
  elif [[ $(printf '%s\n' "$FASTGATE_OLDEST" "$need" | sort -V | head -1) != "$FASTGATE_OLDEST" ]]; then
    fail "fastgate.toml: min-version $need is older than $FASTGATE_OLDEST, the oldest this check accepts — raise it, and ask the user before you run 'fastgate update'"
  else pass "fastgate.toml is set up · min-version $need"
  fi
fi
