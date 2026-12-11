"""Drive: a deck's shared layers played by hand in Performance, as jog wheels: the X-Touch's knobs throw
them and they fall back; the DJ2GO2's pads hit them."""
import math
import random

import pytest

import commands
import midi
from control import BasicBitch, CircusTent, Confetti, Galaxus
from drive import PUMP_KICK, RELEASE, SPIN_KICK, Drive
from support import FRAME, blender

def performing(patterns=None, bank: int=1):
    b = blender(patterns or [CircusTent(), BasicBitch(), Confetti()])
    b.pixels = b.pixels[::20]
    for idx, pixel in enumerate(b.pixels):
        pixel.idx = idx
    b.render(FRAME)
    b.start_dj()
    b.bank = bank
    return b

def play(b, seconds: float):
    for _ in range(round(seconds / FRAME)):
        b.render(b._t + FRAME)

def still(drive: Drive) -> Drive:
    """Every layer at rest at nothing, spin still, so a test sees only what it moves."""
    for name in ("flux", "flicker", "flash", "sparkles"):
        drive.lanes[name].rest = drive.lanes[name].came_in = drive.lanes[name].energy = 0.0
    spin = drive.lanes["spin"]
    spin.rest = spin.came_in = spin.speed = 0.0
    drive.lanes["hue"].speed = 0.0
    return drive

def fresh() -> Drive:
    drive = still(Drive(CircusTent(), 0.0, 0.3))
    drive.step(0.0)
    return drive

def run_for(drive: Drive, start: float, seconds: float, every: float=FRAME) -> list[dict]:
    return [drive.step(start + i * every) for i in range(1, round(seconds / every) + 1)]

def test_performance_drives_both_decks_and_autopilot_none():
    b = blender([BasicBitch(), CircusTent(), Confetti()])
    b.render(FRAME)
    assert b.run.drive is None
    hue = b._blend_func(b._t - b._init_t) + b.hue_shift
    b.start_dj()
    assert all(deck.run.drive is not None for deck in b.decks)
    assert b.decks[0].run.drive.lanes["hue"].hue == pytest.approx(hue % 1.0)  # no jump in hue
    commands.toggle_dj(b)
    assert b.run.drive is None  # its own controls again

def test_a_turn_pumps_a_layer_up_and_it_falls_back_to_rest():
    d = fresh()
    d.lanes["flicker"].rest = 0.2
    d.turn("flicker", 6)
    up = d.step(FRAME)["flicker"]
    assert up == pytest.approx(0.2 + 6 * PUMP_KICK, rel=0.1)
    later = run_for(d, FRAME, 3.0)[-1]["flicker"]
    assert later == pytest.approx(0.2, abs=1e-3)

def test_turned_back_a_layer_goes_under_its_rest_and_floats_back_up():
    d = fresh()
    d.lanes["flash"].rest = 0.6
    d.turn("flash", -4)
    under = d.step(FRAME)["flash"]
    assert under == pytest.approx(0.6 - 4 * PUMP_KICK, rel=0.1)
    assert run_for(d, FRAME, 3.0)[-1]["flash"] == pytest.approx(0.6, abs=1e-3)
    d.turn("flash", -60)
    assert d.step(3.0 + 2 * FRAME)["flash"] >= 0.0  # never under nothing

def test_turning_faster_pumps_a_layer_higher():
    def peak(clicks_a_frame: int) -> float:
        d = fresh()
        top = 0.0
        for i in range(1, 16):
            d.turn("flux", clicks_a_frame)
            top = max(top, d.step(i * FRAME)["flux"])
        return top
    assert peak(1) < peak(3) <= 1.0

def test_a_held_push_sets_where_a_layer_rests_and_a_tap_puts_it_back():
    b = performing()
    still(b.decks[0].run.drive)
    s, queued = xtouch(b)
    k = Drive.names.index("sparkles")
    lane = b.decks[0].run.drive.lanes["sparkles"]
    push(s, k, True)
    knob(s, k, 8)
    push(s, k, False)
    run(b, queued)
    assert lane.rest == pytest.approx(8 * lane.top / 32) and lane.energy == 0.0
    push(s, k, True)
    push(s, k, False)  # a tap
    run(b, queued)
    assert lane.rest == 0.0

