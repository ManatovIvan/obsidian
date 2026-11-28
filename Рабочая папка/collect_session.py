#!/usr/bin/env python3
"""
Orchestrates one HackRF recording session interleaving "quiet" (router-only)
and "attack" (Marauder deauth) windows, with precise self-triggered ground
truth (we know exactly when each window starts/stops because we send the
serial commands ourselves).

Output per session:
  <out>.bin        raw HackRF IQ (int8 interleaved I/Q, as written by hackrf_transfer)
  <out>.meta.json  session metadata: capture params + window list with labels
                   and (start_sample, end_sample) offsets into the .bin file

Usage example:
  python3 collect_session.py --out dataset/raw/session_0001 \
      --devices /dev/ttyUSB0=old_esp32 /dev/ttyUSB1=cyd \
      --phase quiet:5 --phase attack:old_esp32:5 --phase quiet:5 \
      --phase attack:cyd:5 --phase quiet:5
"""
import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import serial

SAMPLE_RATE = 20_000_000
BYTES_PER_SAMPLE = 2  # interleaved int8 I + int8 Q
FREQ_HZ = 2_472_000_000  # channel 13


def parse_phase(spec):
    """'quiet:5' -> (5.0, 'quiet', None) ; 'attack:old_esp32:5' -> (5.0, 'attack', 'old_esp32')"""
    parts = spec.split(":")
    if parts[0] == "quiet":
        return float(parts[1]), "quiet", None
    elif parts[0] == "attack":
        return float(parts[2]), "attack", parts[1]
    raise ValueError(f"bad phase spec: {spec}")


def parse_devices(specs):
    """['/dev/ttyUSB0=old_esp32', ...] -> {'old_esp32': '/dev/ttyUSB0'}"""
    out = {}
    for s in specs:
        port, name = s.split("=")
        out[name] = port
    return out


class MarauderDevice:
    def __init__(self, port):
        self.port = port
        self.ser = serial.Serial(port, 115200, timeout=0.5)
        time.sleep(0.3)
        self.ser.reset_input_buffer()

    def cmd(self, c, wait=0.3):
        self.ser.write((c + "\n").encode())
        time.sleep(wait)
        return self.ser.read(self.ser.in_waiting or 4000).decode(errors="replace")

    def ensure_target(self, bssid, channel, essid):
        self.cmd("clearlist -a", 0.3)
        self.cmd(f"add -a -b {bssid} -ch {channel} -e {essid}", 0.5)

    def start_deauth(self, retries=2):
        for attempt in range(retries + 1):
            resp = self.cmd("attack -t deauth", 1.0)
            if "Sending to broadcast" in resp:
                return resp
            if attempt < retries:
                print(f"    [!] {self.port}: no attack confirmation, retrying "
                      f"({attempt + 1}/{retries})...")
                self.cmd("stopscan", 0.3)
                time.sleep(0.3)
        print(f"    [!] {self.port}: attack still unconfirmed after {retries} retries")
        return resp

    def stop(self):
        return self.cmd("stopscan", 0.3)

    def close(self):
        self.ser.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, help="output path prefix (no extension)")
    ap.add_argument("--devices", nargs="*", default=[], help="PORT=NAME pairs, e.g. /dev/ttyUSB0=old_esp32")
    ap.add_argument("--phase", action="append", required=True,
                     help="quiet:SECONDS or attack:DEVICE_NAME:SECONDS, repeatable, in order")
    ap.add_argument("--bssid", default="28:28:5d:e0:6c:c6")
    ap.add_argument("--essid", default="urfu")
    ap.add_argument("--channel", type=int, default=13)
    ap.add_argument("--lna", type=int, default=16)
    ap.add_argument("--vga", type=int, default=0)
    ap.add_argument("--settle", type=float, default=1.5, help="seconds to let hackrf_transfer spin up before first phase")
    ap.add_argument("--tail", type=float, default=1.0, help="extra seconds of capture after last phase")
    args = ap.parse_args()

    phases = [parse_phase(p) for p in args.phase]
    devices_ports = parse_devices(args.devices)
    needed_devices = {name for (_, kind, name) in phases if kind == "attack"}
    missing = needed_devices - set(devices_ports)
    if missing:
        sys.exit(f"phases reference undeclared devices: {missing}")

    total_phase_s = sum(d for d, _, _ in phases)
    total_capture_s = args.settle + total_phase_s + args.tail
    n_samples = int(total_capture_s * SAMPLE_RATE)

    out_bin = Path(args.out).with_suffix(".bin")
    out_bin.parent.mkdir(parents=True, exist_ok=True)

    print(f"[+] opening Marauder devices: {devices_ports}")
    devices = {name: MarauderDevice(port) for name, port in devices_ports.items()}
    for name, dev in devices.items():
        dev.ensure_target(args.bssid, args.channel, args.essid)
        print(f"    {name} ({dev.port}): target set to {args.essid} ch{args.channel}")
        time.sleep(0.5)  # let this board settle before touching the next one

    print(f"[+] starting hackrf_transfer: {total_capture_s:.1f}s -> {out_bin}")
    proc = subprocess.Popen(
        ["hackrf_transfer", "-r", str(out_bin), "-f", str(FREQ_HZ), "-s", str(SAMPLE_RATE),
         "-l", str(args.lna), "-g", str(args.vga), "-n", str(n_samples)],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    )
    t0 = time.time()
    time.sleep(args.settle)

    windows = []
    t_cursor = time.time() - t0
    for dur, kind, dev_name in phases:
        w_start = time.time() - t0
        if kind == "attack":
            resp = devices[dev_name].start_deauth()
            print(f"[attack:{dev_name}] t={w_start:.2f}s dur={dur}s :: {resp.strip().splitlines()[:2]}")
        else:
            print(f"[quiet] t={w_start:.2f}s dur={dur}s")
        time.sleep(dur)
        w_end = time.time() - t0
        if kind == "attack":
            devices[dev_name].stop()
        windows.append(dict(
            label=kind, device=dev_name,
            t_start_s=w_start, t_end_s=w_end,
            sample_start=int(w_start * SAMPLE_RATE),
            sample_end=int(w_end * SAMPLE_RATE),
        ))

    time.sleep(args.tail)
    out, _ = proc.communicate(timeout=20)
    t_total = time.time() - t0
    print("[+] hackrf_transfer finished:")
    print(out[-500:])

    for dev in devices.values():
        dev.close()

    meta = dict(
        bin_file=out_bin.name,
        sample_rate=SAMPLE_RATE,
        freq_hz=FREQ_HZ,
        bytes_per_sample=BYTES_PER_SAMPLE,
        lna_gain=args.lna,
        vga_gain=args.vga,
        bssid=args.bssid,
        essid=args.essid,
        channel=args.channel,
        capture_started_unix=t0,
        capture_duration_s=t_total,
        n_samples_requested=n_samples,
        windows=windows,
    )
    meta_path = Path(args.out).with_suffix(".meta.json")
    meta_path.write_text(json.dumps(meta, indent=2))
    print(f"[+] wrote metadata: {meta_path}")
    print(f"[+] windows: {len(windows)}")
    verify_windows(out_bin, windows)


