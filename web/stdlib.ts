import { loadPyodide } from 'pyodide'
import { putEngine } from './src/put'

// Starts the engine and steps a frame, notes which of the library's modules that took, then writes a
// zip of those alone. encodings/ whole, as a codec is looked up by name only when text first asks for
// it. The modules are noted before zipfile, which the engine doesn't need, is imported
const TRIM = `
import sys, browser
engine = browser.Engine()
engine.init(0.0)
engine.step(0.0)
engine.changed_state()
library = next(path for path in sys.path if path.endswith(".zip"))
loaded = {
    file[len(library) + 1:]
    for module in list(sys.modules.values())
    if (file := getattr(module, "__file__", None) or "").startswith(library + "/")
}
import io, zipfile
out = io.BytesIO()
with zipfile.ZipFile(library) as full, zipfile.ZipFile(out, "w") as trimmed:
    for entry in full.infolist():
        if entry.filename in loaded or entry.filename.startswith("encodings/"):
            trimmed.writestr(entry, full.read(entry))
out.getvalue()
`

/** Pyodide's python_stdlib.zip cut to what the engine, of these files, loads. */
export async function trimmedStdlib(files: Record<string, string>): Promise<Uint8Array> {
  const pyodide = await loadPyodide()
  putEngine(pyodide, files)
  const bytes = pyodide.runPython(TRIM)
  const zip = bytes.toJs() as Uint8Array
  bytes.destroy()
  return zip
}
