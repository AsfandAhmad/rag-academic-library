// Long conversations and very long names on three screen sizes.
import { test, expect, ask, field } from './fixtures.js'
import { FIGURE, SOURCE } from './mockApi.js'

const SCREENS = {
  phone: { viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true },
  tablet: { viewport: { width: 820, height: 1180 }, hasTouch: true, isMobile: true },
  desktop: { viewport: { width: 1280, height: 800 } },
}

/** Why the first line of `text` cannot be read right now, or '' if it can: off screen, or covered. */
const hiddenBecause = (page, text) => page.evaluate((wanted) => {
  const walker = document.createTreeWalker(document.querySelector('main'), NodeFilter.SHOW_TEXT)
  let node
  while (walker.nextNode()) if (walker.currentNode.textContent.includes(wanted)) node = walker.currentNode
  if (!node) return 'not on the page'
  const range = document.createRange()
  const start = node.textContent.indexOf(wanted)
  range.setStart(node, start)
  range.setEnd(node, start + wanted.length)
  const line = range.getClientRects()[0]
  if (line.top < 0) return `${Math.round(-line.top)}px above the screen`
  if (line.bottom > innerHeight) return `${Math.round(line.bottom - innerHeight)}px below the screen`
  for (const x of [line.left + 2, (line.left + line.right) / 2, line.right - 2]) {
    const top = document.elementFromPoint(x, (line.top + line.bottom) / 2)
    if (!top || !(top.contains(node) || node.parentElement.contains(top))) {
      return `covered by ${top?.tagName.toLowerCase()}.${top?.className}`
    }
  }
  return ''
}, text)

/** Readable once the page has settled, without the reader doing anything. */
async function expectReadable(page, text, what) {
  await page.waitForTimeout(700)
  expect.soft(await hiddenBecause(page, text), what).toBe('')
}

const longAnswer = (question) => {
  const start = `The answer to ${question.toLowerCase()} starts here.`
  const body = Array.from({ length: 9 }, (_, i) =>
    `Paragraph ${i + 1}. ${'A posting list keeps every document that holds the term, in order. '.repeat(4)}[1]`)
  return { answer: [start, ...body].join('\n\n'), figures: [] }
}

for (const [screen, use] of Object.entries(SCREENS)) {
  test.describe(`conversation on a ${screen}`, () => {
    test.use(use)

    test('three questions in a row: the wait and the start of each answer are in view', async ({ page, signedIn: api }) => {
      api.reply = longAnswer
      await page.goto('/chat')
      for (const question of ['Question one', 'Question two', 'Question three']) {
        let arrive
        api.override['POST /query/ask'] = { until: new Promise((done) => { arrive = done }) }
        await ask(page, question)
        await expect(page.getByText('Searching your books')).toBeAttached()
        await expectReadable(page, 'Searching your books', `${question}: the waiting message`)
        arrive()
        await expect(page.getByText(`The answer to ${question.toLowerCase()}`)).toBeAttached()
        await expectReadable(page, `The answer to ${question.toLowerCase()}`, `${question}: the start of the answer`)
      }
      expect(api.made('POST /query/ask')).toHaveLength(3)
    })

    test('related figures can be reached from the answer', async ({ page, signedIn: api }) => {
      api.reply = (question) => ({ ...longAnswer(question), figures: [FIGURE] })
      await page.goto('/chat')
      for (const question of ['Question one', 'Question two']) {
        await ask(page, question)
        await expect(page.getByText(`The answer to ${question.toLowerCase()}`)).toBeAttached()
      }
      const link = page.getByRole('button', { name: 'See related figures' })
      if (screen === 'desktop') {
        await expect(link).toHaveCount(0) // the box is already beside the conversation
      } else {
        await expect(link).toHaveCount(1) // only the latest answer has its figures on the page
        await link.click()
      }
      await expectReadable(page, 'Related figures', 'the figures box')
    })

    test('a reader who scrolled up stays there when the answer arrives', async ({ page, signedIn: api }) => {
      api.reply = longAnswer
      await page.goto('/chat')
      for (const question of ['Question one', 'Question two']) {
        await ask(page, question)
        await expect(page.getByText(`The answer to ${question.toLowerCase()}`)).toBeAttached()
        await page.waitForTimeout(300)
      }
      let arrive
      api.override['POST /query/ask'] = { until: new Promise((done) => { arrive = done }) }
      await ask(page, 'Question three')
      await expect(page.getByText('Searching your books')).toBeAttached()
      await page.waitForTimeout(300)
      const early = page.getByText('The answer to question one')
      const target = await page.locator('main').boundingBox()
      await page.mouse.move(target.x + target.width * 0.8, use.viewport.height / 2)
      for (let i = 0; i < 40 && (await hiddenBecause(page, 'The answer to question one')); i++) {
        await page.mouse.wheel(0, -400)
        await page.waitForTimeout(30)
      }
      expect(await hiddenBecause(page, 'The answer to question one')).toBe('')
      await page.waitForTimeout(200)
      const before = (await early.boundingBox()).y
      arrive()
      await expect(page.getByText('The answer to question three')).toBeAttached()
      await page.waitForTimeout(700)
      expect(Math.abs((await early.boundingBox()).y - before), 'pixels the text moved under the reader').toBeLessThanOrEqual(2)
    })
  })
}

// ─── Names nobody planned for ─────────────────────────────
const LONG_FILE = `${'Longname'.repeat(25)}.pdf`
const LONG_SUBJECT = `${'Comparative historical studies of knowledge '.repeat(4)}${'unbroken'.repeat(12)}`

