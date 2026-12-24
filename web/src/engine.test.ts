import { execFileSync } from 'node:child_process'
import { fileURLToPath } from 'node:url'
import { loadPyodide, type PyodideInterface } from 'pyodide'
import type { PyProxy } from 'pyodide/ffi'
import { beforeAll, describe, expect, it } from 'vitest'
import { frameMessage, installEngine, type Engine } from './engine'

const REPO = fileURLToPath(new URL('../..', import.meta.url))
const PYTHON = process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python'
const T0 = 1000
const STEPS = 112
// How far a byte of the page's frames may be from twinky --sim's: not at all, but 1 on Windows (client,
// 2026-12-24). Measured there on 2026-12-24 with the whole Python library, bytes differing of 358848,
// each by 1 at most: Basic Bitch 5310, Galaxus 0, Wash 2549, Slices 2549, Hidden Field 3432,
// Fireworks 2617, Lava lamp 2607. The reason is a guess, not proven: floats round differently in
// Windows' CPython than on the Mac, whose rounding the page's Python matches
const BYTE_TOLERANCE = process.platform === 'win32' ? 1 : 0

// twinky --sim's frames from T0 on its animation thread's clock, by CPython in the repo's venv
const SIM = `
import random, sys
import commands, twinky
from core import FRAME
from wire import frame_message
seed, steps = int(sys.argv[1]), int(sys.argv[2])
to = int(sys.argv[3]) if len(sys.argv) > 3 else None
random.seed(seed)
animation = commands.start(twinky.open_lights(twinky.parse_args(["--sim"])))
sent = []
animation.on_frame = sent.append
animation.init(${T0})
if to is not None:
    commands.remote_command({"command": "switch", "to": to})(animation)
for k in range(steps):
    animation.write(animation.render(${T0} + k * FRAME))
sys.stdout.buffer.write(b"".join(frame_message(n, f) for n, f in enumerate(sent)))
`

// the heaviest effect, the Lava lamp, held at its hottest: its frames' mean time, rendered and
// written as the page's engine does them, as a share of a frame's
const LAVA = `
import random, time
from core import FRAME, Blender
from effects import EffectPattern, Heartbeat, LavaLamp
from sim import SimLights
random.seed(7)
lamp = EffectPattern(LavaLamp())
heat = next(sweep for sweep in lamp.features[0].sweeps if sweep.control.name == "Heat")
heat.curved.set(1)
lamp.update(set_dirty=False)
b = Blender([lamp, EffectPattern(Heartbeat())], SimLights(), 0, False)
b.init(0.0)
start = time.perf_counter()
for k in range(${STEPS}):
    b.write(b.render(k * FRAME))
(time.perf_counter() - start) / ${STEPS} / FRAME
`

function sim(seed: number, to?: number): Buffer {
  const args = ['-c', SIM, String(seed), String(STEPS), ...(to === undefined ? [] : [String(to)])]
  return execFileSync(`${REPO}/.venv/${PYTHON}`, args, { cwd: REPO })
}

describe('the page engine', () => {
  let pyodide: PyodideInterface
  let browser: PyProxy & { Engine(): Engine }

  beforeAll(async () => {
    pyodide = await loadPyodide()
    installEngine(pyodide)
    browser = pyodide.pyimport('browser')
  }, 60_000)

  // the pattern twinky starts on, a pattern switched to, the three hints, an effect and the heaviest
  it.each([
    ['Basic Bitch', undefined],
    ['Galaxus', 5],
    ['Wash', 10],
    ['Slices', 11],
    ['Hidden Field', 12],
    ['Fireworks', 15],
    ['Lava lamp', 17],
  ])('plays %s frame for frame as twinky --sim does', { timeout: 60_000 }, (name, to) => {
    pyodide.runPython('import random\nrandom.seed(7)')
    const engine = browser.Engine()
    engine.init(T0)
    if (to !== undefined) engine.command(JSON.stringify({ command: 'switch', to }))
    const frames: Uint8Array[] = []
    let last = new Uint8Array()
    for (let k = 0; k < STEPS; k++) {
      last = new Uint8Array(frameMessage(engine.step(T0 + k * engine.frame)))
      frames.push(last)
    }
    expect(JSON.parse(engine.changed_state()!).state.pattern).toBe(name)
    const page = Buffer.concat(frames)
    const twinky = sim(7, to)
    expect(page.length).toBe(twinky.length)
    expect(page.reduce((most, byte, i) => Math.max(most, Math.abs(byte - twinky[i])), 0)).toBeLessThanOrEqual(
      BYTE_TOLERANCE,
    )
    // the last frame, the pattern alone once a change has run, lights the tree
    expect(last.subarray(4).some((byte) => byte > 0)).toBe(true)
    engine.destroy()
  })

  it('renders the Lava lamp at its hottest within a frame', { timeout: 60_000 }, () => {
    expect(pyodide.runPython(LAVA) as number).toBeLessThan(1)
  })
})
