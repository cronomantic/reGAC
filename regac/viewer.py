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
"""A picture on the screen while it is being written.

`regac draw aventura.gac 12` opens picture 12 in a window and draws it again
every time the source is saved, so a picture is written in the editor and
looked at here, side by side.  It is drawn by the same renderer `regac render`
uses, the one the interpreters are held to, on the device of the machine
chosen: what is seen is what that machine shows.

It can be walked an order at a time, the pixels the last order laid lit up, so
that a fill that got out through a gap says where it got out.  An order that
calls another picture is opened where it stands, and the orders of the one
called are walked in their turn.  And the pointer says where it is in the
coordinates the orders are written in, x from the left and y from the bottom.

Everything but the window is here without pygame, so that it can be tested
without one: `Steps` is the walking, `Viewer` what the keys do to it, `View`
how close it is looked at and `Layout` where everything goes; `Window` is the
window, with its buttons, the list of the orders and what is said under them.
"""

import copy
import json
import math
import os

from .devices import border_colour, device_for, from_an_amstrad
from .gfx import MAX_Y, SOURCE_ROWS, SOURCE_WIDTH, Renderer
from .i18n import N_, _

# The machines a picture can be looked at on: the ones there is an
# interpreter for, by the name of their device.  The PC's is its CGA.  An
# adventure off an Amstrad is drawn only where the Amstrad's rules are.
SPECTRUM_MACHINES = ("spectrum", "cpc", "msx", "pcw", "next", "cga")
AMSTRAD_MACHINES = ("cpc", "next", "cga")
# What each is called when the source is read for it, which is what its
# `.if` lines are asked against: the same the build asks with.
SOURCE_LABEL = {"spectrum": "spectrum48", "cpc": "cpc", "msx": "msx",
                "pcw": "pcw", "next": "next", "cga": "pc"}

HIGHLIGHT = (255, 0, 255)       # what the last order laid is lit up in
# How wide the border round the picture is drawn, in pixels of the picture:
# not the machine's own, which differs from one to another, but enough to
# see what colour it is.
EDGE = 16

# What an image to trace can be, and how much of it is seen at first.
TRACE_TYPES = (".png", ".jpg", ".jpeg", ".bmp", ".gif")
TRACE_ALPHA = 0.5


def fitted(wide, high, area_wide, area_high):
    """Where an image goes in an area, as (x, y, wide, high): as big as it
    fits without being put out of shape, and centred."""
    scale = min(area_wide / wide, area_high / high)
    out_wide, out_high = round(wide * scale), round(high * scale)
    return ((area_wide - out_wide) // 2, (area_high - out_high) // 2,
            out_wide, out_high)

# What a click does: moves a point, or draws one of these.  The keys that
# choose them are their initials, and B for the fill that wipes.
SELECT = "select"
ONE_POINT = ("PLOT", "FILL", "BGFILL", "SHADE")
TWO_POINTS = ("LINE", "RECT", "ELLIPSE")


def machines_for(ddb):
    return AMSTRAD_MACHINES if from_an_amstrad(ddb) else SPECTRUM_MACHINES


def pictures_of(ddb):
    return sorted((ddb.get("gfx") or {}), key=int)


def steps_of(gfx, picture_id, depth=0):
    """Every order a picture runs, in the order it runs them, with the orders
    of a picture it calls opened after the CALL: (depth, picture, number,
    order) each.  How deep a call may go is the renderer's own limit, so what
    this walks is what the renderer draws."""
    orders = gfx.get(str(picture_id))
    if orders is None or depth > Renderer.MAX_DEPTH:
        return []
    out = []
    for number, order in enumerate(orders, start=1):
        out.append((depth, int(picture_id), number, order))
        if order[0] == "CALL":
            out += steps_of(gfx, order[1], depth + 1)
    return out


def read_adventure(path, machine, text=None):
    """An adventure out of a source, read for that machine, or out of a
    JSON, which has nothing kept back for any machine.  With `text`, the
    source is that and not what is on the disk: what the window is drawing,
    not yet saved.  What it takes in is read from beside it all the same."""
    if path.lower().endswith(".json"):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    from .srcparse import parse

    if text is None:
        with open(path, encoding="utf-8", newline="") as f:
            text = f.read()
    ddb = parse(text, os.path.basename(path),
                os.path.dirname(os.path.abspath(path)),
                machine=SOURCE_LABEL.get(machine, machine))
    # through JSON and back, so that it is the same as one read from a file:
    # a source numbers its pictures with numbers, a JSON with strings
    return json.loads(json.dumps(ddb))


class Steps:
    """One picture on one machine, drawn as far as some order and no
    further.

    Going forward draws the next orders on what is there; going back starts
    again from a clean device, because a fill cannot be taken back.  The
    clean device is made once and copied: for a machine short of inks,
    making one means choosing its inks, which draws the whole picture.
    """

    def __init__(self, ddb, picture_id, machine):
        self.gfx = ddb.get("gfx") or {}
        self.picture = int(picture_id)
        self.steps = steps_of(self.gfx, self.picture)
        self.clean = device_for(machine, self.gfx, self.picture, ddb)
        self.count = 0
        self.before = None              # the colours before the last order
        self.restart()

    def restart(self):
        self.renderer = Renderer({}, copy.deepcopy(self.clean))
        self.count = 0
        self.before = None

    def _one(self):
        order = self.steps[self.count][3]
        self.count += 1
        if order[0] != "CALL":          # what it calls comes next, opened
            self.renderer.gfx = {"order": [order]}
            self.renderer.run("order")

    def go(self, count):
        """Drawn as far as that many orders, and the colours before the last
        of them kept, to say what it laid."""
        count = max(0, min(count, len(self.steps)))
        if count < self.count:
            self.restart()
        while self.count < count - 1:
            self._one()
        if self.count < count:
            self.before = self.device.to_rgb()
            self._one()
        elif count == 0:
            self.before = None

    @property
    def device(self):
        return self.renderer.device

    def rgb(self):
        return self.device.to_rgb()

    def border(self):
        """The colour round the picture at the cursor, as the machine shows
        it: see devices.border_colour."""
        return border_colour(self.device)

    def laid(self):
        """The points the last order changed, in the device's own pixels."""
        if self.before is None:
            return set()
        now = self.rgb()
        return {(x, y) for y, (was, row) in enumerate(zip(self.before, now))
                for x, (a, b) in enumerate(zip(was, row)) if a != b}


def described(step):
    """An order the way it is written, and where it comes from if it was
    called."""
    depth, picture, number, order = step
    words = " ".join(str(part) for part in order)
    if depth:
        return _("{words}    (#{picture}, order {number}, called {depth} "
                 "deep)", words=words, picture=picture, number=number,
                 depth=depth)
    return words


