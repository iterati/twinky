"""The rotation's patterns, each with the features that are its own."""
from pytweening import linear
from colors import (
    BaseColor,
    SplitColor,
    WindowColor,
    FallingColor,
    periodic_choices,
)
from control import (
    CURVES,
    FRACS,
    HALVES053,
    HALVES056,
    INTS26,
    PERIODS,
    ZERO,
    Control,
    Feature,
    Option,
    ToggleControl,
    WiredPattern,
)
from layers import (
    BlendFeature,
    FlickerFeature,
    FlitterFeature,
    FluxFeature,
    SparklesFeature,
    SpinFeature,
    SpiralTopologyFeature,
)
from param import (
    Curve,
    const,
    rand,
    choice,
)
from streamer import (
    Direction,
    Spin,
    StreamerFunc,
    RandomColorStreamerFunc,
    StreamerValue,
    StreamerChoices,
    CombinedChoices,
)
from topologies import (
    DistortTopology,
    MirrorTopology,
)
from utils import (mk_bounce, mk_bump)

class BasicBitchFeature(Feature):
    def __init__(self):
        self._enabled = ToggleControl("Enabled")
        self._curve = Control("Curve", CURVES)
        # a slower pulse at full Intensity stays black for seconds on end
        self._period = Control("Period", PERIODS[:-2])
        self._intensity = Control("Intentsity", FRACS)

        super(BasicBitchFeature, self).__init__("Pulse", [
            self._enabled,
            self._intensity,
            self._curve,
            self._period,
        ])

    @property
    def value(self):
        if not self._enabled.value:
            val = BaseColor(l=0)
        else:
            val = BaseColor(l=Curve(self._curve.value, mk_bump(
                self._period.value,
                -self._intensity.value,
            )))
        return {"base_color": val}

    def visible_controls(self) -> list[Control]:
        if not self._enabled.value:
            return [self._enabled]
        return self.controls

class BasicBitch(WiredPattern):
    def __init__(self):
        self._flux = FluxFeature()
        super(BasicBitch, self).__init__("Basic Bitch")
        self.features = [
            BasicBitchFeature(),
            FlickerFeature(),
            FlitterFeature(),
            self._flux,
            SparklesFeature(flux=self._flux, max_v=1/2),
            BlendFeature(),
        ]

