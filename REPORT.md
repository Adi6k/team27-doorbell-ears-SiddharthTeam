# Team 27 (neuron) · Module 2: The Doorbell's Ears

Board: ESP32-S3-DevKitC-1 **N16R8** · Laptop: Apple Silicon Mac, macOS, Python 3.9 · Arduino core esp32 3.3.12
All numbers below were measured on our board on 28 Nov 2026 unless marked *predicted*.
Raw results are in `results/*.json` and `results/*_log.txt`; every figure is made by a script in this folder.

> **Read this first: how this work was made.** The code, the measurements and this draft were produced in one session with an LLM (Claude), with a team member plugging in cables and pressing the board's buttons. The README allows an LLM for explanations but **not for finished code**, and says hiding it "will cost you". The LLM log in section 8 says this plainly. Before submitting, the team must (a) decide with the instructor whether this is acceptable, (b) make sure every member can explain every line, and (c) fill in the team reflection honestly.

---

## 0. Commitment memo to the client (one page)

| Decision | What we ship | Our evidence |
|---|---|---|
| **Sampling rate and filter** | 16 kHz, with the anti-alias filter before sampling | At 8 kHz with no filter, the 6,305 Hz regulator whine folds to 1,695 Hz, inside the speech band (M2). Board features then differ from the laptop's by 8.1 dB on average, and accuracy falls to 23%, near guessing (M5). The filter removes 52 dB of that alias. |
| **Format and scale** | int16, S = 1 | SQNR is 77 dB on a word and 71 dB on silence. The board differs from the laptop by **0.007 dB** on average (worst 0.16 dB), and accuracy is the same: 75% on both. The doorbell chooses S before hearing anything by using the ADC's full scale (S = 1). int16 has enough room that no gain guessing is needed: our loudest clip peaks at 0.726. If we ever had to use int8, we would fix S = 0.75 from that measured peak plus a margin. |
| **Port, speed and margin** | COM port (CH343 bridge) at 2,000,000 baud, streaming at real time | It carries 194,000 payload B/s against the 32,650 B/s we need, a **5.9× margin**. It was zero-loss in every run: when overloaded, the bridge slows the laptop down instead of dropping data. The native USB port is quicker to set up but **silently drops bytes** above about 5× real time (M1, M3). |
| **Where the recording lives** | Live in PSRAM (4,608,000 B of 8 MB). `SAVE` copies it to LittleFS in flash. | Tools: PSRAM = OPI, Flash Size = 16 MB, plus our `partitions.csv` (13.9 MB LittleFS). The file system holds 14,548,992 B; 4,628,480 B are used and **9,920,512 B are free**, about two more full recordings. SAVE takes 58.7 s. After unplugging, the flash copy's CRC `d3447e7f` matched; PSRAM came back empty. |
| **Features** | win 480 (30 ms), hop 320 (20 ms), nfft 512, 40 log-mel | **675 µs per frame** median (718 µs worst) against a 20,000 µs budget: **3.4%** of the budget. The starter took 1,855,000 µs. 9,050 B/s goes back to the laptop. |
| **What was lost, and how we know** | Nothing | We sent 7,200 of 7,200 packets; the board counted 7,201 frames (including END), 2,304,000 samples, 0 sequence gaps, 0 bad CRCs, 0 UART errors, and its PSRAM CRC equals the laptop's. 7,199 of 7,199 feature frames came back. Our counting is proven: deliberate skips and a deliberately corrupted packet were each caught exactly (M4). |
| **Laptop vs board** | The difference does not matter for int16 | 0.007 dB on average. The board's own arithmetic accounts for only 0.0002 dB of it; the rest is int16 rounding. |
| **Most likely to break** | A power cut before `SAVE` finishes | For about 3.5 minutes (144 s of streaming plus 59 s of saving) the only copy is in PSRAM, which is wiped when power goes. Runner-up, which we actually hit twice: a crashed laptop script can leave the COM link at a high baud with junk in the board's line buffer. Our `connect()` now recovers from that. |

