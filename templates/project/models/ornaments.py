"""贴在模型表面的浮雕纹样。全部现场画出来，不用任何图片素材。

    python models/ornaments.py cloud roof        生成这两张
    python models/ornaments.py --sheet a.jpg     把全部纹样画成一张对照图

每张 1024×1024，存成 RGBA 原始字节（assets/ornaments/<名字>.raw）：
R 高低  G 墨线  B 1=凸起处（用模型颜色）0=凹处（用 recess 颜色）  A 凹处阴影
左右都能接上；标了“边饰”的只能横向重复，竖向正好铺满一次。
想加新纹样：写一个函数、加上 @tile，再在 engine/ornaments.json 里给它一个没用过的编号（20–23 是空的）。
"""
import json
import math
import os
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as nd

N, S = 1024, 2  # 成品大小、画的时候放大几倍
M = N * S
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "../assets/ornaments")
ALL = {}


def tile(f):
    ALL[f.__name__.rstrip("_")] = f
    return f


# ---------------------------------------------------------------- 画笔：坐标 0..1，y 朝上，出了边自动从另一边接回来
class Pad:
    def __init__(self, wrap_y=True):
        self.im = Image.new("L", (M * 3, M * 3), 0)
        self.d = ImageDraw.Draw(self.im)
        self.off = [(i, j) for i in (-1, 0, 1) for j in ((-1, 0, 1) if wrap_y else (0,))]

    def _p(self, p, i, j):
        return (p[0] + 1 + i) * M, (p[1] + 1 + j) * M

    def stroke(self, pts, w, v=255):
        """w：线宽，数或函数(0..1)"""
        f = w if callable(w) else lambda t: w
        n = len(pts)
        for i, j in self.off:
            q = [self._p(p, i, j) for p in pts]
            if max(a for a, _ in q) < M * 0.8 or min(a for a, _ in q) > M * 2.2:
                continue
            for k in range(n - 1):
                r, (x, y), (X, Y) = f(k / (n - 1)) * M / 2, q[k], q[k + 1]
                m = max(1, int(math.hypot(X - x, Y - y) / (max(r, 2) * 0.35)))
                for a in range(m + (k == n - 2)):
                    cx, cy = x + (X - x) * a / m, y + (Y - y) * a / m
                    self.d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=v)

    def poly(self, pts, v=255):
        for i, j in self.off:
            self.d.polygon([self._p(p, i, j) for p in pts], fill=v)

    def dot(self, c, r, v=255):
        for i, j in self.off:
            x, y = self._p(c, i, j)
            self.d.ellipse([x - r * M, y - r * M, x + r * M, y + r * M], fill=v)

    def rect(self, a, b, v=255):
        for i, j in self.off:
            self.d.rectangle([self._p(a, i, j), self._p(b, i, j)], fill=v)

    def arr(self):
        return np.asarray(self.im)[M : 2 * M, M : 2 * M]


def bez(*P, n=28):
    out = []
    for k in range(0, len(P) - 1, 3):
        a, b, c, d = P[k : k + 4]
        for i in range(n + (k + 4 >= len(P))):
            t, u = i / n, 1 - i / n
            out.append(tuple(u**3 * a[q] + 3 * u * u * t * b[q] + 3 * u * t * t * c[q] + t**3 * d[q] for q in (0, 1)))
    return out


def spiral(c, r0, r1, a0, turn, n=70):
    f = lambda i: r0 + (r1 - r0) * (i / n) ** 0.85
    return [(c[0] + f(i) * math.cos(a0 + turn * math.tau * i / n), c[1] + f(i) * math.sin(a0 + turn * math.tau * i / n)) for i in range(n + 1)]


# ---------------------------------------------------------------- 出图
blur = lambda a, s: nd.gaussian_filter(a, s, mode="wrap")
sm = lambda a, b, x: (lambda t: t * t * (3 - 2 * t))(np.clip((x - a) / (b - a), 0, 1))


