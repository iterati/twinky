"""What twinky sends a page, from the server or the page's own engine (browser.py) alike: the layout
as it connects, a message a frame, and the remote's state."""
import json
import struct

from control import Control, Feature, ToggleControl

# a feature's toggle by one of these names is its On switch, on the remote's card header
SWITCHES = ["Enabled", "On"]
# the places a light's position is sent to: finer than a page can show, and a quarter of the bytes
DECIMALS = 3

def layout_message(blender) -> str:
    """Every light where Pixel has it, after normalizing: x, y (its height, 0 to 1) and z, its strand
    and index on the strand, and its angle round the trunk (0 to 1)."""
    places = [(strand, index)
              for strand, interface in enumerate(blender.lights.interfaces)
              for index in range(len(interface.layout))]
    return json.dumps({"layout": [
        {"x": round(pixel.x, DECIMALS), "y": round(pixel.y, DECIMALS), "z": round(pixel.z, DECIMALS),
         "strand": strand, "index": index, "angle": round(pixel.t, DECIMALS)}
        for pixel, (strand, index) in zip(blender.pixels, places)
    ]})

def frame_message(number: int, frame: bytes) -> bytes:
    """A frame's bytes as a page gets them: its number (4 bytes, little-endian), then W, R, G, B a light."""
    return struct.pack("<I", number) + frame

def control_state(control: Control) -> dict:
    return {"name": control.name, "options": [o.name for o in control.options], "pick": control.selected_idx}

def feature_state(feature: Feature) -> dict:
    controls = feature.visible_controls()
    switches = [i for i, c in enumerate(controls) if isinstance(c, ToggleControl) and c.name in SWITCHES]
    return {
        "name": feature.name,
        "switch": switches[0] if switches else None,  # its index in controls
        "controls": [control_state(c) for c in controls],
    }

def dj_state(blender) -> dict | None:
    """DJ mode's decks, as the DJ page draws them, or None out of it."""
    if blender.decks is None:
        return None
    return {
        "crossfader": round(blender.crossfader, 3),
        "decks": [{
            "pattern": deck.run.pattern.name,
            "speed": round(deck.speed, 2),
            "base": deck.base,
            "spin": round(deck.spin, 2),
            "pitch": deck.pitch,
            "playing": deck.playing,
            "reverse": deck.reverse,
            "touched": deck.touched,
        } for deck in blender.decks],
    }

def knobs_state(blender) -> dict | None:
    """The X-Touch's 8 knobs as they stand: the feature they're on and each control's option, with
    its place among the options (0 to 1); None with no X-Touch. In Performance, the aimed deck's
    driven values."""
    if blender.decks is not None:
        return drive_knobs_state(blender)
    if blender.knob_focus is None:
        return None
    fidx, page = blender.knob_focus
    features = blender.pattern.features
    if fidx >= len(features):
        return None
    feature = features[fidx]
    controls = feature.visible_controls()
    knobs = []
    for control in controls[page * 8:(page + 1) * 8]:
        n = len(control.options)
        knobs.append({
            "name": control.name,
            "option": control.selected.name,
            "share": (1.0 if control.value else 0.0) if isinstance(control, ToggleControl)
            else control.selected_idx / (n - 1) if n > 1 else 0.5,
        })
    return {
        "feature": feature.name,
        "features": [f.name for f in features],
        "selected": fidx,
        "page": page,
        "pages": max(1, -(-len(controls) // 8)),
        "knobs": knobs,
    }

def drive_knobs_state(blender) -> dict:
    """Performance's knobs: the aimed deck's core values and spin by hand, or its layers; a knob the
    pattern has nothing for is disabled."""
    from drive import BANKS, CORE_FROM, HAND_KNOB, Drive
    run = blender.decks[blender.aim].run
    drive = run.drive
    knobs = []
    if drive is not None and blender.bank in CORE_FROM:
        for k in range(HAND_KNOB):
            knob = drive.core_knob(blender.bank, k)
            knobs.append({"name": knob.name, "option": knob.describe(), "share": knob.share, "disabled": False}
                         if knob is not None else {"name": "—", "option": "", "share": 0.0, "disabled": True})
        spins = "spin" in drive.shown
        knobs.append({"name": "Spin by hand", "option": "turn the tree" if spins else "not in this pattern",
                      "share": drive.lanes["spin"].angle % 1.0, "disabled": not spins})
    elif drive is not None:
        for name in Drive.names:
            lane = drive.lanes[name]
            knobs.append({"name": name.capitalize(), "option": drive.describe(name),
                          "share": min(max(lane.share, 0.0), 1.0), "rest": min(max(lane.rest_share, 0.0), 1.0),
                          "disabled": name not in drive.shown})
    return {
        "drive": True,
        "aim": blender.aim,
        "bank": blender.bank,
        "feature": f"deck {'AB'[blender.aim]} · {run.pattern.name} · {BANKS[blender.bank].lower()}",
        "features": drive.banks() if drive is not None else BANKS[:2],
        "selected": blender.bank,
        "page": 0,
        "pages": 1,
        "knobs": knobs,
    }

SYNC_ASKED = 3.0

def remote_state(blender) -> dict:
    """What the remote shows: the patterns, the current one with its mark and the change running, its
    features with their visible controls and the Music feature after them, as the TUI lists them, the
    walk's knobs, the pause and the spin ring's angle."""
    return {
        "patterns": [p.name for p in blender.patterns],
        "pattern": blender.pattern.name,
        "mark": blender.mark,
        "to": blender.change.run.pattern.name if blender.change is not None else None,
        "features": [feature_state(f) for f in blender.pattern.features + [blender.music]],
        "walk": {
            "pace": control_state(blender.walk.pace),
            "reach": control_state(blender.walk.reach),
            "stay": blender.walk.stay.value,
            "pins": sorted(blender.walk.pins),  # the pinned features' indices in features
            "back": bool(blender.walk.back_steps),  # a step for Back to undo
        },
        "paused": blender.pause_change,
        "ring": blender.ring_angle,
        "dj": dj_state(blender),
        "knobs": knobs_state(blender),
        "pace": blender.walk.pace_name,
        "help": blender.help,
        # a DJ2GO2 deck control touched in autopilot, these last seconds: Sync is what starts them
        "ask_sync": blender.decks is None and blender._t - blender.sync_asked < SYNC_ASKED,
    }