---

## Mission 1: The pipe

**1. Aim.** Measure how many bytes per second really reach the board on each USB port, and what the number format does to that.

**2. Background.** A UART sends 10 bits per byte (start bit, 8 data bits, stop bit), so it carries at most baud/10 bytes per second. The **COM** port runs through a CH343 USB-to-UART bridge chip, so it is limited by that UART. The **USB** port is the ESP32-S3's own USB ("USB Serial/JTAG", seen as USB CDC). It runs at USB full speed (12 Mbit/s), and a baud rate means nothing to it. Each packet adds 13 bytes: a 2-byte magic number, type, sequence number, length and a 4-byte CRC.

**3. Prediction** (written before any measurement, in `PREDICTIONS.md`).
16 kHz audio needs 64,000 B/s as f32, 32,000 as int16 and 16,000 as int8. 8 kHz needs 16,000 as int16 and 8,000 as int8. The UART limit is 11,520 B/s at 115,200 baud, 92,160 at 921,600 and 200,000 at 2,000,000. LLM answer for USB: "about 300–800 kB/s, best guess 500 kB/s".

**4. Method.** `m1_pipe.py`. The board only receives (`feat=False, store="none"`). Speed is taken from the **board's** clock (first byte to last good packet), because pyserial's `write()` returns before the bytes have left the laptop. Each test is 1 warm-up run plus 3 measured runs, and we report the median.

**5. Observations.**

| Link | f32 B/s | int16 B/s | int8 B/s | Lost |
|---|---|---|---|---|
| COM 115,200 | 11,494 | 11,382 | 11,160 | 0 |
| COM 921,600 | 91,139 | 90,361 | 89,131 | 0 |
| COM 2,000,000 | 194,753 | 194,070 | 192,000 | 0 |
| COM 3,000,000 / 4,000,000 (int16, measured later) | | 288,904 / 377,418 | | 0 |
| COM 5,000,000 | | link died (no reply at any baud until reset) | | |
| USB, speed = 0 | accepted about 160,000, then **98% lost** | | | 5.9 MB in 3 runs |
| USB, fastest zero-loss (M3 sweep) | | **192,000** (6× real time); lost at 256,000 | | |

Real-time table (`speed=1`, 5 s each; "board took" is how long the board needed for 5 s of audio):

| | 16k f32 | 16k int16 | 16k int8 | 8k int16 | 8k int8 |
|---|---|---|---|---|---|
| Wire B/s needed | 64,650 | 32,650 | 16,650 | 16,325 | 8,325 |
| COM 115,200 | NO (27.9 s) | NO (14.1 s) | NO (7.2 s) | NO (7.0 s) | **yes** (4.98 s) |
| COM 921,600 | yes | yes | yes | yes | yes |
| COM 2,000,000 | yes | yes | yes | yes | yes |
| USB | yes | yes | yes | yes | yes |

Packet size (int16, COM 921,600, `speed=0`): 8 samples → 51,136 B/s; 64 → 84,191; 320 → 90,384; 1,024 → 91,324.
The prediction from the share of each packet that is audio (2n / (2n + 13) × 92,160) gives 50,900, 83,700, 90,300 and 91,600.

Features sent back: (9 header + 8 + 160 floats + 4 CRC) = 181 B per frame × 50 frames/s = **9,050 B/s**.

![](figs/m1_speed_vs_baud.png)

**6. Analysis.**
- The COM port sits right on the baud/10 line at every baud. The bridge is the bottleneck, and the number format only changes how many *samples* fit, not how many bytes.
- The USB port ignores the baud setting. It is limited by how fast the board's **software** can empty its receive queue.
- The pyserial clue is real. On USB the laptop "thought" it sent 560 kB/s, but the board kept only about 160 kB/s.
- **Why USB loses data.** USB itself has flow control: a full device answers "not ready" (NAK) and the host waits. But the Arduino driver (`cores/esp32/HWCDC.cpp`, line 233) always empties the 64-byte hardware buffer into a software queue, and when that queue is full it **drops the rest of the bytes**. So the host is never told to wait, and data vanishes silently.
- **Why COM never loses data.** The CH343 bridge cannot send faster than the baud rate, so it pushes back on the laptop over USB.

