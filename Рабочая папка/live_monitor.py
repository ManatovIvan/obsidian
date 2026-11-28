#!/usr/bin/env python3
"""
Живой анализатор трафика в реальном времени.

Конвейер (4 стадии):
  Stage 0 -- Barker-11 DSSS matched filter (extract_session.find_burst_starts):
             локализация начала каждого 802.11b/g DSSS-пакета. Bluetooth и
             прочие не-DSSS сигналы не дают устойчивой корреляции и
             естественным образом отсеиваются здесь же, до всего остального.
  Stage 1 -- PLCP+MAC демодуляция (dsss_decoder.decode_frame): какой это ТИП
             кадра (deauth/beacon/data/...) и чьи адреса заявлены (addr2/
             addr3). Декодирует SIGNAL/SERVICE/LENGTH/CRC заголовка и
             MAC-заголовок через дифференциальный DBPSK + компенсацию CFO.
  Stage 2 -- Фильтр по смыслу: интересны ТОЛЬКО кадры deauth/disassoc,
             ЗАЯВЛЯЮЩИЕ адрес нашего роутера (addr2 или addr3 == ROUTER_BSSID)
             -- именно так спуфинг-атака выглядит на уровне кадра. Обычный
             легитимный трафик СТОРОННИХ клиентов (другие MAC, другие типы
             кадров) здесь отсекается, не доходя до RF-проверки -- это чинит
             проблему "легитимный клиент считается подозрительным", на
             которую указал пользователь.
  Stage 3 -- CNN RF-отпечаток: для кадров, прошедших Stage 2, проверяем,
             ДЕЙСТВИТЕЛЬНО ли они переданы физическим радиотрактом роутера,
             или это подделка (другое устройство выдаёт себя за роутер).

Калибровка порога CNN -- ВАЖНО, выстрадано эмпирически сегодня (2026-10-01):
фиксированный порог 0.5 НЕ переносится между сессиями/днями (подтверждено:
accuracy 4% при пороге 0.5 на свежей live-записи, хотя AUC=0.996+). Но и
простая калибровка порога В ПРОСТРАНСТВЕ ВЕРОЯТНОСТЕЙ (threshold=baseline_max+
+const) оказалась НЕДОСТАТОЧНОЙ: сигмоида настолько сжимает диапазон у "дна"
(легитимный трафик сидел на 0.0000, атака -- на 0.01-0.04, т.е. тоже почти 0),
что разница практически теряется в этом представлении. Эмпирическая проверка
на реальных данных показала: в ПРОСТРАНСТВЕ ЛОГИТОВ (до сигмоиды) разделение
на порядок чётче и стабильнее (router: -20.2+-1.2, esp32: -13.5..-9.5+-5) --
поэтому вся классификация и калибровка здесь ведутся в логитах, а не в
вероятностях. Модель оставляет Sigmoid вне forward() специально для этого.

Базовая линия (что считать "нормальным логитом нашего роутера") собирается
НЕПРЕРЫВНО на всём протяжении работы из beacon-кадров, заявляющих адрес
роутера (самый предсказуемый, строго структурированный тип, передаётся
константно каждые ~100мс) -- так baseline не застревает навсегда, если
--calibrate секунд "разгона" не хватило набрать минимум образцов. Защита от
контаминации (искажённые decode перекрывающихся всплесков в плотном потоке
атаки, которые изредка случайно проходят CRC и выглядят как "beacon" с
аномальным логитом) двухслойная: (1) фильтр по мощности СРАЗУ после Stage 0,
до любого декодирования -- отсекает подавляющее большинство таких случаев
(они, что характерно, значительно слабее настоящего сигнала, на котором
обучалась модель); (2) admit_to_baseline() дополнительно отбрасывает сами
статистические выбросы относительно уже накопленной медианы/MAD
(OUTLIER_REJECT_K). Порог = медиана(baseline) + K*MAD(baseline)
(--logit-margin, по умолчанию K=5) -- медиана+MAD устойчивее одиночных
выбросов, чем перцентиль у хвоста, особенно при небольшом (десятки-сотни
образцов) окне. Вердикты не выносятся, пока баланс baseline не наберёт
MIN_BASELINE_FOR_VERDICT образцов и не пройдёт --calibrate секунд разгона.
"""
import argparse
import queue
import signal
import subprocess
import sys
import threading
import time
from collections import Counter, deque