class CircusTentFeature(Feature):
    def __init__(self):
        self._delay = Control("Delay", [Option("0.25", 0.25)] + HALVES053)
        self._splits = Control("splits", [Option(str(v), v) for v in [2, 3, 4]])
        self._rainbow = Control("Rainbow", ZERO + FRACS)
        self._curved = ToggleControl("Rainbow Curved")
        self._curve = Control("Rainbow Curve", CURVES)
        self._period = Control("Rainbow Period", PERIODS)
        super(CircusTentFeature, self).__init__("Circus Tent", [
            self._delay,
            self._splits,
            self._rainbow,
            self._curved,
            self._curve,
            self._period,
        ])

    @property
    def value(self):
        if self._curved.value:
            rainbow = Curve(self._curve.value, mk_bounce(
                self._period.value,
                self._rainbow.value,
            ))
        else:
            rainbow = self._rainbow.value

        if self._splits.value == 2:
            fns = [[
                BaseColor(h=rainbow * 0.0, l=-1),
                BaseColor(h=rainbow * 0.5, l=0, suppress=["sparkles"]),
            ], [
                BaseColor(h=rainbow * 0.0, l=0, suppress=["sparkles"]),
                BaseColor(h=rainbow * 0.5, l=0, suppress=["sparkles"]),
            ], [
                BaseColor(h=rainbow * 0.0, l=0, suppress=["sparkles"]),
                BaseColor(h=rainbow * 0.5, l=-1),
            ], [
                BaseColor(h=rainbow * 0.0, l=0, suppress=["sparkles"]),
                BaseColor(h=rainbow * 0.5, l=0, suppress=["sparkles"]),
            ]]

        elif self._splits.value == 3:
            fns = [[
                BaseColor(h=rainbow * 1/3, l=-1),
                BaseColor(h=rainbow *   0, l=0, suppress=["sparkles"]),
                BaseColor(h=rainbow * 2/3, l=0, suppress=["sparkles"]),
            ], [
                BaseColor(h=rainbow * 1/3, l=0, suppress=["sparkles"]),
                BaseColor(h=rainbow *   0, l=0, suppress=["sparkles"]),
                BaseColor(h=rainbow * 2/3, l=0, suppress=["sparkles"]),
            ], [
                BaseColor(h=rainbow * 1/3, l=0, suppress=["sparkles"]),
                BaseColor(h=rainbow *   0, l=-1),
                BaseColor(h=rainbow * 2/3, l=0, suppress=["sparkles"]),
            ], [
                BaseColor(h=rainbow * 1/3, l=0, suppress=["sparkles"]),
                BaseColor(h=rainbow *   0, l=0, suppress=["sparkles"]),
                BaseColor(h=rainbow * 2/3, l=0, suppress=["sparkles"]),
            ], [
                BaseColor(h=rainbow * 1/3, l=0, suppress=["sparkles"]),
                BaseColor(h=rainbow *   0, l=0, suppress=["sparkles"]),
                BaseColor(h=rainbow * 2/3, l=-1),
            ], [
                BaseColor(h=rainbow * 1/3, l=0, suppress=["sparkles"]),
                BaseColor(h=rainbow *   0, l=0, suppress=["sparkles"]),
                BaseColor(h=rainbow * 2/3, l=0, suppress=["sparkles"]),
            ]]
        else:
            fns = [[
                BaseColor(h=rainbow * 0.00, l=-1),
                BaseColor(h=rainbow * 0.25, l=0, suppress=["sparkles"]),
                BaseColor(h=rainbow * 0.50, l=-1),
                BaseColor(h=rainbow * 0.75, l=0, suppress=["sparkles"]),
            ], [
                BaseColor(h=rainbow * 0.00, l=0, suppress=["sparkles"]),
                BaseColor(h=rainbow * 0.25, l=0, suppress=["sparkles"]),
                BaseColor(h=rainbow * 0.50, l=0, suppress=["sparkles"]),
                BaseColor(h=rainbow * 0.75, l=0, suppress=["sparkles"]),
            ], [
                BaseColor(h=rainbow * 0.00, l=0, suppress=["sparkles"]),
                BaseColor(h=rainbow * 0.25, l=-1),
                BaseColor(h=rainbow * 0.50, l=0, suppress=["sparkles"]),
                BaseColor(h=rainbow * 0.75, l=-1),
            ], [
                BaseColor(h=rainbow * 0.00, l=0, suppress=["sparkles"]),
                BaseColor(h=rainbow * 0.25, l=0, suppress=["sparkles"]),
                BaseColor(h=rainbow * 0.50, l=0, suppress=["sparkles"]),
                BaseColor(h=rainbow * 0.75, l=0, suppress=["sparkles"]),
            ]]
        return {
            "base_color": SplitColor(
                self._splits.value,
                periodic_choices(self._delay.value, fns),
            )}

    def visible_controls(self) -> list[Control]:
        r = [self._delay, self._splits, self._rainbow, self._curved]
        if self._curved.value:
            r += [self._curve, self._period]
        return r


class CircusTent(WiredPattern):
    def __init__(self):
        self._base = CircusTentFeature()
        self._flux = FluxFeature(max_v=1/2)
        super(CircusTent, self).__init__("Circus Tent")
        self.features = [
            self._base,
            SpiralTopologyFeature(),
            SpinFeature(),
            FlickerFeature(max_v=1/2),
            FlitterFeature(max_v=1/2),
            self._flux,
            SparklesFeature(rainbow=self._base._rainbow, flux=self._flux),
            BlendFeature(),
        ]

