import type { PyodideInterface } from 'pyodide'
import type { PyProxy } from 'pyodide/ffi'
import type { Engine } from './engine'

// The shuffle the simulated tree opens on: the same as the build bakes into the page (bake.ts) and as
// the page's worker starts from, so the engine takes over on the very frame already on screen
const SEED = 7

/** The engine as the page opens it, its files already put in Pyodide, started on the clock at t, and
 * its first frame's message. */
export function openEngine(pyodide: PyodideInterface, t: number): { engine: Engine; first: PyProxy } {
  const browser = pyodide.pyimport('browser')
  pyodide.runPython(`import random\nrandom.seed(${SEED})`)
  const engine: Engine = browser.Engine()
  engine.init(t)
  const first = engine.step(t)
  // from here on rolled afresh each visit
  pyodide.runPython('random.seed()')
  return { engine, first }
}
