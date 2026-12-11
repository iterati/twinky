"""DJ mode: two decks, each a run on its own clock, crossfaded; and the DJ2GO2 that plays it."""
import random

import pytest

import commands
import midi
from control import BasicBitch, CircusTent, Confetti, SlidingDoor
from core import FASTEST_DECK, pack, JOG_FADE, JOG_KICK, SLOWEST_DECK, SPIN_MOST
from support import FRAME, blender

def fewer(b, every: int):
    """Every so many lights, numbered afresh, for a quicker render the effects can index."""
    b.pixels = b.pixels[::every]
    for idx, pixel in enumerate(b.pixels):
        pixel.idx = idx

def dj(patterns=None):
    b = blender(patterns or [BasicBitch(), CircusTent(), Confetti()])
    fewer(b, 20)
    b.render(FRAME)
    b.start_dj()
    return b

def clock(b, deck: int) -> float:
    return b._t - b.decks[deck].run.start

def play(b, seconds: float):
    for _ in range(round(seconds / FRAME)):
        b.render(b._t + FRAME)

def test_dj_mode_keeps_the_run_on_show_on_the_first_deck():
    b = blender([BasicBitch(), CircusTent(), Confetti()])
    b.render(FRAME)
    run = b.run
    b.start_dj()
    assert b.dj and b.decks[0].run is run and b.crossfader == 0.0
    assert b.decks[1].run.pattern is not run.pattern
    assert b.pattern is run.pattern

@pytest.mark.parametrize("speed", [1.0, 2.0, 0.5])
def test_a_deck_plays_at_its_speed(speed):
    b = dj()
    b.decks[1].pitch = speed
    a0, b0 = clock(b, 0), clock(b, 1)
    play(b, 2.0)
    assert clock(b, 0) - a0 == pytest.approx(2.0)
    assert clock(b, 1) - b0 == pytest.approx(2.0 * speed)

def test_a_deck_held_stops_and_reversed_runs_back():
    b = dj()
    commands.deck_play(0)(b)
    commands.deck_reverse(1)(b)
    a0, b0 = clock(b, 0), clock(b, 1)
    play(b, 1.0)
    assert clock(b, 0) == pytest.approx(a0)
    assert clock(b, 1) == pytest.approx(b0 - 1.0)

def test_the_jog_spins_speed_in_that_fades_back_to_the_decks_own():
    b = dj()
    commands.deck_jog(0, 10)(b)
    assert b.decks[0].speed == pytest.approx(1 + 10 * JOG_KICK)
    a0 = clock(b, 0)
    play(b, 0.25)
    assert clock(b, 0) - a0 > 0.25  # faster than its own 1x
    play(b, 3.0)
    assert b.decks[0].spin == 0.0 and b.decks[0].speed == 1.0

def test_spun_back_hard_the_deck_runs_backwards_then_forwards_again():
    b = dj()
    commands.deck_jog(0, -40)(b)  # -3.2x of spin against its 1x
    assert b.decks[0].speed < 0
    a0 = clock(b, 0)
    play(b, 0.25)
    assert clock(b, 0) < a0
    play(b, 3.0)
    assert b.decks[0].speed == 1.0

def test_a_steady_spin_holds_a_steady_extra_speed_and_never_past_the_most():
    b = dj()
    for _ in range(round(2.0 / FRAME)):
        commands.deck_jog(0, 4)(b)  # 64 clicks a second
        play(b, FRAME)
    assert b.decks[0].spin == pytest.approx(64 * JOG_KICK * JOG_FADE, rel=0.15)
    commands.deck_jog(0, 10_000)(b)
    assert b.decks[0].spin == SPIN_MOST

def test_a_touched_jog_holds_the_deck_and_scratches_it_by_hand():
    b = dj()
    commands.deck_touch(0, True)(b)
    a0 = clock(b, 0)
    play(b, 1.0)
    assert clock(b, 0) == pytest.approx(a0)
    commands.deck_jog(0, -8)(b)
    play(b, 0.5)
    back = clock(b, 0)
    assert back < a0
    play(b, 0.5)
    assert clock(b, 0) == pytest.approx(back, abs=0.01)  # stopped once the hand did
    commands.deck_touch(0, False)(b)
    play(b, 1.0)
    assert clock(b, 0) == pytest.approx(back + 1.0, abs=0.01)

