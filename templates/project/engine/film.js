// 分镜表和“踩点”工具：哪一秒归哪一段、鼓点怎么震镜头、颜色怎么炸开。
import cfg from '../project.js'
import { FPS, DUR, cut, clamp, smooth, ease, keys, add, sub, nor, cross } from './util.js'

/** 已经装进来的分段：{ from, to, shift, shots: [{ t0, t1, cam, draw, ... }] } */
export const PARTS = []

/** 时间 t 归哪一段。第 0 帧的动态模糊会往前探一点点，算第一段的 */
export function partAt(t) {
  const part = t < PARTS[0]?.from && t > PARTS[0].from - 1 / FPS ? PARTS[0] : PARTS.find(p => t >= p.from && t < p.to) || PARTS.find(p => Math.abs(t - p.to) < .51 / FPS)
  if (!part) throw new Error(`${t.toFixed(3)} 秒没有画面：检查 project.js 的 shots 有没有断开`)
  return part
}
/** 返回 [镜头, 该镜头自己的时间]；shift 用来把开头那段的代码接到片尾做循环 */
export function shotAt(t) {
  const part = partAt(t), u = t + part.shift
  return [part.shots.find(s => u < s.t1) || part.shots[part.shots.length - 1], u]
}

/** 鼓点震镜头。hits = [[时间, 力度], ...]，按镜头自己的左右上下抖，0.9 秒内衰减完 */
export function shake(cam, t, hits = [], k = 1) {
  let x = 0, y = 0, r = 0
  for (const [h, a] of hits) {
    const d = t - h
    if (d < 0 || d > .9) continue
    const e = a * Math.exp(-d * 6)
    x += e * Math.sin(d * 88 + h) * .9; y += e * Math.cos(d * 73 + h * 2); r += e * Math.sin(d * 61 + h * 3)
  }
  const f = nor(sub(cam.t, cam.p)), right = nor(cross(f, Math.abs(f[1]) > .97 ? (cam.up || [0, 0, -1]) : [0, 1, 0])), up = cross(right, f)
  const off = (a, b) => add(add([0, 0, 0], right, a * k), up, b * k)
  return { ...cam, p: add(cam.p, off(x * .22, y * .26)), t: add(cam.t, off(x * .35, y * .75)), fov: cam.fov + y * 1.6 * k, roll: (cam.roll || 0) + r * .035 * k }
}

/**
 * 用一张表写镜头：每行 [时间, 位置x,y,z, 看向x,y,z, 视角, 倾斜]。
 * 视角是画面长边的角度（度），竖屏横屏通用；倾斜是弧度，可以不写。
 */
export function camPath(rows, extra = {}) {
  const f = keys(rows.map(r => [...r, 0].slice(0, 9)))
  return t => { const v = f(t); return { p: v.slice(0, 3), t: v.slice(3, 6), fov: v[6], roll: v[7], ...extra } }
}
/** 重鼓前收一下、鼓点一到猛地拉宽、再慢慢回来。加到 fov 上用 */
export const fovPunch = (t, h, { dip = 14, kick = 30, back = 3 } = {}) => t < h
  ? -dip * smooth(h - .22, h - .03, t)
  : (kick + dip) * ease(t - h, 34) * Math.exp(-(t - h) * back) - dip * Math.exp(-(t - h) * 34)

/**
 * 从 at 点炸开的染色。h 是鼓点时间。返回一条染色事件（鼓点前返回 null）。
 * speed 越大铺得越快；0.3 秒内要盖住大半个画面才有冲击力。
 */
export function dyeBurst(at, h, t, { speed = 1, lift = 6, spike = 1, to = 1 } = {}) {
  const d = (t - cut(h)) * speed   // 从离鼓点最近的那一帧就开始铺，不会先闪一帧白纸
  if (d <= 0) return null
  const R = 11 * ease(d, 16) + 150 * d
  return { o: at, R: R + 520 * d * d, to, sky: .95 * ease(d, 14) + 5.2 * d, A: (1.6 + Math.min(R, 40) * .20) * spike, lift }
}
/** 把颜色褪回白描：从 at 往外 dur 秒铺满 reach 远。爆发之前先清空颜色，下一次才炸得响 */
export function bleach(at, h, t, { reach = 160, dur = .7, spike = 5, lift = 0 } = {}) {
  const k = clamp((t - h) / dur)
  return k <= 0 ? null : { o: at, R: reach * k * k * (3 - 2 * k), to: 0, sky: 3.4 * k * k, A: spike, lift }
}
/** 整个画面从一开始就是彩色（或 to:0 全白描） */
export const dyeAll = (to = 1) => ({ o: [0, 0, 0], R: 1e4, to, sky: 9, A: 1, lift: 0 })

/**
 * 画面处理：重击帧和边缘拖影。
 * impact: 哪几记鼓的那一帧画成“黑底白刻线”；只给最重的一两记用，多了会一直闪。
 */
export function hitFx(t, hits = [], { impact = [], base = .05, focus = null, fog = null, white = 0 } = {}) {
  let blur = base
  for (const [h, a] of hits) { const d = t - h; if (d >= 0 && d < 1.2) blur += a * .30 * Math.exp(-d * 4.5) }
  const imp = impact.some(h => t >= cut(h) && t < cut(h) + 1 / FPS) ? 1 : 0
  return { imp, blur, white, focus, ...(fog ? { fog } : {}) }
}

/** project.js 里的分段，起止自动挪到两帧之间，所以那边直接写鼓点的时间就行 */
export const SHOTS = cfg.shots.map(p => ({ ...p, from: p.from > 0 ? cut(p.from) : 0, to: p.to < DUR - 1e-3 ? cut(p.to) : p.to }))
/** 加载时检查：时间有没有断、循环的 shift 是不是整数帧 */
export function checkParts(list = SHOTS) {
  const bad = []
  let at = 0
  for (const p of list) {
    if (Math.abs(p.from - at) > 1e-3) bad.push(`${at.toFixed(3)} → ${p.from.toFixed(3)} 秒之间${p.from > at ? '没有画面' : '重叠了'}（${p.file}）`)
    const f = (p.shift || 0) * FPS
    if (Math.abs(f - Math.round(f)) > .01) bad.push(`${p.file} 的 shift 要是整数帧，用 -片长`)
    at = p.to
  }
  if (at < DUR - 1e-3) bad.push(`${at.toFixed(3)} → ${DUR.toFixed(3)} 秒没有画面`)
  return bad
}
