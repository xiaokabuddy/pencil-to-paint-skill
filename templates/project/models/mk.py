"""建模小工具：用 numpy 拼网格，存成 engine 能读的 .bin。

    from mk import *
    m = Mesh()
    lathe(m, [(0, 0), (1, 0), (1.2, 2), (0, 2.4)], c="#d8322a")   # 旋转体
    sweep(m, [(0, 2, 0), (0, 5, 0)], ngon(8, .1), c="#6b3a1e")    # 沿线扫掠
    m.save("umbrella")                                            # → assets/models/umbrella.bin

坐标：y 朝上，z 朝向观众，单位自己定（一个人大约 1.7）。
每个面都可以带：c 颜色、tile 纹样（名字，见 engine/ornaments.json）、size 一格纹样多大、
part 部件号（1–11，K.glow 能让它发光）、w 摆动权重（0 不动，1 摆得最多）。
"""
import json
import math
import os
import struct

import numpy as np

A = np.array
TAU = 2 * math.pi
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
TILES = json.load(open(os.path.join(ROOT, "engine/ornaments.json"), encoding="utf8"))


# ---------------------------------------------------------------- 基本运算
def nrm(v):
    v = np.asarray(v, float)
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)


def smooth(a, b, x):
    t = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def rgb(c):
    """'#ff8800' 或 (1,.5,0) → (r,g,b)"""
    if isinstance(c, str):
        h = c.lstrip("#")
        h = "".join(x * 2 for x in h) if len(h) == 3 else h
        return tuple(int(h[i : i + 2], 16) / 255 for i in (0, 2, 4))
    return c


def mixc(a, b, t):
    """两种颜色混合，t 可以是数组"""
    t = np.asarray(t, float)[..., None]
    return A(rgb(a), float) * (1 - t) + A(rgb(b), float) * t


def ramp(t, stops):
    """[(0,颜色), (.5,颜色), (1,颜色)] 之间渐变"""
    x = [s[0] for s in stops]
    cs = [rgb(s[1]) for s in stops]
    return np.stack([np.interp(t, x, [c[k] for c in cs]) for k in range(3)], -1)


def interp(*pts):
    """interp((0,1),(.5,.8),(1,0)) → 函数，用在 sc / w 上"""
    X, Y = zip(*pts)
    return lambda t: float(np.interp(t, X, Y))


def noise3(p, f=1.0, seed=0):
    """平滑噪声 0..1"""
    p = np.asarray(p, float) * f
    x, y, z, s = p[..., 0], p[..., 1], p[..., 2], seed
    return 0.5 + 0.5 * (
        np.sin(x * 1.7 + 2.1 * np.sin(y * 1.3 + s) + s) * 0.5
        + np.sin(y * 2.3 + 1.7 * np.sin(z * 1.9 + s * 2) + s * 3) * 0.3
        + np.sin(z * 2.9 + 1.3 * np.sin(x * 2.2 + s)) * 0.2
    )


class Rnd:
    """固定种子的随机数：R(a, b) 一个，R(a, b, n) 一串"""

    def __init__(self, seed):
        self.r = np.random.RandomState(seed)

    def __call__(self, a=0.0, b=1.0, n=None):
        return self.r.uniform(a, b, n)


# ---------------------------------------------------------------- 4×4 变换
def tr(x=0, y=0, z=0, s=1.0):
    return A([[s, 0, 0, x], [0, s, 0, y], [0, 0, s, z], [0, 0, 0, 1]], float)


def rotX(a):
    c, s = math.cos(a), math.sin(a)
    return A([[1, 0, 0, 0], [0, c, -s, 0], [0, s, c, 0], [0, 0, 0, 1]], float)


def rotY(a, p=(0, 0, 0), s=1.0):
    c, q = math.cos(a), math.sin(a)
    return A([[c * s, 0, q * s, p[0]], [0, s, 0, p[1]], [-q * s, 0, c * s, p[2]], [0, 0, 0, 1]], float)


def rotZ(a):
    c, s = math.cos(a), math.sin(a)
    return A([[c, -s, 0, 0], [s, c, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]], float)


def basis(p, x, y, z):
    M = np.eye(4)
    M[:3, 0], M[:3, 1], M[:3, 2], M[:3, 3] = x, y, z, p
    return M


