// Finds text that sits on the scenery without a solid enough panel behind it.
//
// Text passes when the panels behind it are at least 90% opaque and the contrast holds even if the
// scenery showing through were pure black or pure white. Any other text is measured on the screen:
// its colour against the worst pixels behind it.
const SOLID = 0.9

const inspect = (solid) => {
  const canvas = new OffscreenCanvas(1, 1).getContext('2d', { willReadFrequently: true })
  const cache = new Map()
  const rgba = (color) => {
    if (!cache.has(color)) {
      canvas.clearRect(0, 0, 1, 1)
      canvas.fillStyle = color
      canvas.fillRect(0, 0, 1, 1)
      const [r, g, b, a] = canvas.getImageData(0, 0, 1, 1).data
      cache.set(color, [r, g, b, a / 255])
    }
    return cache.get(color)
  }
  const light = (rgb) => {
    const [r, g, b] = rgb.map((v) => (v /= 255) <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b
  }
  const contrast = (a, b) => {
    const [x, y] = [light(a), light(b)].sort((m, n) => n - m)
    return (x + 0.05) / (y + 0.05)
  }
  const over = ([r, g, b, a], under) => [r, g, b].map((v, i) => v * a + under[i] * (1 - a))
  const inside = (box, outer) =>
    box.left >= outer.left - 2 && box.right <= outer.right + 2 && box.top >= outer.top - 2 && box.bottom <= outer.bottom + 2

  const failed = []
  const measure = []
  const check = (element, box, text, color) => {
    const style = getComputedStyle(element)
    const size = parseFloat(style.fontSize)
    const needed = size >= 24 || (size >= 18.66 && Number(style.fontWeight) >= 700) ? 3 : 4.5
    // Panels from the text outwards. `through` is the share of the scenery that still shows.
    const mixed = [0, 0, 0]
    let through = 1
    let picture = false
    for (let node = element; node && node !== document.documentElement; node = node.parentElement) {
      const own = getComputedStyle(node)
      if (!inside(box, node.getBoundingClientRect())) continue
      const [r, g, b, a] = rgba(own.backgroundColor)
      const alpha = a * Number(own.opacity)
      if (own.backgroundImage !== 'none' && through > 1 - solid) picture = true
      ;[r, g, b].forEach((v, i) => { mixed[i] += through * alpha * v })
      through *= 1 - alpha
      if (through <= 0.001) break
    }
    const label = `"${text.slice(0, 40)}" (${element.tagName.toLowerCase()}.${element.className?.baseVal ?? element.className})`
    if (picture || through > 1 - solid + 0.001) {
      measure.push({ label, needed, color: rgba(color), box: { x: box.left, y: box.top, width: box.width, height: box.height } })
      return
    }
    const worst = Math.min(...[0, 255].map((scenery) => {
      const behind = mixed.map((v) => v + through * scenery)
      return contrast(over(rgba(color), behind), behind)
    }))
    if (worst < needed) failed.push(`${label}: contrast ${worst.toFixed(2)}, needs ${needed}`)
  }

  const shown = (element) => element.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true })
    && !element.closest('svg, script, style, :disabled')
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT)
  while (walker.nextNode()) {
    const element = walker.currentNode.parentElement
    const text = walker.currentNode.textContent.trim()
    if (!text || !shown(element)) continue
    const range = document.createRange()
    range.selectNodeContents(walker.currentNode)
    const box = range.getBoundingClientRect()
    const holder = element.getBoundingClientRect()
    // Text kept only for screen readers is clipped to one pixel.
    if (box.width < 2 || box.height < 2 || holder.width < 2 || holder.height < 2) continue
    check(element, box, text, getComputedStyle(element).color)
  }
  for (const field of document.querySelectorAll('input:not([type=checkbox], [type=radio], [type=file]), textarea')) {
    const text = field.value || field.placeholder
    if (!text || !shown(field)) continue
    check(field, field.getBoundingClientRect(), text, getComputedStyle(field, field.value ? null : '::placeholder').color)
  }
  return { failed, measure }
}

/** Contrast of `color` (rgba) against the least favourable 5% of the pixels in `box`. */
const measurePixels = async ({ png, color, box }) => {
  const bitmap = await createImageBitmap(await (await fetch(`data:image/png;base64,${png}`)).blob())
  const canvas = new OffscreenCanvas(bitmap.width, bitmap.height).getContext('2d')
  canvas.drawImage(bitmap, 0, 0)
  const scale = bitmap.width / innerWidth
  const { data } = canvas.getImageData(
    Math.floor(box.x * scale), Math.floor(box.y * scale), Math.ceil(box.width * scale), Math.ceil(box.height * scale))
  const light = (rgb) => {
    const [r, g, b] = rgb.map((v) => (v /= 255) <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b
  }
  const ratios = []
  for (let i = 0; i < data.length; i += 4) {
    const behind = [data[i], data[i + 1], data[i + 2]]
    const front = light(behind.map((v, k) => color[k] * color[3] + v * (1 - color[3])))
    const back = light(behind)
    ratios.push((Math.max(front, back) + 0.05) / (Math.min(front, back) + 0.05))
  }
  return ratios.sort((a, b) => a - b)[Math.floor(ratios.length * 0.05)]
}

/** -> a description of every piece of visible text that may be hard to read against the scenery. */
export async function unreadableText(page) {
  const { failed, measure } = await page.evaluate(inspect, SOLID)
  for (const { label, needed, color, box } of measure) {
    const moved = await page.evaluate(({ y, height }) => {
      const before = window.scrollY
      if (y < 0 || y + height > innerHeight) window.scrollBy({ top: y - innerHeight / 2, behavior: 'instant' })
      return window.scrollY - before
    }, box)
    const style = await page.addStyleTag({ content: '* { -webkit-text-fill-color: transparent !important; text-shadow: none !important; caret-color: transparent !important }' })
    const png = (await page.screenshot()).toString('base64')
    await style.evaluate((node) => node.remove())
    const ratio = await page.evaluate(measurePixels, { png, color, box: { ...box, y: box.y - moved } })
    await page.evaluate((y) => window.scrollBy({ top: -y, behavior: 'instant' }), moved)
    if (!(ratio >= needed)) failed.push(`${label}: no solid panel behind it, measured contrast ${ratio?.toFixed(2)}, needs ${needed}`)
  }
  return failed
}
