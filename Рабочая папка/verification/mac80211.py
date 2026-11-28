"""Разбор заголовка MAC-кадра 802.11 из байтов MPDU (после проверки FCS).

Обоснования строк кода (источники, цитаты, решения) — в хранилище статьи Obsidian, а не в коде.
"""

# Таблица 9-1 (Type, Subtype). Цитаты — для типов, которые встречаются в выводе разметки;
# остальные строки словаря взяты из той же таблицы на с.759–760 и проверяются глазами.
TYPE_NAMES = {
    (0, 0): "assoc_req", (0, 1): "assoc_resp", (0, 2): "reassoc_req", (0, 3): "reassoc_resp",
    (0, 4): "probe_req",
    (0, 5): "probe_resp",
    (0, 8): "beacon",
    (0, 9): "atim",
    (0, 10): "disassoc",
    (0, 11): "auth",
    (0, 12): "deauth",
    (0, 13): "action",
    (1, 8): "block_ack_req", (1, 9): "block_ack", (1, 10): "ps_poll", (1, 11): "rts",
    (1, 12): "cts",
    (1, 13): "ack",
    (1, 14): "cf_end",
    (2, 0): "data",
    (2, 4): "null",
    (2, 8): "qos_data",
    (2, 12): "qos_null",
}
CONTROL_WITH_TA = {
    8,
    9,
    10,
    11,
    14,
}
MIN_LEN = 2 + 2 + 6 + 4


def mac_str(b):
    return ":".join(f"{v:02x}" for v in b)        # ВЫБОР: привычная запись MAC-адреса (октеты в порядке передачи)


def parse(mpdu):
    """Возвращает словарь полей. Адрес передатчика (TA) — Address 2, если он есть в кадре такого типа."""
    out = {"ftype": None, "subtype": None, "name": None, "a1": None, "a2": None, "a3": None,
           "seq": None, "ssid": None, "reason": None, "protected": None, "tods": None, "fromds": None}
    if len(mpdu) < MIN_LEN:
        return out
    fc = mpdu[0] | (mpdu[1] << 8)
    if fc & 0b11:
        out["name"] = "bad_version"
        return out
    ftype, sub = (fc >> 2) & 0b11, (fc >> 4) & 0b1111
                                                  # B0–B1 Protocol Version, B2–B3 Type
                                                  #   B4–B7 Subtype, B8 To DS, B9 From DS, B14 Protected Frame
                                                  #   (подписи битов в pdftotext разъезжаются по колонкам)
    out.update(ftype=ftype, subtype=sub, name=TYPE_NAMES.get((ftype, sub), f"t{ftype}s{sub}"),
               tods=(fc >> 8) & 1, fromds=(fc >> 9) & 1, protected=(fc >> 14) & 1)
    out["a1"] = mac_str(mpdu[4:10])  # — FC 2, Duration 2, Address 1
    if ftype == 1:                                # управляющие кадры: TA есть только у CONTROL_WITH_TA
        if sub in CONTROL_WITH_TA and len(mpdu) >= 16 + 4:
            out["a2"] = mac_str(mpdu[10:16])
        return out
    if len(mpdu) < 24 + 4:                        # 2+2+6+6+6+2 = 24 октета заголовка (см. цитату с.822 выше)
        return out
    out["a2"] = mac_str(mpdu[10:16])
    out["a3"] = mac_str(mpdu[16:22])
    out["seq"] = (mpdu[22] | (mpdu[23] << 8)) >> 4  # Fragment Number B0–B3, Sequence Number B4–B15
    body = mpdu[24:-4]                            # ВЫБОР: без HT Control — для кадров DSSS бит +HTC не ожидается
    if ftype == 0 and sub in (5, 8) and len(body) >= 12:  # Probe Response, Beacon
        i = 8 + 2 + 2
        # тело Beacon и Probe Response: Timestamp 8, Beacon Interval 2, Capability Information 2 октета
        while i + 2 <= len(body):
            eid, ln = body[i], body[i + 1]  # Element ID и Length — по 1 октету
            if eid == 0:
                out["ssid"] = body[i + 2:i + 2 + ln].decode("utf-8", errors="replace")
                break                             # ВЫБОР: UTF-8 с заменой недопустимых байтов — только для отображения
            i += 2 + ln
    if ftype == 0 and sub in (10, 12) and len(body) >= 2:  # Disassociation, Deauthentication
        out["reason"] = body[0] | (body[1] << 8)  # (Disassociation — с.829)
    return out