def dist(m):
    """到边缘的距离（首尾相接）"""
    k = M // 4
    return nd.distance_transform_edt(np.pad(m, k, mode="wrap"))[k:-k, k:-k].astype(np.float32) / M


def speck(seed, *layers):
    r = np.random.RandomState(seed)
    return sum(blur(r.rand(M, M).astype(np.float32) - 0.5, s) * s * w for s, w in layers)


def pack(H, G, B, seed=1, rough=0.10, shade=3.0):
    H = np.clip(H + speck(seed, (3, 0.8), (9, 1.0), (28, 1.0)) * rough * 0.35, 0, 1)
    A = np.clip(1 - shade * np.clip(blur(H, 16) - H, 0, 1), 0, 1)
    q = np.dstack([H, G, B, A]).clip(0, 1)
    return (q.reshape(N, S, N, S, 4).mean((1, 3)) * 255).astype(np.uint8)


def relief(*masks, dome=0.02, line=0.0055, **kw):
    """几层剪影叠起来的浮雕：后面的压在前面的上面，边缘勾墨线。dome 圆角宽度"""
    H = np.zeros((M, M), np.float32)
    G, B, n = H.copy(), H.copy(), len(masks)
    for k, m in enumerate(masks):
        m = np.asarray(m) > 127
        d, o = dist(m), dist(~m)
        q = np.clip(d / (dome[k] if isinstance(dome, (list, tuple)) else dome), 0, 1)
        H = np.where(m, k / n * 0.75 + 0.35 * (k + 1) / n + 0.55 / n * np.sqrt(1 - (1 - q) ** 2) * (0.75 + 0.25 * q), H)
        G = np.maximum(np.where(m, 0, G), np.clip(1.4 - np.abs(np.where(m, d, o) - line * 0.15) / (line * 0.5), 0, 1))
        B = np.where(m, 1, B)
    return pack(H, G, B, **kw)


def xy():
    y, x = np.mgrid[0:M, 0:M].astype(np.float32) / M
    return x, y


def cells(row, i, seed=0):
    """每一块自己的随机数"""
    q = np.sin(row * 127.1 + i * 311.7 + seed) * 43758.5453
    return (q - np.floor(q)).astype(np.float32)


# ---------------------------------------------------------------- 传统纹样
@tile
def fret():
    """回纹（边饰）"""
    p, w = Pad(False), 0.050
    for i in range(2):
        q = [(i * 0.5 + a, b if i % 2 == 0 else 1 - b) for a, b in ((0.03, 0.80), (0.03, 0.20), (0.45, 0.20), (0.45, 0.68), (0.15, 0.68), (0.15, 0.36), (0.32, 0.36), (0.32, 0.53))]
        for a, b in zip(q, q[1:]):
            (x0, x1), (y0, y1) = sorted((a[0], b[0])), sorted((a[1], b[1]))
            p.rect((x0 - w / 2, y0 - w / 2), (x1 + w / 2, y1 + w / 2))
    p.rect((0, 0.035), (1, 0.095))
    p.rect((0, 0.905), (1, 0.965))
    return relief(p.arr(), dome=0.016)


