"""A looping film and a still of every pattern, as the web page's 3D view draws it, to choose which
to drop: <slug>.webp, <slug>.png and patterns.json in the folder given. The engine plays the frames
here and pattern_shots.ts draws them in the page, which draws on the GPU:

    python -m tools.pattern_films <folder>"""
import base64
import io
import json
import os
import random
import subprocess
import sys
import tempfile

import commands
from core import FRAME, Blender
from effects import EffectPattern
from hints import HintPattern
from sim import SimLights
from wire import frame_message, layout_message

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# the page's own shuffle's seed (web/src/open.ts)
SEED = 7
# the film starts this far into the pattern, once its moving parts have spread over the tree
WARM_UP = 8.0
LENGTH = 6.0

def description(pattern) -> str:
    """The first sentence of what the code says about the pattern; the ten say nothing."""
    if isinstance(pattern, EffectPattern):
        doc = type(pattern.effect).__doc__
    elif isinstance(pattern, HintPattern):
        doc = type(pattern.features[0]).__doc__
    else:
        doc = type(pattern).__doc__
    if not doc:
        return ""
    return " ".join(doc.split()).split(". ")[0].rstrip(".") + "."

def listing() -> list[dict]:
    """Every pattern, in the app's order."""
    cards = []
    for pattern in commands.start_patterns():
        slug = pattern.name.lower().replace(" ", "-")
        cards.append({
            "slug": slug,
            "name": pattern.name,
            "description": description(pattern),
            "film": f"{slug}.webp",
            "still": f"{slug}.png",
        })
    return cards

def play(index: int) -> tuple[str, list[bytes]]:
    """The layout's message and the film's frame messages of the pattern at index: an effect at the
    settings it starts on and a saved pattern at its save. The rest start all dark, so they are
    shuffled, as the page shuffles a pattern picked from its list."""
    random.seed(SEED)
    patterns = commands.start_patterns()
    for pattern in patterns:
        # a configured pattern is left as it is by the Blender's shuffles
        if isinstance(pattern, EffectPattern):
            pattern.configured = True
    lights = SimLights()
    blender = Blender(patterns, lights, index, True)
    sent = []
    blender.on_frame = sent.append
    blender.init(0.0)
    for number in range(round((WARM_UP + LENGTH) / FRAME)):
        blender.write(blender.render(number * FRAME))
    frames = sent[round(WARM_UP / FRAME):]
    return layout_message(blender), [frame_message(number, frame) for number, frame in enumerate(frames)]

def main(out: str):
    from PIL import Image, ImageStat

    os.makedirs(out, exist_ok=True)
    cards = listing()
    with tempfile.TemporaryDirectory() as work:
        for index, card in enumerate(cards):
            layout, frames = play(index)
            with open(os.path.join(work, f"{card['slug']}.json"), "w", encoding="utf-8") as file:
                json.dump({
                    "layout": layout,
                    "frames": [base64.b64encode(frame).decode() for frame in frames],
                }, file, indent=2)
        subprocess.run(["node", os.path.join(ROOT, "tools", "pattern_shots.ts"), work], check=True, cwd=ROOT)
        for card in cards:
            with open(os.path.join(work, f"{card['slug']}.pictures.json"), encoding="utf-8") as file:
                pictures = [Image.open(io.BytesIO(base64.b64decode(p))).convert("RGB") for p in json.load(file)]
            pictures[0].save(os.path.join(out, card["film"]), save_all=True, append_images=pictures[1:],
                             duration=round(FRAME * 1000), loop=0, quality=80)
            # the film's brightest picture, as a flash pattern's tree is mostly dark between flashes
            max(pictures, key=lambda p: sum(ImageStat.Stat(p).sum)).save(os.path.join(out, card["still"]))
    with open(os.path.join(out, "patterns.json"), "w", encoding="utf-8", newline="\n") as file:
        json.dump(cards, file, indent=2, ensure_ascii=False)
        file.write("\n")

if __name__ == "__main__":
    main(sys.argv[1])
