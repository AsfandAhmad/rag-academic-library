// The 3D scenes as most people get them: motion allowed, WebGL available.
import { test, expect, ask, field, themeButton } from './fixtures.js'
import { unreadableText } from './readable.js'

test.setTimeout(90_000)

test.beforeEach(async ({ page }) => {
  // Small test machines would otherwise be given the 2D version on purpose.
  await page.addInitScript(() => {
    Object.defineProperty(navigator, 'hardwareConcurrency', { get: () => 8 })
    Object.defineProperty(navigator, 'deviceMemory', { get: () => 8 })
  })
})

const in3d = (scene) => expect(scene).toHaveAttribute('data-render', '3d', { timeout: 40_000 })
const background = (page) => page.locator('.mk3d-background')
const ustad = (page) => page.locator('.ustad-figure .mk3d')
const dragon = (page) => page.locator('.home-dragon .mk3d')
// Elements in motion never become "stable", so they are cut out of a picture of the page.
const png = async (page, element) =>
  (await page.screenshot(element ? { clip: await element.boundingBox() } : {})).toString('base64')

/** Share of the screen's scenery (squares of 16px that nothing else touches) that differs between two screenshots. */
const sceneryChange = (page, before, after) => page.evaluate(async ([first, second]) => {
  const pixels = async (image) => {
    const bitmap = await createImageBitmap(await (await fetch(`data:image/png;base64,${image}`)).blob())
    const canvas = new OffscreenCanvas(bitmap.width, bitmap.height).getContext('2d')
    canvas.drawImage(bitmap, 0, 0)
    return canvas.getImageData(0, 0, bitmap.width, bitmap.height)
  }
  const [a, b] = [await pixels(first), await pixels(second)]
  const taken = [...document.querySelectorAll('body *')]
    .filter((el) => !el.closest('.scene-layer') && (el.matches('.panel, .temple > *, img, svg, canvas, button, a, [data-render]')))
    .map((el) => el.getBoundingClientRect()).filter((box) => box.width && box.height)
  let cells = 0
  let changed = 0
  for (let y = 0; y + 16 <= a.height; y += 16) {
    for (let x = 0; x + 16 <= a.width; x += 16) {
      if (taken.some((box) => box.left < x + 16 && box.right > x && box.top < y + 16 && box.bottom > y)) continue
      cells += 1
      let difference = 0
      for (let i = 0; i < 256; i++) {
        const at = ((y + (i >> 4)) * a.width + x + (i & 15)) * 4
        difference += Math.abs(a.data[at] - b.data[at]) + Math.abs(a.data[at + 1] - b.data[at + 1]) + Math.abs(a.data[at + 2] - b.data[at + 2])
      }
      if (difference / 256 > 6) changed += 1
    }
  }
  return { cells, share: changed / cells }
}, [before, after])

/** Share of pixels that differ between two pictures of the same element. */
const pictureChange = (page, before, after) => page.evaluate(async ([first, second]) => {
  const pixels = async (image) => {
    const bitmap = await createImageBitmap(await (await fetch(`data:image/png;base64,${image}`)).blob())
    const canvas = new OffscreenCanvas(bitmap.width, bitmap.height).getContext('2d')
    canvas.drawImage(bitmap, 0, 0)
    return canvas.getImageData(0, 0, bitmap.width, bitmap.height).data
  }
  const [a, b] = [await pixels(first), await pixels(second)]
  let changed = 0
  for (let i = 0; i < a.length; i += 4) if (Math.abs(a[i] - b[i]) + Math.abs(a[i + 1] - b[i + 1]) + Math.abs(a[i + 2] - b[i + 2]) > 24) changed += 1
  return changed / (a.length / 4)
}, [before, after])

for (const [look, theme] of [['night', 'dark'], ['day', 'light']]) {
  test.describe(look, () => {
    test.use({ theme })

    test(`the 3D background is what the reader sees: it follows the mouse (${look})`, async ({ page, api }) => {
      await page.goto('/login')
      await in3d(background(page))
      expect(api.privateCalls).toEqual([])
      const settle = () => page.waitForTimeout(3_000)
      await page.mouse.move(5, 400)
      await settle()
      const left = await page.screenshot()
      await page.waitForTimeout(1_000)
      const still = await page.screenshot()
      await page.mouse.move(1275, 400, { steps: 5 })
      await settle()
      const right = await page.screenshot()
      const [resting, moved] = [
        await sceneryChange(page, left.toString('base64'), still.toString('base64')),
        await sceneryChange(page, still.toString('base64'), right.toString('base64')),
      ]
      expect(moved.cells, 'squares of open scenery to compare').toBeGreaterThan(100)
      expect(moved.share, `with the mouse at rest ${resting.share.toFixed(3)} changed`).toBeGreaterThan(resting.share + 0.15)
    })
  })
}

