"""现成的零件和景物。拿来就用，也可以拆开来改：每个函数都返回一个 Mesh。

    python models/kit.py tree:spring cloud mountain lantern      生成 assets/models/tree_spring.bin …
    python models/kit.py --again                                 把用过的（记在 kit.list）全部重做一遍
    python models/kit.py --list                                  看有哪些

主角道具不要指望这里：每部片子的主角都该自己建（照 references/modeling.md 的办法）。
这里管的是配角：树、山、云、屋子，让画面不空。
"""
import inspect
import sys

from mk import *

GOLD, RED, INK, STONE, WOOD, WHITE = "#ffc733", "#e0211a", "#1f1721", "#d6dbe0", "#80451f", "#faf5e6"
SEASON = {  # 树冠三层颜色（暗→亮）、花心、散叶、树皮
    "spring": (("#c22f5c", "#ff8fab", "#ffd6de"), "#ffdc40", "#80c738", "#573026"),
    "summer": (("#0d5a34", "#2fa04a", "#a5d94b"), None, "#5cbd3e", "#54362a"),
    "autumn": (("#a81e12", "#f0641c", "#ffc23a"), None, "#e8461a", "#4a2c22"),
    "winter": (("#8fb4dc", "#dcebf8", "#ffffff"), None, "#b9d3ea", "#3a2b2e"),
}


# ---------------------------------------------------------------- 草木
def twig(m, P, r0, r1, c, ns=8, bump=0.15, seed=0, n=5, w=0, lob=0, dep=0.16, twist=0.0):
    """一根枝：r0→r1 收细，带疙瘩；lob>0 时截面带棱，像老树干"""
    ph = Rnd(seed)(0, TAU, 4)
    C = curve(P, n)
    an = np.arange(ns) / ns * TAU
    q = 1 + dep * np.cos(lob * an + ph[0]) + dep * 0.45 * np.cos((lob * 2 - 1) * an + ph[1]) if lob else np.ones(ns)
    sweep(m, C, list(zip(q * np.cos(an), q * np.sin(an))), sc=lambda x: (r0 + (r1 - r0) * x**0.8) * (1 + bump * (math.sin(x * 17 + ph[2]) * 0.5 + math.sin(x * 41 + ph[3]) * 0.35)), twist=lambda x: twist * x, c=c, cap=False, hard=0.6 if lob else 0.2, w=w)
    return C


def along(C, t):
    """曲线上 t(0..1) 处的点和方向"""
    x = t * (len(C) - 1)
    i = min(int(x), len(C) - 2)
    return C[i] + (C[i + 1] - C[i]) * (x - i), nrm(C[i + 1] - C[i])


def _limb(R, p, d, L, n, up, wig):
    """折来折去的老枝"""
    P, d = [A(p, float)], nrm(A(d, float))
    for i in range(n):
        side = nrm(np.cross(d, A([0.2, 1, 0.3])))
        d = nrm(d + side * wig * (1 if i % 2 else -1) * R(0.6, 1.2) + A(R(-0.25, 0.25, 3)) * wig + A([0, up, 0]))
        P.append(P[-1] + d * L / n * R(0.8, 1.2))
    return P


def tree(season="spring", seed=5, crown=1.0, bare=0.0):
    """老树，高约 6。season: spring 花 / summer 绿 / autumn 红叶 / winter 积雪；bare 0..1 掉了多少叶子"""
    m, R = Mesh(), Rnd(seed)
    cols, heart, leafc, bark = SEASON[season]
    trunk = [(0, -0.2, 0), (0.20, 0.55, 0.05), (-0.18, 1.20, 0.05), (0.22, 1.95, 0), (0.05, 2.45, -0.05)]
    C, tips = twig(m, trunk, 0.50, 0.30, bark, ns=22, n=6, lob=5, dep=0.2, twist=2.2, seed=seed), []
    for i in range(7):  # 露在土外的根
        a = i / 7 * TAU + R(-0.3, 0.3)
        q = A([math.sin(a), 0, math.cos(a)])
        twig(m, [A([0.08, 0.70, 0.03]) + q * 0.14, q * 0.44 + A([0.03, 0.26, 0]), q * R(0.80, 1.0) + A([0, 0.04, 0]), q * R(1.2, 1.6) + A([R(-0.25, 0.25), -0.12, R(-0.25, 0.25)])], 0.25, 0.04, bark, ns=10, n=4, seed=i, lob=3)
    top = C[-1]
    for i in range(6):
        a, last = i / 6 * TAU + 0.5 + R(-0.3, 0.3), i == 5
        d = A([0.15, 1.4, 0.1]) if last else A([math.sin(a) * 1.05, R(0.6, 1.15), math.cos(a)])
        C1 = twig(m, _limb(R, top - A([0, 0.22 * (i % 3), 0]), d, 2.4 if last else R(2.5, 3.1), 5, 0.02, 0.38), 0.24, 0.075, bark, ns=12, n=4, lob=4, seed=20 + i)
        tips.append((C1, 0.86, 0.35))
        for j in range(4):
            t, b = (j + 1.1) / 4.5, j * 2.4 + i
            p, dd = along(C1, min(t, 1))
            q = 0.090 * (1.15 - 0.4 * t)
            C2 = twig(m, _limb(R, p, dd * 0.55 + A([math.sin(b), R(0, 0.7), math.cos(b)]) * 0.9, R(1.2, 1.8) * (1.1 - 0.25 * t), 4, 0.06, 0.36), q, q * 0.38, bark, ns=6, n=3, seed=50 + i * 9 + j)
            tips.append((C2, 0.5, 0.35 + 0.4 * t))
            for k in range(2):
                p, dd = along(C2, R(0.35, 1.0))
                b = R(0, TAU)
                twig(m, _limb(R, p, dd * 0.6 + A([math.sin(b), R(-0.3, 0.8), math.cos(b)]), R(0.5, 1.0), 3, 0, 0.28), 0.034, 0.013, bark, ns=3, n=2, seed=k)
    # 一团一团的树冠：先放底团，叶子/花开在表面
    ce, puffs, K = A([0.1, 4.3, 0.1]), [], 0
    want = int(70 * crown * (1 - bare))
    while len(puffs) < want and K < want * 30:
        r = R(0.42, 0.66)
        if K % 5 < 2:  # 一部分沿枝条长，一部分把树冠补成圆顶
            a, e = R(0, TAU), R(-0.1, 1.0)
            q, w = A([0.1 + 2.9 * math.sin(a) * math.sqrt(1 - e * e), 3.5 + 2.1 * e, 2.7 * math.cos(a) * math.sqrt(1 - e * e)]), 0.6
        else:
            Cv, t0, w = tips[K % len(tips)]
            p, _ = along(Cv, R(max(t0, 0.55), 1.0))
            q = p + nrm(p - ce) * r * 0.35 + A(R(-0.12, 0.12, 3))
        K += 1
        if all(np.linalg.norm(q - o[0]) > (r + o[1]) * 0.62 for o in puffs):
            puffs.append((q, r, w))
    P, D, S, W = [], [], [], []
    for q, r, w in puffs:
        ball(m, q, r * (0.68 if season in ("spring", "winter") else 0.50), mixc(cols[0], cols[1], R(0.1, 0.6) if heart else R(0, 0.25)), n=9, sy=0.8, w=w)
        n = int(r**2 * {"spring": 95, "summer": 520, "autumn": 460, "winter": 95}[season])
        i, y = np.arange(n) + 0.5, None
        y = 1 - 2 * i / n
        a, e = i * 2.39996 + R(0, 6), np.sqrt(1 - y * y)
        d = nrm(np.c_[np.cos(a) * e, y, np.sin(a) * e] + R(-0.18, 0.18, (n, 3)))
        P.append(q + d * A([1, 0.8, 1]) * r * R(0.74, 0.98, n)[:, None])
        D.append(d)
        S.append(R(0.17, 0.27, n))
        W.append(np.full(n, w))
    if P:
        P, D, S, W = np.vstack(P), np.vstack(D), np.concatenate(S), np.concatenate(W)
        k = len(P)
        light = np.clip(0.35 + 0.45 * D[:, 1] + R(-0.35, 0.45, k), 0, 1)
        cc = np.clip(ramp(light, [(0, cols[0]), (0.45, cols[1]), (1, cols[2])]) * R(0.92, 1.08, k)[:, None], 0, 1)
        if heart:
            petals(m, P, nrm(D + nrm(P - ce) * 0.35), S, cc, seed=seed, w=W, heart=heart)
        elif season == "winter":
            petals(m, P, D + A([0, 0.8, 0]), S * 0.9, cc, seed=seed, w=W * 0.3, cup=0.05, heart="#ffffff")
        else:
            side = nrm(np.cross(D, nrm(A(R(-1, 1, (k, 3))))))
            blades(m, P, nrm(D * 0.35 + side + A([0, -0.2, 0])) * S[:, None] * 1.25, S * 0.80, cc, w=W, bend=0.12, center=ce)
    LP, LD = [], []
    for Cv, t0, w in tips[1:]:
        for _ in range(5):
            p, d = along(Cv, R(0.4, 1.0))
            b = R(0, TAU)
            LP.append(p)
            LD.append(nrm(d * 0.6 + A([math.sin(b), 0.5, math.cos(b)])) * R(0.20, 0.34))
    if season != "winter":
        blades(m, LP, LD, 0.095, np.clip(A(rgb(leafc)) * R(0.8, 1.25, len(LP))[:, None], 0, 1), w=0.8, center=ce)
    return m


