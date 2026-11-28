import numpy as np
from pathlib import Path
from tqdm import tqdm

# Параметры
SAMPLE_RATE = 20e6
PACKET_LEN = 256        # сэмплов на пакет (преамбула)
THRESHOLD = 15.0        # порог амплитуды, подберём
MIN_GAP = 100           # минимальный зазор между пакетами в сэмплах
CHUNK_SIZE = 10_000_000 # читаем по 10М сэмплов за раз

def extract_packets(filepath, label, threshold=THRESHOLD):
    packets = []
    chunk_offset = 0
    leftover = np.array([], dtype=np.complex64)

    with open(filepath, 'rb') as f:
        with tqdm(desc=Path(filepath).name, unit='M samples') as pbar:
            while True:
                raw = np.frombuffer(f.read(CHUNK_SIZE * 2), dtype=np.int8)
                if len(raw) == 0:
                    break
                iq = (raw[0::2].astype(np.float32) +
                      1j * raw[1::2].astype(np.float32))
                iq = np.concatenate([leftover, iq])

                amplitude = np.abs(iq)
                above = amplitude > threshold
                diff = np.diff(above.astype(np.int8))
                starts = np.where(diff == 1)[0] + 1

                last_start = -MIN_GAP
                for s in starts:
                    if s - last_start < MIN_GAP:
                        continue
                    if s + PACKET_LEN > len(iq):
                        # пакет не влез в чанк, перенесём в следующий
                        leftover = iq[s:]
                        break
                    packets.append(iq[s:s + PACKET_LEN])
                    last_start = s
                else:
                    leftover = np.array([], dtype=np.complex64)

                pbar.update(CHUNK_SIZE // 1_000_000)

    return np.array(packets)

# Обрабатываем все сессии
sessions = {
    'router': ['session_R1.bin', 'session_R2.bin', 'session_R3.bin'],
    'esp32':  ['session_E1.bin', 'session_E2.bin', 'session_E3.bin'],
}

base = Path.home() / 'hackrf_poc'
out  = base / 'dataset'
out.mkdir(exist_ok=True)

for label, files in sessions.items():
    all_packets = []
    for fname in files:
        pkts = extract_packets(base / fname, label)
        print(f"  {fname}: {len(pkts)} пакетов")
        all_packets.append(pkts)
    combined = np.concatenate(all_packets)
    np.save(out / f'{label}.npy', combined)
    print(f"Сохранено {label}: {combined.shape}\n")

print("Готово!")
