"""The equalizer's arithmetic on trial, before any of it is written in C++ (put aside on 23 December 2026 for the test
player and Monkey's Audio; page 06, section 13). It opens no device and makes no sound, and it has not been run
yet. It goes when the equalizer is built.

It measures how near a digital band comes to the curve it stands for. The usual way (the bilinear transform) squeezes a
band together near half the rate. Three others keep the poles of the true filter and choose the zeros so that the level is
right at 0 Hz, at half the rate and at the band's middle; they differ in the third condition. It also finds the gains with
which ten, fifteen or 31 sliders really meet the values they show.

    python native/audio/equalizer_trial.py
"""
from __future__ import annotations

import numpy as np

def q_of(width):
    return 1.0 / (2.0 * np.sinh(np.log(2.0) / 2.0 * width))

def proto(kind, gain, q):
    """Numerator and denominator in s / w0, highest power first."""
    a = 10.0 ** (gain / 40.0)
    if kind == "bell":
        return (1.0, a / q, 1.0), (1.0, 1.0 / (a * q), 1.0)
    r = np.sqrt(a)
    low = (a, a * r / q, a * a), (a, r / q, 1.0)
    if kind == "low":
        return low
    return (a * a, a * r / q, a), (1.0, r / q, a)  # high shelf

def power(poly, x):
    """|P(jx)|^2"""
    b2, b1, b0 = poly
    return (b0 - b2 * x * x) ** 2 + (b1 * x) ** 2

def analog(kind, gain, q, x):
    n, d = proto(kind, gain, q)
    return power(n, x) / power(d, x)

def poles(d, w0):
    """The analog poles taken to the unit circle: a1, a2 and the sums 1+a1+a2, 1-a1+a2."""
    c, b, e = d
    wn = w0 * np.sqrt(e / c)
    z = b / (2.0 * np.sqrt(e * c))
    r = np.exp(-z * wn)
    if z < 1.0:
        t = np.sqrt(1 - z * z) * wn
        a1 = -2.0 * r * np.cos(t)
        s0 = np.expm1(-z * wn) ** 2 + 4.0 * r * np.sin(t / 2.0) ** 2
    else:
        t = np.sqrt(z * z - 1) * wn
        a1 = -2.0 * r * np.cosh(t)
        s0 = np.expm1(-z * wn + t) * np.expm1(-z * wn - t)
    a2 = r * r
    return a1, a2, s0, 1.0 - a1 + a2

def finish(B0, B1, B2):
    B1 = max(B1, 0.0)
    w = 0.5 * (np.sqrt(B0) + np.sqrt(B1))
    b0 = 0.5 * (w + np.sqrt(max(w * w + B2, 0.0)))
    return b0, 0.5 * (np.sqrt(B0) - np.sqrt(B1)), -B2 / (4.0 * b0)

def design(kind, freq, gain, q, rate, way):
    n, d = proto(kind, gain, q)
    w0 = 2 * np.pi * freq / rate
    a1, a2, s0, s1 = poles(d, w0)
    A0, A1, A2 = s0 * s0, s1 * s1, -4.0 * a2
    def P(w):
        f1 = np.sin(w / 2) ** 2
        return A0 * (1 - f1) + A1 * f1 + 4 * A2 * f1 * (1 - f1)
    if way == "slope" and kind == "bell":
        f1 = np.sin(w0 / 2) ** 2
        f0 = 1 - f1
        G2 = 10.0 ** (gain / 10.0)
        R1 = P(w0) * G2
        R2 = (-A0 + A1 + 4 * (f0 - f1) * A2) * G2
        B0 = A0
        B2 = (R1 - R2 * f1 - B0) / (4 * f1 * f1)
        B1 = R2 + B0 + 4 * (f1 - f0) * B2
        return finish(B0, B1, B2) + (a1, a2)
    # three places: nothing, the end, one between
    wm = min(w0, 0.9 * np.pi) if way != "mid" else min(w0, 0.75 * np.pi)
    B0 = A0 * (n[2] / d[2]) ** 2
    B1 = A1 * analog(kind, gain, q, np.pi / w0)
    f1 = np.sin(wm / 2) ** 2
    B2 = (P(wm) * analog(kind, gain, q, wm / w0) - B0 * (1 - f1) - B1 * f1) / (4 * f1 * (1 - f1))
    return finish(B0, B1, B2) + (a1, a2)

def cookbook(kind, freq, gain, q, rate):
    """The usual way: the bilinear transform."""
    n, d = proto(kind, gain, q)
    k = 1.0 / np.tan(np.pi * freq / rate)
    def turn(p):
        return p[0] * k * k + p[1] * k + p[2], 2 * (p[2] - p[0] * k * k), p[0] * k * k - p[1] * k + p[2]
    b, a = turn(n), turn(d)
    return b[0] / a[0], b[1] / a[0], b[2] / a[0], a[1] / a[0], a[2] / a[0]

def response(c, freq, rate):
    z = np.exp(-2j * np.pi * freq / rate)
    return 20 * np.log10(np.abs((c[0] + c[1] * z + c[2] * z * z) / (1 + c[3] * z + c[4] * z * z)))

