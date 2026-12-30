// 打开无头 Chrome，装好页面。渲染进程要先排队拿号：同时最多 4 个，开多了显存不够会渲出黑画面
import { mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { chromeArgs, chromePath, ROOT } from './machine.mjs'
const MAX = Math.min(4, +(process.env.SLOTS || 4)), DIR = path.join(os.tmpdir(), 'pencil-to-paint-slots')

export async function slot() {
  mkdirSync(DIR, { recursive: true })
  for (;;) {
    for (let i = 0; i < MAX; i++) {
      const f = path.join(DIR, String(i))
      try { writeFileSync(f, String(process.pid), { flag: 'wx' }); process.on('exit', () => { try { rmSync(f) } catch {} }); for (const s of ['SIGINT', 'SIGTERM', 'SIGHUP']) process.on(s, () => process.exit(1)); return } catch {
        // 占号的进程已经没了就把号收回来
        try { process.kill(+readFileSync(f, 'utf8') || process.pid, 0) } catch (e) { if (e.code === 'ESRCH') try { rmSync(f) } catch {} }
      }
    }
    await new Promise(r => setTimeout(r, 300 + Math.random() * 400))
  }
}
/** 打开页面并等它装好。着色器编译失败、缺文件、脚本报错都会直接抛出来 */
export async function openPage(port, query) {
  let puppeteer; try { puppeteer = (await import('puppeteer-core')).default } catch { throw new Error(`还没装依赖：cd "${ROOT}" && npm install`) }
  const browser = await puppeteer.launch({ executablePath: chromePath(), headless: true, protocolTimeout: 3600000, args: chromeArgs() }), page = await browser.newPage(), errors = [], warned = new Set()
  page.on('pageerror', e => errors.push(String(e.stack || e).slice(0, 900))); page.on('console', m => { const t = m.text().slice(0, 1200); if (m.type() === 'error') errors.push(t); else if (m.type() === 'warn' && /[\u4e00-\u9fff]/.test(t) && !warned.has(t)) { warned.add(t); console.warn('[提醒]', t) } })
  await page.goto(`http://127.0.0.1:${port}/?${new URLSearchParams(query)}`)
  await page.waitForFunction('window.ready===true||window.failed', { timeout: 180000 })
  const failed = await page.evaluate('window.failed'); if (failed) { await browser.close(); throw new Error(failed) }
  return { page, errors, close: () => browser.close() }
}
