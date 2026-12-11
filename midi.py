"""twinky's MIDI controllers, each on its own thread that reads it and keeps its LEDs in step with the
Blender; a change goes through the TUI's queue as the remote's do.

The Behringer X-Touch Mini, in its MC (Mackie Control) mode: its knobs set the selected feature's
controls, its buttons pick the feature and run the walk's commands, its fader sets the walk's pace, and
its LEDs show it all.

The Numark DJ2GO2 (Windows calls it "Numark MixTrack Go") plays DJ mode, Performance: two decks, each a
pattern on its own clock, and the crossfader between them. Either Sync starts it and ends it, as d in the
TUI does; out of it the rest of the DJ2GO2 does nothing, so a bumped control can't take over the walk.

    sync               Performance on or off (lit: on)

    crossfader         from the left deck to the right
    pitch fader        the deck's speed: 1x at the middle, to 4x pulled down and 1/4x pushed up
    jog wheel          spun on, the deck faster; spun back, slower and then backwards, easing back to
                       its own speed; a hand on its top holds the deck, to scratch it by hand
    play               the deck playing or held (lit: playing)
    cue                the deck backwards (lit: backwards)
    PFL                the DJ page's help screen (lit: the deck the crossfader favours, which the
                       X-Touch's knobs work on)
    load 1 / load 2    a random pattern onto the deck

On Windows it talks to winmm directly; elsewhere it needs mido with a backend such as python-rtmidi.

The surface, in MC mode:

    knobs 1-8          the selected feature's visible controls, a page of 8 (rings: each one's option)
    knob push          the control's next option, round to the first
    top row 1-8        pick a feature (lit: selected, blinking: pinned)
    MC                 the walk on or paused (lit: walking)
    2nd                Stay (lit: on)
    <<                 Back (lit: a step to undo)
    >>                 Nudge
    LOOP               pin the selected feature (lit: pinned)
    stop               held a second: save the pattern (lit: saved; blinking: held, not yet saved)
    play               change to a random pattern (blinking: changing)
    record             randomize the selected feature
    layer A / B        the previous / next page of 8 controls (lit: there is one)
    fader              the walk's pace: 10 seconds a step at the bottom to 1 at the top, logarithmic
"""
import logging
import math
from queue import Empty, Queue
import sys
import threading
import time

from commands import (
    crossfade,
    start_performance,
    ask_for_sync,
    aim,
    drive_bank,
    drive_core,
    drive_core_reset,
    drive_hit,
    drive_reset,
    drive_shuffle,
    hand_turn,
    drive_turn,
    deck_jog,
    deck_load,
    deck_pitch,
    deck_play,
    deck_reverse,
    deck_touch,
    nudge,
    pauseplay,
    shuffle_a_feature,
    random_pattern,
    randomize_feature,
    set_option,
    toggle_configured,
    toggle_help,
    toggle_pin,
    toggle_stay,
    walk_back,
    walk_seconds,
)
from control import ToggleControl
from core import FASTEST_DECK
from drive import BANKS, CORE_FROM, HAND_KNOB, Drive

log = logging.getLogger(__name__)

NAME = "X-TOUCH MINI"

# Mackie Control, on channel 1 but the fader's, on 9
NOTE_ON = 0x90
CC = 0xB0
FADER = 0xE8
KNOBS = range(0x10, 0x18)  # CC: 1-63 clockwise, 65-127 anticlockwise
RINGS = 0x30  # CC, a ring each: its mode << 4 | its position, 0 (off) to 11
PUSHES = range(0x20, 0x28)  # notes
TOP = [0x59, 0x5A, 0x28, 0x29, 0x2A, 0x2B, 0x2C, 0x2D]  # Click, Solo, Track, Send, Pan, Plug-in, EQ, Instrument
WALK, STAY, BACK, NUDGE, PIN, SAVE, CHANGE, SHUFFLE = 0x57, 0x58, 0x5B, 0x5C, 0x56, 0x5D, 0x5E, 0x5F
NOTE_OFF = 0x80
# Save sits among the walk's buttons, so a tap that misses its neighbour mustn't save: it takes a hold
SAVE_HOLD = 1.0
PAGE_DOWN, PAGE_UP = 0x54, 0x55  # Marker (layer A) and Nudge (layer B)
OFF, BLINK, ON = 0, 1, 127
RING_FILL = 2 << 4  # the ring lit from the left to its position
RING_PAN = 1 << 4  # the ring lit from its top to its position, either way: for a value through 0
RING_DOT = 0  # the ring's one light at its position: for an angle
POSITIONS = 11

