#!/usr/bin/env python3
"""听配乐：BPM、每一记鼓的时间和轻重、安静段、最适合引爆的地方。

    python tools/beats.py assets/music.wav                      打印表格，写 beats.json
    python tools/beats.py 歌.mp3 --suggest 30                    在长歌里挑 3 段适合做 30 秒的
    python tools/beats.py 歌.mp3 --clip 41.2 30 --out assets/music.wav   裁出这一段（从整小节开始，首尾修平）
"""
import argparse
import json
import math
import os

import numpy as np
from scipy.ndimage import maximum_filter1d, median_filter, uniform_filter1d
from scipy.signal import find_peaks

from media import SR, ff, info, onset, sound

NAME = {3: "重", 2: "中", 1: "轻"}


def tempo(env, dt):
    """BPM 和第一拍的位置：先用自相关粗找，再把一把梳子对上去细调"""
    e = env - env.mean()
    f = np.fft.rfft(e, 2 * len(e))
    ac = np.fft.irfft(f * np.conj(f))[: len(e)]
    ac /= ac[0] + 1e-9
    bpm = np.arange(60, 190, 0.25)
    lag = 60 / bpm / dt
    at = lambda x: np.interp(x, np.arange(len(ac)), ac)
    score = (at(lag) + 0.5 * at(lag * 2) + 0.25 * at(lag * 4)) * np.exp(-0.5 * (np.log2(bpm / 112) / 0.75) ** 2)
    b0 = bpm[np.argmax(score)]
    best, wide = (-1, b0, 0), maximum_filter1d(env, 5)
    for step, span in ((0.1, 2.0), (0.01, 0.12)):
        c = best[1]
        for b in np.arange(c - span, c + span + 1e-9, step):
            P = 60 / b / dt
            k = np.arange(int((len(env) - 1) / P))
            if len(k) < 2:
                continue
            ph = np.arange(0, P, 1.0)
            s = wide[np.minimum((ph[:, None] + k[None] * P).astype(int), len(env) - 1)].mean(1)
            i = int(np.argmax(uniform_filter1d(s, 3, mode="wrap")))
            if s[i] > best[0] + 1e-6:
                best = (float(s[i]), float(b), float(ph[i] * dt))
    return round(best[1], 2), best[2]


