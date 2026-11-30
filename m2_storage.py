"""
Mission 2 (board side): SRAM vs PSRAM, SAVE to flash, and the power-cut test.

    python m2_storage.py before     # fill PSRAM with all 144 clips, SAVE, check flash
    (unplug BOTH cables, wait 5 s, plug back in)
    python m2_storage.py after      # what survived?
"""
import json
import os
import sys
import time
import zlib

import dsp
from common import RESULTS, all_audio, connect, save_json

phase = sys.argv[1]
path = os.path.join(RESULTS, "m2_storage.json")
out = json.load(open(path)) if os.path.exists(path) else {}
payload = dsp.pack(all_audio(16000), "i16")          # the shipping format: 16 kHz, int16, S = 1
want = zlib.crc32(payload)
b = connect("com")
b.set_baud(2000000)                                  # COM at 2 Mbaud had zero loss in Mission 1

if phase == "before":
    out["info_before"] = b.info()
    # --- SRAM: largest block?
    rep = b.cmd("STREAM fs=16000 fmt=i16 scale=1.0 win=480 hop=320 nfft=512 mels=40 mfcc=0 feat=0 store=sram max=8000000")
    largest = int(rep.split("largest=")[1])
    n = (largest // 2) // 320 * 320
    r = b.stream(payload[:2 * n], fs=16000, fmt="i16", feat=False, store="sram", max_bytes=2 * n, speed=0)
    c = b.crc("sram")
    out["sram"] = dict(reply=rep, largest=largest, bytes=2 * n, seconds=n / 16000,
                       crc_ok=c["crc"] == zlib.crc32(payload[:2 * n]), info_after=b.info())
    print(f"SRAM: largest block {largest:,} B -> {n / 16000:.2f} s of 16 kHz int16; CRC ok: {out['sram']['crc_ok']}")
    print(f"      leak check: heap_largest after = {out['sram']['info_after']['heap_largest']:,} "
          f"(before {out['info_before']['heap_largest']:,})")
    # --- PSRAM: all 144 clips
    t = time.perf_counter()
    r = b.stream(payload, fs=16000, fmt="i16", feat=False, store="psram", speed=0, extra_wait=30)
    c = b.crc("psram")
    out["psram"] = dict(bytes=len(payload), seconds_audio=len(payload) / 2 / 16000, board=r["board"],
                        crc_board=c["crc"], crc_laptop=want, crc_ok=c["crc"] == want,
                        stream_seconds=time.perf_counter() - t)
    print(f"PSRAM: {r['board']['stored']:,} B stored of {len(payload):,}; gaps {r['board']['seq_gaps']} "
          f"bad_crc {r['board']['bad_crc']}; CRC ok: {c['crc'] == want}")
    # --- SAVE to flash
    s = b.save()
    out["save"] = s
    out["info_after_save"] = b.info()
    print(f"SAVE: {s['n']:,} B in {s['us'] / 1e6:.1f} s ({s['n'] / (s['us'] / 1e6) / 1000:.0f} kB/s); "
          f"board CRC {s['crc']:08x} laptop {want:08x}")
    i = out["info_after_save"]
    print(f"flash file system: {i['fs_used']:,} used of {i['fs_total']:,} -> room left {i['fs_total'] - i['fs_used']:,} B")
    t = time.perf_counter(); data = b.dump("flash"); dt = time.perf_counter() - t
    out["dump_before"] = dict(bytes=len(data), identical=data == payload, seconds=dt)
    print(f"DUMP flash: {len(data):,} B in {dt:.1f} s, identical to what we sent: {data == payload}")

elif phase == "after":
    out["info_after_replug"] = b.info()
    cf, cp = b.crc("flash"), b.crc("psram")
    t = time.perf_counter(); data = b.dump("flash"); dt = time.perf_counter() - t
    out["after_replug"] = dict(crc_flash=cf, crc_psram=cp, flash_identical=data == payload,
                               flash_crc_ok=cf["crc"] == want, dump_seconds=dt)
    print("after unplug/replug:")
    print(f"  flash: n={cf['n']:,} crc={cf['crc']:08x} (want {want:08x}) -> {'SURVIVED' if cf['crc'] == want else 'LOST'};"
          f" byte-for-byte identical: {data == payload}")
    print(f"  PSRAM: n={cp['n']:,} -> {'survived' if cp['n'] else 'gone (PSRAM is RAM: no power, no data)'}")
    print("  INFO:", out["info_after_replug"])

b.set_baud(921600)
b.close()
save_json("m2_storage.json", out)