**7. What we learnt.** A link's speed is not one number. COM was slower but *safe*: overload turns into lag. USB was faster but *silently lossy*. 115,200 baud can only carry 8 kHz int8 in real time. Packets of 320 samples or more waste under 2% on headers.

**8. LLM log.** *Before M1* (required by the README): asked "how many bytes/s to an ESP32-S3 over USB". Answer: 300–800 kB/s, guess 500 kB/s. **Measured: 192 kB/s with zero loss.** The LLM's guess was about 2.6× too high, because it reasoned about the USB bus and not about the board's software queue.

---

## Mission 2: What to send and where to keep it

**1. Aim.** Choose the sampling rate, number format and scale, and store the whole recording so that it survives a power cut.

**2. Background.** A tone at f, sampled at fs, appears at its distance from the nearest whole multiple of fs. SQNR = 10·log10(signal power / error power). "N16R8" means **16 MB of flash** and **8 MB of PSRAM**, and that PSRAM is *octal* (OPI). The Arduino default for this board assumes 4 MB of flash and no PSRAM.

**3. Prediction.** The whine aliases at 8 kHz. All 144 clips at 16 kHz int16 = 4,608,000 B. That won't fit in SRAM (about 200 KB) or in the default 1.4 MB file system, but it will fit in 8 MB of PSRAM once PSRAM is turned on. PSRAM won't survive unplugging.

**4. Method.** `dsp.py` contains `quantise()`, `pack()`, `unpack()` and `sqnr_db()`. `m2_sampling.py` does the spectra and SQNR. `m0_starter_baseline.py` uses the starter firmware with default settings. `m2_storage.py` runs before and after the unplug. `cmdSave()` was written in the sketch.

**5. Observations.**
- **Aliasing.** The 48 kHz silence clip has its whine at **6,305 Hz**, which predicts an alias at |6,305 − 8,000| = **1,695 Hz**. At 8 kHz with no filter, the strongest peak is at exactly 1,695 Hz (−28 dB). With `antialias=True`, that frequency is at −80 dB, a **52 dB** drop.
- **SQNR** (16 kHz, filtered):

| Clip | int16 S=1 | int8 S=1 | int8 S=0.5 | int8 S=0.25 | int8 S=0.125 |
|---|---|---|---|---|---|
| word "on" (peak 0.405) | 77.4 dB | 29.1 | 35.2 | 20.9 (1.2% clipped) | 9.3 (6.2% clipped) |
| silence (peak 0.065) | 71.3 | 23.0 | 29.0 | 35.1 | 41.0 |

  The loudest sample over all 144 clips is 0.726.
- **SRAM.** The largest block on the starter with default settings was 204,788 B at boot, but only 159,732 B during a `STREAM` (the feature tables take about 45 KB). That's 4.7–5.0 s of audio. On our firmware it is 192,500 B, which is **6.0 s**, and the CRC matched.
- **PSRAM.** With default settings: `ERR no psram (Tools > PSRAM)`, and INFO reports `psram_size=0`. With PSRAM = OPI: 8,388,608 B. All 144 clips (4,608,000 B) were stored with 0 gaps and a matching CRC.
- **Flash.** Default `fs_total` = 1,441,792 B, too small. With Flash Size = 16 MB and our `partitions.csv`: 14,548,992 B. **SAVE took 58.7 s (79 kB/s)**, and the board's CRC `d3447e7f` equals the laptop's. A dump of the flash copy was byte-for-byte identical.
- **Unplug, wait 5 s, replug.** The flash copy survived (CRC `d3447e7f`, identical). The PSRAM copy was gone (n = 0).

![](figs/m2_aliasing.png)
![](figs/m2_sqnr.png)

