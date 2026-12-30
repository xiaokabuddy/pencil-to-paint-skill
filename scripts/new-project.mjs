// 建一个新项目：node <skill>/scripts/new-project.mjs <目录> [--title 名字] [--size 9:16|16:9|1:1] [--duration 秒] [--audio 音乐文件] [--no-install]
import { spawnSync } from 'node:child_process'
import { copyFileSync, cpSync, existsSync, mkdirSync, readdirSync, readFileSync, writeFileSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { parseArgs } from 'node:util'
const HERE = path.dirname(fileURLToPath(import.meta.url)), SKILL = path.dirname(HERE)
const { values: o, positionals: [dest] } = parseArgs({ allowPositionals: true, options: { title: { type: 'string', default: 'pencil-to-paint' }, size: { type: 'string', default: '9:16' }, duration: { type: 'string', default: '15' }, audio: { type: 'string' }, 'no-install': { type: 'boolean' } } })
const die = m => { console.error(m); process.exit(1) }, SIZE = { '9:16': [1080, 1920], '16:9': [1920, 1080], '1:1': [1080, 1080] }[o.size]
if (!dest) die('用法：node new-project.mjs <目录> [--title 名字] [--size 9:16|16:9|1:1] [--duration 秒] [--audio 音乐文件]')
if (!SIZE) die('--size 只能是 9:16、16:9 或 1:1'); if (!(+o.duration >= 3 && +o.duration <= 180)) die('--duration 要在 3 到 180 秒之间'); if (o.audio && !existsSync(o.audio)) die('找不到音乐 ' + o.audio)
const D = path.resolve(dest); if (existsSync(D) && readdirSync(D).some(f => !f.startsWith('.'))) die(`${D} 里已经有东西了，换一个空目录`)
const skip = s => !/(^|\/)(node_modules|\.venv|__pycache__|out|\.DS_Store|\.machine\.json)(\/|$)/.test(s)
mkdirSync(D, { recursive: true }); cpSync(path.join(SKILL, 'templates/project'), D, { recursive: true, filter: s => skip(path.relative(SKILL, s)) })
mkdirSync(path.join(D, 'tools'), { recursive: true }); for (const f of readdirSync(HERE)) if (f !== 'new-project.mjs' && /\.(mjs|py|sh)$/.test(f)) copyFileSync(path.join(HERE, f), path.join(D, 'tools', f))
for (const d of ['assets/models', 'assets/ornaments', 'out']) mkdirSync(path.join(D, d), { recursive: true }); writeFileSync(path.join(D, '.gitignore'), 'node_modules/\n.venv/\nout/\n__pycache__/\n.machine.json\nassets/ornaments/\n')
let audio = null; if (o.audio) { audio = 'assets/music' + path.extname(o.audio).toLowerCase(); copyFileSync(o.audio, path.join(D, audio)) }
const cfg = path.join(D, 'project.js'), set = (s, k, v) => { const r = new RegExp(`^(\\s*${k}:\\s*)[^\\n]*?,(\\s*//.*)?$`, 'm'); if (!r.test(s)) die('模板 project.js 里没有 ' + k); return s.replace(r, (_, a, c = '') => a + JSON.stringify(v) + ',' + c) }
let s = readFileSync(cfg, 'utf8'); for (const [k, v] of [['title', o.title], ['width', SIZE[0]], ['height', SIZE[1]], ['duration', +o.duration], ['audio', audio]]) s = set(s, k, v); writeFileSync(cfg, s)
const run = (bin, args) => { const r = spawnSync(bin, args, { cwd: D, stdio: ['ignore', 'pipe', 'pipe'], encoding: 'utf8' }); if (r.status !== 0) die(`${bin} ${args.join(' ')} 没成功：\n${(r.stderr || r.stdout || String(r.error)).slice(-1500)}`); return r.stdout.trim() }
if (!o['no-install']) {
  console.log('装 three、puppeteer-core、字体…'); run('npm', ['install', '--no-audit', '--no-fund', '--loglevel=error'])
  const m = path.join(D, 'tools/machine.mjs'), py = (...a) => run(process.execPath, [m, 'python', ...a]); if (spawnSync(process.execPath, [m, 'python', '--where'], { cwd: D }).status !== 0) { console.log('在项目里装 numpy、scipy、Pillow…'); run('python3', ['-m', 'venv', '.venv']); run(path.join(D, '.venv/bin/pip'), ['install', '-q', 'numpy', 'scipy', 'pillow']); run(process.execPath, [m, 'python', '--where']) }
  if (!audio) { console.log('没给配乐，先合成一段鼓点：'); console.log(py('tools/test_beat.py', '--duration', o.duration, '--out', 'assets/music.wav')); audio = 'assets/music.wav'; writeFileSync(cfg, set(readFileSync(cfg, 'utf8'), 'audio', audio)) }
  console.log('听鼓点…'); console.log(py('tools/beats.py', audio).split('\n').filter(l => /^(时长|安静段|推荐引爆点)/.test(l)).join('\n'))
  console.log('做示例用的模型和纹样…'); py('models/kit.py', 'lantern', 'mountain', 'tree:spring', 'house', 'boat', 'cloud', 'pavilion')
}
console.log(`建好了：${D}
接下来在这个目录里：
  node tools/doctor.mjs                                    检查环境
  tools/ff.sh python tools/beats.py ${audio || 'assets/music.wav'}      看鼓点${+o.duration === 15 && !o.audio ? '\n  node tools/film.mjs draft                                先把自带的 15 秒示例渲出来看看' : ''}
现在 shots/demo.js 和 storyboard.json 是示例《一盏灯》，写自己的片子时换掉。`)