@tile
def cloud():
    """卷云"""
    p = Pad()
    for i in range(2):
        for j in range(2):
            x, y, s = 0.25 + 0.5 * i + (0.25 if j else 0), 0.24 + 0.5 * j, 0.92
            for m in (-1, 1):
                p.stroke(spiral((x + m * 0.115 * s, y), 0.105 * s, 0.012 * s, -math.pi / 2, m * 1.55), lambda t: (0.040 - 0.018 * t) * s)
                p.stroke(bez((x + m * 0.22 * s, y + 0.02 * s), (x + m * 0.20 * s, y + 0.17 * s), (x + m * 0.06 * s, y + 0.12 * s), (x, y + 0.26 * s)), lambda t: (0.040 - 0.02 * t) * s)
            p.stroke(bez((x - 0.115 * s, y - 0.105 * s), (x - 0.05 * s, y - 0.20 * s), (x + 0.05 * s, y - 0.20 * s), (x + 0.115 * s, y - 0.105 * s)), 0.040 * s)
            p.stroke(bez((x, y + 0.24), (x + 0.02, y + 0.36), (x + 0.14, y + 0.34), (x + 0.20, y + 0.24), (x + 0.25, y + 0.15), (x + 0.33, y + 0.18), (x + 0.30, y + 0.26)), lambda t: 0.036 - 0.02 * t)
            p.stroke(bez((x, y + 0.24), (x - 0.02, y + 0.36), (x - 0.14, y + 0.34), (x - 0.20, y + 0.27)), lambda t: 0.030 - 0.02 * t)
    return relief(p.arr(), dome=0.018)


@tile
def lotus():
    """莲瓣，瓣尖朝上（边饰）"""
    a, b, c, d = (Pad(False) for _ in range(4))

    def petal(cx, y0, y1, w, p):
        h = y1 - y0
        L = bez((cx - w * 0.34, y0), (cx - w * 0.62, y0 + h * 0.35), (cx - w * 0.52, y0 + h * 0.70), (cx - w * 0.20, y1 - h * 0.10), (cx - w * 0.10, y1 - h * 0.05), (cx - w * 0.03, y1 - h * 0.02), (cx, y1))
        p.poly(L + [(2 * cx - x, y) for x, y in L][::-1])

    for i in range(2):
        cx = 0.25 + i * 0.5
        petal(cx + 0.25, 0.06, 0.93, 0.46, a)
        petal(cx, 0.03, 0.86, 0.44, b)
        petal(cx, 0.05, 0.70, 0.27, c)
        for m in (-1, 1):
            d.stroke(spiral((cx + m * 0.055, 0.36), 0.05, 0.008, -math.pi / 2, m * 1.3), 0.018)
        d.stroke(bez((cx - 0.055, 0.31), (cx - 0.03, 0.24), (cx + 0.03, 0.24), (cx + 0.055, 0.31)), 0.018)
        d.stroke([(cx, 0.40), (cx, 0.60)], lambda t: 0.022 * (1 - t) + 0.004)
    a.rect((0, 0), (1, 0.05))
    return relief(*(x.arr() for x in (a, b, c, d)), dome=[0.05, 0.06, 0.03, 0.010])


@tile
def ruyi():
    """如意云头，尖朝上（边饰）"""
    a, b, c = (Pad(False) for _ in range(3))
    for i in range(2):
        cx = 0.25 + 0.5 * i
        for p, o in (
            (a, bez((cx - 0.25, 0), (cx - 0.27, 0.25), (cx - 0.30, 0.36), (cx - 0.17, 0.50), (cx - 0.10, 0.57), (cx - 0.05, 0.60), (cx - 0.10, 0.70), (cx - 0.10, 0.78), (cx - 0.04, 0.86), (cx, 0.95))),
            (b, bez((cx - 0.20, 0), (cx - 0.21, 0.22), (cx - 0.22, 0.32), (cx - 0.13, 0.43), (cx - 0.06, 0.51), (cx, 0.58), (cx - 0.05, 0.69), (cx - 0.05, 0.74), (cx - 0.02, 0.80), (cx, 0.85))),
        ):
            p.poly(o + [(2 * cx - x, y) for x, y in o][::-1])
        for m in (-1, 1):
            c.stroke(spiral((cx + m * 0.085, 0.27), 0.075, 0.01, -math.pi / 2, m * 1.6), lambda t: 0.026 - 0.010 * t)
        c.stroke(bez((cx - 0.085, 0.195), (cx - 0.04, 0.12), (cx + 0.04, 0.12), (cx + 0.085, 0.195)), 0.026)
        c.stroke([(cx, 0.42), (cx, 0.70)], lambda t: 0.03 * (1 - t) + 0.006)
    a.rect((0, 0), (1, 0.045))
    return relief(*(x.arr() for x in (a, b, c)), dome=[0.035, 0.03, 0.013])


