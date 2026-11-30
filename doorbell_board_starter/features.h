// features.h -- the board's feature pipeline (Module 2), Team 27 fast version
//   frame -> Hann (symmetric, numpy.hanning) -> zero-pad to nfft -> |FFT|^2 / nfft
//   -> HTK mel triangles, 20 Hz .. fs/2 -> 10*log10(max(m,1e-10)) -> optional DCT-II (ortho)
// Pure C++, no Arduino calls, so it also compiles on a laptop for testing.
//
// What changed from the starter (the maths is the same, only the work is smaller):
//   1. DFT (about N*N steps) replaced by a radix-2 FFT (about N*log2(N) steps).
//   2. No cosf/sinf while running: the "twiddle factors" are computed once in begin().
//   3. Each mel triangle is mostly zeros, so we only loop over its non-zero bins.
#pragma once
#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#ifdef ESP_PLATFORM
#include "esp_heap_caps.h"
#endif

struct FeatCfg {
  int fs = 16000, win = 480, hop = 320, nfft = 512, mels = 40, mfcc = 0;
};

class FeaturePipeline {
 public:
  FeatCfg c;
  bool ok = false;

  bool begin(const FeatCfg &cfg) {
    end();
    c = cfg;
    if (c.nfft < 16 || c.nfft > 2048 || (c.nfft & (c.nfft - 1)) || c.win > c.nfft || c.win < 2 ||
        c.hop < 1 || c.mels < 1 || c.mels > 128 || c.mfcc < 0 || c.mfcc > c.mels) return false;
    nb = c.nfft / 2 + 1;
    window = alloc(c.win); re = alloc(c.nfft); im = alloc(c.nfft); pw = alloc(nb);
    twr = alloc(c.nfft / 2); twi = alloc(c.nfft / 2);
    rev = (uint16_t *)alloc(c.nfft);   // float-sized slots; only 2 bytes of each used
    melw = alloc((size_t)c.mels * nb); melv = alloc(c.mels);
    k0 = (int *)alloc(c.mels); k1 = (int *)alloc(c.mels);   // int and float are both 4 bytes
    if (c.mfcc) dct = alloc((size_t)c.mfcc * c.mels);
    if (!window || !re || !im || !pw || !twr || !twi || !rev || !melw || !melv || !k0 || !k1 ||
        (c.mfcc && !dct)) { end(); return false; }

    for (int n = 0; n < c.win; n++) window[n] = (float)(0.5 - 0.5 * cos(2.0 * M_PI * n / (c.win - 1)));

    // twiddle factors e^(-j 2 pi k / N), computed once in double precision
    for (int k = 0; k < c.nfft / 2; k++) {
      twr[k] = (float)cos(2.0 * M_PI * k / c.nfft);
      twi[k] = (float)(-sin(2.0 * M_PI * k / c.nfft));
    }
    // bit-reversed index table: the order a radix-2 FFT wants its input in
    int bits = 0; while ((1 << bits) < c.nfft) bits++;
    for (int i = 0; i < c.nfft; i++) {
      int r = 0; for (int b = 0; b < bits; b++) if (i & (1 << b)) r |= 1 << (bits - 1 - b);
      rev[i] = (uint16_t)r;
    }

    // HTK mel filterbank; remember the first and last non-zero bin of every triangle
    auto hz2mel = [](double f) { return 2595.0 * log10(1.0 + f / 700.0); };
    auto mel2hz = [](double m) { return 700.0 * (pow(10.0, m / 2595.0) - 1.0); };
    double m0 = hz2mel(20.0), m1 = hz2mel(c.fs / 2.0);
    double *edge = (double *)malloc(sizeof(double) * (c.mels + 2));
    if (!edge) { end(); return false; }
    for (int i = 0; i < c.mels + 2; i++) edge[i] = mel2hz(m0 + (m1 - m0) * i / (c.mels + 1));
    for (int m = 0; m < c.mels; m++) {
      k0[m] = 0; k1[m] = 0; bool any = false;
      for (int k = 0; k < nb; k++) {
        double f = (double)k * c.fs / c.nfft, lo = edge[m], ce = edge[m + 1], hi = edge[m + 2], w = 0;
        if (f > lo && f <= ce) w = (f - lo) / (ce - lo);
        else if (f > ce && f < hi) w = (hi - f) / (hi - ce);
        melw[(size_t)m * nb + k] = (float)w;
        if (w > 0) { if (!any) { k0[m] = k; any = true; } k1[m] = k + 1; }
      }
    }
    free(edge);
    for (int q = 0; q < c.mfcc; q++)
      for (int m = 0; m < c.mels; m++)
        dct[(size_t)q * c.mels + m] = (float)((q == 0 ? sqrt(1.0 / c.mels) : sqrt(2.0 / c.mels)) *
                                              cos(M_PI * q * (2 * m + 1) / (2.0 * c.mels)));
    ok = true;
    return true;
  }

