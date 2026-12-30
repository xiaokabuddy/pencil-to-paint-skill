// 舞台：装模型、摆道具、放碎片，每一帧按时间重摆一遍。镜头文件里拿到的 K 就是这里的工具箱。
import * as THREE from 'three'
import cfg from '../project.js'
import { VERT, FRAG, DEPTH_FRAG, KINDS, NE } from './materials.js'
import { PARTS, SHOTS, partAt, shotAt, shake, camPath, fovPunch, dyeBurst, bleach, dyeAll, hitFx } from './film.js'
import * as util from './util.js'
import ORNAMENTS from './ornaments.json' with { type: 'json' }
const { clamp, smooth, ease, spring, mix, rng, rgb, pal, nor, sub, cross } = util

const v4 = (...a) => ({ value: new THREE.Vector4(...a) }), v3 = (...a) => ({ value: new THREE.Vector3(...a) }), num = value => ({ value })
const pal4 = s => ({ value: pal(s).map(c => new THREE.Vector3(...c)) })

// 全局参数（所有材质共用同一份）。每一帧开始时由 reset() 恢复默认，再由镜头文件改
export const U = {
  T: num(0), PX: num(1), shOn: num(1), front: num(1), uSplit: num(0), camP: v3(), sunDir: v3(-.5, .66, .56), uShade: v3(.20, .09, .42),
  tShadow: num(null), mShadow: num(new THREE.Matrix4()), uVP: num(new THREE.Matrix4()), tOrn: num(null), uOrn: num(new Int32Array(32).fill(-1)),
  uSea: v4(1, 0, 1, 1), uRing: v4(0, 0, -1, 0), uShock: v4(0, 0, -1, 0), hgl: num(new Float32Array(12)), hgc: num([...Array(12)].map(() => new THREE.Vector3(1, .7, .2))),
  uWat: pal4('#050a5c #0333a8 #038fc2 #6bebdb'), uFoam: v3(.95, .98, .94), uArc: num(1),
  uSkL: pal4('#ff6619 #ffa81a #ffdb4d #fff2b8'), uSkH: pal4('#1a299e #e6386b #ff802e #ffd661'), uSkS: v4(.18, .62, 1, 0), uSunD: v4(0, 1, 0, 0), uSunC: v3(1, .97, .8), uHalo: v3(1, .78, .26), uPolar: num(0),
  nE: num(0), eO: num([...Array(NE)].map(() => new THREE.Vector4())), eK: num([...Array(NE)].map(() => new THREE.Vector4())),
}

// ---------- 纹样 ----------
/** 这次渲染用到了哪些纹样，main.js 只装这些 */
export const usedTiles = new Set()
const tileId = t => { if (typeof t !== 'string') return t ?? -1; if (!(t in ORNAMENTS)) throw new Error(`没有叫 ${t} 的纹样，可用：${Object.keys(ORNAMENTS).join(' ')}`); usedTiles.add(t); return ORNAMENTS[t] }

