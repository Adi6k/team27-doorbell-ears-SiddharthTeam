"""
Mission 4: nothing lost. Full 144-clip run with every count checked, deliberate loss and damage,
labelling by first_sample, and the dataset file.
Shipping settings: 16 kHz, filter on, int16, S = 1, COM port at 2,000,000 baud, win 480 / hop 320, 40 log-mel.
"""
import zlib

import numpy as np

import dsp
from common import CLASSES, HERE, TEAM, all_audio, clip_list, connect, save_json

FS, WIN, HOP, NFFT, MELS, SPP = 16000, 480, 320, 512, 40, 320
CLIP = FS                                    # one clip = 16,000 samples
out = {}
x = all_audio(FS)
payload = dsp.pack(x, "i16")
xq = dsp.unpack(payload, "i16")
ref = dsp.features(xq, FS, WIN, HOP, NFFT, MELS)

# ---------------------------------------------------------------- predictions (computed, written first)
n = len(xq)
pred = dict(samples=n, packets=-(-n // SPP), frames=dsp.n_frames(n, WIN, HOP), bytes=len(payload))
out["prediction"] = pred
print("predicted:", pred)

b = connect("com")
b.set_baud(2000000)

# ---------------------------------------------------------------- 1. the full run at real time
r = b.stream(payload, fs=FS, fmt="i16", win=WIN, hop=HOP, nfft=NFFT, mels=MELS, feat=True,
             store="psram", speed=1.0, samples_per_packet=SPP, extra_wait=30)
s = r["board"]
crc = b.crc("psram")
checks = {
    "packets_sent == predicted": (r["packets_sent"], pred["packets"]),
    "board frames_ok == packets + END": (s["frames_ok"], r["packets_sent"] + 1),
    "seq_gaps == 0": (s["seq_gaps"], 0),
    "bad_crc (laptop->board) == 0": (s["bad_crc"], 0),
    "dup == 0": (s["dup"], 0),
    "uart_errors == 0": (s["uart_errors"], 0),
    "board samples == sent": (s["samples"], n),
    "lost_samples == 0": (s["lost_samples"], 0),
    "stored bytes == sent": (s["stored"], len(payload)),
    "store_full == 0": (s["store_full"], 0),
    "PSRAM CRC == laptop CRC": (crc["crc"], zlib.crc32(payload)),
    "features received == expected": (len(r["frame_numbers"]), r["expected_features"]),
    "expected == predicted": (r["expected_features"], pred["frames"]),
    "bad_crc (board->laptop) == 0": (r["bad_crc_back"], 0),
    "first_sample == 320 * frame number": (int(np.sum(r["first_sample"] != HOP * r["frame_numbers"])), 0),
}
out["full_run"] = dict(board=s, checks={k: dict(got=v[0], want=v[1], ok=v[0] == v[1]) for k, v in checks.items()},
                       compute_us_median=float(np.median(r["compute_us"])), compute_us_max=int(r["compute_us"].max()),
                       lag_ms_median=float(np.median(r["lag_s"]) * 1000), lag_ms_p99=float(np.percentile(r["lag_s"], 99) * 1000),
                       lag_ms_max=float(r["lag_s"].max() * 1000), send_seconds=r["send_seconds"],
                       max_db_vs_numpy=float(np.abs(r["features"] - ref[r["frame_numbers"]]).max()))
print("\n== full 144-clip run, speed 1, COM 2 Mbaud ==")
for k, v in checks.items():
    print(f"  {'OK ' if v[0] == v[1] else 'BAD'} {k:38s} got {v[0]}  want {v[1]}")
print(f"  lag median {out['full_run']['lag_ms_median']:.1f} ms, 99th pct {out['full_run']['lag_ms_p99']:.1f} ms, "
      f"max {out['full_run']['lag_ms_max']:.1f} ms; board vs NumPy max {out['full_run']['max_db_vs_numpy']:.5f} dB")
main = r
save_json("m4.json", out)

# ---------------------------------------------------------------- 2. deliberate loss and damage
def loss_test(name, skip=(), corrupt=(), n_packets=300):
    m = n_packets * SPP
    pl = payload[: 2 * m]
    rr = b.stream(pl, fs=FS, fmt="i16", win=WIN, hop=HOP, nfft=NFFT, mels=MELS, feat=True, store="psram",
                  speed=2.0, samples_per_packet=SPP, skip=skip, corrupt=corrupt, extra_wait=10)
    ss = rr["board"]
    gone = sorted(set(skip) | set(corrupt))
    # which frames SHOULD be missing: any frame touching a missing packet
    hole = np.zeros(m, bool)
    for p in gone:
        hole[p * SPP:(p + 1) * SPP] = True
    k_all = np.arange(dsp.n_frames(m, WIN, HOP))
    touches = np.array([hole[k * HOP:k * HOP + WIN].any() for k in k_all])
    should_miss = set(k_all[touches].tolist())
    got = set(rr["frame_numbers"].tolist())
    missing = set(k_all.tolist()) - got
    # are the frames we got placed correctly? compare with NumPy run on the ORIGINAL stream at that position
    fpos_ok = bool(np.all(rr["first_sample"] == HOP * rr["frame_numbers"]))
    diff = float(np.abs(rr["features"] - ref[rr["frame_numbers"]]).max())
    # stored recording: holes become zeros, everything else in place
    # (A first version dumped the whole recording back; at 2 Mbaud one dump arrived 165 bytes short,
    #  so we compare the board's own CRC of its copy with the CRC of what it SHOULD hold instead.)
    q = np.frombuffer(pl, "<i2").copy()
    q[hole] = 0
    c = b.crc("psram")
    rec_ok = bool(c["n"] == 2 * m and c["crc"] == zlib.crc32(q.tobytes()))
    res = dict(skip=list(skip), corrupt=list(corrupt), board=ss, packets_sent=rr["packets_sent"],
               seq_gaps=ss["seq_gaps"], bad_crc=ss["bad_crc"], lost_samples=ss["lost_samples"],
               frames_missing=sorted(missing), frames_should_miss=sorted(should_miss),
               missing_matches_prediction=missing == should_miss, first_sample_on_true_grid=fpos_ok,
               max_db_vs_numpy_at_true_position=diff, recording_holes_zero_rest_exact=rec_ok,
               expected=rr["expected_features"], received=len(got))
    out[name] = res
    print(f"\n== {name}: skip={skip} corrupt={corrupt} ==")
    print(f"  board: seq_gaps={ss['seq_gaps']} bad_crc={ss['bad_crc']} lost_samples={ss['lost_samples']} "
          f"samples={ss['samples']} (sent {m - SPP * len(skip)} of {m})")
    print(f"  features: {len(got)} received of {rr['expected_features']}; missing frames {sorted(missing)}")
    print(f"  missing frames == frames that touch a lost packet: {missing == should_miss}")
    print(f"  every first_sample on the true grid: {fpos_ok}; features vs NumPy at true position: max {diff:.5f} dB")
    print(f"  stored recording: lost packets are zeros, all else byte-exact: {rec_ok}")


loss_test("skip_10_11_200", skip=(10, 11, 200))
loss_test("skip_first", skip=(0,), n_packets=40)
loss_test("corrupt_50", corrupt=(50,), n_packets=100)
save_json("m4.json", out)

# ---------------------------------------------------------------- 3. labels from first_sample
clips = dict(clip_list(TEAM))
fs_ = main["first_sample"]
c0 = fs_ // CLIP                       # clip holding the first sample
c1 = (fs_ + WIN - 1) // CLIP           # clip holding the last sample
straddle = c0 != c1
# dtype U10: without it NumPy sizes the strings to the longest class name (8) and
# "_straddle" is silently cut to "_straddl" (this happened in our first run)
label = np.array([clips[int(c)] for c in c0], dtype="U10")
label[straddle] = "_straddle"
counts = {c: int(np.sum(label == c)) for c in CLASSES + ["_straddle"]}
out["labels"] = dict(counts=counts, straddle_frames=int(straddle.sum()), kept=int((~straddle).sum()))
print("\nframes per class:", counts)

np.savez_compressed(
    f"{HERE}/team27_board_dataset.npz",
    features=main["features"].astype(np.float32), label=label, label_idx=np.array(
        [CLASSES.index(lab) if lab in CLASSES else -1 for lab in label], np.int8),
    clip_id=c0.astype(np.int16), first_sample=fs_.astype(np.int64), frame_number=main["frame_numbers"],
    straddle=straddle, compute_us=main["compute_us"].astype(np.int32), classes=np.array(CLASSES),
    settings=np.array("fs=16000 antialias=True fmt=i16 S=1 win=480 hop=320 nfft=512 mels=40 mfcc=0 "
                      "port=COM baud=2000000 speed=1 spp=320 team=27"))
print("saved team27_board_dataset.npz")

b.set_baud(921600)
b.close()
save_json("m4.json", out)
