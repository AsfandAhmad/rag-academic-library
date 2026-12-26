import { test, expect, field, message, navLink, openMenu, themeButton } from './fixtures.js'

const isDay = (page) => page.evaluate(() => document.documentElement.classList.contains('light'))

async function pick(page, label, option) {
  const radio = page.getByRole('radio', { name: option })
  const select = page.getByRole('combobox', { name: label })
  await expect(radio.or(select).first()).toBeVisible()
  if (await radio.count()) await radio.check()
  else {
    const value = await select.locator('option').filter({ hasText: option }).getAttribute('value')
    await select.selectOption(value)
  }
}

test('research settings are saved and still there after a reload', async ({ page, signedIn: api }) => {
  await page.goto('/settings')
  await expect(page.getByRole('heading', { name: 'Settings', exact: true })).toBeVisible()
  const topic = page.getByLabel(/topic/i).first()
  await topic.fill('Ranked retrieval')
  await pick(page, /strict/i, /^strict/i)
  await pick(page, /length/i, /^short/i)
  await page.getByRole('button', { name: /save/i }).click()
  await expect(message(page, /saved/i)).toBeVisible()
  expect(JSON.parse(api.made('PUT /settings/research').at(-1).body)).toEqual({
    doc_ids: [], subjects: [], topic: 'Ranked retrieval', conditions: '', strictness: 'strict', answer_length: 'short',
  })
  await page.reload()
  await expect(topic).toHaveValue('Ranked retrieval')
})

test('a failed save is explained and keeps what was typed', async ({ page, signedIn: api }) => {
  api.override['PUT /settings/research'] = { status: 422, body: { detail: 'The topic is too long.' } }
  await page.goto('/settings')
  const topic = page.getByLabel(/topic/i).first()
  await topic.fill('Ranked retrieval')
  await page.getByRole('button', { name: /save/i }).click()
  await expect(message(page, 'The topic is too long.')).toBeVisible()
  await expect(topic).toHaveValue('Ranked retrieval')
})

test('the day and night switch changes the page and is remembered', async ({ page, signedIn, theme }) => {
  await page.goto('/library')
  expect(await isDay(page)).toBe(theme === 'light')
  const before = await page.evaluate(() => getComputedStyle(document.documentElement).getPropertyValue('--ink'))
  await openMenu(page, themeButton(page))
  await themeButton(page).click()
  await expect.poll(() => isDay(page)).toBe(theme !== 'light')
  expect(await page.evaluate(() => getComputedStyle(document.documentElement).getPropertyValue('--ink'))).not.toBe(before)
  await page.reload()
  expect(await isDay(page)).toBe(theme !== 'light')
  expect(signedIn.calls.length).toBeGreaterThan(0)
})

test('the navigation reaches every page and marks the current one', async ({ page, signedIn }) => {
  await page.goto('/dashboard')
  for (const [name, path] of [['Ask Ustad', '/chat'], ['My library', '/library'], ['Saved chats', '/saved'],
    ['Settings', '/settings'], ['Home', '/dashboard']]) {
    await (await navLink(page, name)).click()
    await expect(page).toHaveURL(new RegExp(`${path}$`))
    await expect(await navLink(page, name)).toHaveAttribute('aria-current', 'page')
  }
  expect(signedIn.calls.length).toBeGreaterThan(0)
  await expect(field(page, 'Type your question here')).toBeVisible()
})