class Viewer:
    """What is being looked at, and what the keys do to it.  Nothing here
    draws: `run` does, from what this says.

    What is drawn is kept here, in the source as it would be written, and
    written into the file only when it is saved; loading reads the file
    again and lets go of what was not.  Until then the file is what it
    was, and a mistake is put right by loading it again.
    """

    def __init__(self, path, picture=None, machine=None, trace=None):
        self.path = path
        self.trace = trace              # an image, or a folder of them
        self.trace_on = True
        self.trace_alpha = TRACE_ALPHA
        self.error = None
        self.ddb = None
        self.machine = machine
        self.picture = picture
        self.highlight = True
        self.stamp = None               # the files, as they were last looked at
        self.text = None                # the source, as it is being drawn
        self.saved = None               # and as the file has it
        self.version = 0                # one more at every change to the text
        self.outside = False            # the file was changed by somebody else
        self.warned = None              # what has been warned of, to do it twice
        self.steps = None
        self.tool = SELECT              # what a click does
        self.pending = None             # the first point of a two point order
        self.fresh = False              # and the button still down on it
        self.dragging = None            # (step, which point) being dragged
        self.snap = False               # points to the corners of cells
        self.taken_back = []            # (before, after) of every edit
        self.imported = None            # what --import brought in, said
        self.said = None                # the cautions, worked out once a picture
        self.measuring = None           # (picture, machine) being timed
        self.measured = None            # (picture, machine, seconds or why, version)
        self.load()
        if self.ddb is None:
            raise ValueError(self.error)

    # -- the file ---------------------------------------------------------

    def watched(self):
        """The source and everything beside it that it could have taken in:
        a change to an included file has to redraw as much as one to the
        source."""
        folder = os.path.dirname(os.path.abspath(self.path))
        names = [os.path.abspath(self.path)]
        for name in sorted(os.listdir(folder)):
            if name.lower().endswith(".gac"):
                names.append(os.path.join(folder, name))
        out = []
        for name in names:
            try:
                out.append((name, os.stat(name).st_mtime_ns))
            except OSError:
                pass
        return tuple(out)

    def changed(self):
        """Read it again if it was saved since; whether it was.  The file
        itself is not read over what is drawn and not saved: that is said,
        and loading or saving decides.  A file it takes in is, as nothing
        in it is drawn here."""
        now = self.watched()
        if now == self.stamp:
            return False
        own = now[:1] != (self.stamp or ())[:1]
        self.stamp = now
        if own and self.unsaved():
            self.outside = True
        elif own:
            self.load()
        else:
            self.reload()
        return True

    def unsaved(self):
        return self.text != self.saved

    def load(self):
        """Read the file, and let go of whatever was drawn and not saved."""
        self.stamp = self.watched()
        if not self.path.lower().endswith(".json"):
            with open(self.path, encoding="utf-8", newline="") as f:
                self.text = self.saved = f.read()
        self.outside = False
        self.warned = None
        self.taken_back.clear()
        self.version += 1
        self.reload()

    def save(self):
        """Write what is drawn into the file.  Over a change somebody made
        to it since, only when asked twice."""
        if self.text is None or not self.unsaved() and not self.outside:
            return
        if self.outside and self.warned != "save":
            self.warned = "save"
            self.error = _("the source was changed outside since it was "
                           "read: save again to write over it, or load it "
                           "to take that")
            return
        with open(self.path, "w", encoding="utf-8", newline="") as f:
            f.write(self.text)
        self.saved = self.text
        self.stamp = self.watched()
        self.outside = False
        self.warned = None
        self.error = None

    def load_asked(self):
        """Load, and if that lets go of something, only when asked twice."""
        if self.unsaved() and self.warned != "load":
            self.warned = "load"
            self.error = _("what is drawn is not saved: load again to let go "
                           "of it")
            return
        self.load()

    def leaving(self):
        """Whether the window can be closed: with something not saved, only
        when asked twice."""
        if self.unsaved() and self.warned != "leave":
            self.warned = "leave"
            self.error = _("what is drawn is not saved: close again to let "
                           "go of it, or save it")
            return False
        return True

    def reload(self):
        """Read the adventure again, and keep the picture that was there if
        this one does not read: a source half written is the usual case."""
        machine = self.machine or "spectrum"
        try:
            ddb = read_adventure(self.path, machine, self.text)
        except Exception as e:          # whatever the source says is wrong
            self.error = str(e)
            return
        self.error = None
        first = self.ddb is None
        self.ddb = ddb
        if self.machine not in machines_for(ddb):
            self.machine = machines_for(ddb)[0]
            if machine != self.machine:  # read for the one it will be drawn on
                return self.reload()
        pictures = pictures_of(ddb)
        if not pictures:
            self.error = _("the adventure has no pictures")
            self.steps = None
            return
        if self.picture is None or str(self.picture) not in pictures:
            if not first and self.picture is not None:
                self.error = _("there is no picture {n} any more",
                               n=self.picture)
            self.picture = int(pictures[0])
        at_the_end = first or self.steps is None or \
            self.steps.count == len(self.steps.steps)
        count = None if at_the_end else self.steps.count
        self.show(count)

    def show(self, count=None):
        """The picture on the machine, drawn to that order, or whole."""
        self.said = None
        self.steps = Steps(self.ddb, self.picture, self.machine)
        self.steps.go(len(self.steps.steps) if count is None else count)

    # -- the keys ---------------------------------------------------------

    def step(self, by):
        self.steps.go(self.steps.count + by)

    def first(self):
        self.steps.go(0)

    def last(self):
        self.steps.go(len(self.steps.steps))

    def other_picture(self, by):
        pictures = pictures_of(self.ddb)
        at = pictures.index(str(self.picture))
        self.picture = int(pictures[(at + by) % len(pictures)])
        self.show()

    def other_machine(self, by):
        machines = machines_for(self.ddb)
        at = machines.index(self.machine)
        self.machine = machines[(at + by) % len(machines)]
        count = self.steps.count
        try:
            self.ddb = read_adventure(self.path, self.machine, self.text)
        except Exception as e:          # what it says for this machine
            self.error = str(e)
        self.show(count)

    # -- drawing ------------------------------------------------------------
    #
    # What is drawn is written into the source at once, as a line of the
    # picture's entry, and the source read again: the window shows what the
    # source says and nothing else.  The source in memory, that is, which
    # goes into the file when it is saved.  A new order goes after the one the
    # cursor is on -- a fill depends on what is drawn before it -- and belongs
    # to the picture being looked at, even when the cursor is inside one it
    # calls: that goes after the CALL.  Only the picture's own orders can be
    # dragged or taken out; one of a picture it calls is changed in that one.

    def editable(self):
        from .gfxedit import Picture

        return Picture(self.path, self.picture,
                       SOURCE_LABEL.get(self.machine, self.machine), self.text)

    def at_cursor(self):
        """How many of the picture's own orders are drawn at the cursor,
        which is where a new one goes."""
        drawn = 0
        for depth, _, number, _ in self.steps.steps[:self.steps.count]:
            if depth == 0:
                drawn = number
        return drawn

    def cursor_to(self, number):
        """The cursor just after the picture's own order `number`."""
        for at, (depth, _, n, _) in enumerate(self.steps.steps):
            if depth == 0 and n == number:
                self.steps.go(at + 1)
                return
        self.steps.go(0)

    def write(self, make):
        """Write what `make` makes of the picture's lines into the source,
        keep it to be taken back, and read the source again."""
        picture = self.editable()
        if picture.why_not:
            self.error = picture.why_not
            return False
        self.taken_back.append(self.text)
        self.changed_to(make(picture))
        return self.error is None

    def changed_to(self, text):
        self.text = text
        self.version += 1
        self.warned = None
        self.reload()

    def add(self, *texts):
        """Orders, as they are written, after the one at the cursor: one edit
        however many they are, which ctrl-z takes back whole."""
        at = self.at_cursor()
        if self.write(lambda p: p.inserted(at, *texts)):
            self.cursor_to(at + len(texts))
            return True
        return False

    def import_svg(self, path):
        """The outlines of an SVG, after the order at the cursor; see
        regac/svgin.py.  Gives back what was left out of it, a sentence
        each."""
        from .gfxedit import written
        from .svgin import imported

        orders, left_out = imported(path)
        name = os.path.basename(path)
        if not orders:
            self.error = _("there is nothing in {file} to draw", file=name)
        elif self.add(*(written(order) for order in orders)):
            self.imported = _("imported: {count} orders from {file}, not "
                              "saved  (ctrl-z takes them out, ctrl-s saves "
                              "them)", count=len(orders), file=name)
        return left_out

    def delete(self):
        """Take out the order at the cursor, if it is the picture's own."""
        if not self.steps.count:
            return
        depth, _picture, number, _order = self.steps.steps[self.steps.count - 1]
        if depth:
            self.error = _("that order is the picture's it calls: take it "
                           "out of that one")
            return
        if self.write(lambda p: p.deleted(number - 1)):
            self.cursor_to(number - 1)

    def own(self, step):
        """Whether the order of step `step` is the picture's own; if not,
        it is said that it is changed in the one it is in."""
        if self.steps.steps[step][0]:
            self.error = _("that order is the picture's it calls: change it "
                           "in that one")
            return False
        return True

    def rewrite(self, step, text):
        """Write the order of step `step` again, as `text` says."""
        if not self.own(step):
            return
        number = self.steps.steps[step][2]
        count = self.steps.count
        if self.write(lambda p: p.rewritten(number - 1, text)):
            self.steps.go(count)

    def move(self, step, which, point):
        """Put point `which` of the order of step `step` at `point`."""
        from .gfxedit import moved, written

        depth, _, number, order = self.steps.steps[step]
        count = self.steps.count
        if self.write(lambda p: p.rewritten(
                number - 1, written(moved(order, which, point)))):
            self.steps.go(count)

    def take_back(self):
        """Undo the last edit."""
        if not self.taken_back:
            return
        self.imported = None            # whatever it said may be gone
        count = self.steps.count
        self.changed_to(self.taken_back.pop())
        self.steps.go(count)

    def handles(self):
        """The points that can be dragged: (step, which, point), of the
        picture's own orders drawn so far."""
        from .gfxedit import points_of

        out = []
        for at, (depth, _, _, order) in enumerate(
                self.steps.steps[:self.steps.count]):
            if depth == 0:
                out += [(at, which, point)
                        for which, point in enumerate(points_of(order))]
        return out

    def handle_at(self, point, reach=4):
        """The handle nearest `point`, the latest order first, within
        `reach` of it in the coordinates of the orders."""
        best = None
        for handle in reversed(self.handles()):
            far = max(abs(handle[2][0] - point[0]), abs(handle[2][1] - point[1]))
            if far <= reach and (best is None or far < best[0]):
                best = (far, handle)
        return best[1] if best else None

    def snapped(self, point):
        """A point, to the corner of its cell of eight if snapping."""
        x, y = point
        if self.snap:
            x = min(SOURCE_WIDTH - 1, round(x / 8) * 8)
            y = MAX_Y - min(SOURCE_ROWS - 1, round((MAX_Y - y) / 8) * 8)
        return x, y

    def choose(self, tool):
        self.tool = tool
        self.cancel()

    # A line, a rectangle or an ellipse is drawn either way: the button
    # pressed on one point and let go on the other, or let go where it went
    # down and the other point clicked after.

    def press(self, point):
        """The button went down on `point`."""
        x, y = self.snapped(point)
        if self.tool == SELECT:
            self.dragging = self.handle_at(point)
        elif self.tool in ONE_POINT:
            self.add(f"{self.tool} {x} {y}")
        elif self.pending is None:
            self.pending = (x, y)
            self.fresh = True
        else:
            self.finish((x, y))

    def release(self, point):
        """The button came up on `point`: the end of a drag."""
        if self.dragging is not None:
            step, which, was = self.dragging
            self.dragging = None
            point = self.snapped(point)
            if point != was:
                self.move(step, which, point)
        elif self.pending is not None and self.fresh:
            self.fresh = False
            point = self.snapped(point)
            if point != self.pending:   # dragged: otherwise a second click
                self.finish(point)

    def finish(self, point):
        """The second point of a two point order, which writes it."""
        (x0, y0), (x, y) = self.pending, point
        self.cancel()
        self.add(f"{self.tool} {x0} {y0} {x} {y}")

    def cancel(self):
        self.pending = None
        self.fresh = False
        self.dragging = None

    # -- cautions and the time -----------------------------------------------

    def cautions(self):
        """What is worth saying about the picture: see cautions.py."""
        if self.said is None:
            from .cautions import cautions

            self.said = cautions(self.ddb, self.picture, self.machine)
        return self.said

    def next_caution(self):
        """The cursor on the next order that has something said about it."""
        steps = sorted({step for step, _ in self.cautions() if step is not None})
        if not steps:
            return
        later = [step for step in steps if step >= self.steps.count]
        self.steps.go((later or steps)[0] + 1)

    def start_measuring(self, threaded=True):
        """Time the picture on the machine, in the emulator: see measure.py."""
        from .measure import measure, why_not

        wrong = why_not(self.machine)
        if wrong:
            self.error = wrong
            return
        if self.measuring:
            return
        asked = (self.picture, self.machine)
        ddb, version = json.loads(json.dumps(self.ddb)), self.version
        self.measuring = asked

        def work():
            try:
                seconds = measure(ddb, asked[0], asked[1])
            except Exception as e:      # the emulator's, whatever it was
                seconds = _("it could not be measured: {error}", error=e)
            self.measured = (asked[0], asked[1], seconds, version)
            self.measuring = None

        if threaded:
            import threading

            threading.Thread(target=work, daemon=True).start()
        else:
            work()

    def time_said(self):
        """What the last measure said, and how it stands against the budget:
        (text, how bad), how bad being 0 fine, 1 slow and 2 too slow."""
        from .measure import SLOW, TOO_SLOW

        if self.measuring:
            picture, machine = self.measuring
            return _("time: measuring #{picture} on {machine}...",
                     picture=picture, machine=machine), 0
        if not self.measured:
            return _("time: c measures it on the machine"), 0
        picture, machine, seconds, version = self.measured
        if isinstance(seconds, str):
            return _("time: #{picture} on {machine}: {said}", picture=picture,
                     machine=machine, said=seconds), 2
        if seconds is None:
            return _("time: #{picture} on {machine} never finished",
                     picture=picture, machine=machine), 2
        old = _("  (before the last change)") if version != self.version else ""
        bad = 2 if seconds > TOO_SLOW else 1 if seconds > SLOW else 0
        verdict = (_("more than a player will wait") if bad == 2 else
                   _("slow") if bad == 1 else _("within the budget"))
        return _("time: #{picture} on {machine}, {seconds} s -- {verdict}"
                 "{old}", picture=picture, machine=machine,
                 seconds=f"{seconds:.2f}", verdict=verdict, old=old), bad

    # -- tracing ------------------------------------------------------------
    #
    # An image laid over the picture, half seen through, to draw on top of:
    # a sketch, a photo, the picture of the original.  One image for every
    # picture, or a folder with one to each, named by its number.

    def trace_file(self):
        """The image laid over this picture, or None."""
        if not self.trace:
            return None
        if os.path.isdir(self.trace):
            for name in sorted(os.listdir(self.trace)):
                stem, ext = os.path.splitext(name)
                if stem == str(self.picture) and ext.lower() in TRACE_TYPES:
                    return os.path.join(self.trace, name)
            return None
        return self.trace

    def stronger_trace(self, by):
        self.trace_alpha = min(0.9, max(0.1, round(self.trace_alpha + by, 1)))

    def trace_said(self):
        if not self.trace:
            return ""
        if not self.trace_on:
            return _("trace: hidden (t shows it)")
        found = self.trace_file()
        if found is None:
            return _("trace: nothing for #{picture} in {where}",
                     picture=self.picture, where=self.trace)
        return _("trace: {image} at {percent}%  (t hides it, +/- more or less "
                 "of it)", image=os.path.basename(found),
                 percent=round(self.trace_alpha * 100))

    # -- what is said about it --------------------------------------------

    def machine_name(self):
        return "pc" if self.machine == "cga" else self.machine

    def where(self):
        """Where the cursor is, said, and whether it is saved."""
        said = _("#{picture} on {machine}    order {count} of {orders}",
                 picture=self.picture, machine=self.machine_name(),
                 count=self.steps.count, orders=len(self.steps.steps))
        if self.outside:
            said += "    " + _("the source was changed outside")
        elif self.unsaved():
            said += "    " + _("not saved")
        return said

    def listed(self):
        """The orders the picture runs, as the list beside it has them: a
        line each, those of a picture it calls under the CALL and set in."""
        out = []
        for depth, picture, number, order in self.steps.steps:
            words = " ".join(str(part) for part in order)
            if depth:
                out.append(f"{'  ' * depth}#{picture}.{number} {words}")
            else:
                out.append(f"{number:3d}  {words}")
        return out


