#!/usr/bin/env python3
"""成片体检：帧数、声音、黑帧、定格、鼓点对齐、闪烁、首尾循环、颜色起伏。

    python tools/check.py out/final.mp4 [--beats assets/beats.json] [--hits 2.5,5,10] [--shots 6]

报告写在视频旁边的 <名字>_体检.md，并抽几张关键帧（帧号准确，不会差半拍）。
"""
import argparse
import json
import math
import os
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from media import SR, frames, grab, info, onset, sound

W = np.array([0.2126, 0.7152, 0.0722], np.float32)


def linear(v):
    return np.where(v <= 0.04045, v / 12.92, ((v + 0.055) / 1.055) ** 2.4).astype(np.float32)


def swings(L):
    """每个格子亮度来回跳：高低差超过 0.10、暗的一头低于 0.8，记一次跳变（WCAG 2.3.1 的定义）。+1 变亮，-1 变暗"""
    n, k = L.shape
    T = np.zeros((n, k), np.int8)
    hi, lo, d = L[0].copy(), L[0].copy(), np.zeros(k, np.int8)
    for t in range(1, n):
        x = L[t]
        hi, lo = np.where(d >= 0, np.maximum(hi, x), hi), np.where(d <= 0, np.minimum(lo, x), lo)
        dn = (d >= 0) & (hi - x >= 0.10) & (x < 0.8)
        up = ~dn & (d <= 0) & (x - lo >= 0.10) & (lo < 0.8)
        T[t] = up.astype(np.int8) - dn
        d = np.where(dn, -1, np.where(up, 1, d))
        lo, hi = np.where(dn, x, lo), np.where(up, x, hi)
    return T


def per_second(ev, n, fps):
    """跳变的帧号 → 从每一帧开始的一秒里闪几次（一亮一暗算一次）"""
    ev = np.array(ev)
    return np.array([((ev >= t) & (ev < t + round(fps))).sum() / 2 for t in range(n)]) if len(ev) else np.zeros(1)


def flash_blocks(small, fps):
    """画面分成 9×16 块：超过四分之一的面积同时（前后一帧内）变亮或变暗，算一次大面积跳变"""
    T = swings(linear(small.reshape(len(small), -1, 3).astype(np.float32) / 255) @ W)
    ev, size, last = [], [], 0
    for t in range(len(T)):
        w = T[max(0, t - 1) : t + 2]
        up, dn = (w > 0).any(0).mean(), (w < 0).any(0).mean()
        s = 1 if up > dn else -1
        if max(up, dn) > 0.25 and s != last:
            ev.append(t)
            last = s
            size.append((s, max(up, dn)))
    return per_second(ev, len(T), fps), ev, size


def flash_pixels(lum, fps):
    """逐像素看：四分之一以上画面同时变亮或变暗，记一次；返回每个一秒窗口里闪几次"""
    ev, last = [], 0
    for t in range(1, len(lum)):
        q, dark = lum[t] - lum[t - 1], np.minimum(lum[t], lum[t - 1]) < 0.8
        up, dn = ((q > 0.1) & dark).mean(), ((q < -0.1) & dark).mean()
        if max(up, dn) > 0.25:
            s = 1 if up > dn else -1
            if s != last:
                ev.append(t)
                last = s
    return per_second(ev, len(lum), fps), ev


