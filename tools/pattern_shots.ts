// pattern_films.py's other half: plays each <slug>.json in the folder given (the layout's message and
// the frames') into the page, in headless Chromium, and writes its 3D view's pictures, one a frame,
// to <slug>.pictures.json
import { readdirSync, readFileSync, writeFileSync } from 'node:fs'
import { createServer as createNetServer } from 'node:net'
import { join } from 'node:path'
import puppeteer from 'puppeteer-core'
import { createServer } from 'vite'
import { chromium } from '../web/src/chromium.ts'

const FRAME = 1000 / 16

type Page = Window & {
  twinky?: { onmessage: (event: { data: string | ArrayBuffer }) => void }
  frames_due: FrameRequestCallback[]
}

const work = process.argv[2]
const port = await new Promise<number>((resolve) => {
  const probe = createNetServer().listen(0, () => {
    const { port } = probe.address() as { port: number }
    probe.close(() => resolve(port))
  })
})
const server = await createServer({ logLevel: 'error', server: { port } })
await server.listen()
const browser = await puppeteer.launch({ executablePath: chromium(), args: ['--no-sandbox'] })
try {
  for (const file of readdirSync(work).filter((name) => name.endsWith('.json'))) {
    const { layout, frames } = JSON.parse(readFileSync(join(work, file), 'utf8')) as {
      layout: string
      frames: string[]
    }
    const page = await browser.newPage()
    await page.setViewport({ width: 600, height: 720 })
    await page.evaluateOnNewDocument(() => {
      const w = window as unknown as Page
      // the page draws when told to, so the tree turns one frame's worth between pictures
      w.frames_due = []
      window.requestAnimationFrame = (callback) => w.frames_due.push(callback)
      // twinky's socket answered from here; vite's own stays real
      const Real = window.WebSocket
      window.WebSocket = new Proxy(Real, {
        construct(target, [url, protocols]: [string, string?]) {
          if (!url.endsWith('/ws')) return new target(url, protocols)
          const socket = { send: () => {}, close: () => {} }
          w.twinky = socket as unknown as Page['twinky']
          return socket
        },
      })
    })
    await page.goto(server.resolvedUrls!.local[0])
    await page.waitForFunction(() => (window as unknown as Page).twinky !== undefined)
    await page.evaluate((message) => (window as unknown as Page).twinky!.onmessage({ data: message }), layout)
    await page.waitForSelector('canvas')
    const pictures = await page.evaluate(
      (messages: string[], step: number) => {
        const w = window as unknown as Page
        const start = performance.now()
        return messages.map((message, i) => {
          w.twinky!.onmessage({ data: Uint8Array.from(atob(message), (c) => c.charCodeAt(0)).buffer })
          for (const draw of w.frames_due.splice(0)) draw(start + i * step)
          // read in the task that drew it, before the drawing buffer is cleared
          return document.querySelector('canvas')!.toDataURL('image/png').split(',')[1]
        })
      },
      frames,
      FRAME,
    )
    writeFileSync(join(work, file.replace('.json', '.pictures.json')), JSON.stringify(pictures))
    await page.close()
  }
} finally {
  await browser.close()
  await server.close()
}
