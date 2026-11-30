"""Mission 3/4 follow-up: the COM port never lost data in the speed sweep because the bridge chip throttles
the laptop. (1) compute the speed each run ACHIEVED; (2) push the baud above 2 Mbaud to find a real loss point."""
import json
import numpy as np
import dsp
from common import FIGS, RESULTS, all_audio, connect, plt, save_json

out = json.load(open(f"{RESULTS}/m3_board.json"))
for row in out["sweep"]:
    row["achieved_speed"] = row["audio_s"] / row["send_s"]
print("requested -> achieved speed (zero-loss runs that really kept up are marked *):")
best = {}
for row in out["sweep"]:
    kept = row["zero_loss"] and row["achieved_speed"] >= 0.95 * row["speed"]
    row["kept_up"] = kept
    if kept:
        k = (row["link"], row["feat"]); best[k] = max(best.get(k, 0), row["speed"])
    print(f"  {row['link']:12s} feat={int(row['feat'])} asked {row['speed']:3d}x -> got {row['achieved_speed']:5.2f}x"
          f" {'*' if kept else ' '} {'zero loss' if row['zero_loss'] else 'LOSS'}")
out["fastest_zero_loss_and_kept_up"] = [dict(link=k[0], feat=k[1], speed=v) for k, v in best.items()]
print("fastest requested speed with zero loss AND kept up:", out["fastest_zero_loss_and_kept_up"])

x16 = all_audio(16000)
out["high_baud"] = []
b = connect("com")
# 5,000,000 was tried in an earlier run: after BAUD 5000000 the board never answered again on COM
# (the CH343 bridge / the board UART cannot meet at that rate). It had to be reset by toggling RTS.
out["baud_5M_note"] = "BAUD 5000000 accepted by the board, then no reply at any baud; recovered with an RTS reset"
for baud in (3000000, 4000000):
    try:
        b.set_baud(baud)
        ok_ping = b.ping()
    except Exception as e:
        print(f"{baud}: cannot switch ({e})"); ok_ping = False
    if not ok_ping:
        out["high_baud"].append(dict(baud=baud, ping=False)); b.close(); b = connect("com"); continue
    for feat in (False, True):
        n = 16000 * 20
        r = b.stream(dsp.pack(x16[:n], "i16"), fs=16000, fmt="i16", feat=feat, speed=0, extra_wait=10)
        s = r["board"] or {}
        row = dict(baud=baud, feat=feat, ping=True, samples=s.get("samples"), sent=n, gaps=s.get("seq_gaps"),
                   bad_crc=s.get("bad_crc"), uart_errors=s.get("uart_errors"), lost_features=r["lost_features"],
                   bad_crc_back=r["bad_crc_back"], achieved_speed=(n / 16000) / r["send_seconds"],
                   payload_Bps=2 * n / r["send_seconds"])
        out["high_baud"].append(row)
        lossless = s.get("samples") == n and not s.get("seq_gaps") and not s.get("bad_crc") and not s.get("uart_errors") \
            and r["lost_features"] == 0 and r["bad_crc_back"] == 0
        row["zero_loss"] = bool(lossless)
        print(f"COM {baud:,} feat={int(feat)} speed=0: {row['payload_Bps']:,.0f} B/s = {row['achieved_speed']:.2f}x real time; "
              f"{'zero loss' if lossless else 'LOSS'} (samples {s.get('samples')}, gaps {s.get('seq_gaps')}, "
              f"bad_crc {s.get('bad_crc')}, uart_err {s.get('uart_errors')}, lost feat {r['lost_features']}, bad back {r['bad_crc_back']})")
        if not lossless:
            b.ser.reset_input_buffer()
try:
    b.set_baud(921600)
except Exception:
    pass
b.close()
save_json("m3_board.json", out)

fig, ax = plt.subplots(figsize=(7.5, 4))
for (link, feat), mk in ((("USB", False), "o-"), (("USB", True), "o--"), (("COM 921600", True), "s-"), (("COM 2000000", True), "^-")):
    rows = [r for r in out["sweep"] if r["link"] == link and r["feat"] == feat]
    ax.plot([r["speed"] for r in rows], [r["achieved_speed"] for r in rows], mk, label=f"{link}, features {'on' if feat else 'off'}")
    bad = [r for r in rows if not r["zero_loss"]]
    ax.plot([r["speed"] for r in bad], [r["achieved_speed"] for r in bad], "rx", ms=10, mew=2)
ax.plot([0, 16], [0, 16], "k:", lw=1, label="achieved = asked")
ax.set(xlabel="speed asked for (x real time)", ylabel="speed achieved (x real time)",
       title="Asked vs achieved speed (red x = data lost)")
ax.grid(alpha=0.3); ax.legend(fontsize=8)
fig.tight_layout(); fig.savefig(f"{FIGS}/m3_fastest_speed.png", dpi=160)