# -- the window -----------------------------------------------------------------
#
# Along the top the buttons, which do what the keys do: with the pointer on
# one, the line under the picture says what it does and which key does the
# same.  Beside the picture the list of its orders, the cursor's lit, which a
# click goes to and a double click changes.  Under both, what is said about
# it.  The window takes any size, and the picture, border and all, grows into
# it in whole pixels.  The wheel brings it closer about the pointer, and the
# middle button, or the space bar held, drags it about.

# The buttons, in groups: (name, label, what it does and its key).  A tool's
# label is the order it writes, the word the source has.  One with nothing it
# does is not pressed: its label says which picture, or which machine.
FILES = (
    ("save", N_("save"), N_("write what is drawn into the source  (ctrl-s)")),
    ("load", N_("load"), N_("read the source again, letting go of what is not "
                            "saved  (ctrl-r)")),
)
TOOLS = (
    (SELECT, N_("move"), N_("move: drag a point of an order  (v)")),
    ("LINE", "LINE", N_("a line: drag from one end to the other, or click "
                        "both  (l)")),
    ("RECT", "RECT", N_("a rectangle: drag from corner to corner, or click "
                        "both  (r)")),
    ("ELLIPSE", "ELLIPSE", N_("an ellipse: drag from the centre to how far "
                              "it reaches, or click both  (e)")),
    ("PLOT", "PLOT", N_("a point: click it  (p)")),
    ("FILL", "FILL", N_("a fill: click where it starts  (f)")),
    ("BGFILL", "BGFILL", N_("a fill that puts its pixels out: click where it "
                            "starts  (b)")),
    ("SHADE", "SHADE", N_("a fill in half tones: click where it starts  "
                          "(s)")),
)
EDITS = (
    ("undo", N_("undo"), N_("undo the last change  (ctrl-z)")),
    ("delete", N_("take out"), N_("take out the order at the cursor  (del)")),
    ("type", N_("write"), N_("write an order by hand, after the cursor  "
                             "(enter)")),
    ("change", N_("change"), N_("change the order at the cursor by hand  "
                                "(f2, or a double click in the list)")),
    ("snap", N_("cells"), N_("clicks to the corners of the cells of eight  "
                             "(g)")),
)
WALKING = (
    ("first", "|<", N_("to the start of the picture  (home)")),
    ("back", "<", N_("an order back  (left; shift ten, ctrl a hundred)")),
    ("forward", ">", N_("an order on  (right; shift ten, ctrl a hundred)")),
    ("last", ">|", N_("to the end of the picture  (end)")),
)
PICTURES = (
    ("picture-", "<", N_("the picture before  (page up)")),
    ("picture", "#{picture}", None),
    ("picture+", ">", N_("the picture after  (page down)")),
)
MACHINES = (
    ("machine-", "<", N_("the machine before  (shift-m)")),
    ("machine", "{machine}", None),
    ("machine+", ">", N_("the machine after  (m)")),
)
LOOKING = (
    ("light", N_("light"), N_("light up what the last order drew  (h)")),
    ("zoom-", N_("zoom -"), N_("further away  (the wheel, on the picture)")),
    ("zoom+", N_("zoom +"), N_("closer  (the wheel, on the picture; the "
                               "middle button or the space bar drags it)")),
    ("whole", "1:1", N_("the whole picture again  (0)")),
    ("caution", N_("next caution"), N_("to the next order there is "
                                       "something to say about  (n)")),
    ("time", N_("time it"), N_("time the picture on the machine, in the "
                               "emulator  (c)")),
)
TRACING = (
    ("trace", N_("trace"), N_("show or hide the image to trace  (t)")),
    ("trace-", N_("less"), N_("less of the image  (-)")),
    ("trace+", N_("more"), N_("more of the image  (+)")),
)

