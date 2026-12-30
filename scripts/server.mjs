// 本地静态服务 + 接收画面。只监听 127.0.0.1，外面访问不到
import http from 'node:http'
import { createHash } from 'node:crypto'
import { mkdirSync, readFileSync, statSync, writeFileSync } from 'node:fs'
import path from 'node:path'
import { ROOT } from './machine.mjs'
const MIME = { '.js': 'text/javascript', '.mjs': 'text/javascript', '.css': 'text/css', '.html': 'text/html', '.json': 'application/json', '.woff2': 'font/woff2', '.woff': 'font/woff', '.png': 'image/png', '.jpg': 'image/jpeg' }

/** onFrame(buf) 收到一帧；stillDir 静帧存哪。files 记下这次渲染用到的每个文件，film.mjs 靠它判断哪几段要重渲 */
export function serve({ onFrame, stillDir } = {}) {
  const files = {}, missing = []
  return new Promise(ok => {
    const s = http.createServer((q, r) => {
      const u = decodeURIComponent(q.url.split('?')[0])
      if (q.method === 'POST') {
        const b = []; q.on('data', d => b.push(d)); q.on('end', async () => {
          try { const buf = Buffer.concat(b); if (u.startsWith('/still/') && stillDir) { mkdirSync(stillDir, { recursive: true }); writeFileSync(path.join(stillDir, path.basename(u)), buf) } else if (u.startsWith('/frame/') && onFrame) await onFrame(buf); r.end('ok') } catch (e) { r.statusCode = 500; r.end(String(e)) }
        }); return
      }
      const f = path.join(ROOT, u === '/' ? 'index.html' : u)
      try {
        if (!f.startsWith(ROOT + path.sep) || statSync(f).isDirectory()) throw 0
        const buf = readFileSync(f); if (!u.startsWith('/node_modules/')) files[path.relative(ROOT, f)] = createHash('sha1').update(buf).digest('hex').slice(0, 16)
        r.setHeader('content-type', MIME[path.extname(f)] || 'application/octet-stream'); r.end(buf)
      } catch { missing.push(u); r.statusCode = 404; r.end() }
    }).listen(0, '127.0.0.1', () => ok({ port: s.address().port, files, missing, close: () => s.close() }))
  })
}
