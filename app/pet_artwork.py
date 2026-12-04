"""Offline high-resolution Pillow pet portrait generator for PawsHome."""
from __future__ import annotations

import os
from pathlib import Path
from PIL import Image, ImageDraw

# Warm shelter-inspired backdrop palettes paired with animal coat tones
_BG_PALETTES = [
    ((255, 241, 232), (244, 206, 186)),  # Peach cream
    ((232, 245, 243), (189, 224, 219)),  # Soft seafoam
    ((254, 245, 224), (244, 219, 165)),  # Warm honey
    ((240, 244, 248), (199, 217, 230)),  # Sky mist
    ((248, 239, 242), (229, 197, 207)),  # Rose quartz
    ((238, 246, 236), (196, 222, 190)),  # Meadow sage
]

_COAT_MAP = {
    "golden": ((222, 165, 86), (186, 126, 48), (248, 223, 180)),
    "fawn": ((214, 174, 124), (176, 132, 82), (244, 226, 198)),
    "brown": ((139, 90, 56), (96, 58, 34), (210, 178, 146)),
    "chocolate": ((110, 68, 46), (72, 42, 26), (194, 156, 128)),
    "black": ((62, 66, 76), (38, 41, 48), (140, 146, 160)),
    "white": ((244, 241, 236), (214, 208, 200), (255, 252, 248)),
    "cream": ((243, 225, 194), (212, 188, 152), (253, 246, 234)),
    "ginger": ((224, 118, 56), (182, 82, 32), (250, 206, 172)),
    "orange": ((228, 126, 62), (184, 88, 36), (252, 214, 184)),
    "grey": ((148, 156, 166), (108, 116, 126), (214, 220, 226)),
    "silver": ((172, 180, 190), (126, 134, 144), (228, 234, 240)),
    "calico": ((245, 236, 224), (214, 122, 60), (74, 68, 66)),
    "tabby": ((176, 152, 126), (120, 98, 76), (236, 224, 208)),
    "blue": ((86, 164, 214), (48, 118, 172), (210, 236, 248)),
    "green": ((98, 176, 112), (56, 132, 72), (218, 244, 212)),
    "yellow": ((242, 206, 74), (206, 164, 38), (255, 244, 186)),
    "tricolor": ((236, 228, 216), (154, 96, 54), (62, 58, 56)),
}


def _resolve_coat(color_name: str, species: str) -> tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]]:
    low = (color_name or "").lower()
    for key, palette in _COAT_MAP.items():
        if key in low:
            return palette
    if species == "Bird":
        return _COAT_MAP["blue"]
    if species == "Cat":
        return _COAT_MAP["ginger"]
    if species == "Rabbit":
        return _COAT_MAP["cream"]
    if species == "Guinea Pig":
        return _COAT_MAP["tricolor"]
    return _COAT_MAP["golden"]


def _draw_paw_watermark(draw: ImageDraw.ImageDraw, cx: int, cy: int, r: int, color: tuple[int, int, int]) -> None:
    draw.ellipse([cx - r, cy - r * 0.6, cx + r, cy + r], fill=color)
    for dx, dy in [(-1.15, -1.05), (-0.42, -1.45), (0.42, -1.45), (1.15, -1.05)]:
        tr = r * 0.38
        draw.ellipse([cx + dx * r - tr, cy + dy * r - tr, cx + dx * r + tr, cy + dy * r + tr], fill=color)


def _draw_eyes(draw: ImageDraw.ImageDraw, lx: int, rx: int, y: int, r: int) -> None:
    for ex in (lx, rx):
        draw.ellipse([ex - r, y - r, ex + r, y + r], fill=(38, 42, 50))
        hr = max(4, int(r * 0.34))
        draw.ellipse([ex - r * 0.45, y - r * 0.55, ex - r * 0.45 + hr * 2, y - r * 0.55 + hr * 2], fill=(255, 255, 255))


def _draw_collar(draw: ImageDraw.ImageDraw, cx: int, y: int, w: int, accent: tuple[int, int, int]) -> None:
    draw.rounded_rectangle([cx - w, y, cx + w, y + 36], radius=18, fill=accent)
    draw.ellipse([cx - 24, y + 22, cx + 24, y + 70], fill=(233, 196, 106), outline=(188, 146, 54), width=4)


def _draw_dog(draw: ImageDraw.ImageDraw, W: int, H: int, main: tuple, dark: tuple, light: tuple, accent: tuple) -> None:
    cx, cy = W // 2, int(H * 0.50)
    # Torso
    draw.ellipse([cx - 190, cy + 95, cx + 190, cy + 430], fill=main)
    draw.ellipse([cx - 105, cy + 145, cx + 105, cy + 420], fill=light)
    # Floppy ears
    draw.polygon([(cx - 195, cy - 115), (cx - 295, cy + 70), (cx - 165, cy + 125)], fill=dark)
    draw.polygon([(cx + 195, cy - 115), (cx + 295, cy + 70), (cx + 165, cy + 125)], fill=dark)
    # Head
    draw.ellipse([cx - 205, cy - 190, cx + 205, cy + 165], fill=main)
    # Snout patch
    draw.ellipse([cx - 102, cy - 10, cx + 102, cy + 140], fill=light)
    # Eyes & nose & smile
    _draw_eyes(draw, cx - 84, cx + 84, cy - 52, 24)
    draw.ellipse([cx - 34, cy + 8, cx + 34, cy + 56], fill=(42, 44, 52))
    draw.arc([cx - 52, cy + 42, cx, cy + 92], start=10, end=170, fill=(42, 44, 52), width=7)
    draw.arc([cx, cy + 42, cx + 52, cy + 92], start=10, end=170, fill=(42, 44, 52), width=7)
    # Tongue
    draw.rounded_rectangle([cx - 22, cy + 76, cx + 22, cy + 126], radius=18, fill=(231, 111, 81))
    _draw_collar(draw, cx, cy + 140, 145, accent)


