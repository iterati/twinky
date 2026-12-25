import { existsSync, readdirSync, readFileSync } from 'node:fs'
// forward slashes on Windows too, as the engine's files go to Pyodide by these paths
import { join } from 'node:path/posix'
import { defineConfig, type Plugin } from 'vite'
import react from '@vitejs/plugin-react'
import { bakeOpening } from './web/bake'
import { trimmedStdlib } from './web/stdlib'

const ROOT = import.meta.dirname
// what reaches for the device, the MIDI controller, the server's sockets and threads, or the TUI, which the page's engine
// leaves to twinky.py
const OUT_OF_PAGE = ['device.py', 'midi.py', 'server.py', 'twinky.py']
// Pyodide's own files, which the page's engine loads from the build, never a CDN
const PYODIDE = join(ROOT, 'node_modules', 'pyodide')
const PYODIDE_FILES = ['pyodide.asm.js', 'pyodide.asm.wasm', 'python_stdlib.zip', 'pyodide-lock.json']

function list(dir: string, test: (name: string) => boolean): string[] {
  return existsSync(join(ROOT, dir))
    ? readdirSync(join(ROOT, dir))
        .filter(test)
        .map((name) => join(dir, name))
    : []
}

/** The files the page's engine runs, by their path in the repo or under site-packages: twinky's .py
 * but those, the layouts, the looks and the saves, and from .venv pytweening and xled_plus's
 * colours, which are pure Python. */
function engineFiles(): Record<string, string> {
  // a venv on Windows has no python3.x folder
  const python =
    process.platform === 'win32' ? join('.venv', 'Lib') : list('.venv/lib', (name) => name.startsWith('python'))[0]
  const site = python && join(python, 'site-packages')
  if (!site || !existsSync(join(ROOT, site))) {
    throw new Error('No site-packages in .venv: make the venv and install requirements.txt (README)')
  }
  const paths = [
    ...list('.', (name) => name.endsWith('.py') && !OUT_OF_PAGE.includes(name)),
    ...['layouts', 'looks', 'saves'].flatMap((dir) => list(dir, (name) => name.endsWith('.json'))),
  ]
  const packages = [
    ...list(join(site, 'pytweening'), (name) => name.endsWith('.py')),
    join(site, 'xled_plus', '__init__.py'),
    join(site, 'xled_plus', 'ledcolor.py'),
  ]
  return Object.fromEntries([
    ...paths.map((path) => [path, readFileSync(join(ROOT, path), 'utf8')]),
    ...packages.map((path) => [path.slice(site.length + 1), readFileSync(join(ROOT, path), 'utf8')]),
  ])
}

/** virtual:engine, the engine's files, read as the page builds, and virtual:opening, what that engine
 * opens with. */
function engine(): Plugin {
  const ids = ['virtual:engine', 'virtual:opening']
  return {
    name: 'twinky-engine',
    resolveId: (source) => (ids.includes(source) ? '\0' + source : undefined),
    async load(source) {
      const id = ids.find((id) => source === '\0' + id)
      if (!id) return
      const files = engineFiles()
      for (const path of Object.keys(files)) if (existsSync(join(ROOT, path))) this.addWatchFile(join(ROOT, path))
      return `export default ${JSON.stringify(id === 'virtual:opening' ? await bakeOpening(files) : files)}`
    },
  }
}

/** Pyodide's lock file with no packages listed: the engine installs none, and the list is most of it. */
function emptyLock(): string {
  const { info } = JSON.parse(readFileSync(join(PYODIDE, 'pyodide-lock.json'), 'utf8'))
  return JSON.stringify({ info, packages: {} }, null, 2)
}

/** Pyodide at pyodide/ beside the pages, served by the dev server and copied into the build, which
 * trims its Python library to what the engine loads and empties its lock file. */
function pyodide(): Plugin {
  return {
    name: 'twinky-pyodide',
    configureServer(server) {
      server.middlewares.use('/pyodide', (request, response, next) => {
        const name = (request.url ?? '').slice(1).split('?')[0]
        if (!PYODIDE_FILES.includes(name)) return next()
        // Chrome refuses to import pyodide.asm.js unless it arrives as JavaScript
        const type = name.endsWith('.js') ? 'text/javascript' : 'application/octet-stream'
        response.setHeader('Content-Type', name.endsWith('.wasm') ? 'application/wasm' : type)
        response.end(readFileSync(join(PYODIDE, name)))
      })
    },
    async generateBundle() {
      for (const name of PYODIDE_FILES) {
        const source =
          name === 'python_stdlib.zip'
            ? await trimmedStdlib(engineFiles())
            : name === 'pyodide-lock.json'
              ? emptyLock()
              : readFileSync(join(PYODIDE, name))
        this.emitFile({ type: 'asset', fileName: `pyodide/${name}`, source })
      }
    },
  }
}

export default defineConfig({
  root: 'web',
  // relative, so the pages work from any folder, such as the site's /twinky/
  base: './',
  plugins: [react(), engine(), pyodide()],
  worker: { format: 'es', plugins: () => [engine()] },
  optimizeDeps: { exclude: ['pyodide'] },
  build: {
    outDir: 'dist',
    // three is most of the simulator, which twinky serves locally, so one big chunk is fine
    chunkSizeWarningLimit: 1000,
    // the simulator at /, the remote at /remote, and the DJ page's Listen panel
    rollupOptions: {
      input: {
        main: 'web/index.html',
        remote: 'web/remote/index.html',
        'dj-listen': 'web/src/dj-listen.tsx',
      },
      output: {
        // pages/dj.html is not built, so it loads the panel by a name with no hash
        entryFileNames: (chunk) => (chunk.name === 'dj-listen' ? 'dj-listen.js' : 'assets/[name]-[hash].js'),
      },
    },
  },
  server: {
    proxy: { '/ws': { target: 'ws://localhost:8016', ws: true } },
  },
})
