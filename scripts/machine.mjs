// 找到这台机器上能用的 ffmpeg / Chrome / Python，结果记在项目的 .machine.json 里
import { execFileSync, spawnSync } from 'node:child_process'
import { existsSync, readdirSync, readFileSync, writeFileSync } from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

export const TOOLS = path.dirname(fileURLToPath(import.meta.url))
/** 项目目录：tools/ 的上一级。直接从 Skill 里运行时没有项目，就不写缓存 */
export const ROOT = path.dirname(TOOLS)
const inProject = existsSync(path.join(ROOT, 'project.js')), CACHE = path.join(ROOT, '.machine.json')
let mem = null
const cache = () => { if (!mem) try { mem = inProject ? JSON.parse(readFileSync(CACHE, 'utf8')) : {} } catch { mem = {} } return mem }
export const remember = o => { Object.assign(cache(), o); if (inProject) writeFileSync(CACHE, JSON.stringify(mem, null, 2) + '\n') }

const run = (bin, args) => { const r = spawnSync(bin, args, { encoding: 'utf8', timeout: 20000 }); return r.status === 0 ? r.stdout + r.stderr : null }
const onPath = name => (process.env.PATH || '').split(path.delimiter).map(d => path.join(d, name)).filter(existsSync)

/** 命令行参数：让 --tilt -0.6 这种负数也能认 */
export const argv = () => process.argv.slice(2).reduce((a, x) => { const p = a.at(-1); if (/^-\d*\.?\d+$/.test(x) && /^--[a-z]+$/.test(p || '')) a[a.length - 1] = `${p}=${x}`; else a.push(x); return a }, [])

// ---------- ffmpeg ----------
function ffmpegPlaces() {
  const out = [process.env.FFMPEG, ...onPath('ffmpeg')]
  for (const opt of ['/opt/homebrew/opt', '/usr/local/opt', '/home/linuxbrew/.linuxbrew/opt']) if (existsSync(opt)) for (const d of readdirSync(opt).filter(d => d.startsWith('ffmpeg')).sort((a, b) => b.localeCompare(a))) out.push(`${opt}/${d}/bin/ffmpeg`)
  out.push('/usr/bin/ffmpeg', '/usr/local/bin/ffmpeg', '/snap/bin/ffmpeg')
  return [...new Set(out.filter(p => p && existsSync(p)))]
}
/** 返回 { ffmpeg, ffprobe, fpsMode, version }。装坏了的、没有 libx264 的自动跳过 */
export function ffmpeg() {
  const c = cache().ff
  if (c && existsSync(c.ffmpeg) && (!process.env.FFMPEG || process.env.FFMPEG === c.ffmpeg)) return c
  const skipped = []
  for (const bin of ffmpegPlaces()) {
    const v = run(bin, ['-hide_banner', '-version']), probe = path.join(path.dirname(bin), 'ffprobe')
    if (!v) { skipped.push(`${bin}（打不开，多半是缺库）`); continue }
    if (!/libx264/.test(run(bin, ['-hide_banner', '-encoders']) || '')) { skipped.push(`${bin}（没有 libx264）`); continue }
    const pr = [probe, ...onPath('ffprobe')].find(p => existsSync(p) && run(p, ['-version'])); if (!pr) { skipped.push(`${bin}（旁边没有能用的 ffprobe）`); continue }
    // -vsync 从 5.1 起改名叫 -fps_mode，新版已经不认旧名字
    const fpsMode = run(bin, ['-v', 'error', '-f', 'lavfi', '-i', 'color=s=16x16:d=0.1', '-fps_mode', 'passthrough', '-f', 'null', '-']) !== null ? '-fps_mode' : '-vsync'
    const ff = { ffmpeg: bin, ffprobe: pr, fpsMode, version: (/version (\S+)/.exec(v) || [])[1] || '?', skipped }; remember({ ff }); return ff
  }
  throw new Error('没找到能用的 ffmpeg（需要带 libx264）。' + (skipped.length ? '跳过了：' + skipped.join('；') : '') + '\nMac：brew install ffmpeg　Ubuntu/Debian：sudo apt install ffmpeg')
}
/** -vsync / -fps_mode 写哪个都行，自动换成这个版本认识的 */
export const fixArgs = args => { const f = ffmpeg().fpsMode; return args.map(a => a === '-vsync' || a === '-fps_mode' ? f : a) }
export const ff = (args, o = {}) => execFileSync(ffmpeg().ffmpeg, ['-hide_banner', '-v', 'error', '-y', ...fixArgs(args)], { stdio: ['ignore', 'pipe', 'inherit'], maxBuffer: 1 << 30, ...o })
export const probe = args => execFileSync(ffmpeg().ffprobe, ['-v', 'error', ...args], { encoding: 'utf8' }).trim()