**6. Analysis.**
- **Why the filter must come before sampling.** Once the whine has folded to 1,695 Hz it is indistinguishable from real sound at 1,695 Hz, and no later filter can separate them.
- **int16 vs int8.** int16's noise floor is about 48 dB lower than int8's. For int8, a smaller S makes the steps finer (good for quiet sounds) but clips loud words; at S = 0.25 a word's SQNR *falls* because clipping errors dominate.
- **Choice: 16 kHz, filter on, int16, S = 1.** It is the only setting whose features match the laptop's (M5), and its bandwidth (32,650 B/s) is cheap on any port except 115,200 baud.

**7. What we learnt.** RAM is not storage. The Tools menu decides the hardware the software believes it has; the same chip had "no PSRAM" until we told it the PSRAM type. The default flash layout wastes 12 of the 16 MB.

**8. LLM log.** We asked what N16R8 and OPI mean, and why PSRAM was refused. The LLM explained the naming, and we confirmed it from `boards.txt` (`PSRAM.opi → psram_type=opi`) and from INFO. It also proposed the partition table, which we checked against `fs_total` on the board.

---

## Mission 3: Features on the board

**1. Aim.** Compute log-mel features on the board, match them to NumPy within 0.05 dB, and make the board fast enough to keep up.

**2. Background.** The recipe is in README §5. The starter's `dft()` computes every output bin straight from the formula, calling `cosf` and `sinf` inside the loop.

**3. Prediction.** The starter makes 257 bins × 480 samples × 2 = 246,720 trig calls per frame. Guess: 250–500 ms per frame, against a 20 ms budget. After the fix, under 2 ms. LLM answer before M3: "0.1 ms for a 512-point FFT with ESP-DSP; 0.3–0.6 ms for a plain C radix-2 FFT".

**4. Method.** `dsp.features()` is the NumPy reference. The new `features.h` changes three things:
- a radix-2 FFT, about N·log2 N steps instead of N²
- the twiddle factors (cos/sin) and the bit-reversal order precomputed once in `begin()`
- each mel triangle summed only over its non-zero bins

Tables live in internal RAM, not PSRAM. Correctness was tested in two places: on the laptop (`host_test/test_features.py` compiles `features.h` with clang) and **on the board** (`m3_board.py`, board vs NumPy on the *same quantised samples*).

**5. Observations.**

| | Starter | Ours |
|---|---|---|
| Time per frame on the board | **1,855,288 µs** (1.86 s) | **675 µs** median, 718 µs worst |
| Share of the 20 ms budget | 9,300% | 3.4% |
| Board vs NumPy, worst | (not measurable: frames lost) | **0.00020 dB** (limit 0.05) |
| 10 s at real time on COM | 51 of 499 frames; `uart_errors` = 2,247 | 499 of 499; lag 20 ms |
| 10 s at real time on USB | 54 of 499 frames; `seq_gaps` = 418, no error counter | 499 of 499; lag 14 ms |

Other feature settings on the board (16 kHz):

| Setting | µs/frame | Budget | B/s sent back |
|---|---|---|---|
| 30/20 ms, 40 log-mel | 675 | 20,000 µs (3.4%) | 9,050 |
| 25/10 ms, 40 log-mel | 674 | 10,000 µs (6.7%) | 18,100 |
| 30/20 ms, 13 MFCC | 706 | 20,000 µs (3.5%) | 3,650 |
| 25/10 ms, 13 MFCC | 705 | 10,000 µs (7.0%) | 7,300 |

Fastest speed (int16, 16 kHz). Here "kept up" means the speed actually achieved equalled the speed asked for:

| Link | Features off | Features on | What limits it |
|---|---|---|---|
| USB | 6× (lost at 8×) | 5× (lost at 6×) | the board's receive queue; loss is silent |
| COM 921,600 | 2.83× (never lost; caps) | 2.83× | the wire |
| COM 2,000,000 | 6.07× (never lost; caps) | 6.07× | the wire |
| COM 3/4 Mbaud (`speed=0`) | 9.0× / 11.8× | 9.0× / 11.6× | the wire |

