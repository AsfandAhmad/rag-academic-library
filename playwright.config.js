import { defineConfig } from '@playwright/test'

// Tests run against the production build, which is what readers get and loads much faster.
// Mocked runs use their own port. LIVE=1 also starts the real backend; its page must be on
// localhost:3001 because the API only accepts known origins.
const LIVE = Boolean(process.env.LIVE)
const PORT = LIVE ? 3001 : Number(process.env.E2E_PORT || 4310)
const API_PORT = 8972
const PYTHON = process.env.PYTHON || 'python3'

const desktop = { viewport: { width: 1280, height: 800 } }
const mobile = { viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true }

// WebGL without a graphics card. It slows every page down, so only the 3D tests ask for it.
const GRAPHICS = ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader']

const OUT = '../node_modules/.e2e-build'
const site = {
  command: `npx vite build --outDir ${OUT} && npx vite preview --outDir ${OUT} --port ${PORT} --strictPort`,
  url: `http://localhost:${PORT}`,
  env: { VITE_API_URL: `http://127.0.0.1:${API_PORT}` },
  timeout: 120_000,
  reuseExistingServer: false,
}

export default defineConfig({
  testDir: './e2e',
  testMatch: LIVE ? 'live.spec.js' : ['auth', 'ask', 'library', 'settings', 'pages', 'admin'].map((name) => `${name}.spec.js`),
  timeout: LIVE ? 240_000 : 30_000,
  expect: { timeout: 7_000 },
  workers: Number(process.env.E2E_WORKERS || 3),
  fullyParallel: true,
  forbidOnly: Boolean(process.env.CI),
  reporter: [['list']],
  use: {
    baseURL: `http://localhost:${PORT}`,
    actionTimeout: 7_000,
    channel: 'chrome',
    contextOptions: { reducedMotion: 'reduce' },
    screenshot: 'only-on-failure',
  },
  projects: LIVE
    ? [{ name: 'live', use: { ...desktop, theme: 'dark' } }]
    : [
        { name: 'desktop-night', use: { ...desktop, theme: 'dark' } },
        { name: 'desktop-day', use: { ...desktop, theme: 'light' } },
        { name: 'mobile-night', use: { ...mobile, theme: 'dark' } },
        { name: 'mobile-day', use: { ...mobile, theme: 'light' } },
        { name: 'layout', testMatch: ['layout.spec.js', 'readable.spec.js'], use: desktop },
        // Everything above asks for reduced motion, which turns 3D off. This is what most people see.
        {
          // One scene at a time: drawn without a graphics card, two at once are too slow to photograph.
          name: 'motion', testMatch: 'motion.spec.js', fullyParallel: false,
          use: { ...desktop, actionTimeout: 20_000, contextOptions: { reducedMotion: 'no-preference' }, launchOptions: { args: GRAPHICS } },
        },
        { name: 'reduced-motion', testMatch: 'fallback.spec.js', use: { ...desktop, launchOptions: { args: GRAPHICS } } },
        {
          name: 'no-webgl', testMatch: 'fallback.spec.js',
          use: { ...desktop, contextOptions: { reducedMotion: 'no-preference' }, launchOptions: { args: ['--disable-3d-apis'] } },
        },
      ],
  webServer: LIVE
    ? [
        { command: `${PYTHON} eval/serve.py --port ${API_PORT}`, url: `http://127.0.0.1:${API_PORT}/health`, timeout: 180_000 },
        site,
      ]
    : site,
})