test('switching to day changes the scenery', async ({ page, api }) => {
  await page.goto('/login')
  await in3d(background(page))
  expect(api.privateCalls).toEqual([])
  const night = await png(page)
  await themeButton(page).click()
  await page.waitForTimeout(3_000)
  await in3d(background(page))
  expect((await sceneryChange(page, night, await png(page))).share).toBeGreaterThan(0.5)
})

test('Ustad Kamil listens, thinks, speaks and rests around an answer', async ({ page, signedIn: api }) => {
  api.override['POST /query/ask'] = { delay: 3_000 }
  await page.goto('/chat')
  await in3d(ustad(page))
  await expect(ustad(page).locator('canvas')).toBeVisible()
  const state = (name) => expect(ustad(page).locator(`[data-ustad=${name}]`)).toBeAttached()
  await state('idle')
  const idle = await png(page, ustad(page))
  await field(page, 'Tell Ustad your research topic').fill('What')
  await state('listening')
  await ask(page, 'What is an inverted index?')
  await state('thinking')
  await page.waitForTimeout(1_200)
  const thinking = await png(page, ustad(page))
  await expect(page.getByText(/maps each term/).first()).toBeVisible()
  await state('speaking')
  await page.waitForTimeout(1_200)
  const speaking = await png(page, ustad(page))
  await state('idle')
  // The figure itself moves, not only the state behind it.
  expect(await pictureChange(page, idle, thinking)).toBeGreaterThan(0.01)
  expect(await pictureChange(page, thinking, speaking)).toBeGreaterThan(0.01)
  expect(await unreadableText(page)).toEqual([])
})

test('the dragon rises once, by itself, and does not start again', async ({ page, signedIn: api }) => {
  await page.goto('/dashboard')
  const skip = page.getByRole('button', { name: 'Skip intro' })
  await expect(skip).toBeVisible({ timeout: 40_000 })
  const lamp = await png(page, dragon(page))
  await expect(skip).toHaveCount(0, { timeout: 12_000 })
  await page.waitForTimeout(800)
  await in3d(dragon(page))
  expect(await pictureChange(page, lamp, await png(page, dragon(page))), 'the dragon has appeared').toBeGreaterThan(0.05)
  expect(await unreadableText(page)).toEqual([])

  await page.getByRole('link', { name: 'My library', exact: true }).click()
  await page.getByRole('link', { name: 'Home', exact: true }).click()
  await in3d(dragon(page))
  await expect(skip).toHaveCount(0)
  await page.reload()
  await in3d(dragon(page))
  await expect(skip).toHaveCount(0)
  expect(api.calls.length).toBeGreaterThan(0)
})

test('the dragon intro can be skipped with the keyboard', async ({ page, signedIn: api }) => {
  await page.goto('/dashboard')
  const skip = page.getByRole('button', { name: 'Skip intro' })
  await expect(skip).toBeVisible({ timeout: 40_000 })
  const started = Date.now()
  for (let i = 0; i < 25; i++) {
    if (await skip.evaluate((el) => el === document.activeElement, null, { timeout: 500 }).catch(() => true)) break
    await page.keyboard.press('Tab')
  }
  await expect(skip).toBeFocused({ timeout: 500 })
  await page.keyboard.press('Enter')
  await expect(skip).toHaveCount(0, { timeout: 1_000 })
  expect(Date.now() - started, 'skipped before the intro ended by itself').toBeLessThan(3_500)
  expect(api.calls.length).toBeGreaterThan(0)
})

test('typing and asking work while the 3D scenes are still loading', async ({ page, signedIn: api }) => {
  let held = 0
  let release
  const gate = new Promise((done) => { release = done })
  await page.route(/\/(Background|Ustad|Dragon)Scene[-.][^/]*js/, async (route) => {
    held += 1
    await gate
    await route.continue()
  })
  await page.goto('/dashboard')
  await expect.poll(() => held, { timeout: 20_000 }).toBeGreaterThan(0)
  await expect(dragon(page)).toHaveAttribute('data-render', '2d')
  const question = field(page, 'Type your question here')
  await question.click()
  await page.keyboard.type('What is an inverted')
  release()
  await page.keyboard.type(' index?', { delay: 60 })
  await expect(question).toHaveValue('What is an inverted index?')
  await page.keyboard.press('Enter')
  await expect(page.getByText(/maps each term/).first()).toBeVisible()
  expect(JSON.parse(api.made('POST /query/ask')[0].body).question).toBe('What is an inverted index?')
})