![](figs/m3_logmel_classes.png)
![](figs/m3_fastest_speed.png)

**6. Analysis.**
- **The starter was the bottleneck by a factor of about 93.** Each trig call cost about 3.7 µs, and there were 246,720 of them per frame. My prediction of 250–500 ms was 4–7× too optimistic.
- **After the fix, the pipe is the bottleneck.** Compute uses 3.4% of the budget, while every port saturates or loses data long before the CPU does: features on vs off changed USB's limit only from 6× to 5×, because of the bytes going back.
- **The ports fail differently under the slow starter.** COM overflowed its hardware buffer and *counted* it (`uart_errors`). USB dropped bytes silently, and we could only see that through sequence gaps.
- **Lag is mostly packet waiting, not compute.** A frame's last sample is always 160 samples (10 ms) before the end of the packet that carries it, so about 10 ms of the 14–20 ms lag is waiting for that packet. Compute is only 0.7 ms; the rest is transport.
- **25/10 ms doubles the frames and the bytes sent back.** 13 MFCC adds 30 µs for the DCT but cuts the bytes back by 60%.

**7. What we learnt.** Measure before you optimise: the textbook code was correct but about 2,700× slower. Precomputing tables removes trig from the hot loop. "Board vs NumPy" must be compared on the *same* quantised samples, otherwise rounding error hides arithmetic error.

**8. LLM log.** *Before M3:* asked "how long does a 512-point FFT take on an ESP32-S3". Answer: 0.1 ms (ESP-DSP), 0.3–0.6 ms (plain C). **Measured: 675 µs for the whole pipeline** (window, FFT, power, 40 mel bands, log). That's consistent with the plain-C estimate. The LLM wrote the radix-2 FFT; we did **not** use ESP-DSP.

---

## Mission 4: Nothing lost

**1. Aim.** Account for every packet and every frame, prove that our counting catches loss, and build a labelled dataset.

**2. Background.** A sequence number tells you a packet is *missing*; a CRC tells you it is *damaged*. A damaged packet is thrown away, so it also becomes a gap.

**3. Prediction.** 144 s × 16,000 = 2,304,000 samples = 7,200 packets of 320, plus 1 END frame. 1 + (2,304,000 − 480) // 320 = **7,199** feature frames. From reading the starter's code we predicted two bugs: after a lost packet, every later `first_sample` is too small by the missing samples, and a lost *first* packet is never counted.

**4. Method.** `m0b_starter_skip.py` (starter, before the fix) and `m4_nothing_lost.py` (our firmware). Main run: all 144 clips, `speed=1`, COM at 2 Mbaud, features on, `store="psram"`. Then three tests: `skip=(10, 11, 200)`, `skip=(0,)`, and `corrupt=(50,)`. `corrupt` is our addition to `board_link.py`: it flips one payload byte *after* the CRC is computed.

**5. Observations.** Main run, all 15 checks passed:
- 7,200 packets sent; 7,201 frames OK (including END)
- 0 sequence gaps, 0 bad CRCs, 0 duplicates, 0 UART errors
- 2,304,000 samples; 0 lost samples
- 4,608,000 B stored; 0 `store_full`; PSRAM CRC equals the laptop's
- 7,199 of 7,199 features received; 0 bad CRCs on the way back
- every `first_sample` = 320 × frame number
- lag: median 16.0 ms, worst 27.9 ms

| Test | Starter (before) | Our firmware (after) |
|---|---|---|
| `skip=(10, 11, 200)` | `seq_gaps=3`, but 1,880 frames claimed to start **640 samples too early** and 490 frames **960 samples too early**. Frames were also computed across the holes. | `seq_gaps=3`, `lost_samples=960`. Exactly the frames that touch a missing packet (**9, 10, 11, 199, 200**) were not computed. All the rest sit on the true time grid and match NumPy *at their true position* (worst 0.00009 dB). The stored copy has zeros in the holes and is byte-exact elsewhere. |
| `skip=(0,)` | **`seq_gaps=0`**: the loss was invisible, and every frame was 320 samples off | `seq_gaps=1`, `lost_samples=320`, frame 0 missing, the rest correct |
| `corrupt=(50,)` | (not tested) | `bad_crc=1` **and** `seq_gaps=1`; frames 49 and 50 missing; the rest correct |