def pine(seed=8, snow=0.0):
    """老松，高约 7，一层层的松针伞盖；snow 0..1 积雪"""
    m, R, bark = Mesh(), Rnd(seed), "#80452b"
    C = twig(m, [(0, -0.2, 0), (0.22, 0.75, 0.05), (-0.10, 1.6, 0.12), (-0.42, 2.45, 0), (0.15, 3.3, -0.08), (0.75, 4.0, 0.05), (0.80, 4.9, 0.12), (1.05, 5.5, 0.05)], 0.50, 0.12, "#8f4d33", ns=16, n=7, lob=6, dep=0.12, twist=1.5, seed=2)
    for i in range(7):
        a = i / 7 * TAU + R(-0.25, 0.25)
        q = A([math.sin(a), 0, math.cos(a)])
        twig(m, [A([0.05, 0.70, 0.03]) + q * 0.16, q * 0.44 + A([0, 0.26, 0]), q * R(0.75, 0.95) + A([0, 0.03, 0]), q * R(1.1, 1.6) + A([0, -0.12, 0])], 0.24, 0.04, bark, n=4, seed=i)

    def pad(c, r, w):
        q = 18
        a = np.arange(q + 1) / q * TAU
        rr = r * (1 + 0.09 * np.sin(a * 4 + c[0] * 3) + 0.05 * np.sin(a * 9 + c[1]))
        rr[-1] = rr[0]
        G = np.stack([np.c_[c[0] + np.cos(a) * rr * f, c[1] + y * r + 0 * a, c[2] + np.sin(a) * rr * f * 0.62] for f, y in ((0.02, 0.36), (0.50, 0.27), (0.86, 0.06), (0.55, -0.06), (0.02, -0.02))])
        m.grid(G, None, "#05453a", w=w, flip=True)
        nf, nb = int(14 + 16 * r), 9
        i = np.arange(nf) + 0.6
        f, t = np.sqrt(i / nf), i * 2.39996 + R(0, 6)
        B = np.c_[c[0] + np.cos(t) * f * r * 0.92, c[1] + 0.02 * r + 0.32 * r * (1 - f**2), c[2] + np.sin(t) * f * r * 0.92 * 0.62]
        k = nf * nb
        az = np.tile(np.arange(nb) / nb * TAU, nf) + np.repeat(R(0, 6, nf), nb)
        d = np.c_[np.cos(az), R(0.30, 0.70, k) - np.repeat(f**3, nb) * 0.55, np.sin(az)] + np.repeat(np.c_[np.cos(t) * f, 0 * f, np.sin(t) * f], nb, 0)
        col = mixc("#0a8557", "#3dbd52", np.repeat(R(0, 1, nf), nb))
        col[np.repeat(R(0, 1, nf), nb) > 0.84] = rgb("#8cc742")
        if snow:
            col = np.where((np.repeat(R(0, 1, nf), nb) < snow)[:, None], A(rgb("#f4f9ff")), col)
        blades(m, np.repeat(B, nb, 0), nrm(d) * (0.30 * R(0.8, 1.2, k) * (0.75 + 0.35 * r))[:, None], 0.078, np.clip(col * R(0.85, 1.2, k)[:, None], 0, 1), w=w, center=c - A([0, r * 1.1, 0]))

    for t, P, r, pads in (
        (0.40, [(-1.2, 0.30, 0.35), (-2.4, 0.10, 0.50), (-3.6, 0.42, 0.60)], 0.23, [(0.45, 0.55, 0.62), (0.72, 0.45, 0.85), (1.0, 0.35, 1.05), (0.86, 0.75, 0.60)]),
        (0.34, [(1.0, 0.55, 0.35), (2.0, 0.62, 0.55)], 0.17, [(0.60, 0.35, 0.70), (1.0, 0.30, 0.95)]),
        (0.54, [(1.1, 0.10, -0.45), (2.2, 0.35, -0.35), (3.0, 0.30, -0.10)], 0.17, [(0.55, 0.35, 0.75), (1.0, 0.30, 1.0), (0.80, 0.75, 0.65)]),
        (0.60, [(-1.0, 0.35, -0.55), (-1.9, 0.60, -0.75)], 0.15, [(0.62, 0.35, 0.70), (1.0, 0.30, 0.92)]),
        (0.74, [(-0.9, 0.30, 0.45), (-1.7, 0.35, 0.60)], 0.12, [(0.55, 0.35, 0.60), (1.0, 0.28, 0.85)]),
        (0.82, [(0.9, 0.15, 0.55), (1.6, 0.35, 0.75)], 0.11, [(1.0, 0.28, 0.90), (0.5, 0.3, 0.6)]),
        (0.70, [(0.1, 0.35, 1.0), (0, 0.45, 1.7)], 0.12, [(1.0, 0.28, 0.85)]),
        (1.0, [(0.15, 0.35, 0), (0.35, 0.62, 0)], 0.08, [(1.0, 0.22, 1.05), (0.2, 0.05, 0.80)]),
    ):
        p0, _ = along(C, t)
        C1 = twig(m, [p0] + [p0 + A(q) for q in P], r, r * 0.38, bark, n=5, seed=int(t * 99))
        for f, h, s in pads:
            q, _ = along(C1, f)
            e = q + A([R(-0.22, 0.22), h, R(-0.22, 0.22)])
            twig(m, [q, (q + e) / 2 + A([R(-0.12, 0.12), -0.02, R(-0.1, 0.1)]), e], r * 0.38 + 0.012, 0.025, bark, ns=5, n=3)
            pad(e + A([0, 0.05, 0]), s, 0.25 + 0.55 * f)
    return m


