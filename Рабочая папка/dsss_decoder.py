#!/usr/bin/env python3
"""
802.11b (1 Mbps DSSS/DBPSK, long preamble) PLCP + MAC header demodulator.

Нужен, чтобы отличать "это deauth-кадр, претендующий быть от нашего роутера"
от "это просто обычный легитимный клиент передаёт данные" -- RF-отпечаток
сам по себе (extract_session.py) не видит ТИП кадра, только "кто физически
передал", и поэтому путает легитимный сторонний клиент с подозрительным
трафиком. Этот модуль декодирует биты после преамбулы: PLCP-заголовок
(SIGNAL/SERVICE/LENGTH/CRC) -> дескремблирование -> MAC-заголовок (Frame
Control, адреса) -- только после этого решаем, нужна ли вообще проверка
RF-отпечатком (нужна ТОЛЬКО если кадр -- deauth/disassoc И претендует на
адрес нашего роутера).

Основано на IEEE 802.11-2016, Clause 17 (DSSS PHY):
  SYNC (128 symbols, scrambled 1s) + SFD (16 бит, 0xF3A0) +
  SIGNAL(8) + SERVICE(8) + LENGTH(16) + CRC(16) -- всё по 1 symbol/бит на
  DBPSK+Barker-11 при 1 Мбит/с. При 20 Мсэмп/с ровно 20 отсчётов/символ (нет
  дробного дрейфа).

Validated эмпирически (2026-10-01) на реальных deauth-кадрах от ESP32
Marauder: decode_plcp_header находит валидный PLCP-заголовок (SIGNAL=0x0A,
CRC сходится) методом перебора позиции с проверкой CRC, а НЕ прямым поиском
паттерна SFD -- прямой побитовый поиск SFD давал систематические 2 битовые
ошибки на РЕАЛЬНОМ, стабильно воспроизводимом сигнале (проверено кросс-
корреляцией между множеством пакетов с идентичным содержимым), причина не
выяснена до конца (возможно нестандартная реализация преамбулы в Wi-Fi
стеке ESP32), но CRC-валидация полностью решает задачу синхронизации без
необходимости знать точный паттерн SFD.

Два реальных бага, на которые стоит обратить внимание при доработке:
1. Самосинхронизирующийся дескремблер требует ~7-16 бит "прогрева" реальными
   принятыми битами ПЕРЕД тем местом, которое пытаемся декодировать -- если
   инициализировать регистр нулями ровно на границе SIGNAL-байта, первые
   биты (включая сам SIGNAL) декодируются неверно.
2. CFO (несовпадение кварцевых генераторов HackRF/ESP32, эмпирически
   ~-176 кГц, очень стабильно и воспроизводимо) вносит постоянный фазовый
   сдвиг ~-63.5° МЕЖДУ СОСЕДНИМИ символами -- без компенсации дифференциальное
   DBPSK-детектирование (сравнение знака Re(c[k]*conj(c[k-1]))) даёт случайные
   битовые ошибки. Оценивается без знания данных через возведение в квадрат
   differential-произведения (убирает ±1 неоднозначность бита, оставляя
   удвоенную фазу CFO) -- стандартный приём для non-data-aided CFO-оценки
   в DBPSK.
"""
import numpy as np

from extract_session import make_barker_reference

SFD_BITS = [1, 1, 1, 1, 0, 0, 1, 1, 1, 0, 1, 0, 0, 0, 0, 0]  # 0xF3A0 (справочно, не используется для синхронизации -- см. docstring)

