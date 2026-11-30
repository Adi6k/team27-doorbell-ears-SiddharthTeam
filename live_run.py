"""
live_run.py -- the demo-video run, in ONE continuous run (Team 27, Module 2)

Does the seven things the video must show, in order, with the settings in our memo:
  1. board connected, INFO: PSRAM and file-system size
  2. stream all 144 clips (16 kHz, filter on, int16, S = 1, COM at 2 Mbaud, real time, features on)
  3. the board's summary: frames received, bad CRCs, sequence gaps, features sent, compute time per frame
  4. SAVE to flash
  5. pause: you unplug both cables, wait, plug back in, press Enter
  6. dump("flash") and the CRC check against what we sent
  7. loss counts, and the dataset file opened with frames per class

The "t=" at the start of each step is the time since the script started. Start recording, then start
the script, and t= is (almost) the video timestamp: note it when you unplug, the form asks for it.

    python live_run.py              # the real thing (about 5 minutes)
    python live_run.py --speed 2    # twice real time, if you are short of video time
"""
import argparse
import os
import time
import zlib

import numpy as np

import dsp
from common import CLASSES, HERE, TEAM, all_audio, clip_list, connect

ap = argparse.ArgumentParser()
ap.add_argument("--speed", type=float, default=1.0, help="1 = real time")
ap.add_argument("--skip-unplug", action="store_true", help="testing only: do not wait for the unplug")
a = ap.parse_args()

FS, WIN, HOP, NFFT, MELS, SPP, BAUD = 16000, 480, 320, 512, 40, 320, 2000000
T0 = time.perf_counter()
LOG = []


def step(n, title):
    line = f"\n{'=' * 70}\n[t={time.perf_counter() - T0:6.1f} s]  STEP {n}: {title}\n{'=' * 70}"
    print(line)
    LOG.append(line)


def say(text):
    print(text)
    LOG.append(text)


def row(name, got, want):
    ok = got == want
    say(f"   {'OK ' if ok else 'BAD'}  {name:34s} {got!s:>14}   expected {want}")
    return ok


# ------------------------------------------------------------------ 1. board + INFO
step(1, "board connected, INFO")
b = connect("com")
say(f"   port: {b.ser.port}")
i = b.info()
say(f"   CPU               {i['cpu_mhz']} MHz")
say(f"   PSRAM size        {i['psram_size']:>12,} bytes  ({i['psram_size'] / 2**20:.0f} MB, Tools > PSRAM = OPI)")
say(f"   PSRAM free        {i['psram_free']:>12,} bytes")
say(f"   flash chip        {i['flash_chip']:>12,} bytes  ({i['flash_chip'] / 2**20:.0f} MB)")
say(f"   file system total {i['fs_total']:>12,} bytes  (Flash Size 16MB + our partitions.csv)")
say(f"   file system used  {i['fs_used']:>12,} bytes")

# ------------------------------------------------------------------ 2. stream all 144 clips
step(2, f"stream all 144 clips, 16 kHz, filter on, int16, S=1, COM {BAUD:,} baud, speed {a.speed:g}x")
x = all_audio(FS, antialias=True)
payload = dsp.pack(x, "i16", 1.0)
want_crc = zlib.crc32(payload)
n = len(payload) // 2
say(f"   {n:,} samples = {len(payload):,} bytes = {-(-n // SPP):,} packets of {SPP} samples; laptop CRC {want_crc:08x}")
say(f"   features: win {WIN} (30 ms), hop {HOP} (20 ms), nfft {NFFT}, {MELS} log-mel bands, computed ON THE BOARD")
b.set_baud(BAUD)
say(f"   streaming... this takes about {144 / a.speed:.0f} s")
r = b.stream(payload, fs=FS, fmt="i16", scale=1.0, win=WIN, hop=HOP, nfft=NFFT, mels=MELS, feat=True,
             store="psram", speed=a.speed, samples_per_packet=SPP, extra_wait=30)
s = r["board"]

# ------------------------------------------------------------------ 3. the board's summary
step(3, "the board's own summary")
say(f"   frames received OK   {s['frames_ok']:,}   (7,200 data packets + 1 END)")
say(f"   bad CRCs             {s['bad_crc']}")
say(f"   sequence gaps        {s['seq_gaps']}")
say(f"   duplicates           {s['dup']}")
say(f"   UART errors          {s['uart_errors']}")
say(f"   samples received     {s['samples']:,}")
say(f"   lost samples         {s['lost_samples']}")
say(f"   bytes stored (PSRAM) {s['stored']:,}")
say(f"   features sent        {s['features']:,}")
say(f"   compute per frame    average {s['avg_us']} us, worst {s['max_us']} us  (budget 20,000 us = "
    f"{s['avg_us'] / 20000:.1%} used)")
say(f"   lag (laptop side)    median {np.median(r['lag_s']) * 1000:.1f} ms, worst {r['lag_s'].max() * 1000:.1f} ms")
say(f"   time on the board    {s['ms'] / 1000:.1f} s for {n / FS:.0f} s of audio")

# ------------------------------------------------------------------ 4. SAVE
step(4, "SAVE: copy the recording from PSRAM to a file in flash (LittleFS)")
say("   saving... about 60 s")
sv = b.save()
say(f"   saved {sv['n']:,} bytes in {sv['us'] / 1e6:.1f} s; board CRC {sv['crc']:08x}, laptop CRC {want_crc:08x} -> "
    f"{'MATCH' if sv['crc'] == want_crc else 'DIFFERENT'}")