def bamboo(seed=12, n=6):
    """一丛竹子，高约 10"""
    m, R = Mesh(), Rnd(seed)
    for k in range(n):
        a, r0 = k * 2.4 + R(0, 0.5), 0.4 + 0.28 * k
        x, z, h = math.sin(a) * r0, math.cos(a) * r0 * 0.7, R(6.5, 10.5)
        lx, lz = x * 0.9 + R(-0.5, 0.5), z * 0.9 + R(-0.4, 0.4)
        C = curve([(x, -0.2, z), (x + lx * 0.12, h * 0.34, z + lz * 0.12), (x + lx * 0.42, h * 0.70, z + lz * 0.42), (x + lx, h, z + lz)], 30)
        ns, g = int(h / 1.05), "#29992f" if k % 3 else "#66b829"
        node = lambda q, ns=ns: abs((q * ns) % 1 - 0.5) * 2
        w = np.clip(C[:, 1] / 11, 0, 1) ** 1.5
        sweep(m, C, ngon(9), sc=lambda q, r=R(0.17, 0.26): r * (1.05 - 0.55 * q) * (0.95 + 0.05 * node(q) + 0.2 * max(0, (node(q) - 0.86) / 0.14)), col=lambda q, g=g, ns=ns: tuple(mixc(mixc(g, "#9edb4d", 0.45 * q), "#edf29e" if (q * ns) % 1 > 0.5 else "#0d4d29", 1.0 if node(q) > 0.9 else 0.0)), hard=0.1, w=w)
        P, D = [], []
        for i in range(max(2, int(ns * 0.38)), ns + 1):
            q = min((i - 0.5) / ns, 0.995)
            p, _ = along(C, q)
            for _ in range(2 if i < ns else 3):
                a, l = R(0, TAU), R(0.8, 1.8) * (1.25 - 0.5 * q)
                d = A([math.cos(a), 0.55, math.sin(a)])
                B = curve([p, p + d * l * 0.5, p + d * l + A([0, -0.12 * l, 0])], 3)
                sweep(m, B, ngon(4), sc=lambda x: 0.045 - 0.028 * x, c="#4d942e", hard=0.1, cap=False, w=float(np.clip(p[1] / 11, 0, 1) ** 1.5))
                for bp in (B[2], B[3], B[-1], B[-1]):
                    for j in range(3):
                        aa = a + (j - 1) * 0.7 + R(-0.3, 0.3)
                        P.append(bp)
                        D.append(A([math.cos(aa), R(-0.75, -0.2), math.sin(aa)]) * R(0.9, 1.6))
        P = A(P)
        blades(m, P, D, 0.20, np.clip(mixc("#08703a", "#9edb2e", R(0, 1, len(P)) ** 1.3), 0, 1), w=np.clip(P[:, 1] / 9, 0, 1), bend=0.10, center=C[int(len(C) * 0.7)])
    return m


