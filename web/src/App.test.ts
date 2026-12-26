import { mkdtempSync, rmSync } from 'node:fs'
import { createServer } from 'node:net'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import puppeteer, { type Browser, type Page } from 'puppeteer-core'
import { build, createServer as createDevServer, preview, type PreviewServer, type ViteDevServer } from 'vite'
import { afterAll, beforeAll, describe, expect, it } from 'vitest'
import { chromium } from './chromium'

// The DJ page with no twinky, built and from the dev server: its /ws passed to a port nothing listens on,
// in headless Chromium

async function freePort(): Promise<number> {
  return new Promise((resolve) => {
    const server = createServer().listen(0, () => {
      const { port } = server.address() as { port: number }
      server.close(() => resolve(port))
    })
  })
}

/** The share of the 3D tree's part of the page that is lit, from a screenshot of it. */
async function lit(page: Page): Promise<number> {
  return page.evaluate(
    async (shot: string) => {
      const image = new Image()
      image.src = `data:image/png;base64,${shot}`
      await image.decode()
      const canvas = new OffscreenCanvas(image.width, image.height)
      const context = canvas.getContext('2d')!
      context.drawImage(image, 0, 0)
      const { data } = context.getImageData(0, 0, image.width, image.height)
      let count = 0
      for (let i = 0; i < data.length; i += 4) if (data[i] + data[i + 1] + data[i + 2] > 60) count++
      return count / (data.length / 4)
    },
    await (await page.$('#tree3d'))!.screenshot({ encoding: 'base64' }),
  )
}

describe('the page with no twinky', () => {
  let dist: string
  let server: PreviewServer
  let browser: Browser
  let page: Page

  beforeAll(async () => {
    dist = mkdtempSync(join(tmpdir(), 'twinky-dist-'))
    await build({ logLevel: 'silent', build: { outDir: dist, emptyOutDir: true } })
    const nothing = await freePort()
    server = await preview({
      logLevel: 'silent',
      build: { outDir: dist },
      preview: { port: await freePort(), proxy: { '/ws': { target: `ws://localhost:${nothing}`, ws: true } } },
    })
    browser = await puppeteer.launch({
      executablePath: chromium(),
      args: ['--no-sandbox', '--enable-unsafe-swiftshader'],
    })
    page = await browser.newPage()
    await page.setViewport({ width: 1280, height: 800 })
    await page.goto(server.resolvedUrls!.local[0])
  }, 120_000)

  afterAll(async () => {
    await browser?.close()
    await server?.close()
    rmSync(dist, { recursive: true, force: true })
  }, 120_000)

  it('draws the baked tree with Pyodide never answering', { timeout: 60_000 }, async () => {
    let asked = 0
    const stalled = await preview({
      logLevel: 'silent',
      build: { outDir: dist },
      preview: { port: await freePort() },
      plugins: [
        {
          name: 'stall-pyodide',
          configurePreviewServer(s) {
            s.middlewares.use('/pyodide', () => asked++)
          },
        },
      ],
    })
    const waiting = await browser.newPage()
    try {
      await waiting.setViewport({ width: 1280, height: 800 })
      // no /ws here, so the page simulates once its try fails
      await waiting.goto(stalled.resolvedUrls!.local[0])
      await expect.poll(() => asked, { timeout: 30_000 }).toBeGreaterThan(0)
      await waiting.waitForSelector('#tree3d canvas')
      await expect.poll(() => lit(waiting), { timeout: 10_000 }).toBeGreaterThan(0.002)
      expect(await waiting.$eval('#sim .status', (s) => s.textContent)).toContain('Starting it.')
      expect(await waiting.$('select[aria-label="Pattern"]')).toBeNull()
    } finally {
      await waiting.close()
      const http = stalled.httpServer as import('node:http').Server
      http.closeAllConnections()
      await stalled.close()
    }
  })

  it('simulates the tree, says so, and draws it', { timeout: 60_000 }, async () => {
    await page.waitForSelector('select[aria-label="Pattern"]', { timeout: 50_000 })
    const text = (selector: string) => page.$eval(selector, (s) => s.textContent)
    expect(await text('#sim .status')).toContain(
      'Simulated tree: no twinky.py answered. Run twinky.py to play your tree live',
    )
    expect(await text('.listen')).toContain('needs twinky.py')
    expect(await text('#djHint')).toBe('needs a DJ2GO2 and twinky.py')
    expect(await text('#xHint')).toBe('needs an X-Touch Mini and twinky.py')
    // the engine's state has reached the DJ page's own drawing, not only the picker
    await page.waitForFunction(() => document.querySelector('#doing')?.textContent?.startsWith('Playing Basic Bitch'))
    await new Promise((resolve) => setTimeout(resolve, 1000))
    expect(await lit(page)).toBeGreaterThan(0.002)
  })

  it('switches patterns from the picker', { timeout: 60_000 }, async () => {
    const pattern = 'select[aria-label="Pattern"]'
    const aurora = await page.$eval(pattern, (s) =>
      [...(s as HTMLSelectElement).options].findIndex((o) => o.text === 'Aurora'),
    )
    expect(aurora).toBeGreaterThan(0)
    await page.select(pattern, String(aurora))
    await page.waitForFunction(() => document.querySelector('.simulated .to')?.textContent === 'changing to Aurora')
    // a change lasts 6 seconds
    await page.waitForFunction(
      (selector: string) => {
        const s = document.querySelector(selector) as HTMLSelectElement
        return s.options[s.selectedIndex].text === 'Aurora' && !document.querySelector('.simulated .to')
      },
      { timeout: 20_000 },
      pattern,
    )
    expect(await page.$$eval('.simulated legend', (ls) => ls.map((l) => l.textContent))).toContain('Aurora')
  })

  // on Aurora, which has no save, so the walk moves its knobs
  it('walks the simulated tree from the Walk card, and pins a feature', { timeout: 60_000 }, async () => {
    const back = '.simulated .walk-steps button:first-child'
    const attribute = (selector: string, name: string, value: string | null) =>
      page.waitForFunction(
        (s: string, n: string, v: string | null) => document.querySelector(s)?.getAttribute(n) === v,
        {},
        selector,
        name,
        value,
      )
    // the rotation starts paused, as twinky --sim does
    await attribute('.simulated [aria-label="Walk On"]', 'aria-checked', 'false')
    await attribute(back, 'disabled', '')
    // Stay before Nudge: 3% of steps change the pattern (walk.py CHANGE), and Aurora' pin with it
    await page.click('.simulated [aria-label="Walk Stay"]')
    await attribute('.simulated [aria-label="Walk Stay"]', 'aria-checked', 'true')
    await page.click('.simulated .walk-steps button:last-child') // Nudge
    await attribute(back, 'disabled', null)
    await page.click(back)
    await attribute(back, 'disabled', '')
    await page.click('.simulated [aria-label="Pace up"]')
    await page.waitForFunction(() =>
      [...document.querySelectorAll('.simulated .stepper .value')].some((v) => v.textContent === 'Pace: brisk'),
    )
    for (const [label, name] of [
      ['Pin Aurora', 'aria-pressed'],
      ['Walk On', 'aria-checked'],
    ]) {
      await page.click(`.simulated [aria-label="${label}"]`)
      await attribute(`.simulated [aria-label="${label}"]`, name, 'true')
    }
  })
})