# The keys, by the button they press; the rest are in Window.key.
KEYS = {"v": SELECT, "l": "LINE", "r": "RECT", "e": "ELLIPSE", "p": "PLOT",
        "f": "FILL", "b": "BGFILL", "s": "SHADE", "g": "snap", "h": "light",
        "t": "trace", "n": "caution", "c": "time", "0": "whole",
        "home": "first", "end": "last", "page up": "picture-",
        "page down": "picture+", "delete": "delete", "return": "type",
        "f2": "change", "+": "trace+", "=": "trace+", "[+]": "trace+",
        "-": "trace-", "[-]": "trace-"}
WHAT_NEXT = {SELECT: N_("drag a point to move it"),
             "LINE": N_("drag from one end to the other, or click both"),
             "RECT": N_("drag from corner to corner, or click both"),
             "ELLIPSE": N_("drag from the centre to how far it reaches, or "
                           "click both"),
             "PLOT": N_("click the point"), "FILL": N_("click where it starts"),
             "BGFILL": N_("click where it starts"),
             "SHADE": N_("click where it starts")}
# and once the first point is down
SECOND = {"LINE": N_("click the other end"),
          "RECT": N_("click the other corner"),
          "ELLIPSE": N_("click how far it reaches")}

ZOOMS = (1, 2, 3, 4, 6, 8)
LIST_WIDTH = 300                # the list of orders, at its widest
STATUS_LINES = 7                # what is said under the picture
GAP = 4                         # between buttons, and round everything
GROUP_GAP = 14                  # between groups of them
DOUBLE_CLICK = 400              # milliseconds