class CoiledSpringFeature(Feature):
    def __init__(self,
                 topology: SpiralTopologyFeature,
                 spin: SpinFeature):
        self.topology = topology
        self.spin = spin
        self._delay = Control("Delay", [Option(str(v), v) for v in [
            0.5, 1, 1.5, 2, 3
        ]])
        self._split = Control("Split", FRACS)
        self._split_curved = ToggleControl("Split Curved")
        self._split_curve = Control("Split Curve", CURVES)
        self._split_period = Control("Split Period", PERIODS)
        self._rainbow = Control("Rainbow", FRACS)
        self._rainbow_curved = ToggleControl("Rainbow Curved")
        self._rainbow_curve = Control("Rainbow Curve", CURVES)
        self._rainbow_period = Control("Rainbow Period", PERIODS)

        super(CoiledSpringFeature, self).__init__("Coiled Spring", [
            self._delay,
            self._split,
            self._split_curved,
            self._split_curve,
            self._split_period,
            self._rainbow,
            self._rainbow_curved,
            self._rainbow_curve,
            self._rainbow_period,
        ])
        self._streamers = StreamerChoices(self._delay.value, [])

    @property
    def value(self):
        if self._split_curved.value:
            # from the narrowest Split, not from 0, where no window or streamer lights anything
            split = Curve(self._split_curve.value, mk_bump(
                self._split_period.value,
                FRACS[0].value,
                self._split.value))
        else:
            split = self._split.value
        if self._rainbow_curved.value:
            rainbow = Curve(self._rainbow_curve.value, mk_bump(
                self._rainbow_period.value,
                self._rainbow.value))
        else:
            rainbow = self._rainbow.value

        base_color = WindowColor(1 - split, [
            BaseColor(w=1, s=0, l=-0.75, suppress=["sparkles", "streamers"]),
            BaseColor(),
        ])
        self._streamers = StreamerChoices(self._delay.value, [[StreamerValue(
            move_dir=Direction.FROM_BOT,
            spin_dir=Spin.CLOCKWISE,
            angle=(i / self.topology._repeats.value) + self.spin.value_param,
            spin=self.topology.value_param,
            length=2.0,
            width=split / self.topology._value.value,
            lifetime=self._delay.value,
            func=StreamerFunc(
                h= (i + o) * (rainbow / self.topology._value.value),
                w=0,
                s=1,
                l=0.0,
            ),
        ) for i in range(int(self.topology._value.value))] for o in range(4)])

        return {
            "base_color": base_color,
            "streamers": self._streamers,
        }

    def visible_controls(self) -> list[Control]:
        r = [self._delay]
        r += [self._split, self._split_curved]
        if self._split_curved.value:
            r += [self._split_curve, self._split_period]
        r += [self._rainbow, self._rainbow_curved]
        if self._rainbow_curved.value:
            r += [self._rainbow_curve, self._rainbow_period]
        return r

class CoiledSpring(WiredPattern):
    def __init__(self):
        self._topology = SpiralTopologyFeature(toggleable=False, force_curve=True)
        self._spin = SpinFeature()
        super(CoiledSpring, self).__init__("Coiled Spring")
        self.features = [
            CoiledSpringFeature(self._topology, self._spin),
            self._topology,
            self._spin,
            FlickerFeature(max_v=1/2),
            FlitterFeature(max_v=1/2),
            FluxFeature(max_v=1/2),
            BlendFeature(),
        ]

