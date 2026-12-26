// The readability check itself: it must fail on bad text and stay quiet on good text.
import { test, expect } from './fixtures.js'
import { unreadableText } from './readable.js'

const add = (page, html) => page.evaluate((markup) => {
  document.body.insertAdjacentHTML('beforeend', `<div id="probe" style="position:fixed;left:300px;top:690px;z-index:99">${markup}</div>`)
}, html)

test.beforeEach(async ({ page, api }) => {
  await page.goto('/login')
  await expect(page.getByRole('heading', { name: 'Sign in' })).toBeVisible()
  expect(api.privateCalls).toEqual([])
  expect(await unreadableText(page)).toEqual([])
})

const BAD = {
  'grey text straight on the scenery': '<p style="color:#7a7a90">Probe text</p>',
  'a panel that is too thin': '<p style="color:#6f6f80;background:rgb(29 15 31 / .5)">Probe text</p>',
  'low contrast on a solid panel': '<p style="color:#6d5a52;background:#1d0f1f">Probe text</p>',
  'text that hangs out of its panel': '<div style="background:#fff;width:20px;height:10px"><p style="color:#223;white-space:nowrap">Probe text</p></div>',
  'a faded panel': '<div style="background:#fff;opacity:.4"><p style="color:#445">Probe text</p></div>',
  'a hint in a field': '<input style="background:#fffdf5" class="probe" placeholder="Probe text"><style>.probe::placeholder{color:#c9bfb0}</style>',
}
for (const [name, html] of Object.entries(BAD)) {
  test(`fails on ${name}`, async ({ page }) => {
    await add(page, html)
    const found = await unreadableText(page)
    expect(found).toHaveLength(1)
    expect(found[0]).toContain('Probe text')
  })
}

const GOOD = {
  'a solid panel': '<p style="color:#fdf6e6;background:#1d0f1f">Probe text</p>',
  'a nearly solid panel': '<p style="color:#fdf6e6;background:rgb(29 15 31 / .94)">Probe text</p>',
  'strong contrast measured on the scenery': '<p style="color:#ffffff">Probe text</p>',
}
for (const [name, html] of Object.entries(GOOD)) {
  test(`passes ${name}`, async ({ page }) => {
    await add(page, html)
    expect(await unreadableText(page)).toEqual([])
  })
}
