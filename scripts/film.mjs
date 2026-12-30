// 出片。分成 2 秒一段并行渲染，再拼起来配上音乐；改了哪个镜头，只有用到它的那几段会重渲。
//   node tools/film.mjs sample              开场 10 秒有声样片（540 宽）
//   node tools/film.mjs draft               整片快速预览（540 宽）
//   node tools/film.mjs final               正式渲染（project.js 里的尺寸，16 次采样）
// 可调：--from 秒 --to 秒 --w 宽 --n 采样 --crf 压缩 --out 文件 --force 3.5-6（这几秒强制重渲） --mute
import { spawn } from 'node:child_process'
import { createHash } from 'node:crypto'
import { existsSync, mkdirSync, readFileSync, renameSync, rmSync, statSync, writeFileSync } from 'node:fs'
import path from 'node:path'
import { parseArgs } from 'node:util'
import cfg from '../project.js'
import { argv, ff, ffmpeg, JOBS, probe, ROOT, TOOLS } from './machine.mjs'

const { values: o, positionals: [mode = 'draft'] } = parseArgs({ args: argv(), allowPositionals: true, options: Object.fromEntries(['from', 'to', 'w', 'n', 'crf', 'out', 'force', 'seg'].map(k => [k, { type: 'string' }]).concat([['mute', { type: 'boolean' }]])) })
const small = Math.round(Math.min(1, 540 / Math.min(cfg.width, cfg.height)) * cfg.width / 2) * 2
const preset = { sample: { w: small, n: 8, crf: 20, to: Math.min(10, cfg.duration) }, draft: { w: small, n: 4, crf: 23 }, final: { w: cfg.width, n: 16, crf: 20 } }[mode]
if (!preset) { console.error('用法：node tools/film.mjs sample|draft|final'); process.exit(2) }
const FPS = cfg.fps || 30, W = +(o.w || preset.w), N = +(o.n || preset.n), CRF = o.crf || preset.crf, from = +(o.from || 0), to = Math.min(+(o.to || preset.to || cfg.duration), cfg.duration)
const A = Math.round(from * FPS), B = Math.round(to * FPS), SEG = +(o.seg || 2) * FPS, whole = A === 0 && B === Math.round(cfg.duration * FPS), t0 = Date.now()
// 只渲一部分时文件名带上秒数，不会盖掉整片
const out = path.resolve(o.out || path.join(ROOT, 'out', mode === 'sample' || whole ? mode + '.mp4' : `${mode}_${from}-${to}.mp4`))
const dir = path.join(ROOT, 'out', `segments_${W}_n${N}_crf${CRF}`), audio = !o.mute && cfg.audio ? path.join(ROOT, cfg.audio) : null
ffmpeg(); mkdirSync(dir, { recursive: true }); mkdirSync(path.dirname(out), { recursive: true }); if (audio && !existsSync(audio)) { console.error('没有配乐文件 ' + cfg.audio); process.exit(1) }

const sha = f => { try { return createHash('sha1').update(readFileSync(path.join(ROOT, f))).digest('hex').slice(0, 16) } catch { return '' } }, seen = {}
/** 这一段用到的文件一个都没变，才算还能用 */
const fresh = f => { try { return statSync(f).size > 0 && Object.entries(JSON.parse(readFileSync(f + '.json')).files).every(([k, v]) => (seen[k] ??= sha(k)) === v) } catch { return false } }
const [fa, fb] = o.force ? o.force.split('-').map(Number) : [1, 0], segs = []
for (let s = Math.floor(A / SEG) * SEG; s < B; s += SEG) { const a = Math.max(s, A), b = Math.min(s + SEG, B); segs.push({ a, b, f: path.join(dir, `${String(a).padStart(5, '0')}-${String(b).padStart(5, '0')}.mp4`) }) }
const todo = segs.filter(s => !fresh(s.f) || (s.a / FPS < fb && s.b / FPS > fa)); const work = Math.min(JOBS, todo.length || 1), busy = new Map(); let spent = 0, done = 0, frames = todo.reduce((n, s) => n + s.b - s.a, 0), retried = 0
console.log(`${W}×${Math.round(W * cfg.height / cfg.width / 2) * 2}，每帧 ${N} 次采样，${segs.length} 段里要渲 ${todo.length} 段（${frames} 帧），同时 ${work} 段`)