def around(a, r, y=0.0, tilt=0.0):
    """放到圆柱面上：局部 x=切向 y=上 z=朝外。花瓣、灯笼、柱子绕一圈摆都用它"""
    o, t, u = A([math.sin(a), 0, math.cos(a)]), A([math.cos(a), 0, -math.sin(a)]), A([0, 1.0, 0])
    z = o * math.cos(tilt) + u * math.sin(tilt)
    return basis(o * r + u * y, t, u * math.cos(tilt) - o * math.sin(tilt), z)


# ---------------------------------------------------------------- 网格
class Mesh:
    def __init__(self):
        self.V, self.N, self.U, self.D, self.C, self.I, self.n = [], [], [], [], [], [], 0

    def add(self, V, N, U, I, c=(1, 1, 1), tile=-1, part=0, w=0):
        """最底层：顶点、法线、纹样坐标、三角索引"""
        V = np.asarray(V, np.float32).reshape(-1, 3)
        k = len(V)
        tile = TILES[tile] if isinstance(tile, str) else tile
        c = np.asarray(rgb(c), np.float32)
        c = np.tile(c, (k, 1)) if c.ndim == 1 else c.reshape(k, -1)[:, :3]
        w = np.full((k, 1), w, np.float32) if np.isscalar(w) else np.asarray(w, np.float32).reshape(-1, 1)
        self.V.append(V)
        self.N.append(nrm(np.asarray(N, np.float32).reshape(-1, 3)).astype(np.float32))
        self.U.append(np.asarray(U, np.float32).reshape(-1, 2))
        self.D.append(np.tile(A([tile, part], np.float32), (k, 1)))
        self.C.append(np.hstack([c, w]).astype(np.float32))
        self.I.append(np.asarray(I, np.uint32).reshape(-1) + self.n)
        self.n += k
        return self

    def grid(self, P, U=None, c=(1, 1, 1), tile=-1, part=0, w=0, flip=False, N=None, size=1.0):
        """曲面：P 是 (a, b, 3) 的点阵。没给 U 就按表面长度铺"""
        P = np.asarray(P, float)
        a, b = P.shape[:2]
        if U is None:
            du = np.linalg.norm(np.diff(P, axis=1), axis=-1).mean(0)
            dv = np.linalg.norm(np.diff(P, axis=0), axis=-1).mean(1)
            U = np.stack(np.broadcast_arrays(np.r_[0, np.cumsum(du)][None] / size, np.r_[0, np.cumsum(dv)][:, None] / size), -1)
        if N is None:
            N = np.cross(np.gradient(P, axis=1), np.gradient(P, axis=0))
            for i, j in zip(*np.where(np.linalg.norm(N, axis=-1) < 1e-12)):  # 收成一点的地方借隔壁的法线
                N[i, j] = N[min(i + 1, a - 1), j] if i < a / 2 else N[max(i - 1, 0), j]
            N = nrm(N)
        N = -N if flip else N
        q = np.arange(a * b).reshape(a, b)
        I = np.stack([q[:-1, :-1], q[:-1, 1:], q[1:, :-1], q[:-1, 1:], q[1:, 1:], q[1:, :-1]], -1)
        c = rgb(c)
        c = c if np.asarray(c).ndim == 1 else np.broadcast_to(np.asarray(c), (a, b, 3)).reshape(-1, 3)
        return self.add(P, N, U, I, c, tile, part, w if np.isscalar(w) else np.broadcast_to(w, (a, b)).reshape(-1))

    def cat(self):
        return tuple(np.concatenate(x) for x in (self.V, self.N, self.U, self.D, self.C, self.I))

    def join(self, o, M=None, part=None, c=None):
        """把另一个 Mesh 放进来，M 是 4×4 变换"""
        V, N, U, D, C, I = o.cat()
        if M is not None:
            M = np.asarray(M, float)
            V, N = V @ M[:3, :3].T + M[:3, 3], nrm(N @ np.linalg.inv(M[:3, :3]))
        if part is not None:
            D = D.copy()
            D[:, 1] = part
        if c is not None:
            C = C.copy()
            C[:, :3] = rgb(c)
        for box, x in zip((self.V, self.N, self.U, self.D, self.C), (V, N, U, D, C)):
            box.append(np.asarray(x, np.float32))
        self.I.append(I + self.n)
        self.n += len(V)
        return self

    def recolor(self, f):
        """按位置/法线整体改颜色：f(V, N, C) → 新颜色。做渐变、做旧、积雪都用它"""
        V, N, U, D, C, I = self.cat()
        C = C.copy()
        C[:, :3] = np.clip(f(V, N, C[:, :3]), 0, 1)
        self.V, self.N, self.U, self.D, self.C, self.I = [V], [N], [U], [D], [C], [I]
        return self

    def reweight(self, f):
        """按位置改摆动权重：f(V) → 0..1"""
        V, N, U, D, C, I = self.cat()
        C = C.copy()
        C[:, 3] = f(V)
        self.V, self.N, self.U, self.D, self.C, self.I = [V], [N], [U], [D], [C], [I]
        return self

    def move(self, f):
        """按位置挪顶点 f(V) → 新 V，再重算法线。扭、弯、鼓、做旧都行"""
        V, N, U, D, C, I = self.cat()
        V = np.asarray(f(V.astype(float)), np.float32)
        T = I.reshape(-1, 3)
        fn = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]])
        O = np.zeros_like(N)
        for k in range(3):
            np.add.at(O, T[:, k], fn)
        s = np.sign((O * N).sum(1, keepdims=True))
        s[s == 0] = 1
        good = np.linalg.norm(O, axis=1, keepdims=True) > 1e-12
        self.V, self.N, self.U, self.D, self.C, self.I = [V], [np.where(good, nrm(O) * s, N).astype(np.float32)], [U], [D], [C], [I]
        return self

    def save(self, name):
        V, N, U, D, C, I = self.cat()
        for k, x in (("顶点", V), ("法线", N), ("纹样坐标", U), ("颜色", C)):
            if not np.isfinite(x).all():
                raise ValueError(f"{name} 的{k}里有无效数值（NaN/无穷大），检查开方和除法")
        lo, hi = V.min(0), V.max(0)
        fmt = lambda v: "(" + ", ".join(f"{x:.2f}" for x in v) + ")"
        used = [k for k, v in TILES.items() if v in set(D[:, 0].astype(int).tolist())]
        need = [k for k in used if not k.startswith("label") and not os.path.exists(os.path.join(ROOT, "assets/ornaments", k + ".raw"))]
        if need:  # 第一次用到的纹样顺手画出来
            import ornaments

            os.makedirs(ornaments.OUT, exist_ok=True)
            for k in need:
                print("画纹样", ornaments.make(k))
        h = json.dumps({"tiles": used, "n": len(V), "i": len(I), "lo": [round(float(x), 4) for x in lo], "hi": [round(float(x), 4) for x in hi]}).encode()
        h += b" " * ((4 - len(h) % 4) % 4)
        d = os.path.join(ROOT, "assets/models")
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, name + ".bin"), "wb") as f:
            f.write(struct.pack("<I", len(h)) + h)
            for x in (V, N, U, D, C):
                f.write(x.astype(np.float32).tobytes())
            f.write(I.astype(np.uint32).tobytes())
        print(f"{name}: {len(V)} 个顶点，{len(I) // 3} 个三角，范围 {fmt(lo)} → {fmt(hi)}")


