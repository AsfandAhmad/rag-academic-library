import { test as base, expect } from '@playwright/test'
import { API, MockApi, USER } from './mockApi.js'

export { expect }

export const test = base.extend({
  theme: ['dark', { option: true }],

  // The browser with nothing but the mock API: other hosts are blocked and page errors fail the test.
  page: async ({ page, theme, baseURL }, use) => {
    const errors = []
    page.on('pageerror', (error) => errors.push(error.message))
    await page.route((url) => /^https?:$/.test(url.protocol) && url.origin !== new URL(baseURL).origin && url.origin !== API,
      (route) => route.abort())
    await page.addInitScript((value) => {
      if (!localStorage.getItem('mkTheme')) localStorage.setItem('mkTheme', value)
    }, theme)
    await use(page)
    expect(errors, 'uncaught errors in the page').toEqual([])
  },

  api: async ({ page }, use) => {
    const api = new MockApi()
    await api.install(page)
    await use(api)
  },

  // A session that is already signed in. It is written once, so signing out or expiring sticks.
  signedIn: async ({ page, api }, use) => {
    await page.addInitScript((user) => {
      if (sessionStorage.getItem('seeded')) return
      sessionStorage.setItem('seeded', 'yes')
      localStorage.setItem('token', 'test-token')
      localStorage.setItem('user', JSON.stringify(user))
    }, USER)
    await use(api)
  },
})

/** A form field by its visible hint or its label. */
export const field = (page, name) => page.getByPlaceholder(name).or(page.getByLabel(name)).first()

/** Any message announced to the reader, including screen readers. */
export const message = (page, text) =>
  page.locator('[role=alert], [role=status], [aria-live]:not([aria-live=off])').filter({ hasText: text }).first()

/** The main navigation, opening the menu first on small screens. */
export async function navLink(page, name) {
  const link = page.getByRole('navigation').getByRole('link', { name, exact: true })
    .or(page.getByRole('navigation').getByRole('button', { name, exact: true })).first()
  await openMenu(page, link)
  return link
}

export async function openMenu(page, target) {
  const menu = page.getByRole('button', { name: /menu/i }).first()
  await expect(target.or(menu).first()).toBeAttached()
  if (!(await target.isVisible()) && (await menu.isVisible())) await menu.click()
  await expect(target).toBeVisible()
}

export const themeButton = (page) => page.getByRole('button', { name: /\b(night|day|theme)\b/i }).first()

export async function ask(page, question) {
  await field(page, 'Tell Ustad your research topic').fill(question)
  await page.getByRole('button', { name: 'Find', exact: true }).click()
}