RUBBER = (255, 220, 0)          # what is being drawn, before it is
CAUTION = (255, 150, 40)
TIME_OK = (120, 220, 120)
HANDLE = (0, 200, 255)
ERROR = (255, 90, 90)
TEXT = (230, 230, 230)
DIM = (120, 120, 120)
BACKGROUND = (24, 24, 28)
LIST_BACKGROUND = (16, 16, 20)
BUTTON = (55, 55, 64)
BUTTON_HOVER = (80, 80, 94)
BUTTON_ON = (40, 90, 150)
CURSOR_ROW = (40, 60, 100)


def button_groups(trace):
    groups = [FILES, TOOLS, EDITS, WALKING, PICTURES, MACHINES, LOOKING]
    return groups + [TRACING] if trace else groups


class View:
    """How close the picture is looked at, and which part of it: `zoom`
    times, from the point (`left`, `top`) of the picture, counted in its
    pixels from the top left."""

    def __init__(self):
        self.zoom = 1
        self.left = self.top = 0.0

    def wide(self):
        return SOURCE_WIDTH / self.zoom

    def high(self):
        return SOURCE_ROWS / self.zoom

    def hold(self):
        """Nothing but the picture seen."""
        self.left = min(max(self.left, 0.0), SOURCE_WIDTH - self.wide())
        self.top = min(max(self.top, 0.0), SOURCE_ROWS - self.high())

    def zoom_to(self, zoom, about=None):
        """`zoom` times closer, the point `about` -- in the picture's pixels
        from the top left -- staying where it is on the screen; the middle
        of what is seen if there is none."""
        if about is None:
            about = (self.left + self.wide() / 2, self.top + self.high() / 2)
        u, v = about
        self.left = u - (u - self.left) * self.zoom / zoom
        self.top = v - (v - self.top) * self.zoom / zoom
        self.zoom = zoom
        self.hold()

    def closer(self, by, about=None):
        """A step of ZOOMS closer, or further away with `by` below nought."""
        at = ZOOMS.index(self.zoom) if self.zoom in ZOOMS else 0
        self.zoom_to(ZOOMS[max(0, min(len(ZOOMS) - 1, at + by))], about)

    def drag(self, across, down):
        """What is seen moved with the pointer, by that many of the
        picture's pixels."""
        self.left -= across
        self.top -= down
        self.hold()

    def under(self, pos, place):
        """The point of the picture, in its pixels from the top left, under
        a point of the screen, the picture laid at `place` (x, y, wide,
        high)."""
        x, y, wide, high = place
        return (self.left + (pos[0] - x) * SOURCE_WIDTH / wide / self.zoom,
                self.top + (pos[1] - y) * SOURCE_ROWS / high / self.zoom)

    def to_picture(self, pos, place):
        """The point under a point of the screen in the coordinates the
        orders are written in; None off the picture."""
        x, y, wide, high = place
        if not (x <= pos[0] < x + wide and y <= pos[1] < y + high):
            return None
        u, v = self.under(pos, place)
        return (min(int(u), SOURCE_WIDTH - 1),
                MAX_Y - min(int(v), SOURCE_ROWS - 1))

    def to_screen(self, point, place):
        """Where the middle of a point of the orders is on the screen."""
        x, y, wide, high = place
        return (int(x + (point[0] + 0.5 - self.left)
                    * wide / SOURCE_WIDTH * self.zoom),
                int(y + (MAX_Y - point[1] + 0.5 - self.top)
                    * high / SOURCE_ROWS * self.zoom))


