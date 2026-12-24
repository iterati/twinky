import { loadPyodide } from 'pyodide'
import { putEngine } from './src/put'

// Starts the engine and steps a frame, notes which of the library's modules that took, then writes a
// zip of those alone, without their comments and docstrings. A codec is looked up by name only when
// text first asks for it, so the ones kept are listed: asking the page for any other fails. The modules
// are noted before zipfile and tokenize, which the engine doesn't need, are imported
const TRIM = String.raw`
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
import io, tokenize, zipfile
codecs = {f"encodings/{name}.py" for name in ("__init__", "aliases", "utf_8", "latin_1", "ascii")}

def strip(source):
    """The source without its comments and docstrings (and any other string on its own), every line
    where it was, so a traceback through it still names the line and shows it."""
    starts = [0]
    for line in io.StringIO(source):
        starts.append(starts[-1] + len(line))
    offset = lambda place: starts[place[0] - 1] + place[1]
    cuts = []
    code = []
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type == tokenize.COMMENT:
            before = source[:offset(token.start)].rstrip(" \t")
            cuts.append((len(before), offset(token.end), ""))
        elif token.type != tokenize.NL:
            code.append(token)
    opens = (tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT)
    for k, token in enumerate(code):
        if (token.type == tokenize.STRING and (k == 0 or code[k - 1].type in opens)
                and code[k + 1].type == tokenize.NEWLINE):
            start, end = offset(token.start), offset(token.end)
            # a 0 stands in, as a block can't be empty
            cuts.append((start, end, "0" + "\n" * source.count("\n", start, end)))
    for start, end, stand_in in sorted(cuts, reverse=True):
        source = source[:start] + stand_in + source[end:]
    return source

out = io.BytesIO()
with zipfile.ZipFile(library) as full, zipfile.ZipFile(out, "w") as trimmed:
    for entry in full.infolist():
        if entry.filename in loaded or entry.filename in codecs:
            trimmed.writestr(entry, strip(full.read(entry).decode()), compresslevel=9)
out.getvalue()
`

/** Pyodide's python_stdlib.zip cut to what the engine, of these files, loads, and stripped. */
export async function trimmedStdlib(files: Record<string, string>): Promise<Uint8Array> {
  const pyodide = await loadPyodide()
  putEngine(pyodide, files)
  const bytes = pyodide.runPython(TRIM)
  const zip = bytes.toJs() as Uint8Array
  bytes.destroy()
  return zip
}
