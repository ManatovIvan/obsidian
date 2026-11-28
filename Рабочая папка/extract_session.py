#!/usr/bin/env python3
"""
Extract labeled packets from a collect_session.py recording.

For each window in <session>.meta.json (quiet / attack:<device>), slices the
matching span out of <session>.bin, runs the amplitude-threshold burst
detector (same algorithm as the original extract_packets.py: threshold=15,
MIN_GAP=100, 256-sample packets, power filter=2000), and labels every
extracted packet with the window's ground truth (self-triggered, not
RF-decoded) plus session/device metadata for honest session-based splitting
later.

Output: <session>_packets.npz containing:
  packets   : complex64[N, 256]
  label     : int8[N]      0 = legit (quiet window), 1 = attack
  device    : object[N]    None for legit, device name for attack
  session   : object[N]    session name (bin_file stem), for grouping
  window_idx: int32[N]     index into meta['windows']
"""
import argparse
import json
from pathlib import Path

import numpy as np

try:
    import torch
    _TORCH_DEVICE = torch.device("cuda") if torch.cuda.is_available() else None
except ImportError:
    torch = None
    _TORCH_DEVICE = None

PACKET_LEN = 256
POWER_THRESHOLD = 2000

# --- Barker-11 (802.11 DSSS) matched-filter packet localization ---
# Same role as Schmidl-Cox for OFDM: finds the start of the sync preamble so
# every extracted 256-sample window is aligned to the actual frame, not to
# an arbitrary amplitude-threshold crossing. Validated against a
# known-ground-truth deauth window (see tools/gr_flow/dsss_detect.py):
# peak correlation ~1.6 inside real bursts vs ~0.13 noise floor.
BARKER11 = np.array([1, 1, 1, -1, -1, -1, 1, -1, -1, 1, -1], dtype=np.float64)
CHIP_RATE = 11e6
MIN_RUN_SYMBOLS = 20
# Absolute threshold on the normalized correlation magnitude (NOT relative to
# the peak seen in a given window -- that only works when one window = one
# short capture; for chunked processing of arbitrarily long windows we need a
# fixed bar). Validated in tools/gr_flow/dsss_detect.py against known
# ground-truth: real Barker-spread bursts peak ~1.6, noise floor ~0.13-0.15.
CORR_THRESHOLD_ABS = 0.4
CHUNK_SAMPLES = 20_000_000  # ~1s of I/Q at 20 Msps -- keeps memory bounded
                            # regardless of window length (short attack/quiet
                            # windows or a multi-minute router-only capture)


def make_barker_reference(sample_rate):
    samples_per_chip = sample_rate / CHIP_RATE
    symbol_len = int(round(11 * samples_per_chip))
    idx = (np.arange(symbol_len) / samples_per_chip).astype(int).clip(0, 10)
    return BARKER11[idx].astype(np.complex64), symbol_len


def load_iq(bin_path, sample_start, sample_end):
    """Read a slice of interleaved int8 I/Q samples as complex64.
    Only safe for short (few-second) windows -- see load_iq_chunks for
    anything that might be long."""
    n = sample_end - sample_start
    with open(bin_path, "rb") as f:
        f.seek(sample_start * 2)
        raw = np.frombuffer(f.read(n * 2), dtype=np.int8)
    iq = raw[0::2].astype(np.float32) + 1j * raw[1::2].astype(np.float32)
    return iq


def load_iq_chunks(bin_path, sample_start, sample_end, chunk_samples=CHUNK_SAMPLES, overlap=256):
    """Yield (global_offset, iq_chunk) pairs covering [sample_start, sample_end),
    each chunk overlapping the previous by `overlap` samples so a burst
    straddling a chunk boundary is still fully visible in at least one chunk."""
    n_total = sample_end - sample_start
    pos = 0
    with open(bin_path, "rb") as f:
        while pos < n_total:
            read_start = max(0, pos - overlap) if pos > 0 else 0
            take = min(chunk_samples, n_total - read_start)
            f.seek((sample_start + read_start) * 2)
            raw = np.frombuffer(f.read(take * 2), dtype=np.int8)
            if len(raw) == 0:
                break
            iq = raw[0::2].astype(np.float32) + 1j * raw[1::2].astype(np.float32)
            yield read_start, iq
            pos = read_start + take


def _corr_mag_cpu(iq, ref_real, ref_energy, symbol_len):
    corr = np.correlate(iq, ref_real, mode="valid")
    return np.abs(corr) / np.sqrt(ref_energy * np.mean(np.abs(iq) ** 2) * symbol_len + 1e-9)


def _corr_mag_gpu(iq, ref_real, ref_energy, symbol_len):
    """The Barker reference is real-valued, so complex correlation against it
    decomposes into two independent real convolutions (I and Q channels) --
    no complex-dtype conv support needed. torch.conv1d is cross-correlation
    (no kernel flip), matching np.correlate's semantics exactly."""
    xi = torch.from_numpy(iq.real).to(_TORCH_DEVICE, dtype=torch.float32).view(1, 1, -1)
    xq = torch.from_numpy(iq.imag).to(_TORCH_DEVICE, dtype=torch.float32).view(1, 1, -1)
    w = torch.from_numpy(ref_real).to(_TORCH_DEVICE, dtype=torch.float32).view(1, 1, -1)
    ci = torch.nn.functional.conv1d(xi, w)
    cq = torch.nn.functional.conv1d(xq, w)
    mean_power = float((xi * xi + xq * xq).mean().item())
    mag = torch.sqrt(ci * ci + cq * cq) / (ref_energy * mean_power * symbol_len + 1e-9) ** 0.5
    return mag.view(-1).cpu().numpy()


