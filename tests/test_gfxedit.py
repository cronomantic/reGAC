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
"""regac draw as an editor: what is drawn goes into the source.

Decided by the user: the same window as the viewer; a new order goes after
the one the cursor is on; the points of an order can be dragged, and the
numbers of its line are written again.  What is looked at here is the file:
the window shows what the source says, so the source is what has to be
right.
"""

import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from regac.gfxedit import Picture, moved, points_of  # noqa: E402
from regac.viewer import SELECT, Viewer  # noqa: E402

EXAMPLE = os.path.join(ROOT, "ejemplo")


def a_copy(tmp_path):
    """The example, somewhere it can be written into."""
    for name in os.listdir(EXAMPLE):
        path = os.path.join(EXAMPLE, name)
        if os.path.isfile(path):
            shutil.copy(path, tmp_path)
    return str(tmp_path / "faro.gac")


def lines_of(where):
    """The lines of a file, or of what a viewer draws: that is kept until it
    is saved, and the file is what it was."""
    if isinstance(where, Viewer):
        return where.text.splitlines()
    with open(where, encoding="utf-8", newline="") as f:
        return f.read().splitlines()


def the_picture(where, number):
    """The lines of a picture's entry, the header first, in a file or in
    what a viewer draws."""
    lines = lines_of(where)
    at = lines.index(f"#{number}")
    out = [lines[at]]
    for line in lines[at + 1:]:
        if line.strip().startswith("#") or line.strip().startswith("/"):
            break
        out.append(line)
    return [line for line in out if line.strip()]


# -- the lines of the source ---------------------------------------------------

SOURCE = "/GFX\n#1\n  INK 0            ; the ink\n  LINE 1 60 9 60\n\n#2\n  PLOT 5 60\n"


def written(tmp_path, text, name="p.gac"):
    path = tmp_path / name
    path.write_bytes(text.encode("utf-8"))
    return str(path)


def test_a_line_goes_in_with_the_indent_of_its_neighbours(tmp_path):
    picture = Picture(written(tmp_path, SOURCE), 1)
    assert picture.why_not is None
    assert picture.inserted(1, "PLOT 3 70").splitlines()[1:5] == [
        "#1", "  INK 0            ; the ink", "  PLOT 3 70", "  LINE 1 60 9 60"]
    assert picture.inserted(0, "PAPER 5").splitlines()[1:3] == ["#1", "  PAPER 5"]


def test_a_line_rewritten_keeps_its_comment(tmp_path):
    picture = Picture(written(tmp_path, SOURCE), 1)
    assert picture.rewritten(0, "INK 2").splitlines()[2] == (
        "  INK 2            ; the ink")


def test_a_line_taken_out(tmp_path):
    picture = Picture(written(tmp_path, SOURCE), 1)
    assert "LINE" not in picture.deleted(1)


def test_the_ends_of_line_are_the_files(tmp_path):
    path = written(tmp_path, SOURCE.replace("\n", "\r\n"))
    text = Picture(path, 1).inserted(2, "PLOT 1 50")
    assert "\r\n  PLOT 1 50\r\n" in text and "\n" not in text.replace("\r\n", "")


def test_where_it_does_not_write(tmp_path):
    assert Picture(written(tmp_path, "{}", "a.json"), 1).why_not
    kept = SOURCE.replace("  LINE 1 60 9 60\n",
                          ".if cpc\n  LINE 1 60 9 60\n.end\n")
    assert ".if" in Picture(written(tmp_path, kept), 1, "cpc").why_not
    written(tmp_path, "#1\n  PLOT 1 60\n", "otro.gac")
    path = written(tmp_path, '/GFX\n.include "otro.gac"\n')
    assert "otro.gac" in Picture(path, 1).why_not
    assert Picture(written(tmp_path, SOURCE), 9).why_not


def test_the_points_of_an_order():
    assert points_of(["LINE", 1, 2, 3, 4]) == [(1, 2), (3, 4)]
    assert points_of(["ELLIPSE", 10, 60, 20, 70]) == [(10, 60), (20, 70)]
    assert points_of(["INK", 3]) == []
    assert moved(["RECT", 1, 50, 9, 60], 1, (20, 70)) == ["RECT", 1, 50, 20, 70]


# -- drawing in the viewer -------------------------------------------------------

