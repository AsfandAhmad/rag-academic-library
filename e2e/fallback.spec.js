// Runs twice: with reduced motion, and in a browser without WebGL. Both must get complete 2D pictures.
import { test, expect, ask } from './fixtures.js'

async function expect2d(page, scene) {
  await expect(scene).toHaveAttribute('data-render', '2d')
  await expect(scene.locator('canvas')).toHaveCount(0)
  const picture = scene.locator('.mk3d-fallback svg').first()
  await expect(picture).toBeVisible()
  expect((await picture.boundingBox()).width).toBeGreaterThan(80)
  expect(await scene.locator('.mk3d-fallback').evaluate((el) => getComputedStyle(el).opacity)).toBe('1')
}

test('this browser really has no 3D', async ({ page }, info) => {
  await page.goto('/login')
  const { reduced, webgl } = await page.evaluate(() => ({
    reduced: matchMedia('(prefers-reduced-motion: reduce)').matches,
    webgl: Boolean(document.createElement('canvas').getContext('webgl2')),
  }))
  expect({ reduced, webgl }).toEqual({ reduced: info.project.name === 'reduced-motion', webgl: info.project.name === 'reduced-motion' })
})

test('the dragon is shown complete, with no intro to wait for', async ({ page, signedIn: api }) => {
  await page.goto('/dashboard')
  await page.waitForTimeout(2_500) // long enough for a 3D scene to have started
  await expect2d(page, page.locator('.home-dragon .mk3d'))
  await expect(page.locator('.home-dragon [data-lamp-only=false]')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Skip intro' })).toHaveCount(0)
  await expect(page.getByText('Placeholder 3D model')).toHaveCount(0)
  expect(api.calls.length).toBeGreaterThan(0)
})

test('Ustad Kamil still changes with the conversation', async ({ page, signedIn: api }) => {
  api.override['POST /query/ask'] = { delay: 1_200 }
  await page.goto('/chat')
  const figure = page.locator('.ustad-figure .mk3d')
  await expect(figure.locator('[data-ustad=idle]')).toBeVisible()
  await ask(page, 'What is an inverted index?')
  await expect(figure.locator('[data-ustad=thinking]')).toBeVisible()
  await expect(figure.locator('[data-ustad=speaking]')).toBeVisible()
  await expect(figure.locator('[data-ustad=idle]')).toBeVisible()
  await expect2d(page, figure)
})

test('the scenery is still drawn', async ({ page }) => {
  await page.goto('/login')
  await page.waitForTimeout(2_500)
  await expect(page.locator('.mk3d-background')).toHaveAttribute('data-render', '2d')
  const colours = await page.evaluate(async (png) => {
    const bitmap = await createImageBitmap(await (await fetch(`data:image/png;base64,${png}`)).blob())
    const canvas = new OffscreenCanvas(bitmap.width, bitmap.height).getContext('2d')
    canvas.drawImage(bitmap, 0, 0)
    const { data } = canvas.getImageData(0, 0, bitmap.width, bitmap.height)
    const seen = new Set()
    for (let i = 0; i < data.length; i += 400) seen.add(`${data[i] >> 4},${data[i + 1] >> 4},${data[i + 2] >> 4}`)
    return seen.size
  }, (await page.screenshot()).toString('base64'))
  expect(colours).toBeGreaterThan(40)
})