# the fader's pace: 10 seconds a step at the bottom to 1 at the top
SLOWEST = 10.0
FASTEST = 1.0

def fader_seconds(value: int) -> float:
    """The pace for the fader's 14-bit value, logarithmic from SLOWEST at 0 to FASTEST at the top, to
    a tenth of a second."""
    share = min(max(value / 16383, 0.0), 1.0)
    return round(SLOWEST * (FASTEST / SLOWEST) ** share, 1)

def ring(control) -> int:
    """A ring's value for the control: a toggle full or off, else lit up to its option's place."""
    if isinstance(control, ToggleControl):
        return RING_FILL | POSITIONS if control.value else 0
    n = len(control.options)
    position = 1 + round(control.selected_idx * (POSITIONS - 1) / (n - 1)) if n > 1 else POSITIONS // 2 + 1
    return RING_FILL | position

def _control(a, pattern: str, fidx: int, cidx: int, name: str):
    """The visible control, if the pattern is still on show and the control still there by name."""
    if a.pattern.name != pattern or fidx >= len(a.pattern.features):
        return None
    controls = a.pattern.features[fidx].visible_controls()
    if cidx >= len(controls) or controls[cidx].name != name:
        return None
    return controls[cidx]

def step_option(pattern: str, fidx: int, cidx: int, name: str, step: int):
    """The control a knob turned: one option along, held at the ends rather than going round, a
    toggle On clockwise and Off anticlockwise. Dropped if the pattern or the control has gone, as the
    remote's are."""
    def func(a):
        control = _control(a, pattern, fidx, cidx, name)
        if control is None:
            return
        if isinstance(control, ToggleControl):
            oidx = 0 if step > 0 else 1
        else:
            oidx = min(max(control.selected_idx + step, 0), len(control.options) - 1)
        if oidx != control.selected_idx:
            set_option(fidx, cidx, oidx)(a)
    return func

def next_option(pattern: str, fidx: int, cidx: int, name: str):
    """The control a knob pushed: its next option, round to the first."""
    def func(a):
        control = _control(a, pattern, fidx, cidx, name)
        if control is not None:
            set_option(fidx, cidx, (control.selected_idx + 1) % len(control.options))(a)
    return func

class Surface:
    """A controller apart from its ports: what each message it sends does, and its LEDs as the Blender
    stands, each sent when it changes."""
    # the controller's port, by a part of its name
    name = ""
    # seconds after which every LED is sent again, changed or not, for a controller that goes back to
    # its own light show when it hears nothing; None for never
    resend_every: float | None = None

    def __init__(self, animation, put, send):
        self.animation = animation
        self.put = put  # queues a command for the Blender
        self.send = send  # sends a MIDI message, as its bytes
        self.leds: dict[tuple[int, int], int] = {}  # what each LED was last sent, by status and number

    def hello(self) -> list[bytes]:
        """What to send the controller as twinky starts with it."""
        return []

    def receive(self, message: bytes):
        raise NotImplementedError

    def lights(self) -> dict[tuple[int, int], int]:
        """Every LED as the Blender stands: by its message's status and number, its value."""
        raise NotImplementedError

    def refresh(self):
        """Sends each LED that changed since it was last sent."""
        for (status, number), value in self.lights().items():
            if self.leds.get((status, number)) != value:
                self.send(bytes([status, number, value]))
                self.leds[(status, number)] = value

    def dark(self):
        """Every LED off, as twinky stops."""
        for status, number in self.leds:
            self.send(bytes([status, number, 0]))
        self.leds.clear()

