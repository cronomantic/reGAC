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
"""regac draw: a picture looked at while it is being written.

What matters most is that what it shows is the picture: walked to the end an
order at a time, or back and forth, it has to come out exactly as the
renderer draws it whole, on every machine, because the renderer is what the
interpreters are held to.  Then that it follows the source when it is saved,
and keeps the last good picture when the source does not read.  And the
window itself is run, with no screen, on keys handed to it.
"""

import json
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from regac.devices import device_for  # noqa: E402
from regac.gfx import Renderer  # noqa: E402
from regac.viewer import (AMSTRAD_MACHINES, SPECTRUM_MACHINES, Layout,  # noqa: E402
                          Steps, View, Viewer, button_groups, machines_for,
                          read_adventure, size_for, steps_of)

FARO = os.path.join(ROOT, "ejemplo", "faro.gac")
# Every order there is, the three fills among them, which the lighthouse of
# the example has one of: a walk that skipped fills passed with it alone.
EVERY_ORDER = {"gfx": {
    "1": [["BORDER", 1], ["PAPER", 6], ["INK", 2], ["BRIGHT", 1],
          ["RECT", 20, 60, 120, 160], ["ELLIPSE", 140, 70, 230, 150],
          ["FILL", 70, 100], ["INK", 4], ["FLASH", 1], ["SHADE", 180, 110],
          ["FLASH", 0], ["CALL", 2], ["PENS", 1, 2], ["BGFILL", 70, 100],
          ["PLOT", 250, 170]],
    "2": [["INK", 1], ["LINE", 0, 50, 255, 58], ["FILL", 10, 170]],
}}


def whole(ddb, picture, machine):
    device = device_for(machine, ddb["gfx"], picture, ddb)
    return Renderer(ddb["gfx"], device).run(int(picture)).to_rgb()


def test_walked_to_the_end_it_is_the_picture_on_every_machine():
    for machine in SPECTRUM_MACHINES:
        for ddb in (read_adventure(FARO, machine), EVERY_ORDER):
            for picture in ddb["gfx"]:
                steps = Steps(ddb, picture, machine)
                for count in range(len(steps.steps) + 1):
                    steps.go(count)
                assert steps.rgb() == whole(ddb, picture, machine), (
                    f"#{picture} on {machine} walked an order at a time is "
                    f"not the picture")


def test_back_and_forth_it_is_still_the_picture():
    ddb, picture = EVERY_ORDER, "1"
    steps = Steps(ddb, picture, "cpc")
    end = len(steps.steps)
    for count in (end, 3, end - 1, 0, end, 5, end):
        steps.go(count)
    assert steps.count == end
    assert steps.rgb() == whole(ddb, picture, "cpc")


def test_a_call_is_opened_where_it_stands():
    gfx = {"1": [["INK", 2], ["CALL", 2], ["PLOT", 5, 60]],
           "2": [["LINE", 0, 50, 10, 50], ["CALL", 3]],
           "3": [["PLOT", 1, 51]]}
    walked = [(depth, picture, number, order[0])
              for depth, picture, number, order in steps_of(gfx, 1)]
    assert walked == [(0, 1, 1, "INK"), (0, 1, 2, "CALL"),
                      (1, 2, 1, "LINE"), (1, 2, 2, "CALL"),
                      (2, 3, 1, "PLOT"), (0, 1, 3, "PLOT")]


def test_a_call_too_deep_is_not_walked_because_it_is_not_drawn():
    gfx = {"1": [["CALL", 1], ["PLOT", 5, 60]]}
    deepest = max(depth for depth, *_ in steps_of(gfx, 1))
    assert deepest == Renderer.MAX_DEPTH


def test_the_last_order_says_what_it_laid():
    ddb = {"gfx": {"1": [["LINE", 10, 100, 19, 100]]}}
    steps = Steps(ddb, 1, "next")
    steps.go(1)
    assert steps.laid() == {(x, 175 - 100) for x in range(10, 20)}
    steps.go(0)
    assert steps.laid() == set()


def test_the_pointer_is_in_the_coordinates_the_orders_are_written_in():
    view, place = View(), (0, 0, 768, 384)
    assert view.to_picture((0, 0), place) == (0, 175)
    assert view.to_picture((767, 383), place) == (255, 48)
    assert view.to_picture((384, 192), place) == (128, 111)
    assert view.to_picture((768, 10), place) is None
    # and with the picture further in, as it is under the buttons
    assert view.to_picture((110, 60), (100, 50, 768, 384)) == (3, 172)