def spans(bad, fps, w=1.0):
    out = []
    for i in np.where(bad)[0]:
        t = i / fps
        if out and t - out[-1][1] < w + 0.35:
            out[-1][1] = t
        else:
            out.append([t, t])
    return "、".join(f"{a:.1f}–{b + w:.1f}" for a, b in out)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("video")
    p.add_argument("--beats", default=None, help="beats.py 写的 json，默认找 assets/beats.json")
    p.add_argument("--hits", default=None, help="分镜里的重鼓转场时间，逗号隔开；默认用 storyboard.json，再没有就用 beats 的推荐引爆点")
    p.add_argument("--shots", type=int, default=6, help="抽几张关键帧，0 不抽")
    p.add_argument("--keys", default=None, help="自己指定关键帧的秒数，逗号隔开，比如 2.7,6.4,11.9")
    p.add_argument("--no-loop", action="store_true", help="这条片子不要求首尾循环")
    a = p.parse_args()
    q = info(a.video)
    if not q["video"]:
        raise SystemExit("这个文件里没有画面")
    fps, tall = q["fps"], q["height"] >= q["width"]
    w, h = (108, round(108 * q["height"] / q["width"] / 2) * 2) if tall else (round(108 * q["width"] / q["height"] / 2) * 2, 108)
    gw, gh = (9, 16) if tall else (16, 9)
    with ThreadPoolExecutor(2) as ex:
        fv, fa = ex.submit(frames, a.video, w, h), ex.submit(sound, a.video) if q["audio"] else None
        V, x = fv.result(), fa.result() if fa else None
    n = len(V)
    small = V[:, : h // gh * gh, : w // gw * gw].reshape(n, gh, h // gh, gw, w // gw, 3).mean((2, 4))
    lum = np.stack([linear(f.astype(np.float32) / 255) @ W for f in V]).reshape(n, -1)
    mx, mn = V.max(3), V.min(3)
    col = ((mx.astype(int) - mn) > 56).mean((1, 2))
    step = np.array([0.0] + [float(np.abs(V[i].astype(np.int16) - V[i - 1]).mean() / 255) for i in range(1, n)])
    R, warn = [], []

    def put(name, value, ok=True, hint=""):
        R.append({"name": name, "value": value, "ok": bool(ok), **({} if ok else {"hint": hint})})
        if not ok:
            warn.append(f"{name}：{value}。{hint}")

    put("画面", f"{q['width']}×{q['height']}，{fps:g} 帧/秒，{n} 帧，{n / fps:.2f} 秒，{q['size'] / 1e6:.1f} MB")
    if x is None:
        put("声音", "没有音轨", False, "检查 project.js 的 audio")
    else:
        gap, peak = abs(len(x) / SR - n / fps), float(np.abs(x).max()) if len(x) else 0
        put("声音", f"时长和画面差 {gap:.2f} 秒，最大音量 {20 * math.log10(peak + 1e-9):.1f} dB", gap < 0.12 and peak > 0.02, "声音没铺满或者是静音")
    black = np.where((mx.reshape(n, -1).max(1) < 14))[0]
    put("全黑帧", f"{len(black)} 帧" + (f"（{', '.join(f'{i / fps:.2f}' for i in black[:6])} 秒）" if len(black) else ""), not len(black), "多半是渲染时显存不够，把这几秒强制重渲")
    still = np.where(step[1:] < 0.0006)[0] + 1
    put("几乎不动的帧", f"{len(still)} 帧" + (f"（{', '.join(f'{i / fps:.2f}' for i in still[:6])} 秒）" if len(still) else ""), len(still) <= n * 0.01, "画面定住了：让镜头或背景动起来")

    k = max(3, round(fps * 0.4))
    slow = np.convolve(step[1:], np.ones(k) / k, "valid")
    lull = slow < 0.18 * np.median(slow)
    put("突然慢到像停住", f"{spans(lull, fps, k / fps)} 秒" if lull.any() else "没有", not lull.any(), "镜头的角度、远近、高低在同一刻一起掉头，就会停一下：把几个转折点错开，或者加一样一直在流动的东西")

    # 鼓点对齐：每个转场附近，画面跳得最大的那一帧离鼓多远
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    find = lambda f: next((g for g in (f, os.path.join(root, f)) if os.path.exists(g)), None)
    sb, bj = find("storyboard.json"), a.beats or find("assets/beats.json")
    if a.hits:
        hits = [float(t) for t in a.hits.split(",")]
    elif sb:
        hits = [s["hit"] for s in json.load(open(sb, encoding="utf8"))["shots"] if s.get("hit") is not None]
    else:
        hits = json.load(open(bj, encoding="utf8"))["booms"] if bj else []
    hits, rows = [t for t in hits if t < n / fps - 0.05], []
    if x is not None and hits:
        ot, o = onset(x)
        env = o["low"] + 0.8 * o["mid"] + 0.35 * o["high"]
        for t in hits:
            k = np.where(np.abs(ot - t - 0.007) < 0.12)[0]
            drum = float(ot[k[np.argmax(env[k])]]) - 0.007 if len(k) else t
            lo, hi = max(1, round((drum - 0.13) * fps)), min(n, round((drum + 0.17) * fps) + 1)
            i = lo + int(np.argmax(step[lo:hi]))
            rows.append((drum, i / fps, round((i / fps - drum) * 1000), float(step[i])))
        bad = [r for r in rows if not -1.6 * 1000 / fps <= r[2] <= 2.6 * 1000 / fps]
        weak = [r for r in rows if r[3] < 0.05]
        put("鼓点对齐", "；".join(f"{d:.2f} 秒的鼓 → 画面 {ms:+d} 毫秒" for d, _, ms, _ in rows), not bad, "这几处没对上：" + "、".join(f"{r[0]:.2f}" for r in bad) + "，改镜头里的鼓点时间")
        put("鼓点上的画面变化", "、".join(f"{r[0]:.2f} 秒 {r[3] * 100:.0f}%" for r in rows), not weak, "不够炸的有 " + "、".join(f"{r[0]:.2f}" for r in weak) + " 秒：加快染色铺开、加大视角突变、碎片更大更多")

    # 闪烁
    (big, e1, how), (rate, e2) = flash_blocks(small, fps), flash_pixels(lum, fps)
    worst = lambda r, ev, how=None: "、".join(f"{t / fps:.2f}" + (f"（{'变亮' if how[i][0] > 0 else '变暗'}，{how[i][1] * 100:.0f}% 面积）" if how else "") for i, t in enumerate(ev) if 0 <= t - r.argmax() < round(fps))
    put("大面积闪烁（照 WCAG 2.3.1 近似）", f"最多一秒 {big.max():.1f} 次（{big.argmax() / fps:.1f} 秒处），限值 3 次", big.max() <= 3, f"超标时段 {spans(big > 3, fps)} 秒；最密的一秒里，整片忽明忽暗发生在 {worst(big, e1, how)}，用 still.mjs --strip 看是哪几帧。先减明暗来回跳（少用重击帧、碎片减少、相邻的鼓别都换场景）；就要这个强度的话，发布时必须加光敏提示")
    put("逐像素闪动", f"最多一秒 {rate.max():.1f} 次（{rate.argmax() / fps:.1f} 秒处）", rate.max() <= 3, f"偏高的时段 {spans(rate > 3, fps)} 秒，最密的一秒在 {worst(rate, e2)}：发布时加一句光敏提示，或者把这几秒的碎片、重击帧减一点")

    # 循环
    if not a.no_loop:
        seam, usual = float(np.abs(V[-1].astype(np.int16) - V[0]).mean() / 255), float(np.r_[step[1:9], step[-8:]].mean())
        put("首尾循环", f"最后一帧到第一帧的差 {seam:.3f}，平时相邻两帧差 {usual:.3f}", seam < max(usual * 2.5, 0.02), "接不上：最后一段用开头的文件加 shift，见 references/scene-api.md 的循环一节")

    sec = [float(col[int(i * fps) : int((i + 1) * fps)].mean()) for i in range(math.ceil(n / fps))]
    out = os.path.splitext(a.video)[0]
    L = [f"# 体检报告：{os.path.basename(a.video)}", "", "| 项目 | 结果 | |", "|---|---|---|"] + [f"| {r['name']} | {r['value']} | {'✓' if r['ok'] else '⚠'} |" for r in R]
    L += ["", "每秒彩色面积（▁ 全是铅笔 → █ 全是颜料）：", "", "`" + "".join("▁▂▃▄▅▆▇█"[min(7, int(s * 8))] for s in sec) + "`", ""]
    L += ["## 要处理的", ""] + [f"- {w}" for w in warn] if warn else ["没有要处理的问题。"]
    L += ["", "体检只看得出技术问题。构图、穿帮、错字、好不好看，还是要人看。"]
    open(out + "_体检.md", "w", encoding="utf8").write("\n".join(L) + "\n")
    json.dump({"checks": R, "hits": rows, "color": sec}, open(out + "_体检.json", "w"), ensure_ascii=False, indent=1)
    print("\n".join(L))
    if a.shots:
        # 关键帧：每个鼓点后面一点点（炸得最满的时候），不够就从隔得最开的地方中间补；也可以用 --keys 指定
        T = [round(float(t) * fps) for t in a.keys.split(",")] if a.keys else [round((t + 0.2) * fps) for t in hits][: a.shots]
        while not a.keys and len(T) < a.shots:
            p0 = sorted({0, n - 1, *T})
            T.append(max(((v - u, (u + v) // 2) for u, v in zip(p0, p0[1:])))[1])
        T = sorted({max(0, min(n - 1, t)) for t in T})
        os.makedirs(out + "_关键帧", exist_ok=True)
        for t, im in zip(T, grab(a.video, T, q["width"])):
            im.save(os.path.join(out + "_关键帧", f"{t / fps:05.2f}s.png"))
        print(f"\n关键帧 {len(T)} 张：{out}_关键帧/")
    print(f"报告：{out}_体检.md")


if __name__ == "__main__":
    main()
