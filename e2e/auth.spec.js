import { test, expect, field, message } from './fixtures.js'
import { PASSWORD, USER } from './mockApi.js'

const password = (page) => page.locator('input').and(field(page, /^password/i))

test('signing in opens Home', async ({ page, api }) => {
  await page.goto('/login')
  await expect(page.getByRole('heading', { name: 'Sign in' })).toBeVisible()
  await field(page, 'Email address').fill(USER.email)
  await password(page).fill(PASSWORD)
  await page.getByRole('button', { name: 'Enter the library' }).click()
  await expect(page).toHaveURL(/\/dashboard$/)
  expect(new URLSearchParams(api.made('POST /auth/login')[0].body).get('username')).toBe(USER.email)
})

test('a wrong password is explained and the reader stays on the page', async ({ page, api }) => {
  await page.goto('/login')
  await field(page, 'Email address').fill(USER.email)
  await password(page).fill('not-the-password')
  await page.getByRole('button', { name: 'Enter the library' }).click()
  await expect(message(page, /invalid email or password|wrong|incorrect|not match/i)).toBeVisible()
  await expect(page).toHaveURL(/\/login$/)
  await expect(field(page, 'Email address')).toHaveValue(USER.email)
  expect(api.made('POST /auth/login')).toHaveLength(1)
})

test('creating an account sends the details and opens Home', async ({ page, api }) => {
  await page.goto('/login')
  await page.getByRole('button', { name: /create an account/i }).or(page.getByRole('link', { name: /create an account/i })).click()
  await expect(page.getByRole('heading', { name: 'Create your account' })).toBeVisible()
  await field(page, 'Full name').fill('Amina Noor')
  await field(page, 'Email address').fill('amina@example.com')
  await field(page, /student or faculty|role/i).selectOption('student')
  await password(page).fill(PASSWORD)
  await field(page, 'Confirm password').fill(PASSWORD)
  await page.getByRole('button', { name: 'Create account' }).click()
  await expect(page).toHaveURL(/\/dashboard$/)
  expect(JSON.parse(api.made('POST /auth/register')[0].body))
    .toEqual({ name: 'Amina Noor', email: 'amina@example.com', role: 'student', password: PASSWORD })
})

test('passwords that differ are caught before anything is sent', async ({ page, api }) => {
  await page.goto('/login')
  await page.getByRole('button', { name: /create an account/i }).or(page.getByRole('link', { name: /create an account/i })).click()
  await field(page, 'Full name').fill('Amina Noor')
  await field(page, 'Email address').fill('amina@example.com')
  await password(page).fill(PASSWORD)
  await field(page, 'Confirm password').fill('Something-Else-42')
  await page.getByRole('button', { name: 'Create account' }).click()
  await expect(message(page, /match|same/i)).toBeVisible()
  expect(api.made('POST /auth/register')).toHaveLength(0)
})

test('private pages send visitors to sign in', async ({ page, api }) => {
  for (const path of ['/dashboard', '/chat', '/library', '/upload', '/saved', '/saved/7', '/settings', '/read/1?page=1']) {
    await page.goto(path)
    await expect(page, path).toHaveURL(/\/login/)
  }
  expect(api.privateCalls).toEqual([])
})

test('an expired session returns to sign in', async ({ page, signedIn: api }) => {
  await page.goto('/library')
  await expect(page.getByText('Linear Algebra Basics').first()).toBeVisible()
  api.override['*'] = { status: 401, body: { detail: 'Invalid or expired token' } }
  await page.reload()
  await expect(page).toHaveURL(/\/login/)
  expect(await page.evaluate(() => localStorage.getItem('token'))).toBeNull()
})

test('signing in and asking work with the keyboard alone', async ({ page, api }) => {
  const tabTo = async (target) => {
    for (let i = 0; i < 40; i++) {
      await page.keyboard.press('Tab')
      if (await target.evaluate((el) => el === document.activeElement)) return
    }
    throw new Error('Tab never reached the field')
  }
  await page.goto('/login')
  await expect(field(page, 'Email address')).toBeVisible()
  if (!(await field(page, 'Email address').evaluate((el) => el === document.activeElement))) {
    await tabTo(field(page, 'Email address'))
  }
  await page.keyboard.type(USER.email)
  await tabTo(password(page))
  await page.keyboard.type(PASSWORD)
  await page.keyboard.press('Enter')
  await expect(page).toHaveURL(/\/dashboard$/)

  const question = field(page, 'Type your question here')
  await expect(question).toBeVisible()
  await tabTo(question)
  const outlined = await question.evaluate((el) => {
    for (let node = el; node && node !== document.body; node = node.parentElement) {
      const style = getComputedStyle(node)
      if ((style.outlineStyle !== 'none' && parseFloat(style.outlineWidth) > 0) || style.boxShadow !== 'none') return true
    }
    return false
  })
  expect(outlined, 'the focused field shows a focus ring').toBe(true)
  await page.keyboard.type('What is an inverted index?')
  await page.keyboard.press('Enter')
  await expect(page).toHaveURL(/\/chat/)
  await expect(page.getByText(/maps each term to the documents/).first()).toBeVisible()
  expect(api.made('POST /query/ask')).toHaveLength(1)
})