def test_closer_the_point_under_the_pointer_stays_there():
    view, place, pos = View(), (0, 0, 768, 384), (600, 100)
    before = view.to_picture(pos, place)
    view.closer(1, view.under(pos, place))
    assert view.zoom == 2 and view.to_picture(pos, place) == before
    view.closer(2, view.under(pos, place))
    assert view.zoom == 4 and view.to_picture(pos, place) == before
    # where a point is drawn is where it is pointed at
    assert view.to_picture(view.to_screen(before, place), place) == before


def test_nothing_but_the_picture_is_seen():
    view = View()
    view.zoom_to(4, (256, 128))         # its corner: it stays in the corner
    assert (view.left, view.top) == (192, 96)
    view.drag(1000, 1000)
    assert (view.left, view.top) == (0, 0)
    view.closer(-10)
    assert view.zoom == 1 and (view.left, view.top) == (0, 0)


def test_the_picture_grows_with_the_window_in_whole_pixels():
    groups, line = button_groups(None), 20

    def laid(size):
        return Layout(size, groups, lambda b: b[1], lambda t: 8 * len(t), line)

    wide, high = size_for(3, groups, lambda b: b[1], lambda t: 8 * len(t), line)
    at_three = laid((wide, high))
    assert at_three.scale == 3 and at_three.picture[2:] == (768, 384)
    for button, (x, y, w, h) in at_three.buttons:
        assert x + w <= wide, f"{button[0]} is off the window"
    assert laid((wide + 500, high + 300)).scale == 4
    assert laid((wide - 20, high)).scale == 2
    assert 0 < laid((400, 300)).scale < 1, "a small window has none"
    # the list beside it, and nothing over anything
    x, y, w, h = at_three.picture
    assert x + w <= at_three.list[0] and y + h <= at_three.said[1]


def test_an_amstrad_adventure_is_drawn_only_where_its_rules_are():
    assert machines_for({"model": "CPC"}) == AMSTRAD_MACHINES
    assert machines_for({}) == SPECTRUM_MACHINES


def test_it_follows_the_source_and_keeps_the_last_picture_that_read(tmp_path):
    folder = str(tmp_path)
    for name in os.listdir(os.path.dirname(FARO)):
        path = os.path.join(os.path.dirname(FARO), name)
        if os.path.isfile(path):
            shutil.copy(path, folder)
    source = os.path.join(folder, "faro.gac")
    viewer = Viewer(source)
    before = len(viewer.steps.steps)
    with open(source, encoding="utf-8") as f:
        text = f.read()
    picture = viewer.picture
    marker = f"#{picture}\n"
    assert marker in text, "the picture is not where this test looks for it"

    def saved(text, stamp):
        with open(source, "w", encoding="utf-8") as f:
            f.write(text)
        os.utime(source, ns=(stamp, stamp))

    saved(text.replace(marker, marker + "  PLOT 1 60\n", 1), 10**18)
    assert viewer.changed()
    assert len(viewer.steps.steps) == before + 1 and viewer.error is None
    drawn = viewer.steps.rgb()

    saved(text.replace(marker, marker + "  PLOT 1\n", 1), 2 * 10**18)
    assert viewer.changed()
    assert viewer.error, "a source that does not read said nothing"
    assert viewer.steps.rgb() == drawn, "the last good picture went"
    assert not viewer.changed(), "it read a file nobody had saved again"


def test_the_window_runs_on_the_keys_it_is_given(monkeypatch):
    os.environ["SDL_VIDEODRIVER"] = "dummy"
    import pygame

    from regac import viewer

    def key(name, mod=0):
        return pygame.event.Event(pygame.KEYDOWN, key=name, mod=mod)

    handed = iter([
        [key(pygame.K_HOME)], [key(pygame.K_RIGHT)],
        [key(pygame.K_RIGHT, pygame.KMOD_SHIFT)], [key(pygame.K_LEFT)],
        [pygame.event.Event(pygame.MOUSEMOTION, pos=(300, 100))],
        [key(pygame.K_m)], [key(pygame.K_h)], [key(pygame.K_PAGEDOWN)],
        [key(pygame.K_END)], [pygame.event.Event(pygame.QUIT)],
    ])
    monkeypatch.setattr(pygame.event, "get", lambda: next(handed))
    viewer.run(FARO)                    # and it returns: QUIT was handed


