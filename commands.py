"""What twinky does to its Blender: the rotation it starts with, each with its save, and the commands the
TUI and the remote queue. Apart from the device, the server and the TUI, so the DJ page's own
engine (browser.py) runs them too."""
import json
import logging
import os
import random

from control import WiredPattern
from layers import MusicFeature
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
from effects import EFFECTS, EffectPattern
from hints import HINTS
import look

log = logging.getLogger("twinky")

SAVES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "saves")

def switch_pattern(idx):
    def func(a):
        a.start_transition(idx)
    return func

# The menu lists the Music feature after the pattern's own, so a feature index past them is Music's

def change_option(fidx, cidx, step):
    def func(a):
        if fidx < len(a.pattern.features):
            a.pattern.change(fidx, cidx, step)
        else:
            a.music.change(cidx, step)
        a.glide()

    return func

def set_option(fidx, cidx, oidx):
    def func(a):
        if fidx < len(a.pattern.features):
            a.pattern.set(fidx, cidx, oidx)
        else:
            a.music.set(cidx, oidx)
        a.glide()

    return func

def random_pattern(a):
    a.next_pattern = a._pick_next()
    idx = a.patterns.index(a.next_pattern)
    a.start_transition(idx)

def randomize_pattern(a):
    a.pattern.randomize()
    a.glide()

def randomize_feature(fidx):
    def func(a):
        if fidx < len(a.pattern.features):
            a.pattern.features[fidx].randomize()
            a.pattern.update()
        else:
            a.music.randomize()
        a.glide()
    return func

def pauseplay(a):
    a.pause_change = not a.pause_change

# the walk's: Pace and Reach stepped, Stay and a feature's pin flipped, Back and Nudge

def walk_pace(step):
    def func(a):
        # from the option Pace shows, whatever seconds were set straight
        a.walk.seconds = None
        a.walk.pace.change(step)
    return func

def walk_seconds(seconds: float):
    """The walk's pace in seconds, as the MIDI fader sets it."""
    def func(a):
        a.walk.seconds = seconds
    return func

def walk_reach(step):
    def func(a):
        a.walk.reach.change(step)
    return func

def toggle_stay(a):
    a.walk.stay.change()

def toggle_pin(fidx):
    def func(a):
        # Music is no pattern's, so the walk never moves it
        if fidx < len(a.pattern.features):
            a.walk.pins ^= {fidx}
    return func

def walk_back(a):
    a.walk.back(a)

def shuffle_a_feature(a):
    """The feature on the X-Touch's knobs rolled afresh, or one of the pattern's at random."""
    features = a.pattern.features
    fidx = a.knob_focus[0] if a.knob_focus is not None else random.randrange(len(features))
    if fidx < len(features):
        randomize_feature(fidx)(a)

def nudge(a):
    # as the walk would: never while a change runs
    if not a.transitioning:
        a.walk.step(a)

# DJ mode (Performance): two decks and a crossfader. It starts and ends only on purpose (toggle_dj,
# start_performance); out of it the deck commands do nothing, so a bumped control can't take over the
# autopilot

def toggle_dj(a):
    if a.dj:
        a.stop_dj()
    else:
        if not a.dj:
            return

def drive_turn(deck: int, lane: str, clicks: int, rest: bool=False):
    """In Performance, a knob turned: the deck's layer thrown, or with its push held, its rest set."""
    def func(a):
        if a.dj and a.decks[deck].run.drive is not None:
            a.decks[deck].run.drive.turn(lane, clicks, rest)
    return func

def drive_hit(deck: int, lane: str):
    """A pad: the deck's layer thrown to its top, to fall back."""
    def func(a):
        if a.dj and a.decks[deck].run.drive is not None:
            a.decks[deck].run.drive.hit(lane)
    return func

def drive_core(deck: int, k: int, clicks: int):
    """In Performance, a core bank knob turned: the deck's own value stepped."""
    def func(a):
        drive = a.decks[deck].run.drive if a.dj else None
        if drive is not None:
            drive.turn_core(a.decks[deck].run.pattern, k, clicks)
    return func

