#!/usr/bin/env python3
"""合成一段无版权的测试鼓点，没有配乐时先用它跑通全片。声音全是现场算出来的，没有任何采样。

    python tools/test_beat.py --duration 15 --out assets/music.wav     [--bpm 96] [--seed 1]

小节数取整，所以时长正好、首尾能接上循环。结构：前奏 → 第一次引爆 → 换景 → 安静段 → 最重的一击 → 收尾。
"""
import argparse
import json
import os
import wave

import numpy as np

SR = 48000


def make(dur, bpm, seed=1):
    bars = max(4, round(dur * bpm / 240))
    beat = dur / bars / 4
    n, r = round(dur * SR), np.random.RandomState(seed)
    L, R = np.zeros(n), np.zeros(n)

    def put(s, t, g=1.0, pan=0.0):  # 超出片尾的部分接回开头，循环时听不出接缝
        i = (round(t * SR) + np.arange(len(s))) % n
        np.add.at(L, i, s * g * min(1, 1 - pan))
        np.add.at(R, i, s * g * min(1, 1 + pan))

    T = lambda d: np.arange(round(d * SR)) / SR
    env = lambda t, k, a=0.002: np.minimum(1, t / a) * np.exp(-t * k)

    def lowpass(x, hz):
        X = np.fft.rfft(x)
        f = np.fft.rfftfreq(len(x), 1 / SR)
        return np.fft.irfft(X / (1 + (f / hz) ** 4), len(x))

    def kick(d=0.45, deep=1.0):
        t = T(d)
        return np.sin(2 * np.pi * (46 * t + 105 / 26 * (1 - np.exp(-26 * t)))) * env(t, 8 / deep) + r.randn(len(t)) * env(t, 220) * 0.35

    def snare():
        t = T(0.3)
        q = r.randn(len(t))
        return (q - lowpass(q, 900)) * env(t, 20) * 0.55 + np.sin(2 * np.pi * 190 * t) * env(t, 26) * 0.6

    def hat(k=70):
        t = T(0.12)
        q = r.randn(len(t))
        return (q - lowpass(q, 6500)) * env(t, k, 0.001) * 0.5

    def boom():  # 最重的那一下：长低频 + 一大片噪声 + 金属声
        t = T(1.7)
        q = r.randn(len(t))
        s = np.sin(2 * np.pi * (38 * t + 120 / 16 * (1 - np.exp(-16 * t)))) * env(t, 2.6) * 1.15 + lowpass(q, 2600) * env(t, 5.0) * 0.8
        return s + sum(np.sin(2 * np.pi * f * t) * env(t, 5) * 0.07 for f in (523, 787, 1319, 1976))

    def riser(d):
        t = T(d)
        q = r.randn(len(t))
        k = (t / d) ** 2.2
        return (q - lowpass(q, 500 + 2500)) * k * 0.28 + np.sin(2 * np.pi * (180 * t + 260 * t**2 / d)) * k * 0.12

    def pluck(f, d=0.7):
        t = T(d)
        return sum(np.sin(2 * np.pi * f * h * t) * env(t, 4 + 3 * h, 0.004) / h**1.4 for h in (1, 2, 3, 4)) * 0.32

    def pad(fs, d):
        t = T(d)
        a = np.sin(np.pi * np.clip(t / d, 0, 1)) ** 0.7
        return sum(np.sin(2 * np.pi * f * q * t + i) for f in fs for i, q in enumerate((0.997, 1.003))) * a * 0.045

    q0 = max(2, round(bars * 0.5))  # 安静段：从正中间开始，占全片 1/6 左右
    q1 = max(q0 + 1, round(bars * 0.67))
    q1 = min(q1, bars - 1)
    scale, plan = [220 * 2 ** (k / 12) for k in (0, 3, 5, 7, 10, 12, 15, 17)], []
    for b in range(bars):
        t0, calm = b * beat * 4, q0 <= b < q1
        big = b == 1 or b == q1 or (b > 1 and not calm and b % 4 == 2 and b < bars - 1)
        for k in range(4):
            t = t0 + k * beat
            if b == 0:  # 前奏：越来越密
                put(kick(0.25), t, 0.32 + 0.06 * k)
                if k >= 2:
                    for j in range(2 if k == 2 else 4):
                        put(snare(), t + j * beat / (2 if k == 2 else 4), 0.18 + 0.05 * j)
            elif not calm:
                if k == 0:
                    put(boom() if big else kick(0.6, 1.4), t, 0.95 if big else 0.85)
                    plan.append((round(t, 3), 3 if big else 2))
                elif k == 2:
                    put(kick(), t, 0.55)
                if k in (1, 3):
                    put(snare(), t, 0.42)
                for j in range(2):
                    put(hat(), t + j * beat / 2, 0.22 if j else 0.14, 0.3)
            for j in range(2):  # 拨弦旋律，安静段里只剩它
                if r.rand() < (0.85 if calm else 0.55):
                    put(pluck(scale[r.randint(8)] * (1 if calm else 2)), t + j * beat / 2, 0.42 if calm else 0.28, r.uniform(-0.6, 0.6))
        root = [110, 98, 130.8, 87.3][b % 4]
        put(pad((root, root * 1.5, root * 2, root * 2.4), beat * 4.2), t0, 1.4 if calm else 1.0)
        if b + 1 in (1, q1):
            put(riser(beat * 4), t0, 0.8)
    x = np.stack([L, R], 1)
    x = np.tanh(x / np.percentile(np.abs(x), 99.9) * 0.95) * 0.76  # 留点余量，压成 AAC 不破音
    return x, {"bpm": round(60 / beat, 3), "bars": bars, "beat": round(beat, 4), "strong": plan, "quiet": [round(q0 * beat * 4, 3), round(q1 * beat * 4, 3)]}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--duration", type=float, default=15)
    p.add_argument("--bpm", type=float, default=96)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--out", default="assets/music.wav")
    p.add_argument("--truth", help="把每一记重鼓的准确时间另存一份（检查 beats.py 准不准用）")
    a = p.parse_args()
    x, info = make(a.duration, a.bpm, a.seed)
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with wave.open(a.out, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((x * 32767).astype("<i2").tobytes())
    if a.truth:
        json.dump(info, open(a.truth, "w"))
    print(f"{a.out}：{a.duration} 秒，{info['bars']} 小节，BPM {info['bpm']}。重鼓 {'、'.join(f'{t:.2f}' for t, k in info['strong'] if k == 3)} 秒；安静段 {info['quiet'][0]:.2f}–{info['quiet'][1]:.2f} 秒")