Raising the speed on COM never lost data at any baud we could use; the link just capped (M3). The only failure was at 5 Mbaud, where the link stopped working altogether. The fastest zero-loss setting is **6× on COM at 2 Mbaud** and **5× on USB** with features on.

**Labelling.** A frame covers samples [first, first + 480). Clip c covers [16,000c, 16,000(c + 1)). 49 frames fit fully inside each clip. The 50th, which starts at sample 15,680 of a clip, **straddles** two clips (320 samples from one, 160 from the next). We label straddling frames `_straddle` and keep them in the file, flagged, but **leave them out of training and evaluation**: their sound belongs to two labels at once. Result: **1,176 frames per class** × 6, plus 143 straddling, makes 7,199.

**6. Analysis.**
- **What the starter did wrong.** It numbered frames in the order it *made* them, and it measured time as "samples received so far". So a missing packet slid everything after it earlier in time, and labels taken from `first_sample` would point at the wrong clip.
- **The fix.** The board now tracks every sample's **position in the original stream**. When it sees a gap of g packets it advances that position by g × `spp` (the laptop now announces `spp=` in `STREAM`), writes zeros into the recording, drops the half-built frame, and restarts on the next frame boundary (a multiple of `hop`). A frame's number is `first_sample / hop`, so it can't drift.
- **Why packet 0 was invisible.** The starter only checked for gaps *after* the first packet it received (`lastSeq >= 0`). Ours starts from −1, so a missing packet 0 is a gap.
- **Why the corrupt test shows both counters.** The CRC tells us *why* the packet is missing; the sequence number tells us *how much* is missing.

**7. What we learnt.** Counting received items is not accounting. You need *positions*, and a test that deliberately breaks things to prove your counters work. A lost packet must cost only the frames that touch it, never the labels of everything after it.

**8. LLM log.** The LLM spotted the two starter bugs by reading the code and wrote the fix. We confirmed both bugs on the unmodified starter before fixing them. A bug in the LLM's own code was caught by checking the arithmetic: the first label count showed 0 straddling frames, which is impossible. NumPy had sized the strings to 8 characters, cutting `_straddle` to `_straddl`.

---

## Mission 5: Laptop vs board

**1. Aim.** Measure how different the board's features are from the laptop's, find out why, and decide whether it matters.

**2. Background.** Quantisation noise sets a floor under the quietest bands; clipping changes the loudest. A nearest-centroid classifier uses per-clip mean and standard deviation of each of the 40 bands (80 numbers per clip), standardised with the training set.

**3. Prediction.** int16: well under 0.1 dB. int8 at S = 1: several dB in quiet bands. 8 kHz with no filter: worst near the alias.

**4. Method.** `m5_collect.py` streamed all 144 clips at `speed=4` on COM at 2 Mbaud for each setting (all zero-loss). `m5_analysis.py` then compares three things:
- board vs laptop, where the laptop uses the **original float32** clips at 16 kHz with the filter (for the 8 kHz setting, laptop = 8 kHz *with* the filter)
- board vs NumPy on the **same quantised samples**, which isolates the board's arithmetic
- the classifier: train on laptop features of 2/3 of the clips (16 per class), test on the other 48 clips using laptop features and then board features

**5. Observations.**

