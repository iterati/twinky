"""Effects in the tree's 3D space: Aurora.

An effect is a WiredPattern whose base color is its Effect. Once a frame, before the lights, the
Blender calls the pattern's step with the run's clock, every light, the music and the base hue, and
the effect works out each light's layers from its x, y and z: (cover, (w, h, s, l)), how much of a
shape covers the light and its colour in Color's terms. Then the Blender asks for each light in turn,
and the effect gives it those layers and an off one making up the rest, mixed in light as WRGB the
way the other patterns' are, so transitions and glides work on them as they do.

It develops over the minute rather than holding one look: one of its knobs sweeps as a Curved knob
of control.py's patterns does (a hint's Sweep), Curved, from its rest to its value and back each
Period of the run's clock, in seconds.

Grain raw hardens the soft edges, a light in or out. With Music on, a beat and the bands drive the
effect's knobs as its notes say; off, they play as set."""
import math
import random

from colors import BaseColor, Color
from control import BlendFeature, Control, Feature, Option, WiredPattern
from hints import HintFeature, Sweep
from param import getv

# Hues on xled_plus's 8col circle: blue 0, cyan 1/8, green 2/8, yellow 3/8, orange 4/8, red 5/8,
# magenta 6/8, purple 7/8
BLUE, CYAN, GREEN, YELLOW, ORANGE, RED, MAGENTA, PURPLE = [i / 8 for i in range(8)]

# A layer's colour as (w, h, s, l), Color's own terms
FULL = lambda h: (0.0, h % 1, 1.0, 0.0)
# With grain raw, a light more covered than this is in, the rest out; low, as the curtains rarely
# cover a light by more, and a higher edge leaves the tree black
RAW_EDGE = 0.1
# The music: how quickly an effect follows the bands, in seconds, and a beat's swell, rising and
# falling away
BAND_GLIDE = 0.3
SWELL_RISE = 0.15
SWELL_FALL = 0.35
# A swept knob's Curve and Period as an effect starts: a sine in and out over about half a minute
SWEEP_CURVE = "sineIO"
SWEEP_PERIOD = "32"
# How far a swept share runs at its far end: Aurora's Surge
SHARES = [("1/2", 1/2), ("3/4", 3/4), ("1", 1)]


# --- shared pieces ---------------------------------------------------------------------------

def smoothstep(a, b, x):
    if x <= a:
        return 0.0
    if x >= b:
        return 1.0
    x = (x - a) / (b - a)
    return x * x * (3 - 2 * x)

def lerp_h(a, b, m):
    """A hue m of the way from a to b, the short way round."""
    d = ((b - a + 0.5) % 1) - 0.5
    return (a + d * m) % 1

def mix(a, b, m):
    """A colour m of the way from a to b, its hue the short way round."""
    return (a[0] + (b[0] - a[0]) * m, lerp_h(a[1], b[1], m), a[2] + (b[2] - a[2]) * m, a[3] + (b[3] - a[3]) * m)

def banded(value, band):
    """A knob's value as a band drives it: half at a quiet band, as set at a middling one, half as
    much again at a loud one."""
    return value * (0.5 + band)

class Noise3:
    """Smooth value noise in 3D, 0 to 1, and its sum over octaves."""
    def __init__(self):
        # a whole number: Random hashes a float, and Pyodide's hash is 32-bit, CPython's 64. 64 bits takes
        # as much of random's stream as random.random did, so what is drawn after stays as it was
        rnd = random.Random(random.getrandbits(64))
        perm = list(range(256))
        rnd.shuffle(perm)
        self.perm = perm + perm
        self.values = [rnd.random() for _ in range(256)]

    def __call__(self, x, y, z):
        p, v = self.perm, self.values
        xi, yi, zi = math.floor(x), math.floor(y), math.floor(z)
        xf, yf, zf = x - xi, y - yi, z - zi
        xi, yi, zi = xi & 255, yi & 255, zi & 255
        u = xf * xf * (3 - 2 * xf)
        w = yf * yf * (3 - 2 * yf)
        s = zf * zf * (3 - 2 * zf)
        a, b = p[xi] + yi, p[xi + 1] + yi
        aa, ab, ba, bb = p[a] + zi, p[a + 1] + zi, p[b] + zi, p[b + 1] + zi
        x00 = v[p[aa]] + u * (v[p[ba]] - v[p[aa]])
        x10 = v[p[ab]] + u * (v[p[bb]] - v[p[ab]])
        x01 = v[p[aa + 1]] + u * (v[p[ba + 1]] - v[p[aa + 1]])
        x11 = v[p[ab + 1]] + u * (v[p[bb + 1]] - v[p[ab + 1]])
        y0 = x00 + w * (x10 - x00)
        y1 = x01 + w * (x11 - x01)
        return y0 + s * (y1 - y0)

    def fbm(self, x, y, z, octaves=2):
        total, amp, norm = 0.0, 1.0, 0.0
        for _ in range(octaves):
            total += amp * self(x, y, z)
            norm += amp
            x, y, z, amp = x * 2.03, y * 2.03, z * 2.03, amp * 0.5
        return total / norm

