#!/usr/bin/env python3
"""Builds the profile README: the two halves of the card in assets/ (light and dark) and README.md.

    python tools/build.py

The card is two 410 px tiles, a paper half and an ink half. They sit side by side on a desktop
profile and stack on a phone, so nothing depends on CSS that GitHub strips. Text is set in Inter
(the typeface Lary ships) and written into the SVGs as outlines, so it renders the same everywhere.
The font is read from the Lary repository and cached in tools/.cache/ (not committed).
Needs Python 3.9+, fontTools and brotli.
"""
from __future__ import annotations

import urllib.request
from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets"
CACHE = Path(__file__).resolve().parent / ".cache"
FONT = "https://raw.githubusercontent.com/Dev4YM/Lary/main/app/assets/fonts/inter/inter-latin.woff2"

# ── Content ─────────────────────────────────────────────────────────────────────────────────────
# The paper half says what I am; the ink half, in a smaller voice, what I build on the side.
# Under each, a short note. Lines break where written, and the build stops if one does not fit.

FRONT = dict(voice="title", statement=["Enterprise Engineer"],
             note=["HOLISTICAPPZ"])
BACK = dict(voice="aside", statement=["On the side, I build", "open-source software that", "runs on your own machine."],
            note=["Desktop apps, developer tools,", "self-hosted services."])

# ── Tokens (Lary's own: warm paper and ink) ─────────────────────────────────────────────────────

W, H = 410, 264      # one half: two fit a desktop profile, one fits a phone
PAD = 30             # content hugs the margins and leaves the middle quiet
NOTE_TONE = 0.7

THEMES = {
    "light": dict(paper="#f2f1ed", ink="#26251e", on_ink="#f2f1ed"),
    "dark": dict(paper="#e0ded6", ink="#26251e", on_ink="#e0ded6"),
}


# ── Type ────────────────────────────────────────────────────────────────────────────────────────

def num(v: float) -> str:
    return f"{v:.2f}".rstrip("0").rstrip(".")


class Cut:
    """One static cut of the variable font (a weight at an optical size)."""

    def __init__(self, font: TTFont):
        self.upm = font["head"].unitsPerEm
        self.cmap = font.getBestCmap()
        self.glyphs = font.getGlyphSet()
        self.adv = font["hmtx"].metrics
        self.lookups = self._kerning(font)

    @staticmethod
    def _kerning(font: TTFont):
        if "GPOS" not in font:
            return []
        table = font["GPOS"].table
        wanted = sorted({i for fr in table.FeatureList.FeatureRecord if fr.FeatureTag == "kern"
                         for i in fr.Feature.LookupListIndex})
        out = []
        for i in wanted:
            subs = []
            for st in table.LookupList.Lookup[i].SubTable:
                st = getattr(st, "ExtSubTable", st)
                if st.LookupType != 2:
                    continue
                cov = {g: k for k, g in enumerate(st.Coverage.glyphs)}
                if st.Format == 1:
                    pairs = [{r.SecondGlyph: (getattr(r.Value1, "XAdvance", 0) or 0)
                              for r in ps.PairValueRecord} for ps in st.PairSet]
                    subs.append((1, cov, pairs, None, None))
                else:
                    rows = [[(getattr(c.Value1, "XAdvance", 0) or 0) for c in r.Class2Record]
                            for r in st.Class1Record]
                    subs.append((2, cov, rows, st.ClassDef1.classDefs, st.ClassDef2.classDefs))
            out.append(subs)
        return out

    def kern(self, a: str, b: str) -> int:
        total = 0
        for subs in self.lookups:
            for fmt, cov, data, c1, c2 in subs:
                if a not in cov:
                    continue
                if fmt == 1:
                    if b in data[cov[a]]:
                        total += data[cov[a]][b]
                        break
                else:
                    total += data[c1.get(a, 0)][c2.get(b, 0)]
                    break
        return total


class Style:
    def __init__(self, size: float, wght: int, track: float, lh: float):
        self.size, self.wght, self.track, self.lh = size, wght, track, lh
        self.opsz = int(min(32, max(14, round(size))))


VOICES = {"title": Style(36, 600, -0.026, 42), "aside": Style(23, 500, -0.016, 30)}
T_NOTE = Style(15, 400, 0, 22)

_cuts: dict[tuple[int, int], Cut] = {}


