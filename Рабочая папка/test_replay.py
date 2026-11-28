#!/usr/bin/env python3
"""Прогоняет live_monitor.LiveMonitor.process_chunk() на уже записанном .bin
файле (а не на живом hackrf_transfer) -- для офлайн-проверки всего конвейера
(Stage0-3) перед реальным эфирным тестом. "Разгон" (baseline) -- на первые N
секунд файла (должны быть quiet), затем печатает вердикты по всему файлу."""
import sys
import time
import numpy as np

from live_monitor import LiveMonitor, CHUNK_SECONDS, SAMPLE_RATE, OVERLAP_SAMPLES


class Args:
    model = 'best_model_fixedpos.pt'
    threshold = None
    calibrate = 5.0
    logit_margin = 5.0
    log_file = None


bin_path = sys.argv[1] if len(sys.argv) > 1 else 'dataset/raw/livetest_20261001_081703.bin'

mon = LiveMonitor(Args())
mon.stream_start = time.time()
mon.startup_end_time = time.time() + 1e9  # переопределим ниже, разгон по offset в файле, не по wall-clock

chunk_samples = int(CHUNK_SECONDS * SAMPLE_RATE)
leftover = np.zeros(0, dtype=np.complex64)
sample_pos = 0

with open(bin_path, 'rb') as f:
    while True:
        raw_bytes = f.read(chunk_samples * 2)
        if not raw_bytes or len(raw_bytes) < 1000:
            break
        raw = np.frombuffer(raw_bytes, dtype=np.int8)
        iq_new = (raw[0::2].astype(np.float32) + 1j * raw[1::2].astype(np.float32)).astype(np.complex64)
        iq = np.concatenate([leftover, iq_new])
        offset = sample_pos - len(leftover)

        if mon.in_startup and offset / SAMPLE_RATE >= Args.calibrate:
            mon.startup_end_time = time.time() - 1  # заставит process_chunk завершить разгон сейчас же

        mon.process_chunk(offset, iq)

        leftover = iq[-OVERLAP_SAMPLES:].copy()
        sample_pos += len(iq_new)

mon.summary()
