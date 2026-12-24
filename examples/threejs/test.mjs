// Plays every clip in the example page without a window and measures the feet there, in the game.
//   npm install playwright && npx playwright install chromium
//   node examples/threejs/test.mjs [--animals horse,wolf] [--models FOLDER] [--shots FOLDER]
import { createServer } from 'node:http'
import { mkdir, readFile } from 'node:fs/promises'
import { createRequire } from 'node:module'
import { dirname, extname, join, normalize, resolve, sep } from 'node:path'
import { fileURLToPath } from 'node:url'

const arg = (n, d) => { const i = process.argv.indexOf('--' + n); return i > 0 ? process.argv[i + 1] : d }
const repo = resolve(dirname(fileURLToPath(import.meta.url)), '../..')
const models = resolve(arg('models', join(repo, 'examples/models')))
const animals = arg('animals', 'horse,cattle,wolf,cat').split(',')
const shots = arg('shots')
let chromium
try { ({ chromium } = await import('playwright')) } catch {
  try { ({ chromium } = createRequire(join(process.cwd(), 'x.js'))('playwright')) } catch {
    console.log('CANNOT RUN: Playwright is not installed.\nWHAT TO DO: npm install playwright && npx playwright install chromium')
    process.exit(2)
  }
}

const type = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary' }
const server = createServer(async (req, res) => {
  const url = decodeURIComponent(new URL(req.url, 'http://x').pathname)
  const [base, rest] = url.startsWith('/examples/models/') ? [models, url.slice(17)] : [repo, url.slice(1)]
  const file = normalize(join(base, rest.endsWith('/') ? rest + 'index.html' : rest))
  if (!file.startsWith(base + sep)) return res.writeHead(403).end()
  try { const b = await readFile(file); res.writeHead(200, { 'content-type': type[extname(file)] ?? 'application/octet-stream' }).end(b) } catch { res.writeHead(404).end() }
})
await new Promise((r) => server.listen(0, '127.0.0.1', r))

const browser = await chromium.launch({ headless: true, args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader'] })
const page = await browser.newPage({ viewport: { width: 900, height: 560 } })
const errors = []
page.on('pageerror', (e) => errors.push(e.message))
page.on('console', (m) => { if (m.type() === 'error' && !/favicon/.test(m.text() + m.location().url)) errors.push(m.text()) })
await page.goto(`http://127.0.0.1:${server.address().port}/examples/threejs/?test=1&animals=${animals}`)
await page.waitForFunction(() => window.game || window.failed, null, { timeout: 60000 })
const failed = await page.evaluate(() => window.failed)
if (failed) errors.push(failed)
if (shots) await mkdir(shots, { recursive: true })

let bad = 0
const say = (ok, animal, what, words) => { if (!ok) bad++; console.log(`${ok ? 'PASS' : 'FAIL'}  ${animal.padEnd(6)} ${what.padEnd(34)} ${words}`) }
if (!failed) for (const [i, animal] of animals.entries()) {
  // each step: name, what to press, seconds, wanted state, most slide allowed (hip heights; null = a turn is being blended in or feet are tucked in, only reported)
  const plan = [
    ['stand', [], 2, 'idle', .02], ['start, then walk', ['walk'], 5, 'move', .03], ['turn left while walking', ['left'], .5, 'move', null], ['keep turning', [], 3, 'move', .04], ['straight again', ['left'], .5, 'move', null],
    ['walk to trot', ['trot'], 4, 'move', .04], ['trot', [], 3, 'move', .03], ['trot to gallop', ['gallop'], 3.5, 'move', .06], ['gallop', [], 3, 'move', .05], ['jump, then gallop', ['jump'], 2.5, 'move', .1],      // one frame at a gallop is .12 hip heights
    ['gallop to walk to stand', ['stand'], 12, 'idle', .06], ['lie down', ['lie'], 5, 'lie', null], ['get up', ['lie'], 5, 'idle', null],
  ]
  // clips that only some animals have
  const has = await page.evaluate((i) => ['sit', 'loaf', 'eat'].filter((k) => game.animals[i].has(k)), i)
  if (has.includes('sit')) plan.push(['sit down', ['sit'], 4, 'sit', null], ['get up from sitting', ['sit'], 3, 'idle', null])
  if (has.includes('loaf')) plan.push(['lie with folded paws', ['loaf'], 4, 'loaf', null], ['from folded paws to sitting', ['sit'], 5, 'sit', null], ['walk off from sitting', ['walk'], 5, 'move', .04], ['stand again', ['stand'], 4, 'idle', .06])
  if (has.includes('eat')) plan.push(['eat', ['eat'], 2.2, 'once', .02], ['head up again', [], 3, 'idle', .02])
  await page.evaluate((i) => game.pick(game.animals[i]), i)
  for (const [n, [what, press, seconds, state, most]] of plan.entries()) {
    const r = await page.evaluate(({ i, press, seconds }) => {
      const a = game.animals[i], p = a.root.position.clone(), seen = new Set()
      press.forEach((k) => game.act(k)); a.resetSlide()
      let slide, back = 0, jump = 0, was = a.root.position.clone(), v = a.speed
      for (let t = 0; t < seconds - 1e-9; t += 1 / 60) {
        slide = game.step(1 / 60); seen.add(a.state === 'once' ? a.once.name : a.state)
        const now = a.root.position.clone().sub(was); jump = Math.max(jump, now.length()); was.copy(a.root.position)
      }
      game.draw()
      return { slide, state: a.state, seen: [...seen], moved: p.distanceTo(a.root.position), speed: a.speed, step: jump * 60, top: a.data.clips.gallop.speed }
    }, { i, press, seconds })
    const worst = Math.max(...Object.values(r.slide))
    const fast = r.step > 1.3 * r.top
    say(r.state === state && !fast && (most === null || worst <= most), animal, what, `${r.seen.join(', ')}; ${fast ? `JUMPED to another place at ${r.step.toFixed(1)} m/s, ` : ''}moved ${r.moved.toFixed(2)} m, now ${r.speed.toFixed(2)} m/s; a planted foot slid ${worst.toFixed(3)}${most === null ? ', not judged here' : `, at most ${most}`}`)
    if (shots) await page.screenshot({ path: join(shots, `${animal}-${String(n).padStart(2, '0')}.jpg`), type: 'jpeg', quality: 85 })
  }
}
say(!errors.length, 'page', 'no errors', errors.join(' | ') || 'none')
await browser.close(); server.close()
console.log(bad ? `GAME PAGE FAIL: ${bad}` : 'GAME PAGE PASS')
process.exit(bad ? 1 : 0)
