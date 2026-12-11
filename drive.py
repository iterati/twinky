"""Drive: a deck's pattern played by hand, in Performance.

In the autopilot each feature compiles its controls (Enabled, Curved, Curve, Period...) into a curve
over the run's clock. Driven, a deck's shared layers answer the hands instead, the way the jog wheel
does: how fast a knob turns is what the tree does, and let go, it eases back to rest.

    hue       turned, the colour swings round with momentum and glides to a stop where it's left
    flux      turned, the per-light hue blend pumps up, the more the faster; let go, it falls back
    flicker   the same, for the lights' blanking
    flash     the same, for the lights' wash
    sparkles  the same, for the share of lights sparkling
    spin      flicked, the tree throws round and slows back like a record; turned back, it brakes
              and reverses; it settles to its resting speed
    release   how long all of it takes to fall back: short is punchy, long is floaty

With a knob's push held, turning sets where it rests instead: a layer's resting level, spin's resting
speed, the hue itself. A tap of the push puts it back as the deck came in. A hit (the DJ2GO2's pads)
throws one layer to the top at once, to fall back as a turn does.

A layer turned back goes below its rest, and floats back up to it the same way.

It all runs on the frames' own time, not the deck's clock: the hands are live whatever the deck does.
Flitter isn't driven: it holds where the autopilot had it. A layer the pattern doesn't show is off its
knob (and its pad): spin on a pattern with no Spin, the hue on one with palettes of its own.

The core bank is the pattern's own feature, its plain values only: its Curved, Curve and Period are
off and its Enabled on while it's driven, so a knob sets the value and it stays. Knob 8 there is spin
by hand: the tree turns with the knob, click for click. Leaving puts the core's controls back.
"""
import math

from param import getv

# a click's kick: a pumped layer's share of its top, spin's turns a second, the hue's turns a second
PUMP_KICK = 0.05
SPIN_KICK = 0.04
HUE_KICK = 0.02
# the fastest the hand throws spin and the hue
SPIN_MOST = 2.0
HUE_MOST = 1.0
# a held push's click: a layer's rest, spin's resting speed, the hue
REST_STEP = 1 / 32
SPIN_REST_STEP = 1 / 64
HUE_STEP = 1 / 48
# release: seconds for a kick to fall most of the way back; spin, a record, takes twice as long
RELEASE = 0.5
RELEASE_LEAST, RELEASE_MOST = 0.1, 4.0
HIT_HUE = 0.6  # a hue hit's throw, turns a second
# in Performance the X-Touch's top row picks what the knobs hold; the core bank's knob 8 turns the
# tree by hand
BANKS = ["Core", "Layers", "Core 2"]
HAND_KNOB = 7
# where each core bank's knob 1 is among the core's values: Core 2 has the ones past the first seven
CORE_FROM = {0: 0, 2: HAND_KNOB}
# spin by hand: a click of the core bank's knob 8 turns the tree this much
HAND_TURN = 1 / 48

# the layers each pattern doesn't show, as rendering them says (tests/test_drive.py checks it): the
# effects and Confetti keep palettes of their own, and some patterns' colours are all streamers
UNSHOWN = {
    "Confetti": {"hue", "flux", "flash"},
    "Galaxus": {"flux", "flash"},
    "Fireflies": {"flux", "flash"},
}
EFFECTS_UNSHOWN = {"hue"}
# and the ones that turn with the tree with no Spin of their own
SPINS_ANYWAY = {"Groovy"}

class Pump:
    """A layer that turning pumps up from its rest, falling back when the hand stops."""
    kind = "pump"

    def __init__(self, name: str, top: float, rest: float):
        self.name, self.top = name, top
        self.rest = self.came_in = min(max(rest, 0.0), top)
        self.energy = 0.0

    @property
    def value(self) -> float:
        return min(self.top, max(0.0, self.rest + self.energy))

    def turn(self, clicks: int):
        # on pumps it up, back pulls it under its rest; either way it floats back
        self.energy = min(max(self.energy + clicks * PUMP_KICK * self.top, -self.rest), self.top - self.rest)

    def set_rest(self, clicks: int):
        self.rest = min(max(self.rest + clicks * REST_STEP * self.top, 0.0), self.top)

    def hit(self):
        self.energy = self.top

    def reset(self):
        self.rest, self.energy = self.came_in, 0.0

    def fall(self, dt: float, release: float):
        self.energy *= math.exp(-dt / release)
        if abs(self.energy) < 1e-4:
            self.energy = 0.0

    @property
    def share(self) -> float:
        return self.value / self.top

    @property
    def rest_share(self) -> float:
        return self.rest / self.top