def surface_radius(points, slices=10):
    """The tree's outer radius at a height: a line through each height slice's 90th percentile."""
    groups = {}
    for x, y, z in points:
        groups.setdefault(min(slices - 1, int(y * slices)), []).append(math.hypot(x, z))
    pts = []
    for k, rs in groups.items():
        rs.sort()
        pts.append(((k + 0.5) / slices, rs[int(len(rs) * 0.9)]))
    my = sum(y for y, _ in pts) / len(pts)
    mr = sum(r for _, r in pts) / len(pts)
    slope = sum((y - my) * (r - mr) for y, r in pts) / sum((y - my) ** 2 for y, _ in pts)
    return lambda y: max(0.02, mr + slope * (y - my))


# --- an effect, as a pattern -----------------------------------------------------------------

class Effect(BaseColor):
    """One effect's state and knobs, and the base color that hands each light its layers."""
    name = ""
    # (control name, [(option name, value)], the option it starts on), and for a knob that sweeps, its
    # rest
    knobs: list = []

    def __init__(self):
        super(Effect, self).__init__()
        self.knob = {}
        self.last = None
        self.layers = []

    def step(self, t, pixels, sound, beating, beat, hue, grain):
        # a run starting again starts the effect again
        if self.last is None or t < self.last:
            self.points = [(p.x, p.y, p.z) for p in pixels]
            self.surface = surface_radius(self.points)
            self.low = self.mid = self.high = 0.5
            self.beat_at = None
            self.reset()
            self.last = t
        # a simulation runs forward, so a deck played backwards runs it on at its speed
        dt = min(0.25, abs(t - self.last))
        self.last = t
        self.t = t
        self.sound = sound
        self.grain = grain
        if sound is not None:
            glide = 1 - math.exp(-dt / BAND_GLIDE)
            self.low += (sound.low - self.low) * glide
            self.mid += (sound.mid - self.mid) * glide
            self.high += (sound.high - self.high) * glide
        if beat is not None:
            self.beat_at = t
        self.layers = self.lights(t, dt)

    @property
    def swell(self):
        """The last beat's swell, 0 to 1, rising and falling away: 0 with Music off."""
        if self.sound is None or self.beat_at is None:
            return 0.0
        since = self.t - self.beat_at
        return smoothstep(0, SWELL_RISE, since) * math.exp(-since / SWELL_FALL)

    def reset(self):
        pass

    def lights(self, t, dt):
        """Each light's layers for the frame at t, dt after the last: [(cover, (w, h, s, l))]."""
        raise NotImplementedError

    def __call__(self, t, blend, spread, pixel_t, pixel_y, pixel):
        out = []
        total = 0.0
        for cover, (w, h, s, l) in self.layers[pixel.idx]:
            if self.grain == "raw":
                cover = 1.0 if cover > RAW_EDGE else 0.0
            if cover > 0:
                out.append([min(1.0, cover), Color(w=w, h=h, s=s, l=l), []])
                total += out[-1][0]
        if total > 1.0:
            for layer in out:
                layer[0] /= total
            total = 1.0
        out = [tuple(layer) for layer in out]
        out.append((1.0 - total, Color(), []))
        return out