def test_spin_is_thrown_by_a_flick_and_slows_back_like_a_record():
    d = fresh()
    d.turn("spin", 20)
    assert d.lanes["spin"].speed == pytest.approx(20 * SPIN_KICK)
    first = d.lanes["spin"].angle
    frames = run_for(d, 0.0, 3.0)
    assert d.lanes["spin"].angle > first + 0.2  # it went round
    assert abs(d.lanes["spin"].speed) < 0.05  # and slowed back to rest
    assert frames[-1]["spin"] == pytest.approx(d.lanes["spin"].angle % 1.0)

def test_turned_back_spin_brakes_and_reverses():
    d = fresh()
    d.turn("spin", 10)
    d.turn("spin", -25)
    assert d.lanes["spin"].speed < 0

def test_spin_settles_to_its_resting_speed():
    d = fresh()
    d.turn("spin", 16, rest=True)
    d.turn("spin", 30)
    run_for(d, 0.0, 5.0)
    assert d.lanes["spin"].speed == pytest.approx(16 / 64, abs=0.01)

def test_the_hue_swings_with_momentum_and_glides_to_a_stop():
    d = fresh()
    d.turn("hue", 10)
    run_for(d, 0.0, 4.0)
    moved = d.lanes["hue"].hue
    assert moved != pytest.approx(0.3, abs=0.01)
    run_for(d, 4.0, 1.0)
    assert d.lanes["hue"].hue == pytest.approx(moved, abs=1e-3)  # stopped where it glided to

def test_release_sets_how_long_the_fall_takes():
    def left(release_clicks: int) -> float:
        d = fresh()
        d.turn("release", release_clicks)
        d.lanes["flicker"].hit()
        return run_for(d, 0.0, 0.5)[-1]["flicker"]
    assert left(-10) < left(0) < left(10)
    assert Drive(CircusTent(), 0.0, 0.3).lanes["release"].seconds == RELEASE

def test_the_hands_are_live_whatever_the_deck_does():
    b = performing()
    commands.deck_play(0)(b)  # deck A paused
    d = still(b.decks[0].run.drive)
    play(b, FRAME)
    d.turn("spin", 20)
    before = d.lanes["spin"].angle
    play(b, 0.5)
    assert d.lanes["spin"].angle > before

# the X-Touch and the DJ2GO2, in Performance

def xtouch(b):
    queued = []
    return midi.XTouchMini(b, queued.append, lambda m: None), queued

def run(b, queued):
    for command in queued:
        command(b)
    queued.clear()

def knob(s, k: int, clicks: int):
    # as the X-Touch sends them: 1-63 clockwise, 64 plus the clicks anticlockwise
    s.receive(bytes([midi.CC, midi.KNOBS.start + k, clicks if clicks > 0 else 64 - clicks]))

def push(s, k: int, down: bool):
    s.receive(bytes([midi.NOTE_ON, midi.PUSHES.start + k, 127 if down else 0]))

def test_the_knobs_drive_the_aimed_deck_and_layer_b_aims_the_other():
    b = performing()
    still(b.decks[0].run.drive)
    still(b.decks[1].run.drive)
    s, queued = xtouch(b)
    flicker = Drive.names.index("flicker")
    knob(s, flicker, 3)
    run(b, queued)
    assert b.decks[0].run.drive.lanes["flicker"].energy == pytest.approx(3 * PUMP_KICK)
    s.receive(bytes([midi.NOTE_ON, midi.PAGE_UP, 127]))
    run(b, queued)
    assert b.aim == 1
    b.decks[1].run.drive.lanes["flicker"].rest = 0.5
    knob(s, flicker, -2)
    run(b, queued)
    assert b.decks[1].run.drive.lanes["flicker"].energy == pytest.approx(-2 * PUMP_KICK)  # under its rest
    lights = s.lights()
    assert lights[(midi.NOTE_ON, midi.PAGE_UP)] == midi.ON and lights[(midi.NOTE_ON, midi.PAGE_DOWN)] == midi.OFF

def test_a_click_down_turns_spin_back_one_click():
    b = performing()
    still(b.decks[0].run.drive)
    s, queued = xtouch(b)
    knob(s, Drive.names.index("spin"), -1)
    run(b, queued)
    assert b.decks[0].run.drive.lanes["spin"].speed == pytest.approx(-SPIN_KICK)