import numpy as np
import torch
import torch.nn as nn

sys.path.insert(0, '.')
from extract_session import make_barker_reference, find_burst_starts, PACKET_LEN, POWER_THRESHOLD  # noqa: E402
from dsss_decoder import decode_frame  # noqa: E402

SAMPLE_RATE = 20_000_000
FREQ_HZ = 2_472_000_000
ROUTER_BSSID = '28:28:5d:e0:6c:c6'
CHUNK_SECONDS = 1.0
OVERLAP_SAMPLES = 2048  # generous vs packet_len=256 + symbol_len ~182 @20Msps
BASELINE_MAXLEN = 2000  # скользящее окно логитов "эталонного" трафика роутера
MIN_BASELINE_FOR_VERDICT = 20  # меньше -- не доверяем порогу, молчим
# Baseline собираем ТОЛЬКО с beacon-кадров -- самый предсказуемый, строго
# структурированный тип (передаётся константно каждые ~100мс), меньше всего
# риска случайно затащить туда искажённый/коллизионный decode чего-то
# другого (в плотном потоке атаки CRC иногда случайно проходит на мусоре --
# "rts"/control-подобные типы оказались неблагонадёжным источником baseline,
# проверено эмпирически: баловались decode'ы давали логиты значительно выше,
# чем настоящий роутер, вытягивая порог намного выше нужного).
BASELINE_FRAME_NAMES = {'beacon'}
FAKE_AP_CHECK_NAMES = {'beacon', 'probe_resp'}  # классический вектор evil-twin/fake AP
# Доп. сигнал для fake-AP, НЕЗАВИСИМЫЙ от RF-отпечатка (см. память проекта:
# beacon-spam/CSA от ESP32 иногда RF-неотличимы от настоящего роутера).
# Стандартный интервал между beacon одного AP -- ~100мс (100 TU). Если мы
# видим beacon с НАШИМ BSSID заметно чаще (т.е. медианный интервал сильно
# меньше 100мс) -- это может означать ДВА источника, передающих под одним
# BSSID одновременно (настоящий роутер + подделка), а не один. Структурный
# признак, работает даже когда RF-отпечаток подделки неотличим.
BEACON_EXPECTED_INTERVAL_S = 0.100
BEACON_RATE_ANOMALY_RATIO = 0.6  # медианный интервал < 60% от ожидаемого -> тревога
BEACON_RATE_WINDOW = 30  # сколько последних beacon-таймстемпов хранить
BEACON_RATE_CHECK_PERIOD_S = 3.0
OUTLIER_REJECT_K = 15  # новый baseline-образец отбрасывается, если дальше
                        # чем K*MAD от уже накопленной медианы (защита от
                        # редких искажённых decode, прошедших CRC случайно)
# decode_frame() -- было ~400-450 вызовов/сек, после оптимизаций того же дня
# (главная: complex64 @ float32 НЕ использует быстрый BLAS-путь в numpy,
# complex64 @ complex64 -- использует, разница ~40x на голом matmul; плюс
# векторизация find_symbol_alignment и табличный CRC-16) -- ~800 вызовов/сек.
# Реальный флуд deauth даёт ДО ~1250 всплесков/сек (замерено на записи того же
# дня) -- если пытаться декодировать каждый, Python не успевает вычитывать
# канал HackRF (40 МБ/с) из пайпа, и hackrf_transfer начинает ТЕРЯТЬ САМПЛЫ
# ВООБЩЕ (подтверждено эмпирически: throughput падал с 40 МБ/с до 1.6-14 МБ/с).
# Лучше гарантированно не отставать от потока и декодировать ЧАСТЬ всплесков,
# чем потерять данные совсем -- поэтому всё равно ограничиваем число
# decode_frame() вызовов за один чанк (CHUNK_SECONDS секунд реального времени),
# просто с бюджетом повыше, раз потолок поднялся.
MAX_DECODE_PER_CHUNK = 400  # оставляем запас под Stage 0 (GPU) и CNN-вызовы


