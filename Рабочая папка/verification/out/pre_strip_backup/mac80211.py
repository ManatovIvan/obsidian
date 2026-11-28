"""Разбор заголовка MAC-кадра 802.11 из байтов MPDU (после проверки FCS).

Обоснования: ⟦JHCW99MH с.N: «цитата»⟧ — дословный фрагмент IEEE Std 802.11-2020 (PDF VI9FAQRH),
страница PDF N, проверяется check_citations.py; ВЫБОР — решение этого кода с причиной.
"""

# Таблица 9-1 (Type, Subtype). Цитаты — для типов, которые встречаются в выводе разметки;
# остальные строки словаря взяты из той же таблицы на с.759–760 и проверяются глазами.
TYPE_NAMES = {
    (0, 0): "assoc_req", (0, 1): "assoc_resp", (0, 2): "reassoc_req", (0, 3): "reassoc_resp",
    (0, 4): "probe_req",
    (0, 5): "probe_resp",                         # ⟦JHCW99MH с.759: «00 Management 0101 Probe Response»⟧ zotero://open-pdf/library/items/VI9FAQRH?page=759&annotation=3RG4CQCI
    (0, 8): "beacon",                             # ⟦JHCW99MH с.760: «00 Management 1000 Beacon»⟧ zotero://open-pdf/library/items/VI9FAQRH?page=760&annotation=MN85IHE4
    (0, 9): "atim",
    (0, 10): "disassoc",                          # ⟦JHCW99MH с.760: «00 Management 1010 Disassociation»⟧ zotero://open-pdf/library/items/VI9FAQRH?page=760&annotation=GCQSG7R6
    (0, 11): "auth",
    (0, 12): "deauth",                            # ⟦JHCW99MH с.760: «00 Management 1100 Deauthentication»⟧ zotero://open-pdf/library/items/VI9FAQRH?page=760&annotation=U47KT73S
    (0, 13): "action",
    (1, 8): "block_ack_req", (1, 9): "block_ack", (1, 10): "ps_poll", (1, 11): "rts",
    (1, 12): "cts",
    (1, 13): "ack",                               # ⟦JHCW99MH с.760: «01 Control 1101 Ack»⟧ zotero://open-pdf/library/items/VI9FAQRH?page=760&annotation=UIQGH6N3
    (1, 14): "cf_end",
    (2, 0): "data",                               # ⟦JHCW99MH с.760: «10 Data 0000 Data»⟧ zotero://open-pdf/library/items/VI9FAQRH?page=760&annotation=HT9AI99M
    (2, 4): "null",
    (2, 8): "qos_data",                           # ⟦JHCW99MH с.760: «10 Data 1000 QoS Data»⟧ zotero://open-pdf/library/items/VI9FAQRH?page=760&annotation=KAKAQRH4
    (2, 12): "qos_null",
}
CONTROL_WITH_TA = {
    8,                                            # ⟦JHCW99MH с.800: «Frame Control Duration RA TA BAR Control BAR Information FCS»⟧ zotero://open-pdf/library/items/VI9FAQRH?page=800&annotation=VQX2NAGT
    9,                                            # ⟦JHCW99MH с.803: «Frame Control Duration RA TA BA Control BA Information FCS»⟧ zotero://open-pdf/library/items/VI9FAQRH?page=803&annotation=XN3NNQZT
    10,                                           # ⟦JHCW99MH с.799: «Frame Control Duration/ID BSSID(RA) TA FCS»⟧ zotero://open-pdf/library/items/VI9FAQRH?page=799&annotation=P9XAZBVC
    11,                                           # ⟦JHCW99MH с.797: «Frame Control Duration RA TA FCS»⟧ zotero://open-pdf/library/items/VI9FAQRH?page=797&annotation=DJPD4AQT
    14,                                           # ⟦JHCW99MH с.799: «Frame Control Duration RA BSSID(TA) FCS»⟧ zotero://open-pdf/library/items/VI9FAQRH?page=799&annotation=3EF2PBNS
}
MIN_LEN = 2 + 2 + 6 + 4                           # ⟦JHCW99MH с.757: «the first three fields (Frame Control, Duration/ID, and Address 1) and the last field (FCS)»⟧ zotero://open-pdf/library/items/VI9FAQRH?page=757&annotation=CMKMPVIJ


def mac_str(b):
    return ":".join(f"{v:02x}" for v in b)        # ВЫБОР: привычная запись MAC-адреса (октеты в порядке передачи)


