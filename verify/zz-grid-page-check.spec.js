import { test, expect } from '../fixtures/test.js'

// A page check for perf/grid-list-walks, not part of the branch: one stack opened and closed with the mouse and with the
// keyboard, the viewer with a star and a heart, a captions event, and what the console says. PAGE_ARM is `branch` or
// `develop`: what a person sees must hold on both, the number of requests only on the branch.
const ARM = process.env.PAGE_ARM
const say = (what, value) => console.log(`Tests page ${ARM} | ${what}: ${JSON.stringify(value)}`)

test('a stack, the viewer and new captions in the real page', async ({ page, grid, lightbox, apiContext }) => {
  test.setTimeout(240_000)
  const noise = []
  page.on('console', (m) => ['error', 'warning'].includes(m.type()) && noise.push(`${m.type()}: ${m.text()}`))
  page.on('pageerror', (e) => noise.push(`pageerror: ${e.stack || e}`))
  const asked = []
  const ids = [] // how many cards each thumbnail request asked for
  page.on('request', (q) => new URL(q.url()).pathname.endsWith('/pictures/thumbnails') && ids.push(q.postDataJSON()?.ids?.length))
  page.on('request', (r) => asked.push(`${r.method()} ${new URL(r.url()).pathname.replace('/api/v1', '').replace(/\d+/g, '#')}`))
  const json = async (res) => { expect(res.ok(), await res.text()).toBe(true); return res.json() }
  const api = { get: async (u, o) => json(await apiContext.get('/api/v1' + u, o)), post: async (u, data) => json(await apiContext.post('/api/v1' + u, { data })) }
  const order = () => page.locator('.image-card[data-picture-id]').evaluateAll((l) => l.map((c) => Number(c.dataset.pictureId)))
  const chips = async (ids) => { for (const [i, id] of ids.entries()) await expect(grid.card(id).locator('.stack-order-place')).toHaveText(`${i + 1} of ${ids.length}`) }
  const cursor = (id) => expect(page.locator('.image-card-cursor')).toHaveAttribute('data-picture-id', String(id))
  // Ids differ from run to run, so the log names a picture by its place in the stack.
  const names = new Map()
  const name = (id) => names.get(Number(id)) ?? (id == null ? null : `other ${id}`)
  const state = () => page.evaluate(() => {
    const el = document.activeElement
    const id = (one) => one?.closest('[data-picture-id]')?.dataset.pictureId ?? null
    return {
      focus: { on: `${el?.tagName.toLowerCase()}.${el?.classList[0] ?? ''}`, picture: id(el) },
      cursor: id(document.querySelector('.image-card-cursor')),
      selected: [...document.querySelectorAll('.image-card[aria-selected="true"]')].map(id),
    }
  })
  const sayState = async (after) => {
    const s = await state()
    say(`after ${after}`, { focus: `${s.focus.on} ${name(s.focus.picture)}`, cursor: name(s.cursor), selected: s.selected.map(name) })
  }
  // The test server renews thumbnails in the background; count only once the page asks for nothing by itself.
  const quiet = async () => {
    for (let i = 0; i < 30; i++) {
      const was = asked.length
      await page.waitForTimeout(3000)
      if (asked.length === was) return true
    }
    return false
  }

  await grid.goto()
  await expect(page.locator('.thumbnail-img').nth(20)).toBeVisible({ timeout: 15_000 })
  const loose = new Set((await api.get('/pictures', { params: { fields: 'grid', project_id: 'UNASSIGNED', limit: 1000 } })).filter((p) => p.stack_id == null).map((p) => p.id))
  const inSets = new Set(Object.values(await api.post('/picture_sets/membership', { picture_ids: await order() })).flat())
  const mine = (await order()).filter((id) => loose.has(id) && !inSets.has(id)).slice(0, 4)
  expect(mine).toHaveLength(4)
  const stack = (await api.post('/stacks', { picture_ids: mine })).id
  const members = async () => (await api.get(`/stacks/${stack}/pictures`)).map((p) => p.id)
  const [m0, m1, m2, m3] = await members()
  ;[m0, m1, m2, m3].forEach((id, i) => names.set(id, `m${i}`))
  try {
    // Mouse: open. Each card knows its new place: the arrow, a selection with Shift and a move inside the stack follow.
    await grid.goto()
    const closed = await order()
    const badge = grid.card(m0).getByTestId('stack-badge')
    await badge.click()
    await chips([m0, m1, m2, m3])
    const at = (await order()).indexOf(m0)
    expect((await order()).slice(at, at + 4)).toEqual([m0, m1, m2, m3])
    say('opened with the mouse, order', (await order()).slice(at, at + 4).map(name))
    await grid.card(m0).locator('.thumbnail-card').click()
    await sayState('a click on the cover')
    await page.keyboard.press('ArrowRight')
    await cursor(m1)
    await sayState('ArrowRight')
    await page.keyboard.press('Shift+ArrowRight')
    await sayState('Shift+ArrowRight')
    await page.keyboard.press('Shift+ArrowRight')
    await expect(grid.selectionCountLabel).toHaveText('3 selected')
    await sayState('Shift+ArrowRight again')
    await page.keyboard.press('Escape')
    await sayState('Escape')
    await grid.card(m1).locator('.thumbnail-card').click()
    await page.keyboard.press('Control+ArrowRight')
    await chips([m0, m2, m1, m3])
    await expect.poll(members).toEqual([m0, m2, m1, m3])
    say('after Ctrl+ArrowRight on m1, stored order', (await members()).map(name))
    await sayState('Ctrl+ArrowRight')
    await page.keyboard.press('Escape')
    // Mouse: close. The grid is as before.
    await badge.click()
    await expect(grid.card(m3)).toHaveCount(0)
    expect((await order()).slice(0, closed.length)).toEqual(closed.slice(0, (await order()).length))
    await sayState('closing with the mouse')
    // Keyboard: the badge is a button.
    await badge.focus()
    await page.keyboard.press('Enter')
    await chips([m0, m2, m1, m3])
    await sayState('opening with Enter')
    await badge.focus()
    await page.keyboard.press('Enter')
    await expect(grid.card(m3)).toHaveCount(0)
    await sayState('closing with Enter')

    // The viewer on a loose picture next to the stack: a star and a heart show at once in the filmstrip and the rail.
    const id = (await order()).find((x) => !mine.includes(x) && loose.has(x))
    await api.post('/pictures/apply-scores', { scores: { [String(id)]: 0 }, only_unscored: false })
    await grid.goto()
    await lightbox.openFromGrid(grid.card(id).locator('.thumbnail-card'))
    const active = page.locator('.filmstrip-thumb--active')
    const shown = async (after) => say(`viewer after ${after}`, {
      filmstrip: (await active.locator('.filmstrip-rate').innerText()).trim(),
      heart: await active.locator('.filmstrip-fav--on').count(),
      railStars: await lightbox.filledStarCount(),
    })
    await shown('opening')
    await page.keyboard.press('4')
    await expect(active.locator('.filmstrip-rate')).toContainText('4')
    await expect.poll(() => lightbox.filledStarCount()).toBe(4)
    await shown('4')
    await page.keyboard.press('h')
    await expect(active.locator('.filmstrip-fav--on')).toHaveCount(1)
    await expect.poll(async () => (await api.get(`/pictures/${id}/metadata`)).score).toBe(4)
    await shown('h')
    // The filmstrip still holds the stars after a move to the next picture and back.
    await page.keyboard.press('ArrowRight')
    await expect(active.locator('.filmstrip-rate')).not.toContainText('4')
    await shown('ArrowRight')
    await page.keyboard.press('ArrowLeft')
    await expect(active.locator('.filmstrip-rate')).toContainText('4')
    await shown('ArrowLeft')
    await page.keyboard.press('h')
    await expect(active.locator('.filmstrip-fav--on')).toHaveCount(0)
    await page.keyboard.press('4') // the same star again takes the rating away
    await expect.poll(async () => (await api.get(`/pictures/${id}/metadata`)).score || 0).toBe(0)
    await shown('h and 4 again')
    await lightbox.close()

    // A caption run ends for the cards on screen: no picture is read on its own, the cards are asked for once.
    // (After a fresh load: a picture that the viewer showed keeps its caption in the list, and is read again on purpose.)
    await grid.goto()
    const still = await quiet()
    say('the page was quiet before the captions event', still)
    const from = asked.length, before = await order()
    const named = before.slice(0, 32)
    await api.post('/test-hooks/ws-event', { event_type: 'CHANGED_DESCRIPTIONS', picture_ids: named })
    await page.waitForTimeout(5000)
    const since = asked.slice(from)
    const count = (what) => since.filter((r) => r === what).length
    say(`requests after new captions for ${named.length} pictures`, since.reduce((n, r) => ({ ...n, [r]: (n[r] || 0) + 1 }), {}))
    say('order unchanged after new captions', JSON.stringify(await order()) === JSON.stringify(before))
    expect(await order()).toEqual(before)
    await expect(page.locator('.thumbnail-img').first()).toBeVisible()
    expect(named.length).toBeGreaterThan(20)
    if (ARM === 'branch') {
      expect(count('GET /pictures/#/metadata')).toBe(0)
      expect(count('POST /pictures/thumbnails')).toBe(1)
    }
    // Two pictures side by side: only these two are asked for.
    say('the page was quiet before the captions of two pictures', await quiet())
    ids.length = 0
    await api.post('/test-hooks/ws-event', { event_type: 'CHANGED_DESCRIPTIONS', picture_ids: before.slice(4, 6) })
    await page.waitForTimeout(3000)
    say('cards per thumbnail request after new captions for two pictures', ids)
    if (ARM === 'branch') expect(ids).toEqual([2])
  } finally {
    say('console errors and warnings', noise)
    await apiContext.delete(`/api/v1/stacks/${stack}/members`, { data: { picture_ids: await members() } })
  }
  // The test data has a person without a thumbnail. Both builds said so in run 52244826325.
  expect(noise.filter((m) => !/status of 404|Failed to fetch thumbnail for character/.test(m))).toEqual([])
})
