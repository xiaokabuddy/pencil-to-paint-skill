"""几个 Python 脚本共用的：找 ffmpeg、读声音、读画面、抽帧拼图。"""
import json
import os
import subprocess
from functools import lru_cache

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SR = 22050


@lru_cache(None)
def tool(name):
    """能用的 ffmpeg / ffprobe 在哪（由 machine.mjs 找）"""
    r = subprocess.run(["node", os.path.join(HERE, "machine.mjs"), name, "--where"], capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(r.stderr.strip())
    return r.stdout.strip()


def ff(*args, data=None):
    r = subprocess.run([tool("ffmpeg"), "-hide_banner", "-v", "error", "-y", *map(str, args)], capture_output=True, input=data)
    if r.returncode:
        raise SystemExit("ffmpeg 出错：" + r.stderr.decode(errors="replace")[-800:])
    return r.stdout


def info(path):
    """{duration, fps, width, height, frames, video, audio, size, streams}"""
    if not os.path.exists(path):
        raise SystemExit(f"找不到文件 {path}")
    r = subprocess.run([tool("ffprobe"), "-v", "error", "-show_format", "-show_streams", "-of", "json", path], capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(f"读不了 {path}：{r.stderr.strip()[-300:]}")
    q = json.loads(r.stdout)
    v = next((s for s in q["streams"] if s["codec_type"] == "video" and s.get("disposition", {}).get("attached_pic", 0) == 0), None)
    a = next((s for s in q["streams"] if s["codec_type"] == "audio"), None)
    out = {"duration": float(q["format"].get("duration", 0)), "size": int(q["format"].get("size", 0)), "video": v, "audio": a}
    if v:
        n, d = map(int, v["avg_frame_rate"].split("/"))
        rot = next((abs(int(s.get("rotation", 0))) for s in v.get("side_data_list", []) if "rotation" in s), 0)
        w, h = int(v["width"]), int(v["height"])
        out |= {"fps": n / d if d else 0, "width": h if rot in (90, 270) else w, "height": w if rot in (90, 270) else h}
    return out


def sound(path, sr=SR):
    """单声道波形"""
    return np.frombuffer(ff("-i", path, "-vn", "-ac", 1, "-ar", sr, "-f", "f32le", "-"), np.float32).copy()


def frames(path, w, h, vf="", flags="area"):
    """整段画面缩成小图，按原始帧一张不多一张不少 → (n, h, w, 3) uint8"""
    b = ff("-i", path, "-an", "-vf", f"{vf + ',' if vf else ''}scale={w}:{h}:flags={flags}", "-fps_mode" if new_name() else "-vsync", "passthrough", "-f", "rawvideo", "-pix_fmt", "rgb24", "-")
    return np.frombuffer(b, np.uint8).reshape(-1, h, w, 3)


@lru_cache(None)
def new_name():
    r = subprocess.run([tool("ffmpeg"), "-v", "error", "-f", "lavfi", "-i", "color=s=16x16:d=0.1", "-fps_mode", "passthrough", "-f", "null", "-"], capture_output=True)
    return r.returncode == 0


def grab(path, idx, width):
    """按帧号准确抽几张原图 → [PIL.Image]"""
    from PIL import Image

    q = info(path)
    h = round(width * q["height"] / q["width"] / 2) * 2
    sel = "+".join(f"eq(n\\,{i})" for i in sorted(set(idx)))
    b = np.frombuffer(ff("-i", path, "-an", "-vf", f"select='{sel}',scale={width}:{h}", "-fps_mode" if new_name() else "-vsync", "passthrough", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"), np.uint8).reshape(-1, h, width, 3)
    at = {i: Image.fromarray(b[k]) for k, i in enumerate(sorted(set(idx))) if k < len(b)}
    return [at[i] for i in idx if i in at]


def sheet(images, texts, path, cols=6):
    """拼一张带标注的总览图"""
    from PIL import Image, ImageDraw, ImageFont

    w, h = images[0].size
    font = ImageFont.load_default(max(12, w // 14))
    pad = max(18, w // 9)
    rows = -(-len(images) // cols)
    S = Image.new("RGB", (cols * (w + 6), rows * (h + pad + 4)), (24, 24, 28))
    d = ImageDraw.Draw(S)
    for k, (im, t) in enumerate(zip(images, texts)):
        x, y = (k % cols) * (w + 6), (k // cols) * (h + pad + 4)
        S.paste(im, (x, y))
        d.text((x + 4, y + h + 2), t, fill=(255, 220, 120), font=font)
    S.save(path, quality=90)
    return path


def onset(x, sr=SR, hop=110, n=1024):
    """每一刻“突然变响了多少”，分低中高三个频段。返回 (时间, {low, mid, high})"""
    x = np.pad(x, (n // 2, n))
    k = (len(x) - n) // hop
    win, fq = np.hanning(n).astype(np.float32), np.fft.rfftfreq(n, 1 / sr)
    bands = {"low": (30, 160), "mid": (160, 2200), "high": (4000, 10500)}
    E = {b: [] for b in bands}
    for s in range(0, k, 4096):  # 分批算，长歌也不占内存
        i = np.arange(s, min(k, s + 4096))[:, None] * hop + np.arange(n)[None]
        X = np.abs(np.fft.rfft(x[i] * win, axis=1))
        for b, (lo, hi) in bands.items():
            E[b].append(np.log1p(30 * X[:, (fq >= lo) & (fq < hi)].mean(1)))
    t, out, g = np.arange(k) * hop / sr, {}, 6
    for b in bands:
        e = np.concatenate(E[b])
        d = np.maximum(0, e - np.r_[np.repeat(e[0], g), e[:-g]])
        out[b] = d / max(np.percentile(d, 99.7), 1e-6)
    return t, out
