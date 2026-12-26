import { test, expect, navLink } from './fixtures.js'

const asRole = (page, role) => page.addInitScript((value) => {
  localStorage.setItem('token', 'test-token')
  localStorage.setItem('user', JSON.stringify({ id: 1, name: 'Demo User', email: 'demo@example.com', role: value }))
}, role)

test('an administrator changes the whole website', async ({ page, api }) => {
  await asRole(page, 'admin')
  await page.goto('/dashboard')
  await (await navLink(page, 'Admin')).click()
  await page.getByLabel('Website name').fill('Dar ul Kutub')
  await page.getByLabel('Announcement').fill('Closed on Friday')
  await page.getByRole('group', { name: 'Adding books' }).getByRole('radio', { name: 'Off' }).check()
  await page.getByRole('button', { name: 'Save website settings' }).click()
  await expect(page.getByText('Saved. The whole website now uses these settings.')).toBeVisible()
  expect(JSON.parse(api.made('PUT /admin/settings')[0].body)).toEqual({
    site_name: 'Dar ul Kutub', announcement: 'Closed on Friday', uploads_enabled: false,
  })
  await expect(page.getByRole('note')).toHaveText('Closed on Friday')
  await page.goto('/upload')
  await expect(page).toHaveTitle('Add a book | Dar ul Kutub')
  await expect(page.getByText(/adding books is turned off/i)).toBeVisible()
})

test('an administrator changes a role', async ({ page, api }) => {
  await asRole(page, 'admin')
  await page.goto('/admin')
  await page.getByLabel('Role of Sara Longname-Example').selectOption('faculty')
  await expect(page.getByText('Sara Longname-Example is now: Faculty.')).toBeVisible()
  expect(api.made('PUT /admin/users/2/role')).toHaveLength(1)
})

test('other readers have no admin page', async ({ page, api }) => {
  await asRole(page, 'faculty')
  await page.goto('/admin')
  await expect(page.getByRole('heading').first()).toBeVisible()
  await expect(page.getByLabel('Website name')).toHaveCount(0)
  expect(api.calls.filter((c) => c.path.startsWith('/admin'))).toEqual([])
})
