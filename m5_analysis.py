"""
Mission 5 (laptop side): how different are the board's features from the laptop's, why, and does it matter?
Also draws the Mission 3 plot of one clip of each class.
"""
import numpy as np

import dsp
from common import CLASSES, FIGS, HERE, all_audio, plt, save_json

d16 = np.load(f"{HERE}/team27_board_dataset.npz")
other = np.load(f"{HERE}/results/m5_board_features.npz")

#            name,               fs,   aa,    fmt,   S,    win, hop, nfft, board features, board frame numbers
SETTINGS = [("16k_i16_S1", 16000, True, "i16", 1.0, 480, 320, 512, d16["features"], d16["frame_number"])]
for name, fs, aa, fmt, S, win, hop, nfft in (("16k_i8_S1", 16000, True, "i8", 1.0, 480, 320, 512),
                                             ("16k_i8_S0.75", 16000, True, "i8", 0.75, 480, 320, 512),
                                             ("16k_i8_S0.5", 16000, True, "i8", 0.5, 480, 320, 512),
                                             ("8k_i16_nofilter", 8000, False, "i16", 1.0, 240, 160, 256)):
    SETTINGS.append((name, fs, aa, fmt, S, win, hop, nfft, other[name + "__features"], other[name + "__frame_number"]))

audio = {}


def get_audio(fs, aa):
    if (fs, aa) not in audio:
        audio[(fs, aa)] = all_audio(fs, antialias=aa).astype(np.float64)
    return audio[(fs, aa)]


def clip_of_frames(k, fs, win, hop):
    first = k * hop
    c0, c1 = first // fs, (first + win - 1) // fs
    return c0, c0 != c1


def clip_vectors(F, clip, straddle):
    """Per clip: mean and standard deviation of every band over its whole frames -> (144, 80)."""
    v = np.zeros((144, 2 * F.shape[1]))
    for c in range(144):
        f = F[(clip == c) & ~straddle]
        v[c] = np.r_[f.mean(0), f.std(0)]
    return v


labels = np.repeat(np.arange(6), 24)
is_train = (np.arange(144) % 24) % 3 != 2          # 16 train + 8 test clips per class
out = {"settings": {}, "split": "clip k of each class: train if k % 3 != 2 (16 train, 8 test per class)"}


def nearest_centroid(train_v, train_y, test_v):
    mu, sd = train_v.mean(0), train_v.std(0) + 1e-9            # standardise with the TRAINING set only
    z_tr, z_te = (train_v - mu) / sd, (test_v - mu) / sd
    cent = np.array([z_tr[train_y == c].mean(0) for c in range(6)])
    return np.argmin(((z_te[:, None, :] - cent[None]) ** 2).sum(-1), axis=1)


