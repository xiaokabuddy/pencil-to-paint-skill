// 渲一段：node tools/render.mjs --a 起始帧 --b 结束帧 --w 宽 --n 采样 --crf 压缩 --out 文件.mp4
// 一般不直接用，由 film.mjs 调用。旁边会写一份 .json，记下这一段用到的文件
import { spawn } from 'node:child_process'
import { once } from 'node:events'
import { writeFileSync } from 'node:fs'
import { parseArgs } from 'node:util'
import cfg from '../project.js'
import { openPage, slot } from './browser.mjs'
import { ffmpeg } from './machine.mjs'
import { serve } from './server.mjs'

const o = parseArgs({ options: { a: { type: 'string' }, b: { type: 'string' }, w: { type: 'string' }, n: { type: 'string' }, crf: { type: 'string', default: '20' }, out: { type: 'string' } } }).values
const FPS = cfg.fps || 30, A = +o.a, B = +o.b, W = +o.w, H = Math.round(W * cfg.height / cfg.width / 2) * 2, t0 = Date.now()
await slot()
const enc = spawn(ffmpeg().ffmpeg, ['-hide_banner', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgba', '-s', `${W}x${H}`, '-r', String(FPS), '-i', '-', '-vf', 'scale=out_color_matrix=bt709:out_range=tv', '-c:v', 'libx264', '-preset', 'medium', '-crf', o.crf, '-pix_fmt', 'yuv420p', '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-video_track_timescale', String(FPS * 512), '-movflags', '+faststart', o.out], { stdio: ['pipe', 'inherit', 'inherit'] }), closed = once(enc, 'close')
let n = 0; const sv = await serve({ onFrame: async buf => { if (!enc.stdin.write(buf)) await once(enc.stdin, 'drain'); n++ } })
try {
  const { page, errors, close } = await openPage(sv.port, { w: W, h: H, a: A / FPS, b: B / FPS })
  await page.evaluate((a, b, n) => window.range(a, b, n), A, B, +o.n); await close(); enc.stdin.end(); const [code] = await closed
  if (errors.length) throw new Error(errors[0]); if (code) throw new Error('ffmpeg 退出码 ' + code); if (n !== B - A) throw new Error(`应该 ${B - A} 帧，只收到 ${n} 帧`)
  writeFileSync(o.out + '.json', JSON.stringify({ a: A, b: B, w: W, n: +o.n, crf: o.crf, seconds: (Date.now() - t0) / 1000, files: sv.files })); process.exit(0)
} catch (e) { console.error(`第 ${A}–${B} 帧：${String(e.message || e).slice(0, 900)}`); enc.kill('SIGKILL')
  // 1 = 可能是显存不够之类的偶发问题，值得重试；2 = 代码写错了，重试多少次都一样
  process.exit(/画布丢了|全黑|只收到|Target closed|Session closed|Protocol error|detached|ECONN|WebSocket|timeout|Timed out/i.test(String(e.message || e)) ? 1 : 2) }