i2 = b.info()
say(f"   file system: {i2['fs_used']:,} of {i2['fs_total']:,} bytes used, {i2['fs_total'] - i2['fs_used']:,} free")
b.set_baud(921600)
b.close()

# ------------------------------------------------------------------ 5. unplug
step(5, "POWER CUT: unplug BOTH cables now")
t_unplug = time.perf_counter() - T0
say(f"   >>> UNPLUG AT t = {t_unplug:.0f} s  (write this down for the form) <<<")
if a.skip_unplug:
    say("   (--skip-unplug: testing only, not waiting)")
else:
    print("   1. pull out BOTH USB cables   2. wait 5 s (board LED off)   3. plug both back in")
    input("   4. press Enter here when both are back in... ")
    time.sleep(2)
say(f"   [t={time.perf_counter() - T0:6.1f} s] plugged back in")

# ------------------------------------------------------------------ 6. dump flash + CRC
step(6, 'after the power cut: dump("flash") and check the CRC')
b = connect("com", tries=15)
i3 = b.info()
cp = b.crc("psram")
say(f"   board answered again; recording held in RAM now: {i3['stored']:,} bytes")
if cp["n"] == 0:
    say("   PSRAM copy: n = 0 bytes  -> gone, PSRAM needs power to remember")
else:
    say(f"   PSRAM copy: n = {cp['n']:,} bytes  -> STILL THERE: the board was not really powered off")
b.set_baud(BAUD)
data = None
for attempt in (1, 2):
    try:
        t = time.perf_counter()
        data = b.dump("flash")
        say(f"   dump(\"flash\"): {len(data):,} bytes in {time.perf_counter() - t:.1f} s")
        break
    except TimeoutError as e:
        say(f"   dump attempt {attempt} came back short ({e}); flushing and retrying")
        time.sleep(3)
        b.ser.reset_input_buffer()
cf = b.crc("flash")
dump_crc = zlib.crc32(data) if data is not None else None
say(f"   CRC of what we SENT      {want_crc:08x}")
say(f"   CRC the BOARD computes   {cf['crc']:08x}  (of its flash file, {cf['n']:,} bytes)")
say(f"   CRC of what we DUMPED    {dump_crc:08x}" if dump_crc is not None else "   dump failed twice")
same = data == payload
say(f"   -> {'ALL THREE MATCH: the recording survived the power cut, byte for byte' if same and cf['crc'] == want_crc else 'MISMATCH'}")
b.set_baud(921600)
b.close()

# ------------------------------------------------------------------ 7. loss counts + dataset
step(7, "loss accounting and the dataset")
expected = dsp.n_frames(n, WIN, HOP)
ok = all([
    row("packets sent by laptop", r["packets_sent"], -(-n // SPP)),
    row("packets accepted by board (+END)", s["frames_ok"], r["packets_sent"] + 1),
    row("sequence gaps", s["seq_gaps"], 0),
    row("bad CRCs, laptop -> board", s["bad_crc"], 0),
    row("UART errors", s["uart_errors"], 0),
    row("samples received", s["samples"], n),
    row("lost samples", s["lost_samples"], 0),
    row("bytes stored", s["stored"], len(payload)),
    row("feature frames expected", r["expected_features"], expected),
    row("feature frames received", len(r["frame_numbers"]), expected),
    row("bad CRCs, board -> laptop", r["bad_crc_back"], 0),
    row("frames on the true time grid", int(np.sum(r["first_sample"] == HOP * r["frame_numbers"])), expected),
    row("flash CRC after power cut", f"{cf['crc']:08x}", f"{want_crc:08x}"),
])
say(f"   => {'NOTHING LOST' if ok else 'SOMETHING IS WRONG: read the BAD lines'}")

# label every frame from first_sample: which clip holds its first and its last sample?
clips = dict(clip_list(TEAM))
fs_ = r["first_sample"]
c0, c1 = fs_ // FS, (fs_ + WIN - 1) // FS
straddle = c0 != c1
label = np.array([clips[int(c)] for c in c0], dtype="U10")
label[straddle] = "_straddle"
path = os.path.join(HERE, "team27_board_dataset.npz")
if ok:
    np.savez_compressed(
        path, features=r["features"].astype(np.float32), label=label,
        label_idx=np.array([CLASSES.index(v) if v in CLASSES else -1 for v in label], np.int8),
        clip_id=c0.astype(np.int16), first_sample=fs_.astype(np.int64), frame_number=r["frame_numbers"],
        straddle=straddle, compute_us=r["compute_us"].astype(np.int32), classes=np.array(CLASSES),
        settings=np.array(f"fs=16000 antialias=True fmt=i16 S=1 win=480 hop=320 nfft=512 mels=40 mfcc=0 "
                          f"port=COM baud={BAUD} speed={a.speed:g} spp=320 team=27"))
    say("   dataset saved from THIS run")
else:
    say("   checks failed, so the dataset file was NOT overwritten")

d = np.load(path)
say(f"\n   opened {os.path.basename(path)}: features {d['features'].shape}, settings: {d['settings']}")
for c in list(d["classes"]) + ["_straddle"]:
    say(f"     {c:10s} {int(np.sum(d['label'] == c)):6,} frames")
say(f"     {'total':10s} {len(d['label']):6,} frames   (straddling frames cross two clips: kept, flagged, not used for training)")
say(f"\n[t={time.perf_counter() - T0:6.1f} s] done. Unplug happened at t = {t_unplug:.0f} s.")
with open(os.path.join(HERE, "results", "live_run_log.txt"), "w") as f:
    f.write("\n".join(LOG) + "\n")
