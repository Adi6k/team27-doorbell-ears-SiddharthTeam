"""
Mission 5 (board side): board features for all 144 clips under the other settings.
16 kHz int16 S=1 already exists (team27_board_dataset.npz, from Mission 4).
COM at 2 Mbaud, speed 4 (zero loss was shown up to 6 with features on).
"""
import numpy as np

import dsp
from common import HERE, all_audio, connect, save_json

SETTINGS = [  # name, fs, antialias, fmt, S, win, hop, nfft
    ("16k_i8_S1", 16000, True, "i8", 1.0, 480, 320, 512),
    ("16k_i8_S0.75", 16000, True, "i8", 0.75, 480, 320, 512),
    ("16k_i8_S0.5", 16000, True, "i8", 0.5, 480, 320, 512),
    ("8k_i16_nofilter", 8000, False, "i16", 1.0, 240, 160, 256),
]
b = connect("com")
b.set_baud(2000000)
store, summary = {}, {}
for name, fs, aa, fmt, S, win, hop, nfft in SETTINGS:
    x = all_audio(fs, antialias=aa)
    payload = dsp.pack(x, fmt, S)
    r = b.stream(payload, fs=fs, fmt=fmt, scale=S, win=win, hop=hop, nfft=nfft, mels=40, feat=True,
                 store="none", speed=4.0, extra_wait=20)
    s = r["board"]
    xq = dsp.unpack(payload, fmt, S)
    same = dsp.features(xq, fs, win, hop, nfft, 40)[r["frame_numbers"]]
    ok = (s["seq_gaps"] == 0 and s["bad_crc"] == 0 and s["samples"] == len(xq) and r["lost_features"] == 0
          and r["bad_crc_back"] == 0)
    summary[name] = dict(board=s, frames=len(r["frame_numbers"]), expected=r["expected_features"], zero_loss=ok,
                         max_db_board_vs_numpy_same_samples=float(np.abs(r["features"] - same).max()))
    print(f"{name:16s}: {len(r['frame_numbers'])}/{r['expected_features']} frames, zero loss {ok}, "
          f"board vs NumPy (same quantised samples) max {summary[name]['max_db_board_vs_numpy_same_samples']:.5f} dB")
    store[name + "__features"] = r["features"].astype(np.float32)
    store[name + "__first_sample"] = r["first_sample"]
    store[name + "__frame_number"] = r["frame_numbers"]
b.set_baud(921600)
b.close()
np.savez_compressed(f"{HERE}/results/m5_board_features.npz", **store)
save_json("m5_collect.json", summary)