class XTouchMini(Surface):
    """The feature its buttons picked and the page of its controls on the knobs."""
    name = NAME

    def __init__(self, animation, put, send):
        super().__init__(animation, put, send)
        self.feature = 0  # among the pattern's own features; Music is no pattern's
        self.page = 0
        self.pattern = animation.pattern
        self.clock = time.monotonic
        self.save_down: float | None = None  # when Save was pressed, while it's held
        # in Performance: the knob whose push is held, and whether it has turned since
        self.held: int | None = None
        self.held_turned = False

    def hello(self) -> list[bytes]:
        # MC mode, which the controller keeps through a power off; its global channel is unknown, so
        # the switch goes on all 16, where nothing else listens for CC 127
        return [bytes([CC | channel, 127, 1]) for channel in range(16)]

    def _follow(self):
        # a new pattern on show: its first feature, as the TUI starts on
        if self.animation.pattern is not self.pattern:
            self.pattern = self.animation.pattern
            self.feature = 0
            self.page = 0

    def _features(self):
        return self.animation.pattern.features

    def _controls(self):
        features = self._features()
        if self.feature >= len(features):
            return []
        return features[self.feature].visible_controls()

    def _pages(self) -> int:
        return max(1, math.ceil(len(self._controls()) / 8))

    def _knob(self, k: int):
        """The visible control on knob k, with its index, or None."""
        cidx = self.page * 8 + k
        controls = self._controls()
        return (cidx, controls[cidx]) if cidx < len(controls) else None

    def receive(self, message: bytes):
        if len(message) < 3:
            return
        status, number, value = message[0], message[1], message[2]
        self._follow()
        name = self.animation.pattern.name
        if status == FADER:
            seconds = fader_seconds(number | (value << 7))
            if seconds != self.animation.walk.seconds:
                self.put(walk_seconds(seconds))
        elif self.animation.dj and status == CC and number in KNOBS:
            k = number - KNOBS.start
            if value & 0x3F:
                # the X-Touch's relative knobs: 1-63 clicks clockwise, 64 plus the clicks anticlockwise
                clicks = value if value < 64 else -(value - 64)
                deck = self.animation.aim
                if self.held == k:
                    self.held_turned = True
                bank = self.animation.bank
                if bank in CORE_FROM:
                    self.put(hand_turn(deck, clicks) if k == HAND_KNOB
                             else drive_core(deck, CORE_FROM[bank] + k, clicks))
                elif k < len(Drive.names):
                    self.put(drive_turn(deck, Drive.names[k], clicks, self.held == k))
        elif self.animation.dj and status in (NOTE_ON, NOTE_OFF) and number in PUSHES:
            k = number - PUSHES.start
            if status == NOTE_ON and value > 0:
                self.held, self.held_turned = k, False
            elif self.held == k:
                deck = self.animation.aim
                if self.held_turned:
                    pass
                elif self.animation.bank in CORE_FROM and k != HAND_KNOB:
                    self.put(drive_core_reset(deck, CORE_FROM[self.animation.bank] + k))
                elif self.animation.bank == 1 and k < len(Drive.names):
                    self.put(drive_reset(deck, Drive.names[k]))
                self.held = None
        elif self.animation.dj and status == NOTE_ON and value > 0 and number in (PAGE_DOWN, PAGE_UP):
            self.put(aim(0 if number == PAGE_DOWN else 1))
        elif self.animation.dj and status in (NOTE_ON, NOTE_OFF) and number == SAVE:
            self.save_down = None  # no saving in Performance: what's on the decks is played, not kept
        elif self.animation.dj and status == NOTE_ON and value > 0 and number == CHANGE:
            self.put(deck_load(self.animation.aim))  # a new pattern onto the aimed deck
        elif self.animation.dj and status == NOTE_ON and value > 0 and number == SHUFFLE:
            self.put(drive_shuffle(self.animation.aim))
        elif self.animation.dj and status == NOTE_ON and value > 0 and number in TOP[:len(BANKS)]:
            self.put(drive_bank(TOP.index(number)))
        elif self.animation.dj and status == NOTE_ON and value > 0 and number in TOP:
            pass  # no bank there
        elif status == CC and number in KNOBS:
            knob = self._knob(number - KNOBS.start)
            if knob is not None and value & 0x3F:
                cidx, control = knob
                self.put(step_option(name, self.feature, cidx, control.name, 1 if value < 64 else -1))
        elif status == NOTE_ON and value > 0:
            self._press(number, name)
        elif status in (NOTE_ON, NOTE_OFF) and number == SAVE:
            self.save_down = None  # let go before the hold was up: no save

    def _press(self, number: int, name: str):
        if number in PUSHES:
            knob = self._knob(number - PUSHES.start)
            if knob is not None:
                cidx, control = knob
                self.put(next_option(name, self.feature, cidx, control.name))
        elif number in TOP:
            if TOP.index(number) < len(self._features()):
                self.feature = TOP.index(number)
                self.page = 0
        elif number == PAGE_DOWN:
            self.page = max(0, self.page - 1)
        elif number == PAGE_UP:
            self.page = min(self._pages() - 1, self.page + 1)
        elif number == WALK:
            self.put(pauseplay)
        elif number == STAY:
            self.put(toggle_stay)
        elif number == BACK:
            self.put(walk_back)
        elif number == NUDGE:
            self.put(nudge)
        elif number == PIN:
            self.put(toggle_pin(self.feature))
        elif number == SAVE:
            self.save_down = self.clock()
        elif number == CHANGE:
            self.put(random_pattern)
        elif number == SHUFFLE:
            self.put(randomize_feature(self.feature))
        else:
            log.info("X-Touch Mini: nothing on note %d", number)

    def lights(self) -> dict[tuple[int, int], int]:
        self._follow()
        a = self.animation
        if a.dj:
            return self._drive_lights()
        a.knob_focus = (self.feature, self.page)
        walk = a.walk
        features = self._features()
        self.page = min(self.page, self._pages() - 1)
        out = {}
        for k in range(8):
            knob = self._knob(k)
            out[(CC, RINGS + k)] = ring(knob[1]) if knob is not None else 0
        for i, note in enumerate(TOP):
            led = OFF
            if i < len(features):
                led = BLINK if i in walk.pins else ON if i == self.feature else OFF
            out[(NOTE_ON, note)] = led
        self._save_hold()
        out.update(self._walk_lights())
        out[(NOTE_ON, PIN)] = ON if self.feature in walk.pins else OFF
        out[(NOTE_ON, PAGE_DOWN)] = ON if self.page > 0 else OFF
        out[(NOTE_ON, PAGE_UP)] = ON if self.page < self._pages() - 1 else OFF
        return out


    def _save_hold(self):
        # Save held long enough: saved, once
        if self.save_down is not None and self.clock() - self.save_down >= SAVE_HOLD:
            self.save_down = None
            self.put(toggle_configured)

    def _walk_lights(self) -> dict[tuple[int, int], int]:
        """The bottom row: the walk's buttons, as in either mode."""
        a = self.animation
        walk = a.walk
        return {
            (NOTE_ON, WALK): OFF if a.pause_change else ON,
            (NOTE_ON, STAY): ON if walk.stay.value else OFF,
            (NOTE_ON, BACK): ON if walk.back_steps else OFF,
            (NOTE_ON, NUDGE): OFF,
            (NOTE_ON, PIN): OFF,
            (NOTE_ON, SAVE): BLINK if self.save_down is not None else ON if a.pattern.configured else OFF,
            (NOTE_ON, CHANGE): BLINK if a.change is not None else OFF,
            (NOTE_ON, SHUFFLE): OFF,
        }

    def _drive_lights(self) -> dict[tuple[int, int], int]:
        """Performance: the rings show the aimed deck's core values, or its layers as they move (the held
        knob's rest); dark where the pattern has nothing. The bank lit on the top row; Layer A or B lit,
        whichever deck is aimed."""
        a = self.animation
        a.knob_focus = None
        self._save_hold()
        drive = a.decks[a.aim].run.drive
        out = {}
        for k in range(8):
            out[(CC, RINGS + k)] = self._drive_ring(drive, k) if drive is not None else 0
        for i, note in enumerate(TOP):
            out[(NOTE_ON, note)] = ON if i == a.bank and drive is not None and i < len(drive.banks()) else OFF
        out.update(self._walk_lights())
        out[(NOTE_ON, SAVE)] = OFF
        out[(NOTE_ON, PAGE_DOWN)] = ON if a.aim == 0 else OFF
        out[(NOTE_ON, PAGE_UP)] = ON if a.aim == 1 else OFF
        return out

    def _drive_ring(self, drive, k: int) -> int:
        def lit(mode: int, share: float) -> int:
            return mode | (1 + round(min(max(share, 0.0), 1.0) * (POSITIONS - 1)))
        if self.animation.bank in CORE_FROM:
            if k == HAND_KNOB:
                spin = drive.lanes["spin"]
                return lit(RING_DOT, spin.angle % 1.0) if "spin" in drive.shown else 0
            knob = drive.core_knob(self.animation.bank, k)
            if knob is None:
                return 0
            if getattr(knob, "toggle", False):
                return RING_FILL | POSITIONS if knob.share else 0
            return lit(RING_FILL, knob.share)
        if k >= len(Drive.names) or Drive.names[k] not in drive.shown:
            return 0
        lane = drive.lanes[Drive.names[k]]
        share = lane.rest_share if self.held == k else lane.share
        return lit(RING_PAN if lane.kind == "spin" else RING_FILL, share)

