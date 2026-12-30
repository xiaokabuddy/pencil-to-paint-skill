// 出静帧：node tools/still.mjs 1.5,3.5,3.57 [--w 540] [--n 8] [--dir out/stills] [--sheet 列数]
//   --half 0.5   半染色定帧：左边铅笔排线，右边厚涂颜料（样片验收用）
//   --strip 2.5  这记鼓前 2 帧到后 15 帧，一帧不漏排成一张，专门看引爆
//   --pencil / --paint   整张只看铅笔 / 只看颜料
import path from 'node:path'
import { parseArgs } from 'node:util'
import cfg from '../project.js'
import { openPage, slot } from './browser.mjs'
import { argv, ff, ROOT } from './machine.mjs'
import { serve } from './server.mjs'
const { values: o, positionals: [list] } = parseArgs({ args: argv(), allowPositionals: true, options: { w: { type: 'string', default: '540' }, n: { type: 'string', default: '8' }, dir: { type: 'string', default: 'out/stills' }, sheet: { type: 'string' }, half: { type: 'string' }, strip: { type: 'string' }, pencil: { type: 'boolean' }, paint: { type: 'boolean' } } })
if (!list && !o.strip) { console.error('用法：node tools/still.mjs 1.5,3.5,3.57 [--half 0.5] [--sheet 3]'); process.exit(2) }
const f0 = Math.round(+o.strip * (cfg.fps || 30)), T = o.strip ? Array.from({ length: 18 }, (_, i) => (f0 - 2 + i) / (cfg.fps || 30)).filter(t => t >= 0 && t < cfg.duration) : list.split(',').map(Number), dir = path.resolve(ROOT, o.dir), sv = await serve({ stillDir: dir }), W = +o.w, tag = o.strip ? `strip${o.strip}_` : o.half ? 'half_' : o.pencil ? 'pencil_' : o.paint ? 'paint_' : '', names = T.map(t => `${tag}${t.toFixed(2)}s.png`); await slot()
try {
  const { page, errors, close } = await openPage(sv.port, { w: W, h: Math.round(W * cfg.height / cfg.width / 2) * 2, a: Math.min(...T), b: Math.max(...T) })
  for (const [i, t] of T.entries()) await page.evaluate((t, n, f, q) => window.still(t, n, f, q), t, +o.n, names[i], { mode: o.pencil ? 2 : o.paint ? 1 : 0, half: o.half ? +o.half : 0 })
  await close(); sv.close(); if (errors.length) throw new Error(errors[0])
  if (o.strip) o.sheet ??= '9'; if (o.sheet) { const c = +o.sheet, r = Math.ceil(T.length / c), f = path.join(dir, tag + 'sheet.jpg'); ff([...names.flatMap(n => ['-i', path.join(dir, n)]), '-filter_complex', T.length > 1 ? `${names.map((_, i) => `[${i}:v]scale=${Math.round(1800 / c / 2) * 2}:-2[a${i}]`).join(';')};${names.map((_, i) => `[a${i}]`).join('')}concat=n=${T.length}:v=1,tile=${c}x${r}:padding=6:color=0x222222` : 'null', '-frames:v', '1', '-q:v', '3', f]); console.log(f) } else names.forEach(n => console.log(path.join(dir, n)))
  process.exit(0)
} catch (e) { console.error(String(e.message || e)); process.exit(1) }