F = np.geomspace(20, 20000, 600)
print("largest error in dB up to 20 kHz, gains +-12 dB")
for rate in (44100, 48000, 96000, 192000, 768000):
    for kind in ("bell", "low", "high"):
        for width in ((0.33, 1.0, 2.0, 4.0) if kind == "bell" else (1.9, 4.0)):
            q = q_of(width)
            line = []
            for way in ("slope", "ends", "mid", "usual"):
                worst = (0, 0, 0)
                for freq in (20, 100, 1000, 4000, 8000, 12000, 16000, 20000):
                    for gain in (-12, 12):
                        c = cookbook(kind, freq, gain, q, rate) if way == "usual" else design(kind, freq, gain, q, rate, way)
                        want = 10 * np.log10(analog(kind, gain, q, F / freq))
                        err = np.abs(response(c, F, rate) - want)
                        k = int(np.argmax(np.nan_to_num(err, nan=99)))
                        if not err[k] <= worst[0]:
                            worst = (float(err[k]), freq, gain, int(F[k]))
                line.append(f"{way} {worst[0]:.3f} ({worst[1]} Hz {worst[2]:+d} at {worst[-1]})")
            print(f"{rate:7d} {kind:4s} {width:4.2f} oct  " + "  ".join(line))

print("\nsliders")
def solve(centres, target, q, rate, rounds=12):
    n = len(centres)
    unit = np.array([10 * np.log10(analog("bell", 6.0, q, centres / f)) / 6.0 for f in centres])  # [band][place]
    inverse = np.linalg.inv(unit.T)
    g = inverse @ target
    for i in range(rounds):
        total = sum(response(design("bell", f, x, q, rate, "slope"), centres, rate) if x else 0 for f, x in zip(centres, g))
        off = target - total
        if np.max(np.abs(off)) < 1e-4:
            break
        g = g + inverse @ off
    return g, i, float(np.max(np.abs(off)))

rng = np.random.default_rng(1)
for name, count, step, first in (("10", 10, 0.3, -5), ("15", 15, 0.2, -8), ("31", 31, 0.1, -17)):
    centres = 1000 * 10.0 ** (step * (first + np.arange(count)))
    fine = np.geomspace(centres[0], min(centres[-1], 20000), 2000)
    for factor in (0.8, 1.0, 1.2, 1.5, 2.0):
        width = step / 0.30103 * factor
        q = q_of(width)
        even = np.full(count, 12.0)
        g, i, off = solve(centres, even, q, 48000)
        got = sum(response(design("bell", f, x, q, 48000, "slope"), fine, 48000) for f, x in zip(centres, g))
        ripple = float(np.max(np.abs(got - 12)))
        worst_g, worst_off, over = 0.0, 0.0, 0.0
        for _ in range(60):
            t = rng.uniform(-12, 12, count)
            g2, i2, off2 = solve(centres, t, q, 48000)
            got = sum(response(design("bell", f, x, q, 48000, "slope"), fine, 48000) for f, x in zip(centres, g2))
            between = np.interp(np.log(fine), np.log(centres), t)
            at = np.clip(np.searchsorted(centres, fine) - 1, 0, count - 2)
            lo, hi = np.minimum(t[at], t[at + 1]), np.maximum(t[at], t[at + 1])
            over = max(over, float(np.max(np.maximum(got - hi, lo - got))))
            worst_g = max(worst_g, float(np.max(np.abs(g2))))
            worst_off = max(worst_off, off2)
        print(f"{name:>3s} width {width:.2f} oct: all at 12 ripple {ripple:.2f} dB (bands {g.min():.1f}..{g.max():.1f}); "
              f"random: off {worst_off:.4f}, beyond both neighbours {over:.2f} dB, band gains up to {worst_g:.1f}")

print("\nlow rates and bands near or beyond half the rate: largest error up to 0.45 of the rate")
for rate in (8000, 16000, 22050, 32000, 44100, 48000):
    f = np.geomspace(20, rate * 0.45, 500)
    for kind in ("bell", "low", "high"):
        line = []
        for freq in (0.35 * rate, 0.45 * rate, 0.5 * rate, 0.6 * rate, 0.9 * rate):
            for hold in (1.0, 0.95):
                worst = 0.0
                for gain in (-12, 12):
                    for width in (0.5, 2.0):
                        q = q_of(width)
                        n, d = proto(kind, gain, q)
                        w0 = min(2 * np.pi * freq / rate, hold * np.pi)
                        a1, a2, s0, s1 = poles(d, w0)
                        A0, A1, A2 = s0 * s0, s1 * s1, -4 * a2
                        true = lambda w: analog(kind, gain, q, w / (2 * np.pi * freq / rate))
                        wm = min(w0, 0.75 * np.pi)
                        f1 = np.sin(wm / 2) ** 2
                        P = A0 * (1 - f1) + A1 * f1 + 4 * A2 * f1 * (1 - f1)
                        B0, B1 = A0 * true(0.0), A1 * true(np.pi)
                        B2 = (P * true(wm) - B0 * (1 - f1) - B1 * f1) / (4 * f1 * (1 - f1))
                        c = finish(B0, B1, B2) + (a1, a2)
                        worst = max(worst, float(np.max(np.abs(response(c, f, rate) - 10 * np.log10(true(2 * np.pi * f / rate))))))
                line.append(f"{freq / rate:.2f}/{hold}: {worst:.2f}")
        print(f"{rate} {kind:4s} " + "  ".join(line))
