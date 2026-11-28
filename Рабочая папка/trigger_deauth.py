#!/usr/bin/env python3
"""Разовая отправка deauth-атаки через Marauder -- для ручного тестирования
live_monitor.py (запустить live_monitor в одном терминале, этот скрипт -- в другом)."""
import sys
from collect_session import MarauderDevice

port = sys.argv[1] if len(sys.argv) > 1 else '/dev/ttyUSB1'
bssid = sys.argv[2] if len(sys.argv) > 2 else '28:28:5d:e0:6c:c6'
channel = int(sys.argv[3]) if len(sys.argv) > 3 else 13
essid = sys.argv[4] if len(sys.argv) > 4 else 'urfu'

dev = MarauderDevice(port)
dev.ensure_target(bssid, channel, essid)
print(dev.start_deauth())
import time
time.sleep(3)
dev.stop()
dev.close()