@tile
def scales():
    """鳞片：错开的圆鳞，带中脊，圆头朝 v 变大的方向"""
    x, y = xy()
    H, G, B, done = np.zeros((M, M), np.float32), np.zeros((M, M), np.float32), np.ones((M, M), np.float32), np.zeros((M, M), bool)
    nx, ny = 4, 8
    for k in range(3):
        row = np.floor(y * ny) - (2 - k)
        sh = (row % 2) * 0.5
        cx = (np.floor(x * nx - sh) + 0.5 + sh) / nx
        for dx in (0, -1, 1):
            X, Y = (x - cx - dx / nx) * nx, (y - row / ny) * ny * 0.5
            d = (np.abs(X / 0.56) ** 2.3 + (np.clip(Y, 0, 9) / 0.98) ** 2.3) ** (1 / 2.3)
            ins = (d < 1) & (Y > -0.02) & ~done
            e = 1 - d
            h = 0.30 + 0.55 * np.clip(e * 2.2, 0, 1) ** 0.6 * (0.55 + 0.45 * np.clip(Y, 0, 1)) + 0.16 * np.exp(-((X / 0.07) ** 2)) * np.clip(1 - Y * 0.9, 0, 1)
            ray = np.abs((np.arctan2(X, Y + 0.35) * 4.2) % 1 - 0.5)
            ln = np.maximum(np.clip(1.5 - e / 0.030, 0, 1), np.clip(1 - ray / 0.10, 0, 1) * np.clip((d - 0.45) * 4, 0, 1) * 0.45)
            H, G, B = np.where(ins, h, H), np.where(ins, ln, G), np.where(ins, np.clip(e * 3, 0, 1), B)
            done |= ins
    return pack(H, G, B, rough=0.03)


@tile
def vine():
    """缠枝花"""
    a, b = Pad(), Pad()
    a.stroke([(i / 120, 0.5 + 0.17 * math.sin(i / 120 * math.tau)) for i in range(121)], 0.030)
    for cx, cy, m in ((0.25, 0.30, 1), (0.75, 0.70, -1)):
        a.stroke(spiral((cx, cy), 0.20, 0.10, math.pi / 2 * m, -m * 0.62), 0.026)
        for j in range(8):
            an = j / 8 * math.tau
            b.poly([(cx + 0.13 * math.cos(an + u * 0.36) * r, cy + 0.13 * math.sin(an + u * 0.36) * r) for u, r in ((-1, 0.45), (-1.05, 0.8), (-0.5, 1.08), (0, 1.0), (0.5, 1.08), (1.05, 0.8), (1, 0.45))])
        b.dot((cx, cy), 0.055)
        for j in range(5):
            an = j / 5 * math.tau + 0.4
            c, s, L = math.cos(an), math.sin(an), 0.24 + 0.05 * (j % 2)
            t, o, q = (cx + L * c, cy + L * s), (cx + 0.15 * c, cy + 0.15 * s), (cx + 0.17 * c, cy + 0.17 * s)
            a.poly(bez(o, (q[0] - s * 0.07, q[1] + c * 0.07), (t[0] - s * 0.05, t[1] + c * 0.05), t, (t[0] + s * 0.05, t[1] - c * 0.05), (q[0] + s * 0.07, q[1] - c * 0.07), o))
    return relief(a.arr(), b.arr(), dome=[0.016, 0.03])