class Layout:
    """Where everything goes in a window of `size`: the buttons, each with
    its rectangle, a group kept on one row; the picture with its border
    round it, as big as it fits in whole pixels, or smaller if it fits in
    none; the list of orders beside it; and what is said, under both.
    `label` says what a button says and `measure` how wide that is."""

    def __init__(self, size, groups, label, measure, line):
        wide, high = size
        tall = line + 8
        self.line = line
        self.buttons = []
        x, y = GAP, GAP
        for group in groups:
            sizes = [max(tall, measure(label(button)) + 14) for button in group]
            if x > GAP and x + sum(sizes) + GAP * len(sizes) > wide:
                x, y = GAP, y + tall + GAP
            for button, w in zip(group, sizes):
                self.buttons.append((button, (x, y, w, tall)))
                x += w + GAP
            x += GROUP_GAP
        top = y + tall + GAP
        said = STATUS_LINES * line + 2 * GAP
        listed = min(LIST_WIDTH, wide // 3)
        room = (max(1, wide - listed), max(1, high - top - said))
        framed = (SOURCE_WIDTH + 2 * EDGE, SOURCE_ROWS + 2 * EDGE)
        fit = min(room[0] / framed[0], room[1] / framed[1])
        self.scale = int(fit) if fit >= 1 else fit
        frame_wide = int(framed[0] * self.scale)
        frame_high = int(framed[1] * self.scale)
        fx, fy = (room[0] - frame_wide) // 2, top + (room[1] - frame_high) // 2
        edge = int(EDGE * self.scale)
        self.frame = (fx, fy, frame_wide, frame_high)
        self.picture = (fx + edge, fy + edge, frame_wide - 2 * edge,
                        frame_high - 2 * edge)
        self.list = (wide - listed, top, listed, room[1])
        self.said = (GAP, high - said + GAP)

    def button_at(self, pos):
        for button, (x, y, w, h) in self.buttons:
            if x <= pos[0] < x + w and y <= pos[1] < y + h:
                return button
        return None

    def in_list(self, pos):
        x, y, w, h = self.list
        return x <= pos[0] < x + w and y <= pos[1] < y + h

    def rows(self):
        """How many orders the list has room for."""
        return max(1, self.list[3] // self.line)


def size_for(scale, groups, label, measure, line):
    """A window with the picture in it at `scale`, and the list beside it."""
    wide = (SOURCE_WIDTH + 2 * EDGE) * scale + LIST_WIDTH
    top = Layout((wide, 10 ** 5), groups, label, measure, line).list[1]
    return (wide, top + (SOURCE_ROWS + 2 * EDGE) * scale
            + STATUS_LINES * line + 2 * GAP)


class Window:
    """The window, with the picture in it, until it is closed: `run`.  With
    `svg`, its outlines go into the picture first."""

    def __init__(self, path, picture=None, machine=None, scale=3, trace=None,
                 svg=None):
        import pygame

        self.pygame = pygame
        self.viewer = Viewer(path, picture, machine, trace)
        if svg:
            for text in self.viewer.import_svg(svg):
                print(text)
            print(self.viewer.imported or self.viewer.error)
        pygame.init()
        pygame.key.set_repeat(300, 40)
        self.font = pygame.font.Font(None, 22)
        self.line = self.font.get_linesize()
        self.groups = button_groups(trace)
        self.view = View()
        self.pointer = None             # in the coordinates of the orders
        self.mouse = (-1, -1)           # on the screen
        self.typing = None              # an order being written, or None
        self.changing = None            # the step it is written over, or None
        self.panning = None             # (where the drag began, view there)
        self.space = False              # the space bar held down
        self.list_top = 0               # the first row the list shows
        self.followed = None            # the cursor the list last went to
        self.clicked = (None, 0)        # (row, when): for a double click
        self.images = {}                # an image to trace, by its file
        self.laid = {}                  # what was last laid, and where
        self.screen = pygame.display.set_mode(
            size_for(scale, self.groups, self.label, self.measure, self.line),
            pygame.RESIZABLE)
        self.path = path
        self.caption = None
        self.lay_out()

    def measure(self, text):
        return self.font.size(text)[0]

    def label(self, button):
        viewer = self.viewer
        return _(button[1], picture=viewer.picture,
                 machine=viewer.machine_name())

    def lay_out(self):
        self.layout = Layout(self.screen.get_size(), self.groups, self.label,
                             self.measure, self.line)

    def on_screen(self, point):
        return self.view.to_screen(point, self.layout.picture)

    def at(self, pos):
        return self.view.to_picture(pos, self.layout.picture)

    # -- what is done -------------------------------------------------------

    def run(self):
        pygame = self.pygame
        clock = pygame.time.Clock()
        drawn = None                    # what the window was drawn from
        idle = 0
        while True:
            for event in pygame.event.get():
                drawn = None
                if self.handle(event) is False and self.viewer.leaving():
                    pygame.quit()
                    return
            idle += clock.tick(30)
            if idle >= 300:             # a look at the file three times a second
                idle = 0
                if self.viewer.changed():
                    drawn = None
            viewer = self.viewer
            state = (viewer.steps, viewer.steps.count, viewer.measuring,
                     viewer.measured, viewer.error, viewer.outside)
            if state != drawn:
                drawn = state
                self.draw()

    def handle(self, event):
        """What an event does; False if it closes the window."""
        pygame, viewer = self.pygame, self.viewer
        if event.type == pygame.QUIT:
            return False
        if event.type == pygame.VIDEORESIZE:
            self.screen = pygame.display.get_surface()
        elif event.type == pygame.MOUSEMOTION:
            self.mouse = event.pos
            if self.panning:
                (x, y), (left, top) = self.panning
                place = self.layout.picture
                self.view.left, self.view.top = left, top
                self.view.drag(
                    (event.pos[0] - x) * SOURCE_WIDTH / place[2] / self.view.zoom,
                    (event.pos[1] - y) * SOURCE_ROWS / place[3] / self.view.zoom)
            self.pointer = self.at(event.pos)
        elif event.type == pygame.MOUSEWHEEL:
            pos = pygame.mouse.get_pos()
            if self.layout.in_list(pos):
                self.scroll(-3 * event.y)
            elif self.at(pos) and event.y:
                self.view.closer(1 if event.y > 0 else -1,
                                 self.view.under(pos, self.layout.picture))
                self.pointer = self.at(pos)
        elif event.type == pygame.MOUSEBUTTONDOWN:
            self.mouse = event.pos
            if event.button == 2 or (event.button == 1 and self.space):
                if self.at(event.pos):
                    self.panning = (event.pos, (self.view.left, self.view.top))
            elif event.button == 3:
                viewer.cancel()
            elif event.button == 1:
                button = self.layout.button_at(event.pos)
                if button:
                    shift = pygame.key.get_mods() & pygame.KMOD_SHIFT
                    self.do(button[0], 10 if shift else 1)
                elif self.layout.in_list(event.pos):
                    self.click_list(event.pos)
                elif self.at(event.pos):
                    viewer.press(self.at(event.pos))
        elif event.type == pygame.MOUSEBUTTONUP:
            if self.panning and event.button in (1, 2):
                self.panning = None
            elif event.button == 1:
                at = self.at(event.pos)
                if at:
                    viewer.release(at)
                else:
                    viewer.cancel()
        elif event.type == pygame.TEXTINPUT and self.typing is not None:
            self.typing += event.text.upper()
        elif event.type == pygame.KEYUP and event.key == pygame.K_SPACE:
            self.space = False
        elif event.type == pygame.KEYDOWN:
            return self.key(event)
        return None

    def key(self, event):
        pygame, viewer = self.pygame, self.viewer
        key = event.key
        if self.typing is not None:
            if key == pygame.K_RETURN:
                self.typed()
            elif key == pygame.K_ESCAPE:
                self.typing = self.changing = None
            elif key == pygame.K_BACKSPACE:
                self.typing = self.typing[:-1]
            return None
        shift = event.mod & pygame.KMOD_SHIFT
        ctrl = event.mod & pygame.KMOD_CTRL
        stride = 100 if ctrl else 10 if shift else 1
        name = pygame.key.name(key)
        if key == pygame.K_q:
            return False
        if key == pygame.K_SPACE:
            self.space = True
        elif key == pygame.K_ESCAPE:
            viewer.choose(SELECT)
        elif ctrl and key == pygame.K_z:
            self.do("undo")
        elif ctrl and key == pygame.K_s:
            self.do("save")
        elif ctrl and key == pygame.K_r:
            self.do("load")
        elif key == pygame.K_RIGHT:
            self.do("forward", stride)
        elif key == pygame.K_LEFT:
            self.do("back", stride)
        elif key == pygame.K_m:
            self.do("machine-" if shift else "machine+")
        elif name in KEYS:
            self.do(KEYS[name])
        return None

    def do(self, name, stride=1):
        """What a button does, and the key that is the same."""
        viewer = self.viewer
        if name == SELECT or name in ONE_POINT + TWO_POINTS:
            viewer.choose(name)
        elif name == "save":
            viewer.save()
        elif name == "load":
            viewer.load_asked()
        elif name == "undo":
            viewer.take_back()
        elif name == "delete":
            viewer.delete()
        elif name == "type":
            self.typing, self.changing = "", None
        elif name == "change":
            self.change(viewer.steps.count - 1)
        elif name == "snap":
            viewer.snap = not viewer.snap
        elif name == "first":
            viewer.first()
        elif name == "back":
            viewer.step(-stride)
        elif name == "forward":
            viewer.step(stride)
        elif name == "last":
            viewer.last()
        elif name in ("picture-", "picture+"):
            viewer.other_picture(-1 if name == "picture-" else 1)
        elif name in ("machine-", "machine+"):
            viewer.other_machine(-1 if name == "machine-" else 1)
        elif name == "light":
            viewer.highlight = not viewer.highlight
        elif name in ("zoom-", "zoom+"):
            self.view.closer(-1 if name == "zoom-" else 1)
        elif name == "whole":
            self.view = View()
        elif name == "caution":
            viewer.next_caution()
        elif name == "time":
            viewer.start_measuring()
        elif name == "trace":
            viewer.trace_on = not viewer.trace_on
        elif name in ("trace-", "trace+"):
            viewer.stronger_trace(-0.1 if name == "trace-" else 0.1)

    def change(self, step):
        """Write the order of step `step` again, by hand: it is put where an
        order is typed, as it is now."""
        if step < 0 or not self.viewer.own(step):
            return
        self.changing = step
        self.typing = " ".join(str(part)
                               for part in self.viewer.steps.steps[step][3])

    def typed(self):
        text = self.typing.strip()
        if text and self.changing is None:
            self.viewer.add(text)
        elif text:
            self.viewer.rewrite(self.changing, text)
        self.typing = self.changing = None

    def click_list(self, pos):
        """The cursor to the row clicked; and a second click on it, soon
        after the first, changes that order."""
        row = self.list_top + (pos[1] - self.layout.list[1]) // self.line
        if row > len(self.viewer.steps.steps):
            return
        now = self.pygame.time.get_ticks()
        twice = (self.clicked[0] == row
                 and now - self.clicked[1] < DOUBLE_CLICK)
        self.clicked = (row, now)
        self.viewer.steps.go(row)
        if twice:
            self.change(row - 1)

    def scroll(self, by):
        rows = len(self.viewer.steps.steps) + 1
        self.list_top = max(0, min(rows - self.layout.rows(),
                                   self.list_top + by))

    # -- what is drawn ------------------------------------------------------

    def lay(self, key, surface, where, scale):
        """Lay as much of `surface` as is seen, at the size it is seen:
        `where` is the part of the picture it covers, (x, y, wide, high) in
        the picture's pixels from the top left, and `scale` what makes it
        bigger.  What was laid last is kept by `key`, to lay it again."""
        view, place = self.view, self.layout.picture
        seen = (key, view.zoom, view.left, view.top, place)
        if self.laid.get(key[0], (None,))[0] != seen:
            self.laid[key[0]] = (seen, self.part(surface, where, scale))
        part = self.laid[key[0]][1]
        if part:
            self.screen.blit(*part)

    def part(self, surface, where, scale):
        view = self.view
        x, y, wide, high = self.layout.picture
        rx, ry, rw, rh = where
        sw, sh = surface.get_size()
        u0, u1 = max(rx, view.left), min(rx + rw, view.left + view.wide())
        v0, v1 = max(ry, view.top), min(ry + rh, view.top + view.high())
        if u0 >= u1 or v0 >= v1:
            return None
        # in the surface's own pixels, whole ones, and back to the screen
        a0 = int((u0 - rx) * sw / rw)
        a1 = min(sw, math.ceil((u1 - rx) * sw / rw))
        b0 = int((v0 - ry) * sh / rh)
        b1 = min(sh, math.ceil((v1 - ry) * sh / rh))
        across = wide / SOURCE_WIDTH * view.zoom
        down = high / SOURCE_ROWS * view.zoom
        x0 = round(x + (rx + a0 * rw / sw - view.left) * across)
        x1 = round(x + (rx + a1 * rw / sw - view.left) * across)
        y0 = round(y + (ry + b0 * rh / sh - view.top) * down)
        y1 = round(y + (ry + b1 * rh / sh - view.top) * down)
        piece = surface.subsurface((a0, b0, a1 - a0, b1 - b0))
        return scale(piece, (max(1, x1 - x0), max(1, y1 - y0))), (x0, y0)

    def traced(self, found):
        """The image to trace, as it is, or why it will not read."""
        if found not in self.images:
            try:
                self.images[found] = self.pygame.image.load(found).convert()
            except (self.pygame.error, OSError) as e:
                self.images[found] = e
        return self.images[found]

    def draw(self):
        pygame, viewer, screen = self.pygame, self.viewer, self.screen
        caption = f"regac draw {os.path.basename(self.path)}" + (
            " *" if viewer.unsaved() else "")
        if caption != self.caption:     # a star while something is not saved
            pygame.display.set_caption(caption)
            self.caption = caption
        self.lay_out()
        layout = self.layout
        screen.fill(BACKGROUND)
        screen.fill(viewer.steps.border(), layout.frame)
        screen.set_clip(pygame.Rect(layout.picture))
        self.lay(("picture", viewer.version, id(viewer.steps),
                  viewer.steps.count, viewer.highlight),
                 picture_surface(pygame, viewer),
                 (0, 0, SOURCE_WIDTH, SOURCE_ROWS), pygame.transform.scale)
        # the image being traced, over the picture and half seen through
        found = viewer.trace_file() if viewer.trace_on else None
        image = self.traced(found) if found else None
        if isinstance(image, Exception):
            viewer.error = _("{image} will not read: {error}",
                             image=os.path.basename(found), error=image)
        elif image:
            wide, high = image.get_size()
            scale = min(SOURCE_WIDTH / wide, SOURCE_ROWS / high)
            where = ((SOURCE_WIDTH - wide * scale) / 2,
                     (SOURCE_ROWS - high * scale) / 2, wide * scale,
                     high * scale)
            image.set_alpha(round(viewer.trace_alpha * 255))
            self.lay(("trace", found, viewer.trace_alpha), image, where,
                     pygame.transform.smoothscale)
        # the points that can be dragged, and what is being drawn
        if viewer.tool == SELECT:
            for _step, _which, point in viewer.handles():
                x, y = self.on_screen(point)
                pygame.draw.rect(screen, HANDLE, (x - 3, y - 3, 7, 7), 1)
        if viewer.dragging and self.pointer:
            pygame.draw.circle(screen, RUBBER,
                               self.on_screen(viewer.snapped(self.pointer)), 5, 1)
        if viewer.pending and self.pointer:
            a = self.on_screen(viewer.pending)
            b = self.on_screen(viewer.snapped(self.pointer))
            if viewer.tool == "LINE":
                pygame.draw.line(screen, RUBBER, a, b)
            elif viewer.tool == "RECT":
                pygame.draw.rect(screen, RUBBER, (min(a[0], b[0]), min(a[1], b[1]),
                                                  abs(b[0] - a[0]) + 1,
                                                  abs(b[1] - a[1]) + 1), 1)
            elif viewer.tool == "ELLIPSE":
                rx, ry = abs(b[0] - a[0]), abs(b[1] - a[1])
                if rx and ry:
                    pygame.draw.ellipse(screen, RUBBER,
                                        (a[0] - rx, a[1] - ry, 2 * rx, 2 * ry), 1)
        screen.set_clip(None)
        self.draw_buttons()
        self.draw_list()
        self.draw_said()
        pygame.display.flip()

    def lit(self, name):
        viewer = self.viewer
        return {"save": viewer.unsaved() or viewer.outside,
                "snap": viewer.snap, "light": viewer.highlight,
                "trace": viewer.trace_on,
                "time": bool(viewer.measuring)}.get(name, viewer.tool == name)

    def draw_buttons(self):
        pygame = self.pygame
        over = self.layout.button_at(self.mouse)
        for button, rect in self.layout.buttons:
            if button[2] is not None:
                colour = (BUTTON_ON if self.lit(button[0]) else
                          BUTTON_HOVER if button is over else BUTTON)
                pygame.draw.rect(self.screen, colour, rect, border_radius=4)
            text = self.font.render(self.label(button), True, TEXT)
            x, y, w, h = rect
            self.screen.blit(text, (x + (w - text.get_width()) // 2,
                                    y + (h - text.get_height()) // 2))

    def draw_list(self):
        viewer, screen, layout = self.viewer, self.screen, self.layout
        x, y, wide, high = layout.list
        screen.fill(LIST_BACKGROUND, layout.list)
        rows = [_("start: nothing drawn")] + viewer.listed()
        cursor = viewer.steps.count
        seen = layout.rows()
        if cursor != self.followed:     # the cursor moved: the list goes too
            self.followed = cursor
            if not self.list_top <= cursor < self.list_top + seen:
                self.list_top = max(0, cursor - seen // 2)
        self.list_top = max(0, min(self.list_top, len(rows) - seen))
        cautioned = {step for step, _said in viewer.cautions()
                     if step is not None}
        screen.set_clip(self.pygame.Rect(layout.list))
        for row in range(self.list_top, min(len(rows), self.list_top + seen)):
            top = y + (row - self.list_top) * self.line
            if row == cursor:
                screen.fill(CURSOR_ROW, (x, top, wide, self.line))
            colour = (CAUTION if row - 1 in cautioned else
                      TEXT if row <= cursor else DIM)
            screen.blit(self.font.render(rows[row], True, colour),
                        (x + GAP, top))
        screen.set_clip(None)

    def draw_said(self):
        viewer = self.viewer
        x, y = self.layout.said

        def say(text, colour):
            nonlocal y
            if text:
                self.screen.blit(self.font.render(text, True, colour), (x, y))
            y += self.line

        where = viewer.where()
        if self.pointer:
            where += f"    x {self.pointer[0]}  y {self.pointer[1]}"
        if self.view.zoom > 1:
            where += "    " + _("zoom x{zoom}", zoom=self.view.zoom)
        say(where, TEXT)
        over = self.layout.button_at(self.mouse)
        if self.typing is not None:
            doing = (_("write an order: {typing}_", typing=self.typing)
                     if self.changing is None else
                     _("change the order: {typing}_", typing=self.typing))
        elif over and over[2]:
            doing = _(over[2])
        else:
            tool = _("move") if viewer.tool == SELECT else viewer.tool
            what = SECOND[viewer.tool] if viewer.pending else WHAT_NEXT[viewer.tool]
            doing = f"{tool}: {_(what)}" + (_("  (snapping to cells)")
                                            if viewer.snap else "")
        say(doing, RUBBER)
        say("  |  ".join(text for text in (viewer.trace_said(), viewer.imported)
                         if text), HANDLE)
        # the cautions: how many, and the one about the order at the cursor
        said = viewer.cautions()
        here = [what for step, what in said
                if step is not None and step == viewer.steps.count - 1]
        many = sum(1 for step, _what in said if step is not None)
        whole = [what for step, what in said if step is None]
        say(_("cautions: {many}", many=many)
            + (_("  (n goes to the next)") if many else "")
            + ("  |  " + whole[0] if whole else ""), TEXT)
        say(here[0] if here else "", CAUTION)
        text, bad = viewer.time_said()
        say(text, (TIME_OK, CAUTION, ERROR)[bad])
        say(viewer.error or "", ERROR)


def run(path, picture=None, machine=None, scale=3, trace=None, svg=None):
    """The window, until it is closed: see Window."""
    Window(path, picture, machine, scale, trace, svg).run()


def picture_surface(pygame, viewer):
    """The picture as the device has it, the last order lit up if asked."""
    rows = viewer.steps.rgb()
    if viewer.highlight:
        laid = viewer.steps.laid()
        if laid:
            rows = [list(row) for row in rows]
            for x, y in laid:
                rows[y][x] = HIGHLIGHT
    wide, high = len(rows[0]), len(rows)
    data = bytes(value for row in rows for pixel in row for value in pixel)
    return pygame.image.frombuffer(data, (wide, high), "RGB")