def test_the_rings_follow_a_layer_as_it_falls():
    b = performing()
    still(b.decks[0].run.drive)
    s, queued = xtouch(b)
    k = Drive.names.index("flash")
    knob(s, k, 20)
    run(b, queued)
    play(b, FRAME)
    up = s.lights()[(midi.CC, midi.RINGS + k)] & 0x0F
    play(b, 3.0)
    down = s.lights()[(midi.CC, midi.RINGS + k)] & 0x0F
    assert up > down

def test_the_pads_hit_their_decks_layers_and_light_as_they_fall():
    b = performing()
    b.load(1, b.patterns[1])  # Basic Bitch, which shows flash
    still(b.decks[0].run.drive)
    still(b.decks[1].run.drive)
    queued = []
    s = midi.DJ2Go(b, queued.append, lambda m: None)
    s.receive(bytes([midi.NOTE_ON | 5, midi.PADS.start, 127]))  # deck B's pad 1: flash
    run(b, queued)
    assert b.decks[1].run.drive.lanes["flash"].value == 1.0
    assert b.decks[0].run.drive.lanes["flash"].value == 0.0
    assert s.lights()[(midi.NOTE_ON | 5, midi.PADS.start)] == midi.ON
    play(b, 4.0)
    assert s.lights()[(midi.NOTE_ON | 5, midi.PADS.start)] == midi.OFF

def test_in_autopilot_the_knobs_work_on_the_features_as_ever():
    b = blender([BasicBitch(), CircusTent()])
    b.render(FRAME)
    s, queued = xtouch(b)
    knob(s, 0, 1)
    assert queued and b.run.drive is None

def test_a_pattern_that_builds_spin_into_its_shapes_takes_the_hands_and_gives_it_back():
    b = performing([BasicBitch(), Galaxus(), Confetti()])
    b.load(1, b.patterns[2])  # deck B off Galaxus, so deck A can have it
    b.load(0, b.patterns[1])
    spin = next(f for f in b.patterns[1].features if f.name == "Spin")
    assert spin.driven is not None
    b.load(0, b.patterns[0])
    assert spin.driven is None  # off the deck, its own spin again

def test_every_pattern_renders_in_range_with_its_layers_thrown_hard():
    random.seed(4)
    patterns = commands.start_patterns()
    b = blender(patterns)
    b.pixels = b.pixels[::40]
    for idx, pixel in enumerate(b.pixels):
        pixel.idx = idx
    b.render(FRAME)
    b.start_dj()
    for pattern in patterns:
        if pattern is b.decks[1].run.pattern:
            continue
        b.load(0, pattern)
        drive = b.decks[0].run.drive
        for name in Drive.names:
            drive.turn(name, 60)
        play(b, 0.5)
        for light in b.frame:
            assert all(0 <= c <= 255.5 and not math.isnan(c) for c in light), (pattern.name, light)

# the core bank

def core_of(b, deck: int=0):
    return b.decks[deck].run.drive.core

def knob_named(b, name: str, deck: int=0):
    return next(k for k in core_of(b, deck) if k.name == name)

def test_the_core_bank_holds_the_patterns_values_with_no_curve_or_enabled_knobs():
    b = performing([BasicBitch(), CircusTent(), Confetti()], bank=0)
    names = [k.name for k in core_of(b)]
    assert names == ["Intentsity", "Speed"]  # Basic Bitch: its pulse's strength and how fast it is
    assert all(not n.endswith(("Curved", "Curve")) and n != "Enabled" for n in names)

def test_a_fraction_moves_smoothly_across_its_range_and_stays():
    b = performing([BasicBitch(), CircusTent(), Confetti()], bank=0)
    s, queued = xtouch(b)
    knob_ = knob_named(b, "Intentsity")
    control = knob_.control
    lo, hi = knob_.lo, knob_.hi
    knob(s, 0, -60)
    run(b, queued)
    assert control.value == pytest.approx(lo)
    knob(s, 0, 1)
    run(b, queued)
    assert control.value == pytest.approx(lo + (hi - lo) / 48)  # between its options
    play(b, 3.0)
    assert control.value == pytest.approx(lo + (hi - lo) / 48)  # it stays
    push(s, 0, True)
    push(s, 0, False)  # a tap: back as it came in
    run(b, queued)
    assert knob_.share == pytest.approx(knob_.came_in)