class ConfettiFeature(Feature):
    def __init__(self):
        self._direction = Control("Direction", [Option(n, v) for n, v in [
            ("\u2193 ", [Direction.FROM_TOP]),
            ("\u2191 ", [Direction.FROM_BOT]),
            ("\u21c5 ", [Direction.FROM_TOP, Direction.FROM_TOP]),
        ]])
        self._delay = Control("Delay", [Option(str(v), v) for v in [
            0.25, 0.5, 0.75, 1.0, 1.5
        ]])
        self._min = Control("Min Streamers", [Option("1", 1)])  # none at all is a black tree
        self._max = Control("Max Streamers", [Option(str(v), v) for v in range(1, 5)])
        self._rainbow = Control("Rainbow", ZERO + FRACS)
        self._rainbow_curved = ToggleControl("Rainbow Curved")
        self._rainbow_curve = Control("Rainbow Curve", CURVES)
        self._rainbow_period = Control("Rainbow Period", PERIODS)
        super(ConfettiFeature, self).__init__("Confetti", [
            self._direction,
            self._delay,
            self._min,
            self._max,
            self._rainbow,
            self._rainbow_curved,
            self._rainbow_curve,
            self._rainbow_period,
        ])

    @property
    def value(self):
        if self._rainbow_curved.value:
            rainbow = Curve(self._rainbow_curve.value, mk_bounce(
                self._rainbow_period.value,
                self._rainbow.value,
                -self._rainbow.value,
            ))
        else:
            rainbow = self._rainbow.value
        streamers = CombinedChoices([
            StreamerChoices(
                self._delay.value, [[
                    StreamerValue(
                        move_dir=move_dir,
                        spin_dir=spin_dir,
                        spin=spin,
                        width=width,
                        length=choice([0.25, 0.5]),
                        lifetime=rand(3, 6),
                        func=RandomColorStreamerFunc(-rainbow / 2, rainbow / 2, w=0, s=1, l=0),
                    )
                    for spin_dir in [Spin.CLOCKWISE, Spin.COUNTERCLOCKWISE]
                    for spin, width in [(0.5, 0.1), (1, 0.15), (1.5, 0.2)]
                    for _ in range(4)
                ]],
                choose=(self._min.value, self._max.value))
            for move_dir in self._direction.value
        ])
        return {"streamers": streamers}
        
class Confetti(WiredPattern):
    def __init__(self):
        self._base = ConfettiFeature()
        self._flux = FluxFeature()
        super(Confetti, self).__init__("Confetti")
        self.features = [
            self._base,
            FlickerFeature(),
            self._flux,
            SparklesFeature(
                rainbow=self._base._rainbow,
                flux=self._flux,
                max_v=1/2,
            ),
            BlendFeature(),
        ]

class FallingSnowFeature(Feature):
    def __init__(self):
        self._colors = Control("Colors", [Option(str(v), v) for v in [
            6, 8, 10, 12, 16,
        ]])
        self._skip = Control("Color Skip", [Option(n, v) for n, v in [
            ("1/8", 1/8),
            ("1/6", 1/6),
            ("1/4", 1/4),
            ("1/3", 1/3),
            ("3/8", 3/8),
            ("1/2", 1/2),
            ("2/3", 2/3),
            ("5/8", 5/8),
            ("3/4", 3/4),
            ("5/6", 5/6),
            ("7/8", 7/8),
        ]])
        self._fade = Control("Fade", ZERO + [Option("ramp", "linear")] + CURVES)
        self._fade_direction = Control("Fade Direction", [Option(n, v) for n, v in [
            ("\u2193 ", 1),
            ("\u2191 ", -1),
        ]])

        super(FallingSnowFeature, self).__init__("Falling Snow", [
            self._colors,
            self._skip,
            self._fade,
            self._fade_direction,
        ])

    @property
    def value(self):
        if self._fade.value == 0:
            fade = self._fade.value
        elif self._fade.value == "linear":
            if self._fade_direction.value == 1:
                fade = Curve(linear, [(0, 0), (1, -1)])
            else:
                fade = Curve(linear, [(0, -1), (1, 0)])
        else:
            if self._fade_direction.value == 1:
                fade = Curve(self._fade.value, mk_bump(1, 0, -1))
            else:
                fade = Curve(self._fade.value, mk_bump(1, -1, 0))

        return {"base_color": FallingColor(
            self._colors.value,
            self._skip.value,
            fade_func=fade,
        )}