class RFFingerCNN(nn.Module):
    """ВАЖНО: Sigmoid намеренно НЕ входит в forward() -- вся калибровка и
    пороги здесь работают в пространстве логитов (см. docstring модуля)."""
    def __init__(self):
        super().__init__()
        self.conv = nn.Sequential(
            nn.Conv1d(2, 32, kernel_size=7, padding=3),
            nn.BatchNorm1d(32), nn.ReLU(), nn.MaxPool1d(2),
            nn.Conv1d(32, 64, kernel_size=5, padding=2),
            nn.BatchNorm1d(64), nn.ReLU(), nn.MaxPool1d(2),
            nn.Conv1d(64, 128, kernel_size=3, padding=1),
            nn.BatchNorm1d(128), nn.ReLU(), nn.AdaptiveAvgPool1d(1)
        )
        self.fc = nn.Sequential(
            nn.Linear(128, 64), nn.ReLU(), nn.Dropout(0.3),
            nn.Linear(64, 1)
        )

    def forward(self, x):
        return self.fc(self.conv(x).squeeze(-1)).squeeze(-1)


def read_exact(stream, n):
    """stream.read(n) на пайпе (bufsize=0, сырой небуферизованный поток) НЕ
    гарантирует n байт за один вызов -- обнаружено эмпирически: реально
    возвращает ровно размер пайп-буфера ядра (65536 байт на Linux),
    независимо от того, сколько запрошено! Без этой обёртки каждый "чанк"
    на самом деле оказывался ~1.6мс сырых данных вместо честной 1 секунды
    (CHUNK_SECONDS), и фиксированные накладные расходы на чанк (запуск GPU-
    корреляции и т.п.) умножались на ~600x -- именно это роняло реальный
    throughput с 40 МБ/с до считанных МБ/с и приводило к потере сэмплов."""
    chunks = []
    got = 0
    while got < n:
        chunk = stream.read(n - got)
        if not chunk:
            break
        chunks.append(chunk)
        got += len(chunk)
    return b''.join(chunks)


def classify_batch(model, device, packets):
    """packets: complex64[N, PACKET_LEN] -> logit[N] (больше = менее похоже
    на роутер; вероятность = sigmoid(logit), но пороги считаем по логиту)."""
    X = np.stack([packets.real / 127.0, packets.imag / 127.0], axis=1).astype(np.float32)
    with torch.no_grad():
        logits = model(torch.tensor(X).to(device)).cpu().numpy()
    return logits


