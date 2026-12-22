// Shared setup of the browser tests: an isolated backend (port 8001, database frolls_e2e
// wiped on every run) and frontend (port 5174), a local Chrome or Edge, tabs that join the
// game, and helpers. It never touches the dev game.
import { execFileSync, spawn } from 'node:child_process'
import { appendFileSync, existsSync, mkdirSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { chromium } from 'playwright-core'

export const API_PORT = 8001
export const WEB_PORT = Number(process.env.WEB_PORT ?? 5174)
// The open test table: each tab picks its own name and role. With the built app
// (startServers({ built: true })) the backend serves it, so the port changes.
export let BASE = `http://localhost:${WEB_PORT}/game/1`
export const OUT = fileURLToPath(new URL('./out', import.meta.url))
const BACKEND = fileURLToPath(new URL('../backend', import.meta.url))
const FRONTEND = fileURLToPath(new URL('../frontend', import.meta.url))
const PYTHON = process.platform === 'win32' ? `${BACKEND}/.venv/Scripts/python.exe` : `${BACKEND}/.venv/bin/python`
mkdirSync(OUT, { recursive: true })

export const errors = []
export const results = []
// Each check as it happens, with the seconds since the start (the report comes at the end).
const PROGRESS = `${OUT}/progress.log`
writeFileSync(PROGRESS, '')
export const check = (name, ok, extra = '') => {
  results.push(`${ok ? 'OK  ' : 'FAIL'} ${name} ${ok ? '' : extra}`)
  appendFileSync(PROGRESS, `${Math.round(performance.now() / 1000)}s ${results.at(-1)}\n`)
}

async function waitFor(url) {
  for (let i = 0; i < 100; i++) {
    try {
      if ((await fetch(url)).ok) return
    } catch {}
    await new Promise((r) => setTimeout(r, 200))
  }
  throw new Error(`${url} is not responding`)
}

/** The production build with the test hooks (window.__store, __engine) kept in. */
export const BUILT = `${FRONTEND}/dist-test`

/**
 * Start the isolated servers on an empty database; returns a stop function. `built` serves
 * the production build from the backend, as in production, instead of the Vite dev server.
 */
export async function startServers({ built = false } = {}) {
  // Something else on our ports (e.g. a dev Vite that fell back to 5174) would silently
  // serve the wrong app.
  for (const port of built ? [API_PORT] : [API_PORT, WEB_PORT]) {
    const busy = await fetch(`http://localhost:${port}/`).then(
      () => true,
      () => false,
    )
    if (busy) throw new Error(`port ${port} already in use: stop the process using it`)
  }
  const apiEnv = {
    ...process.env,
    FROLLS_DATABASE_URL: 'postgresql+asyncpg://frolls:frolls@localhost:5432/frolls_e2e',
    FROLLS_DEV_LOGIN: 'true',
    // Uploads of the browser tests never land in the development folder.
    FROLLS_UPLOAD_DIR: join(tmpdir(), 'frolls-e2e-uploads'),
  }
  if (built) {
    execFileSync(process.execPath, ['node_modules/vite/bin/vite.js', 'build', '--outDir', BUILT, '--emptyOutDir'], {
      cwd: FRONTEND,
      env: { ...process.env, VITE_TEST_HOOKS: '1' },
      stdio: 'ignore',
    })
    apiEnv.FROLLS_STATIC_DIR = BUILT
    BASE = `http://localhost:${API_PORT}/game/1`
  }
  // Empty database: drop everything, then recreate the schema from the migrations.
  for (const target of ['base', 'head']) {
    execFileSync(PYTHON, ['-m', 'alembic', target === 'base' ? 'downgrade' : 'upgrade', target], {
      cwd: BACKEND,
      env: apiEnv,
      stdio: 'ignore',
    })
  }
  const servers = [spawn(PYTHON, ['-m', 'uvicorn', 'app.main:app', '--port', String(API_PORT)], { cwd: BACKEND, env: apiEnv })]
  if (!built)
    servers.push(spawn(process.execPath, ['node_modules/vite/bin/vite.js', '--port', String(WEB_PORT), '--strictPort'], {
      cwd: FRONTEND,
      env: {
        ...process.env,
        FROLLS_API_URL: `http://localhost:${API_PORT}`,
        FROLLS_VITE_CACHE_DIR: 'node_modules/.vite-e2e',
      },
    }))
  const stop = () => servers.forEach((s) => s.kill())
  process.on('exit', stop)
  await waitFor(`http://localhost:${API_PORT}/health`)
  await waitFor(BASE)
  return stop
}

export async function launchBrowser(args = []) {
  const candidates = [
    process.env.CHROME_PATH,
    'C:/Program Files/Google/Chrome/Application/chrome.exe',
    'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
    '/usr/bin/google-chrome',
    '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  ].filter(Boolean)
  const executablePath = candidates.find((p) => existsSync(p))
  if (!executablePath) throw new Error('Chrome/Edge not found: set CHROME_PATH')
  // CHROME_ARGS: more flags, e.g. "--use-angle=gl-egl --ignore-gpu-blocklist" draws with the
  // GPU on Linux instead of in software.
  const more = (process.env.CHROME_ARGS ?? '').split(' ').filter(Boolean)
  return chromium.launch({ executablePath, headless: !process.env.HEADED, args: [...args, ...more] })
}

/** A new browser tab (own context, so its own player) that joins the game. */
export async function tab(browser, name, gm) {
  const ctx = await browser.newContext({ viewport: { width: 1400, height: 850 }, locale: 'en-US' })
  const page = await ctx.newPage()
  page.on('pageerror', (e) => errors.push(`${name}: ${e.message}`))
  page.on('console', (m) => m.type() === 'error' && errors.push(`${name} console: ${m.text()}`))
  await page.goto(BASE)
  await page.getByPlaceholder('e.g. Aria the Ranger').fill(name)
  if (gm) await page.getByRole('button', { name: 'Game Master' }).click()
  await page.getByRole('button', { name: 'Join' }).click()
  await page.waitForSelector('canvas')
  await page.waitForFunction(() => window.__engine && window.__store?.page)
  await page.waitForTimeout(500)
  return page
}

export const state = (page) =>
  page.evaluate(() => {
    const s = window.__store
    return JSON.parse(
      JSON.stringify({
        objects: [...s.objects.values()],
        selection: s.selection,
        page: s.page,
        game: s.game,
        players: s.players,
        tool: s.tool,
      }),
    )
  })
export const toClient = (page, x, y) => page.evaluate(([x, y]) => window.__engine.worldToClient(x, y), [x, y])
export const drag = async (page, a, b, steps = 8) => {
  await page.mouse.move(a.x, a.y)
  await page.mouse.down()
  await page.mouse.move(b.x, b.y, { steps })
  await page.mouse.up()
}

/** Print the results and set the exit code. */
export function report() {
  console.log(results.join('\n'))
  if (errors.length) console.log('JavaScript errors:', errors)
  const failed = results.filter((r) => r.startsWith('FAIL')).length
  console.log(`\n${results.length - failed}/${results.length} checks passed. Screenshots in ${OUT}`)
  process.exitCode = failed || errors.length ? 1 : 0
}