def drive_core_reset(deck: int, k: int):
    def func(a):
        drive = a.decks[deck].run.drive if a.dj else None
        if drive is not None:
            drive.reset_core(a.decks[deck].run.pattern, k)
    return func

def drive_shuffle(deck: int):
    """In Performance, Shuffle: the deck's core values rolled afresh."""
    def func(a):
        drive = a.decks[deck].run.drive if a.dj else None
        if drive is not None:
            drive.shuffle_core(a.decks[deck].run.pattern)
    return func

def hand_turn(deck: int, clicks: int):
    """The core bank's knob 8: the deck's tree turned with the knob."""
    def func(a):
        drive = a.decks[deck].run.drive if a.dj else None
        if drive is not None:
            drive.hand_turn(clicks)
    return func

def drive_bank(bank: int):
    """The knobs on the pattern's core (0) or the layers (1)."""
    def func(a):
        drive = a.decks[a.aim].run.drive if a.dj else None
        if drive is not None and bank < len(drive.banks()):
            a.bank = bank
    return func

def drive_reset(deck: int, lane: str):
    """A knob's push tapped: its level and speed as the deck came in with them."""
    def func(a):
        if a.dj and a.decks[deck].run.drive is not None:
            a.decks[deck].run.drive.reset(lane)
    return func

def aim(deck: int):
    """The X-Touch's knobs on that deck, whatever the crossfader shows."""
    def func(a):
        if a.dj:
            a.aim = deck
            a.fit_bank()
    return func

def ask_for_sync(a):
    """A DJ2GO2 deck control touched in autopilot: the DJ page says to press Sync."""
    a.sync_asked = a._t

def start_performance(crossfader: float, pitches: tuple[float, float]):
    """Performance mode, or back to the autopilot, with the controller's faders as they stand."""
    def func(a):
        a.sync_asked = float("-inf")  # answered
        if a.dj:
            a.stop_dj()
        else:
            a.start_dj(crossfader, pitches)
    return func

def crossfade(share: float):
    """The crossfader, from the first deck (0) to the second (1)."""
    def func(a):
        if not a.dj:
            return
        a.crossfader = share
    return func

def deck_pitch(deck: int, pitch: float):
    def func(a):
        if not a.dj:
            return
        a.decks[deck].pitch = pitch
    return func

def deck_play(deck: int):
    def func(a):
        if not a.dj:
            return
        a.decks[deck].playing = not a.decks[deck].playing
    return func

def deck_reverse(deck: int):
    def func(a):
        if not a.dj:
            return
        a.decks[deck].reverse = not a.decks[deck].reverse
    return func

def deck_jog(deck: int, clicks: int):
    """The deck's jog wheel turned clicks, on (above 0) or back, spinning speed into it."""
    def func(a):
        if not a.dj:
            return
        a.decks[deck].jog(clicks)
    return func

def deck_touch(deck: int, touched: bool):
    """A hand on the deck's jog wheel, holding it, or off it."""
    def func(a):
        if not a.dj:
            return
        a.decks[deck].touched = touched
    return func

def deck_load(deck: int):
    """A random pattern, on neither deck, onto the deck."""
    def func(a):
        if not a.dj:
            return
        playing = {d.run.pattern.name for d in a.decks}
        pattern = random.choice([p for p in a.patterns if p.name not in playing])
        a.load(deck, pattern)
    return func

def toggle_help(a):
    """The DJ page's help screen, on or off."""
    a.help = not a.help

def spin_ring(angle):
    def func(a):
        a.ring_angle = angle
    return func

def save_path(pattern: WiredPattern) -> str:
    return os.path.join(SAVES, f"{pattern.name.replace(' ', '_').lower()}.json")

def toggle_configured(a):
    a.pattern.configured = not a.pattern.configured
    os.makedirs(SAVES, exist_ok=True)
    with open(save_path(a.pattern), 'w', encoding='utf-8') as file:
        json.dump(a.pattern._to_dict(), file, indent=2, ensure_ascii=False)
        file.write("\n")
    log.info("Saved %s", a.pattern.name)