# ---------------------------------------------------------------- 线和截面
def ngon(n, r=1.0, a=0.0):
    return [(r * math.cos(a + TAU * i / n), r * math.sin(a + TAU * i / n)) for i in range(n)]


def oval(n, a, b):
    return [(a * math.cos(TAU * i / n), b * math.sin(TAU * i / n)) for i in range(n)]


def rrect(w, h, r, n=4):
    """圆角矩形"""
    out = []
    for cx, cy, a in ((w / 2 - r, h / 2 - r, 0), (-w / 2 + r, h / 2 - r, 1), (-w / 2 + r, -h / 2 + r, 2), (w / 2 - r, -h / 2 + r, 3)):
        out += [(cx + r * math.cos((a + k / n) * math.pi / 2), cy + r * math.sin((a + k / n) * math.pi / 2)) for k in range(n + 1)]
    return out


def bezier(*P, n=16):
    """三次贝塞尔，点数 3k+1"""
    P = [A(p, float) for p in P]
    out = []
    for k in range(0, len(P) - 1, 3):
        for i in range(n + (k + 4 >= len(P))):
            t, u = i / n, 1 - i / n
            out.append(u**3 * P[k] + 3 * u * u * t * P[k + 1] + 3 * u * t * t * P[k + 2] + t**3 * P[k + 3])
    return A(out)


