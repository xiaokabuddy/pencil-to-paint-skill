// 环境自检：node doctor.mjs [--json]    只看不装；缺什么就告诉你一条装的命令
import { spawn, spawnSync } from 'node:child_process'
import { mkdtempSync, rmSync, statfsSync, writeFileSync } from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { ANGLES, chromeArgs, chromePath, ffmpeg, JOBS, python, remember, ROOT } from './machine.mjs'
const mac = process.platform === 'darwin', R = [], put = (name, ok, text, fix) => R.push({ name, ok, text, ...(fix ? { fix } : {}) }), msg = e => String(e.message || e).split('\n')

const [maj, min] = process.versions.node.split('.').map(Number), nodeOK = maj > 22 || (maj === 22 && min >= 12)
put('Node', nodeOK, process.versions.node, nodeOK ? null : '需要 22.12 以上：' + (mac ? 'brew install node' : 'https://nodejs.org 下载 LTS 版'))
try { const f = ffmpeg(); put('FFmpeg', true, `${f.version}（${f.ffmpeg}，${f.fpsMode}）` + (f.skipped?.length ? `；跳过了 ${f.skipped.join('、')}` : '')) } catch (e) { put('FFmpeg', false, msg(e)[0], mac ? 'brew install ffmpeg' : 'sudo apt install ffmpeg') }
try { put('Python', true, python()) } catch { put('Python', false, '没有带 numpy、scipy、Pillow 的 Python 3.9+', spawnSync('python3', ['--version']).status === 0 ? '建项目时会自动在项目里装一份（.venv），不动系统的 Python' : mac ? 'brew install python' : 'sudo apt install python3 python3-venv') }

// 用无头 Chrome 打开一张小网页，看能不能用上真显卡、支不支持浮点画布
function gpu(angle) {
  const dir = mkdtempSync(path.join(os.tmpdir(), 'p2p-doctor-')), f = path.join(dir, 'gpu.html')
  writeFileSync(f, `<body><script>const g=document.createElement('canvas').getContext('webgl2'),o={ok:!!g};if(g){const d=g.getExtension('WEBGL_debug_renderer_info');o.gpu=d?g.getParameter(d.UNMASKED_RENDERER_WEBGL):g.getParameter(g.RENDERER);o.float=!!g.getExtension('EXT_color_buffer_float');o.size=g.getParameter(g.MAX_TEXTURE_SIZE);o.layers=g.getParameter(g.MAX_ARRAY_TEXTURE_LAYERS)}document.body.textContent='@@'+JSON.stringify(o)+'@@'</script></body>`)
  // Chrome 打印完网页后不一定自己退出，看到结果就主动关掉它
  return new Promise(res => {
    const p = spawn(chromePath(), ['--headless=new', `--user-data-dir=${dir}/profile`, ...chromeArgs(angle), '--dump-dom', 'file://' + f], { stdio: ['ignore', 'pipe', 'ignore'], detached: true }); let out = '', done = false
    const end = v => { if (done) return; done = true; clearTimeout(timer); try { process.kill(-p.pid, 'SIGKILL') } catch {} setTimeout(() => { try { rmSync(dir, { recursive: true, force: true, maxRetries: 5, retryDelay: 100 }) } catch {} res(v) }, 200) }
    const timer = setTimeout(() => end(null), 40000); p.stdout.on('data', d => { out += d; const m = /@@(\{.*\})@@/.exec(out.replace(/&amp;/g, '&')); if (m) end(JSON.parse(m[1])) }); p.on('error', () => end(null)); p.on('close', () => end(null))
  })
}
try {
  const bin = chromePath(), v = (spawnSync(bin, ['--version'], { encoding: 'utf8', timeout: 20000 }).stdout || '').trim(); let best = null
  for (const a of ANGLES) { const g = await gpu(a); if (!g?.ok || !g.float) continue; const soft = /swiftshader|llvmpipe|software|basic render/i.test(g.gpu); if (!best || (best.soft && !soft)) best = { ...g, angle: a, soft }; if (!soft) break }
  put('Chrome', true, v || bin)
  if (best) { remember({ angle: best.angle, gpu: best.gpu }); put('显卡', !best.soft, `${best.gpu}（${best.angle}）`, best.soft ? '只有软件渲染，能出图但会非常慢。换一台有显卡的机器，或者装好显卡驱动再试' : null) } else put('显卡', false, '无头 Chrome 里开不了 WebGL2 浮点画布', '更新 Chrome 和显卡驱动；Linux 可以用环境变量 ANGLE=vulkan / gl-egl / gl 换着试')
} catch (e) { put('Chrome', false, msg(e)[0], mac ? 'brew install --cask google-chrome' : '装 google-chrome-stable 或 chromium') }
const gb = os.totalmem() / 2 ** 30, disk = statfsSync(ROOT), free = disk.bavail * disk.bsize / 1e9
put('内存', gb >= 8, `${gb.toFixed(0)} GB，同时渲 ${JOBS} 段`, gb >= 8 ? null : '8 GB 以下很容易渲出黑画面，设 JOBS=1 再试'); put('磁盘', free > 5, `剩 ${free.toFixed(0)} GB`, free > 5 ? null : '至少留 5 GB：1 分钟 1080p 的分段和成片大约 1 GB')

const bad = R.filter(r => !r.ok)
if (process.argv.includes('--json')) console.log(JSON.stringify({ ok: !bad.length, checks: R }, null, 2)); else { for (const r of R) console.log(`${r.ok ? '✓' : '✗'} ${r.name}：${r.text}${r.fix ? `\n    → ${r.fix}` : ''}`); console.log(bad.length ? `\n有 ${bad.length} 项要处理` : '\n环境没问题') }
process.exit(bad.some(r => ['Node', 'FFmpeg', 'Chrome'].includes(r.name)) ? 1 : 0)