def music_path() -> str:
    return os.path.join(SAVES, "music.json")

def save_music(a):
    # the same shape as a pattern's save, its one feature by name
    os.makedirs(SAVES, exist_ok=True)
    with open(music_path(), 'w', encoding='utf-8') as file:
        json.dump({a.music.name: a.music._to_dict()}, file, indent=2, ensure_ascii=False)
        file.write("\n")
    log.info("Saved Music")

def load_music(music: MusicFeature):
    if not os.path.exists(music_path()):
        log.info("No configuration found for Music")
    else:
        with open(music_path(), encoding='utf-8') as file:
            music._from_dict(json.load(file).get(music.name, {}), music.name)
            log.info("Loaded saved config for Music")

def load_pattern(pattern: WiredPattern):
    fname = save_path(pattern)
    if not os.path.exists(fname):
        log.info("No configuration found for %s", pattern.name)
        # its controls' settings take effect: until then its base colour is off, the tree black
        pattern.update(set_dirty=False)
    else:
        with open(fname, encoding='utf-8') as file:
            pattern._from_dict(json.load(file))
            pattern.configured = True
            log.info("Loaded saved config for %s", pattern.name)
    return pattern

def start_patterns() -> list[WiredPattern]:
    """The rotation: the ten patterns, the two hints, the effect and a pattern for each look in
    looks/, each with its save."""
    return [load_pattern(pattern) for pattern in [
        BasicBitch(),
        CircusTent(),
        CoiledSpring(),
        Confetti(),
        FallingSnow(),
        Galaxus(),
        Groovy(),
        RainbowStorm(),
        SlidingDoor(),
        SpiralTop(),
        *(cls() for cls in HINTS),
        *(EffectPattern(cls()) for cls in EFFECTS),
        *look.load_looks(),
    ]]

def remote_command(message: dict):
    """The TUI's own command for a message from the remote page. The page's view may be a moment
    behind, so a command for a feature runs only while the page's pattern is on show and the control
    is still there."""
    command = message["command"]
    if command == "switch":
        return switch_pattern(message["to"])
    if command == "random":
        return random_pattern
    if command == "pause":
        return pauseplay
    if command == "save":
        return toggle_configured
    if command == "save music":
        return save_music
    if command == "spin":
        return spin_ring(message["angle"])
    if command == "pace":
        return walk_pace(message["step"])
    if command == "reach":
        return walk_reach(message["step"])
    if command == "stay":
        return toggle_stay
    if command == "back":
        return walk_back
    if command == "nudge":
        return nudge
    if command == "randomize" and "feature" not in message:
        return randomize_pattern
    pattern = message["pattern"]
    fidx = message["feature"]
    control = None  # change's and set's: the control's place and name
    if command == "randomize":
        func = randomize_feature(fidx)
    elif command == "pin":
        func = toggle_pin(fidx)
    elif command == "change":
        control = (message["control"], message["name"])
        func = change_option(fidx, message["control"], message["step"])
    elif command == "set":
        control = (message["control"], message["name"])
        func = set_option(fidx, message["control"], message["option"])
    else:
        raise ValueError(f"No command {command!r}")

    def shown(a):
        # the control by name too, as a switch flipped on or off moves the ones after it
        features = a.pattern.features + [a.music]
        on_show = a.pattern.name == pattern and fidx < len(features)
        if on_show and control is not None:
            cidx, name = control
            controls = [c.name for c in features[fidx].visible_controls()]
            on_show = cidx < len(controls) and controls[cidx] == name
        if on_show:
            func(a)
        else:
            log.info("Dropped the remote's %s, for %s as it was", command, pattern)
    return shown

def start(lights) -> Blender:
    """twinky's Blender as it starts on the lights: the rotation from its first pattern with the
    changes paused, that pattern shuffled, and Music's save."""
    animation = Blender(start_patterns(), lights, 0, True)
    animation.pattern.randomize()
    load_music(animation.music)
    return animation
