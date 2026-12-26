import AxeBuilder from '@axe-core/playwright'
import { test, expect, ask } from './fixtures.js'

// Every page and important state, checked for the same readability rules.
const PAGES = {
  'sign in': { path: '/login', visitor: true, text: 'Sign in' },
  'create account': {
    path: '/login', visitor: true, text: 'Create your account',
    before: (page) => page.getByRole('button', { name: /create an account/i })
      .or(page.getByRole('link', { name: /create an account/i })).click(),
  },
  home: { path: '/dashboard', text: 'Your books' },
  'new chat': { path: '/chat', text: 'Ustad Kamil' },
  'chat with an answer': { path: '/chat', text: /related figures/i, before: (page) => ask(page, 'What is an inverted index?') },
  library: { path: '/library', text: 'Linear Algebra Basics' },
  'empty library': { path: '/library', text: 'My library', setup: (api) => { api.docs = [] } },
  'add a book': { path: '/upload', text: 'Drop your PDF here' },
  'saved chats': { path: '/saved', text: 'What is the capital of France?' },
  'one saved chat': { path: '/saved/7', text: /maps each term/ },
  settings: { path: '/settings', text: /topic/i },
  'reading a page': { path: '/read/1?page=4', text: /page 4|4 of 21/i },
}

for (const [name, target] of Object.entries(PAGES)) {
  test(`${name}: readable, accessible and inside the screen`, async ({ page, api }, info) => {
    if (!target.visitor) {
      await page.addInitScript(() => {
        localStorage.setItem('token', 'test-token')
        localStorage.setItem('user', JSON.stringify({ id: 1, name: 'Demo User', email: 'demo@example.com', role: 'faculty' }))
      })
    }
    target.setup?.(api)
    await page.goto(target.path)
    await target.before?.(page)
    await expect(page.getByText(target.text).filter({ visible: true }).first()).toBeVisible()
    await page.waitForTimeout(700) // the 500 ms theme fade would otherwise be measured half way

    await test.step('no sideways scrolling', async () => {
      const { content, screen } = await page.evaluate(() => ({ content: document.documentElement.scrollWidth, screen: innerWidth }))
      expect.soft(content).toBeLessThanOrEqual(screen + 1)
    })

    await test.step('text is at least 16px', async () => {
      const small = await page.evaluate(() => {
        const found = new Set()
        const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT)
        while (walker.nextNode()) {
          const element = walker.currentNode.parentElement
          const text = walker.currentNode.textContent.trim()
          if (!text || element.closest('[aria-hidden=true], svg, script, style, sup')) continue
          if (!element.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true })) continue
          const size = parseFloat(getComputedStyle(element).fontSize)
          const box = element.getBoundingClientRect()
          if (size < 15.99 && box.width > 1 && box.height > 1) found.add(`${size}px "${text.slice(0, 40)}"`)
        }
        for (const element of document.querySelectorAll('input:not([type=checkbox], [type=radio], [type=file]), select, textarea')) {
          const size = parseFloat(getComputedStyle(element).fontSize)
          if (size < 15.99 && element.checkVisibility()) found.add(`${size}px field "${element.placeholder || element.name}"`)
        }
        return [...found]
      })
      expect.soft(small).toEqual([])
    })

    await test.step('WCAG 2 A and AA, including contrast', async () => {
      const result = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze()
      const problems = result.violations.flatMap((rule) =>
        rule.nodes.map((node) => `${rule.id}: ${node.target.join(' ')} ${node.any[0]?.message || rule.help}`))
      expect.soft(problems).toEqual([])
      // axe cannot measure text over pictures; the count is kept so a person can look at those places.
      const unsure = result.incomplete.find((rule) => rule.id === 'color-contrast')?.nodes || []
      info.annotations.push({ type: 'contrast not measurable', description: `${unsure.length} elements` })
      if (unsure.length) {
        await info.attach('contrast-not-measurable', { body: unsure.map((n) => n.target.join(' ')).join('\n'), contentType: 'text/plain' })
      }
    })
  })
}
