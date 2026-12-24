import { loadPyodide } from 'pyodide'
import type opening from 'virtual:opening'
import { openEngine } from './src/open'
import { putEngine } from './src/put'

/** The engine of these files, in a Python of the build's own, opened as the page's worker opens it: for
 * the baked opening, and for the library's trim (stdlib.ts). */
export async function buildEngine(files: Record<string, string>) {
  const pyodide = await loadPyodide()
  putEngine(pyodide, files)
  return { pyodide, ...openEngine(pyodide, 0) }
}

/** What the page shows while its engine loads: the layout's message and the first frame's (base64),
 * as that engine will send them. */
export async function bakeOpening(files: Record<string, string>): Promise<typeof opening> {
  const { engine, first } = await buildEngine(files)
  const baked = {
    layout: engine.layout,
    frame: Buffer.from(first.toJs() as Uint8Array).toString('base64'),
  }
  first.destroy()
  engine.destroy()
  return baked
}