// ---------- 模型文件 ----------
const bins = new Map()
/** 读 assets/models/<name>.bin（models/mk.py 生成） */
export function loadBin(name) {
  if (!bins.has(name)) bins.set(name, (async () => {
    const r = await fetch(`/assets/models/${name}.bin`)
    if (!r.ok) throw new Error(`没有模型 ${name}：先生成 assets/models/${name}.bin。自己建的模型，跑 models/ 里对应的脚本；现成的配角，跑 tools/ff.sh python models/kit.py ${name.replace('_', ':')}；整个项目重建，配角跑 tools/ff.sh python models/kit.py --again`)
    const b = await r.arrayBuffer(), hl = new DataView(b).getUint32(0, true), h = JSON.parse(new TextDecoder().decode(new Uint8Array(b, 4, hl)))
    let o = 4 + hl
    const g = new THREE.BufferGeometry(), f = (k, n) => { g.setAttribute(k, new THREE.BufferAttribute(new Float32Array(b, o, h.n * n), n)); o += h.n * n * 4 }
    f('position', 3); f('normal', 3); f('uv', 2); f('uv1', 2); f('aP', 4); g.setIndex(new THREE.BufferAttribute(new Uint32Array(b, o, h.i), 1)); g.userData = h; (h.tiles || []).forEach(tileId)
    return g
  })())
  return bins.get(name)
}
/** 用函数做网格：fn(u,v) → { p:[x,y,z], c:颜色, uv:[u,v], w:摆动权重 }，u/v 都是 0..1；tile 纹样名，part 部件号 */
export function gridGeo(nu, nv, fn) {
  const n = (nu + 1) * (nv + 1), P = new Float32Array(n * 3), UV = new Float32Array(n * 2), ID = new Float32Array(n * 2), A = new Float32Array(n * 4), I = []
  for (let j = 0, k = 0; j <= nv; j++) for (let i = 0; i <= nu; i++, k++) {
    const q = fn(i / nu, j / nv), c = rgb(q.c || [1, 1, 1])
    P.set(q.p, k * 3); UV.set(q.uv || [q.p[0], q.p[2]], k * 2); ID.set([tileId(q.tile), q.part || 0], k * 2); A.set([...c, q.w || 0], k * 4)
    if (i < nu && j < nv) { const a = k, b = k + 1, c2 = k + nu + 1, d = c2 + 1; I.push(a, c2, b, b, c2, d) }
  }
  const g = new THREE.BufferGeometry(); for (const [k, a, s] of [['position', P, 3], ['uv', UV, 2], ['uv1', ID, 2], ['aP', A, 4]]) g.setAttribute(k, new THREE.BufferAttribute(a, s))
  g.setIndex(I); g.computeVertexNormals(); return g
}
/** 给 three.js 自带的几何体补上这套材质要的属性 */
export function dressGeo(g, color = '#ffffff') {
  const n = g.attributes.position.count, c = rgb(color), A = new Float32Array(n * 4), ID = new Float32Array(n * 2)
  for (let i = 0; i < n; i++) { A.set([...c, 0], i * 4); ID.set([-1, 0], i * 2) }
  g.setAttribute('aP', new THREE.BufferAttribute(A, 4)); g.setAttribute('uv1', new THREE.BufferAttribute(ID, 2)); return g
}

/** 水面某点的高度，和 materials.js 的 seaH() 同一条公式，用来让船跟着浪走 */
export function seaY(x, z) {
  const [amp, sharp, speed] = U.uSea.value.toArray(), T = U.T.value * speed, { sin, exp, hypot } = Math
  const a = x + 1.1 * sin(z * .21 + T * .7), b = z + .9 * sin(x * .17 - T * .6)
  const h = .50 * sin(a * .10 + b * .40 + T * 1.6) + .34 * sin(-a * .31 + b * .25 - T * 1.9 + 1.3) + .20 * sin(a * .60 + b * .48 + T * 2.7) + .16 * sin(a * .83 - b * .71 + T * 3.1 + .4) + .10 * sin(-a * 1.37 - b * 1.10 + T * 3.9 + 2)
  let y = (h + sharp * (h * h - .25)) * amp; const g = U.uRing.value
  if (g.z > 0) { const t = g.z, r = hypot(x - g.x, z - g.y), R = 2.5 + t * 30, w = 2.6 + t * 3.4, on = smooth(0, .06, t), H = g.w * exp(-t * 1.7) * on; y += H * exp(-(((r - R) / w) ** 2)) + .4 * H * exp(-t * 1.5) * exp(-(((r - R * .55) / w) ** 2)) - .45 * g.w * exp(-r * r / 22) * exp(-t * 2.2) * on }
  return y
}

