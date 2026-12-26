// The real app end to end: real backend, real models, a real PDF. Run with LIVE=1 (see eval/README.md).
import { readdirSync } from 'node:fs'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { test, expect } from '@playwright/test'
import { ask, field, message, navLink } from './fixtures.js'

const STORAGE = fileURLToPath(new URL('../Backend/storage', import.meta.url))
const SLIDES = join(STORAGE, readdirSync(STORAGE).find((name) => name.includes('e3-chap-09')))

test('register, add a real book, ask, open the cited page', async ({ page }) => {
  const errors = []
  page.on('pageerror', (error) => errors.push(error.message))

  await page.goto('/login')
  await page.getByRole('button', { name: /create an account/i }).or(page.getByRole('link', { name: /create an account/i })).click()
  await field(page, 'Full name').fill('Live Reader')
  await field(page, 'Email address').fill(`live-${Date.now()}@example.com`)
  await field(page, /student or faculty|role/i).selectOption('student')
  await page.locator('input').and(field(page, /^password/i)).fill('Correct-Horse-42')
  await field(page, 'Confirm password').fill('Correct-Horse-42')
  await page.getByRole('button', { name: 'Create account' }).click()
  await expect(page).toHaveURL(/\/dashboard$/)

  await page.goto('/upload')
  const uploaded = page.waitForResponse((r) => r.url().endsWith('/upload/pdf') && r.request().method() === 'POST', { timeout: 200_000 })
  await page.locator('input[type=file]').setInputFiles(SLIDES)
  const submit = page.locator('main').getByRole('button', { name: /^(upload|add|save)/i }).first()
  await Promise.race([uploaded, submit.waitFor({ timeout: 5_000 }).then(() => submit.click({ timeout: 3_000 })).catch(() => {})])
  expect((await uploaded).status()).toBe(200)
  await expect(message(page, /added|ready|success|uploaded/i)).toBeVisible()

  await (await navLink(page, 'Ask Ustad')).click()
  const answered = page.waitForResponse((r) => r.url().endsWith('/query/ask') && r.request().method() === 'POST', { timeout: 120_000 })
  await ask(page, 'Who proposed heuristic evaluation?')
  const body = await (await answered).json()
  expect(body.refused).toBe(false)
  expect(body.sources.map((s) => s.page)).toContain(7)
  await expect(page.getByText(/Nielsen/).first()).toBeVisible()

  const image = page.waitForResponse((r) => /\/upload\/\d+\/pages\/7$/.test(r.url()) && r.request().method() === 'GET')
  await page.getByRole('link', { name: /(p\.|page) ?7\b/i }).or(page.getByRole('button', { name: /(p\.|page) ?7\b/i })).first().click()
  await expect(page).toHaveURL(/\/read\/\d+\?page=7/)
  expect((await image).headers()['content-type']).toBe('image/png')
  await expect(page.getByRole('img', { name: /page 7/i })).toBeVisible()

  await ask(await backToChat(page), 'What is the capital of France?')
  await expect(page.getByText('I could not find this in your library.').first()).toBeVisible({ timeout: 60_000 })
  expect(errors).toEqual([])
})

async function backToChat(page) {
  await (await navLink(page, 'Ask Ustad')).click()
  return page
}