FRAME_TYPE_NAMES = {
    (0b00, 0b1000): "beacon",
    (0b00, 0b0101): "probe_resp",
    (0b00, 0b0100): "probe_req",
    (0b00, 0b1100): "deauth",
    (0b00, 0b1010): "disassoc",
    (0b00, 0b0000): "assoc_req",
    (0b00, 0b0001): "assoc_resp",
    (0b01, 0b1000): "block_ack",
    (0b01, 0b1010): "ps_poll",
    (0b01, 0b1011): "rts",
    (0b01, 0b1100): "cts",
    (0b01, 0b1101): "ack",
    (0b01, 0b1110): "cf_end",
    (0b10, 0b1000): "data",
    (0b10, 0b0100): "null",
    (0b10, 0b1100): "qos_data",
}
DEAUTH_LIKE_SUBTYPES = {0b1100, 0b1010}  # deauth, disassoc
MGMT_FRAME_TYPE = 0b00
CONTROL_FRAME_TYPE = 0b01
CTS_SUBTYPE = 0b1100
BROADCAST_MAC = 'ff:ff:ff:ff:ff:ff'

# Поиск начала заголовка (SIGNAL байта) -- SYNC(128 симв.)+SFD(16 симв.)=144,
# перебираем с запасом на джиттер определения burst_start детектором всплесков.
HEADER_SEARCH_RANGE = range(120, 170)
WARMUP_BITS = 16  # сколько бит "прогрева" скармливаем дескремблеру перед полезными


def symbol_correlations(iq, start, n_symbols, symbol_len, barker_ref):
    """Комплексная (НЕ по модулю) корреляция каждого 1-символьного (20 отсч.
    при 20 Мсэмп/с) окна против опорной Баркер-11 последовательности --
    сохраняет фазу, нужную для дифференциального DBPSK-декодирования."""
    end = start + n_symbols * symbol_len
    if start < 0 or end > len(iq):
        return np.array([], dtype=np.complex64)
    seg = iq[start:end].reshape(n_symbols, symbol_len)
    return seg @ barker_ref  # (n_symbols,) complex


def find_symbol_alignment(iq, burst_start, symbol_len, barker_ref, probe_symbols=48):
    """burst_start из Barker-магнитудного детектора может быть сдвинут на
    несколько отсчётов от истинной границы символа -- перебираем ВСЕ сдвиги
    0..symbol_len-1 и берём тот, что даёт максимальную среднюю |корреляцию|
    на первых probe_symbols символах SYNC (там должен быть чистый, сильный
    сигнал вне зависимости от скремблированных бит).

    Производительность: раньше это было 20 отдельных вызовов
    symbol_correlations (каждый -- свежий reshape+matmul) -- именно это, а
    не дескремблер, оказалось главным узким местом decode_frame (профайлинг:
    67% времени), критично важным при плотном потоке атаки (см. комментарий
    в descramble()). np.correlate (тот же приём, что и в burst-детекторе
    extract_session.py) даёт корреляцию на КАЖДОМ отсчёте ОДНИМ оптимизированным
    вызовом -- быстрее, чем 20 мелких matmul'ов (sliding_window_view тоже
    пробовали: из-за страйдед-памяти ломает BLAS, оказалось медленнее)."""
    span = probe_symbols * symbol_len + symbol_len
    if burst_start < 0 or burst_start + span > len(iq):
        return 0, -1.0
    segment = iq[burst_start:burst_start + span]
    ci = np.correlate(segment.real, barker_ref, mode='valid')
    cq = np.correlate(segment.imag, barker_ref, mode='valid')
    corrs_all = ci + 1j * cq  # (span-symbol_len+1,) complex -- корреляция на каждом отсчёте
    # Было: python-цикл из 20 отдельных np.mean(np.abs(...)) -- теперь один
    # reshape+transpose даёт все 20 кандидатных сдвигов сразу, усредняем одним
    # вызовом (была ощутимая доля времени decode_frame при профилировании).
    usable = corrs_all[:probe_symbols * symbol_len].reshape(probe_symbols, symbol_len).T
    scores = np.abs(usable).mean(axis=1)  # (symbol_len,)
    best_off = int(np.argmax(scores))
    return best_off, float(scores[best_off])


