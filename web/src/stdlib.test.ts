import { mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { loadPyodide } from 'pyodide'
import files from 'virtual:engine'
import { afterAll, beforeAll, describe, expect, it } from 'vitest'
import { trimmedStdlib } from '../stdlib'
import { installEngine, type Engine } from './engine'
import type { State } from './remote/remote'

// Every command the page can send, on every pattern, by the page's engine with the build's trimmed
// Python library alone: a module it needs and the trim left out fails here, not on the page

describe('the trimmed Python library', () => {
  let dir: string
  let engine: Engine
  let state: State
  let time = 1000

  // a frame, long enough after the last for a change to have run
  function step() {
    time += 10
    engine.step(time).destroy()
    const changed = engine.changed_state()
    if (changed !== undefined) state = JSON.parse(changed).state
  }

  function send(command: string, rest: object = {}) {
    engine.command(JSON.stringify({ command, ...rest }))
    step()
  }

  beforeAll(async () => {
    dir = mkdtempSync(join(tmpdir(), 'twinky-stdlib-'))
    const zip = join(dir, 'python_stdlib.zip')
    writeFileSync(zip, await trimmedStdlib(files))
    const pyodide = await loadPyodide({ stdLibURL: zip })
    installEngine(pyodide)
    engine = pyodide.pyimport('browser').Engine()
    // the same knobs rolled each run
    pyodide.runPython('import random\nrandom.seed(7)')
    engine.init(time)
    step()
  }, 120_000)

  afterAll(() => {
    engine?.destroy()
    rmSync(dir, { recursive: true, force: true })
  })

  it('runs every command on every pattern', { timeout: 300_000 }, () => {
    expect(state.patterns).toHaveLength(13)
    // the patterns share their layers, and a control's options need running only once: by feature,
    // name and options, as a layer's range differs from one pattern to another
    const swept = new Set<string>()
    for (const [to, pattern] of state.patterns.entries()) {
      send('switch', { to })
      expect(state.pattern).toBe(pattern)
      // Music is listed last
      for (let feature = 0; feature < state.features.length; feature++) {
        const on = { pattern, feature }
        send('randomize', on)
        send('pin', on)
        send('pin', on)
        // by name, and found again after each command, as a switch flipped shows and hides the others
        const find = (name: string) => state.features[feature].controls.findIndex((c) => c.name === name)
        for (const { name, options, pick } of state.features[feature].controls) {
          const key = JSON.stringify([state.features[feature].name, name, options])
          if (swept.has(key) || find(name) < 0) continue
          swept.add(key)
          const set = (option: number) => {
            const control = find(name)
            if (control < 0) return
            send('set', { ...on, control, name, option })
            // a few hide with their own setting, as Rainbow Storm's Rainbow Curved can
            const now = find(name)
            if (now >= 0) expect(state.features[feature].controls[now].pick).toBe(option)
          }
          options.forEach((_, option) => set(option))
          for (const by of [-1, 1]) {
            const control = find(name)
            if (control >= 0) send('change', { ...on, control, name, step: by })
          }
          // as it was, so a switch left off doesn't hide the controls still to come
          set(pick)
        }
      }
      send('randomize')
      send('save')
    }
    send('save music')
    send('random')
    send('spin', { angle: 0.25 })
    for (const command of ['pace', 'reach']) {
      for (const by of [1, -1]) send(command, { step: by })
    }
    for (const command of ['pause', 'nudge', 'back', 'stay', 'pause']) send(command)
    // the walk on, a frame every 10 seconds, through its own changes
    for (let k = 0; k < 200; k++) step()
    // and a command that fails still says why
    expect(() => send('nothing', { pattern: state.pattern, feature: 0 })).toThrow("No command 'nothing'")
    // a traceback through the stripped library still names the file and line, and shows the line
    expect(() => engine.command('?')).toThrow(
      /File "\/lib\/python\d+\.zip\/json\/decoder\.py", line \d+, in raw_decode\s+raise JSONDecodeError\("Expecting value"/,
    )
  })
})
