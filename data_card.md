# Data card: `team27_board_dataset.npz`

**What it is.** These are log-mel features computed **on the ESP32-S3 board** from Team 27's 144 one-second audio clips, streamed from the laptop in real time. There is one row per 30 ms frame, with a new frame every 20 ms.

**Source.** `team_audio.py`, team 27. The words come from a speech synthesiser (`speech_pool.npz`, many voices and accents), so they sound robotic. Each clip is mixed with team 27's simulated room: noise of 0.0048 RMS, **50 Hz mains hum**, and a **6,305 Hz regulator whine** (amplitude 0.044). There are 24 clips each of `on`, `off`, `stop`, `go`, `_unknown` (other words) and `_silence`.

**Stream settings.**
- Audio: 16 kHz, anti-alias filter on, int16, S = 1, 320 samples per packet
- Link: COM port (CH343) at 2,000,000 baud, `speed=1` (real time)
- Features: win 480 (Hann), hop 320, nfft 512, 40 HTK mel bands from 20 Hz to 8 kHz, 10·log10 with a 1e-10 floor
- Firmware: our `doorbell_board_starter.ino` plus the fast `features.h`

**Fields.**

| Field | Meaning |
|---|---|
| `features` | (7199, 40) float32, dB |
| `label` | class name, or `_straddle` |
| `label_idx` | 0–5, or −1 for straddling frames |
| `clip_id` | clip of the frame's first sample |
| `first_sample` | as counted by the board |
| `frame_number` | `first_sample / 320` |
| `straddle` | true if the frame crosses two clips |
| `compute_us` | board time per frame |
| `classes`, `settings` | the class list and the stream settings |

**Frames per class.** 1,176 each for all six classes (49 per clip × 24 clips), plus **143 straddling frames**. Straddling frames are kept in the file but flagged, and should be left out of training: each mixes the end of one clip with the start of the next.

**What was lost, and how we know.** Nothing:
- **Packets:** 7,200 sent and 7,200 data frames accepted by the board, plus END; 0 sequence gaps, 0 bad CRCs, 0 duplicates, 0 UART errors.
- **Samples:** 2,304,000 of 2,304,000.
- **Features:** 7,199 of 7,199 returned, with 0 bad CRCs on the way back.
- **Stored recording:** its CRC on the board equals the laptop's.
- **Do the counters work?** We proved it on the same firmware. Deliberately skipping packets 10, 11 and 200, skipping packet 0, and corrupting packet 50 were each caught exactly, and only the frames touching the lost packets disappeared.
- **Accuracy:** the board's features equal a NumPy computation on the same int16 samples within 0.0002 dB, and the original float audio within 0.16 dB (mean 0.007 dB).

**Known problems.**
- **Labels belong to clips, not frames.** In an `on` clip, most of the 49 frames are background noise before and after the word, which lasts at most 0.9 s and is often much shorter. A frame-level classifier will confuse these with `_silence`.
- **The room tones are always present.** The hum (bands 0–1) and the whine (bands 36–37) are in every frame, including silence. A model could learn the room instead of the words, and the whine's frequency is specific to team 27.
- **The top band (7–8 kHz) is almost empty** because of the anti-alias filter, so its values are mostly noise.
- **The data set is small and synthetic:** 24 clips per class, voices from a speech synthesiser, one simulated room.
- **Frames are not independent.** Frames overlap by 10 ms and 49 come from each clip, so any train/test split must be made **by clip**, never by frame.

**Do not use it for:**
- recognising real people's speech or real doorbell audio (synthetic voices, one artificial room)
- speaker identification
- judging any microphone, ADC or real acoustic chain
- any security decision, such as unlocking a door by voice
- comparing with another team's data (different speakers and room)
