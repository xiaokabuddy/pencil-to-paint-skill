// 看模型：node tools/view.mjs 名字 [名字…] [--turn 0.6] [--tilt 0.32] [--zoom 1.2] [--w 420] [--look '{"size":24}']
// 每个模型一格，左半铅笔右半颜料，拼成一张 out/models.jpg。镜头自动对准
import { existsSync } from 'node:fs'
import path from 'node:path'
import { parseArgs } from 'node:util'
import { openPage, slot } from './browser.mjs'
import { argv, ff, ROOT } from './machine.mjs'
import { serve } from './server.mjs'
const { values: o, positionals: names } = parseArgs({ args: argv(), allowPositionals: true, options: { turn: { type: 'string', default: '0.6' }, tilt: { type: 'string', default: '0.32' }, zoom: { type: 'string', default: '1.2' }, w: { type: 'string', default: '480' }, look: { type: 'string', default: '{}' }, half: { type: 'string', default: '0.5' }, out: { type: 'string', default: 'out/models.jpg' } } })
const miss = names.filter(n => !existsSync(path.join(ROOT, 'assets/models', n + '.bin'))); if (!names.length || miss.length) { console.error(names.length ? '没有模型 ' + miss.join('、') : '用法：node tools/view.mjs 模型名 [模型名…]'); process.exit(2) }
const dir = path.join(ROOT, 'out/view'), sv = await serve({ stillDir: dir }); await slot()
try {
  const { page, errors, close } = await openPage(sv.port, { w: o.w, h: o.w, studio: 1, models: names.join(',') })
  for (const n of names) await page.evaluate((m, q) => window.still(1, 8, m + '.png', q), n, { model: n, look: JSON.parse(o.look), turn: +o.turn, tilt: +o.tilt, zoom: +o.zoom, half: +o.half })
  await close(); sv.close(); if (errors.length) throw new Error(errors[0]); const c = Math.min(4, Math.ceil(Math.sqrt(names.length))), out = path.resolve(ROOT, o.out)
  ff([...names.flatMap(n => ['-i', path.join(dir, n + '.png')]), '-filter_complex', names.length > 1 ? `${names.map((_, i) => `[${i}:v]`).join('')}concat=n=${names.length}:v=1,tile=${c}x${Math.ceil(names.length / c)}` : 'null', '-frames:v', '1', '-q:v', '2', out]); console.log(out, '：', names.join('、')); process.exit(0)
} catch (e) { console.error(String(e.message || e)); process.exit(1) }
