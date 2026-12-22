#!/usr/bin/env bash
#
# PreToolUse hook (Edit|Write|NotebookEdit): refuse to change a file marked frozen, and tell
# Claude why (exit 2). It catches the edit tools only, not a Bash `sed -i` or redirect: it
# guards against accidents, not intent. Silent no-op for new files and unmarked ones.
#
# A file is frozen when one of its first five lines contains the marker (the word FROZEN
# followed by a colon), for example:
#     <!-- FROZEN: decision rule for the next run, fixed before it started -->
#
set -uo pipefail

root="${CLAUDE_PROJECT_DIR:-$PWD}"
py="$root/.pixi/envs/default/bin/python"
[[ -x "$py" ]] || py="$(command -v python3 || true)"
[[ -n "$py" ]] || exit 0

path="$("$py" -c '
import json, sys
ti = json.load(sys.stdin).get("tool_input", {})
print(ti.get("file_path") or ti.get("notebook_path") or "")
' 2>/dev/null)" || exit 0
[[ -n "$path" && -f "$path" ]] || exit 0

if marker="$(head -n 5 "$path" | grep -m1 'FROZEN:')"; then
  cat >&2 <<MSG
Refused: $path is frozen. Its marker line says:
  ${marker#"${marker%%[![:space:]]*}"}
It records something fixed in advance, so it must not change. Leave it as it is. If it really
has to change, stop and ask the owner. Only with the owner's say-so in this task may you
remove the marker line, and then you must say so in your report.
MSG
  exit 2
fi
exit 0
