"""The X-Touch Mini's surface, apart from its ports: the fader's pace, the knobs on the selected
feature's controls, the buttons, and the LEDs as the Blender stands."""
import pytest

import commands
import midi
from control import ToggleControl
from patterns import BasicBitch, CircusTent, Galaxus
from support import blender

def surface(patterns=None):
    b = blender(patterns or [BasicBitch(), CircusTent()])
    queued, sent = [], []
    return b, midi.XTouchMini(b, queued.append, sent.append), queued, sent

def run(b, queued):
    for command in queued:
        command(b)
    queued.clear()

def fader(value: int) -> bytes:
    return bytes([midi.FADER, value & 0x7F, value >> 7])

@pytest.mark.parametrize("value, seconds", [(0, 10.0), (16383, 1.0), (8192, 3.2)])
def test_the_fader_paces_the_walk_logarithmically(value, seconds):
    b, s, queued, _ = surface()
    s.receive(fader(value))
    run(b, queued)
    assert b.walk.seconds == seconds
    assert b.walk.pace_name == f"{seconds:.1f}s"

def test_the_faders_seconds_pace_the_walk_and_pace_takes_back_over():
    b, s, queued, _ = surface()
    s.receive(fader(8192))
    run(b, queued)
    assert b.walk.pace_value == (3.2, 4)  # 2 ** round(log2(3.2))
    s.receive(fader(0))
    run(b, queued)
    assert b.walk.pace_value == (10.0, 8)
    commands.walk_pace(1)(b)
    assert b.walk.seconds is None and b.walk.pace_value == b.walk.pace.value

def test_the_fader_still_queues_nothing():
    b, s, queued, _ = surface()
    s.receive(fader(0))
    run(b, queued)
    s.receive(fader(1))
    assert queued == []

def control_on(b, fidx, cidx):
    return b.pattern.features[fidx].visible_controls()[cidx]

def plain_knob(b, s):
    """The first knob on a control that isn't a toggle and has more than 2 options, its feature picked
    on the surface."""
    for fidx, feature in enumerate(b.pattern.features):
        for cidx, c in enumerate(feature.visible_controls()[:8]):
            if not isinstance(c, ToggleControl) and len(c.options) > 2:
                s.receive(bytes([midi.NOTE_ON, midi.TOP[fidx], 127]))
                return fidx, cidx
    raise AssertionError("no plain knob")

def test_a_knob_steps_its_control_and_holds_at_the_ends():
    b, s, queued, _ = surface()
    fidx, cidx = plain_knob(b, s)
    control = control_on(b, fidx, cidx)
    control.set(0)
    s.receive(bytes([midi.CC, midi.KNOBS.start + cidx, 1]))
    run(b, queued)
    assert control.selected_idx == 1
    for _ in range(3):
        s.receive(bytes([midi.CC, midi.KNOBS.start + cidx, 65]))
    run(b, queued)
    assert control.selected_idx == 0
    for _ in range(len(control.options) + 3):
        s.receive(bytes([midi.CC, midi.KNOBS.start + cidx, 1]))
    run(b, queued)
    assert control.selected_idx == len(control.options) - 1

def test_a_toggle_knob_turns_on_clockwise_and_off_anticlockwise():
    b, s, queued, _ = surface()
    features = b.pattern.features
    fidx, cidx = next((f, c) for f, feature in enumerate(features)
                      for c, control in enumerate(feature.visible_controls()[:8])
                      if isinstance(control, ToggleControl))
    s.receive(bytes([midi.NOTE_ON, midi.TOP[fidx], 127]))
    control = control_on(b, fidx, cidx)
    s.receive(bytes([midi.CC, midi.KNOBS.start + cidx, 65]))
    run(b, queued)
    assert control.value is False
    assert s.lights()[(midi.CC, midi.RINGS + cidx)] == 0
    s.receive(bytes([midi.CC, midi.KNOBS.start + cidx, 1]))
    run(b, queued)
    assert control.value is True
    assert s.lights()[(midi.CC, midi.RINGS + cidx)] == midi.RING_FILL | midi.POSITIONS

def test_a_knobs_command_drops_once_its_pattern_is_gone():
    b, s, queued, _ = surface()
    fidx, cidx = plain_knob(b, s)
    s.receive(bytes([midi.CC, midi.KNOBS.start + cidx, 1]))
    before = b.patterns[1]._to_dict()
    b.run.pattern = b.patterns[1]  # as if the pattern changed before the command ran
    run(b, queued)
    assert b.patterns[1]._to_dict() == before

def test_the_rings_show_each_controls_option():
    b, s, _, _ = surface()
    fidx, cidx = plain_knob(b, s)
    lights = s.lights()
    controls = b.pattern.features[fidx].visible_controls()
    for k in range(8):
        expected = midi.ring(controls[k]) if k < len(controls) else 0
        assert lights[(midi.CC, midi.RINGS + k)] == expected
    control = controls[cidx]
    control.set(0)
    assert s.lights()[(midi.CC, midi.RINGS + cidx)] == midi.RING_FILL | 1
    control.set(len(control.options) - 1)
    assert s.lights()[(midi.CC, midi.RINGS + cidx)] == midi.RING_FILL | midi.POSITIONS

