#!/usr/bin/env bash
# Checks the specs in openspec/. The `specs` job in .github/workflows/ci.yml
# runs the same checks in CI; see "Specs" in CONTRIBUTING.md.
# Needs Node 22.20.0 or later; OpenSpec is installed into bin/ (gitignored).
set -euo pipefail
cd "$(dirname "$0")/.."

version=2.4.1
dir=bin/openspec-$version
export OPENSPEC_TELEMETRY=0 DO_NOT_TRACK=1

node -e 'const [a, b] = process.versions.node.split(".").map(Number);
if (a < 22 || (a === 22 && b < 20)) { console.error(`Node 22.20.0 or later is needed, found ${process.versions.node}`); process.exit(1) }'

if [ ! -x "$dir/node_modules/.bin/openspec" ]; then
  npm install --prefix "$dir" --no-save --ignore-scripts --no-audit --no-fund "@fission-ai/openspec@$version"
fi
openspec=$dir/node_modules/.bin/openspec

# Run all three, so that one run shows everything that is wrong.
failed=0
check() {
  echo "== $1"
  shift
  "$@" || { echo "FAIL"; failed=1; }
}
no_open_changes() {
  local open
  open=$(find openspec/changes -mindepth 1 -maxdepth 1 ! -name archive)
  [ -z "$open" ] || { echo "not archived: $open"; return 1; }
}
check "specs and changes are valid" "$openspec" validate --all --strict --no-interactive
check "archived changes have every task ticked" "$openspec" validate --archived --no-interactive
check "openspec/changes holds only archive/" no_open_changes
exit "$failed"
