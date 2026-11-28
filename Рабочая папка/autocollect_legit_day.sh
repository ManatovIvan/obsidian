#!/bin/bash
# Unattended all-day LEGITIMATE-ONLY collection: router + microPC acting as a
# real associated Wi-Fi client, no ESP32/attack involved. Long back-to-back
# "quiet" captures to enrich the legit class (the known bottleneck: attack
# floods vastly outnumber legit packets in the dataset so far).
#
# Runs independently of any Claude Code session -- launch with nohup so it
# survives regardless of whether an agent session is active.
#
# A single hiccup (microPC wifi dropped, HackRF missing) must not kill the
# rest of the day -- every failure is logged and the loop moves on.

set -u

PROJECT_DIR="/media/igr/55e8da22-e7e0-4889-9047-3caeebed42ab/hackrf_poc"
VENV="$PROJECT_DIR/.venv/bin/activate"
OUT_DIR="$PROJECT_DIR/dataset/raw"
LOG_DIR="$PROJECT_DIR/logs"
SESSION_LEN_S=900        # 15 minutes of quiet per session
GAP_S=30                 # short pause between sessions (metadata write, re-check link)
STOP_AT_HOUR=18          # do not START a new session at/after this local hour
MICROPC_HOST="192.168.100.100"
# Логин/пароль микро-ПК в репозитории не хранятся: задайте MICROPC_USER и MICROPC_PASS в окружении.
MICROPC_USER="${MICROPC_USER:?задайте MICROPC_USER}"
MICROPC_PASS="${MICROPC_PASS:?задайте MICROPC_PASS}"
ROUTER_SSID="urfu"

mkdir -p "$OUT_DIR" "$LOG_DIR"
source "$VENV"
cd "$PROJECT_DIR"

log() { echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*"; }

ssh_micropc() {
    sshpass -p "$MICROPC_PASS" ssh -o StrictHostKeyChecking=no -o ConnectTimeout=5 \
        "${MICROPC_USER}@${MICROPC_HOST}" "$@"
}

ensure_micropc_associated() {
    local link
    link=$(ssh_micropc "iw dev wlan0 link 2>&1")
    if echo "$link" | grep -q "Connected to"; then
        return 0
    fi
    log "microPC not associated (link: $(echo "$link" | head -1)) -- reconnecting"
    ssh_micropc "echo $MICROPC_PASS | sudo -S nmcli connection up $ROUTER_SSID" > /dev/null 2>&1
    sleep 3
    link=$(ssh_micropc "iw dev wlan0 link 2>&1")
    echo "$link" | grep -q "Connected to"
}

log "=== autocollect_legit_day.sh started (pid $$) ==="
cycle=0
while true; do
    hour=$(date +%H); hour=$((10#$hour))
    if [ "$hour" -ge "$STOP_AT_HOUR" ]; then
        log "reached stop hour ($hour) -- exiting cleanly"
        break
    fi

    cycle=$((cycle + 1))

    if ! hackrf_info > /dev/null 2>&1; then
        log "cycle $cycle: HackRF not found -- skipping, retry in ${GAP_S}s"
        sleep "$GAP_S"
        continue
    fi

    free_gb=$(df --output=avail -BG "$OUT_DIR" | tail -1 | tr -dc '0-9')
    if [ "$free_gb" -lt 20 ]; then
        log "cycle $cycle: only ${free_gb}GB free -- STOPPING (manual cleanup needed)"
        break
    fi

    if ! ping -c1 -W2 "$MICROPC_HOST" > /dev/null 2>&1; then
        log "cycle $cycle: microPC unreachable over eno1 -- skipping, retry in ${GAP_S}s"
        sleep "$GAP_S"
        continue
    fi

    if ! ensure_micropc_associated; then
        log "cycle $cycle: could not get microPC associated to $ROUTER_SSID -- skipping, retry in ${GAP_S}s"
        sleep "$GAP_S"
        continue
    fi

    ts=$(date +%Y%m%d_%H%M%S)
    out="$OUT_DIR/legit_${ts}"
    log "cycle $cycle: microPC associated, recording ${SESSION_LEN_S}s -> $out"

    python3 collect_session.py --out "$out" --phase "quiet:${SESSION_LEN_S}" \
        >> "$LOG_DIR/autocollect_legit_$(date +%Y%m%d).log" 2>&1
    status=$?

    if [ $status -ne 0 ]; then
        log "cycle $cycle: collect_session.py exited with code $status (see log) -- continuing"
    else
        log "cycle $cycle: done"
    fi

    sleep "$GAP_S"
done

log "=== autocollect_legit_day.sh finished ==="
