"""
common.py -- small helpers shared by the mission scripts (Team 27, Module 2)
"""
import glob
import json
import os
import tempfile
import time

import numpy as np

os.environ.setdefault("MPLCONFIGDIR", os.path.join(tempfile.gettempdir(), "mpl-team27"))
import matplotlib  # noqa: E402

matplotlib.use("Agg")                       # draw to files, no window needed
import matplotlib.pyplot as plt  # noqa: E402,F401

from board_link import Board  # noqa: E402
from team_audio import CLASSES, clip_list, get_clip  # noqa: E402,F401

TEAM = 27
HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(HERE, "results")
FIGS = os.path.join(HERE, "figs")
os.makedirs(RESULTS, exist_ok=True)
os.makedirs(FIGS, exist_ok=True)


def find_ports():
    """{'com': ..., 'usb': ...} on this Mac. Override with the env variables COM_PORT / USB_PORT.
    COM = the CH343 bridge (long serial-number name). USB = the chip's own USB (short name)."""
    names = sorted(glob.glob("/dev/cu.usbmodem*"))
    com = [p for p in names if len(p.split("usbmodem")[1]) >= 8]
    usb = [p for p in names if p not in com]
    return {"com": os.environ.get("COM_PORT") or (com[0] if com else None),
            "usb": os.environ.get("USB_PORT") or (usb[0] if usb else None)}


def connect(which, tries=8):
    """Open a port and wait until the board answers PING (it may have just restarted)."""
    port = find_ports()[which]
    if not port:
        raise SystemExit(f"no {which.upper()} port found; check the cable")
    last = None
    # A script that crashed may have left the COM side at a higher baud: try those too, then go back to 921600.
    bauds = (921600, 2000000, 3000000, 4000000) if which == "com" else (921600,)
    for _ in range(tries):
        for baud in bauds:
            try:
                b = Board(port, baud, timeout=1.0)
                # A bare newline ends any half line of junk in the board's text buffer (it answers ERR),
                # then we throw that answer away, so PING starts on a clean line.
                b.ser.write(b"\n")
                time.sleep(0.2)
                b.ser.reset_input_buffer()
                try:
                    if b.ping():
                        if baud != 921600:
                            b.set_baud(921600)
                        b.ser.timeout = 5.0
                        return b
                except TimeoutError as e:
                    last = e
                b.ser.write(b"\n")
                b.close()
            except OSError as e:
                last = e
        time.sleep(1.0)
    raise SystemExit(f"board does not answer on {port}: {last}")


def save_json(name, obj):
    def conv(o):
        if isinstance(o, np.integer):
            return int(o)
        if isinstance(o, np.floating):
            return float(o)
        if isinstance(o, np.ndarray):
            return o.tolist()
        raise TypeError(type(o))

    with open(os.path.join(RESULTS, name), "w") as f:
        json.dump(obj, f, indent=1, default=conv)


def all_audio(fs=16000, antialias=True, ids=None):
    """All 144 clips (or the given ids) joined end to end, float32."""
    ids = range(144) if ids is None else ids
    return np.concatenate([get_clip(TEAM, i, fs, antialias=antialias) for i in ids])