def parse(mpdu):
    """Возвращает словарь полей. Адрес передатчика (TA) — Address 2, если он есть в кадре такого типа:
    ⟦JHCW99MH с.770: «The TA field contains an IEEE MAC address that identifies the STA that has transmitted, onto the WM, the»⟧ zotero://open-pdf/library/items/VI9FAQRH?page=770&annotation=PWPQ93ZI"""
    out = {"ftype": None, "subtype": None, "name": None, "a1": None, "a2": None, "a3": None,
           "seq": None, "ssid": None, "reason": None, "protected": None, "tods": None, "fromds": None}
    if len(mpdu) < MIN_LEN:
        return out
    fc = mpdu[0] | (mpdu[1] << 8)                 # ⟦JHCW99MH с.755: «The octets in fields longer than a single octet are sent to the PHY in order from the octet containing the lowest numbered bits»⟧ zotero://open-pdf/library/items/VI9FAQRH?page=755&annotation=WIXUI67W
    if fc & 0b11:                                 # ⟦JHCW99MH с.759: «the value of the protocol version is 0 for MAC frames as described in 9.2»⟧ zotero://open-pdf/library/items/VI9FAQRH?page=759&annotation=FVF3QGS4
        out["name"] = "bad_version"
        return out
    ftype, sub = (fc >> 2) & 0b11, (fc >> 4) & 0b1111
                                                  # ВИЗУАЛЬНО JHCW99MH с.758 zotero://open-pdf/library/items/VI9FAQRH?page=758, рис. 9-3: B0–B1 Protocol Version, B2–B3 Type,
                                                  #   B4–B7 Subtype, B8 To DS, B9 From DS, B14 Protected Frame
                                                  #   (подписи битов в pdftotext разъезжаются по колонкам)
    out.update(ftype=ftype, subtype=sub, name=TYPE_NAMES.get((ftype, sub), f"t{ftype}s{sub}"),
               tods=(fc >> 8) & 1, fromds=(fc >> 9) & 1, protected=(fc >> 14) & 1)
    out["a1"] = mac_str(mpdu[4:10])               # ⟦JHCW99MH с.822: «2 2 6 6 6 2 0 or 4 variable 4»⟧ zotero://open-pdf/library/items/VI9FAQRH?page=822&annotation=C7WG4TW2 — FC 2, Duration 2, Address 1
    if ftype == 1:                                # управляющие кадры: TA есть только у CONTROL_WITH_TA
        if sub in CONTROL_WITH_TA and len(mpdu) >= 16 + 4:
            out["a2"] = mac_str(mpdu[10:16])
        return out
    if len(mpdu) < 24 + 4:                        # 2+2+6+6+6+2 = 24 октета заголовка (см. цитату с.822 выше)
        return out
    out["a2"] = mac_str(mpdu[10:16])              # ⟦JHCW99MH с.823: «The Address 2 field of the Management frame is the TA (=SA)»⟧ zotero://open-pdf/library/items/VI9FAQRH?page=823&annotation=Q22PBCN2
                                                  # ⟦JHCW99MH с.815: «The Frame Control, Duration, Address 1, Address 2, Address 3, and Sequence Control fields are present in all data frame subtypes.»⟧ zotero://open-pdf/library/items/VI9FAQRH?page=815&annotation=9GB7PRNZ
    out["a3"] = mac_str(mpdu[16:22])
    out["seq"] = (mpdu[22] | (mpdu[23] << 8)) >> 4  # ВИЗУАЛЬНО JHCW99MH с.770 zotero://open-pdf/library/items/VI9FAQRH?page=770, рис. 9-7: Fragment Number B0–B3, Sequence Number B4–B15
    body = mpdu[24:-4]                            # ВЫБОР: без HT Control — для кадров DSSS бит +HTC не ожидается
    if ftype == 0 and sub in (5, 8) and len(body) >= 12:  # Probe Response, Beacon
        i = 8 + 2 + 2
        # ⟦JHCW99MH с.825: «1 Timestamp See 9.4.1.10 for Timestamp field format.»⟧ zotero://open-pdf/library/items/VI9FAQRH?page=825&annotation=99GCDHZS (Beacon; Probe Response — с.845)
        # ⟦JHCW99MH с.880: «The length of the Timestamp field is 8 octets.»⟧ zotero://open-pdf/library/items/VI9FAQRH?page=880&annotation=KXG73QVA
        # ⟦JHCW99MH с.868: «The length of the Beacon Interval field is 2 octets.»⟧ zotero://open-pdf/library/items/VI9FAQRH?page=868&annotation=K8KI3P2S
        # ⟦JHCW99MH с.868: «The length of the Capability Information field is 2 octets.»⟧ zotero://open-pdf/library/items/VI9FAQRH?page=868&annotation=6R6DQ9BX
        while i + 2 <= len(body):
            eid, ln = body[i], body[i + 1]        # ⟦JHCW99MH с.940: «Octets: 1 1 0 or 1 variable»⟧ zotero://open-pdf/library/items/VI9FAQRH?page=940&annotation=BMMMZIMV — Element ID, Length, ...
            if eid == 0:                          # ⟦JHCW99MH с.940: «SSID (see 9.4.2.2) 0»⟧ zotero://open-pdf/library/items/VI9FAQRH?page=940&annotation=7JK274NE
                out["ssid"] = body[i + 2:i + 2 + ln].decode("utf-8", errors="replace")
                break                             # ВЫБОР: UTF-8 с заменой недопустимых байтов — только для отображения
            i += 2 + ln
    if ftype == 0 and sub in (10, 12) and len(body) >= 2:  # Disassociation, Deauthentication
        out["reason"] = body[0] | (body[1] << 8)  # ⟦JHCW99MH с.856: «1 Reason code»⟧ zotero://open-pdf/library/items/VI9FAQRH?page=856&annotation=ICAX6BIW (Disassociation — с.829)
                                                  # ⟦JHCW99MH с.871: «The length of the Reason Code field is 2 octets.»⟧ zotero://open-pdf/library/items/VI9FAQRH?page=871&annotation=HPTQGZWK
    return out