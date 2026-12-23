// End-to-end check of the game mechanics with two real browser tabs (GM + player).
// Isolated servers and database: see harness.mjs. Needs a local Chrome or Edge.
// Usage: npm run e2e            (headless)
//        HEADED=1 npm run e2e   (watch it)
import { BASE, OUT, check, drag, errors, launchBrowser, report, results, startServers, state, tab as openTab, toClient } from './harness.mjs'

const stopServers = await startServers()
const browser = await launchBrowser()
const tab = (name, gm) => openTab(browser, name, gm)

let gm, pl
try {
gm = await tab('Master', true)

pl = await tab('Aria', false)

// 1. GM creates token
await gm.getByTitle('New token').click()
await gm.waitForTimeout(400)
let g = await state(gm)
const tok = g.objects.find((o) => o.kind === 'token')
check('GM creates token', !!tok)
let p = await state(pl)
check('player sees token', p.objects.some((o) => o.id === tok.id))

// Labels of the rulers other players are showing on this tab.
const remoteRulers = (page) =>
  page.evaluate(() => [...window.__engine.remoteRulers.values()].map((r) => r.label.text))
const waitRemoteRulers = (page, count) =>
  page
    .waitForFunction((n) => window.__engine.remoteRulers.size === n, count, { timeout: 3000 })
    .then(() => true, () => false)

// 2. GM drags token ~3 cells right, snapped
const from = await toClient(gm, tok.x, tok.y)
const zoom = await gm.evaluate(() => window.__engine.zoom)
await gm.mouse.move(from.x, from.y)
await gm.mouse.down()
// Mid-drag the token must already sit on a cell centre, not glide freely.
await gm.mouse.move(from.x + 70 * 1.4 * zoom, from.y + 70 * 0.3 * zoom, { steps: 6 })
const mid = await gm.evaluate((id) => {
  const r = window.__engine.views.get(id).root
  return { x: r.x, y: r.y }
}, tok.id)
check('token stays on cell centres while dragged', mid.x % 70 === 35 && mid.y % 70 === 35, `${mid.x},${mid.y}`)
await gm.mouse.move(from.x + 70 * 3 * zoom + 5, from.y, { steps: 6 })
const dragLabel = await gm.evaluate(() => window.__engine.overlayLabel.text)
const seenDrag = (await waitRemoteRulers(pl, 1)) && (await pl.waitForFunction(
  (t) => [...window.__engine.remoteRulers.values()][0]?.label.text === t, dragLabel, { timeout: 3000 },
).then(() => true, () => false))
check('player sees the GM drag distance live', seenDrag, `${dragLabel} vs ${await remoteRulers(pl)}`)
await gm.mouse.up()
check('drag distance disappears for the player on drop', await waitRemoteRulers(pl, 0))
await gm.waitForTimeout(500)
g = await state(gm)
p = await state(pl)
const moved = g.objects.find((o) => o.id === tok.id)
const pMoved = p.objects.find((o) => o.id === tok.id)
check('drag moves token with snap', moved.x === tok.x + 210, `x ${tok.x} -> ${moved.x}`)
check('player receives the position', pMoved.x === moved.x && pMoved.y === moved.y)

// 3. Player cannot drag uncontrolled token
const pc = await toClient(pl, moved.x, moved.y)
await drag(pl, pc, { x: pc.x + 100, y: pc.y })
await pl.waitForTimeout(400)
p = await state(pl)
check('player can NOT move tokens of others', p.objects.find((o) => o.id === tok.id).x === moved.x)

// 4. GM gives control to Aria via editor (double click)
const ariaId = await pl.evaluate(() => window.__store.me.id)
const gc = await toClient(gm, moved.x, moved.y)
await gm.mouse.dblclick(gc.x, gc.y)
const dialog = gm.getByRole('dialog', { name: 'Token settings' })
await dialog.waitFor()
await dialog.locator('label.field input').first().fill('Aria the Ranger')
await dialog.locator(`[data-player-id="${ariaId}"]`).click()
await dialog.getByRole('button', { name: 'Bars' }).click()
await dialog.getByLabel('HP value', { exact: true }).fill('22')
await dialog.getByLabel('HP max', { exact: true }).fill('30')
await dialog.getByRole('button', { name: 'Statuses' }).click()
await dialog.getByTitle('Poisoned').click()
await dialog.getByRole('button', { name: 'Save' }).click()
await gm.waitForTimeout(500)
p = await state(pl)
let t2 = p.objects.find((o) => o.id === tok.id)
check(
  'editor: name, control, bars, statuses',
  t2.props.name === 'Aria the Ranger' &&
    t2.props.controlled_by?.includes(ariaId) &&
    t2.props.bar1?.value === 22 &&
    t2.props.statuses?.includes('poisoned'),
  JSON.stringify(t2.props),
)

// 4b. Resize keeps the opposite corner fixed and lands on grid lines
await gm.evaluate((id) => window.__store.setSelection([id]), tok.id)
const box = (o) => ({ l: o.x - o.width / 2, t: o.y - o.height / 2, r: o.x + o.width / 2, b: o.y + o.height / 2 })
const b0 = box(t2)
await drag(gm, await toClient(gm, b0.r, b0.b), await toClient(gm, b0.r + 75, b0.b + 60))
await gm.waitForTimeout(400)
const b1 = box((await state(gm)).objects.find((o) => o.id === tok.id))
check('resize from bottom-right keeps top-left', b1.l === b0.l && b1.t === b0.t && b1.r === b0.r + 70 && b1.b === b0.b + 70, JSON.stringify({ b0, b1 }))
await drag(gm, await toClient(gm, b1.l, b1.t), await toClient(gm, b1.l + 65, b1.t + 72))
await gm.waitForTimeout(400)
const b2 = box((await state(pl)).objects.find((o) => o.id === tok.id))
check('resize from top-left keeps bottom-right', b2.r === b1.r && b2.b === b1.b && b2.l === b1.l + 70 && b2.t === b1.t + 70, JSON.stringify({ b1, b2 }))
await gm.screenshot({ path: `${OUT}/resize-handles.png` })
// Image off the grid with a size of 100 px (1.43 cells): resizing gives whole cells on grid lines.
const imgId = await gm.evaluate(() => {
  const s = window.__store
  const id = crypto.randomUUID()
  s.createObjects([
    { id, page_id: s.page.id, kind: 'image', layer: 'objects', x: 1213, y: 333, width: 100, height: 100, rotation: 0, props: { name: 'odd' } },
  ])
  s.setSelection([id])
  return id
})
await gm.waitForTimeout(400)
await drag(gm, await toClient(gm, 1263, 383), await toClient(gm, 1263 + 80, 383 + 50))
await gm.waitForTimeout(400)
const img = (await state(gm)).objects.find((o) => o.id === imgId)
// Top-left was at 1163,283: it settles on the nearest grid line (1190,280).
check(
  'resize gives whole cells aligned to the grid',
  img.width === 210 && img.height === 140 && img.x - img.width / 2 === 1190 && img.y - img.height / 2 === 280,
  JSON.stringify(img && { x: img.x, y: img.y, w: img.width, h: img.height }),
)
await gm.evaluate((id) => window.__store.deleteObjects([id]), imgId)

// 5. Player drags own token now
t2 = (await state(pl)).objects.find((o) => o.id === tok.id)
const pc2 = await toClient(pl, t2.x, t2.y)
const pz = await pl.evaluate(() => window.__engine.zoom)
await drag(pl, pc2, { x: pc2.x, y: pc2.y + 70 * 2 * pz + 4 })
await pl.waitForTimeout(500)
g = await state(gm)
check('player moves own token', g.objects.find((o) => o.id === tok.id).y === t2.y + 140)

// 6. Player HUD: name and statuses only, no bar fields
await pl.evaluate((id) => window.__store.setSelection([id]), tok.id)
await pl.waitForTimeout(200)
check('HUD has no bar fields', (await pl.locator('.hud input').count()) === 0)
const hpBubble = pl.getByRole('textbox', { name: 'HP', exact: true })
await hpBubble.fill('-5')
await hpBubble.press('Enter')
await pl.waitForTimeout(400)
g = await state(gm)
const hpBar = g.objects.find((o) => o.id === tok.id).props.bar1
check('HP bubble: relative -5, max shown below', hpBar.value === 17 && (await pl.locator('.bubble .max').first().innerText()) === '30', JSON.stringify(hpBar))
await pl.locator('.hud-wrap').screenshot({ path: `${OUT}/hud-bubbles.png` })
// Close-up of the token: bars sit inside the bottom of its box.
const tokNow = g.objects.find((o) => o.id === tok.id)
await pl.evaluate((t) => {
  window.__store.setSelection([])
  window.__engine.zoomBy(3 / window.__engine.zoom)
  window.__engine.centerOn(t.x, t.y)
}, tokNow)
await pl.waitForTimeout(200)
const tcl = await toClient(pl, tokNow.x, tokNow.y)
const half = (Math.max(tokNow.width, tokNow.height) / 2) * 3 + 40
await pl.screenshot({ path: `${OUT}/token-bars.png`, clip: { x: tcl.x - half, y: tcl.y - half, width: half * 2, height: half * 2 } })
await pl.evaluate((id) => {
  window.__engine.fitPage()
  window.__store.setSelection([id])
}, tok.id)
await pl.waitForTimeout(200)
await pl.locator('.hud').getByRole('button', { name: 'Statuses' }).click()
await pl.locator('.hud .statuses').getByTitle('Prone').click()
await pl.waitForTimeout(400)
g = await state(gm)
check('HUD: toggle status', g.objects.find((o) => o.id === tok.id).props.statuses?.includes('prone'))
await pl.screenshot({ path: `${OUT}/hud.png` })

// 7. GM layer secret token
await gm.getByTitle(/GM layer/).click()
await gm.getByTitle('New token').click()
await gm.waitForTimeout(400)
g = await state(gm)
p = await state(pl)
const secret = g.objects.find((o) => o.layer === 'gm')
check('GM layer token hidden from players', !!secret && !p.objects.some((o) => o.id === secret.id))
await gm.getByTitle(/Objects & Tokens layer/).click()

// 8. Player draws rectangle
await pl.evaluate(() => (window.__store.tool = 'draw-rect'))
await drag(pl, await toClient(pl, 100, 100), await toClient(pl, 300, 250))
await pl.waitForTimeout(400)
g = await state(gm)
check('player draws a rectangle', g.objects.some((o) => o.kind === 'path' && o.props.shape === 'rect'))

// 9. Freehand
await pl.evaluate(() => (window.__store.tool = 'draw-free'))
const f1 = await toClient(pl, 400, 100)
await pl.mouse.move(f1.x, f1.y)
await pl.mouse.down()
for (let i = 1; i <= 20; i++) await pl.mouse.move(f1.x + i * 6, f1.y + Math.sin(i / 2) * 20)
await pl.mouse.up()
await pl.waitForTimeout(400)
g = await state(gm)
const free = g.objects.find((o) => o.kind === 'path' && o.props.shape === 'free')
check('freehand drawing', !!free && free.props.points.length > 10)

// 10. Spell area circle, 3 cells
await pl.evaluate(() => (window.__store.tool = 'template-circle'))
const c1 = await toClient(pl, 735, 735)
const c2 = await toClient(pl, 945, 735)
await pl.mouse.move(c1.x, c1.y)
await pl.mouse.down()
await pl.mouse.move(c2.x, c2.y, { steps: 6 })
await pl.screenshot({ path: `${OUT}/template-drag.png` })
await pl.mouse.up()
await pl.waitForTimeout(400)
g = await state(gm)
const area = g.objects.find((o) => o.kind === 'template')
check('circle area created (3 cells radius)', !!area && area.props.shape === 'circle' && Math.abs(area.props.size - 245) < 2, area && `size ${area.props.size}`)
const areasBefore = g.objects.filter((o) => o.kind === 'template').length
const c3 = await toClient(pl, 315, 315)
await pl.mouse.click(c3.x, c3.y)
await pl.waitForTimeout(300)
g = await state(gm)
check('click with circle tool creates no area', g.objects.filter((o) => o.kind === 'template').length === areasBefore)

// 10b. Cone and square from the area flyout: the cone grows by whole cells from a cell corner,
// the square covers whole cells from the first cell towards the cursor.
async function dragArea(tool, from, to) {
  await pl.evaluate((t) => (window.__store.tool = t), tool)
  const a = await toClient(pl, from[0], from[1])
  const b = await toClient(pl, to[0], to[1])
  await pl.mouse.move(a.x, a.y)
  await pl.mouse.down()
  await pl.mouse.move(b.x, b.y, { steps: 6 })
  await pl.mouse.up()
  await pl.waitForTimeout(400)
  const st = await state(gm)
  return st.objects.filter((o) => o.kind === 'template').at(-1)
}
const cone = await dragArea('template-cone', [702, 698], [915, 705])
check('cone area from a cell corner, 3 cells long, facing east', cone?.props.shape === 'cone' && cone.x === 700 && cone.y === 700 && Math.abs(cone.props.size - 210) < 1 && (cone.rotation < 3 || cone.rotation > 357), cone && JSON.stringify({ x: cone.x, y: cone.y, size: cone.props.size, rot: cone.rotation }))
const square = await dragArea('template-square', [385, 385], [525, 520])
check('square area of 3 x 3 cells', square?.props.shape === 'square' && square.x === 455 && square.y === 455 && Math.abs(square.props.size - 105) < 1, square && JSON.stringify({ x: square.x, y: square.y, size: square.props.size }))
await gm.evaluate((ids) => window.__store.deleteObjects(ids), [cone?.id, square?.id].filter(Boolean))
await pl.waitForTimeout(300)
await pl.evaluate(() => (window.__store.tool = 'select'))
const m1 = await toClient(pl, 735, 735)
const m2 = await toClient(pl, 785, 755)
await pl.mouse.move(m1.x, m1.y)
await pl.mouse.down()
await pl.mouse.move(m2.x, m2.y, { steps: 6 })
await pl.mouse.up()
await pl.waitForTimeout(400)
g = await state(gm)
const movedArea = g.objects.find((o) => o.id === area?.id)
check('moved area snaps to a cell centre', !!movedArea && movedArea.x === 805 && movedArea.y === 735, movedArea && `at ${movedArea.x},${movedArea.y}`)

// 11. Ruler (screenshot)
await pl.evaluate(() => (window.__store.tool = 'ruler'))
// Start right next to a grid corner: the ruler must still begin at the cell centre.
const r1 = await toClient(pl, 138, 488)
const r2 = await toClient(pl, 105 + 280, 525 + 210)
await pl.mouse.move(r1.x, r1.y)
await pl.mouse.down()
const rulerStart = await pl.evaluate(() => window.__engine.gesture.start)
check('ruler starts at a cell centre', rulerStart.x === 105 && rulerStart.y === 455, JSON.stringify(rulerStart))
await pl.mouse.move(r2.x, r2.y, { steps: 6 })
await pl.screenshot({ path: `${OUT}/ruler.png` })
const rulerLabel = await pl.evaluate(() => window.__engine.overlayLabel.text)
const seenRuler = await gm.waitForFunction(
  (t) => [...window.__engine.remoteRulers.values()][0]?.label.text === t, rulerLabel, { timeout: 3000 },
).then(() => true, () => false)
check('GM sees the player ruler live', seenRuler, `${rulerLabel} vs ${await remoteRulers(gm)}`)
await gm.screenshot({ path: `${OUT}/ruler-shared.png` })
await pl.mouse.up()
check('ruler disappears for the GM on release', await waitRemoteRulers(gm, 0))
await pl.evaluate(() => (window.__store.tool = 'select'))

// 12. Text tool (GM)
await gm.evaluate(() => (window.__store.tool = 'text'))
const tp = await toClient(gm, 900, 200)
await gm.mouse.click(tp.x, tp.y)
await gm.locator('.text-input').fill('Dragon Tavern')
await gm.locator('.text-input').press('Enter')
await gm.waitForTimeout(400)
p = await state(pl)
check('text on the map', p.objects.some((o) => o.kind === 'text' && o.props.text === 'Dragon Tavern'))
await gm.evaluate(() => (window.__store.tool = 'select'))

// 13. Turn order
await gm.evaluate((id) => window.__store.setSelection([id]), tok.id)
if (!(await gm.locator('div.tracker').isVisible())) await gm.getByRole('button', { name: 'Turn order' }).click()
await gm.getByRole('button', { name: 'Add selected' }).click({ timeout: 4000 })
await gm.waitForTimeout(500)
p = await state(pl)
check('turn order: entry added', p.game.turn_order.length === 1)
check('the tracker does not pop open for the player (the ribbon is their view)', !(await pl.locator('div.tracker').isVisible()))

// 14. Context menu: right click on token -> to GM layer hides from player
const rc = await toClient(gm, g.objects.find((o) => o.id === tok.id).x, g.objects.find((o) => o.id === tok.id).y)
await gm.mouse.click(rc.x, rc.y, { button: 'right' })
await gm.getByRole('menu').getByRole('button', { name: /GM$/ }).click()
await gm.waitForTimeout(400)
p = await state(pl)
check('context menu: move to GM layer', !p.objects.some((o) => o.id === tok.id))
check('turn order entry hidden from players when token on GM layer', p.game.turn_order.length === 0)
await gm.evaluate((id) => window.__store.updateObjects([{ id, layer: 'objects' }]), tok.id)
await gm.waitForTimeout(300)

// 15. Whisper
await pl.getByLabel('Chat message').fill('/w gm I have a secret plan')
await pl.keyboard.press('Enter')
await gm.waitForTimeout(400)
check('whisper to GM', (await gm.locator('.log').innerText()).includes('I have a secret plan'))

// 16. New page + move players
await gm.getByTitle('New page').click()
await gm.waitForTimeout(400)
const pages = await gm.evaluate(() => window.__store.pages.map((x) => ({ id: x.id, name: x.name })))
const newPage = pages[pages.length - 1]
await gm.locator('.tab', { hasText: newPage.name }).locator('.tab-menu').click()
const menuLayout = await gm.evaluate(() => {
  const bar = document.querySelector('.topbar').getBoundingClientRect()
  const menu = document.querySelector('.topbar .menu').getBoundingClientRect()
  const strip = document.querySelector('.topbar .pages')
  return { overflows: menu.bottom > bar.bottom + 100, noScroll: strip.scrollHeight <= strip.clientHeight }
})
check('page menu drops below the top bar', menuLayout.overflows && menuLayout.noScroll)
await gm.screenshot({ path: `${OUT}/page-menu.png` })
await gm.getByRole('button', { name: 'Move all players here' }).click()
await pl.waitForTimeout(500)
p = await state(pl)
check('player moved to the new page', p.page.id === newPage.id)
await gm.evaluate((id) => window.__store.send({ type: 'game.player_page', page_id: id }), pages[0].id)
await pl.waitForTimeout(500)
await gm.evaluate((id) => window.__store.send({ type: 'page.delete', id }), newPage.id)
await gm.waitForTimeout(300)

// 17. Reload persistence (same tab identity)
await pl.reload()
await pl.waitForFunction(() => window.__engine && window.__store?.page)
await pl.waitForTimeout(600)
p = await state(pl)
check(
  'after reload: same identity and saved state',
  p.objects.some((o) => o.id === tok.id) && p.players.filter((x) => x.id === ariaId).length === 1,
)

// 18. Zoom wheel
const before = await gm.evaluate(() => window.__engine.zoom)
await gm.mouse.move(600, 400)
await gm.mouse.wheel(0, -300)
await gm.waitForTimeout(200)
check('mouse wheel zoom', (await gm.evaluate(() => window.__engine.zoom)) > before)
await gm.evaluate(() => window.__engine.fitPage())

// 19. Settings tab: the wheel can pan instead of zooming, and the choice persists
await gm.getByRole('button', { name: 'Settings', exact: true }).click()
await gm.getByRole('button', { name: 'Pan the map' }).click()
const z0 = await gm.evaluate(() => window.__engine.zoom)
const o0 = await toClient(gm, 0, 0)
await gm.mouse.move(600, 400)
await gm.mouse.wheel(0, 200)
await gm.waitForTimeout(200)
const o1 = await toClient(gm, 0, 0)
check(
  'settings: wheel pans the map',
  (await gm.evaluate(() => window.__engine.zoom)) === z0 && Math.abs(o1.y - o0.y - -200) < 1,
  `zoom ${z0} dy ${o1.y - o0.y}`,
)
await gm.reload()
await gm.waitForFunction(() => window.__engine && window.__store?.page)
check('personal settings saved', (await gm.evaluate(() => window.__store.settings.wheel)) === 'pan')

// 20. Measurement system: metric by default, GM switch converts the page for everyone
p = await state(pl)
const metric = p.page.scale_number === 1.5 && p.page.scale_unit === 'm' && p.game.settings.measurement === 'metric'
await gm.getByRole('button', { name: 'Settings', exact: true }).click()
await gm.getByRole('button', { name: 'Imperial' }).click()
await pl.waitForFunction(() => window.__store.page?.scale_unit === 'ft', null, { timeout: 3000 }).catch(() => {})
p = await state(pl)
check(
  'units: metric by default, GM switches to imperial',
  metric && p.page.scale_number === 5 && p.page.scale_unit === 'ft',
  `${p.page.scale_number} ${p.page.scale_unit}`,
)
await gm.getByRole('button', { name: 'Metric' }).click()
await gm.waitForTimeout(300)
await gm.screenshot({ path: `${OUT}/settings.png` })

// 21. Page settings: the grid opacity slider reaches both ends
await gm.getByRole('button', { name: 'Settings', exact: true }).click()
await gm.getByRole('tab', { name: 'Page' }).click()
const slider = gm.locator('input[type="range"]').first()
const sb = await slider.boundingBox()
const opacity = () => gm.evaluate(() => window.__store.page.grid_opacity)
await gm.mouse.move(sb.x + sb.width / 2, sb.y + sb.height / 2)
await gm.mouse.down()
await gm.mouse.move(sb.x - 40, sb.y + sb.height / 2, { steps: 8 })
await gm.mouse.up()
await gm.waitForTimeout(300)
const low = await opacity()
await gm.mouse.move(sb.x + sb.width / 2, sb.y + sb.height / 2)
await gm.mouse.down()
await gm.mouse.move(sb.x + sb.width + 40, sb.y + sb.height / 2, { steps: 8 })
await gm.mouse.up()
await gm.waitForTimeout(300)
const high = await opacity()
await slider.screenshot({ path: `${OUT}/opacity-slider.png` })
check('grid opacity slider reaches 0% and 100%', low === 0 && high === 1, `${low} / ${high}`)

// 22. The grid is drawn over the map layer, under tokens
const order = await gm.evaluate(() => window.__engine.world.children.map((c) => c.label || ''))
check('grid sits between map layer and objects', order.indexOf('layer:map') < order.indexOf('grid') && order.indexOf('grid') < order.indexOf('layer:objects'), order.join(','))

// 23. Token stamp: an image dropped on the map is framed before becoming a token
await gm.evaluate(() => (window.__store.layer = 'objects'))
const pngBase64 = await gm.evaluate(() => {
  const c = document.createElement('canvas')
  c.width = 300
  c.height = 200
  const ctx = c.getContext('2d')
  ctx.fillStyle = 'rgb(200 80 120)'
  ctx.fillRect(0, 0, 300, 200)
  ctx.fillStyle = 'rgb(80 200 160)'
  ctx.fillRect(100, 50, 100, 100)
  return c.toDataURL('image/png').split(',')[1]
})
const tokensBefore = (await state(gm)).objects.filter((o) => o.kind === 'token').length
await gm.evaluate((b64) => {
  const bytes = Uint8Array.from(atob(b64), (ch) => ch.charCodeAt(0))
  const dt = new DataTransfer()
  dt.items.add(new File([bytes], 'hero.png', { type: 'image/png' }))
  const map = document.querySelector('.map')
  const r = map.getBoundingClientRect()
  map.dispatchEvent(new DragEvent('drop', { dataTransfer: dt, clientX: r.left + r.width / 2, clientY: r.top + r.height / 2, bubbles: true }))
}, pngBase64)
const stampDialog = gm.getByRole('dialog', { name: 'Token stamp' })
await stampDialog.waitFor({ timeout: 3000 })
const stampCanvas = await stampDialog.locator('canvas').boundingBox()
await drag(gm, { x: stampCanvas.x + 170, y: stampCanvas.y + 170 }, { x: stampCanvas.x + 200, y: stampCanvas.y + 150 })
await stampDialog.getByRole('button', { name: 'Double' }).click()
await gm.screenshot({ path: `${OUT}/token-stamp.png` })
await stampDialog.getByRole('button', { name: 'Create token' }).click()
await gm.waitForFunction((n) => [...window.__store.objects.values()].filter((o) => o.kind === 'token').length > n, tokensBefore, { timeout: 5000 }).catch(() => {})
const stamped = (await state(gm)).objects.filter((o) => o.kind === 'token').at(-1)
const stampedSize = stamped && (await gm.evaluate((src) => new Promise((ok) => {
  const i = new Image()
  i.onload = () => ok([i.naturalWidth, i.naturalHeight])
  i.onerror = () => ok(null)
  i.src = src
}), stamped.props.image))
check(
  'dropped image framed into a 512 px square token',
  !!stamped && stamped.props.name === 'hero' && stampedSize?.[0] === 512 && stampedSize?.[1] === 512 && stamped.width === 70,
  JSON.stringify({ name: stamped?.props.name, stampedSize, w: stamped?.width }),
)

// 24. Token editor: "Upload image" opens the stamp too
await gm.evaluate(() => window.__store.setSelection([]))
const sc = await toClient(gm, stamped.x, stamped.y)
await gm.mouse.dblclick(sc.x, sc.y)
const editor = gm.getByRole('dialog', { name: 'Token settings' })
await editor.waitFor()
const chooser = gm.waitForEvent('filechooser')
await editor.getByRole('button', { name: 'Upload image' }).click()
await (await chooser).setFiles({ name: 'villain.png', mimeType: 'image/png', buffer: Buffer.from(pngBase64, 'base64') })
await stampDialog.waitFor({ timeout: 3000 })
// Double click on the rotation slider puts it back to 0°.
const rotation = stampDialog.getByLabel('Rotation')
await rotation.fill('90')
await rotation.dblclick()
check('stamp rotation resets on double click', (await rotation.inputValue()) === '0')
await stampDialog.getByRole('button', { name: 'Double' }).click()
await stampDialog.getByRole('button', { name: 'Create token' }).click()
await stampDialog.waitFor({ state: 'detached', timeout: 5000 })
await gm.waitForFunction(() => !document.querySelector('.dialog button[disabled]'), null, { timeout: 5000 }).catch(() => {})
await editor.getByRole('button', { name: 'Save' }).click()
await gm.waitForTimeout(500)
const restamped = (await state(gm)).objects.find((o) => o.id === stamped.id)
check('editor upload goes through the stamp', restamped.props.image !== stamped.props.image && restamped.props.image.endsWith('.webp'), restamped.props.image)

// 25. "Edit token" reframes it from the original picture, with the previous settings
const rc2 = await toClient(gm, restamped.x, restamped.y)
await gm.mouse.dblclick(rc2.x, rc2.y)
await editor.waitFor()
await editor.getByRole('button', { name: 'Edit token' }).click()
await stampDialog.waitFor({ timeout: 3000 })
const kept = await stampDialog.getByRole('button', { name: 'Double' }).evaluate((b) => b.classList.contains('on'))
await stampDialog.getByRole('button', { name: 'Bevel' }).click()
await stampDialog.getByRole('button', { name: 'Update token' }).click()
await stampDialog.waitFor({ state: 'detached', timeout: 5000 })
await editor.getByRole('button', { name: 'Save' }).click()
await gm.waitForTimeout(500)
const edited = (await state(gm)).objects.find((o) => o.id === stamped.id)
check(
  'edit token keeps the original and the settings',
  kept && edited.props.stamp?.border === 'bevel' && edited.props.stamp.source === restamped.props.stamp?.source && edited.props.image !== restamped.props.image,
  JSON.stringify({ kept, before: restamped.props.stamp, after: edited.props.stamp }),
)

// 26. Undo / redo with the keyboard, seen by the other player too
const idsBefore = new Set((await state(gm)).objects.map((o) => o.id))
await gm.keyboard.press('Escape')
await gm.getByTitle('New token').click()
await gm.waitForTimeout(400)
const fresh = (await state(gm)).objects.find((o) => !idsBefore.has(o.id))
const fc = await toClient(gm, fresh.x, fresh.y)
await gm.mouse.click(fc.x, fc.y)
await gm.keyboard.press('ArrowRight')
await gm.waitForTimeout(300)
const xOf = async (page) => (await state(page)).objects.find((o) => o.id === fresh.id)?.x
const undoTitle = await gm.getByLabel('Undo').getAttribute('title')
check('undo button names the last change', undoTitle.startsWith('Undo: moved token'), undoTitle)
await gm.keyboard.press('Control+z')
await gm.waitForTimeout(400)
check('Ctrl+Z undoes the move, for everyone', (await xOf(gm)) === fresh.x && (await xOf(pl)) === fresh.x)
await gm.keyboard.press('Control+y')
await gm.waitForTimeout(400)
check('Ctrl+Y redoes it', (await xOf(gm)) === fresh.x + 70 && (await xOf(pl)) === fresh.x + 70)

// 27. GM history: list and revert
await gm.getByRole('button', { name: 'Settings', exact: true }).click()
await gm.getByRole('tab', { name: 'History' }).click()
const historyRow = gm.locator('.history li').first()
await historyRow.waitFor({ timeout: 3000 })
const rowText = await historyRow.innerText()
check('history lists the latest change first', rowText.includes('redid: moved token'), rowText)
const rowSeq = rowText.match(/#\d+/)[0]
await historyRow.getByRole('button', { name: 'Revert' }).click()
await gm.waitForTimeout(400)
check('history revert brings the token back', (await xOf(pl)) === fresh.x)
const revertedRow = gm.locator('.history li', { hasText: `${rowSeq} ·` })
check('reverted entry is marked', (await revertedRow.innerText()).includes('reverted'))
await pl.keyboard.press('Control+z')
await pl.waitForTimeout(400)
check('a player cannot undo the GM change', (await xOf(gm)) === fresh.x)

// 28. Reconnect: only what changed while offline is sent back
await pl.evaluate(() => {
  const s = window.__store
  window.__resumed = false
  const receive = s.receive.bind(s)
  s.receive = (m) => {
    if (m.type === 'page.resume') window.__resumed = true
    receive(m)
  }
  // Drop the connection without letting it reconnect by itself.
  s.socket.closed = true
  s.socket.ws.close()
})
await pl.waitForTimeout(300)
await gm.evaluate((id) => window.__store.updateObjects([{ id, x: 1015 }]), fresh.id)
await gm.waitForTimeout(300)
await pl.evaluate(() => window.__store.connect(window.__store.identityValue))
await pl.waitForFunction(() => window.__resumed, null, { timeout: 5000 }).catch(() => {})
check('reconnect resumes instead of reloading the page', await pl.evaluate(() => window.__resumed))
check('change made while offline arrives', (await xOf(pl)) === 1015)

// 29. Journal: the GM creates a character and gives it to the player
await gm.getByRole('button', { name: 'Journal' }).click()
await gm.getByRole('button', { name: '+ Blank' }).click()
const sheet = gm.getByRole('dialog', { name: 'Character' })
await sheet.waitFor({ timeout: 3000 })
await sheet.getByLabel('Name', { exact: true }).fill('Aria the Ranger')
await sheet.getByLabel('Played by').selectOption({ label: 'Aria' })
await sheet.getByRole('button', { name: '+ Attribute' }).click()
await sheet.getByLabel('Attribute name').fill('hp')
await sheet.getByLabel('Current value').fill('18')
await sheet.getByLabel('GM Notes (hidden from players)').fill('Secretly a noble')
await sheet.getByLabel('Bio').fill('Raised by [Aria the Ranger] herself.')
// Double click on a blank spot minimizes to a movable chip; a field never does
await sheet.getByLabel('Name', { exact: true }).dblclick()
const stillOpen = await sheet.isVisible()
await sheet.locator('footer .spacer').dblclick()
const sheetChip = gm.getByRole('button', { name: 'Aria the Ranger: open the sheet' })
await sheetChip.waitFor({ timeout: 3000 })
check('double click on a blank spot minimizes the sheet', stillOpen && !(await sheet.isVisible()))
const chip0 = await sheetChip.boundingBox()
await gm.mouse.move(chip0.x + 20, chip0.y + chip0.height / 2)
await gm.mouse.down()
await gm.mouse.move(chip0.x + 220, chip0.y + chip0.height / 2 + 80, { steps: 5 })
await gm.mouse.up()
const chip1 = await sheetChip.boundingBox()
check('the minimized sheet can be dragged', Math.round(chip1.x - chip0.x) === 200 && Math.round(chip1.y - chip0.y) === 80, JSON.stringify({ chip0, chip1 }))
await sheetChip.dblclick()
await sheet.waitFor({ timeout: 3000 })
check('double click on the chip reopens the sheet with its edits', (await sheet.getByLabel('Name', { exact: true }).inputValue()) === 'Aria the Ranger')
await sheet.getByRole('button', { name: 'Save' }).click()
await sheet.waitFor({ state: 'detached', timeout: 3000 })
const heroOf = (page) => page.evaluate(() => window.__store.characters.find((c) => c.name === 'Aria the Ranger'))
await gm.waitForFunction(() => window.__store.characters.some((c) => c.name === 'Aria the Ranger' && c.attributes.length), null, { timeout: 3000 }).catch(() => {})
const hero = await heroOf(gm)
check('GM creates a character', hero?.player_id === ariaId && hero.attributes[0]?.current === '18', JSON.stringify(hero))
await pl.getByRole('button', { name: 'Journal' }).click()
const plRow = pl.locator('.journal .character', { hasText: 'Aria the Ranger' })
await plRow.waitFor({ timeout: 3000 })
check('the player sees the character they play', true)
check('the player never receives GM notes', (await heroOf(pl)).gm_notes === undefined)
await plRow.click()
const plSheet = pl.getByRole('dialog', { name: 'Character' })
await plSheet.waitFor()
check('player sheet: no GM notes, links in the bio', (await plSheet.getByLabel('GM Notes (hidden from players)').count()) === 0 && (await plSheet.locator('.bio .link').count()) === 1)
await plSheet.getByRole('button', { name: 'Close' }).first().click()

// 30. Folders
await gm.getByRole('button', { name: '+ Folder' }).click()
await gm.getByPlaceholder('Folder name').fill('Heroes')
await gm.getByPlaceholder('Folder name').press('Enter')
await gm.locator('.journal .character', { hasText: 'Aria the Ranger' }).click()
await sheet.getByLabel('Folder').selectOption({ label: 'Heroes' })
await sheet.getByRole('button', { name: 'Save' }).click()
await gm.waitForTimeout(400)
const folder = await gm.evaluate(() => window.__store.folders.find((f) => f.name === 'Heroes'))
check('character goes into a folder', !!folder && (await heroOf(gm)).folder_id === folder.id)
await gm.screenshot({ path: `${OUT}/gm-journal.png` })
check('players do not receive the GM folders', (await pl.evaluate(() => window.__store.folders.length)) === 0)

// 31. Drag the character onto the map: a linked token
const beforeDrop = new Set((await state(gm)).objects.map((o) => o.id))
await gm.locator('.journal .character', { hasText: 'Aria the Ranger' }).dragTo(gm.locator('.map'), { targetPosition: { x: 300, y: 300 } })
await gm.waitForTimeout(500)
const dropped = (await state(gm)).objects.find((o) => !beforeDrop.has(o.id))
check(
  'dragging a character onto the map places its linked token',
  dropped?.props.represents === hero.id && dropped.props.name === 'Aria the Ranger' && dropped.props.controlled_by?.includes(ariaId),
  JSON.stringify(dropped?.props),
)

// 32. Link an existing token from its settings
await gm.keyboard.press('Escape')
await gm.getByTitle('New token').click()
await gm.waitForTimeout(400)
const plain = (await state(gm)).objects.find((o) => !beforeDrop.has(o.id) && o.id !== dropped?.id)
const plainAt = await toClient(gm, plain.x, plain.y)
await gm.mouse.dblclick(plainAt.x, plainAt.y)
await dialog.waitFor()
await dialog.getByLabel('Represents character').selectOption({ label: 'Aria the Ranger' })
const linkedName = await dialog.locator('label.field input').first().inputValue()
await dialog.getByRole('button', { name: 'Save' }).click()
await gm.waitForTimeout(400)
const linked = (await state(gm)).objects.find((o) => o.id === plain.id)
check('token settings link a character', linked.props.represents === hero.id && linkedName === 'Aria the Ranger', JSON.stringify(linked.props))

// 33. Chat names: the player speaks as their character, the GM picks one
await pl.getByRole('button', { name: /Chat/ }).click()
await pl.getByLabel('Chat message').fill('Ready for adventure')
await pl.getByLabel('Chat message').press('Enter')
await gm.getByRole('button', { name: /Chat/ }).click()
await gm.getByLabel('Speaking as').selectOption({ label: 'As Aria the Ranger' })
await gm.getByLabel('Chat message').fill('The GM speaks for you')
await gm.getByLabel('Chat message').press('Enter')
await gm.waitForTimeout(500)
const speakers = await gm.evaluate(() => window.__store.chat.slice(-2).map((m) => m.speaker))
check('player chat uses the character name; GM speaks as a character', speakers.every((s) => s === 'Aria the Ranger'), JSON.stringify(speakers))
await gm.getByLabel('Speaking as').selectOption({ index: 0 })

const lastChat = (page) => page.evaluate(() => JSON.parse(JSON.stringify(window.__store.chat.at(-1))))

// 34. A player macro in the quick bar, with a roll query
await pl.getByRole('button', { name: 'Tools', exact: true }).click()
await pl.getByRole('tab', { name: 'Macros' }).click()
await pl.getByRole('button', { name: '+ Macro' }).click()
await pl.getByLabel('Macro name').fill('Hit')
await pl.getByLabel('Macro action').fill('/r 1d20+?{Bonus|2}')
await pl.getByRole('button', { name: 'Save' }).click()
const barButton = pl.locator('.quickbar button', { hasText: 'Hit' })
await barButton.waitFor({ timeout: 3000 })
await barButton.click()
const questions = pl.getByRole('dialog', { name: 'Roll questions' })
await questions.waitFor({ timeout: 3000 })
check('a roll query opens one dialog with the default', (await questions.getByLabel('Bonus').inputValue()) === '2')
await questions.getByLabel('Bonus').fill('4')
await questions.getByRole('button', { name: 'Roll' }).click()
await pl.waitForTimeout(500)
check('the macro rolls with the answer', (await lastChat(pl)).roll?.main?.expression === '1d20+4', JSON.stringify((await lastChat(pl)).roll?.main?.expression))

// 35. Roll template card
await pl.getByRole('button', { name: /Chat/ }).click()
await pl.getByLabel('Chat message').fill('&{template:default} {{name=Longbow}} {{Attack=[[1d20+7]]}}')
await pl.getByLabel('Chat message').press('Enter')
const card = gm.locator('.template').last()
await card.waitFor({ timeout: 3000 })
check('roll template shows as a card', (await card.locator('.template-title').innerText()) === 'Longbow' && (await card.locator('.inline').count()) === 1)

// 36. Token action of the character, with its attribute
await gm.locator('.journal .character', { hasText: 'Aria the Ranger' }).click({ timeout: 3000 }).catch(async () => {
  await gm.getByRole('button', { name: 'Journal' }).click()
  await gm.locator('.journal .character', { hasText: 'Aria the Ranger' }).click()
})
await sheet.getByRole('button', { name: '+ Ability' }).click()
await sheet.getByLabel('Ability name').fill('Shoot')
await sheet.getByLabel('Ability action').fill('/r 1d20+@{hp}')
await sheet.getByRole('button', { name: 'Save' }).click()
await gm.waitForTimeout(400)
const heroTokenAt = await toClient(pl, dropped.x, dropped.y)
await pl.mouse.click(heroTokenAt.x, heroTokenAt.y)
const shoot = pl.locator('.quickbar button', { hasText: 'Shoot' })
await shoot.waitFor({ timeout: 3000 })
await shoot.click()
await pl.waitForTimeout(500)
check('token action uses the character attribute', (await lastChat(pl)).roll?.main?.expression === '1d20+18', JSON.stringify((await lastChat(pl)).roll?.main))

// 37. @{target|…}: click a token to pick the target
await gm.getByRole('button', { name: /Chat/ }).click()
await gm.getByLabel('Chat message').fill('Target HP [[@{target|hp}]]')
await gm.getByLabel('Chat message').press('Enter')
await gm.waitForFunction(() => window.__store.targetPick, null, { timeout: 3000 })
const targetAt = await toClient(gm, fresh.x, fresh.y)
await gm.mouse.click(targetAt.x, targetAt.y)
await gm.waitForTimeout(500)
check('clicking a target token completes @{target|hp}', (await lastChat(gm)).roll?.inline?.[0]?.total === 10, JSON.stringify((await lastChat(gm)).roll))

// 38. 5e sheet: create it, change a score, roll from it
await gm.getByRole('button', { name: 'Journal' }).click()
await gm.locator('.journal .character', { hasText: 'Aria the Ranger' }).click()
await sheet.getByRole('button', { name: 'Create character sheet' }).click()
const strength = sheet.getByLabel('Strength score')
await strength.waitFor({ timeout: 3000 })
await strength.fill('16')
await strength.press('Tab')
await gm.waitForFunction(() => window.__store.characters.find((c) => c.name === 'Aria the Ranger')?.derived?.modifiers.str === 3, null, { timeout: 3000 }).catch(() => {})
check('the sheet computes the modifier', (await sheet.getByTitle('Strength check').innerText()) === '+3')
await sheet.getByTitle('Strength save').click()
await gm.waitForTimeout(500)
let lastCard = (await lastChat(gm)).roll?.template
check('a save from the sheet goes to chat', lastCard?.title === 'Aria the Ranger: Strength save', JSON.stringify(lastCard))
await sheet.getByRole('radio', { name: 'Adv' }).click()
await sheet.getByTitle('Strength check').click()
await gm.waitForTimeout(500)
const advRoll = (await lastChat(gm)).roll?.inline?.[0]?.expression
check('advantage rolls 2d20 and keeps the highest', advRoll === '2d20kh1+3', advRoll)
await sheet.getByRole('radio', { name: 'Normal' }).click()
await sheet.getByRole('button', { name: '+ Attack' }).click()
await sheet.getByTitle('Damage roll').waitFor({ timeout: 3000 })
await sheet.getByTitle('Damage roll').click()
await gm.waitForTimeout(500)
lastCard = (await lastChat(gm)).roll?.template
await gm.screenshot({ path: `${OUT}/gm-sheet.png` })
check('attack damage from the sheet', lastCard?.title === 'Aria the Ranger: Attack damage' && (await lastChat(gm)).roll.inline[0].expression === '1d6+3', JSON.stringify(lastCard))
await sheet.getByRole('button', { name: 'Close' }).first().click()

// 39. Damage from a chat card to the selected token: hit points of the sheet and of the token
const heroHp = () => gm.evaluate(() => {
  const c = window.__store.characters.find((x) => x.name === 'Aria the Ranger')
  return c?.sheet?.hp.current
})
const heroTokenHp = () => gm.evaluate((id) => window.__store.objects.get(id)?.props.bar1?.value, dropped.id)
check('a linked token shows the sheet hit points', (await heroTokenHp()) === (await heroHp()), `${await heroTokenHp()} vs ${await heroHp()}`)
await gm.getByRole('button', { name: /Chat/ }).click()
const dropAt = await toClient(gm, dropped.x, dropped.y)
await gm.mouse.click(dropAt.x, dropAt.y)
const damageTaken = (await lastChat(gm)).roll.inline[0].total
await gm.locator('.chat-button', { hasText: /^To selected$/ }).last().click()
await gm.waitForFunction((hp) => {
  const c = window.__store.characters.find((x) => x.name === 'Aria the Ranger')
  return c?.sheet?.hp.current !== hp
}, 10, { timeout: 3000 }).catch(() => {})
const afterHit = await heroHp()
check('applying damage lowers the sheet hit points', afterHit === Math.max(0, 10 - damageTaken), `${afterHit} after ${damageTaken}`)
await gm.waitForTimeout(300)
check('…and the token shows them', (await heroTokenHp()) === afterHit)
await gm.getByRole('button', { name: 'Journal' }).click()
await gm.locator('.journal .character', { hasText: 'Aria the Ranger' }).click()
await sheet.getByRole('button', { name: 'Long rest' }).click()
await gm.waitForTimeout(500)
check('a long rest restores the hit points', (await heroHp()) === 10 && (await heroTokenHp()) === 10)
await sheet.getByRole('button', { name: 'Close' }).first().click()

// 40. Combat: initiative for the selected tokens, action economy, next turn
await gm.keyboard.press('Escape')
// Selecting on the map is covered above; here two known tokens are selected directly.
await gm.evaluate((ids) => window.__store.setSelection(ids), [dropped.id, fresh.id])
const tracker = gm.locator('div.tracker')
if (!(await tracker.isVisible())) await gm.getByTitle('Turn Order').click()
await tracker.getByRole('button', { name: '🎲 Initiative' }).click()
await gm.waitForFunction((ids) => {
  const order = window.__store.game?.turn_order ?? []
  return ids.every((id) => order.some((e) => e.object_id === id))
}, [dropped.id, fresh.id], { timeout: 3000 }).catch(() => {})
const combat = await gm.evaluate(() => JSON.parse(JSON.stringify(window.__store.game)))
const rolled = combat.turn_order.filter((e) => [dropped.id, fresh.id].includes(e.object_id))
check('initiative puts the selected tokens in the tracker', rolled.length === 2 && combat.settings.round >= 1, JSON.stringify(combat.turn_order))
const values = combat.turn_order.map((e) => Number(e.value))
check('the tracker is sorted, highest first', values.every((v, i) => i === 0 || values[i - 1] >= v), values.join(','))
await tracker.locator('.economy .chip', { hasText: /^Action$/ }).click()
await gm.waitForTimeout(400)
check('the action of the current combatant can be marked as used', await gm.evaluate(() => !!window.__store.game.turn_order[0].used?.action))
const firstBefore = combat.turn_order[0].id
await tracker.getByRole('button', { name: 'Next turn ▶' }).click()
await gm.waitForTimeout(400)
const afterNext = await gm.evaluate(() => JSON.parse(JSON.stringify(window.__store.game.turn_order)))
check('next turn moves on and resets the actions', afterNext[0].id !== firstBefore && !afterNext[0].used?.action)
await gm.screenshot({ path: `${OUT}/gm-combat.png` })

// 41. Spells: a slot, an effect on the target, concentration on the caster
const effectsOf = (id) => gm.evaluate((oid) => (window.__store.objects.get(oid)?.props.effects ?? []).map((e) => e.name), id)
await gm.getByRole('button', { name: 'Journal' }).click()
await gm.locator('.journal .character', { hasText: 'Aria the Ranger' }).click()
await sheet.getByLabel('Spellcasting ability').selectOption('wis')
await sheet.getByLabel('Level 1 slots').fill('2')
await sheet.getByLabel('Level 1 slots').press('Tab')
await sheet.getByRole('button', { name: '+ Spell' }).click()
const spellEdit = sheet.locator('.attack-edit').last()
await spellEdit.getByLabel('Name').fill('Bless')
await spellEdit.getByLabel('Name').press('Tab')
await gm.waitForTimeout(300)
await spellEdit.getByLabel('concentration').check()
await gm.waitForTimeout(300)
await spellEdit.getByLabel('Effect').selectOption('bless')
await gm.waitForTimeout(500)
await gm.evaluate((id) => window.__store.setSelection([id]), fresh.id)
await sheet.getByRole('button', { name: 'Cast' }).click()
await gm.waitForTimeout(800)
const heroSheet = await gm.evaluate(() => JSON.parse(JSON.stringify(window.__store.characters.find((c) => c.name === 'Aria the Ranger').sheet)))
check('casting uses a spell slot', heroSheet.spellcasting.slots['1']?.used === 1, JSON.stringify(heroSheet.spellcasting))
check('the spell puts its effect on the target', (await effectsOf(fresh.id)).includes('Bless'), JSON.stringify(await effectsOf(fresh.id)))
const heroStatuses = await gm.evaluate((id) => window.__store.objects.get(id)?.props.statuses ?? [], dropped.id)
check('the caster concentrates', heroStatuses.includes('concentrating'), JSON.stringify(heroStatuses))
const blessDef = heroSheet.spells.find((s) => s.name === 'Bless')?.effects?.[0]
check('the chosen preset becomes the spell\'s own effect definition', blessDef?.effect?.preset === 'bless' && blessDef.effect.modifiers.length === 1, JSON.stringify(blessDef))
check('the effect select shows the preset of the definition', (await spellEdit.getByLabel('Effect').inputValue().catch(() => '')) === 'bless')
await sheet.getByRole('button', { name: 'Close' }).first().click()
// Target limit: Bless with three targets, four at a level 2 slot.
await gm.evaluate((id) => {
  const sp = window.__store.characters.find((c) => c.name === 'Aria the Ranger').sheet.spells.find((s) => s.name === 'Bless')
  window.__store.startSpell(id, { ...sp, targets: 3, upcast_targets: 1 }, 2)
}, dropped.id)
check('casting shows how many targets the spell allows', (await gm.getByTestId('mode-banner').textContent().catch(() => ''))?.includes('0/4 picked'))
await gm.evaluate(() => window.__store.cancelTargeting())

// 42. Effects from the token HUD: list, add a preset, remove
await gm.evaluate((id) => window.__store.setSelection([id]), fresh.id)
await gm.getByRole('button', { name: /^Effects/ }).click()
await gm.getByRole('button', { name: '+ Add effect' }).click()
const effectDialog = gm.getByRole('dialog', { name: 'Add effect' })
await effectDialog.getByLabel('Effect').selectOption('shield')
await effectDialog.getByRole('button', { name: 'Apply' }).click()
await gm.waitForTimeout(500)
check('an effect added from the HUD', (await effectsOf(fresh.id)).includes('Shield'), JSON.stringify(await effectsOf(fresh.id)))
await gm.getByRole('button', { name: /^Effects/ }).click()
await gm.getByRole('button', { name: 'Remove Shield' }).click()
await gm.waitForTimeout(500)
check('an effect removed from the HUD', !(await effectsOf(fresh.id)).includes('Shield'))
await gm.screenshot({ path: `${OUT}/gm-effects.png` })

// 43. Compendium: a monster dragged onto the map, a spell added to a sheet
await gm.getByRole('button', { name: 'Compendium' }).click()
await gm.getByLabel('Search the compendium').fill('goblin warrior')
const goblinRow = gm.locator('.compendium .result', { has: gm.locator('.name', { hasText: /^Goblin Warrior$/ }) })
await goblinRow.waitFor({ timeout: 3000 })
await goblinRow.dragTo(gm.locator('.map'), { targetPosition: { x: 420, y: 520 } })
await gm.waitForFunction(() => [...window.__store.objects.values()].some((o) => o.props.name === 'Goblin Warrior 1'), null, { timeout: 4000 }).catch(() => {})
const goblinToken = (await state(gm)).objects.find((o) => o.props.name === 'Goblin Warrior 1')
check('a compendium monster dropped on the map becomes a numbered token', !!goblinToken && goblinToken.props.bar1?.max === 10, JSON.stringify(goblinToken?.props))
const goblinNpc = await gm.evaluate(() => window.__store.characters.find((c) => c.name === 'Goblin Warrior')?.sheet?.cr)
check('…and an NPC in the journal with its stat block', goblinNpc === '1/4', goblinNpc)
await gm.locator('.compendium .seg button', { hasText: 'Spells' }).click()
await gm.getByLabel('Search the compendium').fill('fireball')
await gm.locator('.compendium .result', { has: gm.locator('.name', { hasText: /^Fireball\W*$/ }) }).click()
await gm.getByLabel('Add the spell to').selectOption({ label: 'Aria the Ranger' })
await gm.getByRole('button', { name: 'Add spell' }).click()
await gm.waitForTimeout(600)
const heroSpells = await gm.evaluate(() => window.__store.characters.find((c) => c.name === 'Aria the Ranger').sheet.spells.map((s) => s.name))
check('a compendium spell added to a sheet', heroSpells.includes('Fireball'), JSON.stringify(heroSpells))
await gm.screenshot({ path: `${OUT}/gm-compendium.png` })

// 43b. Rules editor: the game's own Fireball reaches the sheet that has it; back to the SRD
const ariaFireball = () => gm.evaluate(() => window.__store.characters.find((c) => c.name === 'Aria the Ranger').sheet.spells.find((s) => s.ref === 'srd-2024_fireball')?.damage)
await gm.getByRole('button', { name: '✎ Edit for this game' }).click()
const rulesEd = gm.getByRole('dialog', { name: 'Rules editor' })
const damageField = rulesEd.getByLabel('Damage', { exact: true })
await damageField.waitFor({ timeout: 4000 })
check('the rules editor opens on the SRD spell with its fields', (await damageField.inputValue()) === '8d6')
await damageField.fill('10d6')
await damageField.press('Tab')
await rulesEd.getByText('✓ Valid').waitFor({ timeout: 4000 }).catch(() => {})
await rulesEd.getByRole('button', { name: 'Save', exact: true }).click()
await gm.waitForFunction(() => window.__store.characters.find((c) => c.name === 'Aria the Ranger').sheet.spells.find((s) => s.ref === 'srd-2024_fireball')?.damage === '10d6', null, { timeout: 4000 }).catch(() => {})
check("the game's version of a spell updates the sheets that have it", (await ariaFireball()) === '10d6', await ariaFireball())
const summary = rulesEd.getByLabel('What it does')
check('the summary says what the spell does', await summary.getByText('10d6 fire damage', { exact: true }).waitFor({ timeout: 4000 }).then(() => true, () => false))
check('fields carry labels and help', (await rulesEd.locator('.tip[title^="Feet; 0 = self"]').count()) === 1 && (await rulesEd.getByLabel('Half damage on a success').count()) === 1)
check('the list marks it as edited', (await rulesEd.locator('.row.on .badge', { hasText: 'edited' }).count()) === 1)
const levelField = rulesEd.getByLabel('Level', { exact: true })
await levelField.fill('12')
await levelField.press('Tab')
check('a wrong value is reported before saving', await rulesEd.getByText(/⚠ \d+ problem/).waitFor({ timeout: 4000 }).then(() => true, () => false))
await gm.screenshot({ path: `${OUT}/gm-rules-editor.png` })
await rulesEd.getByRole('button', { name: 'Back to the SRD' }).click()
await gm.getByRole('dialog').last().getByRole('button', { name: 'Back to the SRD' }).click()
await gm.waitForFunction(() => window.__store.characters.find((c) => c.name === 'Aria the Ranger').sheet.spells.find((s) => s.ref === 'srd-2024_fireball')?.damage === '8d6', null, { timeout: 4000 }).catch(() => {})
check('back to the SRD, on the sheet too', (await ariaFireball()) === '8d6', await ariaFireball())
await gm.keyboard.press('Escape')
await rulesEd.waitFor({ state: 'hidden', timeout: 3000 }).catch(() => {})

// 43c. The GM gives a homebrew feature to a character; conditions edited for the game
const ward = await gm.evaluate(() => window.__store.request({ type: 'homebrew.save', kind: 'feature', name: 'Ember Ward',
  data: { name: 'Ember Ward', text: 'Fire bites less.', uses: 2, uses_reset: 'short', use: { kind: 'heal', cost: 'bonus', dice: '1d4' } } }, 'homebrew.saved'))
const ariaId6c = await gm.evaluate(() => window.__store.characters.find((c) => c.name === 'Aria the Ranger').id)
await gm.evaluate((id) => (window.__store.openCharacterId = id), ariaId6c)
const giveDialog = gm.getByRole('dialog', { name: 'Character' })
await giveDialog.waitFor({ timeout: 3000 }).catch(() => {})
const giveTab = giveDialog.getByRole('button', { name: '5e sheet' })
if (await giveTab.count()) await giveTab.first().click()
const backToPlay = giveDialog.getByTitle('Back to play mode (E)')
if (await backToPlay.count()) await backToPlay.click()
const giveSheet = gm.locator('.play')
await giveSheet.waitFor({ timeout: 3000 }).catch(() => {})
await giveSheet.locator('.tabs').getByText('Features').click()
await giveSheet.getByRole('button', { name: '＋ Give a feature' }).click()
await giveSheet.getByLabel('Search features').fill('ember')
await giveSheet.locator('.give .row', { hasText: 'Ember Ward' }).click()
const granted6c = () => gm.evaluate((id) => {
  const sh = window.__store.character(id).sheet
  const f = sh.features.find((x) => x.name === 'Ember Ward')
  return { granted: sh.granted ?? [], source: f?.source, uses: sh.resources.find((r) => r.id === f?.resource_id)?.max }
}, ariaId6c)
await gm.waitForFunction((id) => window.__store.character(id).sheet.features.some((f) => f.name === 'Ember Ward'), ariaId6c, { timeout: 4000 }).catch(() => {})
const g6 = await granted6c()
check('a homebrew feature given by the GM lands on the sheet with its own uses', g6.granted.includes(ward.key) && g6.source === 'granted' && g6.uses === 2, JSON.stringify(g6))
check('…under "Given by the GM"', (await giveSheet.getByText('Given by the GM').count()) === 1)
await gm.screenshot({ path: `${OUT}/gm-granted-feature.png` })
await giveSheet.getByRole('button', { name: 'Take away Ember Ward' }).click()
await gm.waitForFunction((id) => !window.__store.character(id).sheet.features.some((f) => f.name === 'Ember Ward'), ariaId6c, { timeout: 4000 }).catch(() => {})
check('the GM takes it away', !(await granted6c()).source)
await gm.evaluate(() => { window.__store.openCharacterId = null })
await gm.evaluate(() => window.__store.editRules('condition', 'grappled'))
check('conditions are in the rules editor, distances in the game units', await rulesEd.getByLabel('What it does').getByText('Speed becomes 0 m').waitFor({ timeout: 4000 }).then(() => true, () => false))
await gm.keyboard.press('Escape')
await rulesEd.waitFor({ state: 'hidden', timeout: 3000 }).catch(() => {})
const plGrappled = () => pl.evaluate(() => window.__store.conditions.find((c) => c.key === 'grappled').modifiers.map((m) => m.kind).join(','))
await gm.evaluate(() => window.__store.request({ type: 'homebrew.save', kind: 'condition', key: 'grappled', name: 'Grappled',
  data: { implies: [], modifiers: [{ kind: 'speed_bonus', value: -10 }], per_level: [] } }, 'homebrew.saved'))
await pl.waitForFunction(() => window.__store.conditions.find((c) => c.key === 'grappled').modifiers[0]?.kind === 'speed_bonus', null, { timeout: 4000 }).catch(() => {})
check("the game's version of a condition reaches the players", (await plGrappled()) === 'speed_bonus', await plGrappled())
await gm.evaluate(() => window.__store.request({ type: 'homebrew.remove', key: 'grappled' }, 'homebrew.removed'))
await pl.waitForFunction(() => window.__store.conditions.find((c) => c.key === 'grappled').modifiers[0]?.kind === 'speed_set', null, { timeout: 4000 }).catch(() => {})
check('…and back to the SRD', (await plGrappled()).startsWith('speed_set'), await plGrappled())

// 44. Fog of war: on, the player loses the monster under it; a revealed rectangle brings it back
const plSees = (id) => pl.evaluate((oid) => window.__store.objects.has(oid), id)
await gm.keyboard.press('Escape')
await gm.getByRole('button', { name: 'Fog of war' }).click()
await gm.getByLabel('fog on this page').check()
await pl.waitForFunction(() => window.__engine.fogSprite.visible, null, { timeout: 4000 }).catch(() => {})
check('the fog covers the map for the player', await pl.evaluate(() => window.__engine.fogSprite.visible && window.__engine.fogSprite.alpha === 1))
check('tokens under the fog are not sent to the player', !(await plSees(fresh.id)))
await gm.getByRole('button', { name: 'Reveal a rectangle' }).click()
const freshPos = (await state(gm)).objects.find((o) => o.id === fresh.id)
const fa = await toClient(gm, freshPos.x - 80, freshPos.y - 80)
const fb = await toClient(gm, freshPos.x + 80, freshPos.y + 80)
await drag(gm, fa, fb)
await pl.waitForFunction((oid) => window.__store.objects.has(oid), fresh.id, { timeout: 4000 }).catch(() => {})
check('a revealed rectangle shows what is under it', await plSees(fresh.id))
await gm.screenshot({ path: `${OUT}/gm-fog.png` })
await pl.screenshot({ path: `${OUT}/pl-fog.png` })
await gm.getByRole('button', { name: 'Fog of war' }).click()
await gm.getByLabel('fog on this page').uncheck()
await gm.keyboard.press('Escape')
await gm.evaluate(() => (window.__store.tool = 'select'))

// 45. Rollable tables: the GM fills one, a player rolls it in chat; hidden, it disappears
const png = () => ({ name: 'pic.png', mimeType: 'image/png', buffer: Buffer.from(pngBase64, 'base64') })
await gm.getByRole('button', { name: 'Tools', exact: true }).click()
await gm.getByRole('tab', { name: 'Collections' }).click()
await pl.getByRole('button', { name: 'Tools', exact: true }).click()
await pl.getByRole('tab', { name: 'Collections' }).click()
await gm.getByRole('button', { name: '+ Table' }).click()
await gm.getByRole('button', { name: 'Edit table-1' }).click()
await gm.getByLabel('Table name').fill('loot')
await gm.getByRole('button', { name: '+ Item', exact: true }).click()
await gm.getByLabel('Item 1 name').fill('Golden idol')
await gm.getByRole('button', { name: '+ Item', exact: true }).click()
await gm.getByLabel('Item 2 name').fill('Rusty key')
await gm.getByLabel('Item 2 weight').fill('0')
const itemPic = gm.waitForEvent('filechooser')
await gm.getByRole('button', { name: 'Picture of item 1' }).click()
await (await itemPic).setFiles(png())
await gm.waitForFunction(() => document.querySelector('.items .thumb')?.style.backgroundImage.includes('/uploads/'), null, { timeout: 4000 }).catch(() => {})
await gm.locator('.collections').getByRole('button', { name: 'Save' }).click()
await pl.getByRole('button', { name: '🎲 loot' }).waitFor({ timeout: 3000 }).catch(() => {})
check('a rollable table appears for the players', await pl.getByRole('button', { name: '🎲 loot' }).isVisible())
await pl.getByRole('button', { name: '🎲 loot' }).click()
await pl.getByRole('button', { name: 'Chat' }).click()
await pl.locator('.roll .total.text').last().waitFor({ timeout: 3000 }).catch(() => {})
const drawn = await pl.locator('.roll .total.text').last().textContent().catch(() => '')
check('rolling a table draws by weight (weight 0 never comes up)', drawn?.trim() === 'Golden idol', drawn)
check('the drawn item shows its picture', await pl.locator('.roll .item img').last().isVisible())
await gm.getByRole('button', { name: 'Edit loot' }).click()
await gm.getByLabel('Players can see and roll it').uncheck()
await gm.locator('.collections').getByRole('button', { name: 'Save' }).click()
await pl.waitForFunction(() => !window.__store.tables.length, null, { timeout: 3000 }).catch(() => {})
check('a hidden table disappears for the players', await pl.evaluate(() => !window.__store.tables.length))

// 46. A table dragged onto the map is a multi-sided token; a side chosen from the menu
const sidesBefore = (await state(gm)).objects.length
await gm.getByRole('button', { name: '🎲 loot' }).dragTo(gm.locator('.map'), { targetPosition: { x: 520, y: 300 } })
await gm.waitForFunction((n) => window.__store.objects.size > n, sidesBefore, { timeout: 3000 }).catch(() => {})
const sided = (await state(gm)).objects.find((o) => o.props.name === 'loot')
check('a table dropped on the map becomes a token with its pictures as sides', sided?.props.sides?.length === 1, JSON.stringify(sided?.props))
const side2 = restamped.props.image
await gm.evaluate(([id, url]) => window.__store.updateProps(id, { sides: [...window.__store.objects.get(id).props.sides, url] }), [sided.id, side2])
await gm.waitForTimeout(300)
const sc46 = await toClient(gm, sided.x, sided.y)
await gm.evaluate((id) => window.__store.setSelection([id]), sided.id)
await gm.mouse.click(sc46.x, sc46.y, { button: 'right' })
await gm.getByRole('button', { name: 'Side 2' }).click()
await gm.waitForFunction((id) => window.__store.objects.get(id).props.side === 1, sided.id, { timeout: 3000 }).catch(() => {})
check('choosing a side from the menu shows that picture', await gm.evaluate(([id, url]) => {
  const o = window.__store.objects.get(id)
  return o.props.side === 1 && o.props.image === url
}, [sided.id, side2]))
await gm.evaluate((id) => window.__store.deleteObjects([id]), sided.id)

// 47. Card decks: the GM builds one and deals, the player plays a card face down from the hand
await gm.getByRole('button', { name: '+ Deck' }).click()
await gm.getByRole('button', { name: 'Edit Deck 1' }).click()
await gm.getByLabel('Deck name').fill('Fate')
for (let i = 0; i < 3; i++) await gm.getByRole('button', { name: '+ Text card' }).click()
await gm.locator('.collections').getByRole('button', { name: 'Save' }).click()
await gm.getByText('3 in the deck').waitFor({ timeout: 3000 }).catch(() => {})
await gm.getByLabel('Deal from Fate to').selectOption({ label: 'Aria' })
await gm.getByRole('button', { name: 'Deal', exact: true }).click()
await pl.locator('.hand .card').first().waitFor({ timeout: 3000 }).catch(() => {})
check("a dealt card arrives in the player's hand", (await pl.locator('.hand .card').count()) === 1)
check('the GM sees how many cards the player holds', await gm.getByText('Aria: 1 in hand').isVisible())
await pl.locator('.hand .card').first().click()
await pl.getByRole('button', { name: 'Play face down' }).click()
await gm.waitForFunction(() => [...window.__store.objects.values()].some((o) => o.props.card), null, { timeout: 3000 }).catch(() => {})
const playedCard = (await state(gm)).objects.find((o) => o.props.card)
const plCard = (await state(pl)).objects.find((o) => o.id === playedCard?.id)
check('a card played face down: the GM knows which one', !!playedCard?.props.card && playedCard.props.side === 1, JSON.stringify(playedCard?.props))
check('the player who played it can turn it over', !!plCard?.props.card)
await pl.evaluate((id) => window.__store.tokenSide([id], 0), playedCard.id)
await gm.waitForFunction((id) => window.__store.objects.get(id)?.props.side === 0, playedCard.id, { timeout: 3000 }).catch(() => {})
check('flipped face up for everyone', await gm.evaluate((id) => window.__store.objects.get(id)?.props.side === 0, playedCard.id))
await gm.screenshot({ path: `${OUT}/gm-cards.png` })
await gm.getByRole('button', { name: 'Recall' }).click()
await gm.waitForFunction(() => ![...window.__store.objects.values()].some((o) => o.props.card), null, { timeout: 3000 }).catch(() => {})
await pl.waitForTimeout(400)
check('recall brings back the cards from the table and the hands', (await pl.locator('.hand .card').count()) === 0 && (await gm.getByText('3 in the deck').isVisible()))

// 48. Art library: upload, folder and tags, search, drag onto the map
await gm.getByRole('button', { name: 'Tools', exact: true }).click()
await gm.getByRole('tab', { name: 'Art library' }).click()
const libChooser = gm.waitForEvent('filechooser')
await gm.getByRole('button', { name: '+ Upload' }).click()
await (await libChooser).setFiles([{ ...png(), name: 'forest.png' }, { ...png(), name: 'cave.png' }])
await gm.waitForFunction(() => window.__store.assets.length === 2, null, { timeout: 5000 }).catch(() => {})
const libAssets = await gm.evaluate(() => JSON.parse(JSON.stringify(window.__store.assets)))
check('several pictures uploaded at once, stored as WebP with thumbnails', libAssets.length === 2 && libAssets.every((a) => a.url.endsWith('.webp') && a.thumb), JSON.stringify(libAssets))
await gm.getByRole('button', { name: 'forest' }).click()
await gm.getByLabel('Folder').fill('Outdoors')
await gm.getByLabel('Folder').press('Enter')
await gm.getByLabel('Tags').fill('Green, trees')
await gm.getByLabel('Tags').press('Enter')
await gm.waitForFunction(() => window.__store.assets.find((a) => a.name === 'forest')?.tags.length === 2, null, { timeout: 3000 }).catch(() => {})
await gm.getByLabel('Search the art library').fill('tree')
check('search finds pictures by tag', (await gm.locator('.library .tile').count()) === 1)
const libBefore = (await state(gm)).objects.length
await gm.locator('.library .tile').first().dragTo(gm.locator('.map'), { targetPosition: { x: 380, y: 260 } })
await gm.waitForFunction((n) => window.__store.objects.size > n, libBefore, { timeout: 3000 }).catch(() => {})
const libToken = (await state(gm)).objects.find((o) => o.props.name === 'forest')
check('a library picture dragged onto the map becomes a token', !!libToken && libToken.props.image === libAssets.find((a) => a.name === 'forest').url)
check('the art library is private to each player', await pl.evaluate(() => window.__store.assets.length === 0))
await gm.screenshot({ path: `${OUT}/gm-library.png` })
await gm.getByRole('button', { name: 'Chat' }).click()

// 49. Lock: a locked token can't be dragged; unlocked from the menu it moves again
await gm.keyboard.press('Escape')
const lockTok = libToken
const lc = await toClient(gm, lockTok.x, lockTok.y)
await gm.evaluate((id) => window.__store.setSelection([id]), lockTok.id)
await gm.mouse.click(lc.x, lc.y, { button: 'right' })
await gm.getByRole('button', { name: '🔒 Lock' }).click()
await gm.waitForFunction((id) => window.__store.objects.get(id)?.props.locked, lockTok.id, { timeout: 3000 }).catch(() => {})
await drag(gm, lc, { x: lc.x + 150, y: lc.y })
await gm.waitForTimeout(300)
const afterLock = (await state(gm)).objects.find((o) => o.id === lockTok.id)
check('a locked token does not move when dragged', afterLock.x === lockTok.x && afterLock.y === lockTok.y, JSON.stringify([afterLock.x, lockTok.x]))
check('…and dragging it shows no error', await gm.evaluate(() => !window.__store.toasts.some((t) => t.text.includes('invalid message'))))
await gm.mouse.click(lc.x, lc.y, { button: 'right' })
await gm.getByRole('button', { name: '🔓 Unlock' }).click()
await gm.waitForFunction((id) => !window.__store.objects.get(id)?.props.locked, lockTok.id, { timeout: 3000 }).catch(() => {})
await drag(gm, lc, { x: lc.x + 150, y: lc.y })
await gm.waitForTimeout(300)
check('unlocked, it moves again', (await state(gm)).objects.find((o) => o.id === lockTok.id).x !== lockTok.x)

await gm.evaluate((id) => window.__store.deleteObjects([id]), lockTok.id)

// 51. Ruler with waypoints: Space adds a stop, the label is the total along the path
await gm.evaluate(() => (window.__store.tool = 'ruler'))
const pg = await gm.evaluate(() => ({ s: window.__store.page.grid_size }))
const wp0 = await toClient(gm, pg.s * 14.5, pg.s * 12.5)
const wp1 = await toClient(gm, pg.s * 17.5, pg.s * 12.5)
const wp2 = await toClient(gm, pg.s * 14.5, pg.s * 12.5)
await gm.mouse.move(wp0.x, wp0.y)
await gm.mouse.down()
await gm.mouse.move(wp1.x, wp1.y, { steps: 6 })
await gm.keyboard.press('Space')
await gm.mouse.move(wp2.x, wp2.y, { steps: 6 })
const wpLabel = await gm.evaluate(() => window.__engine.overlayLabel.text)
await pl.waitForFunction(() => window.__engine.remoteRulers.size === 1 && [...window.__engine.remoteRulers.values()][0].label.text.length > 0, null, { timeout: 3000 }).catch(() => {})
await pl.waitForFunction((t) => [...window.__engine.remoteRulers.values()][0]?.label.text === t, wpLabel, { timeout: 3000 }).catch(() => {})
const wpRemote = await pl.evaluate(() => [...window.__engine.remoteRulers.values()][0]?.label.text)
await gm.mouse.up()
check('a waypoint ruler measures out and back (3 + 3 cells)', wpLabel === '9 m' || wpLabel === '30 ft', wpLabel)
check('the other players see the same path', wpRemote === wpLabel, wpRemote)

// 52. Eraser: drag over a drawing deletes it
await gm.evaluate(() => (window.__store.tool = 'draw-line'))
const e0 = await toClient(gm, pg.s * 8, pg.s * 8)
const e1 = await toClient(gm, pg.s * 11, pg.s * 8)
await drag(gm, e0, e1)
await gm.waitForTimeout(300)
const lines = (await state(gm)).objects.filter((o) => o.kind === 'path' && o.props.shape === 'line').length
await gm.keyboard.press('e')
const em = await toClient(gm, pg.s * 9.5, pg.s * 7)
const em2 = await toClient(gm, pg.s * 9.5, pg.s * 9)
await drag(gm, em, em2)
await gm.waitForTimeout(500)
const linesAfter = (await state(gm)).objects.filter((o) => o.kind === 'path' && o.props.shape === 'line').length
check('the eraser deletes the drawing it crosses', linesAfter === lines - 1, JSON.stringify([lines, linesAfter]))
await gm.evaluate(() => (window.__store.tool = 'select'))

// 53. Map pins: the GM places one with notes, the player clicks it and reads them
await gm.getByRole('button', { name: 'Map pin' }).click()
const pinAt = await toClient(gm, pg.s * 14, pg.s * 4)
await gm.mouse.click(pinAt.x, pinAt.y)
const pinDialog = gm.getByRole('dialog', { name: 'Map pin' })
await pinDialog.waitFor({ timeout: 3000 })
await pinDialog.getByLabel('Title', { exact: true }).fill('Old mill')
await pinDialog.getByLabel('Notes (players see them)').fill('The miller owes 5 gp.')
await pinDialog.getByLabel('GM notes (hidden from players)').fill('He is a wererat.')
await pinDialog.getByRole('button', { name: 'Save' }).click()
await pl.waitForFunction(() => [...window.__store.objects.values()].some((o) => o.kind === 'pin' && o.props.title === 'Old mill'), null, { timeout: 3000 }).catch(() => {})
const plPin = (await state(pl)).objects.find((o) => o.kind === 'pin')
check('a map pin reaches the players without its GM notes', !!plPin && plPin.props.notes === 'The miller owes 5 gp.' && !plPin.props.gm_notes, JSON.stringify(plPin?.props))
const pp = await toClient(pl, plPin.x, plPin.y - 25 / (await pl.evaluate(() => window.__engine.zoom)))
await pl.mouse.click(pp.x, pp.y)
const pinNoteDialog = pl.getByRole('dialog', { name: 'Old mill' })
await pinNoteDialog.waitFor({ timeout: 3000 }).catch(() => {})
check('clicking a pin shows its notes', (await pinNoteDialog.textContent().catch(() => ''))?.includes('owes 5 gp'))
await pl.screenshot({ path: `${OUT}/pl-pin.png` })
await pl.keyboard.press('Escape')

// 55. A picture larger than the GPU allows is drawn in tiles (limit lowered for the test)
await gm.evaluate(() => window.__engine.limitTextureSize(128))
const bigUrl = libAssets.find((a) => a.name === 'cave').url
await gm.evaluate((url) => {
  const s = window.__store
  s.createObjects([{ id: 'big-map', page_id: s.page.id, kind: 'image', layer: 'map', x: 1400, y: 1400, width: 300, height: 200, rotation: 0, props: { image: url } }])
}, bigUrl)
await gm.waitForFunction(() => window.__engine.views.get('big-map')?.root.getChildByLabel('tiles', true)?.children.length > 0, null, { timeout: 4000 }).catch(() => {})
const tileCount = await gm.evaluate(() => window.__engine.views.get('big-map')?.root.getChildByLabel('tiles', true)?.children.length ?? 0)
check('a picture over the GPU limit is cut into tiles', tileCount === 6, String(tileCount))
await gm.evaluate(() => {
  window.__engine.limitTextureSize(16384)
  window.__store.deleteObjects(['big-map'])
})


// 56. Action bar: the player selects their token, presses 1 and clicks the goblin;
// the attack resolves on the server, both tabs get the card, and Undo takes it back.
await gm.evaluate((ariaId) => {
  const s = window.__store
  const sheet = (kind, extra) => ({ kind, abilities: { str: 16, dex: 14, con: 12, int: 10, wis: 10, cha: 10 }, hp: { current: 30, max: 30, temp: 0 }, ...extra })
  s.send({ type: 'char.create', id: 'ab-hero', character: { name: 'Bree', player_id: ariaId, sheet: sheet('pc', { attacks: [{ id: 'axe', name: 'Battleaxe', damage: '1d8', damage_type: 'slashing' }],
    resources: [{ id: 'r-surge', name: 'Action Surge', max: 1, used: 0, reset: 'short' }],
    features: [{ id: 'surge', name: 'Action Surge', cost: 'other', resource_id: 'r-surge', use: { kind: 'grant', grants: { action: 1 }, cost: 'other', target: 'self' } },
      { id: 'dodge', name: 'Uncanny Dodge', cost: 'reaction', use: { kind: 'halve', cost: 'reaction', on: 'hit_by' } }],
    spells: [{ id: 'smite', name: 'Divine Smite', level: 1, damage: '2d8', damage_type: 'radiant', upcast: '1d8', on: 'hit', casting_time: 'bonus' }],
    spellcasting: { ability: 'cha', slots: { '1': { max: 2, used: 0 }, '2': { max: 1, used: 0 } } } }) } })
  s.send({ type: 'char.create', id: 'ab-gob', character: { name: 'Bar Goblin', sheet: sheet('npc', { ac: 5, hp: { current: 40, max: 40, temp: 0 },
    attacks: [{ id: 'claw', name: 'Claw', ability: 'none', to_hit: 30, damage: '4', damage_type: 'slashing', add_modifier: false }] }) } })
}, ariaId)
await gm.waitForFunction(() => window.__store.characters.some((c) => c.id === 'ab-gob'), null, { timeout: 3000 })
await gm.evaluate((ariaId) => {
  const s = window.__store
  const t = (id, x, props) => ({ id, page_id: s.page.id, kind: 'token', layer: 'objects', x, y: 1645, width: 70, height: 70, rotation: 0, props })
  s.createObjects([
    t('ab-h', 1505, { name: 'Bree', represents: 'ab-hero', controlled_by: [ariaId] }),
    t('ab-g', 1575, { name: 'Bar Goblin', represents: 'ab-gob' }),
  ])
}, ariaId)
await pl.waitForFunction(() => window.__store.objects.has('ab-h') && window.__store.objects.has('ab-g'), null, { timeout: 4000 })
await pl.evaluate(() => window.__engine.centerOn(1540, 1645))
const heroAt = await toClient(pl, 1505, 1645)
await pl.mouse.click(heroAt.x, heroAt.y)
await pl.locator('.bar .slot').first().waitFor({ timeout: 3000 }).catch(() => {})
check('the action bar shows the attacks of my token', (await pl.locator('.bar .slot').first().textContent().catch(() => ''))?.includes('Battleaxe'))
await pl.keyboard.press('1')
check('pressing 1 starts target mode', await pl.evaluate(() => window.__store.targeting?.label === 'Battleaxe'))
check('target mode shows the mode banner with its keys', (await pl.getByTestId('mode-banner').textContent().catch(() => ''))?.includes('Esc cancel'))
await pl.screenshot({ path: `${OUT}/pl-targeting.png` })
const gobAt = await toClient(pl, 1575, 1645)
await pl.mouse.move(gobAt.x, gobAt.y)
await pl.mouse.click(gobAt.x, gobAt.y)
const cardSeen = (page) =>
  page.waitForFunction(() => window.__store.chat.some((m) => m.roll?.card?.action === 'Battleaxe'), null, { timeout: 4000 }).then(() => true, () => false)
check('clicking the goblin resolves the attack: the card reaches both tabs', (await cardSeen(pl)) && (await cardSeen(gm)))
const gobHp = () => gm.evaluate(() => window.__store.objects.get('ab-g')?.props.bar1?.value)
// The d20 is random: a miss (natural 1) becomes a hit through the GM's override.
const missed = await gm.evaluate(() => {
  const m = window.__store.chat.findLast((x) => x.roll?.card?.action === 'Battleaxe')
  if (!['miss', 'critical miss'].includes(m?.roll.card.rows[0]?.outcome)) return false
  window.__store.send({ type: 'combat.override', card_id: m.id, target_id: 'ab-g', flip: true })
  return true
})
if (missed) console.log('     (the attack missed: turned into a hit by the GM)')
await gm.waitForFunction(() => window.__store.objects.get('ab-g')?.props.bar1?.value < 40, null, { timeout: 3000 }).catch(() => {})
const hpAfter = await gobHp()
check('the hit is applied to the goblin', hpAfter < 40, String(hpAfter) + ' ' + JSON.stringify(await gm.evaluate(() => window.__store.chat.findLast((m) => m.roll?.card?.action === 'Battleaxe')?.roll.card)))
await pl.screenshot({ path: `${OUT}/pl-combat-card.png` })
await gm.locator('.card', { hasText: 'Battleaxe' }).last().getByRole('button', { name: 'Change result' }).click({ timeout: 3000 }).catch(() => {})
const editBtn = gm.getByRole('button', { name: 'Edit damage' })
const editFree = await editBtn.evaluate((b) => {
  const r = b.getBoundingClientRect()
  const top = document.elementFromPoint(r.left + 4, r.top + r.height / 2)
  return r.left >= 0 && r.right <= window.innerWidth && (top === b || b.contains(top))
}).catch(() => false)
check("the GM's result menu on a card is whole and on top", editFree)
await gm.screenshot({ path: `${OUT}/gm-card-menu.png` })
await gm.mouse.click(5, 300)
await pl.locator('.card', { hasText: 'Battleaxe' }).last().getByRole('button', { name: 'Undo' }).click()
await gm.waitForFunction(() => window.__store.objects.get('ab-g')?.props.bar1?.value === 40, null, { timeout: 4000 }).catch(() => {})
check('Undo on the card gives the hit points back, for everyone', (await gobHp()) === 40)
check('…and the card shows it was undone', await pl.waitForFunction(() => !!window.__store.chat.findLast((m) => m.roll?.card?.action === 'Battleaxe')?.roll.card.undone_by, null, { timeout: 3000 }).then(() => true, () => false))
// A feature from the action bar's ⚑ menu: Action Surge spends its use and posts a card.
await pl.getByRole('button', { name: /Actions ▾/ }).click()
await pl.locator('.pop .spell', { hasText: 'Action Surge' }).click()
const surged = await gm.waitForFunction(() => window.__store.chat.some((m) => m.roll?.card?.action === 'Action Surge'), null, { timeout: 4000 }).then(() => true, () => false)
const surgeUsed = await gm.evaluate(() => window.__store.character('ab-hero')?.sheet?.resources.find((r) => r.id === 'r-surge')?.used)
check('a feature from the ⚑ menu is used: card and one use spent', surged && surgeUsed === 1, String(surgeUsed))
// A feature on a combat card: the goblin hits Bree, her player halves it with Uncanny Dodge.
const breeHp = () => gm.evaluate(() => window.__store.character('ab-hero')?.sheet?.hp.current)
const hpBefore = await breeHp()
// The d20 is random: a natural 1 misses even at +30, then the goblin attacks again.
for (let i = 0; i < 3; i++) {
  const claws = await gm.evaluate(() => window.__store.chat.filter((m) => m.roll?.card?.action === 'Claw').length)
  await gm.evaluate(() => window.__store.act('ab-g', { kind: 'attack', id: 'claw' }, ['ab-h']))
  await gm.waitForFunction((n) => window.__store.chat.filter((m) => m.roll?.card?.action === 'Claw').length > n, claws, { timeout: 4000 }).catch(() => {})
  const missedClaw = await gm.evaluate(() => ['miss', 'critical miss'].includes(window.__store.chat.findLast((x) => x.roll?.card?.action === 'Claw')?.roll.card.rows[0]?.outcome))
  if (!missedClaw) break
}
// The reaction also waits in her player's prompt tray (not in the GM's: a player controls Bree).
const reactPrompt = pl.locator('.tray .prompt', { hasText: 'Reaction · Bree' })
const trayShows = await reactPrompt.getByRole('button', { name: /Uncanny Dodge/ }).waitFor({ timeout: 4000 }).then(() => true, () => false)
check("the reaction waits in its player's prompt tray, not in the GM's", trayShows && (await gm.locator('.tray .prompt', { hasText: 'Reaction · Bree' }).count()) === 0)
await reactPrompt.getByRole('button', { name: /Uncanny Dodge/ }).click({ timeout: 4000 }).catch(() => {})
await gm.waitForFunction((hp) => window.__store.character('ab-hero')?.sheet?.hp.current === hp - 2, hpBefore, { timeout: 4000 }).catch(() => {})
check('Uncanny Dodge from the tray halves the hit', (await breeHp()) === hpBefore - 2, `${hpBefore} → ${await breeHp()}`)
check('…and the reaction leaves the tray', await reactPrompt.waitFor({ state: 'detached', timeout: 3000 }).then(() => true, () => false))
await gm.evaluate((hp) => window.__store.applyHp(['ab-h'], 'healing', hp - window.__store.character('ab-hero').sheet.hp.current), hpBefore)
await gm.waitForFunction((hp) => window.__store.character('ab-hero')?.sheet?.hp.current === hp, hpBefore, { timeout: 3000 }).catch(() => {})
// A spell cast on a hit: Bree hits the goblin and her player smites with a level 2 slot.
let smiteCard = null
for (let i = 0; i < 4 && !smiteCard; i++) {
  const before = await pl.evaluate(() => window.__store.chat.length)
  await gm.evaluate(() => window.__store.act('ab-h', { kind: 'attack', id: 'axe' }, ['ab-g']))
  smiteCard = await pl.waitForFunction((n) => {
    const m = window.__store.chat.slice(n).findLast((x) => x.roll?.card?.action === 'Battleaxe')
    if (!m) return undefined
    return m.roll.card.rows[0]?.options?.length ? m.id : -1
  }, before, { timeout: 4000 }).then((h) => h.jsonValue(), () => null)
  if (smiteCard === -1) smiteCard = null
}
const gobBefore = await gobHp()
await pl.locator('.card', { hasText: 'Battleaxe' }).last().getByRole('button', { name: 'Divine Smite 2' }).click({ timeout: 4000 }).catch(() => {})
const smitten = await gm.waitForFunction((id) => {
  const m = window.__store.chat.find((x) => x.id === id)
  return (m?.roll?.card?.rows[0]?.notes ?? []).some((n) => n.includes('Divine Smite (level 2)'))
}, smiteCard, { timeout: 4000 }).then(() => true, () => false)
const slot2 = await gm.evaluate(() => window.__store.character('ab-hero')?.sheet?.spellcasting.slots['2']?.used)
check('Divine Smite from the card: slot spent, more damage on the hit', smitten && slot2 === 1 && (await gobHp()) < gobBefore, `${smitten} ${slot2} ${gobBefore} → ${await gobHp()}`)
// Conditions are data from the server: Grappled sets the speed to 0 on the player's side too.
const freeSpeed = await pl.evaluate(() => window.__store.speedOf(window.__store.objects.get('ab-h')))
await gm.evaluate(() => window.__store.updateObjects([{ id: 'ab-h', props: { statuses: ['grappled'] } }]))
const heldSpeed = await pl.waitForFunction(() => window.__store.speedOf(window.__store.objects.get('ab-h')) === 0, null, { timeout: 3000 }).then(() => 0, () => -1)
check('a grappled token has speed 0 (conditions from the server)', freeSpeed > 0 && heldSpeed === 0, `${freeSpeed} -> ${heldSpeed}`)
// An effect that asks: Hex wants an ability, picked in a dialog before aiming.
await gm.evaluate(() => {
  const s = window.__store
  const sheet = JSON.parse(JSON.stringify(s.character('ab-hero').sheet))
  sheet.spells.push({ id: 'hex', name: 'Hex', level: 1, concentration: true, casting_time: 'bonus', range_ft: 90, targets: 1,
    effects: [{ to: 'targets', effect: { name: 'Hex', duration: '1 hour', rounds: 600, concentration: true, choose: { kind: 'ability', options: [] },
      modifiers: [{ kind: 'disadvantage', chosen: true, filter: { rolls: ['check'] } }] } }] })
  sheet.resources.push({ id: 'r-pool', name: 'Pool', max: 10, used: 0, reset: 'long' })
  sheet.features.push({ id: 'pool', name: 'Vigor Pool', cost: 'bonus', resource_id: 'r-pool', use: { kind: 'temp', pool: true, cost: 'bonus', target: 'self' } })
  s.updateCharacter('ab-hero', { sheet })
  s.updateObjects([{ id: 'ab-h', props: { statuses: null } }])
})
await pl.waitForFunction(() => window.__store.character('ab-hero')?.sheet?.spells.some((x) => x.id === 'hex'), null, { timeout: 3000 })
await pl.evaluate(() => {
  const s = window.__store
  s.startSpell('ab-h', s.character('ab-hero').sheet.spells.find((x) => x.id === 'hex'))
})
await pl.getByTestId('choice-wis').click({ timeout: 3000 }).catch(() => {})
await pl.waitForFunction(() => window.__store.targeting?.label === 'Hex', null, { timeout: 3000 }).catch(() => {})
await pl.mouse.click(gobAt.x, gobAt.y)
await pl.keyboard.press('Enter')
const hexed = await gm.waitForFunction(() => (window.__store.objects.get('ab-g')?.props.effects ?? []).some((e) => e.name === 'Hex (WIS)'), null, { timeout: 4000 }).then(() => true, () => false)
check('Hex: the ability picked in the dialog goes on the effect', hexed)
// A pool feature: the points asked first reach the server (Lay on Hands style).
await pl.evaluate(() => {
  const s = window.__store
  const f = s.character('ab-hero').sheet.features.find((x) => x.id === 'pool')
  s.startUse('ab-h', 'feature', f.id, f.use, f.name)
})
await pl.locator('[role=dialog] input').fill('3', { timeout: 3000 }).catch(() => {})
await pl.getByTestId('confirm-ok').click({ timeout: 3000 }).catch(() => {})
const pooled = await gm.waitForFunction(() => window.__store.character('ab-hero')?.sheet?.hp.temp === 3, null, { timeout: 4000 }).then(() => true, () => false)
check('a pool feature spends the points the player typed', pooled, JSON.stringify(await gm.evaluate(() => window.__store.character('ab-hero')?.sheet?.hp)))
await gm.evaluate(() => {
  const s = window.__store
  const sheet = JSON.parse(JSON.stringify(s.character('ab-hero').sheet))
  sheet.hp.temp = 0
  s.updateCharacter('ab-hero', { sheet })
})
await gm.waitForFunction(() => window.__store.character('ab-hero')?.sheet?.hp.temp === 0, null, { timeout: 3000 }).catch(() => {})
// Metamagic: casting asks for an option in a dialog; Quickened Spell spends 2 points.
await gm.evaluate(() => {
  const s = window.__store
  const sheet = JSON.parse(JSON.stringify(s.character('ab-hero').sheet))
  sheet.spells.push({ id: 'bolt', name: 'Spark Bolt', level: 0, attack: true, damage: '1d10', damage_type: 'fire', range_ft: 120, casting_time: 'action' })
  sheet.resources.push({ id: 'r-sp', name: 'Sorcery Points', max: 4, used: 0, reset: 'long' })
  sheet.features.push({ id: 'qk', name: 'Quickened Spell', cost: 'other', resource_id: 'r-sp',
    use: { kind: 'metamagic', on: 'cast', amount: 2, cost: 'other', target: 'self', metamagic: { needs: ['action'], cast_as: 'bonus' } } })
  s.updateCharacter('ab-hero', { sheet })
})
await pl.waitForFunction(() => window.__store.character('ab-hero')?.sheet?.features.some((x) => x.id === 'qk'), null, { timeout: 3000 })
await pl.evaluate(() => {
  const s = window.__store
  s.startSpell('ab-h', s.character('ab-hero').sheet.spells.find((x) => x.id === 'bolt'))
})
await pl.getByTestId('choice-qk').click({ timeout: 3000 }).catch(() => {})
await pl.waitForFunction(() => window.__store.targeting?.label === 'Spark Bolt', null, { timeout: 3000 }).catch(() => {})
await pl.mouse.click(gobAt.x, gobAt.y)
const quickened = await gm.waitForFunction(() => {
  const m = window.__store.chat.findLast((x) => String(x.roll?.card?.action ?? '').startsWith('Spark Bolt'))
  return (m?.roll.card.notes ?? []).includes('Metamagic: Quickened Spell')
}, null, { timeout: 4000 }).then(() => true, () => false)
const pointsUsed = await gm.evaluate(() => window.__store.character('ab-hero')?.sheet?.resources.find((r) => r.id === 'r-sp')?.used)
check('Metamagic picked in the dialog: on the card, Sorcery Points spent', quickened && pointsUsed === 2, String(pointsUsed))
// Wild Shape: the player picks a beast in a dialog; its attacks replace Bree's until she
// leaves the form.
await gm.evaluate(() => {
  const s = window.__store
  const sheet = JSON.parse(JSON.stringify(s.character('ab-hero').sheet))
  sheet.features.push({ id: 'ws', name: 'Wild Shape', cost: 'bonus',
    use: { kind: 'shape', formula: '2', cost: 'bonus', target: 'self', forms: { of: 'level', types: ['beast'], max_cr: { 1: '1/4' } },
      effects: [{ to: 'self', effect: { name: 'Wild Shape', rounds: null, form: true, ends_if: ['incapacitated'] } }] } })
  sheet.features.push({ id: 'ws-off', name: 'Leave Wild Shape', cost: 'bonus', use: { kind: 'unshape', cost: 'bonus', target: 'self', consume: false } })
  s.updateCharacter('ab-hero', { sheet })
})
await pl.waitForFunction(() => (window.__store.character('ab-hero')?.derived?.forms?.ws ?? []).length > 0, null, { timeout: 3000 }).catch(() => {})
await pl.evaluate(() => {
  const s = window.__store
  const f = s.character('ab-hero').sheet.features.find((x) => x.id === 'ws')
  s.startUse('ab-h', 'feature', f.id, f.use, f.name)
})
await pl.getByTestId('choice-srd-2024_wolf').click({ timeout: 3000 }).catch(() => {})
const wolf = await gm.waitForFunction(() => {
  const sh = window.__store.character('ab-hero')?.sheet
  return sh?.form?.name === 'Wolf' && sh.attacks.some((a) => a.name === 'Bite') && !sh.attacks.some((a) => a.name === 'Battleaxe')
}, null, { timeout: 4000 }).then(() => true, () => false)
check('Wild Shape: the beast picked in the dialog replaces the attacks', wolf)
await pl.evaluate(() => {
  const s = window.__store
  const f = s.character('ab-hero').sheet.features.find((x) => x.id === 'ws-off')
  s.startUse('ab-h', 'feature', f.id, f.use, f.name)
})
const unshaped = await gm.waitForFunction(() => {
  const sh = window.__store.character('ab-hero')?.sheet
  return sh && !sh.form && sh.attacks.some((a) => a.name === 'Battleaxe') && !(window.__store.objects.get('ab-h')?.props.effects ?? []).length
}, null, { timeout: 4000 }).then(() => true, () => false)
check('leaving Wild Shape gives the character back', unshaped)
await gm.evaluate(() => {
  const s = window.__store
  const sheet = JSON.parse(JSON.stringify(s.character('ab-hero').sheet))
  sheet.hp.temp = 0
  s.updateCharacter('ab-hero', { sheet })
})
await gm.waitForFunction(() => window.__store.character('ab-hero')?.sheet?.hp.temp === 0, null, { timeout: 3000 }).catch(() => {})
// Counterspell: the goblin casts a spell at Bree; her player answers from the prompt tray.
await gm.evaluate(() => {
  const s = window.__store
  const sheet = JSON.parse(JSON.stringify(s.character('ab-hero').sheet))
  sheet.spells.push({ id: 'cs', name: 'Counterspell', level: 3, save: 'con', range_ft: 60, casting_time: 'reaction', on: 'cast_near', targets: 1 })
  sheet.spellcasting.slots['3'] = { max: 1, used: 0 }
  s.updateCharacter('ab-hero', { sheet })
  const gob = JSON.parse(JSON.stringify(s.character('ab-gob').sheet))
  gob.spells = [{ id: 'gbolt', name: 'Goblin Bolt', level: 1, save: 'dex', damage: '5', damage_type: 'fire', range_ft: 120, casting_time: 'action' }]
  gob.spellcasting = { ability: 'int', slots: { '1': { max: 2, used: 0 } } }
  s.updateCharacter('ab-gob', { sheet: gob })
})
await gm.waitForFunction(() => window.__store.character('ab-gob')?.sheet?.spells.some((x) => x.id === 'gbolt'), null, { timeout: 3000 })
await pl.waitForFunction(() => window.__store.character('ab-hero')?.sheet?.spells.some((x) => x.id === 'cs'), null, { timeout: 3000 })
await gm.evaluate(() => window.__store.act('ab-g', { kind: 'spell', id: 'gbolt', slot: 1 }, ['ab-h']))
const counterPrompt = pl.locator('.tray .prompt', { hasText: 'Goblin casts' })
check('a spell card offers Counterspell in the prompt tray of the enemy', await counterPrompt.getByRole('button', { name: /Counterspell/ }).waitFor({ timeout: 4000 }).then(() => true, () => false))
await counterPrompt.getByRole('button', { name: /Counterspell/ }).click({ timeout: 4000 }).catch(() => {})
const countered = await gm.waitForFunction(() => {
  const reply = window.__store.chat.findLast((m) => String(m.roll?.card?.action ?? '').startsWith('Counterspell'))
  const first = window.__store.chat.findLast((m) => String(m.roll?.card?.action ?? '').startsWith('Goblin Bolt'))?.roll.card
  if (!reply || !first || first.options?.length) return null
  // The goblin's save is random: countered, or the spell goes on.
  const failed = reply.roll.card.rows[0]?.outcome === 'failed'
  return failed === !!first.countered && (!failed || window.__store.character('ab-gob').sheet.spellcasting.slots['1'].used === 0)
}, null, { timeout: 4000 }).then((h) => h.jsonValue(), () => false)
const slot3 = await gm.evaluate(() => window.__store.character('ab-hero')?.sheet?.spellcasting.slots['3']?.used)
check('Counterspell from the tray: a card of its own, the first spell countered or saved, slot spent', countered && slot3 === 1, `${countered} ${slot3}`)
// Ready: in combat the player readies the Battleaxe from the ⚑ menu, then uses it out of turn.
await gm.evaluate(() => window.__store.send({ type: 'combat.initiative', token_ids: ['ab-h', 'ab-g'] }))
await pl.waitForFunction(() => window.__store.game?.turn_order.some((e) => e.object_id === 'ab-h'), null, { timeout: 3000 })
// The view may follow whoever's turn it is: look at the two again.
await pl.evaluate(() => window.__engine.centerOn(1540, 1645))
const heroNow = await toClient(pl, 1505, 1645)
const gobNow = await toClient(pl, 1575, 1645)
await pl.mouse.click(heroNow.x, heroNow.y)
await pl.getByRole('button', { name: /Actions ▾/ }).click()
await pl.locator('.pop .spell', { hasText: 'Ready' }).click({ timeout: 3000 }).catch(() => {})
await pl.getByTestId('choice-attack:axe').click({ timeout: 3000 }).catch(() => {})
await pl.locator('[role=dialog] input').fill('the goblin casts a spell', { timeout: 3000 }).catch(() => {})
await pl.getByTestId('confirm-ok').click({ timeout: 3000 }).catch(() => {})
const readied = await pl.waitForFunction(() => window.__store.game?.turn_order.find((e) => e.object_id === 'ab-h')?.ready?.name === 'Battleaxe', null, { timeout: 4000 }).then(() => true, () => false)
check('Ready from the ⚑ menu: the attack is held with its trigger', readied)
await pl.getByRole('button', { name: /Use readied: Battleaxe/ }).click({ timeout: 3000 }).catch(() => {})
await pl.waitForFunction(() => window.__store.targeting?.readied, null, { timeout: 3000 }).catch(() => {})
await pl.mouse.click(gobNow.x, gobNow.y)
const released = await gm.waitForFunction(() => {
  const e = window.__store.game?.turn_order.find((x) => x.object_id === 'ab-h')
  return !e?.ready && !!e?.used?.reaction
}, null, { timeout: 4000 }).then(() => true, () => false)
check('…released with the reaction at the goblin', released)
await gm.evaluate(() => window.__store.send({ type: 'combat.end' }))
await gm.waitForFunction(() => !(window.__store.game?.settings.round > 0), null, { timeout: 3000 }).catch(() => {})
// Sentinel-like homebrew feature: the goblin takes Disengage next to Bree; her player strikes
// it from the prompt tray, and it is halted.
await gm.evaluate(() => {
  const s = window.__store
  const sheet = JSON.parse(JSON.stringify(s.character('ab-hero').sheet))
  sheet.features.push({ id: 'sent', name: 'Sentinel', cost: 'reaction',
    use: { kind: 'strike', cost: 'reaction', on: 'disengage',
      effects: [{ to: 'targets', effect: { name: 'Halted', rounds: 1, modifiers: [{ kind: 'speed_set', value: 0 }] } }] } })
  s.updateCharacter('ab-hero', { sheet })
})
await pl.waitForFunction(() => window.__store.character('ab-hero')?.sheet?.features.some((f) => f.id === 'sent'), null, { timeout: 3000 }).catch(() => {})
await gm.evaluate(() => window.__store.act('ab-g', { kind: 'standard', id: 'disengage' }, []))
const sentinelPrompt = pl.locator('.tray .prompt', { hasText: 'Disengage' })
check('Disengage next to a Sentinel-like feature: the prompt tray offers the strike', await sentinelPrompt.getByRole('button', { name: /Sentinel/ }).waitFor({ timeout: 4000 }).then(() => true, () => false))
await sentinelPrompt.getByRole('button', { name: /Sentinel/ }).click({ timeout: 4000 }).catch(() => {})
const struck = await gm.waitForFunction(() => {
  const card = window.__store.chat.findLast((m) => m.roll?.card?.actor_id === 'ab-h')?.roll.card
  const disengage = window.__store.chat.findLast((m) => m.roll?.card?.actor_id === 'ab-g')?.roll.card
  return !!card && card.rows[0]?.token_id === 'ab-g' && !disengage?.options?.length
}, null, { timeout: 4000 }).then(() => true, () => false)
check('…an opportunity attack card of its own at the goblin', struck)
await gm.evaluate(() => window.__store.deleteObjects(['ab-h', 'ab-g']))


// 57. Area spell: the GM's caster presses 1 (Fireball), clicks a point, the two goblins
// and the player's character under the circle are picked; Enter casts. Monsters save at
// once; the player gets a Roll prompt and the result applies when they click it.
await gm.evaluate((ariaId) => {
  const s = window.__store
  const base = { abilities: { str: 10, dex: 10, con: 12, int: 16, wis: 10, cha: 10 } }
  s.send({ type: 'char.create', id: 'ar-mage', character: { name: 'Mage', sheet: { kind: 'pc', level: 5, ...base, hp: { current: 30, max: 30, temp: 0 },
    spellcasting: { ability: 'int', slots: { 3: { max: 2, used: 0 } } },
    spells: [{ id: 'fball', name: 'Fireball', level: 3, save: 'dex', damage: '8d6', damage_type: 'fire', range_ft: 150, area: { shape: 'sphere', size_ft: 5 } }] } } })
  s.send({ type: 'char.create', id: 'ar-pc', character: { name: 'Cal', player_id: ariaId, sheet: { kind: 'pc', ...base, hp: { current: 60, max: 60, temp: 0 } } } })
  s.send({ type: 'char.create', id: 'ar-gob', character: { name: 'Area Goblin', sheet: { kind: 'npc', ...base, hp: { current: 80, max: 80, temp: 0 } } } })
}, ariaId)
await gm.waitForFunction(() => window.__store.characters.some((c) => c.id === 'ar-gob'), null, { timeout: 3000 })
await gm.evaluate((ariaId) => {
  const s = window.__store
  const t = (id, x, y, props) => ({ id, page_id: s.page.id, kind: 'token', layer: 'objects', x, y, width: 70, height: 70, rotation: 0, props })
  s.createObjects([
    t('ar-m', 1295, 1925, { name: 'Mage', represents: 'ar-mage' }),
    t('ar-g1', 1575, 1925, { name: 'Gob A', represents: 'ar-gob' }),
    t('ar-g2', 1645, 1925, { name: 'Gob B', represents: 'ar-gob' }),
    t('ar-p', 1575, 1995, { name: 'Cal', represents: 'ar-pc', controlled_by: [ariaId] }),
  ])
  s.setSelection(['ar-m'])
  window.__engine.centerOn(1500, 1925)
}, ariaId)
await pl.waitForFunction(() => window.__store.objects.has('ar-p'), null, { timeout: 4000 })
await gm.locator('.bar .slot').first().waitFor({ timeout: 3000 }).catch(() => {})
await gm.keyboard.press('1')
const centre = await toClient(gm, 1610, 1960)
await gm.mouse.move(centre.x, centre.y)
await gm.mouse.click(centre.x, centre.y)
const picked = await gm.evaluate(() => [...(window.__store.targeting?.targets ?? [])].sort())
check('placing the circle picks every token under it', JSON.stringify(picked) === JSON.stringify(['ar-g1', 'ar-g2', 'ar-p']), JSON.stringify(picked))
await gm.screenshot({ path: `${OUT}/gm-area.png` })
await gm.keyboard.press('Enter')
const prompt = pl.locator('.tray .prompt')
await prompt.first().waitFor({ timeout: 4000 }).catch(() => {})
check('the player gets a saving throw prompt', (await prompt.count()) === 1 && (await prompt.first().textContent())?.includes('DEX save'))
const gobsHurt = await gm.waitForFunction(() => ['ar-g1', 'ar-g2'].every((id) => window.__store.objects.get(id)?.props.bar1?.value < 80), null, { timeout: 3000 }).then(() => true, () => false)
check('the goblins saved at once and took the damage', gobsHurt)
check('the player has not been hurt yet', await gm.evaluate(() => window.__store.character('ar-pc')?.sheet?.hp.current === 60))
await pl.screenshot({ path: `${OUT}/pl-save-prompt.png` })
await prompt.first().getByRole('button', { name: '🎲 Roll' }).click()
await gm.waitForFunction(() => window.__store.character('ar-pc')?.sheet?.hp.current < 60, null, { timeout: 4000 }).catch(() => {})
check('rolling the prompt applies the result to the character', await gm.evaluate(() => window.__store.character('ar-pc')?.sheet?.hp.current < 60))
check('…and the prompt goes away', await pl.waitForFunction(() => !document.querySelector('.tray .prompt'), null, { timeout: 3000 }).then(() => true, () => false))
await gm.evaluate(() => window.__store.deleteObjects(['ar-m', 'ar-g1', 'ar-g2', 'ar-p']))

// 57b. Cone spell: Burning Hands starts at the caster's edge and follows the cursor; only the
// tokens in the cone are picked (the one beside it and the one behind the caster are not).
await gm.evaluate(() => {
  const s = window.__store
  s.send({ type: 'char.create', id: 'cn-mage', character: { name: 'Pyro', sheet: { kind: 'pc', level: 3, abilities: { str: 10, dex: 10, con: 12, int: 16, wis: 10, cha: 10 }, hp: { current: 20, max: 20, temp: 0 },
    spellcasting: { ability: 'int', slots: { 1: { max: 2, used: 0 } } },
    spells: [{ id: 'bhands', name: 'Burning Hands', level: 1, save: 'dex', damage: '3d6', damage_type: 'fire', range_ft: 0, area: { shape: 'cone', size_ft: 15 } }] } } })
})
await gm.waitForFunction(() => window.__store.characters.some((c) => c.id === 'cn-mage'), null, { timeout: 3000 })
await gm.evaluate(() => {
  const s = window.__store
  const t = (id, x, y, props) => ({ id, page_id: s.page.id, kind: 'token', layer: 'objects', x, y, width: 70, height: 70, rotation: 0, props })
  s.createObjects([
    t('cn-m', 1295, 1925, { name: 'Pyro', represents: 'cn-mage' }),
    t('cn-g1', 1365, 1925, { name: 'Cone A', represents: 'ar-gob' }),
    t('cn-g2', 1505, 1995, { name: 'Cone B', represents: 'ar-gob' }),
    t('cn-side', 1435, 1995, { name: 'Beside', represents: 'ar-gob' }),
    t('cn-back', 1225, 1925, { name: 'Behind', represents: 'ar-gob' }),
  ])
  s.setSelection(['cn-m'])
  window.__engine.centerOn(1400, 1925)
})
await gm.waitForFunction(() => window.__store.objects.has('cn-back'), null, { timeout: 3000 })
await gm.locator('.bar .slot').first().waitFor({ timeout: 3000 }).catch(() => {})
await gm.keyboard.press('1')
const aim = await toClient(gm, 1505, 1925)
await gm.mouse.move(aim.x, aim.y)
await gm.mouse.click(aim.x, aim.y)
const conePicked = await gm.evaluate(() => [...(window.__store.targeting?.targets ?? [])].sort())
check('a cone spell picks only the tokens inside the cone', JSON.stringify(conePicked) === JSON.stringify(['cn-g1', 'cn-g2']), JSON.stringify(conePicked))
await gm.screenshot({ path: `${OUT}/gm-cone.png` })
await gm.keyboard.press('Enter')
await gm.waitForFunction(() => ['cn-g1', 'cn-g2'].every((id) => window.__store.objects.get(id)?.props.bar1?.value < 80), null, { timeout: 4000 }).catch(() => {})
check('the cone hurts the tokens in it, not the others', await gm.evaluate(() => ['cn-g1', 'cn-g2'].every((id) => window.__store.objects.get(id)?.props.bar1?.value < 80) && ['cn-side', 'cn-back'].every((id) => (window.__store.objects.get(id)?.props.bar1?.value ?? 80) === 80)))
await gm.evaluate(() => window.__store.deleteObjects(['cn-m', 'cn-g1', 'cn-g2', 'cn-side', 'cn-back']))

// 57c. Zone: a Spirit Guardians-like emanation stays on the map around its caster (both
// players see it); a goblin walking in takes its damage; its caster and allies are spared
// at first, and the 🛡 button changes who it spares; the zone goes with concentration.
await gm.evaluate(() => {
  const s = window.__store
  s.send({ type: 'char.create', id: 'zn-cleric', character: { name: 'Warden', sheet: { kind: 'pc', level: 5, abilities: { str: 10, dex: 10, con: 12, int: 10, wis: 16, cha: 10 }, hp: { current: 30, max: 30, temp: 0 },
    spellcasting: { ability: 'wis', slots: { 3: { max: 2, used: 0 } } },
    spells: [{ id: 'guard', name: 'Guardians', level: 3, concentration: true, save: 'wis', damage: '3d8', damage_type: 'radiant', duration: '10 minutes', range_ft: 0,
      area: { shape: 'emanation', size_ft: 10 }, zone: { when: ['enter', 'turn_end'], follows: true, affects: 'chosen' } }] } } })
})
await gm.waitForFunction(() => window.__store.characters.some((c) => c.id === 'zn-cleric'), null, { timeout: 3000 })
await gm.evaluate(() => {
  const s = window.__store
  const t = (id, x, y, props) => ({ id, page_id: s.page.id, kind: 'token', layer: 'objects', x, y, width: 70, height: 70, rotation: 0, props })
  s.createObjects([
    t('zn-c', 1295, 1925, { name: 'Warden', represents: 'zn-cleric' }),
    t('zn-g', 1855, 1925, { name: 'Zone Goblin', represents: 'ar-gob' }),
    t('zn-a', 1295, 2065, { name: 'Zone Ally', disposition: 'party' }),
  ])
  s.setSelection(['zn-c'])
  window.__engine.centerOn(1500, 1925)
})
await gm.waitForFunction(() => window.__store.objects.has('zn-g'), null, { timeout: 3000 })
await gm.locator('.bar .slot').first().waitFor({ timeout: 3000 }).catch(() => {})
await gm.keyboard.press('1')
await gm.waitForFunction(() => !!window.__store.targeting, null, { timeout: 3000 }).catch(() => {})
await gm.keyboard.press('Enter')
const zoneUp = (page) => page.waitForFunction(() => window.__engine.zones.children.length === 1, null, { timeout: 4000 }).then(() => true, () => false)
check('a zone spell stays on the map around its caster, for the GM…', await zoneUp(gm))
check('…and for the player', await zoneUp(pl))
await gm.evaluate(() => window.__store.updateObjects([{ id: 'zn-g', x: 1435, y: 1925 }]))
const zoneHurt = await gm.waitForFunction(() => window.__store.objects.get('zn-g')?.props.bar1?.value < 80 && window.__store.chat.some((m) => m.roll?.card?.notes?.some((n) => n.includes('enters Guardians'))), null, { timeout: 4000 }).then(() => true, () => false)
check('a goblin walking into the zone makes its save and takes the damage', zoneHurt)
await gm.screenshot({ path: `${OUT}/gm-zone.png` })
const sparedNow = () => gm.evaluate(() => (window.__store.objects.get('zn-c')?.props.effects ?? []).find((e) => e.zone)?.zone.spared ?? [])
const spared0 = await sparedNow()
check('the caster and its allies are spared at first', spared0.includes('zn-c') && spared0.includes('zn-a') && !spared0.includes('zn-g'), JSON.stringify(spared0))
const spareBtn = gm.getByRole('button', { name: /Guardians: spared/ })
check('its caster gets a button to choose who it spares', await spareBtn.waitFor({ timeout: 3000 }).then(() => true, () => false))
await spareBtn.click()
await gm.getByTestId('pick-zn-a').uncheck({ timeout: 3000 }).catch(() => {})
await gm.getByTestId('confirm-ok').click({ timeout: 3000 }).catch(() => {})
await gm.waitForFunction(() => !((window.__store.objects.get('zn-c')?.props.effects ?? []).find((e) => e.zone)?.zone.spared ?? ['zn-a']).includes('zn-a'), null, { timeout: 4000 }).catch(() => {})
const spared1 = await sparedNow()
check('unticked, the ally is no longer spared', spared1.includes('zn-c') && !spared1.includes('zn-a'), JSON.stringify(spared1))
await gm.evaluate(() => window.__store.endConcentration('zn-c'))
check('the zone goes when its concentration ends', await gm.waitForFunction(() => window.__engine.zones.children.length === 0, null, { timeout: 4000 }).then(() => true, () => false))
await gm.evaluate(() => window.__store.deleteObjects(['zn-c', 'zn-g', 'zn-a']))

// 57d. Moving a zone: a Moonbeam-like beam is cast on an empty spot, then moved with the ✥
// button onto a goblin (a click on the map), which makes its save; a creature in a zone that
// halves Speed shows it halved.
await gm.evaluate(() => {
  const s = window.__store
  s.send({ type: 'char.create', id: 'mv-druid', character: { name: 'Moonie', sheet: { kind: 'pc', level: 5, abilities: { str: 10, dex: 10, con: 12, int: 10, wis: 16, cha: 10 }, hp: { current: 30, max: 30, temp: 0 },
    spellcasting: { ability: 'wis', slots: { 2: { max: 2, used: 0 } } },
    spells: [{ id: 'beam', name: 'Beam', level: 2, concentration: true, save: 'con', damage: '2d10', damage_type: 'radiant', duration: '1 minute', range_ft: 120,
      area: { shape: 'cylinder', size_ft: 5 }, zone: { when: ['cast', 'enter', 'turn_end'], affects: 'all', move_ft: 60, move_cost: 'action', inside: [{ kind: 'speed_mult', value: 50 }] } }] } } })
  s.send({ type: 'char.create', id: 'mv-walker', character: { name: 'Walker', sheet: { kind: 'npc', speed: 30, hp: { current: 80, max: 80, temp: 0 } } } })
})
await gm.waitForFunction(() => ['mv-druid', 'mv-walker'].every((id) => window.__store.characters.some((c) => c.id === id)), null, { timeout: 3000 })
await gm.evaluate(() => {
  const s = window.__store
  const t = (id, x, y, props) => ({ id, page_id: s.page.id, kind: 'token', layer: 'objects', x, y, width: 70, height: 70, rotation: 0, props })
  s.createObjects([
    t('mv-d', 1295, 1925, { name: 'Moonie', represents: 'mv-druid' }),
    t('mv-g', 1645, 1925, { name: 'Beam Goblin', represents: 'mv-walker' }),
  ])
  s.setSelection(['mv-d'])
  window.__engine.centerOn(1470, 1925)
})
await gm.waitForFunction(() => window.__store.objects.has('mv-g'), null, { timeout: 3000 })
await gm.locator('.bar .slot').first().waitFor({ timeout: 3000 }).catch(() => {})
await gm.keyboard.press('1')
await gm.waitForFunction(() => !!window.__store.targeting, null, { timeout: 3000 }).catch(() => {})
const spot = await toClient(gm, 1435, 1855)
await gm.mouse.move(spot.x, spot.y)
await gm.mouse.click(spot.x, spot.y)
await gm.keyboard.press('Enter')
check('the beam stays on the map where it was cast', await zoneUp(gm))
const moveBtn = gm.getByRole('button', { name: /Move Beam/ })
check('its caster gets a button to move it', await moveBtn.waitFor({ timeout: 3000 }).then(() => true, () => false))
await moveBtn.click()
const onto = await toClient(gm, 1645, 1925)
await gm.mouse.move(onto.x, onto.y)
await gm.mouse.click(onto.x, onto.y)
const beamHit = await gm.waitForFunction(() => window.__store.objects.get('mv-g')?.props.bar1?.value < 80 && window.__store.chat.some((m) => m.roll?.card?.notes?.some((n) => n.includes('Beam reaches Beam Goblin'))), null, { timeout: 4000 }).then(() => true, () => false)
check('moved onto the goblin, the beam makes it save and hurts it', beamHit)
check('a creature in a zone that halves Speed has half its Speed', await gm.evaluate(() => window.__store.speedOf(window.__store.objects.get('mv-g')) === 15))
await gm.screenshot({ path: `${OUT}/gm-zone-move.png` })
await gm.evaluate(() => window.__store.endConcentration('mv-d'))
await gm.waitForFunction(() => window.__engine.zones.children.length === 0, null, { timeout: 4000 }).catch(() => {})
await gm.evaluate(() => window.__store.deleteObjects(['mv-d', 'mv-g']))


// 58. Combat flow: the GM ends the old fight and starts a new one with two tokens; the
// player rolls initiative from the prompt; Begin shows the ribbon; End combat clears it.
await gm.evaluate(() => window.__store.send({ type: 'combat.end' }))
await gm.waitForFunction(() => (window.__store.game?.turn_order.length ?? 1) === 0, null, { timeout: 4000 }).catch(() => {})
await gm.evaluate((ariaId) => {
  const s = window.__store
  s.send({ type: 'char.create', id: 'fl-pc', character: { name: 'Dax', player_id: ariaId, sheet: { kind: 'pc', hp: { current: 12, max: 12, temp: 0 } } } })
  s.send({ type: 'char.create', id: 'fl-gob', character: { name: 'Flow Goblin', sheet: { kind: 'npc', hp: { current: 7, max: 7, temp: 0 } } } })
}, ariaId)
await gm.waitForFunction(() => window.__store.characters.some((c) => c.id === 'fl-gob'), null, { timeout: 3000 })
await gm.evaluate((ariaId) => {
  const s = window.__store
  const t = (id, x, props) => ({ id, page_id: s.page.id, kind: 'token', layer: 'objects', x, y: 2205, width: 70, height: 70, rotation: 0, props })
  s.createObjects([t('fl-p', 1295, { name: 'Dax', represents: 'fl-pc', controlled_by: [ariaId] }), t('fl-g', 1435, { name: 'Flow Goblin', represents: 'fl-gob' })])
}, ariaId)
await pl.waitForFunction(() => window.__store.objects.has('fl-p'), null, { timeout: 4000 })
await gm.evaluate(() => window.__store.send({ type: 'combat.start', token_ids: ['fl-p', 'fl-g'] }))
const initPrompt = pl.locator('.tray .prompt', { hasText: 'Roll initiative' })
await initPrompt.waitFor({ timeout: 4000 }).catch(() => {})
check('combat start asks the player to roll initiative', (await initPrompt.count()) === 1)
await initPrompt.getByRole('button', { name: '🎲 Roll' }).click()
await gm.waitForFunction(() => !window.__store.game.turn_order.some((e) => e.awaiting), null, { timeout: 4000 }).catch(() => {})
check('the roll fills the tracker', await gm.evaluate(() => window.__store.game.turn_order.every((e) => !e.awaiting && e.value)))
await gm.evaluate(() => window.__store.send({ type: 'combat.begin' }))
await pl.locator('.ribbon').waitFor({ timeout: 4000 }).catch(() => {})
check('round 1 shows the initiative ribbon to everyone', (await pl.locator('.ribbon .chip').count()) === 2 && (await gm.locator('.ribbon .chip').count()) === 2)
check('the player sees either Your turn in the tab title or the up-next chip', await pl.evaluate(() => document.title === '● Your turn – Frolls' || !!document.querySelector('[data-testid="up-next"]')))
check('a turn divider appears in the chat', await pl.waitForFunction(() => window.__store.chat.some((m) => m.kind === 'turn'), null, { timeout: 3000 }).then(() => true, () => false))
await pl.screenshot({ path: `${OUT}/pl-ribbon.png` })
await gm.evaluate(() => window.__store.send({ type: 'combat.end' }))
await pl.waitForFunction(() => !document.querySelector('.ribbon'), null, { timeout: 4000 }).catch(() => {})
check('End combat removes the ribbon', (await pl.locator('.ribbon').count()) === 0)
await gm.evaluate(() => window.__store.deleteObjects(['fl-p', 'fl-g']))

// 58b. Legendary actions: between other creatures' turns the GM's tray offers the wyrm's
// legendary actions; a text-only one posts its card at once and, usable once until the
// wyrm's next turn, leaves the tray; a spell one aims like the spell and casts it without
// a slot, with the stat block's DC.
await gm.evaluate(() => {
  const s = window.__store
  s.send({ type: 'char.create', id: 'lg-wyrm', character: { name: 'Wyrm', sheet: { kind: 'npc', legendary_uses: 3, hp: { current: 150, max: 150, temp: 0 },
    spellcasting: { ability: 'cha', dc: 15 },
    attacks: [
      { id: 'tele', name: 'Teleport', kind: 'other', damage: '', cost: 'legendary', once: true, notes: 'The wyrm teleports up to 60 feet.' },
      { id: 'boom', name: 'Boom', kind: 'spell', spell: 'srd-2024_shatter', spell_level: 3, damage: '', cost: 'legendary', area: { shape: 'sphere', size_ft: 10 }, range_normal: 60 },
    ] } } })
  s.send({ type: 'char.create', id: 'lg-gob', character: { name: 'Lg Goblin', sheet: { kind: 'npc', hp: { current: 80, max: 80, temp: 0 } } } })
})
await gm.waitForFunction(() => ['lg-wyrm', 'lg-gob'].every((id) => window.__store.characters.some((c) => c.id === id)), null, { timeout: 3000 })
await gm.evaluate(() => {
  const s = window.__store
  const t = (id, x, props) => ({ id, page_id: s.page.id, kind: 'token', layer: 'objects', x, y: 2205, width: 70, height: 70, rotation: 0, props })
  s.createObjects([t('lg-w', 1295, { name: 'Wyrm', represents: 'lg-wyrm' }), t('lg-g', 1575, { name: 'Lg Goblin', represents: 'lg-gob' })])
  window.__engine.centerOn(1435, 2205)
})
await gm.waitForFunction(() => window.__store.objects.has('lg-g'), null, { timeout: 3000 })
await gm.evaluate(() => window.__store.send({ type: 'combat.start', token_ids: ['lg-w', 'lg-g'] }))
await gm.waitForFunction(() => window.__store.game.turn_order.length === 2 && !window.__store.game.turn_order.some((e) => e.awaiting), null, { timeout: 4000 }).catch(() => {})
await gm.evaluate(() => window.__store.send({ type: 'combat.begin' }))
await gm.waitForFunction(() => (window.__store.game.settings.round ?? 0) >= 1, null, { timeout: 4000 }).catch(() => {})
if (await gm.evaluate(() => window.__store.game.turn_order[0]?.object_id === 'lg-w')) {
  await gm.evaluate(() => window.__store.send({ type: 'turn.next' }))
  await gm.waitForFunction(() => window.__store.game.turn_order[0]?.object_id === 'lg-g', null, { timeout: 4000 }).catch(() => {})
}
const tele = gm.locator('.tray').getByRole('button', { name: 'Teleport' })
check('the GM tray offers the legendary actions on another creature\'s turn', await tele.waitFor({ timeout: 4000 }).then(() => true, () => false))
await tele.click()
const teleCard = await gm.waitForFunction(() => window.__store.chat.some((m) => m.roll?.card?.action === 'Teleport' && m.roll.card.text?.includes('teleports')), null, { timeout: 4000 }).then(() => true, () => false)
check('a legendary action for the GM posts its text at once', teleCard)
check('…spends one use and leaves the tray until the wyrm\'s next turn', await gm.evaluate(() => window.__store.objects.get('lg-w')?.props.npc?.legendary_used === 1) && await tele.waitFor({ state: 'detached', timeout: 3000 }).then(() => true, () => false))
await gm.locator('.tray').getByRole('button', { name: 'Boom' }).click({ timeout: 3000 }).catch(() => {})
await gm.waitForFunction(() => window.__store.targeting?.action.id === 'boom', null, { timeout: 3000 }).catch(() => {})
const boomAt = await toClient(gm, 1575, 2205)
await gm.mouse.move(boomAt.x, boomAt.y)
await gm.mouse.click(boomAt.x, boomAt.y)
await gm.keyboard.press('Enter')
const boom = await gm.waitForFunction(() => window.__store.chat.find((m) => m.roll?.card?.action === 'Boom: Shatter (level 3)')?.roll.card.rows.some((r) => r.token_id === 'lg-g' && r.dc === 15), null, { timeout: 4000 }).then(() => true, () => false)
check('a legendary spell aims like the spell and uses the stat block DC', boom)
await gm.screenshot({ path: `${OUT}/gm-legendary.png` })
await gm.evaluate(() => window.__store.send({ type: 'combat.end' }))
await gm.waitForFunction(() => (window.__store.game?.turn_order.length ?? 1) === 0, null, { timeout: 4000 }).catch(() => {})
await gm.evaluate(() => window.__store.deleteObjects(['lg-w', 'lg-g']))

// 58c. Spellcasting monsters: a Mage from the compendium has its stat block's spells in
// ✦ Spells, X per day with this token's uses left; Fireball is cast without a slot.
await gm.evaluate(() => {
  const s = window.__store
  s.send({ type: 'char.create', id: 'mg-gob', character: { name: 'Mg Goblin', sheet: { kind: 'npc', hp: { current: 80, max: 80, temp: 0 } } } })
  s.send({ type: 'compendium.place', key: 'srd-2024_mage', page_id: s.page.id, x: 1295, y: 2205, layer: 'objects' })
  window.__engine.centerOn(1435, 2205)
})
await gm.waitForFunction(() => window.__store.characters.some((c) => c.id === 'mg-gob') && [...window.__store.objects.values()].some((o) => o.props.name === 'Mage 1'), null, { timeout: 4000 }).catch(() => {})
await gm.evaluate(() => {
  const s = window.__store
  s.createObjects([{ id: 'mg-g', page_id: s.page.id, kind: 'token', layer: 'objects', x: 1575, y: 2205, width: 70, height: 70, rotation: 0, props: { name: 'Mg Goblin', represents: 'mg-gob' } }])
})
await gm.waitForFunction(() => window.__store.objects.has('mg-g'), null, { timeout: 3000 }).catch(() => {})
const mageId = await gm.evaluate(() => [...window.__store.objects.values()].find((o) => o.props.name === 'Mage 1')?.id)
await gm.evaluate((id) => window.__store.setSelection([id]), mageId)
await gm.getByRole('button', { name: /Spells ▾/ }).click({ timeout: 3000 }).catch(() => {})
const fireballItem = gm.locator('.pop .spell', { hasText: 'Fireball' })
check("a compendium Mage's spells are in ✦ Spells, X per day", (await fireballItem.textContent({ timeout: 3000 }).catch(() => ''))?.includes('2/2 per day'))
await fireballItem.click({ timeout: 3000 }).catch(() => {})
await gm.waitForFunction(() => window.__store.targeting?.action.id === 'S-fireball', null, { timeout: 3000 }).catch(() => {})
const fbAt = await toClient(gm, 1575, 2205)
await gm.mouse.move(fbAt.x, fbAt.y)
await gm.mouse.click(fbAt.x, fbAt.y)
await gm.keyboard.press('Enter')
const fireball = await gm.waitForFunction(() => window.__store.chat.findLast((m) => m.roll?.card?.action === 'Fireball (level 3)')?.roll.card.rows.some((r) => r.token_id === 'mg-g' && r.dc === 14), null, { timeout: 4000 }).then(() => true, () => false)
check('…Fireball is cast without a slot, with the stat block DC', fireball)
check('…and spends one of this token\'s uses', await gm.evaluate((id) => window.__store.objects.get(id)?.props.npc?.uses?.['S-fireball'] === 1, mageId))
await gm.evaluate((id) => window.__store.deleteObjects([id, 'mg-g']), mageId)


// 58d. Auras and grapples: a Fire Elemental from the compendium burns the creature next to
// it at the end of its turn (one card, its own undo step); a grappled goblin gets 🔓 Escape
// in ⚑ Actions, and a successful check frees it.
await gm.evaluate(() => {
  const s = window.__store
  s.send({ type: 'char.create', id: 'fa-gob', character: { name: 'Fa Goblin', sheet: { kind: 'npc', hp: { current: 80, max: 80, temp: 0 } } } })
  s.send({ type: 'compendium.place', key: 'srd-2024_fire-elemental', page_id: s.page.id, x: 1295, y: 2205, layer: 'objects' })
  window.__engine.centerOn(1435, 2205)
})
await gm.waitForFunction(() => window.__store.characters.some((c) => c.id === 'fa-gob') && [...window.__store.objects.values()].some((o) => o.props.name === 'Fire Elemental 1'), null, { timeout: 4000 }).catch(() => {})
await gm.evaluate(() => {
  const s = window.__store
  s.createObjects([{ id: 'fa-g', page_id: s.page.id, kind: 'token', layer: 'objects', x: 1365, y: 2205, width: 70, height: 70, rotation: 0, props: { name: 'Fa Goblin', represents: 'fa-gob' } }])
})
await gm.waitForFunction(() => window.__store.objects.has('fa-g'), null, { timeout: 3000 }).catch(() => {})
const elementalId = await gm.evaluate(() => [...window.__store.objects.values()].find((o) => o.props.name === 'Fire Elemental 1')?.id)
await gm.evaluate((id) => window.__store.send({ type: 'combat.start', token_ids: [id, 'fa-g'] }), elementalId)
await gm.waitForFunction(() => window.__store.game.turn_order.length === 2 && !window.__store.game.turn_order.some((e) => e.awaiting), null, { timeout: 4000 }).catch(() => {})
await gm.evaluate(() => window.__store.send({ type: 'combat.begin' }))
await gm.waitForFunction(() => (window.__store.game.settings.round ?? 0) >= 1, null, { timeout: 4000 }).catch(() => {})
if (await gm.evaluate((id) => window.__store.game.turn_order[0]?.object_id !== id, elementalId)) {
  await gm.evaluate(() => window.__store.send({ type: 'turn.next' }))
  await gm.waitForFunction((id) => window.__store.game.turn_order[0]?.object_id === id, elementalId, { timeout: 4000 }).catch(() => {})
}
await gm.evaluate(() => window.__store.send({ type: 'turn.next' }))
const burnt = await gm.waitForFunction(() => {
  const card = window.__store.chat.findLast((m) => m.roll?.card?.action === 'Fire Aura')?.roll.card
  return card?.rows.some((r) => r.token_id === 'fa-g' && r.taken > 0)
}, null, { timeout: 4000 }).then(() => true, () => false)
check("a Fire Elemental's aura burns the creature next to it at the end of its turn", burnt)
check('…and its hit points go down', await gm.evaluate(() => (window.__store.objects.get('fa-g')?.props.bar1?.value ?? 80) < 80))
await gm.evaluate(() => window.__store.send({ type: 'combat.end' }))
await gm.waitForFunction(() => (window.__store.game?.turn_order.length ?? 1) === 0, null, { timeout: 4000 }).catch(() => {})
await gm.evaluate((id) => window.__store.send({ type: 'effect.apply', token_ids: ['fa-g'], source_id: id, concentrate: false,
  effect: { name: 'Grappled (escape DC 1)', escape_dc: 1, duration: '', ending: null, concentration_of: null, modifiers: [{ kind: 'condition', types: ['grappled'] }], triggers: [] } }), elementalId)
await gm.waitForFunction(() => (window.__store.objects.get('fa-g')?.props.effects ?? []).some((e) => e.escape_dc === 1), null, { timeout: 3000 }).catch(() => {})
await gm.evaluate(() => window.__store.setSelection(['fa-g']))
await gm.getByRole('button', { name: /Actions ▾/ }).click({ timeout: 3000 }).catch(() => {})
const escapeItem = gm.locator('.pop .spell', { hasText: 'Escape' })
check('a grappled creature has 🔓 Escape in ⚑ Actions, with the DC', (await escapeItem.getAttribute('title', { timeout: 3000 }).catch(() => ''))?.includes('DC 1'))
await escapeItem.click({ timeout: 3000 }).catch(() => {})
const escaped = await gm.waitForFunction(() => !(window.__store.objects.get('fa-g')?.props.effects ?? []).length && window.__store.chat.findLast((m) => m.roll?.card?.action === 'Escape')?.roll.card.rows[0]?.outcome === 'saved', null, { timeout: 4000 }).then(() => true, () => false)
check('…a successful check frees it', escaped)
await gm.screenshot({ path: `${OUT}/gm-aura-escape.png` })
await gm.evaluate((id) => window.__store.deleteObjects([id, 'fa-g']), elementalId)

// 58e. Spell audit: the compendium marks how much of a spell Frolls resolves (● full,
// ◐ partial with what is left to the GM, ¶ narrative).
await gm.getByRole('button', { name: 'Compendium' }).click()
await gm.locator('.compendium .seg button', { hasText: 'Spells' }).click()
await gm.getByLabel('Search the compendium').fill('sorcerous burst')
const burstRow = gm.locator('.compendium .result', { has: gm.locator('.name', { hasText: /^Sorcerous Burst/ }) })
check('a partly automated spell is marked ◐ in the compendium', await burstRow.locator('.auto.partial').waitFor({ timeout: 4000 }).then(() => true, () => false))
await burstRow.click({ timeout: 3000 }).catch(() => {})
check('…and its page says what is left to the GM', (await gm.locator('.compendium .hand').textContent({ timeout: 3000 }).catch(() => ''))?.includes('spellcasting modifier'))
await gm.locator('.compendium').getByRole('button', { name: /Back|←/ }).first().click({ timeout: 2000 }).catch(() => {})
await gm.getByLabel('Search the compendium').fill('light')
const lightRow = gm.locator('.compendium .result', { has: gm.locator('.name', { hasText: /^Light/ }) })
check('a spell with no combat rule is marked ¶', await lightRow.first().locator('.auto.narrative').waitFor({ timeout: 4000 }).then(() => true, () => false))
// 58f. Level 1 spells audited too: Mage Armor is fully automated, Command partly (the GM
// plays out the command).
await gm.getByLabel('Search the compendium').fill('mage armor')
const armorRow = gm.locator('.compendium .result', { has: gm.locator('.name', { hasText: /^Mage Armor/ }) })
check('a level 1 spell is classified too (Mage Armor ●)', await armorRow.locator('.auto.full').waitFor({ timeout: 4000 }).then(() => true, () => false))
await gm.getByLabel('Search the compendium').fill('command')
const commandRow = gm.locator('.compendium .result', { has: gm.locator('.name', { hasText: /^Command/ }) })
check('…and Command is marked ◐', await commandRow.first().locator('.auto.partial').waitFor({ timeout: 4000 }).then(() => true, () => false))
// 58g. Level 2 too: Lesser Restoration is fully automated (it ends a condition), Misty Step
// is left to the GM (move the token).
await gm.getByLabel('Search the compendium').fill('lesser restoration')
const restoreRow = gm.locator('.compendium .result', { has: gm.locator('.name', { hasText: /^Lesser Restoration/ }) })
check('a level 2 spell is classified too (Lesser Restoration ●)', await restoreRow.locator('.auto.full').waitFor({ timeout: 4000 }).then(() => true, () => false))
await gm.getByLabel('Search the compendium').fill('misty step')
const mistyRow = gm.locator('.compendium .result', { has: gm.locator('.name', { hasText: /^Misty Step/ }) })
check('…and Misty Step is marked ○', await mistyRow.first().locator('.auto.manual').waitFor({ timeout: 4000 }).then(() => true, () => false))
// 58h. Level 3: Mass Healing Word is fully automated, Revivify partly (the GM checks the
// minute since death and the diamond).
await gm.getByLabel('Search the compendium').fill('mass healing word')
const massRow = gm.locator('.compendium .result', { has: gm.locator('.name', { hasText: /^Mass Healing Word/ }) })
check('a level 3 spell is classified too (Mass Healing Word ●)', await massRow.first().locator('.auto.full').waitFor({ timeout: 4000 }).then(() => true, () => false))
await gm.getByLabel('Search the compendium').fill('revivify')
const reviveRow = gm.locator('.compendium .result', { has: gm.locator('.name', { hasText: /^Revivify/ }) })
check('…and Revivify is marked ◐', await reviveRow.first().locator('.auto.partial').waitFor({ timeout: 4000 }).then(() => true, () => false))
// 58i. Levels 4 and 5: Death Ward is fully automated, Wall of Force is left to the GM.
await gm.getByLabel('Search the compendium').fill('death ward')
const wardRow = gm.locator('.compendium .result', { has: gm.locator('.name', { hasText: /^Death Ward/ }) })
check('a level 4 spell is classified too (Death Ward ●)', await wardRow.first().locator('.auto.full').waitFor({ timeout: 4000 }).then(() => true, () => false))
await gm.getByLabel('Search the compendium').fill('wall of force')
const forceRow = gm.locator('.compendium .result', { has: gm.locator('.name', { hasText: /^Wall of Force/ }) })
check('…and the level 5 Wall of Force is marked ○', await forceRow.first().locator('.auto.manual').waitFor({ timeout: 4000 }).then(() => true, () => false))
// 58j. Levels 6 to 9: Power Word Kill is fully automated, Wish is left to the GM.
await gm.getByLabel('Search the compendium').fill('power word kill')
const killRow = gm.locator('.compendium .result', { has: gm.locator('.name', { hasText: /^Power Word Kill/ }) })
check('a level 9 spell is classified too (Power Word Kill ●)', await killRow.first().locator('.auto.full').waitFor({ timeout: 4000 }).then(() => true, () => false))
await gm.getByLabel('Search the compendium').fill('wish')
const wishRow = gm.locator('.compendium .result', { has: gm.locator('.name', { hasText: /^Wish/ }) })
check('…and Wish is marked ○', await wishRow.first().locator('.auto.manual').waitFor({ timeout: 4000 }).then(() => true, () => false))
await gm.screenshot({ path: `${OUT}/gm-spell-audit.png` })
await gm.getByRole('button', { name: 'Chat' }).click()


// 59. Sheet in play mode: the player adds a Potion of Healing from the inventory picker,
// drinks it (Enter = on yourself), and Undo on the card gives back both the potion and the HP.
await gm.evaluate((ariaId) => {
  const s = window.__store
  s.createObjects([{ id: 'iv-h', page_id: s.page.id, kind: 'token', layer: 'objects', x: 1505, y: 1645, width: 70, height: 70, rotation: 0,
    props: { name: 'Bree', represents: 'ab-hero', controlled_by: [ariaId] } }])
}, ariaId)
await gm.waitForFunction(() => window.__store.objects.has('iv-h'), null, { timeout: 3000 })
await gm.evaluate(() => window.__store.applyHp(['iv-h'], 'damage', 20))
await pl.waitForFunction(() => window.__store.character('ab-hero')?.sheet?.hp.current === 10, null, { timeout: 3000 })
await pl.evaluate(() => (window.__store.openCharacterId = 'ab-hero'))
await pl.locator('.play').waitFor({ timeout: 3000 }).catch(() => {})
check('the sheet opens in play mode', (await pl.locator('.play .stats').count()) === 1)
await pl.locator('.play .tabs').getByText('Inventory').click()
await pl.getByText('+ Add item').click()
await pl.getByLabel('Search items').fill('potion of healing')
await pl.locator('.picker .result').first().waitFor({ timeout: 3000 }).catch(() => {})
await pl.locator('.picker .result').first().getByText('Add').click()
await pl.waitForFunction(() => window.__store.character('ab-hero')?.sheet?.inventory.some((i) => i.name === 'Potion of Healing'), null, { timeout: 3000 }).catch(() => {})
check('the picker adds a Potion of Healing to the inventory', await pl.evaluate(() => window.__store.character('ab-hero')?.sheet?.inventory.some((i) => i.name === 'Potion of Healing')))
// 59a. Item audit (stage 11a): the picker marks how much Frolls resolves; Armor of Resistance
// is fully automatic once its damage type is chosen.
await pl.getByLabel('Search items').fill('armor of resistance')
const resistRow = pl.locator('.picker .result', { has: pl.locator('.name', { hasText: /^Armor of Resistance/ }) })
check('an audited item is marked ● in the picker', await resistRow.first().locator('.auto.full').waitFor({ timeout: 4000 }).then(() => true, () => false))
await pl.getByLabel('Search items').fill('dancing longsword')
const danceRow = pl.locator('.picker .result', { has: pl.locator('.name', { hasText: /^Dancing Longsword/ }) })
check('…and a Dancing Longsword is marked ○', await danceRow.first().locator('.auto.manual').waitFor({ timeout: 4000 }).then(() => true, () => false))
await pl.locator('.inventory .item').filter({ hasText: 'Potion of Healing' }).getByText('Use').click()
check('Use starts target mode for the potion', await pl.evaluate(() => window.__store.targeting?.action.kind === 'item'))
await pl.keyboard.press('Enter')
await pl.waitForFunction(() => window.__store.character('ab-hero')?.sheet?.hp.current > 10, null, { timeout: 3000 }).catch(() => {})
const drank = await pl.evaluate(() => { const sh = window.__store.character('ab-hero')?.sheet; return { hp: sh?.hp.current, left: sh?.inventory.filter((i) => i.name === 'Potion of Healing').length } })
check('drinking heals and uses up the potion', drank.hp > 10 && drank.left === 0, JSON.stringify(drank))
await pl.screenshot({ path: `${OUT}/pl-sheet-play.png` })
const potionCard = await pl.evaluate(() => window.__store.chat.findLast((m) => m.roll?.card?.action === 'Potion of Healing')?.id)
await pl.evaluate((id) => window.__store.send({ type: 'combat.undo', card_id: id }), potionCard)
await pl.waitForFunction(() => window.__store.character('ab-hero')?.sheet?.hp.current === 10, null, { timeout: 3000 }).catch(() => {})
check('Undo gives back the potion and the hit points', await pl.evaluate(() => { const sh = window.__store.character('ab-hero')?.sheet; return sh?.hp.current === 10 && sh.inventory.some((i) => i.name === 'Potion of Healing') }))

// 59b. Wondrous items (stage 11b): a Hat of Disguise, worn and attuned, puts its spell in the
// Spells tab, cast from the item (◈) at will.
// Target mode for the potion closed the sheet: open it again on the inventory.
await pl.evaluate(() => (window.__store.openCharacterId = 'ab-hero'))
await pl.locator('.play').waitFor({ timeout: 3000 }).catch(() => {})
await pl.locator('.play .tabs').getByText('Inventory').click()
if (!(await pl.getByLabel('Search items').isVisible())) await pl.getByText('+ Add item').click()
await pl.getByLabel('Search items').fill('hat of disguise')
const hatRow = pl.locator('.picker .result', { has: pl.locator('.name', { hasText: /^Hat of Disguise/ }) })
check('a wondrous item is marked ● in the picker', await hatRow.first().locator('.auto.full').waitFor({ timeout: 4000 }).then(() => true, () => false))
await hatRow.first().getByText('Add').click()
await pl.waitForFunction(() => window.__store.character('ab-hero')?.sheet?.inventory.some((i) => i.name === 'Hat of Disguise'), null, { timeout: 3000 }).catch(() => {})
await gm.evaluate(() => {
  const c = window.__store.character('ab-hero')
  const sheet = JSON.parse(JSON.stringify(c.sheet))
  for (const i of sheet.inventory) if (i.name === 'Hat of Disguise') Object.assign(i, { equipped: true, attuned: true })
  window.__store.send({ type: 'char.update', id: 'ab-hero', patch: { sheet } })
})
await pl.waitForFunction(() => window.__store.character('ab-hero')?.sheet?.spells.some((s) => s.name === 'Disguise Self' && s.item), null, { timeout: 4000 }).catch(() => {})
check('the worn hat gives its spell, cast from the item', await pl.evaluate(() => window.__store.character('ab-hero')?.sheet?.spells.some((s) => s.name === 'Disguise Self' && s.item)))
await pl.locator('.play .tabs').getByText('Spells').click()
const hatSpell = pl.locator('.play .spell-row', { hasText: 'Disguise Self' })
check('…shown in the Spells tab with ◈ at will', (await hatSpell.first().textContent({ timeout: 3000 }).catch(() => ''))?.includes('◈'))
await pl.screenshot({ path: `${OUT}/pl-item-spell.png` })
await pl.locator('.play .tabs').getByText('Inventory').click()

// 59c. Scrolls (stage 11c): a Spell Scroll gets its spell from the item details (a search, then
// a pick); the spell shows in the Spells tab with the scrolls left, and casting it uses one up.
if (!(await pl.getByLabel('Search items').isVisible())) await pl.getByText('+ Add item').click()
await pl.getByLabel('Search items').fill('spell scroll')
const scrollRow = pl.locator('.picker .result', { has: pl.locator('.name', { hasText: /^Spell Scroll/ }) })
await scrollRow.first().getByText('Add').click({ timeout: 4000 }).catch(() => {})
await pl.waitForFunction(() => window.__store.character('ab-hero')?.sheet?.inventory.some((i) => i.scroll), null, { timeout: 3000 }).catch(() => {})
await pl.locator('.inventory .item').filter({ hasText: 'Spell Scroll' }).locator('.name').first().click({ timeout: 4000 }).catch(() => {})
await pl.getByRole('button', { name: 'Pick a spell…' }).click({ timeout: 3000 }).catch(() => {})
await pl.getByLabel('Search a spell for the scroll').fill('fire bolt', { timeout: 3000 }).catch(() => {})
await pl.keyboard.press('Enter')
await pl.getByTestId('choice-srd-2024_fire-bolt').click({ timeout: 4000 }).catch(() => {})
await pl.waitForFunction(() => window.__store.character('ab-hero')?.sheet?.spells.some((s) => s.name === 'Fire Bolt' && s.item_scroll), null, { timeout: 4000 }).catch(() => {})
const scrollSpell = await pl.evaluate(() => window.__store.character('ab-hero')?.sheet?.spells.find((s) => s.item_scroll))
check('the scroll gets its spell, with the scroll DC and attack for its level', scrollSpell?.name === 'Fire Bolt' && scrollSpell.item_dc === 13 && scrollSpell.item_attack === 5, JSON.stringify(scrollSpell?.name))
check('…and is renamed after it', await pl.evaluate(() => window.__store.character('ab-hero')?.sheet?.inventory.some((i) => i.name === 'Spell Scroll (Fire Bolt)')))
await pl.locator('.play .tabs').getByText('Spells').click()
check('the Spells tab shows the scrolls left', (await pl.locator('.play .spell-row', { hasText: 'Fire Bolt' }).first().textContent({ timeout: 3000 }).catch(() => ''))?.includes('1 left'))
await pl.screenshot({ path: `${OUT}/pl-scroll.png` })
await pl.evaluate(() => {
  const s = window.__store
  s.send({ type: 'combat.act', actor_id: 'iv-h', action: { kind: 'spell', id: s.character('ab-hero').sheet.spells.find((x) => x.item_scroll).id }, targets: [] })
})
await pl.waitForFunction(() => !window.__store.character('ab-hero')?.sheet?.inventory.some((i) => i.scroll), null, { timeout: 4000 }).catch(() => {})
check('casting it uses the scroll up', await pl.evaluate(() => !window.__store.character('ab-hero')?.sheet?.inventory.some((i) => i.scroll)))
await pl.locator('.play .tabs').getByText('Inventory').click()
await pl.keyboard.press('Escape')
await gm.evaluate(() => window.__store.deleteObjects(['iv-h']))

// 59d. Auras on the map (stage 12a): a monster with a Fire Aura trait gets a rose ring around
// its token for both players; option show_auras "gm" hides it from the player.
await gm.evaluate(() => {
  window.__store.send({ type: 'char.create', id: 'au-fiend', character: { name: 'Ember', sheet: { kind: 'npc', abilities: { str: 10, dex: 10, con: 10, int: 10, wis: 10, cha: 10 }, hp: { current: 40, max: 40, temp: 0 },
    features: [{ id: 'fa', name: 'Fire Aura', source: 'monster', text: '', passive: { name: 'Fire Aura', emanation: { when: ['source_turn_end'], size_ft: 10, damage: [['1d10', 'fire']] } } }] } } })
})
await gm.waitForFunction(() => window.__store.characters.some((c) => c.id === 'au-fiend'), null, { timeout: 3000 }).catch(() => {})
await gm.evaluate(() => {
  const s = window.__store
  s.createObjects([{ id: 'au-t', page_id: s.page.id, kind: 'token', layer: 'objects', x: 1295, y: 1925, width: 70, height: 70, rotation: 0, props: { name: 'Ember', represents: 'au-fiend' } }])
})
const auraDrawn = (page) => page.waitForFunction(() => window.__store.auras.some((a) => a.token_id === 'au-t' && a.name === 'Fire Aura' && a.kind === 'harm')
  && window.__engine.zones.children.some((c) => c.label === `aura:au-t:${window.__store.auras[0].id}`), null, { timeout: 4000 }).then(() => true, () => false)
check('a monster aura is drawn around its token for the GM', await auraDrawn(gm))
check('…and for the player', await auraDrawn(pl))
await gm.evaluate(() => window.__engine.centerOn(1295, 1925))
await gm.screenshot({ path: `${OUT}/gm-aura.png` })
await gm.evaluate(() => window.__store.send({ type: 'game.options', patch: { show_auras: 'gm' } }))
check('show_auras "gm" hides it from the player', await pl.waitForFunction(() => window.__store.auras.length === 0, null, { timeout: 4000 }).then(() => true, () => false))
await gm.evaluate(() => window.__store.send({ type: 'game.options', patch: { show_auras: 'all' } }))
await gm.evaluate(() => window.__store.deleteObjects(['au-t']))
check('the aura goes with its token', await gm.waitForFunction(() => !window.__store.auras.some((a) => a.token_id === 'au-t'), null, { timeout: 4000 }).then(() => true, () => false))

// 60e. Homebrew origins (B08, B09): the rules editor has Subclasses, Species, Backgrounds and
// Feats; a new subclass form comes from its schema; a visible background reaches the wizard.
await gm.evaluate(() => window.__store.editRules('subclass'))
const rules = gm.getByRole('dialog', { name: 'Rules editor' })
await rules.waitFor({ timeout: 3000 }).catch(() => {})
check('the rules editor has the Subclasses, Species, Backgrounds and Feats tabs', await rules.getByRole('tab', { name: 'Feats' }).count() === 1 && await rules.getByRole('tab', { name: 'Subclasses' }).getAttribute('aria-selected') === 'true')
await rules.getByRole('button', { name: '+ New' }).click()
await gm.waitForTimeout(500)
const ruleForm = (await rules.textContent().catch(() => '')) ?? ''
await gm.screenshot({ path: `${OUT}/gm-rules-subclass.png` })
check('a new subclass form is drawn from its schema (Class field)', ruleForm.includes('Class') && ruleForm.includes('Fighter'), JSON.stringify(ruleForm.slice(280, 340)))
await gm.keyboard.press('Escape')
await gm.getByRole('dialog', { name: 'Confirm' }).getByRole('button').last().click({ timeout: 2000 }).catch(() => {})
await rules.waitFor({ state: 'detached', timeout: 3000 }).catch(() => {})
await gm.evaluate(() => {
  window.__store.saveHomebrew('background', 'Wanderer', { abilities: ['str', 'con', 'wis'], feat: 'srd-2024_alert', skills: ['survival', 'athletics'], text: 'You grew up on the roads.', gold_instead: 50 }, { visible: true })
})
await pl.waitForFunction(() => window.__store.homebrew.some((h) => h.kind === 'background' && h.entry), null, { timeout: 4000 }).catch(() => {})
check('a visible homebrew background reaches the player', await pl.evaluate(() => window.__store.homebrew.some((h) => h.kind === 'background' && h.entry?.name === 'Wanderer')))

// 60. Creation wizard: the player opens it from the journal, uses Quick build for a Fighter,
// names the character and creates it; the token appears for everyone and Actions shows the weapons.
await pl.getByRole('button', { name: 'Journal' }).click()
await pl.getByRole('button', { name: '+ Create my character' }).click()
const wizard = pl.getByRole('dialog', { name: 'Character builder' })
await wizard.waitFor({ timeout: 3000 })
await wizard.locator('.card', { hasText: 'Fighter' }).first().waitFor({ timeout: 4000 }).catch(() => {})
await wizard.locator('.card', { hasText: 'Fighter' }).first().click()
await wizard.locator('.rail button', { hasText: 'Origin' }).click()
const wanderer = wizard.locator('.card', { hasText: 'Wanderer' })
await wanderer.waitFor({ timeout: 3000 }).catch(() => {})
check('the wizard lists the homebrew background with its mark', (await wanderer.textContent().catch(() => ''))?.includes('🏠'))
await wanderer.click()
await wizard.getByTestId('background-text').waitFor({ timeout: 3000 }).catch(() => {})
check('…and shows its description', (await wizard.getByTestId('background-text').textContent().catch(() => ''))?.includes('You grew up on the roads.'))
// 60i. Own origins (B71, B74): the player writes a species in the wizard and it is picked.
await wizard.getByTestId('write-species').click()
const speciesForm = pl.getByRole('dialog', { name: 'New species' })
await speciesForm.waitFor({ timeout: 3000 }).catch(() => {})
await speciesForm.getByLabel('Name').first().fill('Stormkin')
await speciesForm.getByLabel('Name').nth(1).fill('Storm Born')
await speciesForm.getByRole('button', { name: 'Save' }).click()
await wizard.locator('.card.on', { hasText: 'Stormkin' }).waitFor({ timeout: 4000 }).catch(() => {})
check('a species written in the wizard is saved and picked', (await wizard.locator('.card.on', { hasText: 'Stormkin' }).count()) === 1)
check('…for the whole table (the GM sees it in Homebrew)', await gm.evaluate(() => window.__store.homebrew.some((h) => h.kind === 'species' && h.name === 'Stormkin' && h.visible)))
await wizard.locator('.card', { hasText: 'Human' }).first().click()
await wizard.locator('.card', { hasText: 'Soldier' }).first().click()
// 60c. Ability calculator (B05, B06): point buy spends 27 points, the summary shows each part.
await wizard.locator('.rail button', { hasText: 'Abilities' }).click()
await wizard.locator('.tabs button', { hasText: 'Point buy' }).click()
const pointsLeft = wizard.getByTestId('points-left')
await pointsLeft.waitFor({ timeout: 3000 }).catch(() => {})
check('point buy starts with 27 points', /27 \/ 27/.test((await pointsLeft.textContent().catch(() => '')) ?? ''))
await wizard.getByLabel('Strength score').selectOption('15')
check('a 15 costs 9 points', /18 \/ 27/.test((await pointsLeft.textContent().catch(() => '')) ?? ''))
const strRow = wizard.getByTestId('ability-summary').locator('li', { hasText: 'Strength' })
await pl.waitForFunction(() => window.__store.buildPreview?.abilities?.str?.base === 15, null, { timeout: 4000 }).catch(() => {})
check('the summary shows base and total from the server', (await strRow.locator('.sum-total').textContent().catch(() => '')) === '15' && /15 base/.test((await strRow.locator('.sum-eq').textContent().catch(() => '')) ?? ''))
check('players cannot type bonus or override scores in a standard game', (await wizard.getByLabel('Strength override').count()) === 0)
await wizard.locator('.rail button', { hasText: 'Class' }).click()
await wizard.getByRole('button', { name: '⚡ Quick build' }).click()
await wizard.getByLabel('Character name').waitFor({ timeout: 4000 }).catch(() => {})
check('Quick build fills every choice and jumps to the last step', await wizard.getByLabel('Character name').isVisible())
await pl.waitForFunction(() => window.__store.buildPreview?.pending.length === 0 && window.__store.buildPreview?.sheet.classes === 'Fighter 1', null, { timeout: 4000 }).catch(() => {})
check('the preview shows a Fighter with nothing left to choose', await pl.evaluate(() => window.__store.buildPreview?.pending.length === 0 && window.__store.buildPreview?.sheet.ac >= 16))
// 60f. Feats' own choices (stage 14a): the human's Skilled feat asks for three skills.
check('the Skilled feat asks for its three skills and Quick build picks them', await pl.evaluate(() => {
  const p = window.__store.buildPreview
  const c = p?.choices.find((x) => x.id === 'human:feat:skills')
  return c?.label === 'Skilled: skills' && c.count === 3 && (p.build.choices['human:feat:skills'] ?? []).every((s) => p.sheet.skills[s] >= 1) && p.build.choices['human:feat:skills'].length === 3
}))
await wizard.getByLabel('Character name').fill('Mira')
await pl.screenshot({ path: `${OUT}/pl-wizard.png` })
await wizard.getByRole('button', { name: 'Create' }).click()
await pl.waitForFunction(() => window.__store.characters.some((c) => c.name === 'Mira'), null, { timeout: 4000 }).catch(() => {})
const miraId = await pl.evaluate(() => window.__store.characters.find((c) => c.name === 'Mira')?.id)
check('the new character belongs to the player', await gm.evaluate((id) => window.__store.character(id)?.player_id === window.__store.players.find((p) => p.name === 'Aria')?.id, miraId))
await gm.waitForFunction((id) => [...window.__store.objects.values()].some((o) => o.props.represents === id), miraId, { timeout: 4000 }).catch(() => {})
check('its token appears on the map for the GM too', await gm.evaluate((id) => [...window.__store.objects.values()].some((o) => o.props.represents === id), miraId))
await pl.locator('.play').waitFor({ timeout: 3000 }).catch(() => {})
check('the sheet opens with the starting weapons as actions', (await pl.locator('.play .action', { hasText: 'Greatsword' }).count()) >= 1)
await pl.keyboard.press('Escape')

// GM tools, Party view: G opens the Table tab; Mira's row shows her AC and follows her hit points.
await gm.locator('.topbar').click({ position: { x: 5, y: 5 }, timeout: 3000 }).catch(() => {})
await gm.keyboard.press('g')
const miraRow = gm.locator(`[data-testid="party-rows"] li[data-character="${miraId}"]`)
await miraRow.waitFor({ timeout: 3000 }).catch(() => {})
const miraAc = await gm.evaluate((id) => window.__store.character(id)?.sheet?.ac, miraId)
check('G opens the Party view with the PC and its AC', (await miraRow.locator('[data-field="ac"]').textContent().catch(() => '')) === String(miraAc))
await gm.evaluate((id) => { const c = window.__store.character(id); window.__store.send({ type: 'char.update', id, patch: { sheet: { ...JSON.parse(JSON.stringify(c.sheet)), hp: { ...c.sheet.hp, current: 3 } } } }) }, miraId)
await miraRow.locator('.hp b.low').waitFor({ timeout: 3000 }).catch(() => {})
check('the Party row follows the hit points live', (await miraRow.locator('.hp b').textContent().catch(() => '')) === '3')
await gm.screenshot({ path: `${OUT}/gm-party.png` })
await gm.locator('.views button', { hasText: 'Checklist' }).click()
await gm.getByTestId('checklist').waitFor({ timeout: 3000 }).catch(() => {})
check('the GM checklist ticks steps from the game state', await gm.evaluate(() => ['page', 'players', 'characters'].every((s) => document.querySelector(`[data-step="${s}"]`)?.classList.contains('done'))))
await gm.screenshot({ path: `${OUT}/gm-checklist.png` })
await gm.locator('.views button', { hasText: 'Party' }).click()

// Shortcuts (?), command palette (Ctrl+K), credits, one-row sidebar.
check('the sidebar tabs fit on one row', await gm.evaluate(() => document.querySelector('.sidebar .tabs').getBoundingClientRect().height < 60))
await gm.locator('.topbar').click({ position: { x: 5, y: 5 }, timeout: 3000 }).catch(() => {})
await gm.keyboard.press('Shift+Slash')
const keysDialog = gm.getByRole('dialog', { name: 'Keyboard shortcuts' })
await keysDialog.waitFor({ timeout: 3000 }).catch(() => {})
check('? lists the shortcuts, GM ones included', (await keysDialog.textContent().catch(() => ''))?.includes('Shift+G'))
await gm.keyboard.press('Escape')
await pl.evaluate(() => { window.__store.openCharacterId = null })
await pl.locator('.topbar').click({ position: { x: 5, y: 5 }, timeout: 3000 }).catch(() => {})
await pl.keyboard.press('Shift+Slash')
const plKeys = pl.getByRole('dialog', { name: 'Keyboard shortcuts' })
await plKeys.waitFor({ timeout: 3000 }).catch(() => {})
check('players do not see GM shortcuts', (await plKeys.count()) === 1 && !(await plKeys.textContent())?.includes('Shift+G'))
await pl.keyboard.press('Escape')
await gm.keyboard.press('Control+k')
await gm.getByLabel('Command', { exact: true }).fill('ruler')
await gm.keyboard.press('Enter')
check('Ctrl+K runs a command by name', await gm.evaluate(() => window.__store.tool === 'ruler'))
await gm.evaluate(() => { window.__store.tool = 'select' })
const rollsBefore = await gm.evaluate(() => window.__store.chat.length)
await gm.keyboard.press('Control+k')
await gm.getByLabel('Command', { exact: true }).fill('1d20+2')
await gm.keyboard.press('Enter')
await gm.waitForFunction((n) => window.__store.chat.length > n, rollsBefore, { timeout: 3000 }).catch(() => {})
check('Ctrl+K rolls dice from anywhere', await gm.evaluate((n) => window.__store.chat.length > n, rollsBefore))
await gm.getByRole('button', { name: 'Settings', exact: true }).click()
await gm.getByRole('tab', { name: 'My Settings' }).click()
await gm.getByRole('button', { name: 'Credits & licences' }).click()
check('Credits show the SRD 5.2 CC-BY attribution', (await gm.getByTestId('srd-attribution').textContent().catch(() => ''))?.includes('creativecommons.org/licenses/by/4.0'))
await gm.keyboard.press('Escape')

// Roll requests: the GM asks Mira's token for Stealth; the player rolls it from the tray.
const miraToken = await gm.evaluate((id) => [...window.__store.objects.values()].find((o) => o.props.represents === id)?.id, miraId)
await gm.evaluate((t) => { window.__store.rollRequestFor = [t] }, miraToken)
const req = gm.getByRole('dialog', { name: 'Request roll' })
await req.getByLabel('Roll').fill('stea')
await req.getByLabel('DC').fill('5')
await req.getByRole('button', { name: 'Public' }).click()
await gm.evaluate((t) => window.__store.setSelection([t]), miraToken)
await gm.keyboard.press('Delete')
await gm.waitForTimeout(300)
check('Delete inside a dialog does not delete the selected token', await gm.evaluate((t) => window.__store.objects.has(t), miraToken))
await req.getByRole('button', { name: /Ask Stealth/ }).click()
const chip = pl.locator('.tray .prompt', { hasText: 'Stealth' })
await chip.waitFor({ timeout: 3000 }).catch(() => {})
check('a requested check reaches the player tray', (await chip.count()) === 1, String(await chip.count()))
await pl.evaluate(() => { window.__store.openCharacterId = null })
await pl.locator('.topbar').click({ position: { x: 5, y: 5 }, timeout: 3000 }).catch(() => {})
await pl.keyboard.press('Enter')
const checkDone = await gm.waitForFunction(() => { const c = window.__store.chat.findLast((m) => m.roll?.card?.kind === 'check')?.roll.card; return !!c && c.rows[0].outcome !== 'pending' }, null, { timeout: 3000 }).then(() => true, () => false)
check('Enter rolls it and the GM card gets the result', checkDone)
await gm.evaluate((t) => window.__store.requestCheck([t], 'skill', 'insight', 10, 'blind'), miraToken)
await gm.waitForFunction(() => window.__store.chat.findLast((m) => m.roll?.card?.kind === 'check')?.roll.card.check.mode === 'blind', null, { timeout: 3000 }).catch(() => {})
check('a blind check never reaches the player', await pl.evaluate(() => !window.__store.chat.some((m) => m.roll?.card?.check?.mode === 'blind')))

// Awards: XP advancement gates Level up; the GM's award unlocks it.
await pl.evaluate(() => window.__store.send({ type: 'party.award', character_ids: ['x'], xp: 1 }))
await pl.locator('.toast.error').first().waitFor({ timeout: 3000 }).catch(() => {})
check('a server error shows as an error toast', (await pl.locator('.toast.error').count()) >= 1)
await gm.evaluate(() => window.__store.send({ type: 'game.options', patch: { advancement: 'xp' } }))
await gm.evaluate((id) => { window.__store.awardFor = { characterIds: [id], xp: 300 } }, miraId)
const award = gm.getByRole('dialog', { name: 'Award' })
await award.getByLabel('gp').fill('10')
await award.getByRole('button', { name: 'Award', exact: true }).click()
await pl.waitForFunction((id) => window.__store.character(id)?.sheet?.xp === 300, miraId, { timeout: 3000 }).catch(() => {})
check('an award gives XP and coins to the character', await pl.evaluate((id) => { const sh = window.__store.character(id)?.sheet; return sh?.xp === 300 && sh.currency.gp >= 10 }, miraId))
await gm.evaluate(() => window.__store.send({ type: 'game.options', patch: { advancement: 'free' } }))

// 60b. Level up (B13–B17): one panel with the new level's choices, then the hit die it gave.
await gm.evaluate((id) => { window.__store.openCharacterId = id }, miraId)
const miraSheet = gm.getByRole('dialog', { name: 'Character' })
await miraSheet.locator('header').getByRole('button', { name: 'Level up' }).click()
const levelPanel = miraSheet.getByTestId('level-up')
await levelPanel.getByRole('button', { name: 'Level up' }).click({ timeout: 4000 }).catch(() => {})
const levelResult = levelPanel.getByTestId('level-result')
await levelResult.waitFor({ timeout: 4000 }).catch(() => {})
check('level up shows the hit die and the HP gained', /Hit die d10: average 6/.test((await levelResult.textContent().catch(() => '')) ?? ''))
check('…and the character is level 2', await gm.evaluate((id) => window.__store.character(id)?.sheet?.level === 2, miraId))
await levelPanel.getByRole('button', { name: 'Close' }).click()
// 60d. Built sheet in Edit mode (B04): computed fields are locked, AC can be set by hand.
await miraSheet.getByRole('button', { name: 'Edit mode' }).click()
await miraSheet.getByTestId('built-note').waitFor({ timeout: 3000 }).catch(() => {})
check('a built sheet locks its computed scores', await miraSheet.getByLabel('Strength score').isDisabled().catch(() => false))
await miraSheet.getByLabel('AC set by hand').fill('19')
await miraSheet.getByLabel('AC set by hand').press('Tab')
await gm.waitForFunction((id) => window.__store.character(id)?.sheet?.ac === 19, miraId, { timeout: 3000 }).catch(() => {})
check('AC set by hand replaces the armor AC', await gm.evaluate((id) => window.__store.character(id)?.sheet?.ac === 19, miraId))
await miraSheet.getByLabel('AC set by hand').fill('')
await miraSheet.getByLabel('AC set by hand').press('Tab')
await gm.waitForFunction((id) => window.__store.character(id)?.sheet?.overrides?.ac === null, miraId, { timeout: 3000 }).catch(() => {})
check('…and emptied it is computed again', await gm.evaluate((id) => { const sh = window.__store.character(id)?.sheet; return sh?.overrides?.ac === null && sh.ac !== 19 }, miraId))
await miraSheet.getByRole('button', { name: 'Edit mode' }).click()
// 60g. Actions (B72): ⓘ says what an attack does, ✎ changes a weapon's attack and it stays.
const weaponAttack = await gm.evaluate((id) => window.__store.character(id)?.sheet?.attacks.find((a) => a.source && a.source !== 'unarmed')?.id ?? null, miraId)
check('Mira has a weapon attack', !!weaponAttack)
const weaponName = await gm.evaluate(([id, a]) => window.__store.character(id).sheet.attacks.find((x) => x.id === a).name, [miraId, weaponAttack])
await miraSheet.getByRole('button', { name: `What ${weaponName} does` }).first().click()
check('ⓘ describes the attack', /to hit/.test((await miraSheet.getByTestId('attack-about').first().textContent().catch(() => '')) ?? ''))
await miraSheet.getByRole('button', { name: `Edit ${weaponName}` }).first().click()
const atkEdit = miraSheet.getByTestId('attack-edit')
await atkEdit.getByLabel('Damage', { exact: true }).fill('1d12')
await atkEdit.getByLabel('Damage', { exact: true }).press('Tab')
await gm.waitForFunction(([id, a]) => window.__store.character(id)?.sheet?.attacks.find((x) => x.id === a)?.damage === '1d12', [miraId, weaponAttack], { timeout: 3000 }).catch(() => {})
check('a weapon attack takes the damage typed by hand', await gm.evaluate(([id, a]) => window.__store.character(id).sheet.overrides.attacks?.[a]?.damage === '1d12', [miraId, weaponAttack]))
await atkEdit.getByRole('button', { name: /Back to the weapon/ }).click()
await gm.waitForFunction(([id, a]) => !window.__store.character(id)?.sheet?.overrides.attacks?.[a], [miraId, weaponAttack], { timeout: 3000 }).catch(() => {})
check('…and goes back to the weapon', await gm.evaluate(([id, a]) => window.__store.character(id).sheet.attacks.find((x) => x.id === a).damage !== '1d12', [miraId, weaponAttack]))
// Features (B75): a custom feature written on the sheet, a homebrew feat made and given.
await miraSheet.locator('nav.tabs').getByRole('button', { name: 'Features' }).click()
await miraSheet.getByRole('button', { name: '＋ Custom feature' }).click()
const featEdit = miraSheet.getByTestId('feature-edit')
await featEdit.getByLabel('Name').fill('Moon blessing')
await featEdit.getByLabel('Name').press('Tab')
await gm.waitForFunction((id) => window.__store.character(id)?.sheet?.features.some((f) => f.name === 'Moon blessing' && f.source === 'custom'), miraId, { timeout: 3000 }).catch(() => {})
check('a custom feature is written on the sheet', await gm.evaluate((id) => window.__store.character(id).sheet.features.some((f) => f.name === 'Moon blessing'), miraId))
await miraSheet.getByRole('button', { name: '＋ New feat' }).click()
const featForm = miraSheet.getByTestId('feat-form')
await featForm.getByLabel('Name').fill('Lucky Charm')
await featForm.getByRole('button', { name: 'Create and give' }).click()
await gm.waitForFunction((id) => window.__store.character(id)?.sheet?.features.some((f) => f.name === 'Lucky Charm' && f.source === 'granted'), miraId, { timeout: 4000 }).catch(() => {})
check('a new feat is made and given from the sheet', await gm.evaluate((id) => window.__store.character(id).sheet.features.some((f) => f.name === 'Lucky Charm' && f.source === 'granted'), miraId))
await gm.keyboard.press('Escape')
// 60h. Sheets typed by hand (B73): the journal makes a monster with its sheet, in Edit mode.
await gm.evaluate(() => { window.__store.openCharacterId = null })
await gm.getByRole('button', { name: 'Journal' }).click()
await gm.getByTestId('new-monster').click()
const monsterSheet = gm.getByRole('dialog', { name: 'Character' })
await monsterSheet.waitFor({ timeout: 3000 }).catch(() => {})
await gm.waitForFunction(() => window.__store.characters.some((c) => c.name === 'New monster' && c.sheet?.kind === 'npc'), null, { timeout: 3000 }).catch(() => {})
check('+ Monster makes an NPC sheet directly', await gm.evaluate(() => window.__store.characters.some((c) => c.name === 'New monster' && c.sheet?.kind === 'npc')))
check('…opened in Edit mode', (await monsterSheet.getByRole('button', { name: 'Edit mode' }).getAttribute('aria-pressed').catch(() => null)) === 'true')
await gm.keyboard.press('Escape')

// Encounter builder: two goblin warriors fill the budget bar, are placed hidden, then revealed.
await gm.getByRole('button', { name: 'Table', exact: true }).click()
await gm.locator('.views button', { hasText: 'Encounter' }).click()
await gm.getByLabel('Search monsters').fill('goblin warrior')
await gm.getByLabel('Search monsters').press('Enter')
const gobResult = gm.locator('.results button', { hasText: 'Goblin Warrior' }).first()
await gobResult.waitFor({ timeout: 3000 }).catch(() => {})
await gobResult.click()
await gobResult.click()
check('two goblin warriors make 100 XP', (await gm.getByTestId('encounter-xp').textContent().catch(() => '')) === '100')
await gm.getByRole('button', { name: '📍 Place' }).click()
await gm.evaluate(() => window.__store.placeEncounterAt(420, 420))
const gobsOnMap = (page) => page.evaluate(() => [...window.__store.objects.values()].filter((o) => o.props.encounter).length)
await gm.waitForFunction(() => [...window.__store.objects.values()].filter((o) => o.props.encounter).length === 2, null, { timeout: 4000 }).catch(() => {})
check('placing puts the group on the GM layer, unseen by the player', (await gobsOnMap(gm)) === 2 && (await gobsOnMap(pl)) === 0)
await gm.getByRole('button', { name: /Reveal 2/ }).click()
await pl.waitForFunction(() => [...window.__store.objects.values()].filter((o) => o.props.encounter).length === 2, null, { timeout: 8000 }).catch(() => {})
await gm.waitForFunction(() => window.__store.game.turn_order.length >= 3, null, { timeout: 4000 }).catch(() => {})
check('Reveal shows them to the player and starts combat', (await gobsOnMap(pl)) === 2 && await gm.evaluate(() => window.__store.game.turn_order.length >= 3))
check('players never receive the saved encounters', await pl.evaluate(() => window.__store.game.settings.encounters === undefined))
await gm.getByRole('button', { name: 'Delete encounter' }).click()
const confirmBox = gm.getByRole('dialog', { name: 'Confirm' })
await confirmBox.waitFor({ timeout: 3000 }).catch(() => {})
check('deleting asks with a styled confirm, not the browser one', (await confirmBox.count()) === 1)
await gm.keyboard.press('Escape')
await confirmBox.waitFor({ state: 'detached', timeout: 3000 }).catch(() => {})
check('Escape cancels it and the encounter stays', (await confirmBox.count()) === 0 && await gm.evaluate(() => (window.__store.game.settings.encounters ?? []).length === 1))
await gm.screenshot({ path: `${OUT}/gm-encounter.png` })
await gm.evaluate(() => window.__store.send({ type: 'combat.end' }))

// Handouts: shared with the player by id, read from the journal, gone when unshared.
const handoutId = await gm.evaluate(() => (window.__store.openHandoutId = window.__store.createHandout({ name: 'Old letter', text: 'Meet me at the mill.', gm_notes: 'secret' })))
await gm.getByRole('dialog', { name: 'Handout' }).waitFor({ timeout: 3000 }).catch(() => {})
await gm.getByRole('dialog', { name: 'Handout' }).getByRole('button', { name: 'Aria' }).click()
await pl.evaluate(() => { window.__store.openCharacterId = null })
await pl.getByRole('button', { name: 'Journal' }).click()
const plHandout = pl.locator(`[data-testid="shared-handouts"] [data-handout="${handoutId}"]`)
await plHandout.waitFor({ timeout: 4000 }).catch(() => {})
check('a shared handout appears in the player journal', (await plHandout.count()) === 1)
check('…without the GM notes', await pl.evaluate((id) => window.__store.handouts.find((h) => h.id === id)?.gm_notes === undefined, handoutId))
await plHandout.click()
check('the player reads its text', (await pl.getByRole('dialog', { name: 'Handout' }).textContent().catch(() => ''))?.includes('Meet me at the mill.'))
await pl.keyboard.press('Escape')
await gm.getByRole('dialog', { name: 'Handout' }).getByRole('button', { name: 'Aria' }).click()
await pl.waitForFunction((id) => !window.__store.handouts.some((h) => h.id === id), handoutId, { timeout: 3000 }).catch(() => {})
check('unsharing removes it from the player', await pl.evaluate((id) => !window.__store.handouts.some((h) => h.id === id), handoutId))
await gm.keyboard.press('Escape')

// Show to players: a lightbox for the player, closed by the GM for everyone.
await gm.evaluate((id) => window.__store.showToPlayers({ handoutId: id }), handoutId)
const shown = pl.getByRole('dialog', { name: 'Shown by the GM' })
await shown.waitFor({ timeout: 3000 }).catch(() => {})
check('the player sees what the GM shows', (await shown.textContent().catch(() => ''))?.includes('Meet me at the mill.'))
await gm.getByRole('button', { name: 'Close for all' }).click()
await shown.waitFor({ state: 'detached', timeout: 3000 }).catch(() => {})
check('Close for all closes it for the player', (await shown.count()) === 0)

// Pause: the player sees it and cannot move tokens.
await gm.keyboard.press('Control+Shift+P')
const cover = pl.getByRole('status', { name: 'Game paused' })
await cover.waitFor({ timeout: 3000 }).catch(() => {})
check('Ctrl+Shift+P pauses the game for the player', (await cover.count()) === 1)
await gm.getByRole('button', { name: 'Resume' }).first().click()
await cover.waitFor({ state: 'detached', timeout: 3000 }).catch(() => {})
check('Resume lifts the pause', (await cover.count()) === 0)

// 60j. Milestones (B65): one granted level, taken; then nothing more is offered.
await gm.evaluate(() => { window.__store.openHandoutId = null; window.__store.openCharacterId = null })
await gm.evaluate(() => window.__store.send({ type: 'game.options', patch: { advancement: 'milestone' } }))
await gm.evaluate((id) => window.__store.send({ type: 'party.award', character_ids: [id], levels: 1 }), miraId)
await pl.waitForFunction((id) => window.__store.character(id)?.sheet?.levels_granted === 1, miraId, { timeout: 3000 }).catch(() => {})
await gm.keyboard.press('Alt+5')
await gm.locator('.gm .views').getByRole('button', { name: 'Party' }).click({ timeout: 3000 }).catch(() => {})
const xpCell = gm.locator('.gm .xp').first()
await xpCell.waitFor({ timeout: 3000 }).catch(() => {})
check('the Party view counts granted levels, not XP', (await gm.locator('.gm .xp').allTextContents()).some((x) => x.includes('1 level to take')), (await gm.locator('.gm .xp').allTextContents()).join('|'))
await pl.evaluate((id) => { window.__store.openCharacterId = id }, miraId)
const plMira = pl.getByRole('dialog', { name: 'Character' })
await plMira.locator('header').getByRole('button', { name: 'Level up' }).click({ timeout: 4000 })
const plLevel = plMira.getByTestId('level-up')
await plLevel.getByRole('button', { name: 'Level up' }).click({ timeout: 4000 })
await plLevel.getByTestId('level-result').waitFor({ timeout: 4000 }).catch(() => {})
check('the granted level is taken and no other is offered', (await plLevel.getByTestId('level-result').count()) === 1 && (await plLevel.getByRole('button', { name: 'Another level' }).count()) === 0)
await plLevel.getByRole('button', { name: 'Close' }).click()
check('Level up is off until the next milestone', await plMira.locator('header').getByRole('button', { name: 'Level up' }).isDisabled())
await pl.evaluate((id) => { window.__store.toasts = []; return window.__store.levelUp(id, window.__store.character(id).sheet.build.classes[0].key, 'average', {}).catch(() => {}) }, miraId)
check('a refused level up shows one toast', await pl.evaluate(() => window.__store.toasts.length === 1 && window.__store.toasts[0].count === 1))
await pl.evaluate(() => { window.__store.openCharacterId = null })
await gm.evaluate(() => window.__store.send({ type: 'game.options', patch: { advancement: 'free' } }))

// 60l. Cunning Strike (stage 18a): a hit offers it, and it costs a die of Sneak Attack.
await gm.evaluate((ariaId) => {
  const s = window.__store
  const base = { abilities: { str: 10, dex: 16, con: 12, int: 10, wis: 10, cha: 10 } }
  s.send({ type: 'char.create', id: 'cs-rogue', character: { name: 'Vex', player_id: ariaId, sheet: { kind: 'pc', ...base, hp: { current: 30, max: 30, temp: 0 },
    attacks: [{ id: 'rap', name: 'Fine Rapier', ability: 'none', to_hit: 30, damage: '4', damage_type: 'piercing', add_modifier: false, tags: ['weapon', 'melee', 'finesse'] }],
    features: [
      { id: 'sneak', name: 'Sneak Attack', passive: { name: 'Sneak Attack', modifiers: [{ kind: 'damage_dice', dice: '3d6', filter: { rolls: ['attack'] }, once: 'turn' }] } },
      { id: 'trip', name: 'Trip them', use: { kind: 'save', on: 'hit', cost: 'other', target: 'creature', save: 'dex', dc: 30, group: 'cunning', trade: { source: 'Sneak Attack', dice: 1 }, effects: [{ to: 'targets', effect: { name: 'Tripped', statuses: ['prone'] } }] } },
    ] } } })
  s.send({ type: 'char.create', id: 'cs-gob', character: { name: 'Cunning Goblin', sheet: { kind: 'npc', ...base, ac: 5, hp: { current: 90, max: 90, temp: 0 } } } })
}, ariaId)
await gm.waitForFunction(() => window.__store.characters.some((c) => c.id === 'cs-gob'), null, { timeout: 3000 }).catch(() => {})
await gm.evaluate((ariaId) => {
  const s = window.__store
  const t = (id, x, props) => ({ id, page_id: s.page.id, kind: 'token', layer: 'objects', x, y: 2205, width: 70, height: 70, rotation: 0, props })
  s.createObjects([t('cs-r', 1505, { name: 'Vex', represents: 'cs-rogue', controlled_by: [ariaId] }), t('cs-g', 1575, { name: 'Cunning Goblin', represents: 'cs-gob' })])
}, ariaId)
await pl.waitForFunction(() => window.__store.objects.has('cs-g'), null, { timeout: 4000 }).catch(() => {})
await pl.evaluate(() => window.__store.send({ type: 'combat.act', actor_id: 'cs-r', action: { kind: 'attack', id: 'rap' }, targets: [{ id: 'cs-g' }] }))
const csRow = () => gm.evaluate(() => window.__store.chat.findLast((m) => m.roll?.card?.action === 'Fine Rapier')?.roll.card.rows[0])
await gm.waitForFunction(() => window.__store.chat.some((m) => m.roll?.card?.action === 'Fine Rapier'), null, { timeout: 4000 }).catch(() => {})
// A natural 1 misses: the GM turns it into a hit.
if ((await csRow())?.outcome.includes('miss')) await gm.evaluate(() => window.__store.send({ type: 'combat.override', card_id: window.__store.chat.findLast((m) => m.roll?.card?.action === 'Fine Rapier').id, target_id: 'cs-g', flip: true }))
await pl.keyboard.press('Alt+1')
const cunning = pl.locator('.card', { hasText: 'Fine Rapier' }).last().getByRole('button', { name: 'Trip them' })
await cunning.waitFor({ timeout: 4000 }).catch(() => {})
check('a hit offers the Cunning Strike to the player', (await cunning.count()) === 1)
const sneakBefore = (await csRow())?.damage.at(-1)?.formula
await cunning.click({ timeout: 3000 }).catch(() => {})
await gm.waitForFunction(() => window.__store.objects.get('cs-g')?.props.statuses?.includes('prone'), null, { timeout: 4000 }).catch(() => {})
const sneakAfter = await csRow()
check('it knocks the goblin prone and costs dice of Sneak Attack', parseInt(sneakAfter?.damage.at(-1)?.formula) < parseInt(sneakBefore) && (await gm.evaluate(() => window.__store.objects.get('cs-g').props.statuses?.includes('prone'))), `${sneakBefore} -> ${JSON.stringify(sneakAfter)}`)
check('…and is not offered twice on the same hit', (await cunning.count()) === 0)
await pl.screenshot({ path: `${OUT}/pl-cunning-strike.png` })

// 60k. Handout links and the previous turn (B66).
await gm.evaluate(([h, id]) => window.__store.updateHandout(h, { text: `Ask [${window.__store.character(id).name}] about it.`, shared_with: ['all'] }), [handoutId, miraId])
await pl.waitForFunction((h) => window.__store.handouts.find((x) => x.id === h)?.text.startsWith('Ask ['), handoutId, { timeout: 3000 }).catch(() => {})
await pl.evaluate((h) => { window.__store.openHandoutId = h }, handoutId)
await pl.getByRole('dialog', { name: 'Handout' }).locator('button.link').click({ timeout: 3000 }).catch(() => {})
check('a [Name] in a handout opens the character', await pl.evaluate((id) => window.__store.openCharacterId === id, miraId))
await pl.evaluate(() => { window.__store.openCharacterId = null; window.__store.openHandoutId = null })
await gm.evaluate(() => window.__store.send({ type: 'turn.set', round: 1, order: [{ id: 'x1', name: 'First', value: '9' }, { id: 'x2', name: 'Second', value: '1' }] }))
await gm.waitForFunction(() => window.__store.game.turn_order[0]?.id === 'x1', null, { timeout: 3000 }).catch(() => {})
await gm.evaluate(() => window.__store.send({ type: 'turn.next' }))
await gm.waitForFunction(() => window.__store.game.turn_order[0]?.id === 'x2', null, { timeout: 3000 }).catch(() => {})
await gm.evaluate((id) => { window.__store.awardFor = { characterIds: [id], xp: 300 } }, miraId)
const award2 = gm.getByRole('dialog', { name: 'Award' })
await award2.getByLabel('Item', { exact: true }).fill('Torch')
const topBefore = (await award2.boundingBox())?.y
await award2.getByRole('button', { name: '+ Custom' }).click()
await award2.getByRole('button', { name: '+ Custom' }).click()
check('adding items does not move the Award window', topBefore !== undefined && (await award2.boundingBox())?.y === topBefore)
await gm.screenshot({ path: `${OUT}/award.png` })
await gm.keyboard.press('Escape')
await gm.locator('.ribbon').getByRole('button', { name: 'Previous turn' }).click({ timeout: 3000 }).catch(() => {})
check('the GM goes back to the previous turn', await gm.waitForFunction(() => window.__store.game.turn_order[0]?.id === 'x1', null, { timeout: 3000 }).then(() => true, () => false))
await gm.evaluate(() => window.__store.send({ type: 'turn.set', order: [], round: 0 }))

// Join screen: the same browser offers "Continue as", and offline players can be rejoined.
const again = await pl.context().newPage()
await again.goto(BASE)
const cont = again.getByRole('button', { name: /Continue as/ })
await cont.waitFor({ timeout: 4000 }).catch(() => {})
check('the join screen offers Continue as the last identity', (await cont.textContent().catch(() => ''))?.includes('Aria'))
check('the players list for rejoining comes from the server', await again.evaluate(async () => (await (await fetch('/api/players')).json()).some((p) => p.name === 'Master')))
await again.close()

// Accounts: sign in from the lobby, create a game, invite a second user.
const root = BASE.replace(/game\/1$/, '')
const lobby = async (name) => {
  const page = await (await browser.newContext({ viewport: { width: 1400, height: 850 }, locale: 'en-US' })).newPage()
  page.on('pageerror', (e) => errors.push(`${name}: ${e.message}`))
  await page.goto(root)
  await page.getByLabel('Development sign-in name').fill(name)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await page.getByText(`Signed in as ${name}`).waitFor({ timeout: 4000 })
  return page
}
const owner = await lobby('Owner')
await owner.getByLabel('New game name').fill('Crypt')
await owner.getByRole('button', { name: 'Create game' }).click()
await owner.waitForFunction(() => window.__store?.me?.is_gm && window.__store?.page, null, { timeout: 8000 })
const gameUrl = owner.url()
check('creating a game opens it with the owner as GM', /\/game\/\d+$/.test(gameUrl))
const code = await owner.evaluate(async () => {
  const token = sessionStorage.getItem('frolls.token')
  const games = await (await fetch('/api/games', { headers: { Authorization: `Bearer ${token}` } })).json()
  return games.find((g) => g.name === 'Crypt').invite_code
})
const guest = await lobby('Guest')
await guest.goto(`${root}join/${code}`)
await guest.getByRole('button', { name: 'Join Crypt' }).click()
await guest.waitForFunction(() => window.__store?.me && window.__store?.page, null, { timeout: 8000 })
check('an invited user joins as a player with their account name', await guest.evaluate(() => window.__store.me.name === 'Guest' && !window.__store.me.is_gm))
check('the invite lands in the same game', guest.url() === gameUrl)
const stranger = await lobby('Stranger')
await stranger.goto(gameUrl)
check('a user without an invite is kept out', await stranger.getByText(/not in this game/).waitFor({ timeout: 4000 }).then(() => true, () => false))
await owner.goto(root)
await owner.getByTitle('Rename the game').click()
await owner.getByRole('dialog').locator('input').fill('Crypt of Ash')
await owner.getByRole('button', { name: 'Rename' }).click()
check('the owner renames a game from the lobby', await owner.getByRole('link', { name: 'Crypt of Ash' }).waitFor({ timeout: 4000 }).then(() => true, () => false))
await owner.getByTitle('Archive the game').click()
await owner.getByRole('button', { name: 'Archive', exact: true }).click()
await owner.getByText('Archived (1)').waitFor({ timeout: 4000 }).catch(() => {})
check('an archived game moves to the archive and its invite stops working', (await owner.getByText('Archived (1)').count()) === 1 && (await owner.evaluate(async (c) => (await fetch(`/api/invite/${c}`)).status, code)) === 410)
for (const p of [owner, guest, stranger]) await p.context().close()

} catch (e) {
  results.push(`FAIL aborted: ${e.message.split('\n')[0]}`)
} finally {
  await gm?.screenshot({ path: `${OUT}/gm-final.png` })
  await pl?.screenshot({ path: `${OUT}/pl-final.png` })
  await browser.close()
  stopServers()
  report()
}