export async function buildWorld(scene, { studio = false, range = null } = {}) {
  const meshes = []   // 场景里的所有网格
  let mid = 0
  function material(kind, own = {}, defs = {}, custom = '') {
    const o = { glslVersion: THREE.GLSL3, defines: { ['KIND_' + kind]: 1, ...defs }, uniforms: { ...U, mid: num(++mid), uFollow: num(0), uFlow: num(0), uSway: v4(0, 0, 0, 0), uFlap: { value: new THREE.Vector2() }, uX: v4(0, 0, 0, 0), uSpl: v4(0, 0, 0, 0), uSurf: v4(26, .06, 0, .5), uRec: v4(0, 0, 0, 0), uMix: v4(0, .8, .4, 0), uPal: pal4('#fff #fff #fff #fff'), uSpk: pal4('#fff #fff'), ...own }, vertexShader: VERT(custom), side: THREE.DoubleSide }
    return [new THREE.ShaderMaterial({ ...o, fragmentShader: FRAG }), new THREE.ShaderMaterial({ ...o, fragmentShader: DEPTH_FRAG })]
  }
  function put(geo, kind, tag, own, { count = 0, defs, custom, shadow = true } = {}) {
    const mats = material(kind, own, defs, custom); let m
    if (count) {
      geo = geo.clone(); const ia = new THREE.InstancedBufferAttribute(new Float32Array(count * 4), 4); geo.setAttribute('iA', ia)
      m = new THREE.InstancedMesh(geo, mats[0], count); m.count = 0; m.userData = { ia, cap: count }
    } else m = new THREE.Mesh(geo, mats[0])
    Object.assign(m.userData, { mats, tag, shadow, u: mats[0].uniforms, on: false }); m.frustumCulled = false; scene.add(m); meshes.push(m); return m
  }

  // ---------- 公用的几样：天空、水面、水花、碎片 ----------
  const sky = put(dressGeo(new THREE.SphereGeometry(1, 48, 32).toNonIndexed()), 'SKY', 'sky', {}, { shadow: false })
  const water = put(gridGeo(460, 460, (a, b) => { const f = q => { const s = q * 2 - 1; return Math.sign(s) * Math.pow(Math.abs(s), 2.1) * 330 }; return { p: [f(a), 0, f(b)] } }), 'WATER', 'water', {}, { shadow: false })
  const crownGeo = gridGeo(420, 36, (a, b) => ({ p: [0, 0, 0], uv: [a, b] }))
  const crowns = [[11, 3.4, 15, 4], [7, 4.4, 26, 5], [16, 2.7, 7, 2.6]].map((s, i) => { const m = put(crownGeo, 'SPLASH', 'splash' + i, {}, { shadow: false }); m.userData.shape = s; return m })
  const MAXDAB = 9000, dabs = put(gridGeo(1, 1, (a, b) => ({ p: [a - .5, b - .5, 0], uv: [a, b] })), 'DAB', 'dab', {}, { count: MAXDAB, shadow: false })
  let nDab = 0

  const X = new THREE.Vector3(), Y = new THREE.Vector3(), Z = new THREE.Vector3(), P3 = new THREE.Vector3(), S3 = new THREE.Vector3(), Q3 = new THREE.Quaternion(), E3 = new THREE.Euler(), M4 = new THREE.Matrix4(), camPos = new THREE.Vector3()
  function pushDab(c, own) { dabs.setMatrixAt(nDab, M4); dabs.userData.ia.setXYZW(nDab, c[0], c[1], c[2], own); nDab++ }
  // 颜料碎片：从一点炸开的一笔一笔，沿速度方向拉长，永远面向镜头
  function drawBurst(b, t) {
    const d = t - b.t; if (d <= 0 || d > b.life) return
    const e = Math.exp(-d * b.drag), dr = (1 - e) / b.drag
    for (const q of b.bits) {
      if (nDab >= MAXDAB) return
      P3.set(...[0, 1, 2].map(i => b.at[i] + q.d[i] * (q.v * dr + b.r0))); P3.y -= b.gravity * d * d
      X.set(q.d[0] * q.v * e, q.d[1] * q.v * e - 2 * b.gravity * d, q.d[2] * q.v * e); const sp = X.length(); X.normalize()
      Z.copy(camPos).sub(P3); if (Z.length() < b.near) continue; Z.normalize(); Y.crossVectors(Z, X).normalize()
      if (d > .3) { const a = q.w + q.sp * (d - .3), k = Math.min(1, (d - .3) * 2); X.multiplyScalar(1 - k + k * Math.cos(a)).addScaledVector(Y, k * Math.sin(a)).normalize(); Y.crossVectors(Z, X).normalize() }
      Z.crossVectors(X, Y); const g = Math.min(1, d * 14) * (1 - smooth(b.life * .7, b.life, d))
      if (g < .01) continue
      M4.makeBasis(X.multiplyScalar(q.s * (1.5 + sp * .045) * g * 1.7), Y.multiplyScalar(q.s * q.as * 3 * g), Z).setPosition(P3); pushDab(q.c, 1)
    }
  }

  // ---------- 每个镜头文件一套自己的道具，互不影响 ----------
  // 编号只跟“文件名+道具名”走：分几份渲染时笔触图案才一致，接口处不会跳
  const nameId = s => { let h = 7; for (const c of s) h = (h * 31 + c.charCodeAt(0)) % 99991; return 200 + h % 1789 }
  function toolbox(file) {
    const props = {}, used = {}, bursts = []
    const get = tag => { const m = props[tag]; if (!m) throw new Error(`${file} 里没有叫「${tag}」的道具，先 await K.mesh('${tag}')`); return m }
    function setLook(m, o) {
      const u = m.userData.u, s = u.uSurf.value, x = u.uMix.value
      if (o.size !== undefined) s.x = o.size; if (o.relief !== undefined) s.y = o.relief; if (o.own !== undefined) s.z = +o.own; if (o.gloss !== undefined) s.w = o.gloss
      if (o.recess) u.uRec.value.set(...rgb(o.recess[0]), o.recess[1] ?? 1)
      if (o.sway) u.uSway.value.set(...o.sway); if (o.flap) u.uFlap.value.set(...o.flap); if (o.x) u.uX.value.set(...o.x, ...[0, 0, 0, 0].slice(o.x.length))
      if (o.follow) u.uFollow.value = { ground: 1, shock: 2, wave: 3 }[o.follow] ?? 0
      if (o.flow) u.uFlow.value = { uv: 0, slope: 1, world: 2 }[o.flow]
      if (o.pal) { pal(o.pal).forEach((c, i) => u.uPal.value[i].set(...c)); x.x = o.palMix ?? 1 } else if (o.palMix !== undefined) x.x = o.palMix
      if (o.light !== undefined) x.y = o.light; if (o.vary !== undefined) x.z = o.vary
      if (o.speck) { x.w = o.speck[0]; u.uSpk.value[0].set(...rgb(o.speck[1])); u.uSpk.value[1].set(...rgb(o.speck[2] || o.speck[1])) }
    }
    function addProp(tag, geo, o = {}) {
      if (props[tag]) throw new Error(`${file} 里「${tag}」装了两次，第二个用 { as: '别的名字' }`)
      const own = {}, defs = {}
      if (o.spine) { const t = new THREE.DataTexture(new Float32Array(256 * 3 * 4), 256, 3, THREE.RGBAFormat, THREE.FloatType); t.needsUpdate = true; own.tSp = num(t); own.spL = num(o.spine); defs.SPINE = 1 }
      const m = put(geo, 'PROP', tag, own, { count: o.count, defs, custom: o.vert, shadow: o.shadow !== false }); m.userData.u.mid.value = nameId(file + tag); setLook(m, o)
      if (o.count) for (let i = 0; i < o.count; i++) m.userData.ia.setXYZW(i, 1, 1, 1, 0)
      return props[tag] = m
    }
    const K = {
      ...util, camPath, fovPunch, dyeBurst, bleach, dyeAll, hitFx, THREE, U, seaY, props,
      /** 装一个模型。o.count>0 表示要摆很多个 */
      async mesh(name, o = {}) { addProp(o.as || name, await loadBin(name), o); return o.as || name },
      /** 用现成几何体当道具：K.geo('tag', new K.THREE.BoxGeometry(1,1,1), { color:'#f00' }) */
      geo(tag, g, o = {}) { addProp(tag, g.attributes.aP ? g : dressGeo(g, o.color), o); return tag },
      /** 用函数做网格：K.grid('tag', 100, 100, (u,v) => ({ p:[x,y,z], c:'#fff' }), {...}) */
      grid(tag, nu, nv, fn, o = {}) { addProp(tag, gridGeo(nu, nv, fn), { flow: 'uv', ...o }); return tag },
      /** 地面：height(x,z) → y。中间密、四周疏 */
      ground(tag, { extent = 300, res = 300, center = [0, 0], height = () => 0, color = null, ...o } = {}) {
        const f = q => { const s = q * 2 - 1; return Math.sign(s) * Math.pow(Math.abs(s), 1.7) * extent }
        addProp(tag, gridGeo(res, res, (a, b) => { const x = center[0] + f(a), z = center[1] + f(b), y = height(x, z); return { p: [x, y, z], c: color ? color(x, z, y) : '#ffffff' } }), { flow: 'world', follow: 'ground', size: 64, gloss: 0, shadow: false, ...o }); return tag
      },
      /** 单件摆放。p 位置，r 旋转 [x,y,z]，s 大小（数或三个数） */
      at(tag, p = [0, 0, 0], r = [0, 0, 0], s = 1) { const m = get(tag); if (m.isInstancedMesh) throw new Error(`「${tag}」是成批的，用 K.put`); m.userData.on = true; m.position.set(...p); m.rotation.set(r[0], r[1], r[2], 'YXZ'); typeof s === 'number' ? m.scale.setScalar(Math.max(s, 1e-4)) : m.scale.set(...s); m.updateMatrixWorld(); return m },
      /** 往一批里加一个。tint=[r,g,b] 乘在模型颜色上；第 4 个数 1 = 这一件已经上色 */
      put(tag, p, r = [0, 0, 0], s = 1, tint = null) {
        if (typeof s === 'number' ? s < .004 : Math.abs(s[1]) < .004) return
        Q3.setFromEuler(E3.set(r[0], r[1], r[2], 'YXZ')); typeof s === 'number' ? S3.setScalar(s) : S3.set(...s); K.putMatrix(tag, M4.compose(P3.set(...p), Q3, S3), tint)
      },
      putMatrix(tag, M, tint = null) {
        const m = get(tag), n = used[tag] || 0; if (!m.isInstancedMesh) throw new Error(`「${tag}」不是成批的，装的时候写 { count: 数量 }`)
        if (n >= m.userData.cap) { if (!m.userData.full) console.warn(`${file}「${tag}」只留了 ${m.userData.cap} 个位置，多的没画出来，把 count 调大`); m.userData.full = true; return }
        m.setMatrixAt(n, M); const c = tint ? rgb(tint) : [1, 1, 1]; m.userData.ia.setXYZW(n, c[0], c[1], c[2], c[3] || 0); used[tag] = n + 1; m.userData.on = true
      },
      /** 改外观：颜色、光泽、摆动…，参数同 K.mesh */
      look(tag, o) { setLook(get(tag), o) },
      /** 让 { spine: 长度 } 的模型沿曲线弯：f(s) s 0→1 从头到尾；fat(s) 粗细；up 起始的上方向；twist(s) 扭转 */
      bend(tag, f, { fat = () => 1, up = [0, 1, 0], twist = () => 0 } = {}) {
        const t = get(tag).userData.u.tSp.value, n = 256, D = t.image.data; let u = up
        for (let i = 0; i < n; i++) {
          const s = i / (n - 1), T = nor(sub(f(Math.max(0, s - .002)), f(Math.min(1, s + .002)))), d = util.dot(u, T); u = nor(util.add(u, T, -d))
          const b = cross(u, T), a = twist(s), v = u.map((q, k) => q * Math.cos(a) + b[k] * Math.sin(a)); D.set([...f(s), 0], i * 4); D.set([...T, 0], (n + i) * 4); D.set([...v, fat(s)], (2 * n + i) * 4)
        } t.needsUpdate = true
      },
      /** 过这几个点的光滑曲线，s 0→1 匀速 */
      curve(points) { const c = new THREE.CatmullRomCurve3(points.map(p => new THREE.Vector3(...p)), false, 'centripetal'); return s => c.getPointAt(clamp(s)).toArray() },

      /** 登记一次颜料爆发（装载时调用一次，到点自动画） */
      burst({ t, at = [0, 0, 0], colors, n = 900, speed = [9, 46], up = 0, dir = null, cone = .5, size = 1, life = 1.7, gravity = 7.5, drag = 2.6, r0 = 1.8, near = 3, seed = bursts.length + 7 }) {
        const r = rng(seed * 31 + 5), D = dir && nor(dir), C = pal(colors)
        bursts.push({ t, at, life, gravity, drag, r0, near, bits: [...Array(n)].map(() => {
          const a = r() * 6.283, u = r() * 2 - 1, q = Math.sqrt(1 - u * u); let d = [Math.cos(a) * q, u, Math.sin(a) * q]
          if (up) d = nor([d[0], Math.abs(d[1]) * up + .05, d[2]]); if (D) d = nor(D.map((v, i) => v + d[i] * cone))
          return { d, v: mix(speed[0], speed[1], Math.pow(r(), 1.7)), c: C[Math.floor(r() * C.length)], s: size * (.35 + .9 * r() * r()), as: .12 + .13 * r(), w: r() * 6.28, sp: (r() - .5) * 14 }
        }) })
      },
      /** 单独一笔颜料：位置、方向、长、宽、颜色（雨丝、雪、花瓣、流光）。own=false 时跟着染色走；离镜头不到 near 就缩小，不糊镜头 */
      dab(p, d, long, wide, color, own = true, near = 1.4) {
        if (nDab >= MAXDAB) return
        P3.set(...p); X.set(...d).normalize(); Z.copy(camPos).sub(P3); const k = near > 0 ? smooth(near * .6, near * 1.6, Z.length()) : 1; if (k < .03) return; Z.normalize(); long *= k; wide *= k; Y.crossVectors(Z, X).normalize(); Z.crossVectors(X, Y); M4.makeBasis(X.multiplyScalar(long), Y.multiplyScalar(wide), Z).setPosition(P3); pushDab(rgb(color), own ? 1 : 0)
      },

      /** 天空。low/high 各 4 个颜色（暗→亮），split 上下交界，sun={dir,r,color,halo}，stars 0..0.05，polar 抬头看天顶时用 */
      sky({ low, high, split, swirl, stars, sun, polar } = {}) {
        sky.userData.on = true; if (low) pal(low).forEach((c, i) => U.uSkL.value[i].set(...c)); if (high) pal(high).forEach((c, i) => U.uSkH.value[i].set(...c))
        const s = U.uSkS.value; if (split) { s.x = split[0]; s.y = split[1] } if (swirl !== undefined) s.z = swirl; if (stars !== undefined) s.w = stars; U.uPolar.value = polar ? 1 : 0
        if (sun) { U.uSunD.value.set(...nor(sun.dir), sun.r ?? .12); if (sun.color) U.uSunC.value.set(...rgb(sun.color)); if (sun.halo) U.uHalo.value.set(...rgb(sun.halo)) }
      },
      /** 水面。colors 4 个（深→浅），waves 浪高，center 网格最密的地方（一般放镜头前面），arcs 铅笔时画一圈圈的弧 */
      water({ y = 0, colors, foam, waves = 1, sharp = 0, speed = 1, foamAmount = 1, center = [0, 0], arcs = true } = {}) {
        water.userData.on = true; water.position.set(center[0], y, center[1]); water.updateMatrixWorld(); U.uSea.value.set(waves, sharp, speed, foamAmount); U.uArc.value = arcs ? 1 : 0
        if (colors) pal(colors).forEach((c, i) => U.uWat.value[i].set(...c)); if (foam) U.uFoam.value.set(...rgb(foam))
      },
      /** 砸进水里：环形巨浪 + 三层水冠。age = t - 鼓点 */
      splash(at, age, { waves = 5.5, size = 1 } = {}) {
        U.uRing.value.set(at[0], at[2], age, waves)
        if (age > 0 && age < 1.35 && size > 0) crowns.forEach(m => { const [h, r, v, l] = m.userData.shape, u = m.userData.u; m.userData.on = true; u.uSpl.value.set(h * size, r * size, v * size, l * size); u.uX.value.set(...at, age) })
      },
      /** 地面冲击波：follow:'ground' 的地面和 follow:'shock' 的道具会跟着起伏 */
      shock(at, age, height = 4.5) { U.uShock.value.set(at[0], at[2], age, height) },
      /** 部件发光：模型里 part=k 的地方亮起来 */
      glow(part, amount, color) { U.hgl.value[part] = amount; if (color) U.hgc.value[part].set(...rgb(color)) },
      /** 太阳方向（指向太阳）、阴影的颜色倾向 */
      sun(dir, shade) { U.sunDir.value.set(...nor(dir)); if (shade) U.uShade.value.set(...rgb(shade)) },
      /** 鼓点一到长出来：先冲过头再落定。dist 离爆点多远（越远越晚），返回 0→1 */
      pop: (t, h, dist = 0, { speed = 250, k = 8, w = 14 } = {}) => spring(t - h - dist / speed, k, w),
      ease, spring,
    }
    return { file, props, used, bursts, K }
  }

  // ---------- 装载 ----------
  const boxes = []
  if (!studio) for (const p of SHOTS) {
    if (range && (p.to < range[0] - .1 || p.from > range[1] + .1)) continue
    const old = PARTS.find(q => q.file === p.file)
    if (old) { PARTS.push({ ...old, from: p.from, to: p.to, shift: p.shift || 0 }); continue }   // 同一个文件用两次（首尾循环）
    const box = toolbox(p.file); boxes.push(box); const made = await (await import(`../shots/${p.file}`)).default(box.K), shots = (Array.isArray(made) ? made : [made]).sort((a, b) => a.t0 - b.t0)
    for (const s of shots) for (const k of ['t0', 't1', 'cam', 'draw']) { if (s[k] === undefined) throw new Error(`${p.file} 的镜头缺 ${k}`); if (k === 't1') s.t1 = util.cut(s.t1) }
    PARTS.push({ file: p.file, from: p.from, to: p.to, shift: p.shift || 0, shots, box })
  }

  function reset(t) {
    U.T.value = t; U.sunDir.value.set(-.5, .66, .56).normalize(); U.uShade.value.set(.20, .09, .42); U.uRing.value.set(0, 0, -1, 0); U.uShock.value.set(0, 0, -1, 0); U.uSea.value.set(1, 0, 1, 1); U.hgl.value.fill(0); U.uSunD.value.w = 0; U.uSkS.value.set(.18, .62, 1, 0); U.uPolar.value = 0; nDab = 0; for (const m of meshes) m.userData.on = false
  }
  function finish(box) {
    for (const k in box.used) { const m = box.props[k], n = box.used[k]; if (!n) continue; m.count = n; m.instanceMatrix.needsUpdate = true; m.userData.ia.needsUpdate = true }
    dabs.count = nDab; dabs.userData.on = nDab > 0; if (nDab) { dabs.instanceMatrix.needsUpdate = true; dabs.userData.ia.needsUpdate = true }
  }
  /** 某一刻的镜头（已经加上鼓点震动） */
  function camera(t) { const [s, u] = shotAt(t); return shake(s.cam(u), u, s.hits, s.shake ?? 1) }
  /** 摆好某一刻的画面，返回 { dye, fx, shadow } */
  function update(t) {
    const box = partAt(t).box, [s, u] = shotAt(t); reset(u); for (const k in box.used) box.used[k] = 0
    camPos.set(...camera(t).p); s.draw(u, box.K); for (const b of box.bursts) drawBurst(b, u); finish(box)
    return { dye: (s.dye ? [].concat(s.dye(u)) : []).filter(Boolean), fx: { imp: 0, blur: .05, white: 0, fog: null, focus: null, ...(s.fx ? s.fx(u) : {}) }, shadow: s.shadow || {} }
  }

  // ---------- 单看模型（tools/view.mjs 用） ----------
  const shelf = toolbox('studio')
  async function show(name, o = {}) {
    if (!shelf.props[name]) await shelf.K.mesh(name, o); reset(1); for (const k in shelf.used) shelf.used[k] = 0
    if (o.count) shelf.K.put(name, [0, 0, 0]); else shelf.K.at(name); if (o.spine) shelf.K.bend(name, s => [0, 0, -s * o.spine]); if (o.glow) for (const [k, v] of Object.entries(o.glow)) shelf.K.glow(+k, 1, v); shelf.K.sky({ low: '#e8dcc2 #efe4cc #f6eeda #fffaf0', high: '#b9cfd8 #cddde2 #dfe9ea #f4f7f4', swirl: .3 }); finish(shelf)
    return shelf.props[name].geometry.userData
  }
  return { meshes, update, camera, show, bursts: () => boxes.flatMap(b => b.bursts) }
}
