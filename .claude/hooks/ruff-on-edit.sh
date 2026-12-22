#!/usr/bin/env bash
#
# PostToolUse hook: after an Edit/Write to a Python file, format it with ruff and report any
# remaining lint errors back to Claude (exit 2 routes stderr to Claude as feedback).
#
# Deliberately formats but does not `--fix`: an auto-fix would delete an import added one edit
# before the code that uses it. Silent no-op (exit 0) when the pixi env isn't installed yet,
# the event isn't for a file, or the file isn't Python.
#
set -uo pipefail

root="${CLAUDE_PROJECT_DIR:-$PWD}"
bin="$root/.pixi/envs/default/bin"
[[ -x "$bin/ruff" && -x "$bin/python" ]] || exit 0

path="$("$bin/python" -c '
import json, sys
print(json.load(sys.stdin).get("tool_input", {}).get("file_path", ""))
' 2>/dev/null)" || exit 0
[[ "$path" == *.py && -f "$path" ]] || exit 0

cd "$root" || exit 0
"$bin/ruff" format --quiet "$path" >/dev/null 2>&1
if ! out="$("$bin/ruff" check --quiet "$path" 2>&1)"; then
  printf 'ruff check: %s\n%s\n' "$path" "$out" >&2
  exit 2
fi
exit 0