class SpinLane:
    """The tree's turn: thrown by the hand, slowing back to its resting speed."""
    kind = "spin"
    name = "spin"

    def __init__(self, rest: float, angle: float):
        self.rest = self.came_in = min(max(rest, -SPIN_MOST), SPIN_MOST)
        self.speed = self.rest
        self.angle = angle

    @property
    def value(self) -> float:
        return self.angle % 1.0

    def turn(self, clicks: int):
        self.speed = min(max(self.speed + clicks * SPIN_KICK, -SPIN_MOST), SPIN_MOST)

    def set_rest(self, clicks: int):
        self.rest = min(max(self.rest + clicks * SPIN_REST_STEP, -SPIN_MOST), SPIN_MOST)

    def hit(self):
        self.speed = SPIN_MOST if self.speed >= 0 else -SPIN_MOST

    def reset(self):
        self.rest = self.speed = self.came_in

    def fall(self, dt: float, release: float):
        self.angle += self.speed * dt
        self.speed = self.rest + (self.speed - self.rest) * math.exp(-dt / (2 * release))

    @property
    def share(self) -> float:
        return 0.5 + self.speed / (2 * SPIN_MOST)

    @property
    def rest_share(self) -> float:
        return 0.5 + self.rest / (2 * SPIN_MOST)

class HueLane:
    """The base hue: swung by the hand, gliding to a stop where it's left."""
    kind = "hue"
    name = "hue"

    def __init__(self, hue: float):
        self.hue = self.came_in = hue % 1.0
        self.speed = 0.0

    @property
    def value(self) -> float:
        return self.hue % 1.0

    def turn(self, clicks: int):
        self.speed = min(max(self.speed + clicks * HUE_KICK, -HUE_MOST), HUE_MOST)

    def set_rest(self, clicks: int):
        self.hue = (self.hue + clicks * HUE_STEP) % 1.0

    def hit(self):
        self.speed = HIT_HUE if self.speed >= 0 else -HIT_HUE

    def reset(self):
        self.hue, self.speed = self.came_in, 0.0

    def fall(self, dt: float, release: float):
        self.hue = (self.hue + self.speed * dt) % 1.0
        self.speed *= math.exp(-dt / release)

    @property
    def share(self) -> float:
        return self.value

    rest_share = share

class ReleaseLane:
    """How long the rest take to fall back."""
    kind = "release"
    name = "release"

    def __init__(self):
        self.seconds = RELEASE

    @property
    def value(self) -> float:
        return self.seconds

    def turn(self, clicks: int):
        # by ratios, so a click means as much short as long
        self.seconds = min(max(self.seconds * (1.1 ** clicks), RELEASE_LEAST), RELEASE_MOST)

    def set_rest(self, clicks: int):
        self.turn(clicks)

    def hit(self):
        pass

    def reset(self):
        self.seconds = RELEASE

    def fall(self, dt: float, release: float):
        pass

    @property
    def share(self) -> float:
        return math.log(self.seconds / RELEASE_LEAST) / math.log(RELEASE_MOST / RELEASE_LEAST)

    rest_share = share

