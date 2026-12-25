// pattern_films.py's other half: plays each <slug>.json in the folder given (the layout's message and
// the frames') into the page's 3D tree, on a page of its own in headless Chromium, and writes its
// pictures, one a frame, to <slug>.pictures.json
import { readdirSync, readFileSync, writeFileSync } from 'node:fs'
import { createServer as createNetServer } from 'node:net'
import { join } from 'node:path'
import puppeteer from 'puppeteer-core'
import { createServer, type Plugin } from 'vite'
import { chromium } from '../web/src/chromium.ts'

const FRAME = 1000 / 16

type Page = Window & {
  show?: (layout: string) => void
  play: (frame: ArrayBuffer) => void
  frames_due: FrameRequestCallback[]
}

/** /films.html, the 3D tree alone, filling it: window.show gives it the layout's message and
 * window.play a frame's. */
function filmsPage(): Plugin {
  const entry = '\0films-entry.js'
  return {
    name: 'films-page',
    resolveId: (source) => (source === '/films-entry.js' ? entry : undefined),
    load: (id) =>
      id === entry
        ? `import { createElement } from 'react'
           import { createRoot } from 'react-dom/client'
           import Tree from '/src/Tree.tsx'
           import { decodeFrame } from '/src/frame.ts'
           const colors = {}
           window.show = (message) => {
             const { layout } = JSON.parse(message)
             colors.current = new Float32Array(layout.length * 3)
             createRoot(document.getElementById('root')).render(createElement(Tree, { layout, colors }))
           }
           window.play = (frame) => decodeFrame(frame, colors.current)`
        : undefined,
    configureServer(server) {
      server.middlewares.use('/films.html', (_, response) => {
        const html =
          '<!doctype html><style>body { margin: 0 } #root, .tree3d { width: 100vw; height: 100vh } ' +
          'canvas { display: block }</style><div id="root"></div><script type="module" src="/films-entry.js"></script>'
        void server.transformIndexHtml('/films.html', html).then((page) => {
          response.setHeader('Content-Type', 'text/html')
          response.end(page)
        })
      })
    },
  }
}

const work = process.argv[2]
const port = await new Promise<number>((resolve) => {
  const probe = createNetServer().listen(0, () => {
    const { port } = probe.address() as { port: number }
    probe.close(() => resolve(port))
  })
})
const server = await createServer({
  logLevel: 'error',
  server: { port },
  plugins: [filmsPage()],
  // met only as the page first loads, it would be bundled then and reload the page
  optimizeDeps: { include: ['react-dom/client'] },
})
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
    })
    await page.goto(new URL('films.html', server.resolvedUrls!.local[0]).href)
    await page.waitForFunction(() => (window as unknown as Page).show !== undefined)
    await page.evaluate((message) => (window as unknown as Page).show!(message), layout)
    await page.waitForSelector('canvas')
    const pictures = await page.evaluate(
      (messages: string[], step: number) => {
        const w = window as unknown as Page
        const start = performance.now()
        return messages.map((message, i) => {
          w.play(Uint8Array.from(atob(message), (c) => c.charCodeAt(0)).buffer)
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
