"""The features patterns share: the layers over a pattern's own look, their topologies and spin,
how it comes in at a change, and Music's links."""
from colors import Color
from control import (
    CURVES,
    DIRECTIONS,
    FRACS,
    INTS16,
    INTS26,
    PERIODS,
    ZERO,
    Control,
    Feature,
    Option,
    ToggleControl,
)
from param import (
    Curve,
    rand,
)
from topologies import (
    SpiralTopology,
    MirrorTopology,
    RepeatTopology,
)
from utils import (mk_bounce, mk_bump)

class BumpFeature(Feature):
    def __init__(self,
                 name: str,
                 attr_name: str,
                 min_v: float=0,
                 max_v: float=1):
        vals = [o for o in ZERO + FRACS if min_v <= o.value <= max_v]
        self.attr_name = attr_name
        self._enabled = ToggleControl("Enabled")
        self._start = Control("Start", vals)
        self._end = Control("End", vals)
        self._curved = ToggleControl("Curved")
        self._curve = Control("Curve", CURVES)
        self._period = Control("Period", PERIODS)

        super(BumpFeature, self).__init__(name, [
            self._enabled,
            self._start,
            self._end,
            self._curved,
            self._curve,
            self._period,
        ])

    @property
    def value(self) -> dict:
        if not self._enabled.value:
            val = 0
        elif not self._curved.value:
            val = self._start.value
        else:
            val = Curve(self._curve.value, mk_bump(
                self._period.value,
                self._start.value,
                self._end.value,
            ))
        return {self.attr_name: val}

    def visible_controls(self) -> list[Control]:
        if not self._enabled.value:
            return self.controls[:1]
        if not self._curved.value:
            return [self._enabled, self._start, self._curved]
        else:
            return self.controls

class BounceFeature(Feature):
    def __init__(self,
                 name: str,
                 attr_name: str,
                 max_v: float=1):
        vals = [o for o in FRACS if o.value <= max_v]
        self.attr_name = attr_name
        self._enabled = ToggleControl("Enabled")
        self._curved = ToggleControl("Curved")
        self._curve = Control("Curve", CURVES)
        self._period = Control("Period", PERIODS)
        self._value = Control("Value", vals)

        super(BounceFeature, self).__init__(name, [
            self._enabled,
            self._value,
            self._curved,
            self._curve,
            self._period,
        ])

    @property
    def value(self) -> dict:
        if not self._enabled.value:
            val = 0
        elif not self._curved.value:
            val = self._value.value
        else:
            val = Curve(self._curve.value, mk_bounce(
                self._period.value,
                self._value.value,
            ))
        return {self.attr_name: val}

    def visible_controls(self):
        if not self._enabled.value:
            return self.controls[:1]
        if not self._curved.value:
            return [self._enabled, self._value, self._curved]
        else:
            return self.controls

class FlashFeature(BumpFeature):
    def __init__(self, min_v: float=0, max_v: float=1):
        super(FlashFeature, self).__init__("Flash", "flash", min_v, max_v)

class FlickerFeature(BumpFeature):
    def __init__(self, min_v: float=0, max_v: float=1):
        super(FlickerFeature, self).__init__("Flicker", "flicker", min_v, max_v)

class FlitterFeature(BumpFeature):
    def __init__(self, min_v: float=0, max_v: float=1):
        super(FlitterFeature, self).__init__("Flitter", "flitter", min_v, max_v)

class FluxFeature(BounceFeature):
    def __init__(self, max_v: float=1):
        super(FluxFeature, self).__init__("Flux", "flux", max_v)

