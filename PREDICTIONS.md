# Predictions (drafted by Claude, the LLM, BEFORE any board measurement)

Written: 2026-11-28 17:57 IST. No data had been streamed to the board at this point.
Team members: if you have your own guesses, add them in a separate column. Do not edit these.

## Mission 1: the pipe
README asks to record an LLM's answer to "how many bytes per second can you send to an ESP32-S3 over USB?"
LLM answer: the bus is USB full speed (12 Mbit/s, theory about 1.2 MB/s for bulk data). With the built-in
USB serial and the Arduino core I expect roughly 300-800 KB/s. My single-number guess: 500,000 B/s.

Audio at 16 kHz (payload only): f32 64,000 B/s; i16 32,000 B/s; i8 16,000 B/s.
With 13 bytes of framing per 320-sample packet: f32 64,650; i16 32,650; i8 16,650 B/s.
8 kHz with framing: i16 16,325; i8 8,325 B/s.
UART carries baud/10 bytes per second. Useful i16 audio after framing (x 640/653):
115200 -> about 11,290 B/s; 921600 -> about 90,300 B/s; 2000000 -> about 196,000 B/s.
USB port: the baud setting will make no difference; about 500,000 B/s.
Real time: at 115200 only 8 kHz i8 fits. At 921600 and above, and on USB, all five formats fit.
Packet size, share of the link that is audio (i16): 8 samples 55%; 64: 91%; 320: 98.0%; 1024: 99.4%.
Features sent back (40 floats, hop 20 ms): (13 + 8 + 160) x 50 = 9,050 B/s.

## Mission 2
All 144 clips at 16 kHz i16 = 4,608,000 bytes. This will not fit in internal SRAM
(guess: largest single block 200-300 KB, about 6-9 s). It fits in 8 MB PSRAM once PSRAM = OPI.
It will not fit in the default flash file system (about 1.4 MB). PSRAM contents will not survive unplugging.

## Mission 3
README asks to record an LLM's answer to "how long does a 512-point FFT take on an ESP32-S3?"
LLM answer: roughly 0.1 ms with the optimised ESP-DSP library; a plain radix-2 float FFT in C about 0.3-0.6 ms.
Starter code: 257 bins x 480 samples x 2 = 246,720 cosf/sinf calls per frame. At 1-2 us each this is
about 250-500 ms per frame against a 20 ms budget. So it will be far too slow.
After the fix (radix-2 FFT + precomputed tables + skipping zero mel weights): under 2 ms per frame.

## Mission 4
144 s of 16 kHz = 2,304,000 samples = 7,200 packets of 320 samples (plus 1 END frame).
Feature frames: 1 + (2,304,000 - 480) // 320 = 7,199.
Skipping packets 10, 11 and 200: 960 samples missing. In the unmodified starter every later first_sample
is too small by 960, so labels shift. Also, reading the code: the starter cannot count the loss of packet 0.

## Mission 5
int16 board features will match laptop features closely (typically well under 0.1 dB, apart from
filter or quantisation differences). int8 with S = 1 will differ by several dB in quiet bands.
8 kHz without the filter will differ most near the alias of the whine.