def test_a_whole_number_stays_whole_one_a_click_within_its_range():
    b = performing([Galaxus(), BasicBitch(), Confetti()], bank=0)
    spirals = knob_named(b, "Spirals")
    k = core_of(b).index(spirals)
    s, queued = xtouch(b)
    knob(s, k, -20)
    run(b, queued)
    assert spirals.control.value == 2 and isinstance(spirals.control.value, int)
    knob(s, k, 1)
    run(b, queued)
    assert spirals.control.value == 3
    knob(s, k, 20)
    run(b, queued)
    assert spirals.control.value == 6

def test_a_speed_knob_runs_from_still_to_its_fastest():
    b = performing([CircusTent(), BasicBitch(), Confetti()], bank=0)
    speed = knob_named(b, "Rainbow speed")
    curved = speed.curved
    k = core_of(b).index(speed)
    s, queued = xtouch(b)
    knob(s, k, -60)
    run(b, queued)
    assert not curved.value  # all the way down: still
    knob(s, k, 1)
    run(b, queued)
    assert curved.value and speed.period.value == pytest.approx(speed.slow, rel=0.1)
    knob(s, k, 60)
    run(b, queued)
    assert speed.period.value == pytest.approx(speed.fast)

def test_a_core_with_more_than_seven_values_has_core_2():
    from hints import Wash
    b = performing([Wash(), BasicBitch(), Confetti()], bank=0)
    drive = b.decks[0].run.drive
    assert len(drive.core) > 7 and drive.banks() == ["Core", "Layers", "Core 2"]
    s, queued = xtouch(b)
    s.receive(bytes([midi.NOTE_ON, midi.TOP[2], 127]))
    run(b, queued)
    assert b.bank == 2
    assert drive.core_knob(2, 0) is drive.core[7]
    s.receive(bytes([midi.NOTE_ON, midi.PAGE_UP, 127]))  # deck B: no Core 2
    run(b, queued)
    if len(b.decks[1].run.drive.core) <= 7:
        assert b.bank == 0

def test_leaving_performance_gives_the_core_its_controls_back():
    b = blender([CircusTent(), BasicBitch(), Confetti()])
    b.render(FRAME)
    pattern = b.run.pattern
    before = {c.name: c.selected_idx for c in pattern.features[0].controls}
    b.start_dj()
    for k in range(len(b.decks[0].run.drive.core)):
        b.decks[0].run.drive.turn_core(pattern, k, 7)
    commands.toggle_dj(b)
    assert {c.name: c.selected_idx for c in pattern.features[0].controls} == before
    assert all(c.live is None for c in pattern.features[0].controls)

def test_knob_8_of_the_core_bank_turns_the_tree_by_hand():
    b = performing(bank=0)
    s, queued = xtouch(b)
    spin = still(b.decks[0].run.drive).lanes["spin"]
    before = spin.angle
    knob(s, 7, 6)
    run(b, queued)
    assert spin.angle == pytest.approx(before + 6 / 48)
    play(b, 1.0)
    assert spin.angle == pytest.approx(before + 6 / 48)  # where the hand left it

def test_the_top_row_picks_the_bank():
    b = performing(bank=0)
    s, queued = xtouch(b)
    s.receive(bytes([midi.NOTE_ON, midi.TOP[1], 127]))
    run(b, queued)
    assert b.bank == 1
    lights = s.lights()
    assert lights[(midi.NOTE_ON, midi.TOP[1])] == midi.ON and lights[(midi.NOTE_ON, midi.TOP[0])] == midi.OFF
    s.receive(bytes([midi.NOTE_ON, midi.TOP[0], 127]))
    run(b, queued)
    assert b.bank == 0

# what a pattern doesn't show is off its knob

def test_a_layer_the_pattern_doesnt_show_is_off_its_knob_and_pad():
    b = performing([BasicBitch(), CircusTent(), Confetti()])  # Basic Bitch: no Spin
    s, queued = xtouch(b)
    drive = still(b.decks[0].run.drive)
    assert "spin" not in drive.shown
    knob(s, Drive.names.index("spin"), 10)
    run(b, queued)
    assert drive.lanes["spin"].speed == 0.0
    assert s.lights()[(midi.CC, midi.RINGS + Drive.names.index("spin"))] == 0
    from wire import remote_state
    knobs = remote_state(b)["knobs"]["knobs"]
    assert knobs[Drive.names.index("spin")]["disabled"] and not knobs[Drive.names.index("flux")]["disabled"]