# a deck control touched in autopilot lights Sync for ASK_LIT seconds; the log says so once in ASK_AGAIN
ASK_LIT = 3.0
ASK_AGAIN = 30.0

# The DJ2GO2: each deck on its own channel, 1 and 2, its pads on 5 and 6; the crossfader and the
# loads on 16. Its LEDs light at 127, off at 0, and blink only as they're sent.
DJ_NAME = "MixTrack Go"
DJ_MASTER = 15
JOG = 0x06  # CC: 1-63 clicks on, 65-127 back
PITCH, PITCH_FINE = 0x09, 0x29  # CC: 14 bits, the second the low 7
XFADER = 0x08  # CC on 16
PLAY, CUE, SYNC = 0x00, 0x01, 0x02  # notes, and their LEDs
TOUCH = 0x50  # note: the jog wheel's top touched
LOADS = [0x02, 0x03]  # notes on 16
PITCH_DEAD = 0.04  # the share either side of the middle that stays 1x
# the standard MIDI identity request, as DJ software sends to take a controller over from its demo
IDENTITY_REQUEST = bytes([0xF0, 0x7E, 0x7F, 0x06, 0x01, 0xF7])
PFL = 0x1B  # note, and its LED
PADS = range(0x14, 0x18)  # notes on 5 and 6, and their LEDs
# in Performance each pad hits its deck's layer: thrown to the top, to fall back
PAD_HITS = ["flash", "flicker", "sparkles", "hue"]
# in autopilot either deck's pads play the walk: a random pattern, a feature shuffled, the walk on or
# paused (lit while walking), a step now
AUTOPILOT_PADS = [random_pattern, shuffle_a_feature, pauseplay, nudge]
AUTOPILOT_PAD_NAMES = ["random pattern", "shuffle", "walk / pause", "nudge"]

