#!/usr/bin/env python3
"""检查分镜，排成能直接发给用户看的表格。

    python tools/storyboard.py storyboard.json [--beats assets/beats.json]

storyboard.json 的写法见 references/storyboard.md。有硬伤时退出码是 1，改好再拿给用户确认。
"""
import argparse
import json
import os
import sys

FIELDS = ("from", "to", "scene", "prop", "camera", "motion", "color", "out")


def check(sb, beats, fps=30):
    bad, tip, S = [], [], sb.get("shots", [])
    dur = sb.get("duration", 0)
    if not sb.get("hero"):
        bad.append("没写常彩主角 hero（全片一直是彩色的那一样东西）")
    if not S:
        return ["没有镜头"], []
    at = 0.0
    for i, s in enumerate(S, 1):
        miss = [k for k in FIELDS if s.get(k) in (None, "", [])]
        if miss:
            bad.append(f"第 {i} 段缺 {'、'.join(miss)}")
            if "from" in miss or "to" in miss:
                return bad, tip
        if abs(s["from"] - at) > 0.02:
            bad.append(f"第 {i} 段从 {s['from']} 秒开始，但上一段到 {at} 秒，中间{'空了' if s['from'] > at else '重叠了'}")
        at = s["to"]
        if s.get("hit") is not None and not s["from"] - 0.05 <= s["hit"] <= s["to"]:
            bad.append(f"第 {i} 段的鼓点 {s['hit']} 不在 {s['from']}–{s['to']} 里")
        if s["to"] - s["from"] > 9 and len(s.get("motion") or []) < 3:
            tip.append(f"第 {i} 段长 {s['to'] - s['from']:.1f} 秒，画面里至少要有 3 件事先后发生，不然会闷")
    if abs(at - dur) > 0.05:
        bad.append(f"分镜排到 {at} 秒，片长是 {dur} 秒")
    # 每次重鼓换不同的道具和运镜。一个名字包含另一个（锅盖 / 又一个锅盖）也算同一样
    H, seen = [s for s in S if s.get("hit") is not None], []
    for i, s in enumerate(H):
        k = str(s.get("prop")).strip()
        same = next(((a, b) for a, b in seen if a == k or (min(len(a), len(k)) > 1 and (a in k or k in a))), None)
        if same:
            bad.append(f"{same[1]:g} 秒的「{same[0]}」和 {s['hit']:g} 秒的「{k}」是同一样东西，换一样（真不是同一样就把名字写清楚）")
        seen.append((k, s["hit"]))
        if i and str(s.get("camera")).strip() == str(H[i - 1].get("camera")).strip():
            bad.append(f"{H[i - 1]['hit']} 秒和 {s['hit']} 秒连着两次都是「{s['camera']}」，换一种运镜")
    if not H:
        bad.append("没有一段标了鼓点 hit")
    elif H[0]["hit"] > 4:
        tip.append(f"第一次引爆在 {H[0]['hit']} 秒，短视频最好 4 秒以内")
    if not sb.get("loop"):
        bad.append("没写首尾怎么循环 loop（最后一个画面怎么接回第一个画面）")
    if beats:
        T = [h for h in beats["hits"]]
        for s in H:
            h = min(T, key=lambda h: abs(h["t"] - s["hit"]))
            if abs(h["t"] - s["hit"]) > 1.05 / fps:
                bad.append(f"{s['hit']} 秒没有鼓，最近的一记在 {h['t']} 秒")
            elif h["level"] < 2:
                tip.append(f"{s['hit']} 秒那一记很轻，撑不起大转场")
        for a, b in beats["quiet"]:
            inside = [s for s in S if min(s["to"], b) - max(s["from"], a) > 0.4 * (b - a) or (s["from"] >= a and s["to"] <= b)]
            if b - a > 2 and inside and not any(len(s.get("motion") or []) >= 2 for s in inside):
                bad.append(f"安静段 {a}–{b} 秒的画面太静：motion 里至少写两样一直在动的东西（水、云、花瓣、灯、行进的镜头）")
        used = [s["hit"] for s in H]
        for t in beats["booms"]:
            if t < dur and all(abs(t - u) > 0.25 for u in used) and len(H) < dur / 4:
                tip.append(f"{t:.2f} 秒有一记适合引爆的重鼓还没用上")
    return bad, tip


def table(sb):
    L = [f"### 《{sb.get('title', '未命名')}》分镜（{sb.get('duration')} 秒，{sb.get('size', '9:16')}）", "", f"**常彩主角**：{sb.get('hero')}", ""]
    if sb.get("story"):
        L += [f"**一句话**：{sb['story']}", ""]
    L += ["| 秒 | 鼓点 | 画面 | 引爆物 | 运镜 | 一直在动的 | 颜色 | 怎么接下一段 |", "|---|---|---|---|---|---|---|---|"]
    for s in sb["shots"]:
        m = s.get("motion")
        L.append(f"| {round(s['from'], 2):g}–{round(s['to'], 2):g} | {'**' + format(s['hit'], '.2f') + '**' if s.get('hit') is not None else '—'} | {s.get('scene')} | {s.get('prop')} | {s.get('camera')} | {'；'.join(m) if isinstance(m, list) else m} | {s.get('color')} | {s.get('out')} |")
    return "\n".join(L + ["", f"**首尾循环**：{sb.get('loop')}"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("file", nargs="?", default="storyboard.json")
    p.add_argument("--beats", default="assets/beats.json")
    a = p.parse_args()
    sb = json.load(open(a.file, encoding="utf8"))
    beats = json.load(open(a.beats, encoding="utf8")) if os.path.exists(a.beats) else None
    bad, tip = check(sb, beats)
    if sb.get("shots") and not any("缺" in b and ("from" in b or "to" in b) for b in bad):
        print(table(sb))
    if not beats:
        tip.append("没有 beats.json，鼓点没核对。先跑 beats.py")
    if bad:
        print("\n必须改：\n" + "\n".join("- " + b for b in bad))
    if tip:
        print("\n建议：\n" + "\n".join("- " + b for b in tip))
    if not bad:
        print("\n规则检查通过，可以发给用户确认。")
    sys.exit(1 if bad else 0)