def cut_for(st: Style) -> Cut:
    key = (st.wght, st.opsz)
    if key not in _cuts:
        path = CACHE / "inter.woff2"
        if not path.exists():
            CACHE.mkdir(parents=True, exist_ok=True)
            with urllib.request.urlopen(FONT) as r:
                path.write_bytes(r.read())
        _cuts[key] = Cut(instancer.instantiateVariableFont(TTFont(path), {"wght": st.wght, "opsz": st.opsz}))
    return _cuts[key]


class Tile:
    """One half of the card. Each glyph outline is defined once and placed with <use>."""

    def __init__(self, fill: str):
        self.ids: dict[tuple, str] = {}
        self.defs: list[str] = []
        self.body = [f'<rect width="{W}" height="{H}" fill="{fill}"/>']

    def text(self, x: float, y: float, s: str, st: Style, fill: str, op: float = 1.0) -> float:
        """Sets one line with its baseline starting at (x, y). Returns its width."""
        cut = cut_for(st)
        k = st.size / cut.upm
        names = []
        for ch in s:
            if ord(ch) not in cut.cmap:
                raise ValueError(f"Inter (latin) has no glyph for {ch!r} in {s!r}")
            names.append(cut.cmap[ord(ch)])
        uses, x0 = [], x
        for i, g in enumerate(names):
            if g != "space":
                key = (st.wght, st.opsz, st.size, g)
                if key not in self.ids:
                    pen = SVGPathPen(cut.glyphs, ntos=num)
                    cut.glyphs[g].draw(TransformPen(pen, (k, 0, 0, -k, 0, 0)))
                    self.ids[key] = f"g{len(self.ids)}"
                    self.defs.append(f'<path id="{self.ids[key]}" d="{pen.getCommands()}"/>')
                uses.append(f'<use href="#{self.ids[key]}" x="{num(x)}"/>')
            x += cut.adv[g][0] * k + st.track * st.size
            if i + 1 < len(names):
                x += cut.kern(g, names[i + 1]) * k
        if x - x0 > W - 2 * PAD:
            raise ValueError(f"{s!r} is {x - x0:.0f} px wide; a line has {W - 2 * PAD} px")
        self.body.append(f'<g transform="translate(0 {num(y)})" fill="{fill}"'
                         + (f' fill-opacity="{op}"' if op < 1 else "") + ">" + "".join(uses) + "</g>")
        return x - x0

    def svg(self) -> str:
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">'
                f'<defs>{"".join(self.defs)}</defs>{"".join(self.body)}</svg>\n')


# ── The card ────────────────────────────────────────────────────────────────────────────────────

def half(side: dict, ground: str, ink: str) -> str:
    tile = Tile(ground)
    voice = VOICES[side["voice"]]
    cap = 0.727 * voice.size                           # Inter's cap height: the first line starts PAD from the top
    for i, line in enumerate(side["statement"]):
        tile.text(PAD, PAD + cap + i * voice.lh, line, voice, ink)
    last = H - PAD - 1                                 # the note sits on the bottom margin
    for i, line in enumerate(side["note"]):
        tile.text(PAD, last - (len(side["note"]) - 1 - i) * T_NOTE.lh, line, T_NOTE, ink, NOTE_TONE)
    return tile.svg()


def build() -> None:
    OUT.mkdir(exist_ok=True)
    for old in OUT.glob("*.svg"):
        old.unlink()
    for theme, t in THEMES.items():
        sfx = "" if theme == "light" else "-dark"
        (OUT / f"front{sfx}.svg").write_text(half(FRONT, t["paper"], t["ink"]), encoding="utf-8", newline="\n")
        (OUT / f"back{sfx}.svg").write_text(half(BACK, t["ink"], t["on_ink"]), encoding="utf-8", newline="\n")


def readme() -> str:
    def picture(name: str, side: dict) -> str:
        alt = " ".join(side["statement"]).rstrip(".") + ". " + " ".join(side["note"])
        return (f'<picture><source media="(prefers-color-scheme: dark)" srcset="assets/{name}-dark.svg">'
                f'<img src="assets/{name}.svg" width="{W}" align="top" alt="{alt}"></picture>')

    # No whitespace may sit between the two halves (it would open a gap), so the line break hides in a comment.
    return ("<!-- Generated by tools/build.py: edit the content there, then run it again. -->\n\n"
            '<p align="center">' + picture("front", FRONT) + "<!--\n-->" + picture("back", BACK) + "</p>\n")


if __name__ == "__main__":
    build()
    (ROOT / "README.md").write_text(readme(), encoding="utf-8", newline="\n")
    files = sorted(OUT.glob("*.svg"))
    print(f"{len(files)} tiles, {sum(f.stat().st_size for f in files) / 1024:.0f} KB, README.md written")
