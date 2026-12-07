# ReGAC, tools for Graphic Adventure Creator adventures.
#
# Copyright (C) 2025 Cronomantic
#
# This program is free software: you can redistribute it and/or modify it
# under the terms of the GNU General Public License as published by the Free
# Software Foundation, either version 3 of the License, or (at your option)
# any later version.
#
# This program is distributed in the hope that it will be useful, but WITHOUT
# ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or
# FITNESS FOR A PARTICULAR PURPOSE.  See the GNU General Public License for
# more details.
#
# You should have received a copy of the GNU General Public License along with
# this program.  If not, see <https://www.gnu.org/licenses/>.
#
# The interpreters in z80/ are not part of this program and are given under
# the MIT licence instead: see z80/LICENSE.
#
"""The pictures, drawn in ZX-V's own BASIC.

zxv/picture.bas draws a picture with nothing but what the BASIC already has
-- PLOT, DRAW, POINT, PEEK and INVERSE -- and these hold it to reGAC's
renderer, pixel by pixel.  ZX-V gives every pixel a colour of its own, with
no clash, so the reference is the one with a colour to a pixel, as on the
Next: the same shapes as the Spectrum, and each pixel in the ink or the paper
that was in force when it was laid.

zxv/test_pictures.bas draws every picture of a graphics section loaded off
the card, and leaves on it the frames each took and a dump of the screen.
"""

import json
import os
import sys

try:
    import pytest
except ImportError:
    pytest = None

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import zxv  # noqa: E402
from regac.binary import Database  # noqa: E402
from regac.devices import SPECTRUM_PALETTE, PixelDevice  # noqa: E402
from regac.gfx import Renderer  # noqa: E402
from regac.viewer import read_adventure  # noqa: E402

FARO = os.path.join(ROOT, "ejemplo", "faro.gac")
ADVENTURES = ["Bangkok1", "Bangkok2", "megacorp1", "megacorp2", "quijote1",
              "quijote2", "vajillas1", "vajillas2"]
PROGRAM = ("test_pictures.bas", "picture.bas")

# Every order, and every way an order can go off the picture: what the
# original did there and what reGAC does instead is in doc/pendiente.md, «El
# dibujo, y el original como juez».  Numbered from 900 so as not to meet the
# lighthouse's own.
EVERY_CASE = {
    "900": [["BORDER", 2], ["PAPER", 6], ["INK", 2], ["BRIGHT", 1],
            ["RECT", 20, 60, 120, 160], ["ELLIPSE", 140, 70, 230, 150],
            ["FILL", 70, 100], ["INK", 4], ["FLASH", 1], ["SHADE", 180, 110],
            ["FLASH", 0], ["CALL", 901], ["PENS", 1, 2], ["BGFILL", 70, 100],
            ["PLOT", 250, 170]],
    "901": [["INK", 1], ["LINE", 0, 50, 255, 58], ["FILL", 10, 170],
            ["CALL", 902]],
    "902": [["BRIGHT", 0], ["PAPER", 1], ["INK", 9], ["LINE", 5, 120, 60, 125],
            ["PAPER", 8], ["INK", 8], ["SHADE", 30, 52]],
    # off the picture: a PLOT is passed over, a line or a box brought to the
    # edge, an ellipse flattened against it, a seed outside fills nothing
    "903": [["PLOT", 10, 30], ["PLOT", 10, 200], ["LINE", 128, 100, 300 & 255, 250],
            ["LINE", 128, 100, 0, 10], ["RECT", 200, 20, 250, 220],
            ["ELLIPSE", 128, 160, 200, 255], ["ELLIPSE", 40, 60, 90, 0],
            ["FILL", 128, 30], ["FILL", 128, 200], ["SHADE", 100, 110]],
    # a fill whose row ends where a byte does: the lit pixel to the left is
    # the top bit of its byte and the one to the right the second of the next.
    # Powers of two worked out as 2^i are not quite whole, and this row came
    # out a pixel short
    "915": [["RECT", 144, 100, 153, 110], ["FILL", 147, 105],
            ["RECT", 40, 60, 47, 70], ["SHADE", 43, 65]],
    # a CALL as deep as it goes, and one deeper, which draws nothing
    **{str(904 + n): [["PLOT", 4 * n, 100 + n], ["CALL", 905 + n]]
       for n in range(11)},
}

if pytest is not None:
    needs_tools = pytest.mark.skipif(
        not zxv.available(), reason="zxv-cli and zxv-check must be in tools/zxv/")
    is_slow = pytest.mark.skipif(
        not os.environ.get("REGAC_SLOW"),
        reason="set REGAC_SLOW=1: the 196 pictures take ten minutes")
else:

    def needs_tools(func):
        return func

    is_slow = needs_tools


def reference(gfx, picture):
    device = PixelDevice(256, 128, SPECTRUM_PALETTE, "zxv")
    Renderer(gfx, device).run(picture)
    return [0 if colour == 8 else colour for colour in device.colours]


def section(ddb, gfx):
    """The graphics section an adventure with these pictures is built with,
    for a Spectrum: nothing in front of a picture's orders."""
    return Database(dict(ddb, gfx=gfx), machine="spectrum48").graphics()


def drawn(gfx, ddb, card, frames):
    """Draw every picture in the machine; give back, for each, what it laid
    and how many frames it took."""
    os.makedirs(card, exist_ok=True)
    with open(os.path.join(card, "graficos.bin"), "wb") as f:
        f.write(section(ddb, gfx))
    zxv.run(zxv.listing(*PROGRAM), card, frames)
    assert os.path.exists(os.path.join(card, "fin.txt")), (
        "the program never got to the end: an error, or too few frames")
    taken = {}
    with open(os.path.join(card, "t.txt"), encoding="latin-1") as f:
        for line in f:
            if line.strip():
                picture, frames_taken = line.split()
                taken[picture] = int(frames_taken)
    return {picture: (zxv.page_colours(os.path.join(card, f"p{picture}.bin")),
                      taken[picture])
            for picture in taken}


def differences(gfx, found):
    out = {}
    for picture, (colours, _) in found.items():
        wrong = sum(1 for a, b in zip(reference(gfx, picture), colours) if a != b)
        if wrong:
            out[picture] = wrong
    return out


@needs_tools
def test_the_listing_reads(tmp_path):
    assert zxv.check(zxv.listing(*PROGRAM, then=None), str(tmp_path)) == ""


@needs_tools
def test_every_order_comes_out_as_the_reference(tmp_path):
    ddb = read_adventure(FARO, "spectrum")
    gfx = dict(ddb["gfx"], **EVERY_CASE)
    found = drawn(gfx, ddb, str(tmp_path / "card"), frames=6000)
    assert set(found) == set(gfx)
    assert differences(gfx, found) == {}


@needs_tools
@is_slow
def test_the_196_pictures_come_out_as_the_reference(tmp_path):
    wrong = {}
    for name in ADVENTURES:
        with open(os.path.join(ROOT, "snapshots", name + ".json"),
                  encoding="utf-8") as f:
            ddb = json.load(f)
        found = drawn(ddb["gfx"], ddb, str(tmp_path / name), frames=60000)
        assert len(found) == len(ddb["gfx"]), name
        for picture, count in differences(ddb["gfx"], found).items():
            wrong[f"{name} #{picture}"] = count
    assert wrong == {}
