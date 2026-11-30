"""
Mission 1: the pipe.  How many bytes per second really reach the board?
The board only receives (feat=False, store="none").

Speed is measured with the BOARD's clock: first byte received -> last good packet.
(pyserial's write() can return while bytes are still queued inside the laptop.)
"""
import time

import numpy as np

import dsp
from common import FIGS, all_audio, connect, plt, save_json

BYTES = {"f32": 4, "i16": 2, "i8": 1}
LINKS = [("com", 115200), ("com", 921600), ("com", 2000000), ("usb", 0)]
AUDIO = {16000: all_audio(16000, ids=range(0, 144)), 8000: all_audio(8000, ids=range(0, 144))}


def name(link):
    return "USB" if link[0] == "usb" else f"COM {link[1]}"


def open_link(link):
    b = connect(link[0])
    if link[0] == "com" and link[1] != 921600:
        b.set_baud(link[1])
    return b


def close_link(b, link):
    if link[0] == "com" and link[1] != 921600:
        b.set_baud(921600)
    b.close()


def run(b, n_samples, fmt, fs=16000, speed=0.0, spp=320):
    payload = dsp.pack(AUDIO[fs][:n_samples], fmt)
    r = b.stream(payload, fs=fs, fmt=fmt, feat=False, store="none", speed=speed,
                 samples_per_packet=spp, extra_wait=20)
    s = r["board"]
    if s is None:
        time.sleep(4)
        b.ser.reset_input_buffer()
        return dict(ok=False, error="no summary from board", sent_bytes=len(payload))
    got = s["samples"] * BYTES[fmt]
    secs = s["ms"] / 1000
    wire = got + 13 * max(s["frames_ok"] - 1, 0)
    return dict(ok=True, why=s["why"], sent_bytes=len(payload), got_bytes=got, board_s=secs,
                audio_s=n_samples / fs, send_s=r["send_seconds"],
                payload_Bps=got / secs if secs else 0, wire_Bps=wire / secs if secs else 0,
                laptop_Bps=len(payload) / r["send_seconds"], packets_sent=r["packets_sent"],
                data_frames_ok=s["frames_ok"] - (1 if s["why"] == "end" else 0),
                bad_crc=s["bad_crc"], seq_gaps=s["seq_gaps"], uart_errors=s["uart_errors"],
                lost_bytes=len(payload) - got)


def main():
    out = {"max_speed": [], "realtime": [], "packet_size": []}

    # how many payload bytes to push per link, so each run lasts a few seconds
    budget = {"COM 115200": 48_000, "COM 921600": 360_000, "COM 2000000": 720_000, "USB": 2_000_000}

    print("== maximum speed (speed=0): 1 warm-up run + 3 measured runs ==")
    for link in LINKS:
        b = open_link(link)
        for fmt in ("f32", "i16", "i8"):
            n = min(budget[name(link)] // BYTES[fmt], len(AUDIO[16000]))
            runs = [run(b, n, fmt) for _ in range(4)]
            good = [x for x in runs[1:] if x["ok"]]
            med = float(np.median([x["payload_Bps"] for x in good])) if good else 0.0
            lost = sum(x.get("lost_bytes", x["sent_bytes"]) for x in runs[1:])
            out["max_speed"].append(dict(link=name(link), fmt=fmt, median_payload_Bps=med,
                                         lost_bytes_3runs=lost, warmup=runs[0], runs=runs[1:]))
            print(f"{name(link):12s} {fmt}: {med:10,.0f} B/s  lost bytes in 3 runs: {lost:,}"
                  f"  (warm-up {runs[0].get('payload_Bps', 0):,.0f}; laptop thought "
                  f"{np.median([x['laptop_Bps'] for x in good]) if good else 0:,.0f})")
            save_json("m1.json", out)
        close_link(b, link)

    print("\n== real time (speed=1, 5 s of audio) ==")
    for link in LINKS:
        b = open_link(link)
        for fs, fmt in ((16000, "f32"), (16000, "i16"), (16000, "i8"), (8000, "i16"), (8000, "i8")):
            x = run(b, fs * 5, fmt, fs=fs, speed=1.0)
            carried = bool(x["ok"] and x["lost_bytes"] == 0 and x["board_s"] <= 5.15)
            out["realtime"].append(dict(link=name(link), fs=fs, fmt=fmt, carried=carried, **x))
            print(f"{name(link):12s} {fs:5d} {fmt}: {'YES' if carried else 'NO ':3s}"
                  f"  board took {x.get('board_s', float('nan')):.2f} s, lost {x.get('lost_bytes', -1):,} B")
            save_json("m1.json", out)
        close_link(b, link)

    print("\n== packet size (i16, speed=0) ==")
    for link in LINKS[1:]:
        b = open_link(link)
        for spp in (8, 64, 320, 1024):
            n = budget[name(link)] // 2
            if spp == 8:
                n //= 4
            runs = [run(b, n, "i16", spp=spp) for _ in range(3)]
            good = [x for x in runs if x["ok"]]
            med = float(np.median([x["payload_Bps"] for x in good])) if good else 0.0
            lost = sum(x.get("lost_bytes", x["sent_bytes"]) for x in runs)
            share = 2 * spp / (2 * spp + 13)
            out["packet_size"].append(dict(link=name(link), spp=spp, median_payload_Bps=med,
                                           audio_share=share, lost_bytes=lost, runs=runs))
            print(f"{name(link):12s} spp={spp:4d}: {med:10,.0f} B/s  audio share {share:.1%}  lost {lost:,} B")
            save_json("m1.json", out)
        close_link(b, link)

    # ---- plot: measured speed against baud
    fig, ax = plt.subplots(figsize=(7, 4.2))
    bauds = [115200, 921600, 2000000]
    for fmt, mark in (("f32", "o"), ("i16", "s"), ("i8", "^")):
        y = [next(m["median_payload_Bps"] for m in out["max_speed"]
                  if m["link"] == f"COM {b_}" and m["fmt"] == fmt) for b_ in bauds]
        ax.plot(bauds, y, mark + "-", label=f"COM {fmt}")
        u = next(m["median_payload_Bps"] for m in out["max_speed"] if m["link"] == "USB" and m["fmt"] == fmt)
        ax.axhline(u, ls=":", lw=1.2, color=ax.lines[-1].get_color(), label=f"USB {fmt}")
    ax.plot(bauds, [b_ / 10 for b_ in bauds], "k--", lw=1, label="UART limit (baud/10)")
    ax.set(xscale="log", yscale="log", xlabel="baud setting", ylabel="payload bytes/s reaching the board",
           title="Mission 1: measured speed against baud")
    ax.legend(fontsize=7, ncol=2)
    ax.grid(alpha=0.3, which="both")
    fig.tight_layout()
    fig.savefig(f"{FIGS}/m1_speed_vs_baud.png", dpi=160)
    print("\nsaved results/m1.json and figs/m1_speed_vs_baud.png")


if __name__ == "__main__":
    main()