def pitch_speed(value: int) -> float:
    """A deck's speed for its pitch fader's 14-bit value: 1x round the middle, out to FASTEST_DECK at
    the bottom (the top value) and SLOWEST_DECK at the top, logarithmic; to a hundredth."""
    share = min(max((value - 8192) / 8192, -1.0), 1.0)
    if abs(share) < PITCH_DEAD:
        return 1.0
    share = (abs(share) - PITCH_DEAD) / (1 - PITCH_DEAD) * (1 if share > 0 else -1)
    return round(FASTEST_DECK ** share, 2)

class DJ2Go(Surface):
    """The pitch faders' halves as they come. Its LEDs hold steady: lit or not. Left alone it plays a
    chase round its LEDs, a demo, until software takes it over, and again once it hears nothing for a
    while: so twinky asks who it is as it starts, sets every LED, and sends them all again each second."""
    name = DJ_NAME
    resend_every = 1.0

    def __init__(self, animation, put, send):
        super().__init__(animation, put, send)
        self.pitch = [[64, 0], [64, 0]]  # each deck's fader: its high 7 bits and its low
        self.crossfader = 0.0  # where the crossfader last said it was
        self.clock = time.monotonic
        self.asked = -math.inf  # when a deck control was last touched in autopilot

    def hello(self) -> list[bytes]:
        return [IDENTITY_REQUEST]

    def receive(self, message: bytes):
        if len(message) < 3:
            return
        status, number, value = message[0], message[1], message[2]
        kind, channel = status & 0xF0, status & 0x0F
        a = self.animation
        if not a.dj and self._plays_a_deck(kind, channel, number, value):
            # it does nothing in autopilot, but says so: Sync lit, the page asking for it, and the log
            if self.clock() - self.asked > ASK_AGAIN:
                log.info("DJ2GO2: in autopilot the decks wait for Sync")
            self.asked = self.clock()
            self.put(ask_for_sync)
        if kind == CC and channel == DJ_MASTER and number == XFADER:
            self.crossfader = value / 127
            if a.dj and self.crossfader != a.crossfader:
                self.put(crossfade(self.crossfader))
        elif kind == CC and channel in (0, 1) and number in (PITCH, PITCH_FINE):
            self.pitch[channel][0 if number == PITCH else 1] = value
            high, low = self.pitch[channel]
            value14 = (high << 7) | low
            speed = pitch_speed(value14)
            if a.dj and a.decks[channel].pitch != speed:
                self.put(deck_pitch(channel, speed))
            elif not a.dj:
                # in autopilot either pitch fader is the walk's pace: 1 s at the top, 10 at the bottom,
                # as the X-Touch's fader (the pitch fader's values run the other way)
                seconds = fader_seconds(16383 - value14)
                if seconds != a.walk.seconds:
                    self.put(walk_seconds(seconds))
        elif kind == CC and channel in (0, 1) and number == JOG and value & 0x7F:
            clicks = value if value < 64 else value - 128
            self.put(deck_jog(channel, clicks))
        elif kind in (NOTE_ON, 0x80) and channel in (0, 1) and number == TOUCH:
            self.put(deck_touch(channel, kind == NOTE_ON and value > 0))
        elif kind == NOTE_ON and value > 0:
            self._press(channel, number)

    @staticmethod
    def _plays_a_deck(kind: int, channel: int, number: int, value: int) -> bool:
        if kind == CC:
            return (channel == DJ_MASTER and number == XFADER) or (channel in (0, 1) and number == JOG)
        if kind == NOTE_ON and value > 0:
            return channel in (0, 1) and number in (PLAY, CUE, TOUCH)
        return False

    def _press(self, channel: int, number: int):
        if channel in (0, 1) and number == PLAY:
            self.put(deck_play(channel))
        elif channel in (0, 1) and number == CUE:
            self.put(deck_reverse(channel))
        elif channel in (0, 1) and number == SYNC:
            self.asked = -math.inf  # answered
            pitches = tuple(pitch_speed((high << 7) | low) for high, low in self.pitch)
            self.put(start_performance(self.crossfader, pitches))
        elif channel in (0, 1) and number == PFL:
            self.put(toggle_help)
        elif channel == DJ_MASTER and number in LOADS:
            self.put(deck_load(LOADS.index(number)) if self.animation.dj else random_pattern)
        elif channel in (4, 5) and number in PADS:
            pad = number - PADS.start
            if self.animation.dj:
                self.put(drive_hit(channel - 4, PAD_HITS[pad]))
            else:
                self.put(AUTOPILOT_PADS[pad])
        else:
            log.info("DJ2GO2: nothing on note %d, channel %d", number, channel + 1)

    def lights(self) -> dict[tuple[int, int], int]:
        decks = self.animation.decks
        out = {}
        for channel in (0, 1):
            deck = decks[channel] if decks is not None else None
            out[(NOTE_ON | channel, PLAY)] = ON if deck is not None and deck.playing else OFF
            out[(NOTE_ON | channel, CUE)] = ON if deck is not None and deck.reverse else OFF
            asking = self.clock() - self.asked < ASK_LIT
            out[(NOTE_ON | channel, SYNC)] = ON if decks is not None or asking else OFF
            # lit on the deck the X-Touch's knobs drive
            aimed = decks is not None and self.animation.aim == channel
            out[(NOTE_ON | channel, PFL)] = ON if aimed else OFF
            # a pad lit while its hit is still falling back
            drive = deck.run.drive if deck is not None else None
            for pad in PADS:
                name = PAD_HITS[pad - PADS.start]
                lane = drive.lanes[name] if drive is not None and name in drive.shown else None
                lively = lane is not None and _lively(lane)
                out[(NOTE_ON | (channel + 4), pad)] = ON if lively else OFF
            if decks is None:
                # autopilot: the walk's pad lit while it walks
                walking = not self.animation.pause_change
                out[(NOTE_ON | (channel + 4), PADS.start + 2)] = ON if walking else OFF
        return out

