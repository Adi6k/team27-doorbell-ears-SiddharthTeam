# The Doorbell's Ears: Team 27 (ABSolut), Module 2

The laptop plays the doorbell's microphone and an ESP32-S3-DevKitC-1 **N16R8** plays the doorbell. The laptop streams our 144 one-second clips to the board. The board stores the recording, computes 40 log-mel features per 20 ms **on the board** as the sound arrives, sends them back, and saves the recording to flash so that it survives a power cut.

**Shipped settings:** 16 kHz, anti-alias filter on, int16, S = 1 · COM port at 2,000,000 baud, real time · win 480 / hop 320 / nfft 512 / 40 log-mel · recording in PSRAM, then `SAVE` to LittleFS.
**Key results:** 7,199 of 7,199 feature frames, 0 sequence gaps, 0 bad CRCs · 675 µs per frame (3.4% of the 20 ms budget; the starter took 1.86 s) · board vs NumPy ≤ 0.0002 dB · flash copy identical after unplugging.

The full write-up is in `team_27_module2_report.pdf` (source: `REPORT.md`). The data card is `data_card.md`. The original assignment brief is `ASSIGNMENT.md`.

## What is where

| Path | What it is |
|---|---|
| `doorbell_board_starter/` | Board sketch (`.ino`), fast `features.h`, `partitions.csv`, `TOOLS_SETTINGS.txt` |
| `team27_board_dataset.npz` | The dataset: board features, label, clip id, first_sample, straddle flag for every frame |
| `dsp.py` | Laptop maths: `quantise`, `pack`, `unpack`, `sqnr_db`, NumPy `features` |
| `board_link.py` | Serial link to the board (from the template; we added `spp`, `corrupt`, longer waits) |
| `team_audio.py`, `speech_pool.npz` | Team audio generator (from the template, unchanged) |
| `common.py` | Shared helpers: finding ports, connecting, saving results |
| `m1_pipe.py`, `m1_replot.py` | Mission 1: speed per port, baud, format and packet size |
| `m0_starter_baseline.py`, `m0b_starter_skip.py` | "Before" measurements on the unmodified starter firmware |
| `m2_sampling.py`, `m2_storage.py` | Mission 2: aliasing, SQNR; SRAM/PSRAM/flash and the power-cut test |
| `m3_board.py`, `m3b_com_limit.py`, `host_test/` | Mission 3: feature speed and accuracy on the board; laptop test of `features.h` |
| `m4_nothing_lost.py` | Mission 4: full run with every count checked, skip and corrupt tests, labelling |
| `m5_collect.py`, `m5_analysis.py` | Mission 5: laptop vs board for five settings, nearest-centroid classifier |
| `live_run.py` | The demo-video run: all seven required steps in one go |
| `results/`, `figs/` | Every measurement (JSON and logs) and every plot |
| `PREDICTIONS.md` | Predictions written before measuring |

## Run it

1. Flash the sketch with the Tools settings in `doorbell_board_starter/TOOLS_SETTINGS.txt`.
2. Install the Python packages:
   ```
   pip install numpy pyserial matplotlib
   ```
3. Run the demo:
   ```
   python live_run.py
   ```

Ports are found automatically on macOS. To choose them yourself, set the `COM_PORT` and `USB_PORT` environment variables.
