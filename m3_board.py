"""
Mission 3 (board side): is the new features.h correct ON THE BOARD, how fast is it, and which is the
bottleneck, the pipe or the compute?
"""
import numpy as np

import dsp
from common import FIGS, all_audio, connect, plt, save_json

out = {"match": [], "configs": [], "sweep": []}
x16 = all_audio(16000)


def frame_bytes(dim):
    return 9 + 8 + 4 * dim + 4          # header + (first_sample, compute_us) + floats + crc


def compare(r, xq, fs, win, hop, nfft, mels, mfcc):
    ref = dsp.features(xq, fs, win, hop, nfft, mels, mfcc)
    k = r["frame_numbers"]
    d = np.abs(r["features"] - ref[k])
    return float(d.max()), float(d.mean())


# ---- 1. 10 s at real time, features on, both ports; board vs NumPy on the same quantised samples
for port in ("usb", "com"):
    b = connect(port)
    payload = dsp.pack(x16[:160000], "i16")
    xq = dsp.unpack(payload, "i16")
    r = b.stream(payload, fs=16000, fmt="i16", feat=True, speed=1.0)
    mx, mn = compare(r, xq, 16000, 480, 320, 512, 40, 0)
    s = r["board"]
    row = dict(port=port, frames=len(r["frame_numbers"]), expected=r["expected_features"], max_db=mx, mean_db=mn,
               compute_us_median=float(np.median(r["compute_us"])), compute_us_max=int(s["max_us"]),
               lag_ms_median=float(np.median(r["lag_s"]) * 1000), lag_ms_max=float(r["lag_s"].max() * 1000),
               board=s)
    out["match"].append(row)
    print(f"{port.upper()}: {row['frames']}/{row['expected']} frames, board vs NumPy max {mx:.5f} dB "
          f"(mean {mn:.6f}); compute median {row['compute_us_median']:.0f} us, max {row['compute_us_max']} us; "
          f"lag median {row['lag_ms_median']:.1f} ms, max {row['lag_ms_max']:.1f} ms")
    b.close()
save_json("m3_board.json", out)

# ---- 2. other feature settings: compute time and bytes sent back
b = connect("usb")
for name, win, hop, mels, mfcc in (("30/20 ms, 40 log-mel", 480, 320, 40, 0),
                                   ("25/10 ms, 40 log-mel", 400, 160, 40, 0),
                                   ("30/20 ms, 13 MFCC", 480, 320, 40, 13),
                                   ("25/10 ms, 13 MFCC", 400, 160, 40, 13)):
    payload = dsp.pack(x16[:160000], "i16")
    xq = dsp.unpack(payload, "i16")
    r = b.stream(payload, fs=16000, fmt="i16", win=win, hop=hop, mels=mels, mfcc=mfcc, feat=True, speed=2.0)
    mx, _ = compare(r, xq, 16000, win, hop, 512, mels, mfcc)
    dim = mfcc or mels
    row = dict(name=name, win=win, hop=hop, dim=dim, compute_us_median=float(np.median(r["compute_us"])),
               budget_us=hop / 16000 * 1e6, frames_per_s=16000 / hop, bytes_back_per_s=16000 / hop * frame_bytes(dim),
               max_db_vs_numpy=mx, lost=r["lost_features"])
    row["cpu_share"] = row["compute_us_median"] / row["budget_us"]
    out["configs"].append(row)
    print(f"{name:22s}: {row['compute_us_median']:6.0f} us/frame of {row['budget_us']:.0f} us budget "
          f"({row['cpu_share']:.1%}); {row['bytes_back_per_s']:,.0f} B/s back; max diff {mx:.5f}; lost {r['lost_features']}")
b.close()
save_json("m3_board.json", out)

# ---- 3. fastest zero-loss speed, features off and on, per port
def zero_loss(r, n_samples):
    s = r["board"]
    return bool(s and s["samples"] == n_samples and s["seq_gaps"] == 0 and s["bad_crc"] == 0
                and s["uart_errors"] == 0 and r["lost_features"] == 0 and r["bad_crc_back"] == 0)


for port, baud in (("usb", 0), ("com", 921600), ("com", 2000000)):
    b = connect(port)
    if baud and baud != 921600:
        b.set_baud(baud)
    label = "USB" if port == "usb" else f"COM {baud}"
    for feat in (False, True):
        fails = 0
        for speed in (1, 2, 3, 4, 5, 6, 8, 10, 12, 16):
            n = 16000 * min(20, 4 * speed)                 # long enough to fill any buffer
            payload = dsp.pack(x16[:n], "i16")
            r = b.stream(payload, fs=16000, fmt="i16", feat=feat, speed=speed, extra_wait=10)
            ok = zero_loss(r, n)
            s = r["board"] or {}
            out["sweep"].append(dict(link=label, feat=feat, speed=speed, zero_loss=ok, board=s,
                                     lost_features=r["lost_features"], send_s=r["send_seconds"],
                                     audio_s=n / 16000))
            print(f"{label:12s} feat={int(feat)} speed={speed:3d}: {'zero loss' if ok else 'LOSS'}  "
                  f"(samples {s.get('samples', 0):,}/{n:,}, gaps {s.get('seq_gaps')}, bad_crc {s.get('bad_crc')}, "
                  f"uart_err {s.get('uart_errors')}, lost feat {r['lost_features']})")
            if not ok:
                b.ser.reset_input_buffer()
                fails += 1
                if fails == 2:
                    break
        save_json("m3_board.json", out)
    if baud and baud != 921600:
        b.set_baud(921600)
    b.close()

# summary + plot
best = {}
for row in out["sweep"]:
    key = (row["link"], row["feat"])
    if row["zero_loss"]:
        best[key] = max(best.get(key, 0), row["speed"])
out["fastest_zero_loss"] = [dict(link=k[0], feat=k[1], speed=v) for k, v in best.items()]
print("fastest zero-loss speed:", out["fastest_zero_loss"])
save_json("m3_board.json", out)

fig, ax = plt.subplots(figsize=(7, 3.8))
names = ["USB", "COM 921600", "COM 2000000"]
xx = np.arange(len(names))
for j, feat in enumerate((False, True)):
    ax.bar(xx + (j - 0.5) * 0.38, [best.get((n, feat), 0) for n in names], 0.38,
           label=f"features {'on' if feat else 'off'}")
ax.set_xticks(xx, names); ax.set_ylabel("fastest zero-loss speed (x real time)")
ax.set_title("Mission 3/4: fastest speed with nothing lost (16 kHz int16)")
ax.legend(); ax.grid(axis="y", alpha=0.3)
fig.tight_layout(); fig.savefig(f"{FIGS}/m3_fastest_speed.png", dpi=160)
