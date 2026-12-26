# SCLERO37 Local CircleBot Loops — Hard Operational Note

> **CRITICAL RULE:** CircleBot copies every `--script-file` into its private store (`~/.gui-circlebot/plugins/automations/scripts/<loopId>/`) when a loop is created.
> **Editing a `.py` file in `scripts/loops/` does NOT update the running schedule until you run `./scripts/loops/sync_loops.sh`.**
>
> Always run local loops ONLY — never `--cloud` — because `db/research.sqlite` lives privately on `/Volumes/G-DRIVE SSD`.

## Active Loops (`project: proj_vvhbgczp6z`, `Europe/London`)

| Name | Loop ID | Schedule | Script |
|---|---|---|---|
| `sclero-eval-gate` | `auto_pkp5b0zfe0c` | `30 6 * * *` (Daily 06:30, P1) | `sclero_eval_gate.py` |
| `sclero-retraction-watch` | `auto_ydnp8xa0qp0` | `0 7 * * 1` (Mon 07:00, P1) | `sclero_retraction_watch.py` |
| `sclero-adversarial-pair` | `auto_pnky8b_nwgs` | `0 8 * * *` (Daily 08:00, P2) | `sclero_adversarial_pair.py` |
| `sclero-frontier-sweep` | `auto_cggzkat5pha` | `0 7 * * 2,5` (Tue/Fri 07:00, P2) | `sclero_frontier_sweep.py` |
| `sclero-data-layer-refresh` | `auto_h7fv7v88ed8` | `0 5 * * 0` (Sun 05:00, P3) | `sclero_data_layer_refresh.py` |
| `sclero-verdict-nudge` | `auto_jwdae_knvje` | `0 16 * * 5` (Fri 16:00, P2) | `sclero_verdict_nudge.py` |

*(Paused legacy Pass-1 loop: `auto_uotn9vnqhgq` — keep paused until `verdicts > 0` and Pass-2 pairing catches up.)*

## One-Command Sync After Any Script Edit

```bash
cd "/Volumes/G-DRIVE SSD/SCLERO37-rebuild" && ./scripts/loops/sync_loops.sh
```