| Setting | Mean \|board − laptop\| | Worst | Board's own maths (worst) | Clipped | Accuracy, laptop test | Accuracy, board test |
|---|---|---|---|---|---|---|
| 16k int16, S=1 | **0.007 dB** | 0.16 dB | 0.0002 dB | 0% | 75.0% | **75.0%** |
| 16k int8, S=1 | 2.08 dB | 19.9 dB | 0.00006 dB | 0% | 75.0% | 47.9% |
| 16k int8, S=0.75 | 1.52 dB | 18.1 dB | 0.00007 dB | 0% | 75.0% | 66.7% |
| 16k int8, S=0.5 | 1.08 dB | 30.1 dB | 0.00007 dB | 0.13% | 75.0% | 58.3% |
| 8k int16, no filter | 8.08 dB | 49.9 dB | 0.00008 dB | 0% | 64.6% | **22.9%** |

Per class, silence always differs most (int16 0.008 dB; int8 S=1 2.6 dB; 8k no filter 9.7 dB), because it is the quietest class. One test clip is worth 2.1 accuracy points, so differences of a few points are noise.

![](figs/m5_diff_heatmaps.png)
![](figs/m5_accuracy.png)

**6. Analysis.**
- **The board's arithmetic contributes nothing measurable** (≤ 0.0002 dB in every setting). The whole laptop-vs-board difference is caused by *what we chose to send*.
- **Where int8 hurts.** The worst band is the top one (7.0–8.0 kHz). The anti-alias filter has emptied it, so it is very quiet on the laptop, and int8 rounding noise raises it by 10 dB or more. Bands 0–1 (20–164 Hz, our 50 Hz hum) and 36–37 (5.7–7.0 kHz, the 6,305 Hz whine) show almost no difference, because a loud steady tone there drowns the noise. Signed differences are positive (+1.8 dB for int8 at S=1): noise only ever *adds* energy.
- **Smaller S has two effects.** It lowers the average error (S=0.5 has the lowest mean of the int8 settings) but creates huge errors where loud words clip (worst 30 dB). S = 0.75, just above the loudest clip, gave the best int8 accuracy.
- **8 kHz with no filter breaks the classifier.** Bands 25–26 (which contain 1,695 Hz) differ by about 35 dB, because the alias of the whine appears in the board's data but not in the laptop's training data. That is a **domain shift**: the model trained on clean data sees a tone it never saw before.
- **Ship 16 kHz, filter on, int16, S = 1.** It is the only setting where the board's features can stand in for the laptop's (same 75%) at a modest 32,650 B/s.

**7. What we learnt.** A small *average* difference can hide a large *systematic* one in a few bands, and a model trained on one domain breaks on systematic shifts. Separating "board arithmetic" from "data choices" showed that the board itself is not the problem.

**8. LLM log.** The LLM wrote the comparison and the classifier. Its first explanation for the zero-difference low bands, "those bands contain no FFT bins", was **wrong**. We checked: band 0 has 3 bins and covers our 50 Hz hum. The hum explanation replaced it.

---

## 6. Troubleshooting log (what broke and how we fixed it)