/** 还要多久：按每帧平均花的时间算，正在渲的几段扣掉已经花的 */
const left = () => { const now = Date.now(), going = [...busy.values()].reduce((n, t) => n + now - t, 0); return Math.max(5, ((frames - done) * spent / done - going) / 1000 / work) }
async function render(s) {
  busy.set(s, Date.now())
  for (let k = 1; k <= 3; k++) {
    const tmp = s.f.replace('.mp4', '.tmp.mp4'), code = await new Promise(r => spawn(process.execPath, [path.join(TOOLS, 'render.mjs'), '--a', s.a, '--b', s.b, '--w', W, '--n', N, '--crf', CRF, '--out', tmp].map(String), { cwd: ROOT, stdio: 'inherit' }).on('close', r))
    if (code === 0) { renameSync(tmp, s.f); renameSync(tmp + '.json', s.f + '.json'); done += s.b - s.a; spent += Date.now() - busy.get(s); busy.delete(s); const el = (Date.now() - t0) / 1000; console.log(`${(s.a / FPS).toFixed(1)}–${(s.b / FPS).toFixed(1)} 秒好了，${Math.round(done / frames * 100)}%，已用 ${Math.round(el)} 秒${done < frames ? `，大约还要 ${Math.round(left())} 秒` : ''}`); return }
    rmSync(tmp, { force: true }); if (code === 2) throw new Error('镜头代码有错，改好再渲（上面那条报错）'); if (k < 3) { retried++; console.warn(`${(s.a / FPS).toFixed(1)}–${(s.b / FPS).toFixed(1)} 秒没渲成，第 ${k + 1} 次`) }
  }
  throw new Error(`${(s.a / FPS).toFixed(1)}–${(s.b / FPS).toFixed(1)} 秒渲了 3 次都没成，先不拼。看上面的报错`)
}
try { const q = [...todo]; let stop = null; await Promise.all(Array.from({ length: JOBS }, async () => { while (q.length && !stop) try { await render(q.shift()) } catch (e) { stop = e } })); if (stop) throw stop } catch (e) { console.error(e.message); process.exit(1) }

const list = path.join(dir, `list_${process.pid}.txt`), len = (B - A) / FPS; writeFileSync(list, segs.map(s => `file '${path.basename(s.f)}'`).join('\n')); const tmp = out.replace(/(\.\w+)?$/, '.part$1')
try {
  ff(['-f', 'concat', '-safe', '0', '-i', list, ...(audio ? ['-i', audio] : []), '-map', '0:v', '-c:v', 'copy', '-bsf:v', 'h264_metadata=colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1',
    ...(audio ? ['-map', '1:a', '-af', `atrim=${A / FPS}:${B / FPS},asetpts=PTS-STARTPTS,apad=whole_dur=${len}${whole ? '' : `,afade=t=out:st=${Math.max(0, len - 0.35)}:d=0.35`}`, '-c:a', 'aac', '-b:a', '256k', '-t', String(len)] : []), '-movflags', '+faststart', tmp]); renameSync(tmp, out)
} finally { rmSync(list, { force: true }); rmSync(tmp, { force: true }) }
const n = +probe(['-select_streams', 'v', '-count_packets', '-show_entries', 'stream=nb_read_packets', '-of', 'csv=p=0', out]).replace(/\D/g, ''); if (n !== B - A) { console.error(`拼出来 ${n} 帧，应该 ${B - A} 帧`); process.exit(1) }
console.log(`${out}\n${n} 帧，${len.toFixed(2)} 秒，${(statSync(out).size / 1e6).toFixed(1)} MB，用时 ${Math.round((Date.now() - t0) / 1000)} 秒${retried ? `，重试 ${retried} 次` : ''}`)
