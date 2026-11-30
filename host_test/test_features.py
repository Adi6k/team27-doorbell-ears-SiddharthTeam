"""Check features.h (compiled for the laptop) against the NumPy reference on identical quantised samples.
This does NOT replace the on-board check: the ESP32's maths library and compiler are different."""
import os, subprocess, sys, tempfile, time
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from team_audio import get_clip
import dsp

CASES = [  # name, fs, fmt, S, win, hop, nfft, mels, mfcc
    ("16k i16",            16000, "i16", 1.0,  480, 320, 512, 40, 0),
    ("16k i8 S=1",         16000, "i8",  1.0,  480, 320, 512, 40, 0),
    ("16k i8 S=0.5",       16000, "i8",  0.5,  480, 320, 512, 40, 0),
    ("8k i16",             8000,  "i16", 1.0,  240, 160, 256, 40, 0),
    ("16k i16 25/10 ms",   16000, "i16", 1.0,  400, 160, 512, 40, 0),
    ("16k i16 13 MFCC",    16000, "i16", 1.0,  480, 320, 512, 40, 13),
]
with tempfile.TemporaryDirectory() as tmp:
    exes = {}
    for tag, hdr in (("fast", os.path.join(ROOT, "doorbell_board_starter", "features.h")),
                     ("slow", os.path.join(HERE, "features_slow.h"))):
        exes[tag] = os.path.join(tmp, tag)
        subprocess.check_call(["clang++", "-O2", "-std=c++17", f'-DFEATURES_H="{hdr}"',
                               os.path.join(HERE, "host_features.cpp"), "-o", exes[tag]])
    worst_all = 0
    for name, fs, fmt, S, win, hop, nfft, mels, mfcc in CASES:
        x = np.concatenate([get_clip(27, i, fs, antialias=True) for i in range(0, 144, 8)])
        xq = dsp.unpack(dsp.pack(x, fmt, S), fmt, S).astype(np.float32)
        ref = dsp.features(xq, fs, win, hop, nfft, mels, mfcc)
        args = [str(v) for v in (fs, win, hop, nfft, mels, mfcc)]
        line = f"{name:18s} frames={len(ref):5d}"
        for tag in ("fast", "slow"):
            xin = xq if tag == "fast" else xq[: fs * 2]       # the slow one is slow: 2 s only
            t = time.perf_counter()
            raw = subprocess.run([exes[tag], *args], input=xin.tobytes(), capture_output=True, check=True).stdout
            dt = time.perf_counter() - t
            got = np.frombuffer(raw, "<f4").reshape(-1, mfcc or mels)
            d = np.abs(got - ref[: len(got)])
            line += f" | {tag}: max diff {d.max():.5f}, {dt / len(got) * 1000:.3f} ms/frame on laptop"
            if tag == "fast":
                worst_all = max(worst_all, d.max())
        print(line)
    print(f"\nworst difference of the fast version: {worst_all:.5f}  (limit 0.05)  ->",
          "PASS" if worst_all <= 0.05 else "FAIL")
