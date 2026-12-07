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
"""ZX-V, driven from the tests.

The interpreter for ZX-V is written in the machine's own BASIC, in zxv/, so
there is nothing to assemble: the listing is typed into the machine.  What
runs it is zxv-cli, the emulator without a window, which goes as fast as it
can, types a file in and stops after so many frames.  It has no keyboard and
no way to be asked anything while it runs, so a program here says what it
found by writing files on its card, a folder of ours.

zxv-cli and zxv-check go in tools/zxv/, as ZEsarUX goes in tools/.  zxv-check
reads a listing without the machine and says what will not parse.
"""

import os
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(ROOT, "tools", "zxv")
ZXV = os.path.join(ROOT, "zxv")

# Where page 0 of the video memory starts, which is the program's screen: four
# bits to a pixel, two pixels to a byte, the left one in the low half.  In
# mode 0 a row is 128 bytes, and the picture is the top 128 rows of them.
PAGE_0 = 0x2000_4000
ROW_BYTES = 128
PICTURE_ROWS = 128

FRAMES_A_SECOND = 60


def find(name):
    for candidate in (name, name + ".exe"):
        path = os.path.join(TOOLS, candidate)
        if os.path.isfile(path):
            return path
    return None


def available():
    return bool(find("zxv-cli") and find("zxv-check"))


def listing(*names, then="RUN"):
    """The files of zxv/ one after another, as one listing, and an order to
    type after them.  Each keeps line numbers of its own, so that they never
    meet."""
    parts = []
    for name in names:
        with open(os.path.join(ZXV, name), encoding="utf-8") as f:
            parts.append(f.read().rstrip("\n"))
    return "\n".join(parts + ([then] if then else [])) + "\n"


def check(text, where):
    """What zxv-check says of a listing, nothing if it reads."""
    path = os.path.join(where, "check.bas")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    done = subprocess.run([find("zxv-check"), path], capture_output=True,
                          text=True)
    return (done.stdout + done.stderr).strip()


def run(text, card, frames, screenshot=None):
    """Type a listing into the machine with `card` as its SD card and let
    it run for that many frames, which it does as fast as it can."""
    path = os.path.join(os.path.dirname(os.path.abspath(card)),
                        os.path.basename(card) + ".bas")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    order = [find("zxv-cli"), "--sd", card, "--paste", path,
             "--frames", str(frames)]
    if screenshot:
        order += ["--screenshot", screenshot]
    subprocess.run(order, check=True, capture_output=True, timeout=3600)


def type_in(card, typed, frames, screenshot=None, wav=None):
    r"""Start the machine with `card` as its SD card and type `typed` at it,
    as --type takes it: \n is the enter key.  With `wav`, what it sounds is
    recorded there, without the editor's click on every key typed."""
    order = [find("zxv-cli"), "--sd", card, "--type", typed,
             "--frames", str(frames)]
    if screenshot:
        order += ["--screenshot", screenshot]
    if wav:
        order += ["--wav", wav, "--no-click"]
    subprocess.run(order, check=True, capture_output=True, timeout=3600)


def page_colours(path, rows=PICTURE_ROWS):
    """A dump of page 0 as the colour of each pixel, row after row.  Black
    comes back as 8 when it was drawn bright, and as 0 when not: both are
    black, so both are given as 0."""
    with open(path, "rb") as f:
        data = f.read()
    out = []
    for byte in data[:rows * ROW_BYTES]:
        out += [byte & 15, byte >> 4]
    return [0 if colour == 8 else colour for colour in out]