def _lively(lane) -> bool:
    """A layer still well up from rest: a hit's light stays on while it falls back."""
    if lane.kind == "pump":
        return lane.energy > 0.15 * lane.top
    return abs(lane.speed - getattr(lane, "rest", 0.0)) > 0.1

# The ports: winmm on Windows, else mido

class WinMidi:
    """A MIDI input and output by winmm, found by a part of their names."""

    def __init__(self, name: str, on_message):
        import ctypes
        from ctypes import wintypes

        winmm = ctypes.WinDLL("winmm")
        self.winmm = winmm

        class InCaps(ctypes.Structure):
            _fields_ = [("wMid", wintypes.WORD), ("wPid", wintypes.WORD), ("vDriverVersion", wintypes.UINT),
                        ("szPname", wintypes.WCHAR * 32), ("dwSupport", wintypes.DWORD)]

        class OutCaps(ctypes.Structure):
            _fields_ = [("wMid", wintypes.WORD), ("wPid", wintypes.WORD), ("vDriverVersion", wintypes.UINT),
                        ("szPname", wintypes.WCHAR * 32), ("wTechnology", wintypes.WORD),
                        ("wVoices", wintypes.WORD), ("wNotes", wintypes.WORD),
                        ("wChannelMask", wintypes.WORD), ("dwSupport", wintypes.DWORD)]

        winmm.midiInGetDevCapsW.argtypes = [ctypes.c_size_t, ctypes.c_void_p, wintypes.UINT]
        winmm.midiOutGetDevCapsW.argtypes = [ctypes.c_size_t, ctypes.c_void_p, wintypes.UINT]

        def find(count, get_caps, caps_type):
            names = []
            for i in range(count()):
                caps = caps_type()
                if get_caps(i, ctypes.byref(caps), ctypes.sizeof(caps)) == 0:
                    names.append(caps.szPname)
                    if name.lower() in caps.szPname.lower():
                        return i
            raise OSError(f"No MIDI port named {name!r} among {names}")

        in_id = find(winmm.midiInGetNumDevs, winmm.midiInGetDevCapsW, InCaps)
        out_id = find(winmm.midiOutGetNumDevs, winmm.midiOutGetDevCapsW, OutCaps)

        MIM_DATA = 0x3C3
        CALLBACK_FUNCTION = 0x30000
        proc = ctypes.WINFUNCTYPE(None, wintypes.HANDLE, wintypes.UINT, ctypes.c_size_t, ctypes.c_size_t,
                                  ctypes.c_size_t)

        def callback(handle, msg, instance, param1, param2):
            if msg == MIM_DATA:
                on_message(bytes([param1 & 0xFF, (param1 >> 8) & 0xFF, (param1 >> 16) & 0xFF]))

        self._callback = proc(callback)  # kept, or winmm calls freed memory
        winmm.midiInOpen.argtypes = [ctypes.POINTER(wintypes.HANDLE), wintypes.UINT, ctypes.c_void_p,
                                     ctypes.c_size_t, wintypes.DWORD]
        winmm.midiOutOpen.argtypes = [ctypes.POINTER(wintypes.HANDLE), wintypes.UINT, ctypes.c_size_t,
                                      ctypes.c_size_t, wintypes.DWORD]
        winmm.midiOutShortMsg.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        for f in ("midiInStart", "midiInStop", "midiInReset", "midiInClose", "midiOutReset", "midiOutClose"):
            getattr(winmm, f).argtypes = [wintypes.HANDLE]
        self.out = wintypes.HANDLE()
        if winmm.midiOutOpen(ctypes.byref(self.out), out_id, 0, 0, 0) != 0:
            raise OSError(f"Couldn't open the MIDI output {name!r}: is another program using it?")
        self.inp = wintypes.HANDLE()
        if winmm.midiInOpen(ctypes.byref(self.inp), in_id, ctypes.cast(self._callback, ctypes.c_void_p),
                            0, CALLBACK_FUNCTION) != 0:
            winmm.midiOutClose(self.out)
            raise OSError(f"Couldn't open the MIDI input {name!r}: is another program using it?")
        winmm.midiInStart(self.inp)

        class Header(ctypes.Structure):
            _fields_ = [("lpData", ctypes.c_void_p), ("dwBufferLength", wintypes.DWORD),
                        ("dwBytesRecorded", wintypes.DWORD), ("dwUser", ctypes.c_size_t),
                        ("dwFlags", wintypes.DWORD), ("lpNext", ctypes.c_void_p),
                        ("reserved", ctypes.c_size_t), ("dwOffset", wintypes.DWORD),
                        ("dwReserved", ctypes.c_size_t * 8)]

        self.ctypes = ctypes
        self.Header = Header
        for f in ("midiOutPrepareHeader", "midiOutLongMsg", "midiOutUnprepareHeader"):
            getattr(winmm, f).argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.UINT]

    def send(self, message: bytes):
        if message[0] == 0xF0:
            self._sysex(message)
            return
        status, data1, data2 = (list(message) + [0, 0])[:3]
        self.winmm.midiOutShortMsg(self.out, status | (data1 << 8) | (data2 << 16))

    def _sysex(self, message: bytes):
        """A SysEx message, which winmm takes as a buffer, done when its header says so."""
        ctypes = self.ctypes
        buffer = ctypes.create_string_buffer(bytes(message), len(message))
        header = self.Header()
        header.lpData = ctypes.cast(buffer, ctypes.c_void_p)
        header.dwBufferLength = header.dwBytesRecorded = len(message)
        size = ctypes.sizeof(header)
        if self.winmm.midiOutPrepareHeader(self.out, ctypes.byref(header), size) != 0:
            log.warning("Couldn't prepare a SysEx message")
            return
        try:
            if self.winmm.midiOutLongMsg(self.out, ctypes.byref(header), size) == 0:
                deadline = time.monotonic() + 1.0
                while not header.dwFlags & 1 and time.monotonic() < deadline:  # MHDR_DONE
                    time.sleep(0.001)
        finally:
            self.winmm.midiOutUnprepareHeader(self.out, ctypes.byref(header), size)

    def close(self):
        self.winmm.midiInStop(self.inp)
        self.winmm.midiInReset(self.inp)
        self.winmm.midiInClose(self.inp)
        self.winmm.midiOutReset(self.out)
        self.winmm.midiOutClose(self.out)

