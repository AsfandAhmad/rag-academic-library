import { test, expect, field, message, navLink } from './fixtures.js'
import { LONG_TAIL, NOT_FOUND } from './mockApi.js'

const PDF = { name: 'new-book.pdf', mimeType: 'application/pdf', buffer: Buffer.from('%PDF-1.4\n%%EOF') }

/** Pick a file; press the page's own upload button if it does not start by itself. */
async function choose(page, api, file) {
  await expect(page.getByRole('button', { name: 'Choose PDF' }).or(page.getByText('Choose PDF')).first()).toBeVisible()
  await page.locator('input[type=file]').setInputFiles(file)
  const submit = page.locator('main').getByRole('button', { name: /^(upload|add|save)/i }).first()
  await expect.poll(async () => api.made('POST /upload/pdf').length > 0 || (await submit.isVisible())
    || (await page.getByRole('alert').first().isVisible())).toBe(true)
  if (!api.made('POST /upload/pdf').length && (await submit.isVisible()) && (await submit.isEnabled())) await submit.click()
}

test('adding a book reports success and the book is in the library', async ({ page, signedIn: api }) => {
  await page.goto('/upload')
  await expect(page.getByRole('heading', { name: 'Add a book' })).toBeVisible()
  await field(page, 'Subject (optional)').fill('Biology')
  await choose(page, api, PDF)
  await expect(message(page, /added|ready|success|uploaded/i)).toBeVisible()
  expect(api.made('POST /upload/pdf')).toHaveLength(1)
  expect(api.made('POST /upload/pdf')[0].body).toContain('Biology')
  await (await navLink(page, 'My library')).click()
  await expect(page.getByText(/new-book/).first()).toBeVisible()
})

test('a refused file shows the reason from the server', async ({ page, signedIn: api }) => {
  api.override['POST /upload/pdf'] = { status: 400, body: { detail: 'This file is not a readable PDF.' } }
  await page.goto('/upload')
  await choose(page, api, PDF)
  await expect(message(page, 'This file is not a readable PDF.')).toBeVisible()
})

test('a file over 20 MB is explained', async ({ page, signedIn: api }) => {
  api.override['POST /upload/pdf'] = { status: 413, body: { detail: 'This file is over 20 MB.' } }
  await page.goto('/upload')
  await choose(page, api, { ...PDF, buffer: Buffer.alloc(21 * 1024 * 1024, 32) })
  await expect(message(page, /20 ?MB|too (big|large)/i)).toBeVisible()
})

test('a file that is not a PDF is explained', async ({ page, signedIn: api }) => {
  api.override['POST /upload/pdf'] = { status: 400, body: { detail: 'Only PDF files are supported.' } }
  await page.goto('/upload')
  await choose(page, api, { name: 'notes.txt', mimeType: 'text/plain', buffer: Buffer.from('hello') })
  await expect(message(page, /PDF/)).toBeVisible()
})

test('server down while adding a book', async ({ page, signedIn: api }) => {
  api.override['POST /upload/pdf'] = 'offline'
  await page.goto('/upload')
  await choose(page, api, PDF)
  await expect(message(page, /server|connect|reach/i)).toBeVisible()
})

test('the library lists books and opens one to read, page by page', async ({ page, signedIn: api }) => {
  await page.goto('/library')
  await expect(page.getByRole('heading', { name: 'My library' })).toBeVisible()
  await expect(page.getByText('Linear Algebra Basics').first()).toBeVisible()
  await expect(page.getByText('Mathematics').locator('visible=true').first()).toBeVisible()
  await page.getByRole('button', { name: /^open/i }).or(page.getByRole('link', { name: /^open/i })).first().click()
  await expect(page).toHaveURL(/\/read\/1/)
  await expect(page.getByRole('img', { name: /page 1\b/i })).toBeVisible()
  await page.getByRole('button', { name: /next/i }).or(page.getByRole('link', { name: /next/i })).first().click()
  await expect(page.getByRole('img', { name: /page 2\b/i })).toBeVisible()
  expect(api.made('GET /upload/1/pages/2').length).toBeGreaterThan(0)
  await page.getByRole('button', { name: /previous/i }).or(page.getByRole('link', { name: /previous/i })).first().click()
  await expect(page.getByRole('img', { name: /page 1\b/i })).toBeVisible()
})

test('reading a book that does not exist shows a message', async ({ page, signedIn: api }) => {
  await page.goto('/read/999?page=1')
  await expect(message(page, /not found|could not/i)).toBeVisible()
  await expect(page.getByRole('img', { name: /page 1\b/i })).toHaveCount(0)
})

test('deleting a book asks first, then removes it', async ({ page, signedIn: api }) => {
  let nativeDialog = false
  page.on('dialog', (dialog) => {
    nativeDialog = true
    dialog.accept()
  })
  await page.goto('/library')
  const title = page.getByText('Linear Algebra Basics')
  await expect(title.first()).toBeVisible()
  await page.getByRole('button', { name: /(delete|remove).*linear algebra/i }).click()
  if (!nativeDialog) {
    expect(api.calls.filter((c) => c.method === 'DELETE')).toEqual([])
    await page.getByRole('dialog').or(page.getByRole('alertdialog')).getByRole('button', { name: /delete|remove|yes/i }).click()
  }
  await expect(title).toHaveCount(0)
  expect(api.calls.filter((c) => c.method === 'DELETE').map((c) => c.path)).toEqual([expect.stringMatching(/^\/upload\/(docs\/)?2$/)])
})

test('an empty library points to adding a book', async ({ page, signedIn: api }) => {
  api.docs = []
  await page.goto('/library')
  const next = page.locator('main').getByRole('link', { name: /add|upload/i })
    .or(page.locator('main').getByRole('button', { name: /add|upload/i })).first()
  await next.click()
  await expect(page).toHaveURL(/\/upload$/)
})

test('a saved chat opens in full', async ({ page, signedIn: api }) => {
  await page.goto('/saved')
  await expect(page.getByRole('heading', { name: 'Saved chats' })).toBeVisible()
  await page.getByRole('button', { name: /^view/i }).or(page.getByRole('link', { name: /^view/i })).first().click()
  await expect(page).toHaveURL(/\/saved\/7$/)
  await expect(page.getByText('What is an inverted index?').first()).toBeVisible()
  await expect(page.getByText(LONG_TAIL).first()).toBeVisible()
  await expect(page.getByText(/Intro to Information Retrieval/).first()).toBeVisible()
  expect(api.made('GET /query/history/7').length).toBeGreaterThan(0)
})

test('a saved refusal opens as a refusal', async ({ page, signedIn: api }) => {
  await page.goto('/saved/6')
  await expect(page.getByText(NOT_FOUND).first()).toBeVisible()
  expect(api.made('GET /query/history/6').length).toBeGreaterThan(0)
})

test('a page whose data fails to load says so', async ({ page, signedIn: api }) => {
  api.override['*'] = 'offline'
  for (const path of ['/library', '/saved', '/saved/7']) {
    await page.goto(path)
    await expect(message(page, /could not|server|connect|reach|try again/i), path).toBeVisible()
  }
})
