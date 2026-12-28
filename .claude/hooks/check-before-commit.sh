#!/usr/bin/env bash
#
# PreToolUse hook (Bash): before a `git commit`, run `pixi run check`. If it fails, block the
# commit and send the failure back to Claude (exit 2), so nothing red reaches the history.
#
# A PreToolUse hook runs before the command does, so it sees the tree as it was *before* that
# Bash call. Make edits and the commit in separate calls, or the check won't see the edits.
# If it runs out of time, or fails to run at all, "onFailure" in settings.json blocks the command too.
# Silent no-op (exit 0) when the pixi env isn't installed, the project defines no `check`
# task, or the command isn't a commit.
#
set -uo pipefail

root="${CLAUDE_PROJECT_DIR:-$PWD}"
bin="$root/.pixi/envs/default/bin"
[[ -x "$bin/python" ]] && command -v pixi >/dev/null 2>&1 || exit 0

is_commit="$("$bin/python" -c '
import json, re, sys
cmd = json.load(sys.stdin).get("tool_input", {}).get("command", "")
print("yes" if re.search(r"(^|[\s;&|(])git(\s+-[cC]\s*\S+)*\s+commit\b", cmd) else "no")
' 2>/dev/null)" || exit 0
[[ "$is_commit" == yes ]] || exit 0

cd "$root" || exit 0
pixi task list 2>/dev/null | awk '{ print $1 }' | grep -qx check || exit 0
if ! out="$(pixi run check 2>&1)"; then
  printf 'Commit blocked: `pixi run check` failed. Fix it, then commit again.\n%s\n' \
    "$(tail -n 40 <<<"$out")" >&2
  exit 2
fi
exit 0
