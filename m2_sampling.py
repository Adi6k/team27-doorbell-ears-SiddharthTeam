"""
Mission 2 (laptop side): sampling rate, aliasing, the anti-alias filter, quantisation and SQNR.
"""
import numpy as np

import dsp
from common import FIGS, TEAM, get_clip, plt, save_json
from team_audio import _team

out = {}
room = _team(TEAM)                     # read-only peek at the room settings, to CHECK our calculation
out["room_truth"] = room
SIL, WORD = 5 * 24 + 0, 0 * 24 + 0     # first "_silence" clip, first "on" clip


def spectrum_db(x, fs):
    X = np.fft.rfft(x * np.hanning(len(x)))
    return np.fft.rfftfreq(len(x), 1 / fs), 20 * np.log10(np.abs(X) / (np.sum(np.hanning(len(x))) / 2) + 1e-12)


def peaks(f, db, lo=200, n=3, min_gap=100):
    """Strongest few peaks above `lo` Hz (ignores the mains hum)."""
    idx = np.argsort(db)[::-1]
    found = []
    for i in idx:
        if f[i] < lo or any(abs(f[i] - g) < min_gap for g, _ in found):
            continue
        found.append((float(f[i]), float(db[i])))
        if len(found) == n:
            break
    return found


# ---------------------------------------------------------------- aliasing
x48 = get_clip(TEAM, SIL, 48000)
x8_raw = get_clip(TEAM, SIL, 8000, antialias=False)
x8_aa = get_clip(TEAM, SIL, 8000, antialias=True)
f48, d48 = spectrum_db(x48, 48000)
f8r, d8r = spectrum_db(x8_raw, 8000)
f8a, d8a = spectrum_db(x8_aa, 8000)
whine = peaks(f48, d48, n=1)[0][0]
alias = abs(whine - round(whine / 8000) * 8000)                 # distance to the nearest multiple of fs
out["aliasing"] = dict(whine_measured_hz=whine, predicted_alias_hz_at_8k=alias,
                       peaks_8k_no_filter=peaks(f8r, d8r), peaks_8k_filter=peaks(f8a, d8a),
                       peaks_48k=peaks(f48, d48))
a_raw = float(d8r[np.argmin(abs(f8r - alias))])
a_aa = float(d8a[np.argmin(abs(f8a - alias))])
out["aliasing"]["level_at_alias_db"] = dict(no_filter=a_raw, with_filter=a_aa, drop=a_raw - a_aa)
print(f"whine at 48 kHz: {whine:.0f} Hz (true {room['whine']:.1f}); at 8 kHz it must fold to "
      f"|{whine:.0f} - {round(whine / 8000) * 8000}| = {alias:.0f} Hz")
print(f"8 kHz no filter, strongest peaks: {out['aliasing']['peaks_8k_no_filter']}")
print(f"level at {alias:.0f} Hz: no filter {a_raw:.1f} dB, filter {a_aa:.1f} dB (drop {a_raw - a_aa:.1f} dB)")

# filtering AFTER sampling cannot help: once folded, the alias is in-band like real sound
from team_audio import _lowpass_decimate  # noqa: E402
late = _lowpass_decimate(x8_raw.astype(float), 1)       # same filter, applied after 8 kHz sampling (q=1)
fl, dl = spectrum_db(late, 8000)
out["aliasing"]["filter_after_sampling_level_db"] = float(dl[np.argmin(abs(fl - alias))])

fig, ax = plt.subplots(3, 1, figsize=(8, 7.5), sharey=True)
ax[0].plot(f48 / 1000, d48, lw=0.6); ax[0].set_title(f"silence clip at 48 kHz: hum, room noise, whine at {whine:.0f} Hz")
ax[1].plot(f8r / 1000, d8r, lw=0.6, color="C3")
ax[1].set_title(f"8 kHz, no filter: the whine folds down to {alias:.0f} Hz (an alias)")
ax[2].plot(f8a / 1000, d8a, lw=0.6, color="C2"); ax[2].set_title("8 kHz with antialias=True: the filter removed the whine before sampling")
for a in ax:
    a.set_xlabel("frequency (kHz)"); a.set_ylabel("dB"); a.grid(alpha=0.3); a.set_ylim(-110, 0)
for a in ax[1:]:
    a.axvline(alias / 1000, color="k", ls=":", lw=1)
fig.tight_layout(); fig.savefig(f"{FIGS}/m2_aliasing.png", dpi=160)

# ---------------------------------------------------------------- SQNR
rows = []
for clip, cname in ((WORD, "word 'on'"), (SIL, "silence")):
    x = get_clip(TEAM, clip, 16000, antialias=True).astype(np.float64)
    peak = float(np.max(np.abs(x)))
    for fmt, S in (("i16", 1.0), ("i8", 1.0), ("i8", 0.5), ("i8", 0.25), ("i8", 0.125), ("i8", 0.0625)):
        xh = dsp.unpack(dsp.pack(x, fmt, S), fmt, S)
        clipped = float(np.mean(np.abs(x) > S))
        rows.append(dict(clip=cname, fmt=fmt, S=S, sqnr_db=dsp.sqnr_db(x, xh), clipped_fraction=clipped, peak=peak))
        print(f"{cname:10s} {fmt} S={S:<6}: SQNR {rows[-1]['sqnr_db']:6.1f} dB   clipped {clipped:.2%}   (peak |x| {peak:.3f})")
out["sqnr"] = rows

# whole-dataset view: peak level over all 144 clips decides the safest small S
peaks_all = np.array([np.max(np.abs(get_clip(TEAM, i, 16000, antialias=True))) for i in range(144)])
out["peak_over_all_clips"] = float(peaks_all.max())
out["peak_percentiles"] = {p: float(np.percentile(peaks_all, p)) for p in (50, 90, 99, 100)}
print(f"largest |x| over all 144 clips: {peaks_all.max():.3f}")

fig, ax = plt.subplots(figsize=(7, 4))
for cname, mk in (("word 'on'", "o-"), ("silence", "s-")):
    r8 = [r for r in rows if r["clip"] == cname and r["fmt"] == "i8"]
    ax.plot([r["S"] for r in r8], [r["sqnr_db"] for r in r8], mk, label=f"int8, {cname}")
    r16 = next(r for r in rows if r["clip"] == cname and r["fmt"] == "i16")
    ax.axhline(r16["sqnr_db"], ls=":", color=ax.lines[-1].get_color(), label=f"int16 S=1, {cname}")
ax.set(xscale="log", xlabel="scale S (smaller S = finer steps, but loud samples clip)", ylabel="SQNR (dB)",
       title="Mission 2: quantisation noise")
ax.invert_xaxis(); ax.grid(alpha=0.3, which="both"); ax.legend(fontsize=8)
fig.tight_layout(); fig.savefig(f"{FIGS}/m2_sqnr.png", dpi=160)

# storage needed for all 144 clips
out["bytes_144"] = {f"{fs // 1000}k {fmt}": 144 * fs * b for fs in (16000, 8000) for fmt, b in (("f32", 4), ("i16", 2), ("i8", 1))}
save_json("m2_sampling.json", out)
print("saved results/m2_sampling.json, figs/m2_aliasing.png, figs/m2_sqnr.png")
