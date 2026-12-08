"""Identidad de marca + familias visuales. La marca (logo, amarillo, tipografia Inter)
se mantiene; cada familia cambia fondo, composicion, acentos y ritmo."""
from dataclasses import dataclass, field

import os
# Tipografias incluidas en el repositorio (SIL Open Font License): Inter y JetBrains Mono
FONT_DIR = MONO_DIR = os.path.join(os.path.dirname(__file__), "..", "assets", "fonts")
FONTS = {
    "black": f"{FONT_DIR}/InterDisplay-Black.otf",
    "xbold": f"{FONT_DIR}/InterDisplay-ExtraBold.otf",
    "bold": f"{FONT_DIR}/InterDisplay-Bold.otf",
    "semi": f"{FONT_DIR}/Inter-SemiBold.otf",
    "regular": f"{FONT_DIR}/Inter-Medium.otf",
    "mono": f"{MONO_DIR}/JetBrainsMono-Bold.ttf",
}

BRAND = {
    "name": "ACERTIJO EXPRESS",   # nombre del canal
    "yellow": (255, 197, 49),
    "ink": (14, 16, 24),
    "white": (246, 244, 238),
    "red": (235, 72, 72),
    "green": (64, 205, 130),
}


@dataclass
class Family:
    key: str
    bg_top: tuple
    bg_bottom: tuple
    accent: tuple
    accent2: tuple
    card: tuple
    card_text: tuple
    text: tuple
    heading_font: str
    body_font: str
    pattern: str            # spotlight | grid | chalk
    suspect_colors: list = field(default_factory=list)


FAMILIES = {
    "expediente": Family(
        key="expediente", bg_top=(20, 24, 38), bg_bottom=(8, 9, 15),
        accent=BRAND["yellow"], accent2=(222, 92, 70), card=(239, 228, 200),
        card_text=(36, 30, 22), text=BRAND["white"], heading_font=FONTS["black"],
        body_font=FONTS["semi"], pattern="spotlight",
        suspect_colors=[(98, 160, 234), (232, 122, 92), (120, 200, 140), (196, 140, 230)]),
    "arcade": Family(
        key="arcade", bg_top=(38, 14, 72), bg_bottom=(10, 6, 28),
        accent=(54, 230, 255), accent2=(255, 64, 160), card=(28, 18, 60),
        card_text=BRAND["white"], text=BRAND["white"], heading_font=FONTS["black"],
        body_font=FONTS["semi"], pattern="grid",
        suspect_colors=[(54, 230, 255), (255, 64, 160), (255, 197, 49), (120, 255, 150)]),
    "fiesta": Family(
        key="fiesta", bg_top=(255, 70, 120), bg_bottom=(255, 150, 40),
        accent=BRAND["yellow"], accent2=(40, 210, 255), card=(255, 255, 255),
        card_text=(30, 20, 60), text=BRAND["white"], heading_font=FONTS["black"],
        body_font=FONTS["xbold"], pattern="confetti",
        suspect_colors=[(40, 210, 255), (120, 60, 220), (255, 197, 49), (80, 220, 120)]),
    "pizarra": Family(
        key="pizarra", bg_top=(26, 48, 44), bg_bottom=(14, 28, 26),
        accent=BRAND["yellow"], accent2=(140, 220, 255), card=(240, 240, 232),
        card_text=(22, 34, 32), text=(236, 240, 230), heading_font=FONTS["xbold"],
        body_font=FONTS["regular"], pattern="chalk",
        suspect_colors=[(255, 160, 120), (140, 220, 255), (255, 230, 120), (190, 160, 255)]),
}