def analyse(x, dur):
    t, o = onset(x)
    dt = t[1] - t[0]
    for k in o:
        o[k] = o[k][: int(dur / dt) + 1]
    t = t[: len(o["low"])]
    env = 1.0 * o["low"] + 0.8 * o["mid"] + 0.35 * o["high"]
    bpm, first = tempo(env, dt)
    beat = 60 / bpm
    base = median_filter(env, int(0.6 / dt) | 1)
    pk, _ = find_peaks(env - base, height=0.22, distance=int(0.09 / dt))
    if not len(pk):
        raise SystemExit("这段音乐里听不出鼓点（太平缓）。换一首节奏清楚的，或者先用 test_beat.py 的合成鼓点")
    win = int(0.03 / dt)
    top = lambda b, i: float(o[b][max(0, i - win) : i + win + 1].max())
    LAG = 0.007  # 分析窗口带来的固定滞后，用已知时间的合成鼓点量出来的
    H = [{"t": round(max(0.0, float(t[i]) - LAG), 3), "low": round(top("low", i), 2), "mid": round(top("mid", i), 2), "high": round(top("high", i), 2)} for i in pk]
    # BPM 再精修：拿落在拍子上的鼓做一次直线拟合
    beat, T = 60 / bpm, np.array([h["t"] for h in H])
    for _ in range(4):
        k = np.round((T - first) / beat)
        ok = np.abs(T - first - k * beat) < 0.06
        if ok.sum() < 6 or np.ptp(k[ok]) < 6:
            break
        beat, first = np.polyfit(k[ok], T[ok], 1)
    bpm, first = round(60 / beat, 2), float(first % beat)
    # 响度：每一记鼓后面半秒有多响
    pw = np.r_[0, np.cumsum(x.astype(np.float64) ** 2)]
    rms = lambda a, b: math.sqrt(max(1e-12, (pw[min(len(x), int(b * SR))] - pw[max(0, int(a * SR))]) / max(1, int(b * SR) - int(a * SR))))
    body = np.array([rms(h["t"], h["t"] + 0.5) for h in H])
    body /= np.percentile(body, 97)
    raw = np.array([1.0 * min(h["low"], 1.3) + 0.6 * min(h["mid"], 1.3) + 0.15 * min(h["high"], 1.3) for h in H]) * (0.35 + 0.65 * np.minimum(body, 1.15))
    raw /= np.percentile(raw, 98)
    # 安静段：连着一小节以上没有鼓；或者将近两小节只有轻鼓（没有重鼓，中鼓也不到平时的一半）
    solid = [h["t"] for h, r in zip(H, raw) if r > 0.12 and (h["low"] > 0.3 or (h["mid"] > 0.3 and h["high"] > 0.4))]
    heavy = [h["t"] for h, r in zip(H, raw) if r > 0.72 and h["low"] > 0.35]
    firm = np.array([h["t"] for h, r in zip(H, raw) if r > 0.3 and h["low"] > 0.3])
    usual = len(firm) / dur
    span = []
    for T, gap, need in ((solid, 4.4 * beat, 9), (heavy, 7.6 * beat, 0.5 * usual)):
        T = [0.0] + T + [dur]
        for a, b in zip(T, T[1:]):
            a = a + beat if a else 0.0
            f = firm[(firm > a) & (firm < b - 0.05)]
            if b - a >= max(1.6, gap) - beat and len(f) / (b - a) <= need:
                if len(f) and f.max() < a + 0.45 * (b - a):  # 只有开头还剩几下鼓，从最后一下之后算起
                    a = float(f.max()) + beat
                span.append([a, b])
    quiet = []
    for a, b in sorted(span):
        if quiet and a <= quiet[-1][1]:
            quiet[-1][1] = max(quiet[-1][1], b)
        else:
            quiet.append([a, b])
    bar = 4 * beat  # 前一记重鼓的余劲算到那个小节结束；结束安静的那一记就是小节头，从它往回数整小节
    quiet = [[b - max(1, math.floor((b - a) / bar + 0.05)) * bar if a > 0 and any(abs(b - h) < 0.03 for h in heavy) and b - a >= bar else a, b] for a, b in quiet]
    quiet = [[round(a, 2), round(b, 2)] for a, b in quiet]
    for h, r in zip(H, raw):  # 引爆分：这一下本身多重 + 比前面响多少 + 是不是安静了一阵之后的第一下
        jump = 20 * math.log10(rms(h["t"], h["t"] + 1.2) / rms(h["t"] - 1.2, h["t"] - 0.05)) if h["t"] > 0.4 else 0
        drop = any(abs(b - h["t"]) < 0.02 for _, b in quiet)
        h["score"] = round(float(min(r, 1.2) + 0.35 * np.clip(jump / 10, 0, 1) + 0.3 * drop), 2)
        h["level"] = 3 if r > 0.72 and h["low"] > 0.35 else 2 if r > 0.38 else 1
        h["beat"] = round(float((h["t"] - first) / beat), 2)
    # 推荐引爆点：分高、彼此至少隔 1.2 秒
    boom = []
    for h in sorted(H, key=lambda h: -h["score"]):
        if h["level"] >= 2 and all(abs(h["t"] - b) > 1.2 for b in boom):
            boom.append(h["t"])
    boom = sorted(boom[: max(3, round(dur / 5))])
    return {"duration": round(dur, 3), "bpm": bpm, "beat": round(beat, 4), "first_beat": round(first, 3), "hits": H, "quiet": quiet, "booms": boom}