def test_the_top_row_picks_a_feature_and_shows_it_and_the_pins():
    b, s, queued, _ = surface()
    s.receive(bytes([midi.NOTE_ON, midi.TOP[2], 127]))
    assert s.feature == 2
    lights = s.lights()
    assert lights[(midi.NOTE_ON, midi.TOP[2])] == midi.ON
    assert lights[(midi.NOTE_ON, midi.TOP[0])] == midi.OFF
    # past the pattern's features: nothing
    s.receive(bytes([midi.NOTE_ON, midi.TOP[7], 127]))
    assert s.feature == 2 and s.lights()[(midi.NOTE_ON, midi.TOP[7])] == midi.OFF
    s.receive(bytes([midi.NOTE_ON, midi.PIN, 127]))
    run(b, queued)
    assert b.walk.pins == {2}
    lights = s.lights()
    assert lights[(midi.NOTE_ON, midi.TOP[2])] == midi.BLINK and lights[(midi.NOTE_ON, midi.PIN)] == midi.ON

def test_pages_of_controls_past_eight():
    b, s, _, _ = surface([Galaxus(), BasicBitch()])
    # a feature with more than 8 controls on show: Galaxus' first shows 10 with all its parts on
    fidx = 0
    for c in b.pattern.features[fidx].controls:
        if isinstance(c, ToggleControl):
            c.set(0)
    assert len(b.pattern.features[fidx].visible_controls()) > 8
    s.receive(bytes([midi.NOTE_ON, midi.TOP[fidx], 127]))
    assert s.lights()[(midi.NOTE_ON, midi.PAGE_UP)] == midi.ON
    assert s.lights()[(midi.NOTE_ON, midi.PAGE_DOWN)] == midi.OFF
    s.receive(bytes([midi.NOTE_ON, midi.PAGE_UP, 127]))
    assert s.page == 1 and s._knob(0)[0] == 8
    lights = s.lights()
    assert lights[(midi.NOTE_ON, midi.PAGE_UP)] == midi.OFF and lights[(midi.NOTE_ON, midi.PAGE_DOWN)] == midi.ON

def test_the_walks_buttons_and_their_leds():
    b, s, queued, _ = surface()
    b.pause_change = True
    assert s.lights()[(midi.NOTE_ON, midi.WALK)] == midi.OFF
    s.receive(bytes([midi.NOTE_ON, midi.WALK, 127]))
    s.receive(bytes([midi.NOTE_ON, midi.WALK, 0]))  # the release does nothing
    run(b, queued)
    assert not b.pause_change and s.lights()[(midi.NOTE_ON, midi.WALK)] == midi.ON
    stay = b.walk.stay.value
    s.receive(bytes([midi.NOTE_ON, midi.STAY, 127]))
    run(b, queued)
    assert b.walk.stay.value != stay
    assert s.lights()[(midi.NOTE_ON, midi.BACK)] == midi.OFF
    s.receive(bytes([midi.NOTE_ON, midi.NUDGE, 127]))
    run(b, queued)
    assert s.lights()[(midi.NOTE_ON, midi.BACK)] == midi.ON

def test_a_new_pattern_starts_the_surface_on_its_first_feature():
    b, s, _, _ = surface()
    s.receive(bytes([midi.NOTE_ON, midi.TOP[3], 127]))
    b.run.pattern = b.patterns[1]
    s.lights()
    assert s.feature == 0 and s.page == 0

def test_refresh_sends_only_what_changed_and_dark_turns_all_off():
    b, s, _, sent = surface()
    s.refresh()
    first = len(sent)
    assert first == len(s.lights())
    s.refresh()
    assert len(sent) == first
    b.pause_change = not b.pause_change
    s.refresh()
    assert sent[first:] == [bytes([midi.NOTE_ON, midi.WALK, s.lights()[(midi.NOTE_ON, midi.WALK)]])]
    sent.clear()
    s.dark()
    assert len(sent) == first and all(m[2] == 0 for m in sent)

def test_save_takes_a_hold_so_a_stray_tap_never_saves():
    from support import blender
    from patterns import BasicBitch, CircusTent
    b = blender([BasicBitch(), CircusTent()])
    queued = []
    s = midi.XTouchMini(b, queued.append, lambda m: None)
    now = [100.0]
    s.clock = lambda: now[0]
    s.receive(bytes([midi.NOTE_ON, midi.SAVE, 127]))
    now[0] += 0.3
    s.receive(bytes([midi.NOTE_ON, midi.SAVE, 0]))  # a tap
    now[0] += 2.0
    s.lights()
    assert queued == []
    s.receive(bytes([midi.NOTE_ON, midi.SAVE, 127]))
    now[0] += 0.5
    assert s.lights()[(midi.NOTE_ON, midi.SAVE)] == midi.BLINK and queued == []
    now[0] += 0.6
    s.lights()
    assert queued == [commands.toggle_configured]
    s.lights()
    assert len(queued) == 1  # one save a hold