def test_a_line_drawn_goes_after_the_order_at_the_cursor(tmp_path):
    """With the cursor inside the horizon picture 1 calls, the line goes after
    the CALL, in picture 1: it is the picture being drawn."""
    path = a_copy(tmp_path)
    viewer = Viewer(path, 1, "spectrum")
    viewer.first()
    viewer.step(3)                          # CALL 10, and two of its orders
    assert viewer.steps.steps[viewer.steps.count - 1][0] == 1
    viewer.choose("LINE")
    viewer.press((10, 60))
    viewer.press((20, 70))
    assert the_picture(viewer, 1)[1:3] == ["  CALL 10", "  LINE 10 60 20 70"]
    depth, picture, number, order = viewer.steps.steps[viewer.steps.count - 1]
    assert (depth, picture, order) == (0, 1, ["LINE", 10, 60, 20, 70]), (
        "the cursor is not on what was drawn")
    assert viewer.error is None


def test_a_fill_at_the_end_is_the_last_order(tmp_path):
    path = a_copy(tmp_path)
    viewer = Viewer(path, 1, "spectrum")
    viewer.choose("FILL")
    viewer.press((30, 150))
    assert the_picture(viewer, 1)[-1] == "  FILL 30 150"
    assert viewer.steps.count == len(viewer.steps.steps)


def test_a_point_dragged_rewrites_its_line(tmp_path):
    path = a_copy(tmp_path)
    viewer = Viewer(path, 1, "spectrum")
    assert viewer.tool == SELECT
    viewer.press((71, 101))                 # near PLOT 72 100, the last
    assert viewer.dragging is not None
    viewer.release((80, 90))
    assert the_picture(viewer, 1)[-1] == "  PLOT 80 90"


def test_the_orders_of_a_picture_called_are_not_handles(tmp_path):
    viewer = Viewer(a_copy(tmp_path), 1, "spectrum")
    own = {step for step, _, _ in viewer.handles()}
    assert all(viewer.steps.steps[step][0] == 0 for step in own)
    # the horizon's line, which picture 10 draws, is not one of them
    assert viewer.handle_at((0, 96)) is None


def test_an_order_taken_out_and_taken_back(tmp_path):
    path = a_copy(tmp_path)
    viewer = Viewer(path, 1, "spectrum")
    was = viewer.text
    viewer.delete()
    assert "  PLOT 72 100" not in the_picture(viewer, 1)
    assert viewer.steps.steps[viewer.steps.count - 1][3] == ["PLOT", 56, 104]
    viewer.add("INK 2")
    viewer.take_back()
    viewer.take_back()
    assert viewer.text == was and not viewer.unsaved()


# -- saving and loading --------------------------------------------------------
#
# Decided by the user: what is drawn goes into the file only when it is saved,
# and loading reads the file again and lets go of the rest.  Closing, or
# loading, with something not saved is asked twice; and the file changed by
# somebody else meanwhile is not read over what is drawn, only said.

def test_nothing_goes_into_the_file_until_it_is_saved(tmp_path):
    path = a_copy(tmp_path)
    before = lines_of(path)
    viewer = Viewer(path, 1, "spectrum")
    viewer.add("INK 2")
    assert lines_of(path) == before and viewer.unsaved()
    assert the_picture(viewer, 1)[-1] == "  INK 2"
    viewer.save()
    assert the_picture(path, 1)[-1] == "  INK 2" and not viewer.unsaved()
    assert not viewer.changed(), "it took its own save for somebody else's"


def test_loading_lets_go_of_what_was_not_saved_when_asked_twice(tmp_path):
    path = a_copy(tmp_path)
    viewer = Viewer(path, 1, "spectrum")
    viewer.add("INK 2")
    viewer.load_asked()
    assert viewer.error and viewer.unsaved(), "it let go at the first ask"
    viewer.load_asked()
    assert not viewer.unsaved() and viewer.error is None
    assert "  INK 2" not in the_picture(viewer, 1)
    assert not viewer.taken_back, "what was let go of could be taken back"


def test_closing_with_something_not_saved_is_asked_twice(tmp_path):
    viewer = Viewer(a_copy(tmp_path), 1, "spectrum")
    assert viewer.leaving()
    viewer.add("INK 2")
    assert not viewer.leaving() and viewer.error
    assert viewer.leaving()


