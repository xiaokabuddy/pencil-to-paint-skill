#!/usr/bin/env python3
"""拆参考视频：切点、鼓点、颜色怎么变、每段一张准确的关键帧。只学节奏和结构，不照搬画面。

    python tools/breakdown.py 参考.mp4 [--out out/ref]        写 breakdown.md / breakdown.json / sheet.jpg
"""
import argparse
import json
import os
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from beats import analyse
from media import SR, frames, grab, info, sheet, sound


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("video")
    p.add_argument("--out", default="out/ref")
    p.add_argument("--max", type=int, default=40, help="最多几张关键帧")
    a = p.parse_args()
    q = info(a.video)
    if not q["video"]:
        raise SystemExit("这个文件里没有画面")
    with ThreadPoolExecutor(2) as ex:
        w, h = (72, 128) if q["height"] >= q["width"] else (128, 72)
        fv = ex.submit(frames, a.video, w, h)
        fa = ex.submit(sound, a.video) if q["audio"] else None
        V, x = fv.result(), fa.result() if fa else None
    n, fps = len(V), q["fps"]
    d = np.array([0.0] + [float(np.abs(V[i].astype(np.int16) - V[i - 1]).mean() / 255) for i in range(1, n)])
    sat = ((V.max(3).astype(int) - V.min(3)) > 56).mean((1, 2))
    # 切点：这一帧的变化比前后半秒的平时水平大得多
    cuts, k = [0], max(3, round(fps * 0.5))
    for i in range(1, n):
        near = np.r_[d[max(1, i - k) : i], d[i + 1 : i + k]]
        if len(near) and d[i] > 0.09 and d[i] > 2.6 * np.median(near) + 0.02 and i - cuts[-1] > fps * 0.2:
            cuts.append(i)
    B = None
    if x is not None and len(x) > SR * 2:
        try:
            B = analyse(x, len(x) / SR)
        except SystemExit:
            pass
    ends, S = cuts[1:] + [n], []
    for a0, b0 in zip(cuts, ends):
        t = a0 / fps
        near = min((h for h in B["hits"] if h["level"] >= 2), key=lambda h: abs(h["t"] - t), default=None) if B else None
        off = round((t - near["t"]) * 1000) if near and abs(near["t"] - t) < 0.25 and a0 else None
        c0, c1 = float(sat[a0 : a0 + 3].mean()), float(sat[max(a0, b0 - 3) : b0].mean())
        S.append({"from": round(t, 3), "to": round(b0 / fps, 3), "color": [round(c0, 2), round(c1, 2)], "motion": round(float(d[a0 + 1 : b0].mean()) if b0 > a0 + 1 else 0, 3), "drum_ms": off})
    # 0.4 秒内彩色面积涨了三成以上：颜色在这里炸开
    g, burst = round(fps * 0.4), []
    for i in range(n - g):
        if sat[i + g] - sat[i] > 0.30 and (not burst or i / fps - burst[-1] > 0.8):
            burst.append(round((i + int(np.argmax(np.diff(sat[i : i + g + 1])))) / fps, 2))
    os.makedirs(a.out, exist_ok=True)
    pick = sorted({min(n - 1, c + min(round(fps * 0.25), max(0, (e - c) // 2))) for c, e in zip(cuts, ends)} | {min(n - 1, round((b + 0.15) * fps)) for b in burst})
    if len(pick) < 12:  # 一镜到底的片子没几个切点，补上均匀的
        pick = sorted(set(pick) | set(np.linspace(0, n - 1, 12).astype(int).tolist()))
    pick = [pick[i] for i in np.linspace(0, len(pick) - 1, min(a.max, len(pick))).astype(int)]
    sheet(grab(a.video, pick, 300 if h > w else 480), [f"{i / fps:.2f}s" for i in pick], os.path.join(a.out, "sheet.jpg"), 8 if h > w else 5)
    on = [s["drum_ms"] for s in S[1:]]
    L = [f"# 参考拆解：{os.path.basename(a.video)}", "", f"{q['width']}×{q['height']}，{fps:g} 帧/秒，{n / fps:.2f} 秒，{len(cuts)} 段（{len(cuts) - 1} 个硬切）"]
    if B:
        L += [f"BPM {B['bpm']}，一小节 {B['beat'] * 4:.2f} 秒；安静段 " + ("、".join(f"{u}–{v}" for u, v in B["quiet"]) or "没有"), f"切点落在鼓上的：{sum(o is not None and abs(o) <= 70 for o in on)}/{len(on)}" if on else "没有硬切，是一镜到底或者软转场"]
    L += ["颜色炸开的时刻：" + ("、".join(f"{t:.2f}" for t in burst) or "没有"), "", "| 段 | 秒 | 彩色面积 头→尾 | 画面动得多厉害 | 切点离鼓 |", "|---|---|---|---|---|"]
    L += [f"| {i + 1} | {s['from']:.2f}–{s['to']:.2f} | {s['color'][0] * 100:.0f}% → {s['color'][1] * 100:.0f}% | {s['motion'] * 100:.1f} | {'' if s['drum_ms'] is None else format(s['drum_ms'], '+d') + ' 毫秒'} |" for i, s in enumerate(S)]
    L += ["", "关键帧总览：sheet.jpg（按帧号抽的，时间准）。画面内容、道具、运镜要自己看图补上。"]
    open(os.path.join(a.out, "breakdown.md"), "w", encoding="utf8").write("\n".join(L) + "\n")
    json.dump({"file": os.path.basename(a.video), "duration": n / fps, "fps": fps, "shots": S, "bursts": burst, "beats": B}, open(os.path.join(a.out, "breakdown.json"), "w"), ensure_ascii=False, indent=1)
    print("\n".join(L))


if __name__ == "__main__":
    main()
