#!/usr/bin/env python3
"""
Proof-of-concept 802.11b (1 Mbps DSSS, Barker-11) burst detector.

Not a full PLCP/MAC decoder -- just a matched-filter correlator against the
11-chip Barker sequence, looking for the sustained train of high-magnitude
correlation peaks (one per DBPSK symbol, spaced 1 chip-sequence apart) that
marks the SYNC preamble of an 802.11b frame. This is the physical-layer
analogue of what gr-ieee802-11's sync_short/sync_long do for OFDM, but for
the legacy DSSS PHY that ESP32 raw-injection (and often real AP management
frames) actually uses.

Usage: python3 dsss_detect.py <raw_iq.bin> [--sample-rate 20e6]
"""
import sys
import argparse
import numpy as np

BARKER11 = np.array([1, 1, 1, -1, -1, -1, 1, -1, -1, 1, -1], dtype=np.float64)
CHIP_RATE = 11e6


def make_reference(sample_rate):
    """Upsample the Barker-11 chip sequence to `sample_rate` (one symbol = 11 chips)."""
    samples_per_chip = sample_rate / CHIP_RATE
    symbol_len = int(round(11 * samples_per_chip))
    # nearest-neighbour upsample of each chip
    idx = (np.arange(symbol_len) / samples_per_chip).astype(int).clip(0, 10)
    ref = BARKER11[idx].astype(np.complex64)
    return ref, symbol_len


def load_iq(path, start=None, end=None):
    data = np.fromfile(path, dtype=np.int8, count=(end - start) * 2 if end else -1,
                        offset=start * 2 if start else 0)
    i = data[0::2].astype(np.float32)
    q = data[1::2].astype(np.float32)
    return i + 1j * q


def detect(iq, sample_rate, min_run_symbols=20, corr_threshold_frac=0.5):
    """
    Slide the Barker reference across iq, take |correlation|, find where a
    long run of periodic peaks (spaced one symbol apart) exceeds threshold --
    that's a DSSS preamble.
    """
    ref, symbol_len = make_reference(sample_rate)
    ref_energy = np.sum(np.abs(ref) ** 2)

    # matched filter via correlate (numpy, full precision, ok for offline/short clips)
    corr = np.correlate(iq, ref, mode="valid")
    mag = np.abs(corr) / np.sqrt(ref_energy * np.mean(np.abs(iq) ** 2) * symbol_len + 1e-9)

    # normalize: mag ~1.0 at perfect chip alignment with a real Barker burst
    peak_mag = mag.max() if len(mag) else 0.0
    threshold = corr_threshold_frac * peak_mag if peak_mag > 0 else 0

    above = mag > threshold
    # find runs of "above" that repeat with ~symbol_len periodicity by just
    # requiring a long *contiguous-ish* stretch of elevated correlation
    # (preamble bursts are ~72-192us = thousands of samples at 20Msps)
    run_starts = []
    in_run = False
    run_start = 0
    gap_budget = symbol_len * 3  # allow small gaps from destructive DBPSK transitions
    last_hit = -10**9
    for idx in np.where(above)[0]:
        if not in_run:
            in_run = True
            run_start = idx
        elif idx - last_hit > gap_budget:
            # run broke
            if last_hit - run_start > min_run_symbols * symbol_len:
                run_starts.append((run_start, last_hit))
            run_start = idx
        last_hit = idx
    if in_run and last_hit - run_start > min_run_symbols * symbol_len:
        run_starts.append((run_start, last_hit))

    return mag, run_starts, symbol_len, peak_mag


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("bin_file")
    ap.add_argument("--sample-rate", type=float, default=20e6)
    ap.add_argument("--start-sec", type=float, default=None)
    ap.add_argument("--end-sec", type=float, default=None)
    args = ap.parse_args()

    sr = args.sample_rate
    start = int(args.start_sec * sr) if args.start_sec is not None else None
    end = int(args.end_sec * sr) if args.end_sec is not None else None
    iq = load_iq(args.bin_file, start, end)
    t0 = args.start_sec or 0.0
    print(f"loaded {len(iq)} samples ({len(iq)/sr:.2f}s) from {args.bin_file}")

    mag, runs, symbol_len, peak_mag = detect(iq, sr)
    print(f"symbol_len={symbol_len} samples, peak correlation magnitude={peak_mag:.3f}")
    print(f"found {len(runs)} sustained Barker-correlation runs (candidate DSSS bursts):")
    for s, e in runs:
        dur_us = (e - s) / sr * 1e6
        print(f"  t=[{t0 + s/sr:.4f}s .. {t0 + e/sr:.4f}s]  dur={dur_us:.1f}us  "
              f"(sample offset [{s} .. {e}])")


if __name__ == "__main__":
    main()