def test_a_json_reads_as_well(tmp_path):
    ddb = read_adventure(FARO, "spectrum")
    path = str(tmp_path / "faro.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(ddb, f)
    assert read_adventure(path, "spectrum")["gfx"] == ddb["gfx"]


# -- the border ------------------------------------------------------------------

def test_the_border_is_what_each_machine_shows():
    """Where BORDER is one of the Spectrum's colours each machine shows the
    one its interpreter writes: the colour itself on the Spectrum and the
    Next, the MSX's nearest -- the same table as z80/msx/screen.asm -- and
    on the CPC the pen that colour came to.  The PC and the PCW do nothing
    with it: the PC's border is the picture's background and the PCW has
    none, so round the picture is dark."""
    from regac.devices import MSX1_PALETTE, SPECTRUM_PALETTE, rgb

    gfx = {"1": [["PAPER", 6], ["BORDER", 2], ["INK", 1],
                 ["RECT", 20, 60, 120, 160], ["FILL", 70, 100]]}
    ddb = {"gfx": gfx}
    seen = {}
    for machine in SPECTRUM_MACHINES:
        steps = Steps(ddb, "1", machine)
        steps.go(1)
        before = steps.border()
        steps.go(len(steps.steps))
        seen[machine] = (before, steps.border(), steps.device)
    assert seen["spectrum"][:2] == (rgb(SPECTRUM_PALETTE[0]),
                                   rgb(SPECTRUM_PALETTE[2]))
    assert seen["next"][1] == rgb(SPECTRUM_PALETTE[2])
    msx_colours = (1, 4, 6, 13, 2, 7, 10, 14)       # z80/msx/screen.asm
    assert seen["msx"][:2] == (rgb(MSX1_PALETTE[msx_colours[0]]),
                               rgb(MSX1_PALETTE[msx_colours[2]]))
    cpc = seen["cpc"][2]
    assert seen["cpc"][1] == rgb(cpc.palette[cpc.map[2]])
    for machine in ("pcw", "cga"):
        before, after, device = seen[machine]
        assert before == after == rgb(device.palette[0]), machine
    assert seen["pcw"][1] == (0, 0, 0)


def test_an_amstrad_border_wears_the_ink_of_its_pen():
    """On an Amstrad's adventure BORDER names a pen, and the border wears its
    ink -- the second of the pair, which the machine shows first; a picture
    starts it at pen nought, the first pair, as the original does at $0538.
    On the PC, still the background."""
    from regac.devices import CPC_HARDWARE_PALETTE, border_colour, rgb

    ddb = {"model": "CPC",
           "gfx": {"1": [["BORDER", 2], ["PLOT", 5, 60]]},
           "gfx_inks": {"1": [0, 3, 0, 24, 0, 6, 0, 13]}}
    for machine in ("cpc", "next"):
        steps = Steps(ddb, "1", machine)
        assert steps.border() == rgb(CPC_HARDWARE_PALETTE[3]), machine
        steps.go(1)
        assert steps.border() == rgb(CPC_HARDWARE_PALETTE[6]), machine
    steps = Steps(ddb, "1", "cga")
    steps.go(1)
    assert steps.border() == rgb(steps.device.palette[0])
    assert border_colour(steps.device) == steps.border()


def test_the_window_paints_the_border_round_the_picture(monkeypatch, tmp_path):
    os.environ["SDL_VIDEODRIVER"] = "dummy"
    import pygame

    from regac import viewer
    from regac.devices import SPECTRUM_PALETTE, rgb

    source = tmp_path / "b.gac"
    source.write_text("/GFX\n#1\n  BORDER 2\n  PLOT 5 60\n", encoding="utf-8")
    screens = []
    flip = pygame.display.flip

    def kept():
        flip()
        screens.append(pygame.display.get_surface().copy())

    monkeypatch.setattr(pygame.display, "flip", kept)
    key = lambda name: pygame.event.Event(pygame.KEYDOWN, key=name, mod=0)  # noqa: E731
    handed = iter([[], [key(pygame.K_HOME)], [key(pygame.K_q)]])
    monkeypatch.setattr(pygame.event, "get", lambda: next(handed))
    window = viewer.Window(str(source), 1, "spectrum", scale=2)
    window.run()
    whole, start = screens[0], screens[-1]
    frame, picture = window.layout.frame, window.layout.picture
    corner, inside = (frame[0] + 3, frame[1] + 3), (picture[0] + 3, picture[1] + 3)
    assert tuple(whole.get_at(corner))[:3] == rgb(SPECTRUM_PALETTE[2])
    assert tuple(start.get_at(corner))[:3] == rgb(SPECTRUM_PALETTE[0])
    assert tuple(whole.get_at(inside))[:3] == rgb(SPECTRUM_PALETTE[7])