class SparklesFeature(Feature):
    def _mk_sparkle(self,
                    w: float | None=None,
                    h: float | None=None,
                    s: float | None=None,
                    l: float | None=None,
                    make_white: bool=False):
        def func(color: Color) -> Color:
            if color.l != -1.0 and make_white:
                return Color(w=1, s=0.0, l=-0.75)
            return Color(
                w=w if w is not None else color.w,
                h=h if h is not None else color.h,
                s=s if s is not None else color.s,
                l=l if l is not None else color.l,
            )
        return func

    def random_sparkle(self, color: Color) -> Color:
        return Color(
            w=color.w,
            h=color.h + rand(-0.5, 0.5)(0),
            s=color.s,
            l=color.l,
        )

    def rainbow_sparkle(self, color: Color) -> Color:
        if self.rainbow is None:
            return color
        return Color(
            w=color.w,
            h=color.h + rand(-self.rainbow.value / 2, self.rainbow.value / 2)(0),
            s=color.s,
            l=color.l,
        )

    def flux_sparkle(self, color: Color) -> Color:
        if self.flux is None:
            return color
        return Color(
            w=color.w,
            h=color.h + rand(-self.flux._value.value / 2, self.flux._value.value / 2)(0),
            s=color.s,
            l=color.l,
        )

    def __init__(self, rainbow: Control | None=None, flux: FluxFeature | None=None, max_v: float=1):
        self.rainbow = rainbow
        self.flux = flux
        effects = [
            ("base", self._mk_sparkle(l=0)),
            ("base_whiten", self._mk_sparkle(l=0, make_white=True)),
            ("blank", self._mk_sparkle(l=-1)),
            ("invert", self._mk_sparkle(h=0.5, l=0)),
            ("invert_whiten", self._mk_sparkle(h=0.5, l=0, make_white=True)),
            ("whiten", self._mk_sparkle(w=1, s=0, l=-0.75)),
            ("random", self.random_sparkle),
        ]
        if self.rainbow is not None:
            effects.append(("Rainbow", self.rainbow_sparkle))
        if self.flux is not None:
            effects.append(("Flux", self.flux_sparkle))

        self._enabled = ToggleControl("Enabled")
        self._curved = ToggleControl("Curved")
        self._curve = Control("Curve", CURVES)
        self._period = Control("Period", PERIODS)
        # a pattern that lights little of the tree takes fewer sparkles: blank ones at every light
        # leave it black
        shares = [o for o in ZERO + FRACS if o.value <= max_v]
        self._start = Control("Start", shares)
        self._end = Control("End", shares)
        self._effect = Control("Effect", [Option(n, v) for n, v in effects]) 

        super(SparklesFeature, self).__init__("Sparkles", [
            self._enabled,
            self._start,
            self._end,
            self._curved,
            self._curve,
            self._period,
            self._effect,
        ])

    def visible_controls(self) -> list[Control]:
        if not self._enabled.value:
            return [self._enabled]
        if not self._curved.value:
            return [
                self._enabled,
                self._curved,
                self._start,
                self._effect,
            ]
        return self.controls

    @property
    def value(self) -> dict:
        if not self._enabled.value:
            sparkles = 0
        elif self._curved.value:
            sparkles = Curve(self._curve.value, mk_bump(
                self._period.value,
                self._start.value,
                self._end.value))
        else:
            sparkles = self._start.value
        return {
            "sparkles": sparkles,
            "sparkle_func": self._effect.value,
        }

    def randomize(self):
        for c in self.controls:
            c.randomize()

class SpiralFeature(Feature):
    def __init__(self):
        self._enabled = ToggleControl("Enabled")
        self._spirals = Control("Spirals", FRACS)
        self._direction = Control("Direction", DIRECTIONS)
        self._curve = Control("Curve", CURVES)
        self._period = Control("Period", PERIODS)
        
        super(SpiralFeature, self).__init__("Spiral", [
            self._enabled,
            self._spirals,
            self._direction,
            self._curve,
            self._period,
        ])

    @property
    def value(self):
        if not self._enabled.value:
            val = 0
        else:
            val = Curve(self._curve.value, mk_bounce(
                self._period.value,
                self._spirals.value * self._direction.value,
            ))
        return {"spiral": val}

    def visible_controls(self) -> list[Control]:
        if not self._enabled.value:
            return [self._enabled]
        else:
            return self.controls

class SpiralTopologyFeature(Feature):
    def __init__(self,
                 toggleable=True,
                 force_curve=False,
                 repeats: list[Option]=INTS26):
        self._repeats = Control("Repeats", repeats)
        self._mirrored = ToggleControl("Mirrored")
        self._enabled = ToggleControl("Enabled")
        self._value = Control("Twists", [Option(str(v), v) for v in [
            1, 1.5, 2, 3
        ]])
        self._direction = Control("Direction", DIRECTIONS + [Option("both", "both")])
        self._mid = Control("Mid", ZERO + FRACS)
        self._curved = ToggleControl("Curved")
        self._curve = Control("Curve", CURVES)
        self._period = Control("Period", PERIODS)
        self.force_curve = force_curve
        self.toggleable = toggleable
        features = [
            self._repeats,
            self._mirrored,
            self._enabled,
            self._value,
            self._direction,
            self._mid,
            self._curved,
            self._curve,
            self._period,
        ]
        if not toggleable:
            features.remove(self._enabled)
        if not force_curve:
            features.remove(self._curved)
        
        super(SpiralTopologyFeature, self).__init__("Spiral", features)

    @property
    def value_param(self):
        if not self._enabled.value and self.toggleable:
            return 0
        if not self._curved.value and not self.force_curve:
            return self._value.value
        if self._direction.value == "both":
            return Curve(self._curve.value, mk_bounce(
                self._period.value,
                self._value.value,
                -self._value.value,
            ))
        return Curve(self._curve.value, mk_bounce(
            self._period.value,
            self._value.value * self._direction.value,
        ))

    @property
    def value(self):
        Topology = MirrorTopology if self._mirrored.value else RepeatTopology
        return {"topologies": [
            Topology(self._repeats.value),
            SpiralTopology(self.value_param * 3, self._mid.value)
        ]}

    def visible_controls(self) -> list[Control]:
        if self.force_curve:
            curve = [self._value, self._direction, self._mid, self._curve, self._period]
        else:
            curve = [self._value, self._direction, self._mid, self._curved]
            if self._curved.value:
                curve += [self._curve, self._period]

        if self.toggleable:
            controls = [self._repeats, self._mirrored, self._enabled]
            if self._enabled.value:
                controls += curve
        else:
            controls = [self._repeats, self._mirrored] + curve

        return controls