class Drive:
    """A deck's driven layers, begun from what the autopilot showed when it came on."""
    names = ["hue", "flux", "flicker", "flash", "sparkles", "spin", "release"]

    def __init__(self, pattern, t: float, hue: float):
        rate = (getv(pattern.spin, t + 0.1) - getv(pattern.spin, t - 0.1)) / 0.2
        self.lanes = {lane.name: lane for lane in [
            HueLane(hue),
            Pump("flux", 1.0, getv(pattern.flux, t)),
            Pump("flicker", 1.0, getv(pattern.flicker, t)),
            Pump("flash", 1.0, getv(pattern.flash, t)),
            Pump("sparkles", 0.5, getv(pattern.sparkles, t)),
            SpinLane(rate, getv(pattern.spin, t)),
            ReleaseLane(),
        ]}
        self.flitter = getv(pattern.flitter, t)
        self.shown = shown(pattern)
        self.core: list = []  # the core bank's controls
        self._core_saved: dict = {}  # every core control's option as the deck came in
        self.version = 0  # counts the hands' moves, so the deck's tape starts afresh at each
        self.last: float | None = None  # the frame time of the last step

    def _moved(self):
        self.version += 1

    def turn(self, name: str, clicks: int, rest: bool=False):
        if name not in self.shown:
            return
        lane = self.lanes[name]
        if rest:
            lane.set_rest(clicks)
        else:
            lane.turn(clicks)
        self._moved()

    def hit(self, name: str):
        if name not in self.shown:
            return
        self.lanes[name].hit()
        self._moved()

    def reset(self, name: str):
        self.lanes[name].reset()
        self._moved()

    @property
    def angle(self) -> float:
        """Spin's angle round the tree, for patterns that build it into their shapes."""
        return self.lanes["spin"].angle

    def hand_turn(self, clicks: int):
        """Spin by hand: the tree turned with the knob."""
        if "spin" in self.shown:
            self.lanes["spin"].angle += clicks * HAND_TURN
            self._moved()

    # the core bank: the pattern's own feature

    def take_core(self, pattern):
        """The core's values on the knobs, each with its whole range; its options kept to give back."""
        feature = pattern.features[0]
        self._core_saved = {c: c.selected_idx for c in feature.controls}
        for c in feature.controls:
            if c.name == "Enabled":
                c.set(0)  # On
        pattern.update(set_dirty=False)
        self.core = core_knobs(feature)

    def give_core_back(self, pattern):
        for c, idx in self._core_saved.items():
            c.set(idx)
            c.live = None
        self._core_saved = {}
        pattern.update(set_dirty=False)

    def banks(self) -> list[str]:
        """The banks this deck's pattern fills: Core 2 only with more than seven core values."""
        return BANKS if len(self.core) > HAND_KNOB else BANKS[:2]

    def core_knob(self, bank: int, k: int):
        """The core knob on knob k of the bank, or None."""
        if bank not in CORE_FROM or k >= HAND_KNOB:
            return None
        i = CORE_FROM[bank] + k
        return self.core[i] if i < len(self.core) else None

    def _core(self, pattern, k: int, change):
        if k < len(self.core):
            change(self.core[k])
            pattern.update(set_dirty=False)
            self._moved()

    def turn_core(self, pattern, k: int, clicks: int):
        """A core value moved clicks along its range, or its choices."""
        self._core(pattern, k, lambda knob: knob.turn(clicks))

    def reset_core(self, pattern, k: int):
        self._core(pattern, k, lambda knob: knob.reset())

    def shuffle_core(self, pattern):
        """Every core value somewhere new in its range."""
        for knob in self.core:
            knob.shuffle()
        pattern.update(set_dirty=False)
        self._moved()

    def step(self, now: float) -> dict[str, float]:
        """The values for the frame at now, on the frames' own time."""
        dt = 0.0 if self.last is None else max(0.0, now - self.last)
        self.last = now
        release = self.lanes["release"].seconds
        out = {"flitter": self.flitter}
        for lane in self.lanes.values():
            lane.fall(dt, release)
            out[lane.name] = lane.value
        return out

    def describe(self, name: str) -> str:
        """The lane as the DJ page shows it under its knob."""
        if name not in self.shown:
            return "not in this pattern"
        lane = self.lanes[name]
        if lane.kind == "pump":
            return f"{lane.value:.2f} · rests {lane.rest:.2f}"
        if lane.kind == "spin":
            return f"{lane.speed:+.2f}/s · rests {lane.rest:+.2f}"
        if lane.kind == "hue":
            return f"{lane.value:.2f}" + (f" · {lane.speed:+.2f}/s" if abs(lane.speed) > 0.005 else "")
        return f"{lane.seconds:.2f} s"

def shown(pattern) -> set[str]:
    """The layers the pattern shows when they're driven."""
    names = {f.name for f in pattern.features}
    out = set(Drive.names)
    if "Spin" not in names and pattern.name not in SPINS_ANYWAY:
        out.discard("spin")
    if "Sparkles" not in names:
        out.discard("sparkles")
    out -= UNSHOWN.get(pattern.name, set())
    if any(cls.__name__ == "EffectPattern" for cls in type(pattern).__mro__):
        out -= EFFECTS_UNSHOWN
    return out

# the core bank's knobs: a number anywhere in its options' range, a period as a speed, a choice stepped

CLICKS_ACROSS = 48  # a number or speed's clicks from one end of its range to the other

class CoreKnob:
    """A knob on one of the core's controls, its place (share) 0 to 1."""
    def __init__(self, name: str):
        self.name = name
        self.share = 0.0
        self.came_in = 0.0

    def turn(self, clicks: int):
        self.share = min(max(self.share + clicks / CLICKS_ACROSS, 0.0), 1.0)
        self.apply()

    def reset(self):
        self.share = self.came_in
        self.apply()

    def shuffle(self):
        import random
        self.share = random.random()
        self.apply()

    def apply(self):
        raise NotImplementedError