class FallingSnow(WiredPattern):
    def __init__(self):
        self._flux = FluxFeature(max_v=1/2)
        super(FallingSnow, self).__init__("Falling Snow")
        self.features = [
            FallingSnowFeature(),
            FlickerFeature(),
            FlitterFeature(max_v=1/2),
            self._flux,
            SparklesFeature(flux=self._flux),
            BlendFeature(),
        ]

class GalaxusFeature(Feature):
    def __init__(self, spin: SpinFeature):
        self.spin = spin
        self._spirals = Control("Spirals", INTS26)
        self._delay = Control("Delay", HALVES056)
        self._width = Control("Width", FRACS)
        self._width_curved = ToggleControl("Width Curved")
        self._width_curve = Control("Width Curve", CURVES)
        self._width_period = Control("Width Period", PERIODS[1:-3])
        self._rainbow = Control("Rainbow", FRACS)
        self._rainbow_curved = ToggleControl("Rainbow Curved")
        self._rainbow_curve = Control("Rainbow Curve", CURVES)
        self._rainbow_period = Control("Rainbow Period", PERIODS)
        super(GalaxusFeature, self).__init__("Galaxus", [
            self._spirals,
            self._delay,
            self._width,
            self._width_curved,
            self._width_curve,
            self._width_period,
            self._rainbow,
            self._rainbow_curved,
            self._rainbow_curve,
            self._rainbow_period,
        ])

    @property
    def value(self):
        if self._width_curved.value:
            # from the narrowest Width, not from 0, where no streamer lights anything
            width = Curve(self._width_curve.value, mk_bump(
                self._width_period.value,
                FRACS[0].value,
                self._width.value,
            ))
        else:
            width = self._width.value
        if self._rainbow_curved.value:
            rainbow = Curve(self._rainbow_curve.value, mk_bump(
                self._rainbow_period.value,
                self._rainbow.value,
            ))
        else:
            rainbow = self._rainbow.value

        streamers = [
            [
                [
                    StreamerValue(
                        func=StreamerFunc(
                            w=0,
                            h=x * rainbow * ((i + 1) / (self._spirals.value + 1)),
                            s=1,
                            l=0,
                            make_white=True,
                            ignore_color=True,
                        ),
                        move_dir=m,
                        spin_dir=Spin.CLOCKWISE,
                        angle=(i / self._spirals.value) + self.spin.value_param + (y / self._spirals.value),
                        spin=spin,
                        width=width / self._spirals.value,
                        length=1.0,
                        lifetime=self._delay.value,
                    ) for i in range(self._spirals.value)
                ] for spin in [0.5, -0.5]
            ] for x, y, m in zip(
                [0.5, -0.5],
                [0, 0.5],
                [Direction.FROM_BOT, Direction.FROM_TOP],
            )
        ]
        self._streamers = CombinedChoices([
            StreamerChoices(self._delay.value, streamers[0]),
            StreamerChoices(self._delay.value, streamers[1], delay_offset=self._delay.value/2),
        ])

        return {"streamers": self._streamers}

    def visible_controls(self) -> list[Control]:
        if not self._width_curved.value:
            width = [self._width, self._width_curved]
        else:
            width = [self._width, self._width_curved, self._width_curve, self._width_period]
        if not self._rainbow_curved.value:
            rainbow = [self._rainbow, self._rainbow_curved]
        else:
            rainbow = [self._rainbow, self._rainbow_curved, self._rainbow_curve, self._rainbow_period]

        return [self._spirals, self._delay] + width + rainbow

class Galaxus(WiredPattern):
    def __init__(self):
        self._spin = SpinFeature()
        self._base = GalaxusFeature(self._spin)
        self._flux = FluxFeature(max_v=1/2)
        super(Galaxus, self).__init__("Galaxus")
        self.features = [
            self._base,
            self._spin,
            FlickerFeature(max_v=1/2),
            self._flux,
            SparklesFeature(
                rainbow=self._base._rainbow,
                flux=self._flux,
                max_v=1/2,
            ),
            BlendFeature(),
        ]

