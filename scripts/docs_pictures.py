"""Draw the pictures used in documentation screenshots, and docs/images/keys-pictures.png.

A front door camera, an album cover and a person, drawn here so that no real photo, cover
or face is needed.

    .venv/Scripts/python.exe scripts/docs_pictures.py
"""

from __future__ import annotations

import io
from pathlib import Path

from docs_demo import BLUE, DARK, GREEN, RED, V, render
from PIL import Image, ImageDraw, ImageFilter

IMAGES = Path(__file__).resolve().parent.parent / "docs" / "images"
SIZE = 576


def _jpeg(image: Image.Image) -> bytes:
    out = io.BytesIO()
    image.resize((SIZE // 2, SIZE // 2)).save(out, format="JPEG", quality=92)
    return out.getvalue()


def _gradient(top: tuple[int, int, int], bottom: tuple[int, int, int]) -> Image.Image:
    mask = Image.linear_gradient("L").resize((SIZE, SIZE))
    return Image.composite(Image.new("RGB", (SIZE, SIZE), bottom), Image.new("RGB", (SIZE, SIZE), top), mask)


def door_camera() -> bytes:
    """A visitor with a parcel at the front door, seen by the doorbell at dusk."""
    image = _gradient((44, 62, 98), (232, 160, 110))
    draw = ImageDraw.Draw(image)
    draw.polygon([(0, 250), (130, 160), (270, 250)], fill=(58, 48, 62))
    draw.rectangle((20, 250, 250, 400), fill=(96, 78, 84))
    for x in (55, 155):
        draw.rectangle((x, 285, x + 55, 340), fill=(255, 214, 120))
    draw.ellipse((420, 150, 600, 360), fill=(40, 74, 62))
    draw.rectangle((500, 340, 520, 420), fill=(60, 46, 40))
    draw.polygon([(0, 390), (SIZE, 390), (SIZE, SIZE), (0, SIZE)], fill=(92, 100, 96))
    draw.polygon([(210, 390), (370, 390), (500, SIZE), (90, SIZE)], fill=(150, 146, 140))
    # The visitor
    draw.rounded_rectangle((215, 270, 375, 540), radius=60, fill=(34, 98, 150))
    draw.ellipse((240, 140, 350, 260), fill=(226, 178, 146))
    draw.pieslice((232, 122, 358, 250), 180, 360, fill=(178, 52, 44))
    draw.rounded_rectangle((225, 180, 372, 196), radius=8, fill=(178, 52, 44))
    draw.rectangle((230, 360, 385, 470), fill=(196, 150, 96))
    draw.rectangle((298, 360, 316, 470), fill=(226, 196, 150))
    return _jpeg(image)


def album_cover() -> bytes:
    """An abstract cover: a sun over waves."""
    image = _gradient((58, 26, 92), (240, 96, 92))
    draw = ImageDraw.Draw(image)
    draw.ellipse((158, 90, 418, 350), fill=(255, 206, 92))
    for i, colour in enumerate([(202, 62, 104), (136, 40, 108), (76, 28, 92), (36, 18, 60)]):
        top = 270 + i * 70
        points = [(x, top + (24 if (x // 72 + i) % 2 else -24)) for x in range(-72, SIZE + 145, 72)]
        draw.polygon([*points, (SIZE + 144, SIZE), (-72, SIZE)], fill=colour)
    return _jpeg(image.filter(ImageFilter.GaussianBlur(2)))


def person() -> bytes:
    """A portrait without a face."""
    image = _gradient((150, 206, 214), (74, 140, 160))
    draw = ImageDraw.Draw(image)
    draw.ellipse((96, 380, 480, 760), fill=(244, 196, 84))
    draw.rounded_rectangle((250, 320, 326, 430), radius=30, fill=(204, 148, 116))
    draw.ellipse((188, 120, 388, 370), fill=(222, 168, 134))
    draw.pieslice((172, 92, 404, 340), 170, 370, fill=(84, 52, 40))
    return _jpeg(image)


def main() -> None:
    door, cover = door_camera(), album_cover()
    keys = [
        V(title="Front door", picture=door, background=BLUE),
        V(title="Front door", subtitle="Ringing", picture=door, background="#c62828", frame=True, icon="bell-ring"),
        V(title="Music", subtitle="Evening waves", picture=cover, background=GREEN),
        V(title="Alex", subtitle="Home", picture=person(), background=DARK),
        V(title="Heating", subtitle="21.5 °C", icon="thermostat", background=RED),
    ]
    size, gap = 216, 24
    sheet = Image.new("RGB", (len(keys) * (size + gap) + gap, size + 2 * gap), "#17181b")
    corners = Image.new("L", (size, size), 0)
    ImageDraw.Draw(corners).rounded_rectangle((0, 0, size - 1, size - 1), radius=24, fill=255)
    for index, visual in enumerate(keys):
        with Image.open(io.BytesIO(render.render_preview(size, visual))) as key:
            sheet.paste(key, (gap + index * (size + gap), gap), corners)
    sheet.save(IMAGES / "keys-pictures.png", optimize=True)
    print("keys-pictures.png")


if __name__ == "__main__":
    main()
