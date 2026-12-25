import { useCallback, useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { createRoot } from 'react-dom/client'
import opening from 'virtual:opening'
import { decodeFrame, type Layout } from './frame'
import Listen from './Listen'
import type { State } from './remote/remote'
import Simulated from './Simulated'
import Tree from './Tree'

// Gets the DJ page (index.html, whose own script draws it) its messages: from twinky.py's sockets, or
// with no twinky.py to answer, from twinky's engine in a worker, which sends the same ones and takes
// the remote's commands

declare global {
  interface Window {
    dj: {
      receive: (data: string | ArrayBuffer) => void
      simulate: () => void
    }
  }
}

// While twinky is down a live page waits with plain page requests, not sockets: the browser throttles a
// page whose sockets keep failing, and makes it wait long after twinky is back. And how often a
// simulated page looks for twinky
const WAIT = 1500
const LOOK_AGAIN = 5000
const OPENING_FRAME = Uint8Array.from(atob(opening.frame), (c) => c.charCodeAt(0)).buffer
// a page from the site, over HTTPS, has no twinky to find
const local = location.protocol !== 'https:'

const element = (id: string) => document.getElementById(id)!

function socket(path: string): WebSocket {
  const ws = new WebSocket(`ws://${location.host}${path}`)
  ws.binaryType = 'arraybuffer'
  ws.onmessage = (event: MessageEvent<string | ArrayBuffer>) => window.dj.receive(event.data)
  return ws
}

// when twinky answers again the page reloads, so it opens each socket once and has any new version of itself
let waiting = false
async function waitForTwinky() {
  if (waiting) return
  waiting = true
  for (;;) {
    await new Promise((done) => setTimeout(done, WAIT))
    try {
      if ((await fetch(location.pathname, { cache: 'no-store' })).ok) return location.reload()
    } catch {
      // still down
    }
  }
}

/** The page with no twinky.py: the 3D tree where the page's small one is, and beside the controllers,
 * which are hardware, the pattern picker and knobs to play it with. */
function Simulation() {
  const [layout, setLayout] = useState<Layout | null>(null)
  const [state, setState] = useState<State | null>(null)
  const [error, setError] = useState<string | null>(null)
  // R, G, B a light, written as each frame comes and drawn on the next animation frame
  const colors = useRef(new Float32Array(0))
  const worker = useRef<Worker | null>(null)

  useEffect(() => {
    window.dj.simulate()
    let shown = '' // the layout's message on screen
    const receive = (data: string | ArrayBuffer) => {
      window.dj.receive(data)
      if (typeof data !== 'string') {
        decodeFrame(data, colors.current)
        return
      }
      const message = JSON.parse(data) as { layout?: Layout; state?: State; error?: string }
      // the same layout again keeps the tree and its camera as they are
      if (message.layout && data !== shown) {
        shown = data
        colors.current = new Float32Array(message.layout.length * 3)
        setLayout(message.layout)
      }
      if (message.state) setState(message.state)
      if (message.error) setError(message.error)
    }
    // the baked tree until the engine, which opens on it, plays on
    receive(opening.layout)
    receive(OPENING_FRAME)
    const w = new Worker(new URL('./engine.worker.ts', import.meta.url), { type: 'module' })
    w.onmessage = (event: MessageEvent<string | ArrayBuffer>) => receive(event.data)
    // a worker that never loads
    w.onerror = (event) => setError(event.message || 'the engine did not load')
    worker.current = w
    const look = local
      ? setInterval(() => {
          const probe = socket('/ws')
          probe.onmessage = () => location.reload()
        }, LOOK_AGAIN)
      : undefined
    return () => {
      clearInterval(look)
      w.terminate()
    }
  }, [])

  const send = useCallback((message: string) => worker.current?.postMessage(message), [])

  return (
    <>
      {layout && createPortal(<Tree layout={layout} colors={colors} />, element('tree3d'))}
      {createPortal(<span className="listen">Listening needs twinky.py</span>, element('listen'))}
      <p className="status">
        Simulated tree: no twinky.py answered. Run twinky.py to play your tree live, with its controllers.
        {error ? ` It failed: ${error}` : !state && ' Starting it.'}
      </p>
      {state && <Simulated state={state} send={send} />}
    </>
  )
}

const simulate = () => createRoot(element('sim')).render(<Simulation />)

function connect() {
  const frames = socket('/ws')
  let answered = false
  frames.onmessage = (event: MessageEvent<string | ArrayBuffer>) => {
    if (!answered) {
      answered = true
      socket('/ws?remote').onclose = waitForTwinky
      const send = (message: string) => {
        if (frames.readyState === WebSocket.OPEN) frames.send(message)
      }
      createRoot(element('listen')).render(<Listen send={send} />)
    }
    window.dj.receive(event.data)
  }
  frames.onclose = () => (answered ? waitForTwinky() : simulate())
}

if (local) connect()
else simulate()