fig, axes = plt.subplots(len(SETTINGS), 1, figsize=(10, 2.3 * len(SETTINGS)), sharex=True)
for ax, (name, fs, aa, fmt, S, win, hop, nfft, Fb, kb) in zip(axes, SETTINGS):
    # laptop reference: the ORIGINAL float clips, 16 kHz with the filter (8 kHz setting: 8 kHz WITH the filter)
    lap = dsp.features(get_audio(fs, True), fs, win, hop, nfft, 40)
    xq = dsp.unpack(dsp.pack(get_audio(fs, aa), fmt, S), fmt, S)
    same = dsp.features(xq, fs, win, hop, nfft, 40)
    lap_k, same_k = lap[kb], same[kb]
    clip, straddle = clip_of_frames(kb, fs, win, hop)
    diff = Fb - lap_k                                      # total laptop-vs-board difference
    board_maths = np.abs(Fb - same_k)                      # cause 1: board arithmetic
    choice = np.abs(same_k - lap_k)                        # cause 2: what we sent (format, scale, rate, filter)
    cls = labels[clip]
    per_class_band = np.array([[np.abs(diff[cls == c][:, m]).mean() for m in range(40)] for c in range(6)])
    clipped = float(np.mean(np.abs(get_audio(fs, aa)) > S)) if fmt != "f32" else 0.0

    # classifier: train on LAPTOP features of train clips, test on laptop and on board features of test clips
    v_lap = clip_vectors(lap_k, clip, straddle)
    v_brd = clip_vectors(Fb, clip, straddle)
    pred_lap = nearest_centroid(v_lap[is_train], labels[is_train], v_lap[~is_train])
    pred_brd = nearest_centroid(v_lap[is_train], labels[is_train], v_brd[~is_train])
    acc_lap = float(np.mean(pred_lap == labels[~is_train]))
    acc_brd = float(np.mean(pred_brd == labels[~is_train]))
    conf = np.zeros((6, 6), int)
    for t, p in zip(labels[~is_train], pred_brd):
        conf[t, p] += 1

    res = dict(fs=fs, antialias=aa, fmt=fmt, S=S, frames=len(kb), clipped_fraction=clipped,
               mean_abs_db=float(np.abs(diff).mean()), worst_abs_db=float(np.abs(diff).max()),
               mean_signed_db=float(diff.mean()),
               p99_abs_db=float(np.percentile(np.abs(diff), 99)),
               per_band_mean_abs_db=np.abs(diff).mean(0), per_band_worst_abs_db=np.abs(diff).max(0),
               per_class_mean_abs_db={CLASSES[c]: float(np.abs(diff[cls == c]).mean()) for c in range(6)},
               per_class_worst_abs_db={CLASSES[c]: float(np.abs(diff[cls == c]).max()) for c in range(6)},
               cause_board_maths_max_db=float(board_maths.max()), cause_board_maths_mean_db=float(board_maths.mean()),
               cause_what_we_sent_mean_db=float(choice.mean()), cause_what_we_sent_max_db=float(choice.max()),
               acc_laptop_test=acc_lap, acc_board_test=acc_brd, confusion_board=conf,
               worst_band=int(np.argmax(np.abs(diff).mean(0))))
    out["settings"][name] = res
    print(f"{name:16s} board-laptop |diff|: mean {res['mean_abs_db']:6.3f} dB, worst {res['worst_abs_db']:6.2f} dB "
          f"(signed mean {res['mean_signed_db']:+.3f}); board maths max {res['cause_board_maths_max_db']:.5f} dB; "
          f"clipped {clipped:.3%} | accuracy laptop {acc_lap:.1%} board {acc_brd:.1%}")
    print("        per class mean |diff|:", {k: round(v, 3) for k, v in res["per_class_mean_abs_db"].items()})

    im = ax.imshow(per_class_band, aspect="auto", cmap="magma", vmin=0,
                   vmax=max(0.05, np.percentile(per_class_band, 99)))
    ax.set_yticks(range(6), CLASSES, fontsize=7)
    ax.set_title(f"{name}: mean |board - laptop| per class and mel band (dB)   "
                 f"[accuracy: laptop {acc_lap:.0%}, board {acc_brd:.0%}]", fontsize=9)
    fig.colorbar(im, ax=ax, pad=0.01).ax.tick_params(labelsize=7)
axes[-1].set_xlabel("mel band (0 = lowest frequency)")
fig.tight_layout()
fig.savefig(f"{FIGS}/m5_diff_heatmaps.png", dpi=150)

# accuracy bar chart
fig, ax = plt.subplots(figsize=(8, 3.6))
names = list(out["settings"])
xx = np.arange(len(names))
ax.bar(xx - 0.2, [out["settings"][n]["acc_laptop_test"] for n in names], 0.4, label="tested on laptop features")
ax.bar(xx + 0.2, [out["settings"][n]["acc_board_test"] for n in names], 0.4, label="tested on board features")
ax.axhline(1 / 6, color="k", ls=":", lw=1, label="guessing (1/6)")
ax.set_xticks(xx, names, fontsize=8); ax.set_ylim(0, 1); ax.set_ylabel("test accuracy (48 clips)")
ax.set_title("Nearest centroid trained on laptop features"); ax.legend(fontsize=8); ax.grid(axis="y", alpha=0.3)
fig.tight_layout(); fig.savefig(f"{FIGS}/m5_accuracy.png", dpi=150)

# ---- Mission 3 plot: one clip of each class (laptop NumPy features, 16 kHz)
fig, axes = plt.subplots(1, 6, figsize=(13, 3), sharey=True)
from team_audio import get_clip  # noqa: E402
for ax, c in zip(axes, range(6)):
    F = dsp.features(get_clip(27, c * 24, 16000, antialias=True), 16000, 480, 320, 512, 40)
    ax.imshow(F.T, origin="lower", aspect="auto", cmap="viridis", vmin=-110, vmax=-10)
    ax.set_title(f"{CLASSES[c]} (clip {c * 24})", fontsize=9); ax.set_xlabel("frame (20 ms)")
axes[0].set_ylabel("mel band")
fig.suptitle("Log-mel features (dB), one clip per class. Bright line near the top = the 6.3 kHz whine", fontsize=10)
fig.tight_layout(); fig.savefig(f"{FIGS}/m3_logmel_classes.png", dpi=150)

save_json("m5_analysis.json", out)
print("saved results/m5_analysis.json, figs/m5_diff_heatmaps.png, figs/m5_accuracy.png, figs/m3_logmel_classes.png")
