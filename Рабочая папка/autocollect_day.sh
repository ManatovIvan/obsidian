#!/bin/bash
# Unattended all-day data collection loop. Runs independently of any Claude
# Code session -- launch with nohup/cron so it survives regardless of whether
# an agent session is active.
#
# Fixed session structure (do not change -- must stay identical across the
# whole dataset for homogeneity, per 2026-09-28 agreement):
#   quiet:5 -> attack:old_esp32:3 -> quiet:5 -> attack:cyd:3 -> quiet:5
#
# A single hiccup (device unplugged, port renumbered, attack didn't fire)
# must not kill the rest of the day -- every failure is logged and the loop
# moves on to the next cycle.
#
# Usage:
#   nohup ./autocollect_day.sh > logs/autocollect_$(date +%Y%m%d).log 2>&1 &
#   (or via cron, see setup_cron.sh)

set -u  # (deliberately NOT -e: one failed session must not abort the loop)

PROJECT_DIR="/media/igr/55e8da22-e7e0-4889-9047-3caeebed42ab/hackrf_poc"
VENV="$PROJECT_DIR/.venv/bin/activate"
OUT_DIR="$PROJECT_DIR/dataset/raw"
LOG_DIR="$PROJECT_DIR/logs"
INTERVAL_S=1200          # 20 minutes between session starts
STOP_AT_HOUR=23          # don't start new sessions after this local hour
START_AT_HOUR=6          # don't start new sessions before this local hour

mkdir -p "$OUT_DIR" "$LOG_DIR"
source "$VENV"
cd "$PROJECT_DIR"

log() { echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*"; }

# Old ESP32 = MAC 30:AE:A4:97:93:88, CYD = MAC B0:CB:D8:D6:2D:A8.
# Port numbering (/dev/ttyUSB0 vs 1) is NOT stable across reconnects/reboots --
# always resolve by MAC right before each session, never hardcode.
resolve_ports() {
    local old_esp32_port="" cyd_port=""
    for p in /dev/ttyUSB*; do
        [ -e "$p" ] || continue
        mac=$(timeout 10 python3 -m esptool --port "$p" chip-id 2>/dev/null \
              | grep -oE "MAC:[[:space:]]*[0-9a-fA-F:]+" | head -1 | awk '{print $2}')
        case "$(echo "$mac" | tr 'a-f' 'A-F')" in
            30:AE:A4:97:93:88) old_esp32_port="$p" ;;
            B0:CB:D8:D6:2D:A8) cyd_port="$p" ;;
        esac
    done
    echo "$old_esp32_port $cyd_port"
}

log "=== autocollect_day.sh started (pid $$) ==="
cycle=0
while true; do
    hour=$(date +%H)
    hour=$((10#$hour))
    if [ "$hour" -lt "$START_AT_HOUR" ] || [ "$hour" -ge "$STOP_AT_HOUR" ]; then
        log "outside collection hours ($hour), sleeping 10 min"
        sleep 600
        continue
    fi

    cycle=$((cycle + 1))
    ts=$(date +%Y%m%d_%H%M%S)
    read -r old_port cyd_port < <(resolve_ports)

    if [ -z "$old_port" ] || [ -z "$cyd_port" ]; then
        log "cycle $cycle: MISSING DEVICE (old_esp32='$old_port' cyd='$cyd_port') -- skipping, will retry next cycle"
        sleep "$INTERVAL_S"
        continue
    fi

    if ! hackrf_info > /dev/null 2>&1; then
        log "cycle $cycle: HackRF not found -- skipping, will retry next cycle"
        sleep "$INTERVAL_S"
        continue
    fi

    free_gb=$(df --output=avail -BG "$OUT_DIR" | tail -1 | tr -dc '0-9')
    if [ "$free_gb" -lt 20 ]; then
        log "cycle $cycle: only ${free_gb}GB free on disk -- STOPPING (manual cleanup needed)"
        break
    fi

    out="$OUT_DIR/auto_${ts}"
    log "cycle $cycle: old_esp32=$old_port cyd=$cyd_port -> $out"

    python3 collect_session.py --out "$out" \
        --devices "${old_port}=old_esp32" "${cyd_port}=cyd" \
        --phase quiet:5 --phase attack:old_esp32:3 --phase quiet:5 \
        --phase attack:cyd:3 --phase quiet:5 \
        >> "$LOG_DIR/autocollect_$(date +%Y%m%d).log" 2>&1
    status=$?

    if [ $status -ne 0 ]; then
        log "cycle $cycle: collect_session.py exited with code $status (see log) -- continuing"
    else
        log "cycle $cycle: done"
    fi

    sleep "$INTERVAL_S"
done