// ---------- Chrome ----------
export function chromePath() {
  const c = cache().chrome; if (process.env.CHROME_PATH) return process.env.CHROME_PATH; if (c && existsSync(c)) return c
  const apps = ['Google Chrome', 'Google Chrome Beta', 'Chromium', 'Microsoft Edge', 'Brave Browser'], mac = ['/Applications', path.join(os.homedir(), 'Applications')].flatMap(d => apps.map(a => `${d}/${a}.app/Contents/MacOS/${a}`))
  const found = [...(process.platform === 'darwin' ? mac : []), ...['google-chrome-stable', 'google-chrome', 'chromium', 'chromium-browser', 'microsoft-edge', 'brave-browser'].flatMap(onPath)].find(existsSync)
  if (!found) throw new Error('没找到 Chrome。装一个 Google Chrome，或者用环境变量 CHROME_PATH 指到浏览器')
  remember({ chrome: found }); return found
}
/** 显卡后端：按顺序试，用第一个真显卡的；doctor.mjs 试过以后记下来 */
export const ANGLES = process.platform === 'darwin' ? ['metal', 'gl'] : ['vulkan', 'gl-egl', 'gl', 'default']
export function chromeArgs(angle = process.env.ANGLE || cache().angle || ANGLES[0]) {
  const a = [`--use-angle=${angle}`, '--enable-gpu', '--ignore-gpu-blocklist', '--disable-background-timer-throttling', '--disable-renderer-backgrounding', '--hide-scrollbars', '--no-first-run', '--disable-extensions']
  if (angle === 'vulkan') a.push('--enable-features=Vulkan'); if (process.env.CHROME_ARGS) a.push(...process.env.CHROME_ARGS.split(' ')); return a
}

// ---------- Python ----------
export function python() {
  const local = path.join(ROOT, '.venv/bin/python'), c = cache().python, ok = p => run(p, ['-c', 'import sys,numpy,scipy,PIL;assert sys.version_info>=(3,9)']) !== null
  if (c && existsSync(c)) return c
  for (const p of [process.env.PYTHON, ...(inProject ? [local] : []), ...onPath('python3'), ...onPath('python')].filter(p => p && existsSync(p))) if (ok(p)) { remember({ python: p }); return p }
  throw new Error('没找到带 numpy、scipy、Pillow 的 Python 3.9+。在项目里建一个：python3 -m venv .venv && .venv/bin/pip install numpy scipy pillow')
}

/** 同时开几个渲染进程：默认 3，内存小的机器 2，最多 4（16 GB 内存开到 8 个会整段黑屏） */
export const JOBS = Math.min(4, Math.max(1, +(process.env.JOBS || (os.totalmem() < 12 * 2 ** 30 ? 2 : 3))))

// 命令行：node machine.mjs ffmpeg|ffprobe|python|chrome <参数…>    加 --where 只打印路径
if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const [what, ...args] = process.argv.slice(2), bin = { ffmpeg: () => ffmpeg().ffmpeg, ffprobe: () => ffmpeg().ffprobe, python, chrome: chromePath }[what]
  if (!bin) { console.error('用法：node machine.mjs ffmpeg|ffprobe|python|chrome <参数…>'); process.exit(2) }
  try { const b = bin(); if (args[0] === '--where') console.log(b); else process.exit(spawnSync(b, what === 'ffmpeg' ? fixArgs(args) : args, { stdio: 'inherit' }).status ?? 1) } catch (e) { console.error(e.message); process.exit(1) }
}