def find_burst_starts(iq, sample_rate, min_run_symbols=MIN_RUN_SYMBOLS,
                       corr_threshold_abs=CORR_THRESHOLD_ABS, use_gpu=None):
    """Return the start sample of every sustained Barker-correlation run
    (i.e. every DSSS preamble) found in iq."""
    ref, symbol_len = make_barker_reference(sample_rate)
    ref_real = ref.real.astype(np.float32)  # Barker chips are +-1, imag part is 0
    ref_energy = float(np.sum(ref_real ** 2))
    if len(iq) <= len(ref):
        return []

    if use_gpu is None:
        use_gpu = _TORCH_DEVICE is not None
    if use_gpu and _TORCH_DEVICE is not None:
        mag = _corr_mag_gpu(iq, ref_real, ref_energy, symbol_len)
    else:
        mag = _corr_mag_cpu(iq, ref_real, ref_energy, symbol_len)

    above = mag > corr_threshold_abs
    gap_budget = symbol_len * 3
    # Vectorized run-grouping (equivalent to the old pure-Python loop over
    # every hit index, just without the per-sample Python overhead -- matters
    # for live/real-time chunks where this used to dominate wall-clock time
    # even though the GPU correlation itself was fast).
    idx = np.where(above)[0]
    if idx.size == 0:
        return []
    break_points = np.where(np.diff(idx) > gap_budget)[0] + 1
    groups = np.split(idx, break_points)
    min_len = min_run_symbols * symbol_len
    return [g[0] for g in groups if g[-1] - g[0] > min_len]


def extract_packets(bin_path, sample_start, sample_end, sample_rate, packet_len=PACKET_LEN,
                     use_gpu=None):
    """Chunked, memory-safe extraction: works the same whether the window is
    3 seconds or 15 minutes long."""
    all_packets = []
    last_global_start = -(10 ** 9)
    _, symbol_len = make_barker_reference(sample_rate)
    min_gap = symbol_len * 3
    for offset, iq_chunk in load_iq_chunks(bin_path, sample_start, sample_end):
        starts = find_burst_starts(iq_chunk, sample_rate, use_gpu=use_gpu)
        for s in starts:
            g = offset + s  # position relative to window start
            if g - last_global_start < min_gap:
                continue  # duplicate: same burst seen again in the overlap region
            if s + packet_len > len(iq_chunk):
                continue  # packet would run past this chunk; it'll be caught
                          # whole in the next chunk thanks to the overlap
            all_packets.append(iq_chunk[s:s + packet_len].copy())
            last_global_start = g
    return np.array(all_packets) if all_packets else np.zeros((0, packet_len), dtype=np.complex64)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("meta_json", help="path to <session>.meta.json")
    ap.add_argument("--out", default=None, help="output .npz path (default: alongside input)")
    ap.add_argument("--cpu-only", action="store_true",
                     help="force CPU correlation even if a GPU is available "
                          "(useful to run extra workers alongside GPU-bound ones "
                          "on unused CPU cores)")
    args = ap.parse_args()
    use_gpu = False if args.cpu_only else None

    meta_path = Path(args.meta_json)
    meta = json.loads(meta_path.read_text())
    bin_path = meta_path.parent / meta["bin_file"]
    session_name = Path(meta["bin_file"]).stem

    all_packets, all_labels, all_devices, all_sessions, all_windows = [], [], [], [], []

    for wi, w in enumerate(meta["windows"]):
        s, e = w["sample_start"], w["sample_end"]
        pkts_raw = extract_packets(bin_path, s, e, meta["sample_rate"], use_gpu=use_gpu)
        if len(pkts_raw) == 0:
            print(f"  window {wi} [{w['label']}/{w['device']}]: 0 packets (raw)")
            continue
        power = np.mean(np.abs(pkts_raw) ** 2, axis=1)
        pkts = pkts_raw[power > POWER_THRESHOLD]
        print(f"  window {wi} [{w['label']:6s}/{str(w['device']):10s}]: "
              f"{len(pkts_raw)} raw -> {len(pkts)} after power filter")
        if len(pkts) == 0:
            continue
        label = 0 if w["label"] == "quiet" else 1
        all_packets.append(pkts)
        all_labels.append(np.full(len(pkts), label, dtype=np.int8))
        all_devices.append(np.full(len(pkts), w["device"] or "router", dtype=object))
        all_sessions.append(np.full(len(pkts), session_name, dtype=object))
        all_windows.append(np.full(len(pkts), wi, dtype=np.int32))

    if not all_packets:
        print("[!] no packets extracted from any window")
        return

    packets = np.concatenate(all_packets)
    labels = np.concatenate(all_labels)
    devices = np.concatenate(all_devices)
    sessions = np.concatenate(all_sessions)
    windows = np.concatenate(all_windows)

    out_path = Path(args.out) if args.out else meta_path.with_name(f"{session_name}_packets.npz")
    np.savez(out_path, packets=packets, label=labels, device=devices,
             session=sessions, window_idx=windows)

    print(f"\n[+] saved {len(packets)} packets -> {out_path}")
    print(f"    legit (router): {int((labels == 0).sum())}")
    print(f"    attack:         {int((labels == 1).sum())}")
    for dev in np.unique(devices):
        print(f"      {dev}: {int((devices == dev).sum())}")


if __name__ == "__main__":
    main()
