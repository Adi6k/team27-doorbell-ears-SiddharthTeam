"""
Baseline measurements on the UNMODIFIED starter firmware (default Tools settings: PSRAM disabled,
4 MB flash, default partitions). These are the "before" numbers for Missions 2, 3 and 4.
"""
import zlib

import numpy as np

import dsp
from common import all_audio, connect, save_json

out = {}
x16 = all_audio(16000)
b = connect("com")
out["info"] = b.info()
print("INFO:", out["info"])

# ---------------- Mission 2: PSRAM refuses with default settings
rep = b.cmd("STREAM fs=16000 fmt=i16 scale=1.0 win=480 hop=320 nfft=512 mels=40 mfcc=0 feat=0 store=psram max=100000")
out["psram_reply"] = rep
print("store=psram ->", rep)

# ---------------- Mission 2: longest recording in internal SRAM
rep = b.cmd("STREAM fs=16000 fmt=i16 scale=1.0 win=480 hop=320 nfft=512 mels=40 mfcc=0 feat=0 store=sram max=8000000")
out["sram_too_big_reply"] = rep
largest = int(rep.split("largest=")[1])
print("ask 8 MB of SRAM ->", rep)
# NOTE: every refused STREAM leaks the starter's fbuf/fout (a bug), so the largest block shrinks
# a little after each refusal. Retry with whatever the board says is left.
attempts = []
while True:
    n = (largest // 2) // 320 * 320                 # whole packets of 16 kHz int16
    payload = dsp.pack(x16[:n], "i16")
    try:
        r = b.stream(payload, fs=16000, fmt="i16", feat=False, store="sram", max_bytes=len(payload), speed=0)
        break
    except RuntimeError as e:
        attempts.append(str(e)); print("  retry:", e)
        largest = int(str(e).split("largest=")[1])
out["sram_attempts"] = attempts
c = b.crc("sram")
out["sram"] = dict(largest_block=largest, bytes=len(payload), seconds_16k_i16=n / 16000,
                   board=r["board"], crc_board=c, crc_laptop=zlib.crc32(payload))
print(f"SRAM holds {len(payload):,} B = {n / 16000:.2f} s of 16 kHz int16;",
      "CRC", "matches" if c["crc"] == zlib.crc32(payload) else "DIFFERS", c)
# one byte more than the largest block must fail
rep = b.cmd(f"STREAM fs=16000 fmt=i16 scale=1.0 win=480 hop=320 nfft=512 mels=40 mfcc=0 feat=0 store=sram max={largest + 4096}")
out["sram_plus_4k_reply"] = rep
print("largest+4 KB ->", rep)
b.free()

# ---------------- Mission 3: speed of the STARTER feature code (textbook DFT)
for port in ("com", "usb"):
    bb = b if port == "com" else connect("usb")
    payload = dsp.pack(x16[:16000 * 10], "i16")
    r = bb.stream(payload, fs=16000, fmt="i16", feat=True, store="none", speed=1.0, extra_wait=420)
    s = r["board"] or {}
    us = r["compute_us"]
    out[f"slow_{port}"] = dict(board=s, frames_back=len(us), expected=r["expected_features"],
                               compute_us_median=float(np.median(us)) if len(us) else None,
                               lag_s_last=float(r["lag_s"][-1]) if len(r["lag_s"]) else None,
                               lag_s_max=float(r["lag_s"].max()) if len(r["lag_s"]) else None)
    print(f"slow features on {port.upper()}: {len(us)} of {r['expected_features']} frames back, "
          f"median {out[f'slow_{port}']['compute_us_median']} us/frame, last lag "
          f"{out[f'slow_{port}']['lag_s_last']} s; board says {s}")
    if port == "usb":
        bb.close()
    save_json("m0_starter_baseline.json", out)

# ---------------- Mission 4: what a lost packet does in the STARTER (tiny window so compute is quick)
payload = dsp.pack(x16[:320 * 250], "i16")
r = b.stream(payload, fs=16000, fmt="i16", win=32, hop=320, nfft=32, mels=8, feat=True,
             store="none", speed=1.0, skip=(10, 11, 200))
fs_ = r["first_sample"]
true_grid = np.arange(len(fs_)) * 320
out["skip_starter"] = dict(board=r["board"], frames_back=len(fs_), expected=r["expected_features"],
                           first_sample=fs_, shift=fs_ - true_grid)
shift = fs_ - true_grid
print(f"starter with skip=(10,11,200): board summary {r['board']}")
print("first_sample error vs the true time, per frame (0 = correct):",
      {int(k): int(v) for k, v in zip(*np.unique(shift, return_counts=True))})
# a missing FIRST packet: can the starter even see it?
r0 = b.stream(dsp.pack(x16[:320 * 20], "i16"), fs=16000, fmt="i16", win=32, hop=320, nfft=32, mels=8,
              feat=True, speed=1.0, skip=(0,))
out["skip0_starter"] = dict(board=r0["board"], first_sample=r0["first_sample"])
print("starter with skip=(0,): seq_gaps =", r0["board"]["seq_gaps"], " first_sample[:3] =", r0["first_sample"][:3])
save_json("m0_starter_baseline.json", out)
b.close()