def report(d):
    print(f"时长 {d['duration']} 秒，BPM {d['bpm']}（一拍 {d['beat']:.3f} 秒，一小节 {d['beat'] * 4:.3f} 秒），第一拍在 {d['first_beat']} 秒")
    print("听起来快一倍或慢一倍都正常：也可以当成", round(d["bpm"] / 2, 1), "或", round(d["bpm"] * 2, 1))
    print("安静段：" + ("、".join(f"{a}–{b}" for a, b in d["quiet"]) or "没有"))
    print("推荐引爆点（重、而且前后落差大）：" + "、".join(f"{t:.2f}" for t in d["booms"]) + "\n")
    print("| 秒 | 第几拍 | 轻重 | 低频 | 中频 | 高频 | |\n|---|---|---|---|---|---|---|")
    few = [h for h in d["hits"] if h["level"] >= 2]
    for h in few[:60]:
        print(f"| {h['t']:.3f} | {h['beat']:+.2f} | {NAME[h['level']]} | {h['low']:.2f} | {h['mid']:.2f} | {h['high']:.2f} | {'★' if h['t'] in d['booms'] else ''} |")
    print(f"\n另有 {len(d['hits']) - len(few[:60])} 记没列出来（轻的），都在 json 里")


def suggest(d, x, want):
    """在长歌里挑几段：前 1.5–4 秒内有一记引爆，中间有起伏，从整小节开始"""
    bar, dur = d["beat"] * 4, d["duration"]
    n = max(1, round(want / bar))
    L, out = n * bar, []
    for k in range(int((dur - L - d["first_beat"]) / bar) + 1):
        a = d["first_beat"] + k * bar
        w = [h for h in d["hits"] if a <= h["t"] < a + L and h["level"] >= 2]
        early = max([h["score"] for h in w if 1.2 <= h["t"] - a <= 4.0], default=0)
        qs = sum(max(0, min(q[1], a + L) - max(q[0], a)) for q in d["quiet"])
        out.append((early * 2 + sum(sorted((h["score"] for h in w), reverse=True)[:6]) / 6 + min(qs, L * 0.25) / L * 2, a))
    pick = []
    for s, a in sorted(out, reverse=True):
        if all(abs(a - b) > L * 0.4 for _, b in pick):
            pick.append((s, a))
        if len(pick) == 3:
            break
    if not pick:
        raise SystemExit("这首歌不够长")
    print(f"一小节 {bar:.3f} 秒，{n} 小节 = {L:.2f} 秒。推荐：")
    for s, a in pick:
        b = [t for t in d["booms"] if a <= t < a + L] or [h["t"] for h in d["hits"] if a <= h["t"] < a + L and h["level"] == 3][:4]
        print(f"  从 {a:.2f} 秒开始（引爆点在片子的 {'、'.join(f'{t - a:.2f}' for t in b[:8])} 秒）  →  --clip {a:.2f} {L:.2f}")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("audio")
    p.add_argument("--json", default=None, help="结果写到哪，默认音乐旁边的 beats.json")
    p.add_argument("--suggest", type=float)
    p.add_argument("--clip", type=float, nargs=2, metavar=("起点", "长度"))
    p.add_argument("--out", default="assets/music.wav")
    a = p.parse_args()
    if a.clip:
        s, L = a.clip
        ff("-ss", s, "-t", L, "-i", a.audio, "-vn", "-af", f"afade=t=in:d=0.01,afade=t=out:st={L - 0.04}:d=0.04", "-ar", 48000, "-c:a", "pcm_s16le", a.out)
        a.audio = a.out
        print(f"裁好了：{a.out}（{L} 秒）。project.js 里 duration 写 {L}，audio 写 '{a.out}'\n")
    q = info(a.audio)
    if not q["audio"]:
        raise SystemExit("这个文件里没有声音")
    x = sound(a.audio)
    d = analyse(x, len(x) / SR)
    if a.suggest:
        suggest(d, x, a.suggest)
    else:
        report(d)
        out = a.json or os.path.join(os.path.dirname(os.path.abspath(a.audio)), "beats.json")
        json.dump({"file": os.path.basename(a.audio), **d}, open(out, "w"), ensure_ascii=False, indent=1)
        print("写好了 " + os.path.relpath(out))