class MidoMidi:
    """A MIDI input and output by mido, found by a part of their names."""

    def __init__(self, name: str, on_message):
        import mido

        def find(names):
            for port in names:
                if name.lower() in port.lower():
                    return port
            raise OSError(f"No MIDI port named {name!r} among {names}")

        self.mido = mido
        self.out = mido.open_output(find(mido.get_output_names()))
        self.inp = mido.open_input(find(mido.get_input_names()), callback=lambda m: on_message(bytes(m.bytes())))

    def send(self, message: bytes):
        self.out.send(self.mido.Message.from_bytes(list(message)))

    def close(self):
        self.inp.close()
        self.out.close()

def open_ports(name: str, on_message):
    return WinMidi(name, on_message) if sys.platform == "win32" else MidoMidi(name, on_message)

class Controller:
    """A controller on its ports, on its own thread: the messages it sends handled, and its LEDs
    refreshed 20 times a second."""

    def __init__(self, animation, put, surface: type[Surface]=XTouchMini, name: str | None=None):
        self.name = name or surface.name
        self.messages: Queue[bytes] = Queue()
        self.ports = open_ports(self.name, self.messages.put)
        self.surface = surface(animation, put, self.ports.send)
        self.running = False
        self.thread = threading.Thread(target=self._run, name=f"midi {self.name}", daemon=True)

    def start(self):
        for message in self.surface.hello():
            self.ports.send(message)
        self.running = True
        self.thread.start()

    def _run(self):
        resent = time.monotonic()
        while self.running:
            every = self.surface.resend_every
            if every is not None and time.monotonic() >= resent + every:
                resent = time.monotonic()
                self.surface.leds.clear()  # so refresh sends them all
            try:
                message = self.messages.get(timeout=0.05)
                while True:
                    self.surface.receive(message)
                    message = self.messages.get_nowait()
            except Empty:
                pass
            except Exception:
                log.exception("%s message", self.name)
            try:
                self.surface.refresh()
            except Exception:
                # a pattern changing under the read: the next refresh catches up
                log.exception("%s refresh", self.name)

    def stop(self):
        self.running = False
        if self.thread.is_alive():
            self.thread.join()
        self.surface.dark()
        self.ports.close()
