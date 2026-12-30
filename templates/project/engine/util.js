// 小工具：插值、向量、随机、颜色。画面只由时间 t 决定，所以这里没有任何状态。
import cfg from '../project.js'

export const FPS = cfg.fps || 30
export const FRAMES = Math.round(cfg.duration * FPS)
export const DUR = FRAMES / FPS

export const TAU = Math.PI * 2
export const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x))
export const mix = (a, b, k) => a + (b - a) * k
/** 平滑台阶：x 从 a 到 b 时，值从 0 到 1 */
export const smooth = (a, b, x) => { const t = clamp((x - a) / (b - a)); return t * t * (3 - 2 * t) }
/** 起步很猛、慢慢到位：d 秒后走完 1-e^(-kd) */
export const ease = (d, k = 6) => d <= 0 ? 0 : 1 - Math.exp(-d * k)
/** 弹簧：冲过头再落定，东西“长出来”时用 */
export const spring = (d, k = 7.5, w = 12) => d <= 0 ? 0 : 1 - Math.exp(-d * k) * Math.cos(d * w)

/** 关键帧曲线：key([[时间, 值], ...]) → t => 值。单调三次插值，不会冲过关键帧 */
export function key(points) {
  const n = points.length
  if (n < 2) return () => points[0][1]
  const h = [], d = [], m = []
  for (let i = 0; i < n - 1; i++) {
    h[i] = points[i + 1][0] - points[i][0]
    if (!(h[i] > 0)) throw new Error(`关键帧时间必须递增：${points[i][0]} → ${points[i + 1][0]}`)
    d[i] = (points[i + 1][1] - points[i][1]) / h[i]
  }
  m[0] = d[0]; m[n - 1] = d[n - 2]
  for (let i = 1; i < n - 1; i++) {
    if (d[i - 1] * d[i] <= 0) { m[i] = 0; continue }
    const a = 2 * h[i] + h[i - 1], b = h[i] + 2 * h[i - 1]
    m[i] = (a + b) / (a / d[i - 1] + b / d[i])
  }
  return x => {
    if (x <= points[0][0]) return points[0][1]
    if (x >= points[n - 1][0]) return points[n - 1][1]
    let i = 0; while (x > points[i + 1][0]) i++
    const t = (x - points[i][0]) / h[i], t2 = t * t, t3 = t2 * t
    return (2 * t3 - 3 * t2 + 1) * points[i][1] + (t3 - 2 * t2 + t) * h[i] * m[i]
      + (3 * t2 - 2 * t3) * points[i + 1][1] + (t3 - t2) * h[i] * m[i + 1]
  }
}
/** 一次写好几条曲线：keys([[t, a, b, c], ...]) → t => [a, b, c] */
export function keys(rows) {
  const fs = rows[0].slice(1).map((_, i) => key(rows.map(r => [r[0], r[i + 1]])))
  return t => fs.map(f => f(t))
}

export const add = (a, b, k = 1) => a.map((v, i) => v + b[i] * k)
export const sub = (a, b) => a.map((v, i) => v - b[i])
export const scale = (a, k) => a.map(v => v * k)
export const len = a => Math.hypot(...a)
export const nor = a => { const l = len(a) || 1; return a.map(v => v / l) }
export const dot = (a, b) => a.reduce((s, v, i) => s + v * b[i], 0)
export const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
export const lerp = (a, b, k) => a.map((v, i) => mix(v, b[i], k))

/** 换景的切点：给鼓点的时间，返回它前面半帧，新画面正好从离鼓点最近的那一帧开始，动态模糊也不会混进两个世界 */
export const cut = t => (Math.round(t * FPS + .01) - .5) / FPS

/** 固定种子的随机数：同一个种子每次、每个渲染进程都得到同一串 */
export const rng = seed => () => {
  seed = seed + 0x6D2B79F5 | 0
  let t = Math.imul(seed ^ seed >>> 15, 1 | seed)
  t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t
  return ((t ^ t >>> 14) >>> 0) / 4294967296
}
/** 随机撒点，互相不挤：region(r) 返回 [x, z] 或 null，gap 是最小间距 */
export function scatter(n, gap, region, seed = 1) {
  const r = rng(seed), out = []
  for (let tries = 0; out.length < n && tries < n * 60; tries++) {
    const p = region(r)
    if (p && out.every(q => Math.hypot(q[0] - p[0], q[1] - p[1]) >= gap)) out.push(p)
  }
  return out
}
/** 平滑噪声 0..1，做地形高低用 */
export function noise(x, y, seed = 0) {
  const h = (a, b) => { const q = Math.sin(a * 127.1 + b * 311.7 + seed * 74.7) * 43758.5453; return q - Math.floor(q) }
  const i = Math.floor(x), j = Math.floor(y), f = x - i, g = y - j, u = f * f * (3 - 2 * f), v = g * g * (3 - 2 * g)
  return mix(mix(h(i, j), h(i + 1, j), u), mix(h(i, j + 1), h(i + 1, j + 1), u), v)
}

/** '#ff8800' 或 [1,.5,0] → [r,g,b]（0..1） */
export const rgb = c => {
  if (Array.isArray(c)) return c
  const s = c.replace('#', ''), f = s.length === 3 ? [...s].map(v => v + v).join('') : s
  return [0, 2, 4].map(i => parseInt(f.slice(i, i + 2), 16) / 255)
}
/** 'pal('#a #b #c')' → [[r,g,b], ...] */
export const pal = s => (typeof s === 'string' ? s.trim().split(/[\s,]+/) : s).map(rgb)