def test_the_crossfader_shows_one_deck_at_either_end_and_mixes_between():
    b = dj()
    a = b._render(b.decks[0].run, b._t + FRAME)
    commands.crossfade(0.0)(b)
    play(b, FRAME)
    only_a = b.frame
    commands.crossfade(1.0)(b)
    play(b, FRAME)
    assert b.pattern is b.decks[1].run.pattern
    commands.crossfade(0.5)(b)
    play(b, FRAME)
    assert b.pattern is b.decks[0].run.pattern
    assert len(only_a) == len(a) == len(b.frame)

def test_a_change_in_dj_mode_loads_the_deck_the_crossfader_leaves_out():
    random.seed(2)
    b = dj([BasicBitch(), CircusTent(), Confetti(), SlidingDoor()])
    on_show = b.decks[0].run
    commands.random_pattern(b)
    assert b.change is None and b.decks[0].run is on_show
    assert b.decks[1].run.pattern is not on_show.pattern
    commands.crossfade(1.0)(b)
    play(b, FRAME)
    on_show = b.decks[1].run
    commands.switch_pattern(b.patterns.index(on_show.pattern))(b)  # the deck on show's: no change
    assert b.decks[1].run is on_show

def test_a_deck_never_loads_the_other_decks_pattern():
    b = dj()
    other = b.decks[1].run
    b.load(0, other.pattern)
    assert b.decks[0].run.pattern is not other.pattern
    for _ in range(10):
        commands.deck_load(0)(b)
        assert b.decks[0].run.pattern is not b.decks[1].run.pattern

def test_leaving_dj_mode_keeps_the_favoured_deck():
    b = dj()
    commands.crossfade(0.8)(b)
    play(b, FRAME)
    run = b.decks[1].run
    commands.toggle_dj(b)
    assert not b.dj and b.run is run
    play(b, 1.0)

def test_every_pattern_plays_backwards_and_fast_in_range():
    random.seed(3)
    patterns = commands.start_patterns()
    b = blender(patterns)
    fewer(b, 40)
    b.render(FRAME)
    b.start_dj()
    b.crossfader = 0.5
    for pattern in patterns:
        for deck in (0, 1):
            other = b.decks[1 - deck].run.pattern
            if pattern is other:
                continue
            b.load(deck, pattern)
            b.decks[deck].reverse = True
            b.decks[deck].pitch = FASTEST_DECK
            play(b, 2.0)
            b.decks[deck].pitch = SLOWEST_DECK
            b.decks[deck].reverse = False
            play(b, 0.5)
            for light in b.frame:
                assert all(0 <= c <= 255.5 for c in light), (pattern.name, light)

@pytest.mark.parametrize("name", ["Ripples", "Fireworks", "Circus Tent"])
def test_played_backwards_a_deck_shows_what_it_played_effects_and_all(name):
    random.seed(5)
    patterns = commands.start_patterns()
    b = blender(patterns)
    fewer(b, 20)
    b.render(FRAME)
    b.start_dj()
    b.load(0, next(p for p in patterns if p.name == name))
    played = {}
    for _ in range(90):
        b.render(b._t + FRAME)
        played[round(clock(b, 0), 6)] = pack(b.frame)
    commands.deck_reverse(0)(b)
    for _ in range(60):
        b.render(b._t + FRAME)
        assert pack(b.frame) == played[round(clock(b, 0), 6)]
    commands.deck_reverse(0)(b)  # forwards: the tape again, then live past where it got
    play(b, 5.0)
    assert clock(b, 0) > max(played)

def test_a_change_to_the_pattern_starts_the_tape_afresh():
    b = dj()
    play(b, 1.0)
    tape = b.decks[0].tape
    assert tape.times[0] < 0.5
    changed_at = clock(b, 0)
    b.decks[0].run.pattern.change(0, 0)
    commands.deck_reverse(0)(b)
    play(b, 0.5)
    # behind the change there is nothing to play back: only the first frame after it, rendered live
    assert len(tape.times) == 1 and tape.times[0] < changed_at