def test_somebody_elses_change_is_not_read_over_what_is_drawn(tmp_path):
    path = a_copy(tmp_path)
    viewer = Viewer(path, 1, "spectrum")
    viewer.add("INK 2")
    with open(path, "a", encoding="utf-8") as f:
        f.write("; somebody else\n")
    os.utime(path, ns=(1, 1))           # however fast the clock is
    assert viewer.changed() and viewer.outside
    assert the_picture(viewer, 1)[-1] == "  INK 2", "what was drawn went"
    viewer.save()                       # said first, and nothing written
    assert viewer.error and "somebody else" in "\n".join(lines_of(path))
    viewer.save()
    assert the_picture(path, 1)[-1] == "  INK 2" and not viewer.outside


def test_somebody_elses_change_is_read_when_nothing_is_drawn(tmp_path):
    path = a_copy(tmp_path)
    viewer = Viewer(path, 1, "spectrum")
    with open(path, "a", encoding="utf-8") as f:
        f.write("; somebody else\n")
    os.utime(path, ns=(1, 1))
    assert viewer.changed() and not viewer.outside
    assert viewer.text.rstrip().endswith("; somebody else")


def test_an_order_of_a_picture_called_is_not_taken_out_here(tmp_path):
    path = a_copy(tmp_path)
    viewer = Viewer(path, 1, "spectrum")
    viewer.first()
    viewer.step(3)
    before = lines_of(viewer)
    viewer.delete()
    assert viewer.error and lines_of(viewer) == before


def test_snapping_to_the_cells():
    viewer = Viewer.__new__(Viewer)
    viewer.snap = True
    assert viewer.snapped((13, 101)) == (16, 103)
    assert viewer.snapped((255, 48)) == (255, 48)      # the edges hold
    viewer.snap = False
    assert viewer.snapped((13, 101)) == (13, 101)


def test_a_line_is_drawn_dragged_or_clicked_twice(tmp_path):
    path = a_copy(tmp_path)
    viewer = Viewer(path, 1, "spectrum")
    viewer.choose("LINE")
    viewer.press((10, 60))
    viewer.release((30, 70))                # dragged
    assert the_picture(viewer, 1)[-1] == "  LINE 10 60 30 70"
    viewer.press((40, 60))
    viewer.release((40, 60))                # let go where it went down
    assert viewer.pending == (40, 60), "it did not wait for the other end"
    viewer.press((50, 80))
    viewer.release((50, 80))
    assert the_picture(viewer, 1)[-1] == "  LINE 40 60 50 80"
    assert viewer.pending is None


def test_an_order_written_again_by_hand(tmp_path):
    path = a_copy(tmp_path)
    viewer = Viewer(path, 1, "spectrum")
    last = viewer.steps.count - 1
    viewer.rewrite(last, "PLOT 1 100")
    assert the_picture(viewer, 1)[-1] == "  PLOT 1 100"
    assert viewer.steps.count == last + 1, "the cursor went somewhere else"
    viewer.first()
    viewer.step(3)                          # in the picture it calls
    before = lines_of(viewer)
    viewer.rewrite(2, "INK 1")
    assert viewer.error and lines_of(viewer) == before


def run_window(path, monkeypatch, lots):
    """The window on picture 1, handed what `lots` yields, a lot of events
    at a time, and ctrl-s and q after: what it drew is in the file.  `lots` is given the window and asked for each
    lot only once the one before is done, so it can ask where things are
    as the window has them."""
    import itertools

    os.environ["SDL_VIDEODRIVER"] = "dummy"
    import pygame

    from regac import viewer

    window = viewer.Window(path, 1, "spectrum", scale=3)
    handed = itertools.chain(
        [[]], lots(window, pygame),
        [[pygame.event.Event(pygame.KEYDOWN, key=pygame.K_s,
                             mod=pygame.KMOD_CTRL)],
         [pygame.event.Event(pygame.KEYDOWN, key=pygame.K_q, mod=0)]])
    monkeypatch.setattr(pygame.event, "get", lambda: next(handed))
    window.run()
    return window


def mouse(pygame, kind, at, button=1):
    if kind == "move":
        return pygame.event.Event(pygame.MOUSEMOTION, pos=at, rel=(0, 0),
                                  buttons=(1, 0, 0))
    kind = pygame.MOUSEBUTTONDOWN if kind == "down" else pygame.MOUSEBUTTONUP
    return pygame.event.Event(kind, button=button, pos=at)


def key(pygame, name):
    return pygame.event.Event(pygame.KEYDOWN, key=name, mod=0)