@tile
def waves():
    """海水：一层压一层的同心弧"""
    x, y = xy()
    y = 1 - y
    H, G, done = np.zeros((M, M), np.float32), np.zeros((M, M), np.float32), np.zeros((M, M), bool)
    for k in range(3):
        row = np.floor(y * 8) + k
        sh = (row % 2) * 0.5
        cx = (np.floor(x * 4 - sh) + 0.5 + sh) / 4
        for dx in (0, -1, 1):
            r = np.hypot((x - cx - dx / 4) * 4, (y - (row + 1) / 8) * 4) / 0.56
            ins, f = (r < 1) & ~done, (r * 4) % 1
            H = np.where(ins, 0.25 + 0.5 * r + 0.2 * np.cos((f - 0.5) * 3.1), H)
            G = np.where(ins, np.clip(1.5 - np.minimum(f, 1 - f) / 0.10, 0, 1) * np.where(r > 0.93, 1, 0.75), G)
            done |= ins
    return pack(H, G, H, rough=0.03, shade=2.4)


@tile
def beads():
    """连珠加绳纹（边饰）"""
    p = Pad(False)
    for i in range(6):
        p.dot(((i + 0.5) / 6, 0.5), 0.070)
    p.rect((0, 0.10), (1, 0.20))
    p.rect((0, 0.80), (1, 0.90))
    for i in range(12):
        for y in (0.02, 0.915):
            p.poly([(i / 12, y), ((i + 0.62) / 12, y), ((i + 1.1) / 12, y + 0.065), ((i + 0.48) / 12, y + 0.065)])
    return relief(p.arr(), dome=0.06)


@tile
def flame():
    """火焰，尖朝上（边饰）"""
    a, b = Pad(False), Pad(False)
    for i in range(3):
        x = i / 3
        P = (0, 1), (-0.03, 0.70), (0.08, 0.55), (0.05, 0.38), (0.03, 0.25), (0.10, 0.12), (0.17, 0.04), (0.13, 0.20), (0.20, 0.27), (0.23, 0.40), (0.25, 0.52), (0.22, 0.60), (0.27, 0.66), (0.31, 0.60), (0.30, 0.50), (0.29, 0.44), (0.38, 0.62), (0.36, 0.80), (0.3334, 1)
        a.poly(bez(*((x + u, 1 - v) for u, v in P)))
        b.stroke(bez((x + 0.17, 0.04), (x + 0.08, 0.20), (x + 0.22, 0.34), (x + 0.15, 0.52), (x + 0.11, 0.62), (x + 0.14, 0.70), (x + 0.15, 0.76)), lambda t: 0.04 * (1 - t) + 0.006)
        b.stroke(bez((x + 0.25, 0.04), (x + 0.31, 0.14), (x + 0.32, 0.20), (x + 0.30, 0.28)), lambda t: 0.03 * (1 - t) + 0.006)
    return relief(a.arr(), b.arr(), dome=[0.05, 0.014])


@tile
def brocade():
    """锦纹：龟背加小花"""
    p, q = Pad(), Pad()
    for j in range(-1, 9):
        for i in range(-1, 5):
            cx, cy = (i + (j % 2) * 0.5) / 4, j / 8
            p.stroke([(cx + 0.142 * math.cos(k * math.pi / 3 + math.pi / 6), cy + 0.142 * math.sin(k * math.pi / 3 + math.pi / 6) * 1.02) for k in range(7)], 0.013)
            for k in range(6):
                q.dot((cx + 0.045 * math.cos(k * math.pi / 3), cy + 0.045 * math.sin(k * math.pi / 3)), 0.022)
            q.dot((cx, cy), 0.018)
    return relief(p.arr(), q.arr(), dome=[0.007, 0.02])


# ---------------------------------------------------------------- 材料
@tile
def leaf():
    """叶脉：u 从主脉（0）到叶边（1），v 沿叶子长度重复"""
    x, y = xy()
    f = (y + 0.42 * x**1.35) * 7
    t, t2 = f % 1, (f * 6) % 1
    v = np.minimum(t, 1 - t)
    G = np.maximum(np.clip(1.5 - v / 0.045, 0, 1), 0.35 * np.clip(1.3 - np.minimum(t2, 1 - t2) / 0.10, 0, 1))
    H = 0.35 + 0.5 * np.sin(t * np.pi) ** 0.7
    return pack(H, G, H, rough=0.02, shade=1.5)