# The DJ2GO2

def surface(b):
    queued, sent = [], []
    return midi.DJ2Go(b, queued.append, sent.append), queued, sent

def run(b, queued):
    for command in queued:
        command(b)
    queued.clear()

def sync(s, b, queued, deck: int=0):
    s.receive(bytes([midi.NOTE_ON | deck, midi.SYNC, 127]))
    run(b, queued)

@pytest.mark.parametrize("value, speed", [(8192, 1.0), (8192 + 200, 1.0), (16383, FASTEST_DECK), (0, SLOWEST_DECK)])
def test_the_pitch_fader_sets_the_decks_speed(value, speed):
    b = blender([BasicBitch(), CircusTent()])
    s, queued, _ = surface(b)
    sync(s, b, queued)
    s.receive(bytes([midi.CC | 1, midi.PITCH, value >> 7]))
    s.receive(bytes([midi.CC | 1, midi.PITCH_FINE, value & 0x7F]))
    run(b, queued)
    assert b.dj and b.decks[1].pitch == pytest.approx(speed, abs=0.01)

def test_in_autopilot_the_dj2go2s_decks_wait_for_sync():
    b = blender([BasicBitch(), CircusTent(), Confetti()])
    s, queued, _ = surface(b)
    run_before = b.run
    for message in [
        bytes([midi.CC | midi.DJ_MASTER, midi.XFADER, 127]),
        bytes([midi.CC, midi.JOG, 1]),
        bytes([midi.NOTE_ON, midi.TOUCH, 127]),
        bytes([midi.NOTE_ON, midi.PLAY, 127]),
        bytes([midi.NOTE_ON, midi.CUE, 127]),
    ]:
        s.receive(message)
    run(b, queued)
    assert not b.dj and b.run is run_before and b.crossfader == 0.0
    s.receive(bytes([midi.NOTE_ON, midi.PFL, 127]))
    run(b, queued)
    assert b.help

def test_in_autopilot_the_pads_pitch_and_loads_play_the_walk():
    b = blender([BasicBitch(), CircusTent(), Confetti()])
    b.render(FRAME)
    b.pause_change = True
    s, queued, _ = surface(b)
    # pad 3, either deck's: the walk on, its pad lit
    s.receive(bytes([midi.NOTE_ON | 5, midi.PADS.start + 2, 127]))
    run(b, queued)
    assert not b.pause_change and s.lights()[(midi.NOTE_ON | 4, midi.PADS.start + 2)] == midi.ON
    # a pitch fader at its top: a step a second; at its bottom: every ten
    s.receive(bytes([midi.CC, midi.PITCH, 0]))
    s.receive(bytes([midi.CC, midi.PITCH_FINE, 0]))
    run(b, queued)
    assert b.walk.seconds == 1.0
    s.receive(bytes([midi.CC | 1, midi.PITCH, 127]))
    s.receive(bytes([midi.CC | 1, midi.PITCH_FINE, 127]))
    run(b, queued)
    assert b.walk.seconds == 10.0
    # pad 1 and Load: a change to a random pattern
    s.receive(bytes([midi.NOTE_ON | 4, midi.PADS.start, 127]))
    run(b, queued)
    assert b.change is not None and not b.dj
    # pad 2: a feature shuffled; pad 4: a step now
    before = b.pattern._to_dict()
    random.seed(2)
    for _ in range(5):
        s.receive(bytes([midi.NOTE_ON | 4, midi.PADS.start + 1, 127]))
        run(b, queued)
    assert b.pattern._to_dict() != before
    s.receive(bytes([midi.NOTE_ON | 4, midi.PADS.start + 3, 127]))
    run(b, queued)
    assert not b.dj

