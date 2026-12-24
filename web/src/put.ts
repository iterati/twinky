import type { PyodideInterface } from 'pyodide'

// Where the engine's files go in Pyodide's own file system, and the folder it runs in, as twinky runs
// in the repo. Apart from engine.ts, as the build puts them too (stdlib.ts), where virtual:engine
// can't be imported
const HOME = '/twinky'

/** Writes the engine's files, by their path in the repo or under site-packages, and lets Python
 * import from them. */
export function putEngine(pyodide: PyodideInterface, files: Record<string, string>): void {
  for (const [path, source] of Object.entries(files)) {
    const file = `${HOME}/${path}`
    pyodide.FS.mkdirTree(file.slice(0, file.lastIndexOf('/')))
    pyodide.FS.writeFile(file, source)
  }
  pyodide.runPython(`import os, sys\nsys.path.insert(0, ${JSON.stringify(HOME)})\nos.chdir(${JSON.stringify(HOME)})`)
}