def curve(P, n=8, closed=False):
    """过每个点的平滑曲线（Catmull-Rom）"""
    P = [A(p, float) for p in P]
    m = len(P)
    g = (lambda i: P[i % m]) if closed else (lambda i: P[min(max(i, 0), m - 1)])
    out = []
    for i in range(m if closed else m - 1):
        a, b, c, d = g(i - 1), g(i), g(i + 1), g(i + 2)
        for k in range(n):
            t = k / n
            out.append(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t**3))
    return A(out if closed else out + [P[-1]])


def bevel(P, b, n=2, closed=False):
    """折线的每个角按 b 倒圆。P: [(x, y[, 这个角的半径])]"""
    out, m = [], len(P)
    for i, p in enumerate(P):
        r = p[2] if len(p) > 2 else b
        if (not closed and i in (0, m - 1)) or r <= 0:
            out.append((p[0], p[1]))
            continue
        q = A(p[:2], float)
        u, v = A(P[(i - 1) % m][:2], float) - q, A(P[(i + 1) % m][:2], float) - q
        lu, lv = max(np.linalg.norm(u), 1e-9), max(np.linalg.norm(v), 1e-9)
        r = min(r, lu * 0.45, lv * 0.45)
        s, e = q + u / lu * r, q + v / lv * r
        out += [tuple((1 - t) ** 2 * s + 2 * t * (1 - t) * q + t * t * e) for t in np.linspace(0, 1, n + 1)]
    return out


# ---------------------------------------------------------------- 形体
def lathe(m, P, b=0.05, ns=64, c=(1, 1, 1), tile=-1, size=1.0, part=0, w=0, a0=0.0, a1=TAU, ribs=None, M=None):
    """旋转体。P=[(半径, 高)]，角自动倒圆 b；ribs(角度, 高) → 半径倍数（南瓜棱、灯笼骨）"""
    Q = A(bevel(P, b), float)
    Q = Q[np.r_[True, np.linalg.norm(np.diff(Q, axis=0), axis=1) > 1e-7]]
    d = np.diff(Q, axis=0)
    L = np.hypot(d[:, 0], d[:, 1])
    S, sn = np.r_[0, np.cumsum(L)], np.c_[d[:, 1], -d[:, 0]] / L[:, None]
    full = abs(a1 - a0 - TAU) < 1e-6
    turns = (a1 - a0) * Q[:, 0].max() / size
    an, u = np.linspace(a0, a1, ns + 1), np.linspace(0, max(1, round(turns)) if full else turns, ns + 1)
    cuts = [0] + [i for i in range(1, len(sn)) if sn[i] @ sn[i - 1] < 0.8] + [len(sn)]  # 转角大的地方断开，保持硬边
    o = Mesh()
    for a, e in zip(cuts, cuts[1:]):
        q = Q[a : e + 1]
        nn = np.zeros_like(q)
        nn[:-1] += sn[a:e]
        nn[1:] += sn[a:e]
        nn = nrm(nn)
        r = q[:, :1] * np.ones(ns + 1)
        r = r * ribs(an[None], q[:, 1:2]) if ribs else r
        y = np.repeat(q[:, 1:2], ns + 1, 1)
        P3 = np.stack([r * np.sin(an), y, r * np.cos(an)], -1)
        N3 = np.stack([nn[:, :1] * np.sin(an), np.repeat(nn[:, 1:2], ns + 1, 1), nn[:, :1] * np.cos(an)], -1)
        if ribs:
            G = nrm(np.cross(np.gradient(P3, axis=1), np.gradient(P3, axis=0)) + N3 * 1e-9)
            N3 = G * np.sign((G * N3).sum(-1, keepdims=True) + 1e-12)
        U = np.stack(np.broadcast_arrays(u[None], S[a : e + 1][:, None] / size), -1)
        o.grid(P3, U, c, tile, part, w, N=N3)
    return m.join(o, M)


def frames(C, up=(0, 1, 0), closed=False):
    C = A(C, float)
    T = np.gradient(C, axis=0)
    if closed:
        T[0] = T[-1] = C[1] - C[-2]
    T, U, u = nrm(T), np.zeros_like(C), A(up, float)
    if abs(nrm(u) @ T[0]) > 0.98:  # 起始方向和“上”平行，换一个
        u = A([1.0, 0, 0]) if abs(T[0][0]) < 0.9 else A([0, 0, 1.0])
    for i in range(len(C)):
        u = u - T[i] * (u @ T[i])
        u = u / max(np.linalg.norm(u), 1e-9)
        U[i] = u
    return T, U, np.cross(T, U)