// the dev server serves Pyodide itself, not as the build does, so the engine has to start from it too
describe('the dev server with no twinky', () => {
  let cache: string
  let server: ViteDevServer
  let browser: Browser

  beforeAll(async () => {
    // a cache of its own: Listen.test's dev server, running beside this one, would rewrite the shared one
    cache = mkdtempSync(join(tmpdir(), 'twinky-vite-'))
    const nothing = await freePort()
    server = await createDevServer({
      logLevel: 'silent',
      cacheDir: cache,
      server: { port: await freePort(), proxy: { '/ws': { target: `ws://localhost:${nothing}`, ws: true } } },
    })
    await server.listen()
    browser = await puppeteer.launch({
      executablePath: chromium(),
      args: ['--no-sandbox', '--enable-unsafe-swiftshader'],
    })
  }, 60_000)

  afterAll(async () => {
    await browser?.close()
    await server?.close()
    rmSync(cache, { recursive: true, force: true })
    // closing takes about 0.1 s (nearly all the browser), but in one full run it passed the 10 s default
  }, 60_000)

  it('starts the engine and offers the patterns', { timeout: 60_000 }, async () => {
    const page = await browser.newPage()
    // no 30 s limit of goto's own: the page loads only once the dev server has baked the opening and made its
    // dependencies, which passed it on a loaded machine. The test's timeout still bounds it
    await page.goto(server.resolvedUrls!.local[0], { timeout: 0 })
    await page.waitForSelector('select[aria-label="Pattern"]', { timeout: 50_000 })
  })
})