/** Everything that reaches past the sides of the screen, and boxes that scroll sideways. */
const sidewaysProblems = (page) => page.evaluate((screen) => {
  const name = (el) => `${el.tagName.toLowerCase()}.${el.className?.baseVal ?? el.className} "${(el.getAttribute('aria-label') || el.textContent || '').trim().slice(0, 30)}"`
  const problems = new Set()
  if (document.documentElement.scrollWidth > screen + 1) problems.add(`the page is ${document.documentElement.scrollWidth}px wide`)
  // body hides sideways overflow, so its content must be measured too.
  if (document.body.scrollWidth > screen + 1) problems.add(`the content is ${document.body.scrollWidth}px wide`)
  const modal = document.querySelector('dialog[open]')
  for (const el of (modal || document.body).querySelectorAll('*')) {
    if (el.closest('[aria-hidden=true], svg, .skip-link') || !el.checkVisibility({ checkVisibilityCSS: true })) continue
    const box = el.getBoundingClientRect()
    if (box.width < 2 || box.height < 2) continue
    const style = getComputedStyle(el)
    if (/auto|scroll/.test(style.overflowX) && el.scrollWidth > el.clientWidth + 1) problems.add(`${name(el)} scrolls sideways`)
    const control = el.matches('a, button, input, select, textarea, summary, label')
    if ((control || getComputedStyle(el.parentElement).overflowX === 'visible') && (box.left < -1 || box.right > screen + 1)) {
      problems.add(`${name(el)} spans ${Math.round(box.left)} to ${Math.round(box.right)} on a ${screen}px screen`)
    }
    // A control may not stick out of the panel or dialog that holds it either.
    const holder = control && el.closest('.panel, dialog')?.getBoundingClientRect()
    if (holder && !el.matches('.panel') && (box.left < holder.left - 1 || box.right > holder.right + 1)) {
      problems.add(`${name(el)} sticks out of its panel`)
    }
  }
  return [...problems]
  // The planned width: a phone zooms out, and reports a wider window, when the page overflows.
}, page.viewportSize().width)

/** In a dialog, every control must be reachable: fully on the screen once scrolled to. */
async function expectControlsReachable(page) {
  const controls = page.getByRole('dialog').locator('a, button, input, select, textarea')
  for (const control of await controls.all()) {
    await control.scrollIntoViewIfNeeded()
    const box = await control.boundingBox()
    const { width, height } = page.viewportSize()
    expect(box.x >= -1 && box.x + box.width <= width + 1 && box.y >= -1 && box.y + box.height <= height + 1,
      `${await control.evaluate((el) => el.outerHTML.slice(0, 80))} is outside the screen`).toBe(true)
  }
}

const VIEWS = {
  home: { path: '/dashboard', shown: /Longname/ },
  library: { path: '/library', shown: /Longname/ },
  'delete dialog': {
    path: '/library', shown: 'Delete this book?', dialog: true,
    open: (page) => page.getByRole('button', { name: /^Delete Longname/ }).click(),
  },
  'answer with sources': { path: '/chat', shown: /^\[1\] Longname/, open: (page) => ask(page, 'What is an inverted index?') },
  'book picker': {
    path: '/chat', shown: 'Choose books to search', dialog: true,
    open: (page) => page.getByRole('button', { name: /^Searching/ }).click(),
  },
  'one book picked': {
    path: '/chat', shown: /Searching: Longname/,
    open: async (page) => {
      await page.getByRole('button', { name: /^Searching/ }).click()
      await page.getByRole('checkbox', { name: /Longname/ }).check()
      await page.getByRole('button', { name: 'Done' }).click()
    },
  },
  reader: { path: '/read/1?page=4', shown: /Longname/ },
  'add a book': {
    path: '/upload', shown: /Longname/,
    open: async (page) => {
      await field(page, 'Subject (optional)').fill(LONG_SUBJECT)
      await page.locator('input[type=file]').setInputFiles({ name: LONG_FILE, mimeType: 'application/pdf', buffer: Buffer.from('%PDF-1.4') })
    },
  },
  'saved chats': { path: '/saved', shown: /Longname/ },
  'one saved chat': { path: '/saved/7', shown: /Longname/ },
  settings: { path: '/settings', shown: /Longname/ },
}

for (const [screen, use] of Object.entries(SCREENS)) {
  test.describe(`very long names on a ${screen}`, () => {
    test.use(use)
    for (const [name, view] of Object.entries(VIEWS)) {
      test(name, async ({ page, signedIn: api }) => {
        Object.assign(api.docs[0], { filename: LONG_FILE, category: LONG_SUBJECT, description: LONG_SUBJECT })
        const sources = [{ ...SOURCE, filename: LONG_FILE, excerpt: `${'x'.repeat(250)} ${SOURCE.excerpt}` }]
        Object.assign(api.history[0], { question: `What does ${LONG_FILE} say?`, sources })
        api.reply = () => ({ sources })
        await page.goto(view.path)
        await view.open?.(page)
        await expect(page.getByText(view.shown).locator('visible=true').first()).toBeVisible()
        await page.waitForTimeout(300)
        for (const summary of await page.locator('summary').all()) await summary.click()
        expect.soft(await sidewaysProblems(page)).toEqual([])
        if (view.dialog) await expectControlsReachable(page)
      })
    }
  })
}