class LiveMonitor:
    def __init__(self, args):
        self.args = args
        self.device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
        print(f"[+] Устройство: {self.device}")
        self.model = RFFingerCNN().to(self.device)
        self.model.load_state_dict(torch.load(args.model, map_location=self.device))
        self.model.eval()

        _, self.symbol_len = make_barker_reference(SAMPLE_RATE)
        self.min_gap = self.symbol_len * 3

        self.baseline = deque(maxlen=BASELINE_MAXLEN)  # логиты "эталонного" трафика роутера, копится непрерывно
        self.fixed_threshold = args.threshold  # None -> считаем адаптивно по baseline
        self.in_startup = args.calibrate > 0
        self.startup_end_time = None

        self.n_bursts = 0
        self.n_decoded = 0
        self.n_decode_skipped_overload = 0
        self.n_other_network = 0  # deauth-like, но не на наш BSSID -- не наша проблема
        self.n_broadcast_cts = 0  # широковещательный CTS -- самостоятельный признак атаки
        self.n_fake_ap = 0  # beacon/probe_resp от "роутера" с несовпадающим RF-отпечатком
        self.n_dual_beacon = 0  # аномальная частота beacon с нашим BSSID (см. check_beacon_rate)
        self.router_beacon_times = deque(maxlen=BEACON_RATE_WINDOW)  # для проверки частоты, независимо от RF
        self.last_beacon_rate_check = 0.0
        self.n_router_claims = 0  # любой кадр (beacon/data/deauth/...), claiming router BSSID
        self.n_deauth_router = 0  # deauth/disassoc claiming router BSSID -- кандидат на проверку RF
        self.n_spoofed = 0        # Stage 3 подтвердил: НЕ настоящий роутер
        self.frame_names = Counter()
        self.last_report = time.time()
        self.last_global_start = -(10 ** 9)
        self.stream_start = None

        self.log_f = open(args.log_file, 'a') if args.log_file else None

    def log(self, msg):
        print(msg, flush=True)
        if self.log_f:
            self.log_f.write(msg + "\n")
            self.log_f.flush()

    def start_hackrf(self):
        cmd = [
            'hackrf_transfer', '-r', '-',
            '-f', str(self.args.freq),
            '-s', str(SAMPLE_RATE),
            '-l', str(self.args.lna),
            '-g', str(self.args.vga),
        ]
        self.log(f"[+] {' '.join(cmd)}")
        return subprocess.Popen(cmd, stdout=subprocess.PIPE, bufsize=0)

    def rf_check(self, iq, local_start):
        """Stage 3: один пакет (256 отсчётов с local_start) -> логит
        "это НЕ физический радиотракт роутера" (больше = более подозрительно).
        Мощность уже отфильтрована раньше в process_chunk (см. комментарий
        там) -- здесь дополнительно не перепроверяем, но на всякий случай
        отбрасываем слишком короткие (у края чанка) окна."""
        packet = iq[local_start:local_start + PACKET_LEN]
        if len(packet) < PACKET_LEN:
            return None
        return float(classify_batch(self.model, self.device, packet[None, :])[0])

    def admit_to_baseline(self, logit):
        """Добавляет образец в baseline, если он не вопиющий выброс
        относительно уже накопленной статистики (см. OUTLIER_REJECT_K).
        Первые несколько образцов принимаются безусловно -- не на чем
        считать медиану/MAD."""
        if len(self.baseline) < MIN_BASELINE_FOR_VERDICT:
            self.baseline.append(logit)
            return
        base = np.array(self.baseline)
        median = np.median(base)
        mad = np.median(np.abs(base - median)) + 1e-6
        if abs(logit - median) <= OUTLIER_REJECT_K * mad:
            self.baseline.append(logit)

    def check_beacon_rate(self, now_stream_t):
        """Доп. структурный сигнал, независимый от RF (см. комментарий у
        BEACON_EXPECTED_INTERVAL_S): если beacon с нашим BSSID идут заметно
        чаще одного легитимного источника -- вероятны ДВА источника сразу."""
        if now_stream_t - self.last_beacon_rate_check < BEACON_RATE_CHECK_PERIOD_S:
            return
        self.last_beacon_rate_check = now_stream_t
        if len(self.router_beacon_times) < 10:
            return
        times = np.array(self.router_beacon_times)
        intervals = np.diff(np.sort(times))
        intervals = intervals[intervals > 0]  # защита от дублей на границе чанков
        if len(intervals) < 5:
            return
        median_interval = float(np.median(intervals))
        if median_interval < BEACON_EXPECTED_INTERVAL_S * BEACON_RATE_ANOMALY_RATIO:
            self.n_dual_beacon += 1
            self.log(f"  [{now_stream_t:8.3f}s] ПОДОЗРИТЕЛЬНО: beacon с нашим BSSID идут "
                     f"в {BEACON_EXPECTED_INTERVAL_S/median_interval:.1f}x чаще ожидаемого "
                     f"(медианный интервал {median_interval*1000:.0f}мс вместо ~100мс) -- "
                     f"возможны ДВА одновременных источника (fake AP, RF может и совпадать)")

    def current_threshold(self):
        if self.fixed_threshold is not None:
            return self.fixed_threshold
        if len(self.baseline) < MIN_BASELINE_FOR_VERDICT:
            return None  # ещё не набрали достаточно эталонных образцов
        base = np.array(self.baseline)
        # Медиана + MAD вместо перцентиля у хвоста -- при небольшом окне
        # (десятки-сотни образцов) 99-й перцентиль почти равен максимуму и
        # его утаскивает ОДИН случайно подпорченный decode; медиана+MAD
        # устойчива к единичным выбросам в самой выборке.
        median = np.median(base)
        mad = np.median(np.abs(base - median)) + 1e-6
        return float(median + self.args.logit_margin * mad)

    def process_chunk(self, offset_samples, iq):
        starts = find_burst_starts(iq, SAMPLE_RATE)
        if not starts:
            return
        decode_budget = MAX_DECODE_PER_CHUNK

        if self.in_startup and time.time() >= self.startup_end_time:
            self.in_startup = False
            thr = self.current_threshold()
            base = np.array(self.baseline) if self.baseline else np.array([])
            extra = (f"median={np.median(base):.2f} mad={np.median(np.abs(base-np.median(base))):.2f} "
                     f"min={base.min():.2f} max={base.max():.2f}") if len(base) else "пусто"
            self.log(f"[+] Разгон завершён: {len(self.baseline)} эталонных образцов ({extra}), "
                     f"порог={thr if thr is not None else 'ещё не набран'}")
            self.log("[+] Начинаю выносить вердикты...\n")

        # Первый проход: дедуп по min_gap + фильтр по мощности (дёшево), БЕЗ
        # декодирования. Фильтр по мощности -- эмпирически обнаружено: в
        # очень плотном потоке (флуд deauth) среди тысяч кандидатных позиций
        # попадаются случайные CRC-"удачи" на чистом шуме/обрывках (мощность
        # ~800 против >2000 у настоящего сигнала, на котором обучалась
        # модель) -- PLCP CRC сам по себе не достаточно избирателен при таком
        # количестве попыток, а out-of-distribution вход даёт модели
        # патологически экстремальные (нечитаемые) логиты. Дешевле и
        # надёжнее отсеять это здесь, чем доверять decode_frame вслепую.
        candidates = []
        for s in starts:
            g = offset_samples + s
            if g - self.last_global_start < self.min_gap:
                continue
            self.last_global_start = g
            if s + PACKET_LEN > len(iq):
                continue
            power = float(np.mean(np.abs(iq[s:s + PACKET_LEN]) ** 2))
            if power <= POWER_THRESHOLD:
                continue
            candidates.append((power, g, s))
        self.n_bursts += len(candidates)

        # Второй проход: САМЫЕ СИЛЬНЫЕ сигналы -- первыми. При перегрузке
        # (decode_budget исчерпан раньше, чем дошли до конца чанка) это
        # гарантирует, что в приоритете окажутся наиболее вероятно реальные,
        # чисто декодируемые пакеты, а не случайный шум, которого в плотном
        # потоке всегда больше всего -- иначе бюджет decode_frame мог
        # целиком уйти на слабые кандидаты ДО того, как дойдёт очередь до
        # настоящей атаки (обнаружено эмпирически 2026-10-01).
        candidates.sort(key=lambda c: -c[0])

        for power, g, s in candidates:
            if decode_budget <= 0:
                self.n_decode_skipped_overload += 1
                continue  # защита от перегрузки -- см. MAX_DECODE_PER_CHUNK
            decode_budget -= 1

            # Stage 1: демодуляция типа кадра + адресов
            frame = decode_frame(iq, s, SAMPLE_RATE)
            if not frame.get('ok'):
                continue
            self.n_decoded += 1
            self.frame_names[frame['frame_name']] += 1
            t = g / SAMPLE_RATE

            if frame.get('is_broadcast_cts'):
                # Широковещательный CTS -- САМ ПО СЕБЕ признак атаки (channel
                # reservation / "CTS flood" DoS), не нуждается в проверке
                # заявленного адреса: у CTS нет addr2/addr3, легитимный CTS
                # никогда не шлётся на broadcast (всегда ответ конкретной
                # станции на её RTS). RF-отпечаток досчитываем только для
                # диагностики (какое физическое устройство это делает), а не
                # для решения -- само наличие уже достаточное доказательство.
                self.n_broadcast_cts += 1
                logit = self.rf_check(iq, s)
                extra = f" (RF-отпечаток: logit={logit:.2f})" if logit is not None else ""
                self.log(f"  [{t:8.3f}s] ПОДОЗРИТЕЛЬНО: широковещательный CTS "
                         f"(RA={frame.get('ra')}){extra} -- атака резервирования канала")
                continue

            claims_router = frame.get('addr2') == ROUTER_BSSID or frame.get('addr3') == ROUTER_BSSID

            if not claims_router:
                if frame.get('is_deauth_like'):
                    self.n_other_network += 1
                    self.log(f"  [{t:8.3f}s] deauth/disassoc для ДРУГОЙ сети "
                             f"(addr2={frame.get('addr2')}) -- не наша проблема")
                continue  # обычный трафик стороннего клиента/сети -- не тревога

            self.n_router_claims += 1

            if frame.get('is_deauth_like'):
                # Stage 2 пройдена: deauth/disassoc, заявляющий БЫТЬ нашим роутером
                self.n_deauth_router += 1
                logit = self.rf_check(iq, s)
                if logit is None:
                    continue
                if self.in_startup:
                    continue  # не выносим вердиктов во время разгона
                thr = self.current_threshold()
                if thr is None:
                    continue  # недостаточно эталонных образцов -- молчим, не угадываем
                if logit > thr:
                    self.n_spoofed += 1
                    self.log(f"  [{t:8.3f}s] {frame['frame_name'].upper()} заявлен от РОУТЕРА "
                             f"(addr2={frame['addr2']}) НО RF-отпечаток НЕ совпадает "
                             f"(logit={logit:.2f} thr={thr:.2f}) -> СПУФИНГ ПОДТВЕРЖДЁН")
                else:
                    self.log(f"  [{t:8.3f}s] {frame['frame_name']} от роутера, RF-отпечаток "
                             f"совпадает (logit={logit:.2f} thr={thr:.2f}) -- легитимный "
                             f"deauth самого роутера")
                continue

            if frame['frame_name'] not in FAKE_AP_CHECK_NAMES:
                continue  # прочий штатный трафик роутера (data/ack/...) -- не проверяем, не тревога

            if frame['frame_name'] == 'beacon':
                # Частотный признак -- НЕЗАВИСИМО от RF, см. check_beacon_rate().
                # probe_resp сюда не идёт: это ответ по запросу, не периодический.
                self.router_beacon_times.append(t)
                self.check_beacon_rate(t)

            # beacon/probe_resp, заявляющие SSID/BSSID роутера -- классический
            # вектор "поддельной точки доступа" (evil twin): кто-то другой
            # транслирует сеть под видом нашей. Та же RF-проверка, что и для
            # deauth -- архитектура одна и та же для ЛЮБОГО кадра, пытающегося
            # выдать себя за роутер, не только deauth (ровно как и просил
            # пользователь при расширении на другие атаки).
            logit = self.rf_check(iq, s)
            if logit is None:
                continue
            if self.in_startup:
                # Во время разгона канал заведомо чист -- доверяем безусловно,
                # нужно набрать стартовый baseline побыстрее.
                if frame['frame_name'] in BASELINE_FRAME_NAMES:
                    self.baseline.append(logit)
                continue
            thr = self.current_threshold()
            if thr is None:
                continue
            if logit > thr:
                self.n_fake_ap += 1
                self.log(f"  [{t:8.3f}s] {frame['frame_name'].upper()} заявлен от РОУТЕРА "
                         f"(addr2={frame['addr2']}) НО RF-отпечаток НЕ совпадает "
                         f"(logit={logit:.2f} thr={thr:.2f}) -> ВОЗМОЖНА ПОДДЕЛЬНАЯ ТОЧКА ДОСТУПА")
            elif frame['frame_name'] in BASELINE_FRAME_NAMES:
                self.admit_to_baseline(logit)

        now = time.time()
        if not self.in_startup and now - self.last_report > 5:
            thr = self.current_threshold()
            self.log(f"[stat] всплесков: {self.n_bursts}  декодировано: {self.n_decoded}  "
                     f"claim=router: {self.n_router_claims}  baseline: {len(self.baseline)}  "
                     f"порог: {thr if thr is not None else '?'}  deauth/claim=router: "
                     f"{self.n_deauth_router}  СПУФИНГ: {self.n_spoofed}  "
                     f"broadcast-CTS: {self.n_broadcast_cts}  fake-AP: {self.n_fake_ap}  "
                     f"dual-beacon: {self.n_dual_beacon}  "
                     f"пропущено(перегрузка): {self.n_decode_skipped_overload}")
            self.last_report = now

    def run(self):
        proc = self.start_hackrf()
        time.sleep(self.args.settle)

        chunk_samples = int(CHUNK_SECONDS * SAMPLE_RATE)
        chunk_bytes = chunk_samples * 2
        leftover = np.zeros(0, dtype=np.complex64)
        sample_pos = 0
        self.stream_start = time.time()

        if self.in_startup:
            self.startup_end_time = time.time() + self.args.calibrate
            self.log(f"[+] Разгон {self.args.calibrate:.0f}с -- держите канал чистым "
                      "(без атак) прямо сейчас, система копит эталонные образцы...")

        def handle_sigint(signum, frame):
            self.log("\n[+] Остановка...")
            proc.terminate()
            self.summary()
            sys.exit(0)

        signal.signal(signal.SIGINT, handle_sigint)

        # Чтение пайпа и обработка -- в РАЗНЫХ потоках, через очередь.
        # Критично: hackrf_transfer практически не терпит отставания --
        # эмпирически обнаружено, что ОДНОГО чанка обработки дольше
        # CHUNK_SECONDS (напр. 1.2с вместо 1.0с из-за большего числа всплесков
        # в реальном эфире, чем в контрольных записях) достаточно, чтобы пайп
        # переполнился и hackrf_transfer упал с "Couldn't transfer any bytes
        # for one second". Если читать и обрабатывать В ОДНОМ потоке
        # последовательно (как было раньше), любое временное замедление
        # обработки сразу бьёт по чтению. Отдельный поток-читатель всегда
        # вычитывает пайп на пределе скорости HackRF (через read_exact),
        # складывая сырые чанки в очередь; обработка идёт из очереди в своём
        # темпе -- отставание накапливается в очереди (ограниченной по
        # размеру), а не в пайпе ядра (64КБ, мгновенно переполняется).
        raw_queue = queue.Queue(maxsize=30)
        stop_event = threading.Event()

        def reader():
            while not stop_event.is_set():
                data = read_exact(proc.stdout, chunk_bytes)
                if not data:
                    raw_queue.put(None)  # сигнал конца потока
                    return
                try:
                    raw_queue.put(data, timeout=5)
                except queue.Full:
                    # Обработка хронически не успевает -- жертвуем самым
                    # старым чанком, чтобы остаться ближе к "сейчас", а не
                    # блокировать чтение (что снова уронит hackrf_transfer).
                    try:
                        raw_queue.get_nowait()
                    except queue.Empty:
                        pass
                    raw_queue.put(data)

        reader_thread = threading.Thread(target=reader, daemon=True)
        reader_thread.start()

        try:
            while True:
                raw_bytes = raw_queue.get()
                if raw_bytes is None:
                    self.log("[!] hackrf_transfer завершился неожиданно")
                    break
                qsize = raw_queue.qsize()
                if qsize > 5:
                    self.log(f"[!] очередь необработанных чанков растёт: {qsize} "
                             f"(~{qsize*CHUNK_SECONDS:.0f}с отставания от реального времени)")
                raw = np.frombuffer(raw_bytes, dtype=np.int8)
                iq_new = raw[0::2].astype(np.float32) + 1j * raw[1::2].astype(np.float32)
                iq_new = iq_new.astype(np.complex64)

                iq = np.concatenate([leftover, iq_new])
                offset = sample_pos - len(leftover)
                self.process_chunk(offset, iq)

                leftover = iq[-OVERLAP_SAMPLES:].copy()
                sample_pos += len(iq_new)
        finally:
            stop_event.set()
            proc.terminate()
            self.summary()

    def summary(self):
        elapsed = time.time() - self.stream_start if self.stream_start else 0
        self.log(f"\n=== ИТОГО за {elapsed:.0f}с ===")
        self.log(f"Всплесков (Stage 0): {self.n_bursts}  "
                 f"(пропущено decode из-за перегрузки: {self.n_decode_skipped_overload})")
        self.log(f"Декодировано кадров (Stage 1): {self.n_decoded}")
        self.log(f"  по типам: {dict(self.frame_names.most_common())}")
        self.log(f"Deauth/disassoc для ДРУГОЙ сети (игнорируем): {self.n_other_network}")
        self.log(f"ШИРОКОВЕЩАТЕЛЬНЫЙ CTS (атака резервирования канала): {self.n_broadcast_cts}")
        self.log(f"ВОЗМОЖНАЯ ПОДДЕЛЬНАЯ ТОЧКА ДОСТУПА (beacon/probe_resp, RF не совпал): "
                 f"{self.n_fake_ap}")
        self.log(f"АНОМАЛЬНАЯ ЧАСТОТА BEACON (возможны два источника, по частоте, не RF): "
                 f"{self.n_dual_beacon}")
        self.log(f"Кадров, заявляющих адрес НАШЕГО роутера: {self.n_router_claims}")
        self.log(f"  из них deauth/disassoc (кандидаты на RF-проверку): {self.n_deauth_router}")
        self.log(f"  ПОДТВЕРЖДЁННЫЙ СПУФИНГ (Stage 3 не совпал): {self.n_spoofed}")
        thr = self.current_threshold()
        self.log(f"Baseline (эталонных образцов роутера): {len(self.baseline)}, "
                 f"финальный порог: {thr if thr is not None else '?'}")
        if self.log_f:
            self.log_f.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--model', default='best_model_fixedpos.pt')
    ap.add_argument('--freq', type=int, default=FREQ_HZ)
    ap.add_argument('--lna', type=int, default=16)
    ap.add_argument('--vga', type=int, default=0)
    ap.add_argument('--settle', type=float, default=1.5, help='прогрев hackrf_transfer перед чтением')
    ap.add_argument('--calibrate', type=float, default=10.0,
                     help='секунд "разгона" перед первыми вердиктами (0 = выключить, '
                          'но baseline всё равно копится постоянно)')
    ap.add_argument('--threshold', type=float, default=None,
                     help='принудительный ПОРОГ В ЛОГИТАХ (пропускает адаптивную калибровку)')
    ap.add_argument('--logit-margin', type=float, default=5.0,
                     help='порог = медиана(baseline) + K*MAD(baseline); K по умолчанию 8 '
                          '(меньше = чувствительнее, но больше ложных тревог)')
    ap.add_argument('--log-file', default=None)
    args = ap.parse_args()

    mon = LiveMonitor(args)
    mon.run()


if __name__ == '__main__':
    main()
