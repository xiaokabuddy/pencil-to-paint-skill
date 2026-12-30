// 示例：《一盏灯》15 秒。三记重鼓、三样不同的东西、三种不同的运镜，首尾接成一圈。
// 看懂以后整个换掉。规矩见 references/scene-api.md；配的是 tools/test_beat.py --duration 15 的合成鼓点。
//
//   0.0–2.5   铅笔山谷，只有灯笼是红的，慢慢升起
//   2.5 重鼓   灯笼点亮 → 颜色从灯里炸开，群山拔地而起（镜头急退 + 绕）
//   5.0 重鼓   木船从天上砸进湖里 → 环形巨浪（镜头贴水面仰拍）
//   7.5–10    安静段：船滑行、水灯一盏盏放出来、花瓣横着飘（每一秒都有东西在动）
//   10.0 重鼓  冲出云海，几百盏灯同时亮（镜头直冲上天，往下俯看）
//   12.5      颜色从灯笼往外褪成铅笔，镜头推进灯笼，接回第 0 秒
export default async K => {
  const { camPath, fovPunch, dyeBurst, bleach, dyeAll, hitFx, smooth, mix, clamp, cut, rng, scatter, noise, add, TAU } = K
  const H1 = 2.5, H2 = 5.0, H3 = 10.0, C1 = cut(H2), C2 = cut(H3)   // cut()：新画面正好从鼓点那一帧开始

  // ---------- 道具 ----------
  await K.mesh('lantern', { own: true, size: 30, gloss: .8 })                       // 常彩主角：own 表示一直是彩色的
  await K.mesh('lantern', { as: 'lamp', count: 340, size: 20, sway: [0, 0, 0, .05] }) // 成批的小灯
  await K.mesh('mountain', { count: 12, size: 30, gloss: .1, follow: 'shock' })
  await K.mesh('tree_spring', { count: 16, size: 20, gloss: .1, sway: [0, 0, 0, .06], follow: 'shock' })
  await K.mesh('house', { count: 9, size: 22, follow: 'shock' })
  await K.mesh('boat', { size: 24, sway: [0, 0, 0, .05] })
  await K.mesh('cloud', { count: 46, size: 26, gloss: .2 })
  await K.mesh('pavilion', { size: 22 })
  const land = (x, z) => 5 * smooth(9, 34, Math.hypot(x, z + 6)) * noise(x * .09, z * .09, 3) + .5 * noise(x * .3, z * .3, 8)
  K.ground('land', { height: land, extent: 150, pal: '#1c6b3a #3f9d3f #a7cf45 #f2dc6b', light: .62, speck: [.10, '#ff8fb0', '#fff3c4'] })

  // 撒点只在装载时做一次；用固定种子，每次渲染都一样
  const r = rng(7), hills = [...Array(12)].map((_, i) => { const a = -1.9 + i * .345, R = 19 + 11 * r(); return { p: [Math.sin(a) * R, -.8, -4 - Math.cos(a) * R], ry: r() * TAU, s: 1.35 + 1.0 * r(), d: R } })
  const trees = scatter(16, 3.6, q => { const a = q() * TAU, R = 6.5 + q() * 9; return [Math.sin(a) * R, -4 + Math.cos(a) * R] }, 11).filter(p => Math.hypot(p[0] + 3, p[1] - 9) > 7)
  const homes = scatter(9, 5.5, q => { const a = q() * TAU, R = 5 + q() * 9; return [Math.sin(a) * R, -11 + Math.cos(a) * R * .6] }, 23).filter(p => trees.every(t => Math.hypot(p[0] - t[0], p[1] - t[1]) > 3.4) && p[1] < -5)
  const sea = scatter(150, 1.7, q => [(q() - .5) * 52, 0 - q() * 60], 31).filter(p => Math.hypot(p[0] - 9.5, p[1] + 8) > 5 && Math.hypot(p[0] - 2, p[1] + 24) > 5), stars = [...Array(300)].map(() => { const a = r() * TAU, R = 5 + 40 * Math.sqrt(r()); return { p: [Math.sin(a) * R, -16 + 40 * r() * (1 - R / 90), Math.cos(a) * R], w: r() * TAU, s: .7 + .9 * r() } })
  const puffs = [...Array(46)].map((_, i) => { const a = i * 2.4, R = 9 + 5.2 * Math.sqrt(i); return { p: [Math.sin(a) * R, -19 + 4 * r(), Math.cos(a) * R], ry: a + 3.1 * r(), s: 1.3 + 1.2 * r() } })

  // ---------- 颜料碎片：登记一次，到点自己炸 ----------
  const lampAt = t => [.25 * Math.sin(t * 1.3), 2.1 + 2.3 * smooth(-1, H1, t) + 7 * smooth(H1 + .9, H2 + .3, t), .2 * Math.cos(t * 1.1)]
  K.burst({ t: H1, at: lampAt(H1), colors: '#ff2a1a #ff8a1f #ffd23a #fff4cf #ff5f8f', n: 720, speed: [12, 55] })
  K.burst({ t: H2, at: [0, .5, -9], colors: '#0a5fd6 #22b8dc #a8f0ea #ffffff #ffd23a', n: 420, up: 1.6, speed: [10, 42], gravity: 12, size: .8 })
  K.burst({ t: H3, at: [0, -6, 0], colors: '#ffb01f #ff5a1f #ffe58a #ff3d6e #ffffff', n: 1000, speed: [12, 60] })

  const petals = (t, n, box, seed) => { const q = rng(seed); for (let i = 0; i < n; i++) { const a = q(), b = q(), c = q(), w = q() * TAU, x = ((a + t * (.05 + .05 * c)) % 1 - .5) * box[0], y = box[1] * (1 - ((b + t * .07) % 1)) + .3 * Math.sin(t * 2 + w), z = box[3] - c * box[2]; K.dab([x, y, z], [Math.cos(t * 3 + w), .5 * Math.sin(t * 2.3 + w), Math.sin(t * 3 + w)], .30, .17, i % 3 ? '#ff9fc0' : '#fff0f4', false) } }

  return [
    { // ==================== 山谷 ====================
      t0: -1, t1: C1, hits: [[H1, .8]],
      cam: camPath([
        // 时间   位置                看向              视角  倾斜
        [-1.0,  .4, 2.6, 2.3,     0, 2.35, 0,        62,  0],
        [0.0,   .9, 1.9, 5.2,     0, 3.0, 0,         66,  .02],
        [1.6,   1.5, 1.2, 7.4,    0, 4.2, -1,        72, -.03],
        [H1,    1.1, 2.4, 6.4,    0, 4.5, 0,         58,  0],
        [H1 + .35, -2.6, 2.9, 13.5, 0, 6.2, -4,      92,  .06],
        [4.2,  -7.5, 4.8, 13.0,   0, 7.6, -5,        84, -.02],
        [H2,   -8.2, 8.0, 10.0,   0, 10.4, -3,       70, -.10],
      ]),
      dye: t => [dyeBurst(lampAt(H1), H1, t)],
      fx: t => hitFx(t, [[H1, 1]], { impact: [H1], focus: lampAt(t) }),
      draw(t) {
        const g = K.pop(t, H1, 0, { k: 5 })
        K.sky({ low: '#ff8a4a #ffb860 #ffdf95 #fff4d2', high: '#1546b8 #2f86dc #74c6e8 #d9f1ea', split: [.12, .60], sun: { dir: [-.45, .30, -.85], r: .10 } })
        K.sun([-.55, .55, .62])
        K.at('land'); K.shock([0, 0, 0], t - H1, 1.3)
        for (const h of hills) { const k = K.pop(t, H1, h.d); K.put('mountain', h.p, [0, h.ry, 0], [h.s, h.s * (.42 + .75 * k), h.s]) }   // 鼓点一到，山往上长
        for (const [i, p] of trees.entries()) { const k = K.pop(t, H1, Math.hypot(...p)); K.put('tree_spring', [p[0], land(...p) - .1, p[1]], [0, i * 2.1, 0], .62 + .30 * k) }
        for (const [i, p] of homes.entries()) K.put('house', [p[0], land(...p), p[1]], [0, Math.atan2(-p[0], 6 - p[1]) + .3 * Math.sin(i * 7), 0], .95)
        K.at('lantern', lampAt(t), [.10 * Math.sin(t * 2.1), t * .5, .12 * Math.sin(t * 1.7)], 1.5 + .5 * g); K.glow(1, smooth(H1 - .05, H1 + .05, t) * .38, '#ff8a1f')
        petals(t, 90, [34, 13, 22, 9], 5)
      },
    },
    { // ==================== 湖面 ====================
      t0: C1, t1: C2, hits: [[H2, 1]],
      cam: camPath([
        [C1,       2.0, 4.6, 9.0,   0, 5.0, -9,    58,  .04],
        [H2 + .30, 4.5, 7.4, 13.5,  0, 4.4, -9,    86,  .05],   // 退到水冠外面、抬到浪头上面，不然整屏都是水
        [H2 + .75, 7.5, 6.6, 10.5,  0, 3.6, -9.5,  84, -.04],
        [6.5,      9.5, 2.6, 1.5,   0, 3.4, -10.5, 80, -.05],
        [7.6,      9.5, 1.3, -8.0,  0, 3.2, -12,   76, -.02],
        [9.0,      4.6, 1.6, -22.5, 0, 3.6, -13,   78,  .02],
        [C2,      -.6, 3.4, -25.0,  0, 9.5, -14,   88,  .10],
      ]),
      dye: t => [dyeBurst([0, 0, -9], H2 - .05, t, { lift: 10 })],
      fx: t => hitFx(t, [[H2, 1]], { focus: [0, 2, -9] }),
      draw(t) {
        const fall = clamp((H2 - t) / .30), calm = smooth(6.4, 7.8, t), y = 16 * fall * fall - 1.1 * Math.exp(-(t - H2) * 2.2) * (t > H2 ? Math.cos((t - H2) * 7) : 0)
        const z = -9 - 4.4 * smooth(H2 + .3, C2, t) - 1.2 * Math.max(0, t - 7), wave = mix(1.5, .38, calm)
        K.sky({ low: '#ff6a5a #ff9a5c #ffc66e #ffe9b0', high: '#141a6e #3c3fb8 #b85fc0 #ffa38a', split: [.10, .55], stars: .012 })
        K.sun([-.5, .45, .3], '#24106a')
        K.water({ waves: wave, sharp: .5, foamAmount: mix(1, .45, calm), colors: '#071052 #1238a8 #2f8fd0 #ffc48a', center: [0, -6] })
        K.splash([0, 0, -9], t - H2, { waves: 4.5, size: .8 })
        K.at('boat', [0, y + (t > H2 ? K.seaY(0, z) * .7 : 0), z], [t > H2 ? .10 * Math.sin(t * 2.2) * Math.exp(-(t - H2) * .3) : -.35 * fall, .5 - .25 * calm, .07 * Math.sin(t * 1.9)], 1)
        K.at('lantern', [0, y + 8.6 + .15 * Math.sin(t * 2), z + .8], [0, t * .6, .1 * Math.sin(t * 2)], 1.7)
        K.glow(1, .42, '#ff8a1f')
        // 水灯：安静段里从船边一圈圈放出去，再慢慢飘起来
        for (const [i, p] of sea.entries()) { const d = Math.hypot(p[0], p[1] - z), k = smooth(0, .7, t - 6.3 - d * .055), up = Math.max(0, t - 7.4 - d * .06) ** 1.6 * .9; K.put('lamp', [p[0], K.seaY(...p) + .5 + up, p[1]], [0, i, .12 * Math.sin(t * 2 + i)], .95 * k, [1, .85 + .3 * (i % 3) / 2, .8 + .5 * (i % 2)]) }
        petals(t + 3, 170, [30, 10, 34, 4], 9)
      },
    },
    { // ==================== 云上 ====================
      t0: C2, t1: 99, hits: [[H3, 1], [12.5, .45]],
      cam: camPath([
        [C2,        0, -13, 7.0,    0, 6, 0,        74,  0],
        [H3 + .15,  0, 5.0, 17.5,   0, -3, 0,       98,  .03],
        [11.2,     -11, 13.5, 14.5, 0, -8, 0,       84,  .14],
        [12.5,     -9.5, 10.0, 7.0, 0, -2.5, 0,     76,  .06],
        [13.4,     -2.6, 3.9, 4.4,  0, 2.2, 0,      68,  .02],
        [14.1,      .25, 2.6, 2.05, 0, 2.35, 0,     62,  0],
      ]),
      dye: t => [dyeAll(), bleach([0, 2.2, 0], 12.5, t, { reach: 150, dur: 1.1 })],
      fx: t => hitFx(t, [[H3, 1], [12.5, .4]], { focus: [0, 2.2, 0] }),
      draw(t) {
        const up = K.pop(t, H3, 0, { k: 5, w: 9 })
        K.sky({ low: '#1b1464 #3a2a9c #a8459c #ff8a6a', high: '#0a0b3e #1b1f7a #4a35a8 #9a4fb0', split: [.05, .7], stars: .03 })
        K.sun([-.4, .7, .5], '#1c1058')
        for (const p of puffs) K.put('cloud', p.p, [0, p.ry, 0], p.s)
        K.at('pavilion', [0, -19 + 3.6 * up, 0], [0, .4 + t * .05, 0], 1.55)
        K.at('lantern', [0, 2.2 + .10 * Math.sin(t * 1.4), 0], [.08 * Math.sin(t * 2), t * .5, .08 * Math.sin(t * 1.7)], 1.5)
        for (const s of stars) { const d = Math.hypot(...s.p), k = K.pop(t, H3 - .02, d, { speed: 130 }); K.put('lamp', add(s.p, [0, .5 * Math.sin(t * 1.2 + s.w) + (t - H3) * .5, 0]), [0, s.w, .1 * Math.sin(t * 2 + s.w)], s.s * 1.5 * k) }
        K.glow(1, .42 * (1 - smooth(12.7, 13.7, t)), '#ff8a1f')
      },
    },
  ]
}
