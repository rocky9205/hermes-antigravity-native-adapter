#!/usr/bin/env bash
set -euo pipefail

HERMES_HOME="${HERMES_HOME:-$HOME/.hermes}"
REPO_DIR="${HERMES_AGENT_DIR:-$HERMES_HOME/hermes-agent}"
PATCH_FILE="${ANTIGRAVITY_ACP_PATCH:-$HERMES_HOME/patches/antigravity-acp-runtime.patch}"
HERMES_BIN="${HERMES_BIN:-$HOME/.local/bin/hermes}"

TRACKED_PATCH_FILES=(
  "agent/agent_init.py"
  "agent/conversation_loop.py"
  "agent/interrupt_control.py"
  "agent/prompt_cache_lifecycle/edge.py"
  "agent/skills_index_delta.py"
  "agent/surface_switch.py"
  "agent/turn_context.py"
  "agent/turn_facade.py"
  "approval/__init__.py"
  "hermes_cli/runtime_provider.py"
  "run_agent.py"
)

ADDED_PATCH_FILES=(
  "approval/external_runtime.py"
  "agent/transports/antigravity_acp_session.py"
  "agent/antigravity_acp_runtime.py"
  "tests/agent/test_antigravity_acp_runtime.py"
)

usage() {
  cat <<USAGE
Usage: $(basename "$0") [--check-patch] [hermes update args...]

Safely updates Hermes Agent while preserving the dedicated antigravity_acp runtime patch:
  1. Verifies no unrelated dirty files exist in \$HERMES_HOME/hermes-agent
  2. Reverts only the antigravity_acp patch files
  3. Runs \`hermes update\`
  4. Re-applies \$HERMES_HOME/patches/antigravity-acp-runtime.patch (--3way)
  5. Compiles & runs tests/agent/test_antigravity_acp_runtime.py

Options:
  --check-patch   Test applying the patch against current HEAD in a temporary clone
  -h, --help      Show this help message
USAGE
}

if [[ "${1:-}" == "-h" || "${1:-}" == "--help" ]]; then
  usage
  exit 0
fi

if [[ ! -f "$PATCH_FILE" ]]; then
  echo "ERROR: Patch file not found: $PATCH_FILE" >&2
  exit 1
fi

if [[ ! -d "$REPO_DIR/.git" ]]; then
  echo "ERROR: Hermes repo not found: $REPO_DIR" >&2
  exit 1
fi

if [[ "${1:-}" == "--check-patch" ]]; then
  tmp_dir="$(mktemp -d)"
  trap 'rm -rf "$tmp_dir"' EXIT
  git clone --shared "$REPO_DIR" "$tmp_dir/repo" >/dev/null 2>&1
  git -C "$tmp_dir/repo" apply --check "$PATCH_FILE"
  echo "OK: Patch applies cleanly to current HEAD ($(git -C "$REPO_DIR" rev-parse --short HEAD))."
  exit 0
fi

is_managed_file() {
  local target="$1"
  local f
  for f in "${TRACKED_PATCH_FILES[@]}" "${ADDED_PATCH_FILES[@]}"; do
    if [[ "$f" == "$target" ]]; then
      return 0
    fi
  done
  return 1
}

while IFS= read -r line; do
  [[ -z "$line" ]] && continue
  path="${line:3}"
  if ! is_managed_file "$path"; then
    echo "ERROR: Unrelated dirty path in $REPO_DIR: '$path'" >&2
    echo "Please commit, stash, or clean it before running $(basename "$0")." >&2
    exit 1
  fi
done < <(git -C "$REPO_DIR" status --porcelain)

echo "[1/5] Temporarily reverting antigravity_acp patch files..."
for f in "${TRACKED_PATCH_FILES[@]}"; do
  git -C "$REPO_DIR" checkout -- "$f" 2>/dev/null || true
done
for f in "${ADDED_PATCH_FILES[@]}"; do
  rm -f "$REPO_DIR/$f"
done

echo "[2/5] Running hermes update..."
if ! "$HERMES_BIN" update "$@"; then
  echo "WARN: hermes update failed; restoring antigravity_acp patch..." >&2
  git -C "$REPO_DIR" apply --3way "$PATCH_FILE" || true
  exit 1
fi

echo "[3/5] Re-applying antigravity_acp patch..."
if ! git -C "$REPO_DIR" apply --3way "$PATCH_FILE"; then
  echo "ERROR: Patch conflict while re-applying $PATCH_FILE." >&2
  echo "Resolve conflicts in $REPO_DIR, then run tests manually." >&2
  exit 1
fi

echo "[4/5] Verifying syntax and unit tests..."
PY_BIN="$(ls -1 "$HERMES_HOME"/tools/python-*/bin/python3 2>/dev/null | head -n 1 || true)"
if [[ -z "$PY_BIN" ]]; then
  PY_BIN="$(command -v python3)"
fi

"$PY_BIN" -m py_compile \
  $(printf "$REPO_DIR/%s " "${TRACKED_PATCH_FILES[@]}" "${ADDED_PATCH_FILES[@]}")

"$PY_BIN" -I -c "
import os, sys
os.environ.setdefault('HERMES_HOME', '$HERMES_HOME')
sys.path.insert(0, '$REPO_DIR')
import hermes_bootstrap
os.chdir('$REPO_DIR')
import unittest
res = unittest.main(module='tests.agent.test_antigravity_acp_runtime', argv=['unittest', '-v'], exit=False)
sys.exit(0 if res.result.wasSuccessful() else 1)
"

echo "[5/5] Done!"
echo "If hermes-gateway.service is running, restart it with:"
echo "  sudo HERMES_HOME=$HERMES_HOME $HERMES_BIN gateway restart"
