"""Redraw the Mission 1 plot with what we learnt later: USB's honest number is its fastest ZERO-LOSS rate
(from the Mission 3 sweep), not the rate it accepted before silently dropping bytes."""
import json
import numpy as np
from common import FIGS, RESULTS, plt

m1 = json.load(open(f"{RESULTS}/m1.json")); m3 = json.load(open(f"{RESULTS}/m3_board.json"))
fig, ax = plt.subplots(figsize=(7.5, 4.3))
bauds = [115200, 921600, 2000000]
for fmt, mark in (("f32", "o"), ("i16", "s"), ("i8", "^")):
    y = [next(m["median_payload_Bps"] for m in m1["max_speed"] if m["link"] == f"COM {b}" and m["fmt"] == fmt) for b in bauds]
    ax.plot(bauds, y, mark + "-", label=f"COM {fmt} (speed=0)")
hb = [r for r in m3["high_baud"] if not r["feat"]]
ax.plot([r["baud"] for r in hb], [r["payload_Bps"] for r in hb], "kD", label="COM i16, 3 and 4 Mbaud")
bb = np.array([115200, 4000000])
ax.plot(bb, bb / 10, "k--", lw=1, label="UART limit (baud/10)")
ok = max(r["speed"] for r in m3["sweep"] if r["link"] == "USB" and not r["feat"] and r["zero_loss"])
bad = min(r["speed"] for r in m3["sweep"] if r["link"] == "USB" and not r["feat"] and not r["zero_loss"])
ax.axhspan(ok * 32000, bad * 32000, color="C3", alpha=0.15)
ax.axhline(ok * 32000, color="C3", lw=1.5, label=f"USB: zero loss at {ok * 32000 / 1000:.0f} kB/s, loss at {bad * 32000 / 1000:.0f} kB/s")
ax.set(xscale="log", yscale="log", xlabel="baud setting (USB ignores it)", ylabel="payload bytes/s reaching the board",
       title="Mission 1: measured speed against baud")
ax.legend(fontsize=7); ax.grid(alpha=0.3, which="both")
fig.tight_layout(); fig.savefig(f"{FIGS}/m1_speed_vs_baud.png", dpi=160)
print("USB zero-loss", ok * 32000, "loss at", bad * 32000)
