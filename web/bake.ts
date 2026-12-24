import { loadPyodide } from 'pyodide'
import { openEngine } from './src/open'
import { putEngine } from './src/put'

/** What the page shows while its engine loads: the layout's message and the first frame's (base64),
 * as that engine, of these files, will send them. */
export async function bakeOpening(files: Record<string, string>): Promise<{ layout: string; frame: string }> {
  const pyodide = await loadPyodide()
  putEngine(pyodide, files)
  const { engine, first } = openEngine(pyodide, 0)
  const opening = {
    layout: engine.layout,
    frame: Buffer.from(first.toJs() as Uint8Array).toString('base64'),
  }
  first.destroy()
  engine.destroy()
  return opening
}