def test_sync_starts_performance_where_the_faders_are_and_ends_it():
    b = blender([BasicBitch(), CircusTent(), Confetti()])
    b.pause_change = False  # the walk on in autopilot
    s, queued, _ = surface(b)
    s.receive(bytes([midi.CC | midi.DJ_MASTER, midi.XFADER, 127]))
    s.receive(bytes([midi.CC | 1, midi.PITCH, 127]))
    s.receive(bytes([midi.CC | 1, midi.PITCH_FINE, 127]))
    run(b, queued)
    assert not b.dj
    sync(s, b, queued, 1)
    assert b.dj and b.crossfader == 1.0 and b.decks[1].pitch == FASTEST_DECK
    assert b.pattern is b.decks[1].run.pattern
    assert b.pause_change  # the walk paused for the performance
    assert s.lights()[(midi.NOTE_ON, midi.SYNC)] == midi.ON
    sync(s, b, queued)
    assert not b.dj and not b.pause_change  # the autopilot's walk as it was
    assert s.lights()[(midi.NOTE_ON, midi.SYNC)] == midi.OFF

def test_the_crossfader_jog_and_buttons():
    b = blender([BasicBitch(), CircusTent(), Confetti()])
    s, queued, _ = surface(b)
    sync(s, b, queued)
    s.receive(bytes([midi.CC | midi.DJ_MASTER, midi.XFADER, 127]))
    run(b, queued)
    assert b.dj and b.crossfader == 1.0
    s.receive(bytes([midi.CC, midi.JOG, 127]))
    s.receive(bytes([midi.CC, midi.JOG, 127]))
    run(b, queued)
    assert b.decks[0].spin == pytest.approx(-2 * JOG_KICK)
    s.receive(bytes([midi.NOTE_ON | 1, midi.TOUCH, 127]))
    run(b, queued)
    assert b.decks[1].touched
    s.receive(bytes([0x80 | 1, midi.TOUCH, 0]))
    run(b, queued)
    assert not b.decks[1].touched
    s.receive(bytes([midi.NOTE_ON, midi.PLAY, 127]))
    s.receive(bytes([0x80, midi.PLAY, 0]))
    s.receive(bytes([midi.NOTE_ON | 1, midi.CUE, 127]))
    run(b, queued)
    assert not b.decks[0].playing and b.decks[1].reverse
    loaded = b.decks[1].run
    s.receive(bytes([midi.NOTE_ON | midi.DJ_MASTER, midi.LOADS[1], 127]))
    run(b, queued)
    assert b.decks[1].run is not loaded

def test_the_dj2go2s_leds():
    b = blender([BasicBitch(), CircusTent(), Confetti()])
    s, _, sent = surface(b)
    b.pause_change = True
    lights = s.lights()
    assert set(lights.values()) == {midi.OFF}  # no decks yet, and the walk paused
    b.start_dj()
    b.decks[0].playing = False
    b.decks[1].reverse = True
    lights = s.lights()
    assert lights[(midi.NOTE_ON, midi.PLAY)] == midi.OFF  # held: off, never blinking
    assert lights[(midi.NOTE_ON | 1, midi.PLAY)] == midi.ON
    assert lights[(midi.NOTE_ON | 1, midi.CUE)] == midi.ON
    assert lights[(midi.NOTE_ON, midi.CUE)] == midi.OFF

def test_a_deck_control_in_autopilot_asks_for_sync():
    from wire import remote_state
    b = blender([BasicBitch(), CircusTent(), Confetti()])
    b.render(FRAME)
    s, queued, _ = surface(b)
    now = [10.0]
    s.clock = lambda: now[0]
    assert not remote_state(b)["ask_sync"]
    s.receive(bytes([midi.CC, midi.JOG, 1]))
    run(b, queued)
    assert remote_state(b)["ask_sync"] and not b.dj
    assert s.lights()[(midi.NOTE_ON, midi.SYNC)] == midi.ON  # lit, to say where to press
    now[0] += 5
    play(b, 4.0)
    assert not remote_state(b)["ask_sync"]
    assert s.lights()[(midi.NOTE_ON, midi.SYNC)] == midi.OFF
    s.receive(bytes([midi.NOTE_ON, midi.PFL, 127]))  # the help isn't a deck control
    run(b, queued)
    assert not remote_state(b)["ask_sync"]