@tile
def cast():
    """铸铁铸铜：只有细小起伏，没有图案。平整的金属面用它就不死板"""
    H = np.clip(0.5 + speck(9, (5, 0.6), (14, 1.0), (40, 1.2)) * 0.9, 0, 1)
    return pack(H, H * 0, H * 0 + 1, rough=0, shade=1.0)


def blocks(x, y, nx, ny, gap, seed, jitter=0.0, ratio=1.0):
    """错缝砌的块。返回 (离边多远, 每块的随机数)"""
    row = np.floor(y * ny)
    u = x * nx + (row % 2) * 0.5 + jitter * (cells(row, 0 * row, seed) - 0.5)
    i = np.floor(u) % nx
    fx, fy = u - np.floor(u), y * ny - row
    d = np.minimum(np.minimum(fx, 1 - fx) * ratio, np.minimum(fy, 1 - fy)) - gap
    return d, cells(row, i, seed), fx, fy


@tile
def brick():
    """砖墙"""
    x, y = xy()
    d, r, _, _ = blocks(x, y + 0.004 * np.sin(x * math.tau * 3), 4, 8, 0.07, 3, ratio=2.0)
    B = sm(0, 0.05, d)
    return pack(B * (0.55 + 0.25 * r + 0.15 * sm(0, 0.2, d)), np.clip(1 - np.abs(d) / 0.035, 0, 1) * 0.8, B, rough=0.25)


@tile
def stone():
    """乱石墙：大小不一的石块"""
    x, y = xy()
    rs = np.random.RandomState(4)
    P = np.array([((i + (j % 2) * 0.5 + rs.uniform(0.18, 0.82)) / 5 % 1, (j + rs.uniform(0.2, 0.8)) / 6) for j in range(6) for i in range(5)], np.float32)
    d1, d2, k1 = np.full((M, M), 9, np.float32), np.full((M, M), 9, np.float32), np.zeros((M, M), int)
    for k, (px, py) in enumerate(P):
        dx, dy = (x - px + 0.5) % 1 - 0.5, (y - py + 0.5) % 1 - 0.5
        d = np.hypot(dx, dy * 1.25)
        near = d < d1
        d2 = np.where(near, d1, np.minimum(d2, d))
        d1, k1 = np.where(near, d, d1), np.where(near, k, k1)
    e = d2 - d1 - 0.014 + speck(5, (12, 0.05), (30, 0.05))
    B = sm(0, 0.016, e)
    return pack(B * (0.45 + 0.35 * np.sqrt(np.clip(e / 0.10, 0, 1)) + 0.2 * rs.rand(len(P)).astype(np.float32)[k1]), np.clip(1 - np.abs(e) / 0.008, 0, 1) * 0.85, B, rough=0.3)


@tile
def wood():
    """木板：四块竖板，带木纹和节疤"""
    x, y = xy()
    i = np.floor(x * 4)
    f, r = x * 4 - i, cells(i, i * 0 + 2, 1)
    wob = 0.10 * np.sin((y + r) * math.tau) + 0.05 * np.sin((y * 3 + r * 5) * math.tau)
    kd = np.hypot((f - 0.35 - 0.3 * r) * 1.0, ((y - r + 0.5) % 1 - 0.5) * 3.2)
    g = ((f + wob) * 5 + 1.6 * np.exp(-kd * 5)) % 1
    e = np.minimum(f, 1 - f)
    G = np.maximum(np.clip(1.2 - np.minimum(g, 1 - g) / 0.07, 0, 1) * 0.55, np.clip(1.4 - e / 0.018, 0, 1))
    B = sm(0.012, 0.035, e)
    return pack(B * (0.55 + 0.2 * r + 0.12 * np.sin(g * math.pi)), G, B, rough=0.08)