def sweep(m, C, sec, sc=1.0, up=(0, 1, 0), twist=0.0, c=(1, 1, 1), tile=-1, size=1.0, part=0, closed=False, cap=True, w=0, hard=0.8, col=None, M=None, face=None):
    """沿线 C 扫掠截面 sec=[(x,y)]。
    sc 粗细：数 / 函数(0..1) / (横向, 纵向)；col 函数(0..1)→颜色；
    face 每个点“上”的方向（贴着曲面走时用）；hard 截面夹角的余弦小于它就保持硬边"""
    C = A(C, float)
    n = len(C)
    t = np.linspace(0, 1, n)
    if face is None:
        T, U, B = frames(C, up, closed)
    else:
        T = np.gradient(C, axis=0)
        if closed:
            T[0] = T[-1] = C[1] - C[-2]
        T, F = nrm(T), np.broadcast_to(A(face, float), C.shape)
        U = nrm(F - T * (F * T).sum(1, keepdims=True))
        B = np.cross(T, U)
    f = lambda g: A([g(x) for x in t], float) if callable(g) else np.full(n, float(g))
    sx, sy = (f(sc[0]), f(sc[1])) if isinstance(sc, tuple) else (f(sc), f(sc))
    tt, W = f(twist), (f(w) if callable(w) else np.full(n, float(w)) if np.isscalar(w) else A(w, float))
    S = A(sec, float)
    S = np.vstack([S, S[:1]])
    d = np.diff(S, axis=0)
    L = np.hypot(d[:, 0], d[:, 1])
    per, nn = np.r_[0, np.cumsum(L)], np.c_[d[:, 1], -d[:, 0]] / np.maximum(L, 1e-9)[:, None]
    if np.sum(S[:-1, 0] * S[1:, 1] - S[1:, 0] * S[:-1, 1]) < 0:
        nn = -nn
    along, k = np.r_[0, np.cumsum(np.linalg.norm(np.diff(C, axis=0), axis=1))], len(nn)
    brk = [i for i in range(k) if nn[i] @ nn[i - 1] < hard]
    groups = [[i % k for i in range(a, b)] + [b % k] for a, b in zip(brk, brk[1:] + [brk[0] + k])] if brk else [list(range(k)) + [0]]
    ca, sa, ms, o = np.cos(tt)[:, None], np.sin(tt)[:, None], float(np.mean((sx + sy) / 2)), Mesh()
    Us, Bs = U * ca + B * sa, B * ca - U * sa
    cols = None if col is None else A([rgb(col(x)) for x in t], float)
    for g in groups:
        no = np.zeros((len(g), 2))
        for j in range(len(g) - 1):
            no[j] += nn[g[j]]
            no[j + 1] += nn[g[j]]
        if not brk:
            no[0] = no[-1] = no[0] + no[-1]
        no, q = nrm(no), S[g]
        P = C[:, None] + Bs[:, None] * (q[:, 0] * sx[:, None])[..., None] + Us[:, None] * (q[:, 1] * sy[:, None])[..., None]
        N = Bs[:, None] * (no[:, 0] / np.maximum(sx, 1e-4)[:, None])[..., None] + Us[:, None] * (no[:, 1] / np.maximum(sy, 1e-4)[:, None])[..., None]
        pu = per[g].copy()
        pu[1:] += per[-1] * (np.cumsum(np.diff(pu) < -1e-9))
        uv = np.stack(np.broadcast_arrays(pu[None] * ms / size, along[:, None] / size), -1)
        o.grid(P, uv, c if cols is None else np.repeat(cols[:, None], len(g), 1), tile, part, np.repeat(W[:, None], len(g), 1), N=N)
    if cap and not closed:
        for e, sg in ((0, -1), (n - 1, 1)):
            if max(sx[e], sy[e]) < 1e-3:
                continue
            q = S[:-1]
            P = C[e] + Bs[e] * (q[:, :1] * sx[e]) + Us[e] * (q[:, 1:] * sy[e])
            o.add(np.vstack([P, P.mean(0)]), np.tile(T[e] * sg, (k + 1, 1)), np.vstack([q, [0, 0]]) * ms / size, [(j, (j + 1) % k, k) for j in range(k)], c if cols is None else cols[e], -1, part, float(W[e]))
    return m.join(o, M)