def _draw_cat(draw: ImageDraw.ImageDraw, W: int, H: int, main: tuple, dark: tuple, light: tuple, accent: tuple) -> None:
    cx, cy = W // 2, int(H * 0.52)
    # Curled tail
    draw.arc([cx + 105, cy + 140, cx + 325, cy + 360], start=250, end=95, fill=dark, width=42)
    # Body
    draw.ellipse([cx - 165, cy + 95, cx + 165, cy + 420], fill=main)
    draw.ellipse([cx - 95, cy + 145, cx + 95, cy + 410], fill=light)
    # Pointy ears
    draw.polygon([(cx - 165, cy - 60), (cx - 195, cy - 265), (cx - 35, cy - 150)], fill=main)
    draw.polygon([(cx - 148, cy - 82), (cx - 170, cy - 222), (cx - 60, cy - 140)], fill=(244, 178, 178))
    draw.polygon([(cx + 165, cy - 60), (cx + 195, cy - 265), (cx + 35, cy - 150)], fill=main)
    draw.polygon([(cx + 148, cy - 82), (cx + 170, cy - 222), (cx + 60, cy - 140)], fill=(244, 178, 178))
    # Head
    draw.ellipse([cx - 188, cy - 175, cx + 188, cy + 145], fill=main)
    # Forehead stripes
    for dx in (-32, 0, 32):
        draw.rounded_rectangle([cx + dx - 8, cy - 155, cx + dx + 8, cy - 95], radius=6, fill=dark)
    # Muzzle
    draw.ellipse([cx - 75, cy + 10, cx + 75, cy + 110], fill=light)
    _draw_eyes(draw, cx - 78, cx + 78, cy - 42, 24)
    # Triangle pink nose
    draw.polygon([(cx - 20, cy + 14), (cx + 20, cy + 14), (cx, cy + 40)], fill=(231, 111, 118))
    # Whiskers
    for dy in (-6, 14, 34):
        draw.line([(cx - 195, cy + 15 + dy), (cx - 88, cy + 28 + dy // 2)], fill=(70, 70, 78), width=5)
        draw.line([(cx + 88, cy + 28 + dy // 2), (cx + 195, cy + 15 + dy)], fill=(70, 70, 78), width=5)
    _draw_collar(draw, cx, cy + 132, 125, accent)


def _draw_rabbit(draw: ImageDraw.ImageDraw, W: int, H: int, main: tuple, dark: tuple, light: tuple, accent: tuple) -> None:
    cx, cy = W // 2, int(H * 0.56)
    # Long ears
    draw.ellipse([cx - 135, cy - 395, cx - 35, cy - 85], fill=main)
    draw.ellipse([cx - 112, cy - 355, cx - 58, cy - 110], fill=(245, 186, 192))
    draw.ellipse([cx + 35, cy - 395, cx + 135, cy - 85], fill=main)
    draw.ellipse([cx + 58, cy - 355, cx + 112, cy - 110], fill=(245, 186, 192))
    # Body
    draw.ellipse([cx - 175, cy + 75, cx + 175, cy + 390], fill=main)
    draw.ellipse([cx - 105, cy + 120, cx + 105, cy + 380], fill=light)
    # Head & fluffy cheeks
    draw.ellipse([cx - 185, cy - 155, cx + 185, cy + 135], fill=main)
    draw.ellipse([cx - 165, cy - 20, cx - 65, cy + 68], fill=(247, 198, 202))
    draw.ellipse([cx + 65, cy - 20, cx + 165, cy + 68], fill=(247, 198, 202))
    _draw_eyes(draw, cx - 74, cx + 74, cy - 42, 22)
    draw.ellipse([cx - 22, cy + 4, cx + 22, cy + 38], fill=(231, 111, 120))
    draw.arc([cx - 38, cy + 28, cx, cy + 66], start=10, end=170, fill=(72, 68, 72), width=6)
    draw.arc([cx, cy + 28, cx + 38, cy + 66], start=10, end=170, fill=(72, 68, 72), width=6)
    _draw_collar(draw, cx, cy + 115, 120, accent)


def _draw_bird(draw: ImageDraw.ImageDraw, W: int, H: int, main: tuple, dark: tuple, light: tuple, accent: tuple) -> None:
    cx, cy = W // 2, int(H * 0.50)
    # Perch branch
    draw.rounded_rectangle([cx - 280, cy + 245, cx + 280, cy + 285], radius=20, fill=(139, 94, 60))
    # Crest feathers
    draw.polygon([(cx - 20, cy - 190), (cx + 12, cy - 275), (cx + 42, cy - 185)], fill=accent)
    # Tail feather
    draw.polygon([(cx - 45, cy + 210), (cx - 110, cy + 390), (cx + 25, cy + 390)], fill=dark)
    # Plumage body & wing
    draw.ellipse([cx - 160, cy - 110, cx + 160, cy + 265], fill=main)
    draw.ellipse([cx - 105, cy - 10, cx + 105, cy + 230], fill=light)
    draw.ellipse([cx + 45, cy + 10, cx + 185, cy + 215], fill=dark)
    # Head
    draw.ellipse([cx - 140, cy - 210, cx + 140, cy + 50], fill=main)
    draw.ellipse([cx - 105, cy - 125, cx + 105, cy + 30], fill=light)
    _draw_eyes(draw, cx - 64, cx + 64, cy - 95, 20)
    # Curved beak
    draw.polygon([(cx - 32, cy - 68), (cx + 32, cy - 68), (cx, cy + 2)], fill=(244, 162, 56))


def _draw_guinea_pig(draw: ImageDraw.ImageDraw, W: int, H: int, main: tuple, dark: tuple, light: tuple, accent: tuple) -> None:
    cx, cy = W // 2, int(H * 0.54)
    # Plump body
    draw.ellipse([cx - 230, cy - 60, cx + 230, cy + 260], fill=main)
    draw.ellipse([cx + 10, cy - 45, cx + 215, cy + 190], fill=dark)
    draw.ellipse([cx - 175, cy + 55, cx + 115, cy + 245], fill=light)
    # Little floppy ears
    draw.ellipse([cx - 185, cy - 135, cx - 105, cy - 40], fill=dark)
    draw.ellipse([cx + 85, cy - 135, cx + 165, cy - 40], fill=dark)
    # Head face
    draw.ellipse([cx - 175, cy - 145, cx + 145, cy + 135], fill=main)
    draw.ellipse([cx - 115, cy - 20, cx + 45, cy + 120], fill=light)
    _draw_eyes(draw, cx - 96, cx + 36, cy - 45, 20)
    draw.ellipse([cx - 52, cy + 8, cx - 12, cy + 38], fill=(231, 111, 120))
    _draw_collar(draw, cx - 15, cy + 125, 130, accent)


def render_pet_portrait(
    dest_path: str | Path,
    species: str,
    color_name: str,
    variant_index: int = 0,
) -> None:
    """Render an anti-aliased 720x540 PNG pet portrait to disk."""
    W, H = 1440, 1080
    bg_top, bg_circle = _BG_PALETTES[variant_index % len(_BG_PALETTES)]
    main, dark, light = _resolve_coat(color_name, species)
    accents = [(231, 111, 81), (42, 157, 143), (38, 70, 83), (233, 196, 106)]
    accent = accents[variant_index % len(accents)]

    img = Image.new("RGB", (W, H), bg_top)
    draw = ImageDraw.Draw(img)

    # Soft studio backdrop circle + subtle paw watermarks
    draw.ellipse([W // 2 - 430, H // 2 - 420, W // 2 + 430, H // 2 + 440], fill=bg_circle)
    watermark_color = tuple(max(0, c - 14) for c in bg_top)
    _draw_paw_watermark(draw, 160, 165, 36, watermark_color)
    _draw_paw_watermark(draw, W - 165, 185, 32, watermark_color)
    _draw_paw_watermark(draw, 190, H - 150, 30, watermark_color)
    _draw_paw_watermark(draw, W - 175, H - 140, 38, watermark_color)

    if species == "Dog":
        _draw_dog(draw, W, H, main, dark, light, accent)
    elif species == "Cat":
        _draw_cat(draw, W, H, main, dark, light, accent)
    elif species == "Rabbit":
        _draw_rabbit(draw, W, H, main, dark, light, accent)
    elif species == "Bird":
        _draw_bird(draw, W, H, main, dark, light, accent)
    else:
        _draw_guinea_pig(draw, W, H, main, dark, light, accent)

    final_img = img.resize((720, 540), Image.Resampling.LANCZOS)
    os.makedirs(os.path.dirname(str(dest_path)), exist_ok=True)
    final_img.save(str(dest_path), format="PNG", optimize=True)


def ensure_default_species_portraits(static_dir: str | Path) -> None:
    """Create fallback species portraits for newly added pets without photo uploads."""
    pets_dir = Path(static_dir) / "img" / "pets"
    defaults = [
        ("default_dog.png", "Dog", "Golden", 0),
        ("default_cat.png", "Cat", "Ginger", 1),
        ("default_rabbit.png", "Rabbit", "Cream", 2),
        ("default_bird.png", "Bird", "Blue", 3),
        ("default_guinea_pig.png", "Guinea Pig", "Tricolor", 4),
    ]
    for filename, species, color, idx in defaults:
        target = pets_dir / filename
        if not target.exists():
            render_pet_portrait(target, species, color, idx)