def grass(seed=3, n=46, h=1.1, tip="#d9f266", root="#138049", flowers="#ffd23a"):
    """一丛草，带几朵小花（flowers=None 不要花）"""
    m, R = Mesh(), Rnd(seed)
    a, r = R(0, TAU, n), np.sqrt(R(0, 1, n)) * 0.45
    P, L = np.c_[np.sin(a) * r, 0 * a - 0.05, np.cos(a) * r], h * R(0.5, 1.15, n)
    D = np.c_[np.sin(a) * R(0.1, 0.6, n), np.ones(n), np.cos(a) * R(0.1, 0.6, n)]
    blades(m, P, nrm(D) * L[:, None], 0.10, mixc(root, tip, R(0, 1, n)), w=1.0, bend=0.12, center=(0, -0.6, 0))
    if flowers:
        k = max(3, n // 9)
        for i in range(k):
            p = P[i] + nrm(D[i]) * L[i]
            sweep(m, [P[i], p], ngon(3, 0.012), c=root, cap=False, w=A([0, 1.0]))
        petals(m, P[:k] + nrm(D[:k]) * L[:k, None], D[:k] + A([0, 0, 0.6]), R(0.09, 0.15, k), flowers, w=1.0, heart="#f2671d")
    return m


# ---------------------------------------------------------------- 云、山、石
CLOUD = {
    "blue": [(0, "#2969db"), (0.35, "#73c2fa"), (0.68, "#d6f2ff"), (1, "#fffbf0")],
    "pink": [(0, "#e04275"), (0.35, "#ff94ad"), (0.68, "#ffdedb"), (1, "#fffbf0")],
    "gold": [(0, "#ed801a"), (0.35, "#ffc252"), (0.68, "#fff0b3"), (1, "#fffbf0")],
    "grey": [(0, "#3a4470"), (0.35, "#7d8cb8"), (0.68, "#c3cce0"), (1, "#f4f6fb")],
}


def curl_cloud(m, c, k, z=0.0, pal="blue", rot=0.0, trim=GOLD):
    """一朵卷云头：两边往里卷，中间拱起来。朝 +z"""
    b, ph, P, W = 0.17, np.linspace(0, 1.55 * TAU, 40), [], []
    for s in (1, -1):
        rho, g = 0.50 * np.exp(-b * ph), 1 - math.exp(-TAU * b)
        w = np.where(ph > ph[-1] - TAU * 0.55, np.maximum(rho * g, rho * 0.8), rho * g)
        rc, an = rho - w / 2, math.pi / 2 + s * ph
        P.append(np.c_[-s * 0.54 + rc * np.cos(an), rc * np.sin(an) - 0.02, 0.17 * (1 - rc / 0.5) + 0.10 * np.minimum(ph / 3, 1)])
        W.append(w / 2 * 1.1)
    mid = bezier(tuple(P[0][0]), (-0.30, P[0][0][1] + 0.02, 0), (-0.16, 0.30, -0.02), (0, 0.40, -0.03), (0.16, 0.30, -0.02), (0.30, P[1][0][1] + 0.02, 0), tuple(P[1][0]), n=7)
    C = np.vstack([P[0][::-1], mid[1:-1], P[1]])
    u = np.linspace(0, 1, len(mid))[1:-1]
    hw = np.r_[W[0][::-1], W[0][0] * (1 + 0.10 * np.sin(u * math.pi)), W[1]]
    t, o = np.linspace(0, 1, len(C)), Mesh()
    ball(o, (0, -0.10, -0.12), 0.78, WHITE, n=22, sy=0.60, sz=0.46)
    f = lambda x: float(np.interp(x, t, hw))
    sweep(o, C, ngon(12), sc=(f, lambda x: f(x) * 0.95 + 0.05), up=(0, 0, 1), c=WHITE, hard=0.1)

    def tint(V, N, _):
        return ramp(np.clip(np.abs(N[:, 2]) ** 1.5 * 1.06 - 0.10 + 0.20 * N[:, 1] - 0.70 * np.clip(-V[:, 1] - 0.05, 0, 1), 0, 1), CLOUD[pal])

    o.recolor(tint)
    if trim:
        g = nrm(np.gradient(C, axis=0))
        rim = C + np.c_[-g[:, 1], g[:, 0], 0 * t] * hw[:, None]
        a, e = int(len(C) * 0.10), int(len(C) * 0.90)
        sweep(o, rim[a:e], ngon(6), sc=lambda x: 0.030 * math.sin(math.pi * min(1, max(0, 0.06 + x * 0.88))) ** 0.5 + 0.006, up=(0, 0, 1), c=trim, hard=0.1, cap=False)
    return m.join(o, tr(c[0], c[1], z, k) @ rotZ(rot))


def streak(m, P, w, z=0.0, pal="blue", trim=GOLD):
    """云尾：两头尖的长条。P=[(x,y)]"""
    C, o = curve([(*p, z) for p in P], 8), Mesh()
    sc = interp((0, 0.05 * w), (0.13, 0.7 * w), (0.32, w), (0.7, 0.55 * w), (1, 0.02 * w))
    sweep(o, C, ngon(12), sc=(sc, lambda x: sc(x) * 0.75 + 0.01), up=(0, 0, 1), c=WHITE, hard=0.1)
    m.join(o.recolor(lambda V, N, _: ramp(np.clip(np.abs(N[:, 2]) - 0.06 + 0.12 * N[:, 1], 0, 1), CLOUD[pal])))
    if trim:
        rim = C - A([0, 1, 0]) * A([sc(x) * 0.98 for x in np.linspace(0, 1, len(C))])[:, None]
        sweep(m, rim, ngon(5, 0.038), sc=lambda x: math.sin(math.pi * min(1, 0.1 + x * 0.9)) ** 0.6, up=(0, 0, 1), c=trim, hard=0.1, cap=False)
    return m


def cloud(pals="blue pink gold", trim=GOLD):
    """一组祥云，宽约 8"""
    m, (a, b, c) = Mesh(), (pals.split() * 3)[:3]
    streak(m, [(-4.1, -0.30), (-2.5, -0.02), (-0.6, -0.36), (1.2, -0.08), (3.0, -0.42), (4.4, -0.02)], 0.60, -0.30, a, trim)
    streak(m, [(-3.4, -0.98), (-1.7, -0.62), (0.2, -0.92), (2.1, -0.62), (3.7, -0.95)], 0.50, 0.52, b, trim)
    streak(m, [(-2.2, -1.32), (-0.6, -1.08), (1.1, -1.34), (2.6, -1.12)], 0.34, 0.72, a, trim)
    for x, y, k, z, p, r in ((0, 1.10, 1.80, -0.22, b, 0), (-1.80, 0.62, 1.36, 0.05, a, 0.16), (1.86, 0.56, 1.40, 0, c, -0.14), (0.06, 0.28, 1.34, 0.42, a, 0), (-1.22, -0.12, 0.98, 0.62, c, 0.08), (1.32, -0.16, 0.96, 0.66, b, -0.08)):
        curl_cloud(m, (x, y), k, z, p, r, trim)
    return m


def puff(seed=2, n=26):
    """一团蓬松的云（不要传统卷云的题材用它），宽约 6"""
    m, R = Mesh(), Rnd(seed)
    for i in range(n):
        a, r = i * 2.4, 2.4 * math.sqrt((i + 0.5) / n)
        x, z = math.sin(a) * r, math.cos(a) * r * 0.55
        ball(m, (x, 0.9 * (1 - (r / 2.6) ** 2) * R(0.6, 1.3), z), R(0.65, 1.05) * (1.15 - 0.22 * r), WHITE, n=16, sy=0.86)
    return m.recolor(lambda V, N, _: ramp(np.clip(0.42 + 0.42 * N[:, 1] + 0.16 * V[:, 1], 0, 1), CLOUD["blue"]))


def layered(seed=1, cols="#123aa8 #0d75e6 #08b8c7 #57cc7a #ffd657 #fff7d6", n=5):
    """一层套一层的装饰山，高约 6。cols 从外到里"""
    m, R, cs = Mesh(), Rnd(seed), cols.split()
    for i in range(n):
        side = 0 if i == 0 else (-1) ** i
        x, z = side * (0.9 + 0.55 * (i // 2 + i % 2)) + R(-0.15, 0.15), 0.42 * i
        h, w, ln = (6.1 - 0.9 * i) * R(0.9, 1.08), (1.75 - 0.18 * i) * R(0.92, 1.08), R(-0.25, 0.25)
        s = np.linspace(0, 1, 12)
        X = w * (1 - s**1.25) ** 0.62 * (1 + 0.13 * np.abs(np.sin(s * math.pi * 3.2 + 0.5)))
        out = [(X[j] + ln * h * s[j] ** 1.6 * 0.35, h * s[j]) for j in range(12)] + [(-X[j] * 0.94 + ln * h * s[j] ** 1.6 * 0.35, h * s[j] * 0.97) for j in range(11)][::-1]
        o = Mesh()
        for j, c in enumerate(cs):
            k = 1 - j / (len(cs) + 0.35)
            L = [(px * k**0.92 + ln * h * (1 - k) * 0.02, max(0, py * k**1.05)) for px, py in out]
            for f in (1, -1):
                plate(o, L, (0.42 + 0.17 * j) * w / 1.5, 0.085, np.diag([1.0, 1, f, 1]), c)
        m.join(o, rotY(-0.12 * side, (x, 0, z)))
    return m


def rock(m, x=0, z=0, r=1.0, h=2.0, seed=0, y0=0.0, top="crag", cols=("#2a5fb8", "#0d996b", "#f7dea3"), n=6, rows=9, depth=0.30, lean=(0, 0), edge=GOLD, squash=0.85):
    """一块棱角分明的石头。top：spire 尖 / crag 陡 / flat 平顶 / round 圆石；cols=(顶, 腰, 脚)；edge 给棱描边"""
    R = Rnd(seed)
    sp = R(0.62, 1.38, n)
    an = np.r_[0, np.cumsum(sp / sp.sum() * TAU)]
    val = an[:-1] + np.diff(an) * R(0.36, 0.64, n)
    wa, dr, dv, ph, am = R(-0.2, 0.2, n), R(0.7, 1.35, n), R(0.7, 1.3, n), R(0, TAU, (2, n)), R(0.03, 0.085, (2, n))
    v = np.linspace(0, 1, rows) ** (1.0 if top == "spire" else 0.85)
    prof = np.interp(v, *{"spire": ([0, 0.2, 0.45, 0.7, 0.88, 1], [1, 0.82, 0.6, 0.36, 0.19, 0]), "crag": ([0, 0.3, 0.52, 0.72, 0.88, 1], [1, 0.9, 0.8, 0.55, 0.34, 0]), "flat": ([0, 0.3, 0.7, 0.88, 0.95, 1], [1, 0.95, 0.9, 0.84, 0.7, 0]), "round": ([0, 0.1, 0.3, 0.55, 0.8, 1], [0.7, 0.86, 1, 0.94, 0.62, 0])}[top])

    def line(k, kind):  # kind 0 棱，1 谷：从脚到顶的一条线
        i = k % n
        a = (an[i] if kind == 0 else val[i]) + wa[i] * (1 - v) ** 1.1 + 0.045 * np.sin(v * 7 + ph[kind][i]) + (TAU if k >= n else 0)
        g = 0.40 + 0.60 * smooth(1.0, 0.66, v)
        q = prof * r * (1 + depth * (dr[i] * 0.32 if kind == 0 else -dv[i] * 0.8) * g + am[kind][i] * np.sin(v * 8.5 + ph[kind][i]))
        return np.stack([x + q * np.sin(a) + lean[0] * v**1.5, y0 + h * v, z + squash * q * np.cos(a) + lean[1] * v**1.5], -1)

    c = ramp(v, [(0, cols[2]), (0.42, cols[1]), (0.8, cols[0]), (1, cols[0])])
    for i in range(n):
        for a, b, s in ((line(i, 0), line(i, 1), 0.06), (line(i, 1), line(i + 1, 0), -0.06)):
            f, sh = R(0.35, 0.65), s + R(-0.05, 0.05)
            mid = a + (b - a) * f + A([0, 0, 0]) + nrm(a + b - 2 * A([x, 0, z]) * A([1, 0, 1]))[:, :] * A([1, 0, 1]) * r * 0.05
            for p, q, t in ((a, mid, 0.03), (mid, b, -0.03)):
                m.grid(np.stack([p, q], 1), None, np.clip(np.repeat(c[:, None], 2, 1) * (1 + sh + t), 0, 1), flip=False)
        if edge:
            e = line(i, 0)[int(rows * R(0.1, 0.45)) :]
            sweep(m, e, ngon(4), sc=lambda t: r * 0.018 * (0.4 + math.sin(t * math.pi)), c=edge, cap=False, hard=0.1)
    return m


def crumple(m, k=0.3, seed=0, lo=1.0):
    """整座山揉一下：直边变成有弯有折的石脊。lo 以下不动，免得脚离地"""
    q = seed * 1.7

    def f(V):
        x, y, z = V.T
        g = np.clip(y / lo, 0, 1)
        return np.c_[x + g * k * (np.sin(y * 0.85 + x * 0.45 + q) + 0.4 * np.sin(y * 2.3 + x * 1.7 + q * 2)), y + g * k * 0.4 * np.sin(x * 1.9 + z * 1.3 + q), z + g * k * (0.8 * np.sin(y * 0.75 + z * 0.6 + q + 1) + 0.4 * np.sin(y * 2.1 + z * 1.9 + q * 3))]

    return m.move(f)


def mountain(seed=1, h=11.0, r=3.0, cols=("#0d45c7", "#0d996b", "#f7dea3"), low=("#57c25c", "#e0c261", "#e6a857"), top="spire", trees=True):
    """一座山：主峰加顺着山脊往下一块压一块的石头，高约 h"""
    m, R = Mesh(), Rnd(seed * 7 + 1)
    rock(m, 0, 0, r * 0.5, h, seed, top=top, cols=cols, n=7, rows=13)
    spots = []
    for i in range(6):
        a0, bend = i / 6 * TAU + R(-0.25, 0.25), R(-0.5, 0.5)
        for j in range(4):
            t = (j + 0.75 + R(-0.12, 0.12)) / 4.15
            a, f = a0 + bend * t, 1 - 0.82 * t**0.85
            s, hh = r * (0.40 - 0.10 * t) * R(0.85, 1.2), h * f * R(0.88, 1.1)
            px, pz = math.sin(a) * r * t, math.cos(a) * r * t * 0.85
            rock(m, px, pz, s, hh, seed * 101 + i * 13 + j, top=("flat", "crag", "spire", "crag")[int(R(0, 3.99))], cols=cols if f > 0.6 else (cols[1], low[0], cols[2]) if f > 0.38 else low, n=5, rows=8, lean=(-math.sin(a) * s * 0.7, -math.cos(a) * s * 0.6), edge=GOLD if f > 0.4 else None)
            spots.append((px, hh * 0.95, pz, s))
    crumple(m, 0.30 * r / 3, seed)
    if trees:
        for x, y, z, s in spots[1::3]:
            shrub(m, (x, y * 0.92, z + s * 0.5), s * 0.9, ("#0d7a4d", "#3aa655", "#9ed65c") if R() < 0.65 else ("#e05a86", "#ff9db4", "#ffd9e0"), int(R(0, 999)))
    return m


def shrub(m, p, s, cols=("#0d7a4d", "#3aa655", "#9ed65c"), seed=1):
    """山上的小树、路边的灌木"""
    R, p = Rnd(seed), A(p, float)
    sweep(m, [p - A([0, 0.3 * s, 0]), p + A([0, 0.6 * s, 0])], ngon(5, 0.07 * s), c="#5c3324", cap=False)
    for i in range(6):
        a, r = i / 5 * TAU, (0.36 * s if i < 5 else 0)
        c, q = p + A([math.sin(a) * r, (0.75 + R(-0.1, 0.15) + (0.22 if i == 5 else 0)) * s, math.cos(a) * r]), 0.26 * s
        ball(m, c, q * 0.8, cols[0], n=7, sy=0.8)
        d = nrm(A(R(-1, 1, (16, 3))) + A([0, 0.35, 0.2]))
        petals(m, c + d * q, d, q * 0.62, ramp(np.clip(0.4 + 0.5 * d[:, 1] + R(-0.2, 0.2, 16), 0, 1), [(0, cols[0]), (0.5, cols[1]), (1, cols[2])]), seed, heart=cols[1])
    return m


# ---------------------------------------------------------------- 房子
def snow(m, top=0.10, seed=4, lo=0.24, hi=0.46):
    """给任何模型盖雪：朝上的面抬高、变白，边上留一点蓝。top 雪多厚"""
    V, N, U, D, C, I = m.cat()
    a = smooth(lo, hi, N[:, 1] + 0.30 * (noise3(V, 1.6, seed) - 0.5))
    V, C, k = V.copy(), C.copy(), (0.35 * noise3(V, 2.6, seed + 7))[:, None]
    V[:, 1] += (top * a * (0.55 + 0.9 * noise3(V, 1.1, seed + 3))).astype(np.float32)
    C[:, :3] = C[:, :3] * (1 - a[:, None]) + (A(rgb("#ffffff")) * (1 - k) + A(rgb("#bfd8f5")) * k) * a[:, None]
    m.V, m.N, m.U, m.D, m.C, m.I = [V], [N], [U], [D], [C], [I]
    return m


def tiled_roof(m, n=4, r0=0.1, y0=3.0, r1=3.0, y1=2.0, lift=0.5, ext=0.4, rows=9, tiles=11, c="#1a5775", ridge=RED, trim=GOLD, sag=1.8, turn=0.0):
    """n 角攒尖顶：弧面、一垄垄筒瓦、翘角、瓦当、垂脊。r0/y0 顶上半径和高，r1/y1 檐口半径和高，lift 翘角多高"""
    da, kk, O = TAU / n, math.cos(math.pi / n), Mesh()

    def S(u, v, h=0.0):  # u -1..1 沿檐口，v 0 顶 1 檐
        th, q = u * da / 2, abs(u) ** 3.2 * v**2.6
        r = (r0 + (r1 - r0) * v) * kk / math.cos(th) + ext * q
        return A([r * math.sin(th), y0 + (y1 - y0) * (1 - (1 - v) ** sag) + lift * q + h, r * math.cos(th)])

    us, vs, dark = np.linspace(-1, 1, 13), np.linspace(0, 1, rows), A(rgb(c)) * 0.55
    P = A([[S(u, v) for u in us] for v in vs])
    O.grid(P, None, tuple(dark))
    e = P[-1]
    lo = e + A([0, -0.11, 0]) - nrm(e * A([1, 0, 1])) * 0.05
    O.grid(np.stack([lo, e]), None, trim)
    O.grid(np.stack([np.c_[e[:, 0] * 0.6, np.full(13, y1), e[:, 2] * 0.6], lo]), None, "#85290f", flip=True)
    tw = r1 * math.sin(da / 2) / tiles * 0.62
    for i in range(tiles):
        u = (i + 0.5) / tiles * 2 - 1
        vv = np.linspace(max(0.02, abs(u) * 0.96 - r0 / r1 * 0.6), 1, max(4, rows - 1))
        C = A([S(float(np.clip(u * r1 / max(r0 + (r1 - r0) * v, 1e-6), -1, 1)), v, 0.012) for v in vv])
        T, B = nrm(np.gradient(C, axis=0)), nrm(np.cross(A([0, 1.0, 0]), nrm(C[-1] * A([1, 0, 1]))))
        N = nrm(np.cross(T, B))
        N = N * np.sign(N[:, 1:2])
        t = np.linspace(-1.35, 1.35, 6)
        sn, cs = np.sin(t)[None, :, None], np.cos(t)[None, :, None]
        O.grid(C[:, None] + B * sn * tw * 1.05 + N[:, None] * cs * tw, None, np.clip(A(rgb(c)) * (1.1 if i % 2 else 0.92), 0, 1), N=B * sn + N[:, None] * cs)
        q, a = C[-1] + T[-1] * 0.012, np.arange(8) / 8 * TAU  # 瓦当
        V = np.vstack([q, q + B * np.cos(a)[:, None] * tw * 1.25 + N[-1] * np.sin(a)[:, None] * tw * 1.25])
        O.add(V, np.tile(T[-1], (9, 1)), V[:, :2], [(0, k + 1, (k + 1) % 8 + 1) for k in range(8)], trim)
    C = A([S(1, v, 0.045) for v in np.linspace(0.02, 1, rows + 2)])
    d = nrm(C[-1] - C[-2])
    C = np.vstack([C, C[-1] + d * 0.10 + A([0, 0.05, 0]), C[-1] + d * 0.17 + A([0, 0.14, 0]), C[-1] + d * 0.17 + A([0, 0.25, 0])])
    k = 0.03 * r1 ** 0.8
    sweep(O, C, [(-1, -0.8), (-1, 0.4), (-0.5, 1), (0.5, 1), (1, 0.4), (1, -0.8)], sc=lambda x: k * (1 if x < 0.86 else 1 - (x - 0.86) / 0.14 * 0.75), c=ridge, cap=False, hard=0.75)
    for q in range(3):
        ball(O, S(1, 0.70 + 0.09 * q, 0.045 + k * 1.35), k * 0.7, trim, n=8, sy=1.5)
    for i in range(n):
        m.join(O, rotY(turn + i * da))
    return m


def column(m, x, z, y0, y1, r, c=RED, base=STONE, trim=GOLD):
    """柱子：石础、柱身、两道箍"""
    M = tr(x, 0, z)
    lathe(m, [(0, y0), (r * 1.75, y0), (r * 1.85, y0 + r * 0.7), (r * 1.3, y0 + r * 1.35), (r, y0 + r * 1.5)], r * 0.25, 16, base, M=M)
    lathe(m, [(r, y0 + r * 1.4), (r, y1)], 0, 16, c, M=M)
    for a, b in ((y0 + r * 1.6, y0 + r * 2.1), (y1 - r * 2.0, y1 - r * 0.4)):
        lathe(m, [(r, a), (r * 1.14, a), (r * 1.14, b), (r, b)], 0, 16, trim, M=M)


def wall(m, w, h, M=None, c=RED, door=False, part=1, glow="#ffcc57"):
    """一面带花格窗（或两扇门）的墙，宽 w 高 h，原点在底边正中，朝 +z。part 可以发光，像屋里点灯"""
    f = min(w, h) * 0.045
    box(m, (0, h / 2, 0), (w, h, f * 2), c, f * 0.3, M)
    k = 2 if door else max(2, round(w / h * 2.2))
    for i in range(k):
        x, q = (i + 0.5) / k * w - w / 2, w / k - f * 1.4
        lo, hi = (0.05, 0.94) if door else (0.36, 0.92)
        box(m, (x, h * (lo + hi) / 2, f * 1.3), (q, h * (hi - lo), f), c, f * 0.3, M)
        gy, gh = h * (0.45 if door else lo) + f, h * (hi - (0.45 if door else lo)) - f * 2
        plate(m, [(x - q / 2 + f, gy), (x + q / 2 - f, gy), (x + q / 2 - f, gy + gh), (x - q / 2 + f, gy + gh)], f * 2.2, f * 0.1, M, glow, part=part)
        for j in range(1, 4):
            box(m, (x - q / 2 + f + (q - 2 * f) * j / 4, gy + gh / 2, f * 2.3), (f * 0.35, gh, f * 0.4), c, 0, M)
        for j in range(1, 5):
            box(m, (x, gy + gh * j / 5, f * 2.3), (q - 2 * f, f * 0.35, f * 0.4), c, 0, M)
        if not door:
            box(m, (x, h * 0.18, f * 1.3), (q, h * 0.28, f), c, f * 0.4, M)
            box(m, (x, h * 0.18, f * 1.9), (q * 0.7, h * 0.16, f * 0.5), GOLD, f * 0.2, M)
    if door:
        for s in (-1, 1):
            torus(m, (0, 0, 0), f * 1.1, f * 0.25, (0, 0, 1), GOLD, n=20, k=6, M=(np.eye(4) if M is None else A(M)) @ tr(s * f * 1.6, h * 0.36, f * 2.6))


def pavilion(sides=6, r=2.4, floors=2, tile="#1a5775", ridge=RED):
    """亭子，高约 3.6·r。floors 几层檐"""
    m, da = Mesh(), TAU / sides
    lathe(m, [(r * 1.3, 0), (r * 1.3, 0.16), (r * 1.2, 0.22), (r * 1.2, 0.6), (r * 1.25, 0.66), (r * 1.25, 0.82), (0, 0.84)], 0.03, sides, "#c9d2dc", M=rotY(da / 2))
    y0, y1 = 0.84, 0.84 + r * 0.95
    C = [A([r * math.sin((k + 0.5) * da), 0, r * math.cos((k + 0.5) * da)]) for k in range(sides)]
    for k, a in enumerate(C):
        b = C[(k + 1) % sides]
        u = nrm(b - a)
        column(m, a[0], a[2], y0, y1, r * 0.055, RED)
        for y, w, h, c in ((y1 - 0.15, 0.16, 0.30, "#145c9e"), (y1 - 0.36, 0.10, 0.08, GOLD), (y1 + 0.04, 0.24, 0.08, "#1f9466")):
            beam(m, a + A([0, y, 0]), b + A([0, y, 0]), w, h, c)
        for j in range(9):  # 檐下的花格
            t = (j + 0.5) / 9
            p, h = a + (b - a) * (0.06 + 0.88 * t), 0.34 * (1 - 0.55 * math.sin(t * math.pi))
            beam(m, p + A([0, y1 - 0.40, 0]), p + A([0, y1 - 0.40 - h, 0]), 0.035, 0.05, "#29905c", bv=0)
        if k != sides - 1:  # 栏杆，正面留门
            for h, w, d in ((0.78, 0.10, 0.09), (0.48, 0.055, 0.05), (0.18, 0.07, 0.06)):
                beam(m, a + u * 0.13 + A([0, y0 + h, 0]), b - u * 0.13 + A([0, y0 + h, 0]), d, w, RED, bv=0.01)
            for j in range(1, 8):
                p = a + (b - a) * j / 8
                beam(m, p + A([0, y0, 0]), p + A([0, y0 + 0.76, 0]), 0.05, 0.05, "#cc2e14", bv=0)
    for i in range(3):
        box(m, (0, 0.63 - 0.21 * i - 0.10, r * 1.16 + 0.24 * i), (r * 0.7, 0.21, 0.46), STONE, 0.03)
    y, q = y1, 1.0
    for f in range(floors):
        last = f == floors - 1
        up = r * (0.75 if last else 0.45) * q
        tiled_roof(m, sides, 0.10 if last else r * 0.62 * q, y + 0.3 + up, r * 1.38 * q, y + 0.26, 0.23 * r * q, 0.16 * r * q, tiles=11, c=tile, ridge=ridge)
        if not last:
            lathe(m, [(r * 0.60 * q, y + 0.2 + up), (r * 0.60 * q, y + 0.75 + up)], 0, sides, RED, "brocade", 0.5, M=rotY(da / 2))
        y, q = y + up + 0.45, q * 0.68
    y -= 0.2
    lathe(m, [(0.30, y - 0.1), (0.34, y + 0.06), (0.18, y + 0.2), (0.32, y + 0.45), (0.12, y + 0.72), (0.20, y + 0.9), (0.05, y + 1.2), (0, y + 1.42)], 0.03, 20, GOLD)
    return m


def house(w=4.2, d=2.8, h=2.0, tile="#29576b", walls=RED, white=False):
    """一座瓦房，人字顶，正脊两头翘。宽 w 深 d 墙高 h"""
    m, o = Mesh(), 0.55
    box(m, (0, 0.15, 0), (w + 0.7, 0.30, d + 0.7), "#b8bfca", 0.05)
    for s, c, dd in ((1, w, d), (-1, w, d)):
        M = rotY(0 if s > 0 else math.pi) @ tr(0, 0.3, dd / 2)
        n = 3
        for i in range(n):
            wall(m, c / n - 0.16, h - 0.2, M @ tr((i - 1) * c / n, 0, 0), walls, door=i == 1 and s > 0)
        for i in range(n + 1):
            column(m, (i / n - 0.5) * c * s, s * (dd / 2 + 0.05), 0.3, 0.3 + h, 0.085, walls)
        beam(m, (-c / 2, h + 0.2, s * (dd / 2 + 0.05)), (c / 2, h + 0.2, s * (dd / 2 + 0.05)), 0.16, 0.22, "#145c9e")
    y0, rise = 0.3 + h, d * 0.42
    hw, hl = d / 2 + o, w / 2 + o * 0.8
    for s in (-1, 1):  # 山墙
        zz = np.linspace(-d / 2, d / 2, 9)
        top = [(z, y0 + rise * (1 - abs(z) / hw) ** 1.45) for z in zz]
        plate(m, [(-d / 2, 0.3), (d / 2, 0.3)] + top[::-1], 0.10, 0.02, basis((s * (w / 2 - 0.05), 0, 0), (0, 0, -s), (0, 1, 0), (s, 0, 0)), WHITE if white else "#e8d9b8")

    def S(x, v, s, e=0.0):
        return A([x, y0 + rise + 0.05 - (rise + 0.30) * (1 - (1 - v) ** 1.5) + 0.16 * rise * abs(x / hl) ** 3 + e, s * hw * v])

    xs, vs = np.linspace(-hl, hl, 11), np.linspace(0, 1, 9)
    for s in (1, -1):
        P = A([[S(x, v, s) for x in xs] for v in vs])
        m.grid(P, None, tuple(A(rgb(tile)) * 0.6), flip=s < 0)
        lo = P[-1] + A([0, -0.10, -s * 0.03])
        m.grid(np.stack([lo, P[-1]]), None, GOLD, flip=s < 0)
        m.grid(np.stack([np.c_[lo[:, 0], 0 * xs + y0, 0 * xs + s * (d / 2 - 0.05)], lo]), None, "#6b381f", flip=s < 0)
        nt = round(hl * 2 / 0.26)
        tw = hl / nt * 0.66
        t = np.linspace(-1.35, 1.35, 6)
        sn, cs, B = np.sin(t)[None, :, None], np.cos(t)[None, :, None], A([1.0, 0, 0])
        for i in range(nt):
            C = A([S(-hl + (i + 0.5) / nt * 2 * hl, v, s, 0.012) for v in np.linspace(0.02, 1, 9)])
            T = nrm(np.gradient(C, axis=0))
            N = nrm(np.cross(T, B))
            N = N * np.sign(N[:, 1:2])
            m.grid(C[:, None] + B * sn * tw + N[:, None] * cs * tw, None, np.clip(A(rgb(tile)) * (1.12 if i % 2 else 0.94), 0, 1), N=B * sn + N[:, None] * cs)
            ball(m, C[-1], tw * 1.15, GOLD, n=8, sz=0.5)
        for e in (-1, 1):
            sweep(m, A([S(e * hl, v, s, 0.04) for v in vs]), rrect(0.13, 0.15, 0.03, 1), c=GOLD, hard=0.9)
    C = A([S(x, 0, 1, 0.08) for x in xs])
    sweep(m, C, rrect(0.16, 0.26, 0.04, 1), c=GOLD, hard=0.9)
    for e in (-1, 1):
        p = C[-1] if e > 0 else C[0]
        sweep(m, bezier(p, p + A([e * 0.18, 0.02, 0]), p + A([e * 0.36, 0.18, 0]), p + A([e * 0.28, 0.46, 0]), n=8), rrect(0.15, 0.24, 0.04, 1), sc=lambda x: 1 - 0.55 * x, c=GOLD, hard=0.9)
    return m


def bridge(L=14.0, w=1.6, rise=3.2):
    """石拱桥，沿 x 方向，长 L"""
    m, R = Mesh(), Rnd(3)
    Y = lambda x: 0.35 + rise * np.exp(-((np.asarray(x) / (L * 0.28)) ** 2))
    R0, cy = L * 0.16, -0.1
    arch = lambda x: np.where(np.abs(x) < R0, cy + np.sqrt(np.maximum(0, R0**2 - np.asarray(x) ** 2)), -0.3)
    for s in (-1, 1):
        M = basis((0, 0, s * w), (s, 0, 0), (0, 1, 0), (0, 0, s))
        for j, y0 in enumerate(np.arange(-0.3, rise + 0.3, 0.36)):  # 一块块石头
            x = -L / 2 + (j % 2) * 0.45
            while x < L / 2:
                x0, x1 = x, min(L / 2, x + R(0.75, 1.05))
                x = x1 if x1 < L / 2 else L
                tp, bt = lambda q: float(min(y0 + 0.36, Y(q) - 0.06)), lambda q: float(max(y0, arch(q) + 0.44 * (abs(q) < R0 + 0.3)))
                a, b, c, d = bt(x0), bt(x1), tp(x1), tp(x0)
                if x1 - x0 < 0.08 or (c - b < 0.05 and d - a < 0.05):
                    continue
                q = [(x0 + 0.015, a), (x1 - 0.015, b), (x1 - 0.015, max(c, b + 0.02)), (x0 + 0.015, max(d, a + 0.02))]
                plate(m, [(u * s, v) for u, v in q], 0.10, 0.028, M, np.clip(mixc("#a8bdcc", "#e6d6b8", R()) * R(0.88, 1.08), 0, 1))
        for i in range(17):  # 拱圈
            a0, a1, r1 = math.pi * i / 17 + 0.008, math.pi * (i + 1) / 17 - 0.008, R0 + (0.72 if i == 8 else 0.52)
            plate(m, [(q * math.cos(a) * s, cy + q * math.sin(a)) for q, a in ((R0, a0), (r1, a0), (r1, a1), (R0, a1))], 0.26 if i == 8 else 0.17, 0.035, M, "#f5ebd1" if i % 2 else "#d6dbe0")
        px, z = np.linspace(-L * 0.47, L * 0.47, 13), s * (w - 0.02)
        for i, x in enumerate(px):  # 望柱和栏板
            y = float(Y(x)) + 0.02
            box(m, (x, y + 0.42, z), (0.20, 0.84, 0.20), STONE, 0.025)
            lathe(m, [(0, 0.84), (0.10, 0.84), (0.075, 0.90), (0.13, 0.98), (0.14, 1.07), (0.09, 1.17), (0, 1.25)], 0.02, 12, "#fff0d1", M=tr(x, y, z))
            if i < 12:
                q = np.linspace(x + 0.10, px[i + 1] - 0.10, 5)
                P = [(a * s, float(Y(a)) + 0.14) for a in q] + [(a * s, float(Y(a)) + 0.66) for a in q[::-1]]
                plate(m, P, 0.12, 0.02, basis((0, 0, z - s * 0.06), (s, 0, 0), (0, 1, 0), (0, 0, s)), "#f2ebdb")
                sweep(m, [(a, float(Y(a)) + 0.71, z) for a in q], rrect(0.17, 0.10, 0.03, 1), c="#fff2d9", hard=0.9)
    t = np.linspace(0, math.pi, 25)
    m.grid(A([[(R0 * math.cos(a), cy + R0 * math.sin(a), z) for z in (-w, 0, w)] for a in t]), None, "#6b708f")
    n = round(L * 2)
    for i in range(n):
        x0, x1 = (i / n - 0.5) * L, ((i + 1) / n - 0.5) * L
        box(m, ((x0 + x1) / 2, float(max(Y(x0), Y(x1))) - 0.16, 0), (L / n + 0.02, 0.34, w * 2 + 0.16), "#ebe3d1" if i % 2 else "#d6d6d6", 0.03)
    return m


# ---------------------------------------------------------------- 小件
def lantern(r=0.5, c="#f5240f", tassel=True, text=None):
    """灯笼，球心在原点。part=1 可以点亮；text='label0' 正面贴字"""
    m = Mesh()
    lathe(m, [(0.42 * r, 0.82 * r), (0.86 * r, 0.52 * r), (r, 0), (0.86 * r, -0.52 * r), (0.42 * r, -0.82 * r)], 0.25 * r, 60, c, part=1, ribs=lambda a, y: 1 + 0.035 * np.abs(np.cos(a * 6)))
    for i in range(12):
        a = (i + 0.5) / 12 * TAU
        P = [(q * 1.03 * r * math.sin(a), y * r, q * 1.03 * r * math.cos(a)) for q, y in ((0.42, 0.82), (0.80, 0.58), (0.97, 0.28), (1.0, 0), (0.97, -0.28), (0.80, -0.58), (0.42, -0.82))]
        sweep(m, curve(P, 4), ngon(5, 0.016 * r), c=GOLD, cap=False, hard=0.1)
    for s in (1, -1):
        lathe(m, [(0, 0.78 * r), (0.46 * r, 0.78 * r), (0.46 * r, 1.0 * r), (0, 1.0 * r)] if s > 0 else [(0, -1.0 * r), (0.46 * r, -1.0 * r), (0.46 * r, -0.78 * r), (0, -0.78 * r)], 0.03 * r, 24, GOLD, "fret", 0.55 * r)
    torus(m, (0, 1.12 * r, 0), 0.13 * r, 0.03 * r, (0, 0, 1), GOLD, n=20, k=6)
    if text:
        a = np.linspace(-0.55, 0.55, 13)
        y = np.linspace(-0.62, 0.62, 13)
        q = lambda v: np.interp(np.abs(v), [0, 0.52, 0.82], [1.0, 0.88, 0.5]) * 1.045 * r
        P = A([[(q(v) * math.sin(u), v * r, q(v) * math.cos(u)) for u in a] for v in y])
        m.grid(P, np.stack(np.meshgrid(np.linspace(0, 1, 13), np.linspace(0, 1, 13)), -1), "#ffe08a", text, part=2)
    if tassel:
        ball(m, (0, -1.08 * r, 0), 0.12 * r, "#1f9466", n=14)
        a = np.arange(26) / 26 * TAU
        q = 0.07 * r * (1 + (np.arange(26) % 3) * 0.35)
        blades(m, np.c_[np.sin(a) * q, 0 * a - 1.12 * r, np.cos(a) * q], np.c_[np.sin(a) * q * 0.8, 0 * a - r * 0.95, np.cos(a) * q * 0.8], 0.05 * r, "#ff9f1f", w=1.0)
    return m


def boat(sail=True):
    """木船，头朝 +z，长约 7"""
    m, ns = Mesh(), 21
    t = np.linspace(0, 1, ns)
    e = 2 * t - 1
    b = 1.08 * np.sin(math.pi * np.clip(0.20 + 0.795 * t, 0, 1)) ** 0.62
    ys = 0.98 + np.where(e > 0, 1.05 * np.abs(e) ** 2.4, 0.72 * np.abs(e) ** 2.2)
    yk = np.where(e > 0, 0.80 * np.abs(e) ** 3, 0.42 * np.abs(e) ** 3)
    zz = -3.5 + 7 * t + np.where(e > 0, 0.35 * e**2, -0.25 * e**2)

    def hull(q, off=0.0):
        return np.stack([b * math.sin(q * math.pi / 2) ** 0.72 + off * np.minimum(1, b / 0.4), yk + (ys - yk) * q**1.3 - off * 0.2, zz], -1)

    for s in (-1, 1):
        for i, c in enumerate(("#75381f", "#944d29", "#804021", "#9e572e", "#db2614")):  # 一条条船板
            q0, q1 = i / 5, (i + 1) / 5
            m.grid(np.stack([hull(q0 + 0.012), hull(q0, 0.055), hull((q0 + q1) / 2, 0.030), hull(q1, 0.004)]) * A([s, 1, 1]), None, c, flip=s > 0)
        sweep(m, hull(1.0, 0.02) * A([s, 1, 1]) + A([0, 0.03, 0]), rrect(0.15, 0.11, 0.03, 2), c=GOLD, hard=0.9)
        sweep(m, hull(0.80, 0.05) * A([s, 1, 1]), ngon(6, 0.028), c=GOLD, cap=False)
    P = [(math.sin(q * math.pi / 2) ** 0.72 * b[0], yk[0] + (ys[0] - yk[0]) * q**1.3) for q in np.linspace(0.02, 1, 7)]
    plate(m, P + [(-x, y) for x, y in P[::-1]], 0.10, 0.03, basis((0, 0, zz[0] + 0.02), (-1, 0, 0), (0, 1, 0), (0, 0, -1)), "#994724")
    w = np.maximum(0, b[1:-1] * 0.96 - 0.02)
    deck = lambda f: np.stack([w * f, np.minimum(ys[1:-1] - 0.24, 0.8), zz[1:-1]], -1)
    for i in range(9):
        m.grid(np.stack([deck(-1 + i * 0.2222 + 0.01), deck(-1 + (i + 1) * 0.2222 - 0.01)], 1), None, "#cc8f52" if i % 2 else "#b87a42")
    a = np.linspace(0, math.pi, 17)
    for z0, z1, r in ((-2.45, -1.63, 0.90), (-1.75, -0.91, 0.94), (-1.03, -0.25, 0.98)):  # 竹篷
        arc = lambda k, z: np.c_[r * k * np.cos(a), 0.78 + r * k * 1.08 * np.sin(a) ** 0.85, 0 * a + z]
        m.grid(np.stack([arc(1, z) for z in np.linspace(z0, z1, 4)]), None, "#a87a42", "weave", size=0.8)
        for z in (z0, z1):
            sweep(m, arc(1.02, z), ngon(6, 0.04), c="#703d1f", cap=False)
    if sail:
        sweep(m, [(0, 0.5, 0.85), (0, 3.0, 0.86), (0, 6.9, 0.80)], ngon(10, 0.085), sc=lambda x: 1.1 - 0.5 * x, c="#8f4724")
        ball(m, (0, 6.96, 0.80), 0.11, GOLD, n=12)
        nb, uu = 8, np.linspace(0, 1, 12)

        def S(u, v):
            f, k = 1.45 - 0.55 * v, 1.75 - 0.35 * v
            d = f - (f + k) * u
            bel = 0.42 * math.sin(math.pi * min(1, u * 0.92 + 0.04)) * (1 - 0.35 * v) + 0.075 * abs(math.sin(v * nb * math.pi)) * math.sin(math.pi * min(1, u * 0.9 + 0.05))
            return A([bel + d * 0.224 + 0.10, 1.75 + 4.45 * v + 0.50 * v * (1 - u), 0.85 + d * 0.913])

        for i in range(nb):
            vv = np.linspace(i / nb, (i + 1) / nb, 5)
            m.grid(A([[S(u, v) for u in uu] for v in vv]), None, mixc("#e6661a", "#ffb842", i / (nb - 1)), w=0.1 * np.sin(uu * math.pi)[None])
        for i in range(nb + 1):
            sweep(m, A([S(u, i / nb) for u in np.linspace(-0.02, 1.03, 9)]) + A([0.03, 0, 0]), ngon(6, 0.040 if 0 < i < nb else 0.062), c="#9e2414")
            p = S(1.03, i / nb)
            sweep(m, [p, (p + A([0, 1.6, -3.1])) / 2 - A([0, 0.12, 0]), (0, 1.62, -3.15)], ngon(3, 0.012), c="#dbb87a", cap=False)
    for p, r in (((0, 2.30, -2.95), 0.26), ((0, 2.42, 3.9), 0.18)):
        m.join(lantern(r), tr(*p))
    sweep(m, curve([(0, 1.6, -3.2), (0, 2.7, -3.45), (0, 3.0, -3.15), (0, 2.62, -2.95)], 5), ngon(6, 0.035), c="#803d1f")
    sweep(m, curve([(0, 1.95, 3.6), (0, 2.65, 3.75), (0, 2.64, 3.9)], 5), ngon(5, 0.028), c="#803d1f")
    return m


KIT = {f.__name__: f for f in (tree, pine, bamboo, grass, cloud, puff, layered, mountain, pavilion, house, bridge, lantern, boat)}
if __name__ == "__main__":
    args = sys.argv[1:]
    # 用过哪些配角记在 models/kit.list，换电脑或重建项目时 --again 一次全做出来
    LIST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "kit.list")
    used = open(LIST, encoding="utf-8").read().split() if os.path.exists(LIST) else []
    if not args or args == ["--list"]:
        for k, f in KIT.items():
            print(f"{k}{inspect.signature(f)}\n    {inspect.getdoc(f)}")
        args = []
    elif args == ["--again"]:
        args = used
    for a in args:
        name, _, opt = a.partition(":")
        if name not in KIT:
            sys.exit(f"没有 {name}，可用：{' '.join(KIT)}")
        KIT[name](*([opt] if opt else [])).save(a.replace(":", "_"))
        if a not in used:
            used = sorted([*used, a])
            open(LIST, "w", encoding="utf-8").write("\n".join(used) + "\n")