def estimate_cfo_phase(diff_products):
    """Non-data-aided оценка фазового сдвига CFO между соседними символами:
    возведение дифференциального произведения в квадрат убирает зависимость
    от переданного бита (0/pi бит -> 0/2pi после *2 -> исчезает mod 2pi),
    оставляя удвоенную фазу CFO. Ambiguity +-pi в результате не важна --
    она эквивалентна глобальной инверсии бит, а абсолютная полярность DBPSK
    всё равно разрешается только через CRC-проверку ниже."""
    if len(diff_products) == 0:
        return 0.0
    return float(np.angle(np.mean(diff_products.astype(np.complex128) ** 2)) / 2)


def diff_decode_bits(corrs, cfo_phase=None):
    """DBPSK: бит=1 если фаза символа k относительно k-1 развёрнута на ~180,
    бит=0 если фаза та же, ПОСЛЕ компенсации CFO (см. estimate_cfo_phase).
    corrs[0] не декодируется (нет предыдущего)."""
    if len(corrs) < 2:
        return np.array([], dtype=np.int8), 0.0
    prod = corrs[1:] * np.conj(corrs[:-1])
    if cfo_phase is None:
        cfo_phase = estimate_cfo_phase(prod)
    prod_corr = prod * np.exp(-1j * cfo_phase)
    return (prod_corr.real < 0).astype(np.int8), cfo_phase


def descramble(bits):
    """Самосинхронизирующийся дескремблер 802.11, G(x) = x^-7 + x^-4 + 1.
    Регистр хранит последние 7 ПРИНЯТЫХ (ещё скремблированных) бит -- после
    >=7 бит реальной истории выход корректен независимо от начального
    состояния регистра (поэтому вызывающий код обязан передавать WARMUP_BITS
    "лишних" бит ДО интересующего места и отбрасывать их на выходе).

    ВАЖНО (производительность): этот скремблер зависит только от ВХОДНЫХ
    (принятых) бит, не от уже вычисленного выхода -- out[i] = bits[i] XOR
    bits[i-4] XOR bits[i-7] -- поэтому он НЕ последовательный по своей сути
    и полностью векторизуется, несмотря на то, что выглядит как сдвиговый
    регистр. Раньше это был python-цикл по одному биту -- при плотном
    потоке атаки (сотни-тысячи decode_frame() в секунду) он не успевал за
    реальным временем и hackrf_transfer начинал терять сэмплы (подтверждено
    эмпирически: throughput падал с ожидаемых ~40 МБ/с до 1.6-14 МБ/с)."""
    bits = np.asarray(bits, dtype=np.int8)
    n = len(bits)
    padded = np.concatenate([np.zeros(7, dtype=np.int8), bits])
    return bits ^ padded[3:3 + n] ^ padded[0:n]