  int outSize() const { return c.mfcc ? c.mfcc : c.mels; }

  // frame: c.win float samples (already dequantised). out: outSize() floats.
  void compute(const float *frame, float *out) {
    // window, zero-pad, and place each sample at its bit-reversed position
    for (int n = 0; n < c.nfft; n++) {
      re[rev[n]] = n < c.win ? frame[n] * window[n] : 0.0f;
      im[n] = 0.0f;
    }
    fft();
    const float inv = 1.0f / c.nfft;
    for (int k = 0; k < nb; k++) pw[k] = (re[k] * re[k] + im[k] * im[k]) * inv;
    for (int m = 0; m < c.mels; m++) {
      const float *w = melw + (size_t)m * nb; float s = 0;
      for (int k = k0[m]; k < k1[m]; k++) s += w[k] * pw[k];
      melv[m] = 10.0f * log10f(s > 1e-10f ? s : 1e-10f);
    }
    if (!c.mfcc) { memcpy(out, melv, sizeof(float) * c.mels); return; }
    for (int q = 0; q < c.mfcc; q++) {
      const float *d = dct + (size_t)q * c.mels; float s = 0;
      for (int m = 0; m < c.mels; m++) s += d[m] * melv[m];
      out[q] = s;
    }
  }

  void end() {
    float **ps[] = {&window, &re, &im, &pw, &twr, &twi, &melw, &melv, &dct};
    for (auto p : ps) { free(*p); *p = nullptr; }
    free(rev); rev = nullptr; free(k0); k0 = nullptr; free(k1); k1 = nullptr;
    ok = false;
  }
  ~FeaturePipeline() { end(); }

 private:
  int nb = 0;
  float *window = nullptr, *re = nullptr, *im = nullptr, *pw = nullptr, *twr = nullptr,
        *twi = nullptr, *melw = nullptr, *melv = nullptr, *dct = nullptr;
  uint16_t *rev = nullptr;
  int *k0 = nullptr, *k1 = nullptr;

  // On the board, keep the tables in fast internal RAM. With PSRAM enabled, a plain malloc() of
  // more than a few KB (the 41 KB mel table) may land in the slower external PSRAM.
  static float *alloc(size_t n) {
#ifdef ESP_PLATFORM
    return (float *)heap_caps_malloc(sizeof(float) * n, MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
#else
    return (float *)malloc(sizeof(float) * n);
#endif
  }

  // Iterative radix-2 decimation-in-time FFT. Input is already in bit-reversed order.
  // Stage by stage, pairs of small DFTs (length len/2) are joined into DFTs of length len.
  // Each join is a "butterfly": a' = a + W*b,  b' = a - W*b.
  void fft() {
    for (int len = 2; len <= c.nfft; len <<= 1) {
      int half = len >> 1, step = c.nfft / len;
      for (int start = 0; start < c.nfft; start += len) {
        for (int j = 0; j < half; j++) {
          float wr = twr[j * step], wi = twi[j * step];
          int a = start + j, b = a + half;
          float tr = re[b] * wr - im[b] * wi;
          float ti = re[b] * wi + im[b] * wr;
          re[b] = re[a] - tr; im[b] = im[a] - ti;
          re[a] += tr;        im[a] += ti;
        }
      }
    }
  }
};