@tile
def bark():
    """树皮：竖着开裂"""
    x, y = xy()
    u = x * 7 + 0.55 * np.sin(y * math.tau * 2 + np.sin(x * math.tau * 2)) + 0.25 * np.sin(y * math.tau * 5 + 2)
    f = u % 1
    e = np.minimum(f, 1 - f) + 0.10 * np.sin(y * math.tau * 9 + np.floor(u) * 2.4) + speck(8, (10, 0.35))
    B = sm(0.05, 0.16, e)
    return pack(B * (0.4 + 0.6 * np.sqrt(np.clip(e / 0.5, 0, 1))), np.clip(1 - np.abs(e - 0.05) / 0.05, 0, 1) * 0.9, 0.35 + 0.65 * B, rough=0.35)


@tile
def roof():
    """瓦面：筒瓦一垄一垄，v 从屋檐往屋脊"""
    x, y = xy()
    f = (x * 6) % 1
    c = np.abs(f - 0.5) * 2  # 0 筒瓦正中，1 两垄之间的沟
    g = (y * 5 + 0.12 * (1 - c**2)) % 1
    tube = np.sqrt(np.clip(1 - (c / 0.62) ** 2, 0, 1))
    H = np.where(c < 0.62, 0.45 + 0.5 * tube, 0.10 + 0.18 * np.abs(g - 0.5)) - 0.12 * np.clip(1 - g / 0.12, 0, 1)
    G = np.maximum(np.clip(1.3 - np.abs(c - 0.62) / 0.045, 0, 1), np.clip(1.4 - np.minimum(g, 1 - g) / 0.035, 0, 1) * 0.9)
    return pack(H, G, sm(0.66, 0.58, c), rough=0.05)


@tile
def window():
    """花格窗：凸起是窗棂，凹处是窗纸（用 part 发光就像屋里点了灯）"""
    p, w = Pad(), 0.020
    for k in range(5):
        p.stroke([(k / 4, 0), (k / 4, 1)], w)
        p.stroke([(0, k / 4), (1, k / 4)], w)
    for i in range(2):
        for j in range(2):
            c = (0.25 + i / 2, 0.25 + j / 2)
            p.stroke([(c[0] + 0.125 * a, c[1] + 0.125 * b) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1), (-1, -1))], w)
            p.stroke([(c[0] + 0.125 * math.cos(q * math.tau / 24), c[1] + 0.125 * math.sin(q * math.tau / 24)) for q in range(25)], w * 0.8)
    for a in (0, 1):
        p.stroke([(a, 0), (a, 1)], 0.05)
        p.stroke([(0, a), (1, a)], 0.05)
    return relief(p.arr(), dome=0.012)


@tile
def weave():
    """编织：竹篮、草席、布"""
    x, y = xy()
    n = 12
    u, v = x * n, y * n
    over = (np.floor(u) + np.floor(v)) % 2 == 0
    a, b = np.where(over, v % 1, u % 1), np.where(over, u % 1, v % 1)
    H = 0.35 + 0.6 * np.sin(a * math.pi) ** 0.6 * (0.65 + 0.35 * np.sin(b * math.pi))
    G = np.maximum(np.clip(1.3 - np.minimum(a, 1 - a) / 0.09, 0, 1), 0.3 * np.clip(1 - np.abs(a * 3 % 1 - 0.5) / 0.1, 0, 1))
    return pack(H, G, sm(0.02, 0.12, np.minimum(a, 1 - a)), rough=0.05)