class NumberKnob(CoreKnob):
    """A number anywhere between its options' least and most; a count, a whole one, one a click."""
    def __init__(self, control):
        super().__init__(control.name)
        self.control = control
        values = [o.value for o in control.options]
        self.lo, self.hi = min(values), max(values)
        self.whole = all(isinstance(v, int) for v in values)
        self.share = self.came_in = (control.value - self.lo) / (self.hi - self.lo)

    def turn(self, clicks: int):
        if self.whole:
            # one a click, from wherever it is
            n = round(self.lo + self.share * (self.hi - self.lo)) + clicks
            self.share = (min(max(n, self.lo), self.hi) - self.lo) / (self.hi - self.lo)
            self.apply()
        else:
            super().turn(clicks)

    def apply(self):
        v = self.lo + self.share * (self.hi - self.lo)
        self.control.live = round(v) if self.whole else v

    def describe(self) -> str:
        v = self.control.value
        return f"{v:d}" if self.whole else f"{v:.2f}"

class SpeedKnob(CoreKnob):
    """A period as how fast: up is quicker, smoothly; all the way down holds still where its curve
    can be switched off, else is its slowest."""
    def __init__(self, period, curved=None):
        prefix = period.name[:-len("Period")].strip() if period.name.endswith("Period") else period.name
        name = "Speed" if prefix in ("", "Period") else f"{prefix} speed"
        if period.name.startswith("Period") and period.name != "Period":
            name = f"Speed {period.name[len('Period'):]}"
        super().__init__(name)
        self.period, self.curved = period, curved
        values = [o.value for o in period.options]
        self.slow, self.fast = max(values), min(values)
        if curved is not None and not curved.value:
            self.share = 0.0
        else:
            self.share = math.log(period.value / self.slow) / math.log(self.fast / self.slow)
            if curved is not None:
                self.share = max(self.share, 1 / CLICKS_ACROSS)
        self.came_in = self.share

    def apply(self):
        still = self.curved is not None and self.share <= 0.0
        if self.curved is not None:
            self.curved.set(1 if still else 0)
        if not still:
            self.period.live = self.slow * (self.fast / self.slow) ** self.share

    def describe(self) -> str:
        if self.curved is not None and not self.curved.value:
            return "still"
        return f"{self.period.value:.1f} s"

class ChoiceKnob(CoreKnob):
    """A choice, stepped a click at a time; a toggle on turned on, off turned back."""
    def __init__(self, control):
        super().__init__(control.name)
        self.control = control
        n = len(control.options)
        self.toggle = n == 2 and control.options[0].name == "On"
        self.came_in_idx = control.selected_idx
        self._sync()
        self.came_in = self.share

    def _sync(self):
        n = len(self.control.options)
        self.share = (1.0 if self.control.value else 0.0) if self.toggle else (
            self.control.selected_idx / (n - 1) if n > 1 else 0.5)

    def turn(self, clicks: int):
        c = self.control
        if self.toggle:
            c.set(0 if clicks > 0 else 1)
        else:
            c.set(min(max(c.selected_idx + clicks, 0), len(c.options) - 1))
        self._sync()

    def reset(self):
        self.control.set(self.came_in_idx)
        self._sync()

    def shuffle(self):
        self.control.randomize()
        self._sync()

    def apply(self):
        pass

    def describe(self) -> str:
        return self.control.selected.name

def _numeric(control) -> bool:
    values = [o.value for o in control.options]
    return len(values) > 2 and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in values)

def core_knobs(feature) -> list[CoreKnob]:
    """The core's knobs in its controls' order: Enabled, Curved and Curve leave them (Curved is a
    speed's still), a period is a speed, a number a range."""
    by_name = {c.name: c for c in feature.controls}
    knobs = []
    for c in feature.controls:
        n = c.name
        if n == "Enabled" or n.endswith("Curved") or n.endswith("Curve"):
            continue
        if n.endswith("Period") or (n.startswith("Period") and _numeric(c)):
            prefix = n[:-len("Period")] if n.endswith("Period") else ""
            knobs.append(SpeedKnob(c, by_name.get(f"{prefix}Curved".strip()) if prefix.strip() else None))
        elif _numeric(c):
            knobs.append(NumberKnob(c))
        else:
            knobs.append(ChoiceKnob(c))
    return knobs