def button(window, name):
    """The middle of a button."""
    for (said, _label, _what), (x, y, w, h) in window.layout.buttons:
        if said == name:
            return x + w // 2, y + h // 2
    raise AssertionError(f"there is no button {name}")


def test_the_window_draws_with_the_mouse(tmp_path, monkeypatch):
    path = a_copy(tmp_path)

    def lots(window, pygame):
        def click(point):
            at = window.on_screen(point)
            return [mouse(pygame, "down", at), mouse(pygame, "up", at)]

        yield [key(pygame, pygame.K_r)]
        yield click((20, 60))
        yield click((40, 80))
        yield [key(pygame, pygame.K_RETURN)]
        yield [pygame.event.Event(pygame.TEXTINPUT, text="ink 3")]
        yield [key(pygame, pygame.K_RETURN)]

    run_window(path, monkeypatch, lots)
    assert the_picture(path, 1)[-2:] == ["  RECT 20 60 40 80", "  INK 3"]


def test_the_window_draws_with_a_button_and_a_drag(tmp_path, monkeypatch):
    path = a_copy(tmp_path)

    def lots(window, pygame):
        here = button(window, "ELLIPSE")
        yield [mouse(pygame, "down", here), mouse(pygame, "up", here)]
        assert window.viewer.tool == "ELLIPSE", "the button chose nothing"
        a, b = window.on_screen((100, 120)), window.on_screen((130, 140))
        yield [mouse(pygame, "down", a)]
        yield [mouse(pygame, "move", b)]
        yield [mouse(pygame, "up", b)]

    run_window(path, monkeypatch, lots)
    assert the_picture(path, 1)[-1] == "  ELLIPSE 100 120 130 140"


def test_a_double_click_in_the_list_changes_that_order(tmp_path, monkeypatch):
    path = a_copy(tmp_path)

    def lots(window, pygame):
        def row(step):                  # the middle of its row in the list
            x, y, _w, _h = window.layout.list
            return (x + 20, y + (step + 1 - window.list_top) * window.line
                    + window.line // 2)

        viewer = window.viewer
        last = viewer.steps.count - 1
        yield [mouse(pygame, "down", row(last - 1)),
               mouse(pygame, "up", row(last - 1))]
        assert viewer.steps.count == last, "a click did not move the cursor"
        at = row(last)
        yield [mouse(pygame, "down", at), mouse(pygame, "up", at),
               mouse(pygame, "down", at), mouse(pygame, "up", at)]
        assert window.typing == "PLOT 72 100", window.typing
        yield [key(pygame, pygame.K_BACKSPACE)] * len(window.typing)
        yield [pygame.event.Event(pygame.TEXTINPUT, text="plot 3 99")]
        yield [key(pygame, pygame.K_RETURN)]

    run_window(path, monkeypatch, lots)
    assert the_picture(path, 1)[-1] == "  PLOT 3 99"


def test_the_buttons_bring_it_closer_and_back(tmp_path, monkeypatch):
    def lots(window, pygame):
        closer, whole = button(window, "zoom+"), button(window, "whole")
        yield [mouse(pygame, "down", closer), mouse(pygame, "up", closer)]
        assert window.view.zoom == 2
        # a point is still drawn where it is pointed at
        point = (128, 111)
        assert window.at(window.on_screen(point)) == point
        yield [mouse(pygame, "down", whole), mouse(pygame, "up", whole)]
        assert window.view.zoom == 1

    run_window(a_copy(tmp_path), monkeypatch, lots)


def test_the_window_is_closed_twice_with_something_not_saved(tmp_path,
                                                              monkeypatch):
    os.environ["SDL_VIDEODRIVER"] = "dummy"
    import pygame

    from regac import viewer

    path = a_copy(tmp_path)
    before = lines_of(path)
    window = viewer.Window(path, 1, "spectrum", scale=3)
    key_q = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_q, mod=0)
    handed = iter([[], [pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN,
                                           mod=0)],
                   [pygame.event.Event(pygame.TEXTINPUT, text="ink 2")],
                   [pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN,
                                       mod=0)],
                   [key_q], [], [pygame.event.Event(pygame.QUIT)]])
    monkeypatch.setattr(pygame.event, "get", lambda: next(handed))
    window.run()                        # it is still open after the q
    assert window.viewer.unsaved() and window.viewer.error
    assert lines_of(path) == before, "closing wrote what was not saved"