class GroovyFeature(Feature):
    def __init__(self):
        self._distort = Control("Distort", FRACS[:-3])
        self._distort_curved = ToggleControl("Distort Curved")
        self._distort_curve = Control("Distort Curve", CURVES)
        self._distort_period = Control("Distort Period", PERIODS[3:])
        self._distort_mid = Control("Distort Mid", FRACS[:-3])
        self._distort_mid_curved = ToggleControl("Distort Mid Curved")
        self._distort_mid_curve = Control("Distort Mid Curve", CURVES)
        self._distort_mid_period = Control("Distort Mid Period", PERIODS[3:])
        self._rainbow = Control("Rainbow", FRACS)
        self._rainbow_curved = ToggleControl("Rainbow Curved")
        self._rainbow_curve = Control("Rainbow Curve", CURVES)
        self._rainbow_period = Control("Rainbow Period", PERIODS)

        super(GroovyFeature, self).__init__("Groovy", [
            self._distort,
            self._distort_curve,
            self._distort_period,
            self._distort_mid,
            self._distort_mid_curve,
            self._distort_mid_period,
            self._rainbow,
            self._rainbow_curved,
            self._rainbow_curve,
            self._rainbow_period,
        ])

    @property
    def value(self):
        distort = Curve(self._distort_curve.value, mk_bounce(
            self._distort_period.value,
            self._distort.value,
            -self._distort.value,
        ))
        distort_mid = Curve(self._distort_mid_curve.value, mk_bounce(
            self._distort_mid_period.value,
            -self._distort_mid.value,
        ))
        if self._rainbow_curved.value:
            rainbow = Curve(self._rainbow_curve.value, mk_bounce(
                self._rainbow_period.value,
                -self._rainbow.value,
            ))
        else:
            rainbow = self._rainbow.value
        return {
            "base_color": SplitColor(6, [
                BaseColor(h=-rainbow, l=0.0, spread=False, suppress=["sparkles"]),
                BaseColor(l=-1),
                BaseColor(l=0.0, spread=False, suppress=["sparkles"]),
                BaseColor(l=0.0, spread=False, suppress=["sparkles"]),
                BaseColor(l=-1),
                BaseColor(h=rainbow, l=0.0, spread=False, suppress=["sparkles"]),
            ]),
            "topologies": [
                DistortTopology(
                    self._distort_curve.value,
                    distort,
                    -distort,
                    distort_mid,
                ),
                MirrorTopology(2),
            ],
        }

    def visible_controls(self) -> list[Control]:
        if not self._rainbow_curved.value:
            return [
                self._distort,
                self._distort_curve,
                self._distort_period,
                self._distort_mid,
                self._distort_mid_curve,
                self._distort_mid_period,
            ] + [
                self._rainbow,
                self._rainbow_curved
            ]
        else:
            return self.controls

class Groovy(WiredPattern):
    def __init__(self):
        self._base = GroovyFeature() 
        self._flux = FluxFeature(max_v=1/2)
        super(Groovy, self).__init__("Groovy")
        self.features = [
            self._base,
            FlickerFeature(),
            FlitterFeature(max_v=1/2),
            self._flux,
            SparklesFeature(
                rainbow=self._base._rainbow,
                flux=self._flux,
            ),
            BlendFeature(),
        ]