def verify_windows(bin_path, windows, min_ratio=2.0):
    """Sanity check: every attack window should show a clear power increase
    over the surrounding quiet baseline. Flags (doesn't block) suspicious
    windows -- e.g. a Marauder command that silently failed to fire (seen
    intermittently; start_deauth() retries but this is the last line of
    defense to catch a session-level failure before it's baked into the dataset)."""
    CHUNK_SAMPLES = 20_000_000  # 40MB per chunk (int8 I/Q) -- keeps this safe for
                                 # arbitrarily long windows (e.g. multi-minute
                                 # router-only captures), not just the few-second
                                 # quiet/attack windows this was originally written for
    quiet_amps = []
    results = []
    for w in windows:
        n = w["sample_end"] - w["sample_start"]
        total = 0.0
        count = 0
        with open(bin_path, "rb") as f:
            f.seek(w["sample_start"] * 2)
            remaining = n
            while remaining > 0:
                take = min(CHUNK_SAMPLES, remaining)
                raw = np.frombuffer(f.read(take * 2), dtype=np.int8)
                if len(raw) == 0:
                    break
                amp = np.sqrt(raw[0::2].astype(np.float32) ** 2 + raw[1::2].astype(np.float32) ** 2)
                total += float(amp.sum())
                count += len(amp)
                remaining -= take
        mean_amp = total / count if count else 0.0
        results.append((w, mean_amp))
        if w["label"] == "quiet":
            quiet_amps.append(mean_amp)

    baseline = np.mean(quiet_amps) if quiet_amps else 0.0
    print(f"    baseline (quiet) mean amplitude: {baseline:.2f}")
    for w, mean_amp in results:
        flag = ""
        if w["label"] == "attack" and baseline > 0 and mean_amp < baseline * min_ratio:
            flag = "  <-- WARNING: no clear power increase, attack may not have fired"
        print(f"    {w['label']:6s} {w['device'] or '-':10s} "
              f"[{w['t_start_s']:.2f}s .. {w['t_end_s']:.2f}s] mean_amp={mean_amp:.2f}{flag}")


if __name__ == "__main__":
    main()
