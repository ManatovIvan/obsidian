#!/usr/bin/env python3
"""Decode 802.11 frames from a raw HackRF IQ capture (int8 interleaved I/Q)
using the flat gr-ieee802-11 RX chain (mirrors examples/wifi_rx.grc, minus Qt/UHD)."""
import sys
import time
import pmt
from gnuradio import gr, blocks, fft
from gnuradio.fft import window
import ieee802_11

FRAME_TYPES = {
    (0, 0xc): "MGMT/DEAUTH",
    (0, 0xa): "MGMT/DISASSOC",
    (0, 0x8): "MGMT/BEACON",
    (0, 0x4): "MGMT/PROBE_REQ",
    (0, 0x5): "MGMT/PROBE_RESP",
    (0, 0xb): "MGMT/AUTH",
    (0, 0x0): "MGMT/ASSOC_REQ",
    (0, 0x1): "MGMT/ASSOC_RESP",
    (1, 0xc): "CTRL/RTS",
    (1, 0xd): "CTRL/CTS",
    (1, 0xb): "CTRL/ACK",
    (2, 0x0): "DATA",
    (2, 0x8): "DATA/QOS",
}

captured = []


def mac_addr(b):
    return ":".join(f"{x:02x}" for x in b)


def on_mac_pdu(pdu):
    try:
        data = bytes(pmt.u8vector_elements(pmt.cdr(pdu)))
    except Exception as e:
        print("PDU decode error:", e)
        return
    if len(data) < 24:
        print(f"[short frame, {len(data)}B] {data.hex()}")
        return
    fc0 = data[0]
    ftype = (fc0 >> 2) & 0x3
    fsub = (fc0 >> 4) & 0xF
    addr1 = mac_addr(data[4:10])
    addr2 = mac_addr(data[10:16])
    addr3 = mac_addr(data[16:22])
    label = FRAME_TYPES.get((ftype, fsub), f"type={ftype} subtype={fsub}")
    entry = dict(label=label, addr1=addr1, addr2=addr2, addr3=addr3, len=len(data), t=time.time())
    captured.append(entry)
    print(f"[{label}] addr1(dst)={addr1} addr2(src)={addr2} addr3(bssid)={addr3} len={len(data)}", flush=True)


class MacSink(gr.basic_block):
    def __init__(self):
        gr.basic_block.__init__(self, name="mac_sink", in_sig=[], out_sig=[])
        self.message_port_register_in(pmt.intern('in'))
        self.set_msg_handler(pmt.intern('in'), self.handle)

    def handle(self, pdu):
        on_mac_pdu(pdu)


class WifiRxFlat(gr.top_block):
    def __init__(self, filename, samp_rate=20e6, freq=2472e6):
        gr.top_block.__init__(self, "wifi_rx_flat")

        window_size = 48
        sync_length = 320
        chan_est = 0  # LS

        self.file_source = blocks.file_source(gr.sizeof_char, filename, False)
        self.i2c = blocks.interleaved_char_to_complex(False, 1.0 / 127.0)

        self.blocks_complex_to_mag_0 = blocks.complex_to_mag(1)
        self.blocks_complex_to_mag_squared_0 = blocks.complex_to_mag_squared(1)
        self.blocks_conjugate_cc_0 = blocks.conjugate_cc()
        self.blocks_delay_0 = blocks.delay(gr.sizeof_gr_complex * 1, sync_length)
        self.blocks_delay_0_0 = blocks.delay(gr.sizeof_gr_complex * 1, 16)
        self.blocks_divide_xx_0 = blocks.divide_ff(1)
        self.blocks_moving_average_xx_0 = blocks.moving_average_ff((window_size + 16), 1, 4000, 1)
        self.blocks_moving_average_xx_1 = blocks.moving_average_cc(window_size, 1, 4000, 1)
        self.blocks_multiply_xx_0 = blocks.multiply_vcc(1)
        self.blocks_stream_to_vector_0 = blocks.stream_to_vector(gr.sizeof_gr_complex * 1, 64)
        self.fft_vxx_0 = fft.fft_vcc(64, True, window.rectangular(64), True, 1)

        self.ieee802_11_sync_short_0 = ieee802_11.sync_short(0.56, 2, False, False)
        self.ieee802_11_sync_long_0 = ieee802_11.sync_long(sync_length, False, False)
        self.ieee802_11_frame_equalizer_0 = ieee802_11.frame_equalizer(
            ieee802_11.Equalizer(chan_est), freq, samp_rate, False, False)
        self.ieee802_11_decode_mac_0 = ieee802_11.decode_mac(True, False)

        self.mac_sink = MacSink()
        self.null_sink_f = blocks.null_sink(gr.sizeof_float)

        # Source fan-out (mirrors wifi_rx.grc wiring)
        self.connect(self.file_source, self.i2c)
        self.connect((self.i2c, 0), (self.blocks_complex_to_mag_squared_0, 0))
        self.connect((self.i2c, 0), (self.blocks_delay_0_0, 0))
        self.connect((self.i2c, 0), (self.blocks_multiply_xx_0, 0))

        self.connect((self.blocks_complex_to_mag_squared_0, 0), (self.blocks_moving_average_xx_0, 0))
        self.connect((self.blocks_moving_average_xx_0, 0), (self.blocks_divide_xx_0, 1))

        self.connect((self.blocks_delay_0_0, 0), (self.blocks_conjugate_cc_0, 0))
        self.connect((self.blocks_delay_0_0, 0), (self.ieee802_11_sync_short_0, 0))
        self.connect((self.blocks_conjugate_cc_0, 0), (self.blocks_multiply_xx_0, 1))
        self.connect((self.blocks_multiply_xx_0, 0), (self.blocks_moving_average_xx_1, 0))
        self.connect((self.blocks_moving_average_xx_1, 0), (self.blocks_complex_to_mag_0, 0))
        self.connect((self.blocks_moving_average_xx_1, 0), (self.ieee802_11_sync_short_0, 1))
        self.connect((self.blocks_complex_to_mag_0, 0), (self.blocks_divide_xx_0, 0))
        self.connect((self.blocks_divide_xx_0, 0), (self.ieee802_11_sync_short_0, 2))
        self.connect((self.blocks_divide_xx_0, 0), (self.null_sink_f, 0))

        self.connect((self.ieee802_11_sync_short_0, 0), (self.blocks_delay_0, 0))
        self.connect((self.ieee802_11_sync_short_0, 0), (self.ieee802_11_sync_long_0, 0))
        self.connect((self.blocks_delay_0, 0), (self.ieee802_11_sync_long_0, 1))

        self.connect((self.ieee802_11_sync_long_0, 0), (self.blocks_stream_to_vector_0, 0))
        self.connect((self.blocks_stream_to_vector_0, 0), (self.fft_vxx_0, 0))
        self.connect((self.fft_vxx_0, 0), (self.ieee802_11_frame_equalizer_0, 0))
        self.connect((self.ieee802_11_frame_equalizer_0, 0), (self.ieee802_11_decode_mac_0, 0))

        self.msg_connect((self.ieee802_11_decode_mac_0, 'out'), (self.mac_sink, 'in'))


if __name__ == "__main__":
    fname = sys.argv[1] if len(sys.argv) > 1 else "trial01_deauth.bin"
    tb = WifiRxFlat(fname)
    print(f"Decoding {fname} ...", flush=True)
    tb.start()
    tb.wait()
    print(f"\nTotal frames decoded: {len(captured)}")
    deauths = [c for c in captured if "DEAUTH" in c["label"]]
    print(f"Deauth frames found: {len(deauths)}")
    for d in deauths:
        print(" ", d)