def bits_to_bytes_lsb_first(bits):
    """802.11 PLCP/MAC поля передаются бит-0 (LSB) первым в каждом байте.
    np.packbits(bitorder='little') делает ровно это за один вызов --
    см. комментарий в descramble() про то, почему скорость здесь важна."""
    bits = np.asarray(bits, dtype=np.uint8)
    n = (len(bits) // 8) * 8
    return np.packbits(bits[:n].reshape(-1, 8), axis=-1, bitorder='little').astype(int).ravel().tolist()


def _make_crc16_table():
    table = []
    for i in range(256):
        crc = i
        for _ in range(8):
            crc = (crc >> 1) ^ 0x8408 if crc & 1 else crc >> 1
        table.append(crc)
    return table


_CRC16_TABLE = _make_crc16_table()


def crc16_ccitt_80211(data_bytes):
    """CRC-16 для PLCP-заголовка (CCITT/X-25 вариант: полином 0x8408
    бит-реверснутый, init=0xFFFF, инверсия на выходе) -- проверено эмпирически
    совпадает с CRC, передаваемым в заголовке реальных захваченных кадров.
    Табличная версия (8 бит/байт -> 1 операция вместо 8) -- проверена на
    2000 случайных входах, даёт идентичный результат побитовой версии;
    вызывается до ~25 раз на каждую decode_frame() (перебор HEADER_SEARCH_RANGE),
    заметная доля времени при профилировании."""
    crc = 0xFFFF
    for byte in data_bytes:
        crc = (crc >> 8) ^ _CRC16_TABLE[(crc ^ int(byte)) & 0xFF]
    return (~crc) & 0xFFFF


def decode_plcp_header(iq, burst_start, sample_rate):
    """Перебирает позицию начала SIGNAL-байта в окне HEADER_SEARCH_RANGE,
    для каждой кандидатной позиции дескремблирует С ПРОГРЕВОМ и проверяет
    CRC -- возвращает первую валидную находку (или None)."""
    barker_ref, symbol_len = make_barker_reference(sample_rate)
    ref_real = barker_ref.real.astype(np.float32)
    # complex64 @ complex64 использует быстрый BLAS-путь; complex64 @ float32
    # -- НЕТ (падает на медленный generic ufunc, ~40x медленнее, подтверждено
    # замером) -- именно это, а не что-либо ещё, было главным узким местом
    # decode_frame весь день. ref_real (float32) оставляем для
    # find_symbol_alignment (там real@real через np.correlate, без проблемы).
    ref_c64 = ref_real.astype(np.complex64)

    off, align_score = find_symbol_alignment(iq, burst_start, symbol_len, ref_real)
    aligned_start = burst_start + off

    max_h = max(HEADER_SEARCH_RANGE) + 48 + 2
    corrs = symbol_correlations(iq, aligned_start, max_h, symbol_len, ref_c64)
    if len(corrs) < max_h - 1:
        return None
    all_diff = corrs[1:] * np.conj(corrs[:-1])
    cfo_phase = estimate_cfo_phase(all_diff)
    bits_all = (all_diff * np.exp(-1j * cfo_phase)).real < 0  # bool array, index k = diff between symbol k,k+1

    for H in HEADER_SEARCH_RANGE:
        lo = H - WARMUP_BITS
        hi = H + 48
        if lo < 0 or hi > len(bits_all):
            continue
        window = bits_all[lo:hi].astype(np.int8)
        descr = descramble(window)
        useful = descr[WARMUP_BITS:]
        hbytes = bits_to_bytes_lsb_first(useful)
        if len(hbytes) < 6:
            continue
        signal, service, len_lo, len_hi, crc_lo, crc_hi = hbytes[:6]
        length_us = len_lo | (len_hi << 8)
        crc_rx = crc_lo | (crc_hi << 8)
        crc_calc = crc16_ccitt_80211(hbytes[:4])
        if crc_rx == crc_calc:
            return dict(
                aligned_start=aligned_start,
                align_score=align_score,
                cfo_phase=cfo_phase,
                header_start_bit=H,
                signal=signal,
                service=service,
                length_us=length_us,
                crc_ok=True,
                symbol_len=symbol_len,
            )
    return None


def decode_mpdu(iq, aligned_start, header_start_bit, symbol_len, n_bytes, sample_rate, cfo_phase):
    """Декодирует MPDU (MAC-кадр) после PLCP-заголовка (при рейте 1 Мбит/с,
    SIGNAL=0x0A) -- тот же DBPSK/Barker-11; дескремблер снова "прогревается"
    на WARMUP_BITS бит хвоста заголовка, т.к. самосинхронизирующийся
    дескремблер не хранит состояние между вызовами -- это не ошибка, а
    единообразный способ избежать явного переноса регистра между стадиями."""
    barker_ref, _ = make_barker_reference(sample_rate)
    ref_c64 = barker_ref.real.astype(np.complex64)  # см. комментарий в decode_plcp_header
    n_bits_needed = n_bytes * 8
    mpdu_start = header_start_bit + 48  # конец PLCP-заголовка = начало MPDU

    lo = mpdu_start - WARMUP_BITS
    hi = mpdu_start + n_bits_needed
    n_symbols_needed = hi - lo + 1  # +1 т.к. diff теряет первый символ блока
    corrs = symbol_correlations(iq, aligned_start + lo * symbol_len, n_symbols_needed, symbol_len, ref_c64)
    if len(corrs) < n_symbols_needed:
        return None
    bits, _ = diff_decode_bits(corrs, cfo_phase=cfo_phase)
    if len(bits) < WARMUP_BITS + n_bits_needed:
        return None
    window = bits[:WARMUP_BITS + n_bits_needed]
    descr = descramble(window)
    useful = descr[WARMUP_BITS:]
    return bits_to_bytes_lsb_first(useful)


def parse_mac_header(mpdu_bytes):
    if len(mpdu_bytes) < 10:
        return None
    fmt = lambda a: ':'.join(f'{x:02x}' for x in a)
    fc0, fc1 = mpdu_bytes[0], mpdu_bytes[1]
    ftype = (fc0 >> 2) & 0b11
    fsubtype = (fc0 >> 4) & 0b1111
    name = FRAME_TYPE_NAMES.get((ftype, fsubtype), f"type{ftype}.{fsubtype}")
    out = dict(frame_type=ftype, frame_subtype=fsubtype, frame_name=name,
               is_deauth_like=(ftype == MGMT_FRAME_TYPE and fsubtype in DEAUTH_LIKE_SUBTYPES),
               is_broadcast_cts=False)
    if len(mpdu_bytes) >= 22:
        out['addr1'] = fmt(mpdu_bytes[4:10])
        out['addr2'] = fmt(mpdu_bytes[10:16])
        out['addr3'] = fmt(mpdu_bytes[16:22])
    elif ftype == CONTROL_FRAME_TYPE and len(mpdu_bytes) >= 10:
        # Короткие control-кадры (CTS/ACK: FC(2)+Duration(2)+RA(6)=10 байт,
        # без addr2/addr3) -- у них только одно адресное поле, получатель (RA).
        out['ra'] = fmt(mpdu_bytes[4:10])
        if fsubtype == CTS_SUBTYPE and out['ra'] == BROADCAST_MAC:
            # Легитимный CTS ВСЕГДА адресован конкретной станции (ответ на её
            # RTS) -- CTS на broadcast не имеет законного применения вообще,
            # это самостоятельный признак атаки (channel reservation / "CTS
            # flood" DoS), не нуждающийся в проверке заявленного адреса
            # (у CTS его просто нет -- нет addr2/addr3 для сравнения с BSSID).
            out['is_broadcast_cts'] = True
    return out


def decode_frame(iq, burst_start, sample_rate):
    """Полный конвейер: burst_start (из find_burst_starts) -> PLCP header ->
    (если rate=1Mbps и CRC сошёлся) -> MAC header. Возвращает dict с диагноз-
    ной информацией на каждом уровне, даже при частичном успехе."""
    hdr = decode_plcp_header(iq, burst_start, sample_rate)
    if hdr is None:
        return dict(ok=False, stage='header_not_found')
    if hdr['signal'] != 0x0A:
        return dict(ok=False, stage='unsupported_rate', **hdr)

    n_bytes = hdr['length_us'] // 8
    if not (4 <= n_bytes <= 400) or hdr['length_us'] % 8 != 0:
        return dict(ok=False, stage='bad_length', **hdr)

    mpdu = decode_mpdu(iq, hdr['aligned_start'], hdr['header_start_bit'], hdr['symbol_len'],
                        n_bytes, sample_rate, hdr['cfo_phase'])
    if mpdu is None:
        return dict(ok=False, stage='mpdu_decode_fail', **hdr)
    mac = parse_mac_header(mpdu)
    if mac is None:
        return dict(ok=False, stage='mac_header_too_short', **hdr)
    return dict(ok=True, **hdr, **mac, mpdu_len=len(mpdu))
