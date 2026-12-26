#!/usr/bin/env bash
set -euo pipefail

# Sync all 6 local SCLERO37 CircleBot Loops after editing any file in scripts/loops/.
# CircleBot copies --script-file into its private store at create/update time, so
# edits to repo files DO NOT take effect until this script runs.

PROJECT="proj_vvhbgczp6z"
DIR="/Volumes/G-DRIVE SSD/SCLERO37-rebuild/scripts/loops"

sync_one() {
  local id="$1"
  local file="$2"
  echo "Syncing $id <- $file"
  room-cli loop update "$id" --project "$PROJECT" --script-file "$DIR/$file" --interpreter python3 --json >/dev/null
}

sync_one "auto_pkp5b0zfe0c" "sclero_eval_gate.py"
sync_one "auto_ydnp8xa0qp0" "sclero_retraction_watch.py"
sync_one "auto_pnky8b_nwgs" "sclero_adversarial_pair.py"
sync_one "auto_cggzkat5pha" "sclero_frontier_sweep.py"
sync_one "auto_h7fv7v88ed8" "sclero_data_layer_refresh.py"
sync_one "auto_jwdae_knvje" "sclero_verdict_nudge.py"

echo "All 6 SCLERO37 local CircleBot loops synced."