class RainbowStormFeature(Feature):
    def __init__(self):
        self._fade = Control("Fade", ZERO + [Option("ramp", "linear")] + CURVES)
        self._fade_direction = Control("Fade Direction", [Option(n, v) for n, v in [
            ("\u2193 ", 1),
            ("\u2191 ", -1),
        ]])
        self._period0 = Control("Period0", PERIODS)
        self._period1 = Control("Period1", PERIODS)
        self._period2 = Control("Period2", PERIODS)
        self._period3 = Control("Period3", PERIODS)
        self._rainbow = Control("Rainbow", FRACS)
        self._rainbow_curved = ToggleControl("Rainbow Curved")
        self._rainbow_curve = Control("Rainbow Curve", CURVES)
        self._rainbow_period = Control("Rainbow Period", PERIODS)
        super(RainbowStormFeature, self).__init__("Rainbow Storm", [
            self._fade,
            self._fade_direction,
            self._period0,
            self._period1,
            self._period2,
            self._rainbow,
            self._rainbow_curved,
            self._rainbow_curve,
            self._rainbow_period,
        ])

    @property
    def value(self):
        if self._fade.value == 0:
            fade = self._fade.value
        elif self._fade.value == "linear":
            if self._fade_direction.value == 1:
                fade = Curve(linear, [(0, 0), (1, -1)])
            else:
                fade = Curve(linear, [(0, -1), (1, 0)])
        else:
            if self._fade_direction.value == 1:
                fade = Curve(self._fade.value, mk_bump(1, 0, -1))
            else:
                fade = Curve(self._fade.value, mk_bump(1, -1, 0))
            
        if self._rainbow_curved.value:
            rainbow = Curve(self._rainbow_curve.value, mk_bounce(
                self._rainbow_period.value,
                self._rainbow.value,
                -self._rainbow.value
            )) / 2
        else:
            rainbow = self._rainbow.value / 2
        return {
            "base_color": SplitColor(3, [
                FallingColor(8, 3/8, period=self._period0.value, fade_func=fade),
                FallingColor(12, 5/12, period=self._period1.value,
                             hue_func=rainbow,
                             fade_func=fade),
                FallingColor(16, 7/16, period=self._period2.value,
                             hue_func=-rainbow,
                             fade_func=fade),
            ])
        }

    def visible_controls(self) -> list[Control]:
        if not self._rainbow_curved.value:
            return self.controls[:-3]
        else:
            return self.controls
    
class RainbowStorm(WiredPattern):
    def __init__(self):
        self._base = RainbowStormFeature()
        self._flux = FluxFeature(max_v=1/2)
        super(RainbowStorm, self).__init__("Rainbow Storm")
        self.features = [
            self._base,
            SpiralTopologyFeature(),
            SpinFeature(),
            FlickerFeature(max_v=1/2),
            FlitterFeature(max_v=1/2),
            self._flux,
            SparklesFeature(
                rainbow=self._base._rainbow,
                flux=self._flux,
            ),
            BlendFeature(),
        ]