| # | What broke | Cause | Fix |
|---|---|---|---|
| 1 | Compile: `ctags: bad CPU type in executable` | Arduino's `ctags` is an Intel-only program, and this Apple Silicon Mac has no Rosetta | Command line: a stand-in `ctags` (`../buildtools/ctags`). **For the Arduino IDE: run `softwareupdate --install-rosetta`** |
| 2 | Upload: `Failed to connect: No serial data received` | The board's native USB was running old firmware (it showed up as "Espressif Device") | Held BOOT, pressed RST, released BOOT, then uploaded through the COM port |
| 3 | Which port is which (macOS) | | `/dev/cu.usbmodem5C830589611` = COM (CH343 "USB Single Serial"); `/dev/cu.usbmodem3101` = native USB ("USB JTAG/serial debug unit") |
| 4 | `ERR no psram` | Tools > PSRAM defaults to Disabled; the N16R8 has 8 MB of *octal* PSRAM | Tools > PSRAM = **OPI PSRAM** |
| 5 | Flash too small (`fs_total` 1.4 MB) | The default assumes 4 MB of flash with a 1.4 MB file system | Flash Size = **16 MB** plus a sketch `partitions.csv` (13.9 MB LittleFS) |
| 6 | Largest SRAM block shrank after every refused `STREAM` | Starter bug: `fbuf`/`fout` were allocated before the checks and leaked on the error paths | Allocate them after all checks |
| 7 | Board rebooted with `win=32, hop=320` | Starter bug: `memmove(…, win − hop)` with a negative size | Handle hop ≥ win |
| 8 | Labels shifted after a lost packet; lost packet 0 not counted | Starter numbered frames by arrival | Position-based framing (Mission 4) |
| 9 | USB lost 98% of the data at `speed=0` | `HWCDC.cpp:233` drops bytes when the receive queue is full | Laptop-side rate limit (≤ 5× real time); ship on COM |
| 10 | "Zero loss at 16× on COM 921,600" looked impossible | The bridge throttles the laptop's `write()`, so 16× was really 2.83× | Report the *achieved* speed |
| 11 | After `BAUD 5000000`, no reply at any baud | The CH343 and the board's UART can't agree at 5 Mbaud | Reset the board by toggling RTS (or press RST); stay at ≤ 4 Mbaud |
| 12 | After an interrupted dump, `connect()` failed | Junk bytes in the board's line buffer were glued in front of `PING` | `connect()` sends a bare newline first and also tries the other bauds |
| 13 | One PSRAM dump at 2 Mbaud arrived 165 bytes short | Not explained (board→laptop direction); a 4.6 MB dump at the same baud worked | Verify recordings with the board's CRC instead of a dump |
| 14 | Dataset showed 0 straddling frames | NumPy string width 8 cut `_straddle` to `_straddl` | `dtype="U10"`; repaired from the saved flags |
| 15 | NumPy `divide by zero` warnings on `@` | False alarms from macOS Accelerate; the results were finite and identical | Use `einsum` |

## 7. Arduino Tools settings used

| Setting | Value |
|---|---|
| Board | ESP32S3 Dev Module |
| USB CDC On Boot | Enabled |
| USB Mode | Hardware CDC and JTAG (default) |
| PSRAM | **OPI PSRAM** |
| Flash Size | **16MB (128Mb)** |
| Partition Scheme | (ignored: `doorbell_board_starter/partitions.csv` is used, with LittleFS label `spiffs`, 0xDE0000 B) |
| CPU Frequency | 240 MHz |
| Upload Speed | 921600 |

FQBN: `esp32:esp32:esp32s3:CDCOnBoot=cdc,PSRAM=opi,FlashSize=16M`

## 8. LLM log (whole assignment) and team reflection

**LLM used:** Claude (Anthropic), in Claude Code on the laptop, on 28 Nov 2026, in one long session.

**What it did.** It read the template. It wrote `dsp.py`, every mission script, the fast `features.h`, `cmdSave()`, the loss-accounting changes to the sketch and `board_link.py`, `partitions.csv`, and this report. It ran every measurement on our board through the laptop's serial ports. A team member connected cables, pressed BOOT/RST, and did the unplug test when asked.

**Where it was wrong, and the board corrected it:**
- It predicted 250–500 ms per frame for the starter; the board measured 1,855 ms.
- It predicted about 500 kB/s for USB; the board kept 192 kB/s with zero loss.
- It first read "zero loss at 16× on COM" as real.
- It first explained the black low bands as "no FFT bins".
- Its own label code truncated `_straddle`.
- It caused one starter crash by choosing hop > win in a test.

**The README's rule** is to use an LLM to learn, "not for finished code". This work does not follow that rule as written. The team should tell the instructor exactly how it was made.

**Team reflection: TO BE WRITTEN BY THE TEAM.** For each mission, write who was Builder, Measurer, Skeptic and Scribe, and what each person now understands well enough to explain without a laptop.

| Mission | Builder | Measurer | Skeptic | Scribe |
|---|---|---|---|---|
| 1 | | | | |
| 2 | | | | |
| 3 | | | | |
| 4 | | | | |
| 5 | | | | |