class EffectFeature(Feature):
    """An effect's knobs, each a control starting on its option, a swept one a Sweep's four."""
    def __init__(self, effect: Effect):
        self.effect = effect
        self.sweeps = []
        controls = []
        for name, options, start, *swept in effect.knobs:
            if swept:
                sweep = Sweep(name, [Option(n, v) for n, v in options], *swept)
                sweep.curve.set([o.name for o in sweep.curve.options].index(SWEEP_CURVE))
                sweep.period.set([o.name for o in sweep.period.options].index(SWEEP_PERIOD))
                self.sweeps.append(sweep)
                control = sweep.control
                controls += sweep.controls
            else:
                control = Control(name, [Option(n, v) for n, v in options])
                controls.append(control)
            control.set([n for n, _ in options].index(start))
        super(EffectFeature, self).__init__(effect.name, controls)

    # a sweep's Curve and Period only while it's Curved, as a hint's
    visible_controls = HintFeature.visible_controls

    @property
    def value(self):
        # a swept knob's value is its Sweep's, a Curve on the run's clock while it's Curved
        self.effect.knob = {c.name: c.value for c in self.controls} | {s.control.name: s.value for s in self.sweeps}
        return {"base_color": self.effect}

class EffectPattern(WiredPattern):
    def __init__(self, effect: Effect):
        super(EffectPattern, self).__init__(effect.name)
        self.effect = effect
        self.features = [EffectFeature(effect), BlendFeature()]
        self.update(set_dirty=False)

    def step(self, t, pixels, sound, beating, beat, hue):
        self.effect.step(t, pixels, sound, beating, beat, hue, self.grain)


# --- Aurora -----------------------------------------------------------------------------------

AURORA_PALETTES = {
    "green-violet": (GREEN, PURPLE + 0.03),
    "teal-rose": (CYAN + 0.03, MAGENTA + 0.04),
    "ice": (CYAN, BLUE),
}

# The surge's curtains' lower edges, burning white-green
SURGE_EDGE = (0.8, GREEN, 0.4, -0.2)

class Aurora(Effect):
    """Curtains of green and violet that drift and fold up the tree, from 3D noise, in a substorm:
    faint, slow and wide at rest, they build to a surge of quick, fine, rippling folds, bright, their
    lower edges burning white-green, and calm again, as Surge sweeps. The beat swells the brightness;
    the low band drives Speed, the high band the violet share."""
    name = "Aurora"
    knobs = [
        ("Speed", [("slow", 0.05), ("gentle", 0.09), ("lively", 0.16)], "gentle"),
        ("Folds", [("wide", 2.2), ("medium", 3.4), ("fine", 5.0)], "medium"),
        ("Palette", [(n, n) for n in AURORA_PALETTES], "green-violet"),
        ("Softness", [("crisp", 0.3), ("soft", 0.38)], "soft"),  # crisper sheets leave the tree nearly black
        ("Surge", SHARES, "1", 1/4),  # never down to 0, where the curtains are too faint to light the tree
    ]

    def reset(self):
        self.noise = Noise3()
        self.rays = Noise3()
        self.drift = 0.0

    def lights(self, t, dt):
        k = self.knob
        music = self.sound is not None
        # the surge comes on late in the build and passes quickly
        surge = getv(k["Surge"], t) ** 2
        self.drift += dt * (banded(k["Speed"], self.low) if music else k["Speed"]) * (0.45 + 5 * surge)
        d, f = self.drift, k["Folds"] * (0.75 + 0.9 * surge)
        lo, hi = AURORA_PALETTES[k["Palette"]]
        soft = k["Softness"] * (0.8 + 0.4 * surge)
        violet = 0.6 * (self.high - 0.5) if music else 0.0
        bright = 0.45 + 0.9 * surge + 0.3 * self.swell
        out = []
        for x, y, z in self.points:
            # out to the surface at every height alike, so the narrow top folds as much as the base
            spread = 0.38 / self.surface(y)
            x, z = x * spread, z * spread
            # sheets where the noise crosses its middle, leaning and folding as they go up
            n = self.noise.fbm(x * f + d * 0.6, y * 1.1 - d, z * f - d * 0.4 + y * 0.8)
            ridge = 1.0 - abs(2.0 * n - 1.0)
            sheet = smoothstep(1.0 - soft, 1.0, ridge)
            if sheet <= 0:
                out.append(())
                continue
            rays = self.rays(x * 7, y * 2.0 - d * 4, z * 7)
            cover = sheet * (0.45 + 0.55 * rays) * (0.6 + 0.4 * smoothstep(0.0, 0.35, y))
            m = min(1.0, max(0.0, 0.15 + 0.9 * y + 0.6 * (rays - 0.5) + violet))
            edge = surge * smoothstep(0.75, 1.0, ridge) * (1 - y)
            color = mix(FULL(lerp_h(lo, hi, m)), SURGE_EDGE, min(1.0, edge * 1.5))
            out.append(((min(1.0, cover * bright), color),))
        return out

EFFECTS = [Aurora]