class SlidingDoorFeature(Feature):
    def __init__(self):
        self._window_curve = Control("Window Curve", CURVES)
        self._window_period = Control("Window Period", PERIODS)
        self._rainbow = Control("Rainbow", FRACS)
        self._rainbow_curved = ToggleControl("Rainbow Curved")
        self._rainbow_curve = Control("Rainbow Curve", CURVES)
        self._rainbow_period = Control("Rainbow Period", PERIODS)
        self._streamers = ToggleControl("Streamers")
        self._streamer_delay = Control("Streamer Delay", HALVES056)
        super(SlidingDoorFeature, self).__init__("Sliding Door", [
            self._window_curve,
            self._window_period,
            self._rainbow,
            self._rainbow_curved,
            self._rainbow_curve,
            self._rainbow_period,
            self._streamers,
            self._streamer_delay,
        ])

    @property
    def value(self):
        # the door stays a crack open: shut, the whole tree is black
        window = Curve(self._window_curve.value, mk_bump(
            self._window_period.value, FRACS[0].value, 1))

        if self._rainbow_curved.value:
            rainbow = Curve(self._rainbow_curve.value, mk_bounce(
                self._rainbow_period.value,
                self._rainbow.value,
                -self._rainbow.value,
            ))
            spread = Curve(self._rainbow_curve.value, mk_bump(
                self._rainbow_period.value,
                self._rainbow.value / 2,
                -self._rainbow.value / 2,
            ))
        else:
            rainbow = self._rainbow.value
            spread = self._rainbow.value / 2
            
        if self._streamers.value:
            s = [
                [
                    [
                        StreamerValue(
                            move_dir=move_dir,
                            spin_dir=spin_dir,
                            spin=Curve(const, mk_bump(self._streamer_delay.value * 2, 1, 0.5)),
                            length=1.0,
                            width=Curve(const, mk_bump(self._streamer_delay.value * 2, 0.1, 0.15)),
                            lifetime=2 * self._streamer_delay.value,
                            func=func,
                        ) for spin_dir in [Spin.CLOCKWISE, Spin.COUNTERCLOCKWISE]
                    ] for move_dir in [Direction.FROM_BOT, Direction.FROM_TOP]
                ] for func in [
                    StreamerFunc(h=rainbow * 0.25, l=0, make_white=True),
                    StreamerFunc(h=-rainbow * 0.25, l=0.75, make_white=True),
                ]
            ]
            streamers = CombinedChoices([
                StreamerChoices(self._streamer_delay.value, s[0]),
                StreamerChoices(self._streamer_delay.value, s[1]),
            ])
        else:
            streamers = []
        
        return {
            "base_color": WindowColor(window, [
                BaseColor(spread=False),
                BaseColor(h=rainbow, l=0, suppress=["sparkles", "streamers"], spread=False),
            ]),
            "spread": spread,
            "streamers": streamers,
        }

    def visible_controls(self) -> list[Control]:
        window = [self._window_curve, self._window_period]
        if not self._rainbow_curved.value:
            rainbow = [
                self._rainbow,
                self._rainbow_curved,
                self._rainbow_curve,
                self._rainbow_period,
            ]
        else:
            rainbow = [
                self._rainbow,
                self._rainbow_curved,
                self._rainbow_curve,
                self._rainbow_period,
            ]
        if not self._streamers.value:
            streamers = [self._streamers]
        else:
            streamers = [self._streamers, self._streamer_delay]
        return window + rainbow + streamers

class SlidingDoor(WiredPattern):
    def __init__(self):
        self._base = SlidingDoorFeature()
        self._flux = FluxFeature()
        super(SlidingDoor, self).__init__("Sliding Door")
        self.features = [
            self._base,
            SpiralTopologyFeature(),
            SpinFeature(),
            FlickerFeature(max_v=1/2),
            FlitterFeature(max_v=1/2),
            self._flux,
            SparklesFeature(
                rainbow=self._base._rainbow,
                flux=self._flux,
                max_v=1/2,
            ),
            BlendFeature(),
        ]

class SpiralTopFeature(Feature):
    def __init__(self):
        self._window_period = Control("Window Period", PERIODS[:6])
        self._window_curve = Control("Window Curve", CURVES)
        self._spread = Control("Spread", FRACS[1:-1])
        super(SpiralTopFeature, self).__init__("Spiral Top", [
            self._window_period,
            self._window_curve,
            self._spread,
        ])

    @property
    def value(self):
        return {
            "base_color": WindowColor(Curve(self._window_curve.value, [
                (0, 0),
                (self._window_period.value, 1),
            ])),
            "spread": self._spread.value,
        }

class SpiralTop(WiredPattern):
    def __init__(self):
        self._base = SpiralTopFeature() 
        self._flux = FluxFeature(max_v=1/2)
        super(SpiralTop, self).__init__("Spiral Top")
        self.features = [
            self._base,
            SpiralTopologyFeature(toggleable=False, force_curve=True),
            SpinFeature(),
            FlickerFeature(max_v=1/2),
            FlitterFeature(max_v=1/2),
            self._flux,
            SparklesFeature(
                rainbow=self._base._spread,
                flux=self._flux,
            ),
            BlendFeature(),
        ]