def _ears(P):
    """平面轮廓切成三角"""
    n = len(P)
    area = sum(P[i][0] * P[(i + 1) % n][1] - P[(i + 1) % n][0] * P[i][1] for i in range(n))
    ix, T = list(range(n)) if area > 0 else list(range(n))[::-1], []
    cr = lambda a, b, c: (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    while len(ix) > 3:
        for k in range(len(ix)):
            i, j, l = ix[k - 1], ix[k], ix[(k + 1) % len(ix)]
            a, b, c = P[i], P[j], P[l]
            if cr(a, b, c) > 1e-14 and not any(cr(a, b, P[q]) >= 0 and cr(b, c, P[q]) >= 0 and cr(c, a, P[q]) >= 0 for q in ix if q not in (i, j, l)):
                T.append((i, j, l))
                ix.pop(k)
                break
        else:
            ix.pop(0)
    return T + ([tuple(ix)] if len(ix) == 3 else [])


def plate(m, P, d, b=0.05, M=None, c=(1, 1, 1), tile=-1, size=1.0, part=0, back=True, w=0, hard=0.7, fit=False):
    """平面轮廓 P=[(x,y)] 挤出 d 厚，正面倒角 b。fit=True 时纹样正好铺满一次（贴字用）"""
    P = A([p[:2] for p in P], float)
    n = len(P)
    if np.sum(P[:, 0] * np.roll(P[:, 1], -1) - np.roll(P[:, 0], -1) * P[:, 1]) < 0:
        P = P[::-1]
    e = nrm(np.roll(P, -1, 0) - P)
    no = np.c_[e[:, 1], -e[:, 0]]
    pn = np.roll(no, 1, 0)
    bis = nrm(no + pn)
    inn = P - bis * (b / np.maximum((bis * no).sum(1), 0.45))[:, None]
    lo, sp = P.min(0), np.maximum(np.ptp(P, 0), 1e-9)
    uv = (lambda q: (q - lo) / sp) if fit else (lambda q: q / size)
    o, T = Mesh(), _ears([tuple(p) for p in inn])
    o.add(np.c_[inn, np.full(n, d)], np.tile([0, 0, 1.0], (n, 1)), uv(inn), T, c, tile, part, w)
    if back:
        o.add(np.c_[P, np.zeros(n)], np.tile([0, 0, -1.0], (n, 1)), P / size, [t[::-1] for t in _ears([tuple(p) for p in P])], c, -1, part, w)
    L = np.r_[0, np.cumsum(np.linalg.norm(np.roll(P, -1, 0) - P, axis=1))] / size
    for i in range(n):
        j = (i + 1) % n
        n0 = nrm(no[i] + pn[i]) if no[i] @ pn[i] > hard else no[i]
        n1 = nrm(no[i] + no[j]) if no[i] @ no[j] > hard else no[i]
        for z0, z1, q0, q1, nz, v in ((0, d - b, P, P, 0, d / size), (d - b, d, P, inn, 1, b / size)):
            o.add([(*q0[i], z0), (*q0[j], z0), (*q1[i], z1), (*q1[j], z1)], [(*n0, nz), (*n1, nz)] * 2, [(L[i], 0), (L[i + 1], 0), (L[i], v), (L[i + 1], v)], [0, 1, 2, 1, 3, 2], c, -1, part, w)
    return m.join(o, M)


def box(m, center, s, c=(1, 1, 1), b=0.03, M=None, tile=-1, size=1.0, part=0, w=0):
    """倒角方块：中心、(宽, 高, 深)。b=0 时六个面都带纹样"""
    if b > 0:
        q = tr(center[0], center[1], center[2] - s[2] / 2)
        x, y = s[0] / 2, s[1] / 2
        return plate(m, [(-x, -y), (x, -y), (x, y), (-x, y)], s[2], min(b, min(s) * 0.3), q if M is None else A(M) @ q, c, tile, size, part, w=w, hard=0.9)
    V, N, U, I, h = [], [], [], [], A(s, float) / 2
    for ax in range(3):
        for sg in (-1, 1):
            n = np.zeros(3)
            n[ax] = sg
            v = A([0, 1.0, 0]) if ax != 1 else A([0, 0, 1.0])  # 竖面的纹样永远朝上
            u, k = np.cross(v, n), len(V)
            for a, e in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                q = n * h + u * h * a + v * h * e
                V.append(q + A(center))
                N.append(n)
                U.append(((q @ u) / size, (q @ v) / size))
            I += [k, k + 1, k + 2, k, k + 2, k + 3]
    return m.join(Mesh().add(V, N, U, I, c, tile, part, w), M)


def beam(m, a, b, w, h, c=(1, 1, 1), tile=-1, size=1.0, bv=0.02, part=0):
    """从 a 到 b 的一根方料：w 宽 h 高"""
    a, b = A(a, float), A(b, float)
    L = np.linalg.norm(b - a)
    x = (b - a) / L
    y = A([0, 1.0, 0]) if abs(x[1]) < 0.95 else A([1.0, 0, 0])
    y = nrm(y - x * (y @ x))
    return box(m, (0, 0, 0), (L, h, w), c, bv, basis((a + b) / 2, x, y, np.cross(x, y)), tile, size, part)


def ball(m, p, r, c=(1, 1, 1), n=20, tile=-1, size=1.0, part=0, sy=1.0, sz=1.0, w=0, M=None):
    a, b = np.linspace(0, TAU, n + 1), np.linspace(-math.pi / 2, math.pi / 2, n // 2 + 1)
    B, Q = np.meshgrid(b, a, indexing="ij")
    N = np.stack([np.cos(B) * np.sin(Q), np.sin(B), np.cos(B) * np.cos(Q)], -1)
    o = Mesh().grid(N * A([r, r * sy, r * sz]), np.stack([Q * r / size, B * r / size], -1), c, tile, part, w, N=nrm(N / A([1, sy, sz])))
    return m.join(o, tr(*p) if M is None else tr(*p) @ A(M))


def torus(m, p, R, r, axis=(0, 1, 0), c=(1, 1, 1), n=48, k=10, **kw):
    ax = nrm(A(axis, float))
    e = nrm(np.cross(ax, (0, 1, 0) if abs(ax[1]) < 0.9 else (1, 0, 0)))
    a = np.linspace(0, TAU, n + 1)[:, None]
    return sweep(m, A(p) + R * (np.cos(a) * e + np.sin(a) * np.cross(ax, e)), ngon(k, r), closed=True, c=c, hard=0.2, face=ax, **kw)


def ribbon(m, C, across, c=(1, 1, 1), edge=None, nu=9, w=0, tile=-1, size=1.0, cup=0.1, part=0):
    """绸带、旗子、花瓣：中线 C，across 半宽方向（可以每点不同）；edge 描边颜色；cup 往里兜多少"""
    C = A(C, float)
    X, u = np.broadcast_to(A(across, float), C.shape), np.linspace(-1, 1, nu)
    Nn, wd = nrm(np.cross(X, nrm(np.gradient(C, axis=0)))), np.linalg.norm(X, axis=1)
    P = C[:, None] + X[:, None] * u[None, :, None] + Nn[:, None] * ((u**2)[None] * wd[:, None] * cup)[..., None]
    L = np.r_[0, np.cumsum(np.linalg.norm(np.diff(C, axis=0), axis=1))]
    cc = np.broadcast_to(A(rgb(c), float), P.shape) if edge is None else np.broadcast_to(mixc(c, edge, smooth(0.80, 0.88, np.abs(u)))[None], P.shape)
    W = w if np.isscalar(w) else np.repeat(A(w, float)[:, None], nu, 1)
    return m.grid(P, np.stack(np.broadcast_arrays((u * wd.mean() / size)[None], (L / size)[:, None]), -1), cc, tile, part, W)


def blades(m, P, D, W, c, w=0.0, bend=0.0, center=None, part=0):
    """一大批小叶（草、竹叶、松针、羽毛）：P 根部 (k,3)，D 方向×长 (k,3)，W 宽，c 一种颜色或 (k,3)。
    center: 整丛的中心，法线从它往外，明暗才像一团而不是一堆碎片"""
    P, D = A(P, float), A(D, float)
    k = len(P)
    W, b = np.broadcast_to(A(W, float), (k,)), np.broadcast_to(A(bend, float), (k,))
    L = np.linalg.norm(D, axis=1)
    T = D / np.maximum(L, 1e-6)[:, None]
    S = np.cross(T, [0, 1.0, 0])
    S[np.linalg.norm(S, axis=1) < 1e-3] = [1, 0, 0]
    S = nrm(S)
    N = nrm(np.cross(S, T))
    mid = P + D * 0.45 + N * (b * L)[:, None]
    V = np.stack([P, mid - S * (W / 2)[:, None], mid + S * (W / 2)[:, None], P + D], 1)
    c = np.broadcast_to(A(rgb(c), float), (k, 3))
    C = np.clip(np.repeat(c[:, None], 4, 1) * A([0.82, 1.0, 1.0, 1.12])[None, :, None], 0, 1)
    of, z = np.random.RandomState(k).uniform(0, 60, (k, 2)), np.zeros(k)
    U = np.stack([of, of + np.c_[-W / 2, L * 0.45], of + np.c_[W / 2, L * 0.45], of + np.c_[z, L]], 1)
    w = np.broadcast_to(A(w, float), (k,))
    NN = np.repeat(N, 4, 0) if center is None else nrm(V.reshape(-1, 3) - A(center, float))
    I = (np.arange(k)[:, None] * 4 + A([0, 2, 1, 1, 2, 3])[None]).reshape(-1)
    return m.add(V, NN, U, I, C.reshape(-1, 3), -1, part, np.stack([w * 0.7, w, w, w], 1).reshape(-1))


def petals(m, P, D, r, c, seed=1, n=5, w=0.0, cup=0.2, heart="#ffdc40"):
    """一大批小花：P 位置，D 朝向，r 半径，c 一种颜色或 (k,3)。n 几瓣"""
    P, D, R = A(P, float), nrm(A(D, float)), Rnd(seed)
    k = len(P)
    X = nrm(np.cross(np.where(np.abs(D[:, 1:2]) < 0.9, A([[0, 1.0, 0]]), A([[1.0, 0, 0]])), D))
    Y, a = np.cross(D, X), R(0, TAU, k)[:, None]
    X, Y = X * np.cos(a) + Y * np.sin(a), Y * np.cos(a) - X * np.sin(a)
    r, w = np.broadcast_to(A(r, float), (k,)), np.broadcast_to(A(w, float), (k,))
    c = np.broadcast_to(A(rgb(c), float), (k, 3))
    ring = ((0.74, -0.44), (1.0, -0.24), (0.93, 0.0), (1.0, 0.24), (0.74, 0.44))  # 一瓣的外沿：(离花心, 角度)，圆头带一个小缺口
    e, q = len(ring), 1 + n + n * len(ring)  # 花心 1 点、瓣与瓣之间的谷 n 点、外沿 n×5 点
    pts = [(0.0, 0.0, 0.10, None)] + [(0.24, j - 0.5, 0.06, 0.62) for j in range(n)] + [(f, j + g, cup * f * f, 1.08 if f > 0.8 else 0.96) for j in range(n) for f, g in ring]
    V, C, U = np.zeros((k, q, 3)), np.zeros((k, q, 3)), np.zeros((k, q, 2))
    for i, (f, g, h, s) in enumerate(pts):
        x, y = f * math.cos(g / n * TAU), f * math.sin(g / n * TAU)
        V[:, i], U[:, i] = P + r[:, None] * (X * x + Y * y + D * h), np.c_[x * r, y * r]
        C[:, i] = rgb(heart) if s is None else c * s
    T = []
    for j in range(n):
        a, b, o = 1 + j, 1 + (j + 1) % n, 1 + n + j * e
        T += [(0, a, b), (a, o, o + 1), (a, o + 1, o + 2), (a, o + 2, b), (b, o + 2, o + 3), (b, o + 3, o + 4)]
    T = A(T).reshape(-1)
    U = U + R(0, 50, (k, 1, 2))
    return m.add(V, np.repeat(D, q, 0), U, (np.arange(k)[:, None] * q + T[None]).reshape(-1), np.clip(C, 0, 1).reshape(-1, 3), -1, 0, np.repeat(w, q))


def label(m, w, h, d, M=None, text="label0", c="#ffd24a", part=0, frame="#8a5a1c", edge=0.08):
    """写字的牌子：w 宽 h 高 d 厚，正面贴 project.js 里 labels 的字（c 是字的颜色，底色在镜头里用 recess 设）。
    project.js 里 labels 的 aspect 要写成 w/h，字才不变形"""
    plate(m, [(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)], d, min(w, h) * 0.02, M, c, text, part=part, fit=True)
    if frame:
        e = min(w, h) * edge
        for x, y, a, b in ((0, h / 2, w + e, e), (0, -h / 2, w + e, e), (-w / 2, 0, e, h + e), (w / 2, 0, e, h + e)):
            box(m, (x, y, d * 0.55), (a, b, d * 1.5), frame, b=e * 0.2, M=M)
    return m
