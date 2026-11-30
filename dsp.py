"""
dsp.py -- the laptop's side of the signal maths (Team 27, Module 2)

Two jobs:
  1. quantise / pack / unpack : turn float audio into bytes and back
  2. features                 : the NumPy "reference" version of the board's log-mel pipeline
"""
import numpy as np

BITS = {"f32": 32, "i16": 16, "i8": 8}
DTYPE = {"f32": "<f4", "i16": "<i2", "i8": "i1"}


# ------------------------------------------------------------------ Mission 2
def quantise(x, bits, S=1.0):
    """Float audio -> signed integers. S is the input value that maps to the biggest code."""
    qmax = 2 ** (bits - 1) - 1                      # 32767 for int16, 127 for int8
    q = np.round(np.asarray(x, np.float64) / S * qmax)
    return np.clip(q, -qmax - 1, qmax).astype(np.int16 if bits == 16 else np.int8)


def dequantise(q, bits, S=1.0):
    return q.astype(np.float64) * S / (2 ** (bits - 1) - 1)


def pack(x, fmt, S=1.0):
    """Float audio -> the bytes that go over the wire (little-endian)."""
    if fmt == "f32":
        return np.asarray(x).astype("<f4").tobytes()
    return quantise(x, BITS[fmt], S).astype(DTYPE[fmt]).tobytes()


def unpack(payload, fmt, S=1.0):
    """Wire bytes -> float audio, exactly as the board rebuilds it."""
    raw = np.frombuffer(payload, DTYPE[fmt])
    if fmt == "f32":
        return raw.astype(np.float64)
    return dequantise(raw, BITS[fmt], S)


def sqnr_db(x, xhat):
    """Signal-to-quantisation-noise ratio: signal power over error power, in dB."""
    x = np.asarray(x, np.float64)
    err = np.mean((x - xhat) ** 2)
    return np.inf if err == 0 else 10 * np.log10(np.mean(x ** 2) / err)


# ------------------------------------------------------------------ Mission 3
def hz2mel(f):
    return 2595.0 * np.log10(1.0 + f / 700.0)


def mel2hz(m):
    return 700.0 * (10.0 ** (m / 2595.0) - 1.0)


def mel_filterbank(fs, nfft, mels):
    """(mels x (nfft/2+1)) matrix of triangles, edges evenly spaced in mel from 20 Hz to fs/2."""
    edges = mel2hz(np.linspace(hz2mel(20.0), hz2mel(fs / 2.0), mels + 2))
    f = np.arange(nfft // 2 + 1) * fs / nfft        # frequency of each FFT bin
    lo, ce, hi = edges[:-2, None], edges[1:-1, None], edges[2:, None]
    return np.maximum(0.0, np.minimum((f - lo) / (ce - lo), (hi - f) / (hi - ce)))


def dct_matrix(mfcc, mels):
    """First `mfcc` rows of the orthonormal DCT-II."""
    q = np.arange(mfcc)[:, None]
    m = np.arange(mels)[None, :]
    d = np.sqrt(2.0 / mels) * np.cos(np.pi * q * (2 * m + 1) / (2.0 * mels))
    d[0] /= np.sqrt(2.0)
    return d


def n_frames(n_samples, win, hop):
    return 0 if n_samples < win else 1 + (n_samples - win) // hop


def features(x, fs=16000, win=480, hop=320, nfft=512, mels=40, mfcc=0):
    """frame -> Hann -> zero-pad -> |FFT|^2/nfft -> mel triangles -> 10 log10 -> optional DCT."""
    x = np.asarray(x, np.float64)
    count = n_frames(len(x), win, hop)
    if count == 0:
        return np.zeros((0, mfcc or mels))
    idx = np.arange(win)[None, :] + hop * np.arange(count)[:, None]
    frames = x[idx] * np.hanning(win)
    power = np.abs(np.fft.rfft(frames, n=nfft)) ** 2 / nfft
    # einsum instead of "@": same sum, but avoids false warnings from macOS Accelerate
    bands = np.einsum("fk,mk->fm", power, mel_filterbank(fs, nfft, mels))
    logmel = 10.0 * np.log10(np.maximum(bands, 1e-10))
    return np.einsum("fm,qm->fq", logmel, dct_matrix(mfcc, mels)) if mfcc else logmel
