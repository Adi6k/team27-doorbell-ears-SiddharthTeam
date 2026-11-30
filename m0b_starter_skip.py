"""Mission 4 'before' evidence on the UNMODIFIED starter: what a lost packet does to first_sample.
win = hop = 32, nfft = 32 so the starter's slow DFT stays fast (and hop <= win, see the crash note)."""
import json
import numpy as np
import dsp
from common import RESULTS, all_audio, connect, save_json

x16 = all_audio(16000)
b = connect("com")
out = json.load(open(f"{RESULTS}/m0_starter_baseline.json"))
out["skip_crash_note"] = ("win=32 hop=320 crashed the starter: memmove(fbuf, fbuf+hop, win-hop) with "
                          "win-hop < 0 becomes a huge size_t. Board rebooted (heap_largest back to 204788).")
H = 32
for name, skip, n_packets in (("skip_starter", (10, 11, 200), 250), ("skip0_starter", (0,), 20)):
    r = b.stream(dsp.pack(x16[:320 * n_packets], "i16"), fs=16000, fmt="i16", win=H, hop=H, nfft=32, mels=8,
                 feat=True, store="none", speed=0.4, skip=skip, extra_wait=30)
    fs_ = r["first_sample"]
    # the starter numbers feature frames 0,1,2.. as they are made, so frame k claims to start at k*H
    shift = fs_ - np.arange(len(fs_)) * H
    # truth: which original sample does the k-th computed frame really start at?
    kept = np.concatenate([np.arange(320 * p, 320 * p + 320) for p in range(n_packets) if p not in skip])
    truth = np.array([kept[f] for f in fs_]) if len(fs_) else np.array([])
    err = truth - fs_
    out[name] = dict(board=r["board"], frames_back=len(fs_), expected=r["expected_features"],
                     lost_features=r["lost_features"],
                     first_sample_error_counts={int(k): int(v) for k, v in zip(*np.unique(err, return_counts=True))})
    print(f"{name} skip={skip}: board seq_gaps={r['board']['seq_gaps']} frames_ok={r['board']['frames_ok']} "
          f"samples={r['board']['samples']}; features back {len(fs_)} of {r['expected_features']}")
    print("   true start - claimed first_sample (samples) -> number of frames:", out[name]["first_sample_error_counts"])
save_json("m0_starter_baseline.json", out)
b.close()
