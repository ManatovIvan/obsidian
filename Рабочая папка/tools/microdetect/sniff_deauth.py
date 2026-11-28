#!/usr/bin/env python3
"""Raw AF_PACKET sniffer for a monitor-mode interface. No extra deps (stdlib only).
Detects 802.11 deauth (and optionally other) management frames and prints/logs
precise kernel-timestamped events, so they can be correlated against a
simultaneous HackRF IQ capture on another machine.
"""
import socket
import struct
import sys
import time
import argparse

ETH_P_ALL = 0x0003
SO_TIMESTAMPNS = 35  # Linux


def parse_radiotap_len(buf):
    # bytes 2-3 (little-endian) = total radiotap header length
    return struct.unpack_from('<H', buf, 2)[0]


FRAME_NAMES = {
    (0, 0xc): "DEAUTH",
    (0, 0xa): "DISASSOC",
    (0, 0x8): "BEACON",
    (0, 0x4): "PROBE_REQ",
    (0, 0x5): "PROBE_RESP",
    (0, 0xb): "AUTH",
}


def mac(b):
    return ":".join(f"{x:02x}" for x in b)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("iface")
    ap.add_argument("--duration", type=float, default=10.0)
    ap.add_argument("--only", default="DEAUTH,DISASSOC", help="comma list of frame names to log, or ALL")
    ap.add_argument("--out", default=None, help="optional log file (timestamp,type,addr1,addr2,addr3)")
    args = ap.parse_args()
    only = None if args.only == "ALL" else set(args.only.split(","))

    s = socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.htons(ETH_P_ALL))
    s.setsockopt(socket.SOL_SOCKET, SO_TIMESTAMPNS, 1)
    s.bind((args.iface, 0))
    s.settimeout(0.5)

    outf = open(args.out, "a") if args.out else None
    t_end = time.time() + args.duration
    n_total = 0
    n_hit = 0
    print(f"sniffing {args.iface} for {args.duration}s (radiotap+802.11 raw)...", flush=True)
    while time.time() < t_end:
        try:
            ancdata_ts = None
            pkt, ancdata, flags, addr = s.recvmsg(4096, socket.CMSG_SPACE(16))
        except socket.timeout:
            continue
        except Exception as e:
            print("recv error:", e, file=sys.stderr)
            continue
        recv_wall = time.time()
        ts = recv_wall
        for level, ctype, cdata in ancdata:
            if level == socket.SOL_SOCKET and ctype == SO_TIMESTAMPNS:
                sec, nsec = struct.unpack_from('=qq', cdata, 0)
                ts = sec + nsec * 1e-9
        n_total += 1
        if len(pkt) < 4:
            continue
        rt_len = parse_radiotap_len(pkt)
        if rt_len >= len(pkt):
            continue
        mac_hdr = pkt[rt_len:]
        if len(mac_hdr) < 24:
            continue
        fc0 = mac_hdr[0]
        ftype = (fc0 >> 2) & 0x3
        fsub = (fc0 >> 4) & 0xF
        name = FRAME_NAMES.get((ftype, fsub))
        if name is None:
            continue
        if only and name not in only:
            continue
        addr1 = mac(mac_hdr[4:10])
        addr2 = mac(mac_hdr[10:16])
        addr3 = mac(mac_hdr[16:22])
        n_hit += 1
        line = f"{ts:.6f},{name},{addr1},{addr2},{addr3}"
        print(line, flush=True)
        if outf:
            outf.write(line + "\n")
            outf.flush()
    print(f"done. total_frames_seen={n_total} matched={n_hit}", flush=True)
    if outf:
        outf.close()


if __name__ == "__main__":
    main()
