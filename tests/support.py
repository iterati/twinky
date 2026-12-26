import math

from control import WiredPattern
from patterns import (
    BasicBitch,
    CircusTent,
    CoiledSpring,
    Confetti,
    FallingSnow,
    Galaxus,
    Groovy,
    RainbowStorm,
    SlidingDoor,
    SpiralTop,
)
from core import Blender
from sim import SimLights

PATTERNS = [BasicBitch, CircusTent, CoiledSpring, Confetti, FallingSnow,
            Galaxus, Groovy, RainbowStorm, SlidingDoor, SpiralTop]
FRAME = 1/16
EFFECTS = ["Flash", "Flicker", "Flitter", "Flux", "Sparkles"]

def quiet(pattern: WiredPattern, streamers: bool=False) -> WiredPattern:
    """Turns the pattern's noisy effects off (and its streamers, unless asked), and saves it as
    configured so a change doesn't randomize it again."""
    for feature in pattern.features:
        for control in feature.controls:
            if (feature.name in EFFECTS and control.name == "Enabled") or (
                    control.name == "Streamers" and not streamers):
                control.set(1)
    pattern.update(set_dirty=False)
    pattern.configured = True
    return pattern

def blender(patterns: list[WiredPattern], start_idx: int=0) -> Blender:
    b = Blender(patterns, SimLights(), start_idx, False)
    # the walk at jump, the old autopilot: a change a minute, as the tests of changes count on
    b.walk.reach.set(len(b.walk.reach.options) - 1)
    b.init(0.0)
    return b

def frames(b: Blender, start: float, end: float):
    """Renders and writes every frame from start to end seconds, yielding each (t, frame)."""
    for k in range(round(start / FRAME), round(end / FRAME)):
        t = k * FRAME
        frame = b.render(t)
        b.write(frame)
        yield t, frame

def first_features(group: list, cls) -> list[int]:
    """Which of cls's features no pattern before it in the group has, by class, name, controls and
    options. The layers most patterns share are so swept through their options once, not on each."""
    def key(feature):
        return (type(feature), feature.name,
                tuple((c.name, tuple(o.name for o in c.options)) for c in feature.controls))

    swept = {key(f) for earlier in group[:group.index(cls)] for f in earlier().features}
    return [fidx for fidx, f in enumerate(cls().features) if key(f) not in swept]

def in_range(frame) -> bool:
    # a light's layers' weights sum to 1 give or take a rounding error, which its byte rounds away
    return all(math.isfinite(c) and -1e-9 <= c <= 255 + 1e-9 for light in frame for c in light)

def delta(a: bytes, b: bytes) -> float:
    """How far the tree moved between two frames' bytes: the mean absolute change."""
    return sum(abs(x - y) for x, y in zip(a, b)) / len(a)

def tree_bytes(b: Blender) -> bytes:
    return b"".join(interface.frames[-1] for interface in b.lights.interfaces)
