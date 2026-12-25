"""The controls a pattern's knobs are made of, and what features and patterns are built on. The
features patterns share are in layers.py, the patterns themselves in patterns.py."""
from pytweening import (
    linear,
    easeInSine,
    easeOutSine,
    easeInOutSine,
    easeInBounce,
    easeOutBounce,
    easeInOutBounce,
    easeInQuad,
    easeOutQuad,
    easeInOutQuad,
)
import logging
import random
from typing import Callable
from colors import (
    Color,
    ColorFuncs,
    BaseColor,
)
from music import Sound
from param import Param
from streamer import StreamerParam
from topologies import Topology

log = logging.getLogger(__name__)

class Option:
    def __init__(self, name: str, value):
        self.name = name
        self.value = value

    def __repr__(self) -> str:
        return f"{self.name}:{self.value}"

ZERO = [Option("0", 0)]
FRACS = [Option(n, v) for n, v in [
    ("1/8", 1/8),
    ("1/6", 1/6),
    ("1/5", 1/5),
    ("1/4", 1/4),
    ("1/3", 1/3),
    ("1/2", 1/2),
    ("2/3", 2/3),
    ("3/4", 3/4),
    ("1",   1),
]]
INTS16 = [Option(str(v), v) for v in range(1, 7)]
INTS26 = INTS16[1:] 
INTS18 = [Option(str(v), v) for v in range(1, 9)]
HALVES053 = [Option(str(v * 0.5), v * 0.5) for v in range(1, 7)]
HALVES056 = HALVES053 + [Option(str(v), v) for v in range(4, 7)]
DIRECTIONS = [Option("\u21ba ", 1), Option("\u21bb ", -1)]
PERIODS = [Option(str(v), v) for v in [3, 5, 6, 10, 12, 15, 20, 30, 60]]
CURVES = [Option(n, f) for n, f in [
    ("linear", linear),
    ("sineI", easeInSine),
    ("sineO", easeOutSine),
    ("sineIO", easeInOutSine),
    ("quadI", easeInQuad),
    ("quadO", easeOutQuad),
    ("quadIO", easeInOutQuad),
    ("bounceI", easeInBounce),
    ("bounceO", easeOutBounce),
    ("bounceIO", easeInOutBounce),
]]

class Control:
    def __init__(self, name: str, options: list[Option]):
        self.name = name
        self.options = options
        self.selected_idx = 0
        self.selected = options[0]
        self.live: float | None = None  # in Performance, a knob's value anywhere in the options' range

    def _to_dict(self):
        return self.selected_idx

    def set(self, idx: int):
        self.selected_idx = idx % len(self.options)
        self.selected = self.options[self.selected_idx]

    def change(self, step: int=1):
        self.set(self.selected_idx + step)

    def randomize(self):
        idx = random.randint(0, len(self.options) - 1)
        self.set(idx)

    @property
    def value(self):
        return self.live if self.live is not None else self.selected.value

    def __repr__(self) -> str:
        return f"{self.name}({self.selected})"

class ToggleControl(Control):
    def __init__(self, name: str):
        super(ToggleControl, self).__init__(name, [Option("On", True), Option("Off", False)])

class Feature:
    def __init__(self, name: str, controls: list[Control]):
        self.name = name
        self.controls = controls

    @property
    def value(self) -> dict:
        return {}

    def visible_controls(self) -> list[Control]:
        return self.controls

    def randomize(self):
        for control in self.controls:
            control.randomize()

    def change(self, idx: int, step: int=1):
        try:
            self.visible_controls()[idx].change(step)
        except Exception as ex:
            log.error("No control %d of %d visible in %s", idx, len(self.visible_controls()), self.name)
            raise ex

    def fset(self, cidx: int, oidx: int):
        self.controls[cidx].set(oidx)

    def set(self, cidx: int, oidx: int):
        try:
            self.visible_controls()[cidx].set(oidx)
        except Exception:
            raise ValueError(f"{cidx}, {len(self.visible_controls())}")

    def _to_dict(self) -> dict:
        return {c.name: c.selected.name for c in self.controls}

    def _from_dict(self, saved: dict, owner: str):
        """Sets each control to its saved option, by name; owner names the feature's holder in a warning."""
        for c in self.controls:
            name = saved.get(c.name)
            names = [o.name for o in c.options]
            if name in names:
                c.set(names.index(name))
            elif name is not None:
                log.warning("%s: no option %r for %s %s, kept %s",
                            owner, name, self.name, c.name, c.selected.name)

class Pattern:
    def __init__(self,
                 name: str,
                 base_color: BaseColor | None=None,
                 topologies: list[Topology] | None=None,
                 spread: Param=0,
                 flash: Param=0,
                 flicker: Param=0,
                 flitter: Param=0,
                 flux: Param=0,
                 spiral: Param=0,
                 spin: Param=0,
                 sparkles: Param=0,
                 sparkle_func: Callable[[Color], Color] | None=None,
                 streamers: StreamerParam | None=None,
                 transition: str="crossfade",
                 grain: str="smooth"):
        self.name = name
        self.base_color = base_color if base_color is not None else BaseColor()
        self.topologies = topologies if topologies is not None else []
        self.spread = spread
        self.flash = flash
        self.flicker = flicker
        self.flitter = flitter
        self.flux = flux
        self.spiral = spiral
        self.spin = spin
        self.sparkles = sparkles
        self.sparkle_func = sparkle_func if sparkle_func is not None else ColorFuncs.WHITEN
        self.streamers = streamers if streamers is not None else []
        self.transition = transition
        self.grain = grain

    def step(self, t: float, pixels: list, sound: Sound | None, beating: bool, beat: int | None, hue: float):
        """Called once a frame, before the lights, with the run's clock, every light (core.Pixel),
        what the page hears (None with Music off), whether its tempo is sure, the beat this frame
        takes (None between beats) and the base hue: an effect works out its lights here
        (effects.py). The other patterns need none of it."""

class WiredPattern(Pattern):
    def __init__(self, name, **kwargs):
        super(WiredPattern, self).__init__(name, **kwargs)
        self.features: list[Feature] = []
        self.configured = False
        self.dirty = False

    def _to_dict(self):
        return {f.name: f._to_dict() for f in self.features}

    def _from_dict(self, saved):
        if isinstance(saved, list):
            # an old save: option numbers by feature and control position
            for fidx, f in enumerate(saved):
                for cidx, oidx in enumerate(f):
                    self.features[fidx].fset(cidx, oidx)
        else:
            for f in self.features:
                f._from_dict(saved.get(f.name, {}), self.name)
        self.update(set_dirty=False)
                
    def update(self, set_dirty=True):
        # counts the pattern's changes, so a deck's tape knows when what it recorded is out of date
        self.version = getattr(self, "version", 0) + 1
        for feature in self.features:
            for attr, val in feature.value.items():
                setattr(self, attr, val)
        if set_dirty:
            self.configured = False
            self.dirty = True

    def change(self, fidx: int, cidx: int, step: int=1):
        self.features[fidx].change(cidx, step)
        self.update()

    def set(self, fidx: int, cidx: int, oidx: int):
        try:
            self.features[fidx].set(cidx, oidx)
        except Exception:
            raise ValueError(f"{fidx},{cidx},{oidx}")
        self.update()

    def randomize(self):
        if self.configured:
            return
        for c in self.features:
            c.randomize()
        self.update()
