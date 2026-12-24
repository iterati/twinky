import { loadPyodide } from 'pyodide'
import opening from 'virtual:opening'
import { expect, it } from 'vitest'
import { frameMessage, installEngine } from './engine'
import { openEngine } from './open'

// in a Python of its own, as the page's worker is: nothing the build's run left behind
it('bakes the layout and frame the engine opens with, whenever it is opened', { timeout: 60_000 }, async () => {
  const pyodide = await loadPyodide()
  installEngine(pyodide)
  const { engine, first } = openEngine(pyodide, Date.now() / 1000)
  expect(opening.layout).toBe(engine.layout)
  const frame = new Uint8Array(frameMessage(first))
  expect(Buffer.from(opening.frame, 'base64').equals(frame)).toBe(true)
  expect(frame.subarray(4).some((byte) => byte > 0)).toBe(true)
  engine.destroy()
})