@tile
def panel():
    """机械外壳：大小不一的装甲板、铆钉、散热口"""
    a, b, c = Pad(), Pad(), Pad()
    plates = [(0, 0, 0.5, 0.375), (0.5, 0, 0.25, 0.25), (0.75, 0, 0.25, 0.5), (0.5, 0.25, 0.25, 0.25), (0, 0.375, 0.25, 0.375), (0.25, 0.375, 0.25, 0.125), (0.25, 0.5, 0.5, 0.25), (0.75, 0.5, 0.25, 0.25), (0, 0.75, 0.375, 0.25), (0.375, 0.75, 0.375, 0.25), (0.75, 0.75, 0.25, 0.25)]
    for k, (x, y, w, h) in enumerate(plates):
        g, q = 0.007, 0.035
        x0, y0, x1, y1 = x + g, y + g, x + w - g, y + h - g
        a.poly([(x0 + q, y0), (x1, y0), (x1, y1 - q), (x1 - q, y1), (x0, y1), (x0, y0 + q)])
        for px, py in ((x0 + 0.045, y0 + 0.02), (x1 - 0.02, y0 + 0.02), (x0 + 0.02, y1 - 0.02), (x1 - 0.045, y1 - 0.02)):
            b.dot((px, py), 0.0075)
        if k in (0, 6, 9):
            for i in range(5):
                c.rect((x0 + 0.07 + i * 0.045, y0 + h * 0.32), (x0 + 0.092 + i * 0.045, y1 - h * 0.32))
        elif k in (2, 4):
            b.rect((x0 + 0.05, y0 + 0.07), (x1 - 0.05, y1 - 0.07))
    a.d.bitmap((0, 0), c.im, fill=0)
    return relief(a.arr(), b.arr(), dome=[0.010, 0.008], line=0.005, rough=0.05)


# ----------------------------------------------------------------
def make(name):
    ALL[name]().tofile(os.path.join(OUT, name + ".raw"))
    return name


def sheet(names, path):
    """对照图：打上侧光，看凹凸对不对"""
    c, w = 5, 380
    W = Image.new("RGB", (c * w, math.ceil(len(names) / c) * (w + 26)), (40, 40, 44))
    d = ImageDraw.Draw(W)
    for k, f in enumerate(names):
        a = np.fromfile(os.path.join(OUT, f + ".raw"), np.uint8).reshape(N, N, 4)[::-1]
        a = np.asarray(Image.merge("RGBA", [Image.fromarray(a[..., i]).resize((w - 6, w - 6)) for i in range(4)]), np.float32) / 255
        gy, gx = np.gradient(a[..., 0])
        lit = np.clip(0.62 - gx * 7 - gy * 7, 0, 1.2) * a[..., 3]
        rgb = (np.array([0.95, 0.70, 0.25]) * a[..., 2:3] + np.array([0.20, 0.34, 0.40]) * (1 - a[..., 2:3])) * lit[..., None] * (1 - 0.8 * a[..., 1:2])
        x, y = (k % c) * w, (k // c) * (w + 26)
        W.paste(Image.fromarray((np.clip(rgb, 0, 1) * 255).astype(np.uint8)), (x, y))
        d.text((x + 6, y + w), f, fill=(255, 255, 255))
    W.save(path, quality=92)


if __name__ == "__main__":
    args = sys.argv[1:]
    pic = None
    if "--sheet" in args:  # --sheet 后面可以跟图片名，不写就放 out/ornaments.jpg
        i = args.index("--sheet") + 1
        pic = args.pop(i) if i < len(args) and "." in args[i] else os.path.join(HERE, "../out/ornaments.jpg")
        os.makedirs(os.path.dirname(os.path.abspath(pic)), exist_ok=True)
    names = [a for a in args if a != "--sheet"] or list(ALL)
    table = json.load(open(os.path.join(HERE, "../engine/ornaments.json"), encoding="utf8"))
    bad = [n for n in names if n not in ALL] + [n for n in names if n in ALL and n not in table]
    if bad:
        sys.exit(f"没有叫 {'、'.join(bad)} 的纹样（新加的要在 engine/ornaments.json 里登记编号）。可用：{' '.join(ALL)}")
    os.makedirs(OUT, exist_ok=True)
    with ProcessPoolExecutor(4) as ex:
        print("纹样好了：" + " ".join(ex.map(make, names)))
    if pic:
        sheet(names, pic)
        print(os.path.relpath(pic))