class SpinFeature(Feature):
    def __init__(self):
        self._enabled = ToggleControl("Enabled")
        self._spin = Control("Spin", FRACS)
        self._direction = Control("Direction", DIRECTIONS + [Option("both", "both")])
        self._curve = Control("Curve", CURVES)
        self._period = Control("Period", PERIODS)
        # in Performance, the hand's spin in place of the controls', for patterns that build it in
        self.driven = None

        super(SpinFeature, self).__init__("Spin", [
            self._enabled,
            self._spin,
            self._direction,
            self._curve,
            self._period,
        ])

    @property
    def value_param(self):
        if self.driven is not None:
            return self.driven
        if not self._enabled.value:
            return 0
        if self._direction.value == "both":
            return Curve(self._curve.value, mk_bounce(
                self._period.value,
                self._spin.value,
                -self._spin.value,
            ))
        return Curve(self._curve.value, mk_bounce(
            self._period.value,
            self._spin.value * self._direction.value,
        ))

    @property
    def value(self):
        return {"spin": self.value_param}

    def visible_controls(self) -> list[Control]:
        if not self._enabled.value:
            return [self._enabled]
        else:
            return self.controls

# 0 first, then later and later, then earliest round to just early
LATENCIES = [Option(f"{ms:+d} ms" if ms else "0 ms", ms / 1000)
             for ms in list(range(0, 151, 25)) + list(range(-150, 0, 25))]

class MusicFeature(Feature):
    """How the music the page hears drives the tree: one feature for the whole show, held by the
    Blender and in no pattern, so every pattern plays under it unchanged."""
    def __init__(self):
        self._on = ToggleControl("On")
        self._streamers = Control("Streamers", [Option(n, v) for n, v in [
            ("off", 0),
            ("every beat", 1),
            ("every 2 beats", 2),
            ("every bar", 4),
        ]])
        self._flash = Control("Flash", [Option(n, v) for n, v in [
            ("off", None),
            ("whole tree", "tree"),
            ("chasing sectors", "chase"),
        ]])
        self._sparkles = ToggleControl("Sparkle rate")
        self._palette = ToggleControl("Palette")
        self._feel = ToggleControl("Feel")
        self._spin = Control("Spin lock", [Option(n, v) for n, v in [
            ("off", 0),
            ("4 bars", 4),
            ("8 bars", 8),
        ]])
        self._latency = Control("Latency", LATENCIES)
        super(MusicFeature, self).__init__("Music", [
            self._on,
            self._streamers,
            self._flash,
            self._sparkles,
            self._palette,
            self._feel,
            self._spin,
            self._latency,
        ])
        # every link starts on, as the toggles do: a save keeps whichever he switches off
        for control in [self._streamers, self._flash, self._spin]:
            control.set(1)

    @property
    def value(self) -> dict:
        return {
            "on": self._on.value,
            "streamers": self._streamers.value,  # beats a launch, 0 off
            "flash": self._flash.value,
            "sparkles": self._sparkles.value,
            "palette": self._palette.value,
            "feel": self._feel.value,
            "spin": self._spin.value,  # bars a turn, 0 off
            "latency": self._latency.value,  # seconds
        }

    def visible_controls(self) -> list[Control]:
        if not self._on.value:
            return [self._on]
        return self.controls

    def randomize(self):
        # On and Latency stay as set
        for control in self.controls[1:-1]:
            control.randomize()

class BlendFeature(Feature):
    """How the pattern comes in at a change, and the grain of its flicker, flitter, flux, flash and sparkles."""
    def __init__(self):
        self._transition = Control("Transition", [Option(n, v) for n, v in [
            ("crossfade", "crossfade"),
            ("sweep round", "sweep"),
            ("rise", "rise"),
            ("spiral in", "spiral"),
        ]])
        self._grain = Control("Grain", [Option(n, n) for n in ["smooth", "raw"]])
        super(BlendFeature, self).__init__("Blend", [
            self._transition,
            self._grain,
        ])

    @property
    def value(self):
        return {"transition": self._transition.value, "grain": self._grain.value}

    def randomize(self):
        # the grain stays as set: smooth unless raw is picked
        self._transition.randomize()

class RepeatTopologyFeature(Feature):
    def __init__(self):
        self._count = Control("Repeats", INTS16)
        self._mirrored = ToggleControl("Mirrored")
        super(RepeatTopologyFeature, self).__init__("Repeats", [
            self._count,
            self._mirrored,
        ])

    @property
    def value(self):
        Topology = RepeatTopology if self._mirrored.value else MirrorTopology
        return {"topologies": [Topology(self._count.value)]}