def test_the_shown_layers_are_what_each_pattern_shows():
    """drive.shown's table against the frames: a layer it says isn't shown never changes them; one it
    says is changes them in some of the pattern's settings (Coiled Spring's colours, say, are some
    settings all white and streamers)."""
    from drive import shown
    patterns = commands.start_patterns()
    b = blender(patterns)
    b.pixels = b.pixels[::10]
    for idx, pixel in enumerate(b.pixels):
        pixel.idx = idx
    b.render(FRAME)
    b.start_dj()
    most = {}
    for seed in range(3):
        random.seed(seed)
        for pattern in patterns:
            if pattern is b.decks[1].run.pattern:
                b.load(1, patterns[0] if pattern is not patterns[0] else patterns[1])
            pattern.randomize()
            b.load(0, pattern)
            run_ = b.decks[0].run
            for _ in range(5):  # a few moments, as streamers and fireworks come and go
                play(b, 0.7)
                for name in ("hue", "flux", "flash", "spin"):
                    key = (pattern.name, name)
                    change = _change(b, run_, run_.drive, name)
                    most[key] = max(most.get(key, 0.0), change)
                    if name not in shown(pattern):
                        assert change < 2, (pattern.name, name, change)
    for (name, layer), change in most.items():
        if layer in shown(next(p for p in patterns if p.name == name)):
            assert change > 1, (name, layer, change)

def _change(b, run_, drive, name: str) -> float:
    frames = []
    for moved in (False, True):
        still(drive)
        drive.lanes["hue"].hue = 0.3
        drive.lanes["spin"].angle = 0.0
        if moved:
            if name == "hue":
                drive.lanes["hue"].hue = 0.6
            elif name == "spin":
                drive.lanes["spin"].angle = 0.137
            else:
                drive.lanes[name].rest = 0.8
        drive.last = b._t
        random.seed(3)
        frames.append(b._render(run_, b._t))
    return sum(abs(x - y) for a, c in zip(*frames) for x, y in zip(a, c)) / len(frames[0])

def test_random_and_shuffle_work_on_the_aimed_deck():
    b = performing()
    s, queued = xtouch(b)
    s.receive(bytes([midi.NOTE_ON, midi.PAGE_UP, 127]))  # aim at deck B, the crossfader on A
    run(b, queued)
    a_run, b_pattern = b.decks[0].run, b.decks[1].run.pattern
    s.receive(bytes([midi.NOTE_ON, midi.CHANGE, 127]))
    run(b, queued)
    assert b.decks[0].run is a_run and b.decks[1].run.pattern is not b_pattern
    drive = b.decks[1].run.drive
    random.seed(9)
    before = [k.share for k in drive.core]
    s.receive(bytes([midi.NOTE_ON, midi.SHUFFLE, 127]))
    run(b, queued)
    assert [k.share for k in drive.core] != before or not drive.core

def test_save_does_nothing_in_performance():
    b = performing()
    queued = []
    s = midi.XTouchMini(b, queued.append, lambda m: None)
    now = [0.0]
    s.clock = lambda: now[0]
    s.receive(bytes([midi.NOTE_ON, midi.SAVE, 127]))
    now[0] += 2.0
    lights = s.lights()
    assert queued == [] and lights[(midi.NOTE_ON, midi.SAVE)] == midi.OFF

@pytest.mark.parametrize("end", [-60, 60])
def test_every_pattern_renders_in_range_with_its_core_at_either_end(end):
    random.seed(6)
    patterns = commands.start_patterns()
    b = blender(patterns)
    b.pixels = b.pixels[::40]
    for idx, pixel in enumerate(b.pixels):
        pixel.idx = idx
    b.render(FRAME)
    b.start_dj()
    for pattern in patterns:
        if pattern is b.decks[1].run.pattern:
            continue
        b.load(0, pattern)
        drive = b.decks[0].run.drive
        for k in range(len(drive.core)):
            drive.turn_core(pattern, k, end)
        play(b, 1.0)
        for light in b.frame:
            assert all(0 <= c <= 255.5 and not math.isnan(c) for c in light), (pattern.name, light)
