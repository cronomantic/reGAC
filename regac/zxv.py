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
"""An adventure turned into a program in ZX-V's own BASIC.

Decided by the user: not an interpreter that reads the database, but each
adventure converted, so that it can be read and changed in the machine's
editor.  The listing is zxv/game.bas and zxv/picture.bas, which are the same
for every adventure, and what is written here: the adventure's tables as DATA,
its texts as lines that leave them in a string, and its conditions as BASIC.

What a condition does is the machine's, z80/common/conditions.asm and
opcodes.asm, and not runGAC.py's where the two differ.  A table becomes one
procedure.  Its stack is followed here, while converting, so that what the
machine works out on the stack -- VERB 7 AND NOUN 2 -- comes out as one BASIC
expression, VB=7 AND (N1=2 OR N2=2); whatever is still on that stack when an
order that changes the game comes along is put into a local variable first,
so that it is worked out when the machine would have worked it out.

A condition whose question comes first and whose orders can all go on one
line is one line, IF ... THEN ...: most of them are.  The rest are a line that
jumps over the condition when the answer is no, and its orders after it.  The
memory a program has is about 94K and a large adventure takes most of it, so
what goes into a line is counted.

Alongside the listing goes a file of bytes, loaded at 40000: the adventure's
letters for CHARS, its accented ones as the user defined graphics, and the
pictures as the database has them for a Spectrum, which zxv/picture.bas draws.

Line numbers: the shared part takes up to 4499, the DATA starts at 4500, the
texts at 5000 -- message n at 5000+n, the word for nothing at 5299, a room's
description at 5300 and its place among the rooms, object n's name at 5600+n
-- noise n's steps at 5900+n, and the condition tables at 6000.
"""

import os

from .binary import Database
from .glyphs import glyph_for
from .i18n import _
from .srcparse import BOTH, NOISE, a_noise
from .text import (ASCII_FIRST, ASCII_LAST, HOLE_COUNTER, HOLE_OBJECT,
                   HOLE_TURNS, INK_CHAR, SPECIALS, command_at, expand, typed)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHARED = ("game.bas", "picture.bas")

DATA_AT = 40000
UDG_FIRST = 144
UDG_COUNT = 21
GRAPHICS_AT = DATA_AT + 1024            # where picture.bas is told they are

DATA_LINE = 4500
MESSAGE_LINE = 5000
NOTHING_LINE = 5299
ROOM_LINE = 5300
NAME_LINE = 5600
NOISE_LINE = 5900
TABLE_LINE = 6000
LAST_LINE = 9999

LINE_ROOM = 240                         # how long a line is let grow
LOCALS = 15                             # LOCAL takes sixteen, and dp is one
PROC_DEPTH = 8

CARRIED = 255
MSG_OKAY = 254


class ConvertError(Exception):
    pass


# -- characters ------------------------------------------------------------

class Letters:
    """Where each character of the adventure goes on ZX-V.  ASCII keeps its
    code, which CHARS draws with the adventure's own letters; the accented
    ones the adventure uses go to the user defined graphics, in the order the
    fixed character set has them, because the BASIC has no codes of its own
    for them.  See regac/text.py."""

    def __init__(self, texts):
        used = set()
        for text in texts:
            used.update(text)
        specials = [c for c in SPECIALS if c in used]
        if len(specials) > UDG_COUNT:
            raise ConvertError(_(
                "the adventure uses {count} letters outside ASCII and ZX-V has "
                "room for {room}: {letters}", count=len(specials),
                room=UDG_COUNT, letters="".join(specials)))
        self.udg = {c: UDG_FIRST + n for n, c in enumerate(specials)}

    def code(self, char):
        if char in self.udg:
            return self.udg[char]
        point = ord(char)
        if ASCII_FIRST <= point <= ASCII_LAST:
            return point
        raise ConvertError(_("there is no place on ZX-V for {char!r}",
                             char=char))

    def literal(self, chars):
        """A string of the BASIC, quotes and all, as bytes of the listing.
        A .bas is UTF-8, except that a user defined graphic is a byte on its
        own, which is how the machine writes one; ZX-V's 96 and 127 are £ and
        ©, so that is how those two are written."""
        out = bytearray(b'"')
        for char in chars:
            code = self.code(char)
            if code == ord('"'):
                out += b'""'
            elif code == 96:
                out += "£".encode("utf-8")
            elif code == 127:
                out += "©".encode("utf-8")
            else:
                out.append(code)
        out += b'"'
        return bytes(out)


def data_file(ddb, letters):
    """The font, the user defined graphics and the pictures, as one file."""
    source = ddb.get("font") or []
    out = bytearray()
    for code in range(ASCII_FIRST, ASCII_LAST + 1):
        out += glyph_for(chr(code), source) or bytes(8)
    by_code = {code: char for char, code in letters.udg.items()}
    for n in range(UDG_COUNT):
        char = by_code.get(UDG_FIRST + n)
        out += (glyph_for(char, source) if char else None) or bytes(8)
    out += bytes(GRAPHICS_AT - DATA_AT - len(out))
    out += Database(ddb, machine="spectrum48").graphics()
    return bytes(out)


# -- a listing, as bytes ---------------------------------------------------

class Listing:
    def __init__(self):
        self.lines = {}

    def put(self, number, *statements):
        if number in self.lines:
            raise ConvertError(_("line {n} written twice", n=number))
        if number > LAST_LINE:
            raise ConvertError(_("the adventure needs more lines than the "
                                 "BASIC has"))
        body = b": ".join(s if isinstance(s, bytes) else s.encode("ascii")
                          for s in statements)
        if len(body) > 1000:
            raise ConvertError(_("line {n} comes out longer than a line can "
                                 "be", n=number))
        self.lines[number] = body

    def text(self):
        return b"".join(b"%d %s\n" % (n, self.lines[n])
                        for n in sorted(self.lines))


def data_lines(listing, start, items, letters, end):
    """Values for DATA, as many to a line as fit, from line `start`."""
    number = start
    line = []
    size = 0
    for item in items:
        value = letters.literal(item) if isinstance(item, str) else b"%d" % item
        if line and size + len(value) > LINE_ROOM:
            listing.put(number, b"DATA " + b",".join(line))
            number += 1
            line, size = [], 0
        line.append(value)
        size += len(value) + 1
    if line:
        listing.put(number, b"DATA " + b",".join(line))
        number += 1
    if number > end:
        raise ConvertError(_("the adventure's tables take more lines than "
                             "there are for them"))
    return number


# -- noises ----------------------------------------------------------------
#
# Decided by the user: with the AY.  The machines make a noise one half wave at
# a time, z80/common/beep.asm on a speaker and ay.asm on a chip, and BASIC is
# far too slow for that; what it can do is put a period into the chip once a
# frame.  So the noise is played here, wave by wave, the way the speaker
# engine plays it on a Spectrum, and what the chip should be sounding at the
# start of each frame is what goes into the listing.  The same table, the same
# length and the same notes; a sweep comes out in steps of a sixtieth of a
# second, which is three to six of them for the five noises below.

# The five every adventure has when it names none of its own: the table in
# z80/common/effects.asm, held to it by tests/test_game_zxv.py.
NOISES = [(200, 150, -1, 0), (60, 150, 1, 0), (250, 100, 0, 2),
          (30, 110, 2, 1), (60, 200, 0, 2)]

SPECTRUM_HZ = 3500000
STEP_CYCLES = 16                        # a step of beep.asm's waiting loop
FLIP_CYCLES = 100                       # and the rest of one turn of it
AY_HZ = 1773447.5                       # ZX-V's AY, the 128's clock
FRAME_HZ = 60                           # what WAIT waits for

# Register seven turns things off with a one: channel A's tone is bit nought
# and its noise bit three, and B and C stay off, as in z80/common/ay.asm.
MIXERS = {NOISE: 0b00110111, BOTH: 0b00110110}
TONE_ONLY = 0b00111110


def noise_steps(pitch, waves, step, out_of):
    """What register seven is to hold, and the chip's tone and noise periods
    at the start of every frame the noise lasts."""
    when = []
    clock = 0
    for _ in range(waves):
        when.append((clock, pitch))
        clock += STEP_CYCLES * max(pitch, 1) + FLIP_CYCLES
        # it stops at the ends rather than going round, as the machines do
        pitch = max(1, min(255, pitch + step))
    frames = max(1, round(clock * FRAME_HZ / SPECTRUM_HZ))
    steps = []
    wave = 0
    for frame in range(frames):
        at = frame * SPECTRUM_HZ / FRAME_HZ
        while wave + 1 < len(when) and when[wave + 1][0] <= at:
            wave += 1
        pitch = when[wave][1] if when else 1
        # Half a wave of `pitch` steps: a whole one is twice that many
        # cycles, and the chip's period is sixteen of its own.
        tone = round(2 * pitch * STEP_CYCLES * AY_HZ / SPECTRUM_HZ / 16)
        # The hiss walks with the pitch as on a chip of a million cycles,
        # the same number shifted down three, at this chip's speed.
        hiss = max(1, min(31, round((pitch >> 3) * AY_HZ / 1000000)))
        steps.append((max(1, min(4095, tone)), hiss))
    return MIXERS.get(out_of, TONE_ONLY), steps


# -- texts -----------------------------------------------------------------

def text_statements(text, target, letters, names):
    """The statements that leave `text` in `target`, its holes filled with
    what they hold when it is printed.  An object's name is the line that
    leaves it in n$, so a text that names one is built in steps."""
    expanded = expand(text)
    pieces = []                     # expressions to join, as bytes
    out = []
    run = []

    def flush_run():
        if run:
            pieces.append(letters.literal("".join(run)))
            run.clear()

    def assign():
        out.append(b"LET " + target + b"="
                   + (b"+".join(pieces) if pieces else b'""'))

    at = 0
    while at < len(expanded):
        char = expanded[at]
        if char != INK_CHAR:
            run.append(char)
            at += 1
            continue
        which, value, size = command_at(expanded, at)
        at += size
        flush_run()
        if which == INK_CHAR:
            pieces.append(b'CHR$ 1+"%c"' % (48 + value))
        elif which == HOLE_COUNTER:
            pieces.append(b"STR$ n(%d)" % (value + 1))
        elif which == HOLE_TURNS:
            pieces.append(b"STR$ (n(128)*256+n(127))")
        elif which == HOLE_OBJECT:
            # what is there so far goes in first, then the name
            assign()
            pieces = [target]
            if value in names:
                out.append(b"GO SUB %d" % (NAME_LINE + value))
                pieces.append(b"n$")
    flush_run()
    assign()
    return out


# -- expressions -----------------------------------------------------------
#
# How tightly each kind binds, as the BASIC has it: an expression gets
# brackets only where the one around it would otherwise take it apart.

ATOM, MUL, ADD, CMP, NOT, AND, OR = 11, 8, 6, 5, 4, 3, 2


class Value:
    def __init__(self, expr, prec, number=None, boolean=False):
        self.expr = expr
        self.prec = prec
        self.number = number            # what it is, when it is a constant
        self.boolean = boolean          # whether it can only be 0 or 1

    @property
    def is_const(self):
        return self.number is not None

    @property
    def is_bool(self):
        return self.boolean or self.number in (0, 1)

    def at(self, prec):
        """As the operand of something that binds at `prec`."""
        return self.expr if self.prec >= prec else "(%s)" % self.expr


def const(n):
    return Value(str(n), ATOM, number=n)


def yes_no(expr, prec):
    return Value(expr, prec, boolean=True)


def binary(a, op, b, prec, boolean=False):
    """a op b, left to right: the right hand side binds one tighter."""
    return Value("%s%s%s" % (a.at(prec), op, b.at(prec + 1)), prec,
                 boolean=boolean)


# -- conditions ------------------------------------------------------------

class Condition:
    """What one condition comes to: its pieces in order, as ("if", value),
    ("do", statement), ("cut", statement) for one that ends its line because
    it holds an IF of its own, and ("exit", statement) for one that leaves the
    table, after which nothing of the condition runs."""

    def __init__(self):
        self.items = []

    def ends_the_turn(self):
        return bool(self.items) and self.items[-1][0] == "exit"


class Table:
    """One condition table, as one procedure."""

    def __init__(self, conv, name, code, wants_it):
        self.conv = conv
        self.name = name
        self.code = code
        self.wants_it = wants_it        # does anything look at it= afterwards
        self.conditions = []
        self.temps = 0

    # -- the stack, while one condition is being converted

    def push(self, value):
        self.stack.append(value)

    def pop(self):
        return self.stack.pop() if self.stack else const(0)

    def temp(self):
        if self.free:
            return self.free.pop()
        self.temps += 1
        if self.temps > LOCALS:
            raise ConvertError(_("a condition of {table} keeps more on its "
                                 "stack than the BASIC can hold",
                                 table=self.name))
        return "s%d" % self.temps

    def settle(self):
        """Before anything that changes the game: what the stack holds is
        worked out now, as the machine worked it out when it was pushed."""
        for n, value in enumerate(self.stack):
            if not value.is_const and not value.expr.startswith("s"):
                name = self.temp()
                self.cond.items.append(("do", "LET %s=%s" % (name, value.expr)))
                self.stack[n] = Value(name, ATOM, boolean=value.boolean)

    def act(self, *statements, kind="do"):
        self.settle()
        for n, statement in enumerate(statements):
            last = n == len(statements) - 1
            self.cond.items.append((kind if last else "do", statement))

    def ends_turn(self):
        """After an order that may end the turn, and with it the table."""
        self.cond.items.append(("cut", "IF dn THEN GO TO EXIT"))

    # -- indexes, guarded where they are not known

    def obj(self, v):
        if v.is_const:
            return "%d" % ((v.number if 0 < v.number <= self.conv.top_object
                            else 0) + 1)
        x = v.at(ADD)
        return "(%s AND %s>0 AND %s<=mo)+1" % (x, x, x)

    def flag(self, v):
        if v.is_const:
            return "%d" % ((v.number & 255) + 1)
        x = v.at(ATOM)
        return "%s-256*INT (%s/256)+1" % (x, x)

    def counter(self, v):
        """The counter's place in n(); 129, which n() also has, stands for a
        counter there is not."""
        if v.is_const:
            return "%d" % (v.number + 1 if 0 <= v.number < 128 else 129)
        x = v.at(ATOM)
        return "(%s+1 AND %s>=0 AND %s<128)+(129 AND (%s<0 OR %s>=128))" % (
            (x,) * 5)

    def byte(self, v):
        """The low eight bits, which is what a counter or a weight keeps."""
        if v.is_const:
            return "%d" % (v.number & 255)
        x = v.at(ATOM)
        return "%s-256*INT (%s/256)" % (x, x)

    # -- converting

    def compile(self):
        self.stack, self.free = [], []
        self.cond = Condition()
        for instruction in self.code:
            self.one(instruction[0], instruction[1:])
        if self.cond.items:
            self.conditions.append(self.cond)

    def one(self, op, args):
        conv = self.conv
        push, pop = self.push, self.pop
        if op == "PUSH":
            push(const(args[0]))
        elif op == "IF":
            self.cond.items.append(("if", pop()))
        elif op == "END":
            self.conditions.append(self.cond)
            self.cond = Condition()
            self.stack = []
            self.free = ["s%d" % n for n in range(self.temps, 0, -1)]
        elif op in ("AND", "OR"):
            b, a = pop(), pop()
            if a.is_bool and b.is_bool:
                push(binary(a, " %s " % op, b, AND if op == "AND" else OR,
                            boolean=True))
            else:
                self.bits(a, b, 1 if op == "AND" else 2)
        elif op == "XOR":
            b, a = pop(), pop()
            if a.is_bool and b.is_bool:
                push(binary(a, "<>", b, CMP, boolean=True))
            else:
                self.bits(a, b, 3)
        elif op == "NOT":
            push(yes_no("NOT %s" % pop().at(CMP), NOT))
        elif op in ("<", ">", "="):
            b, a = pop(), pop()
            push(binary(a, op, b, CMP, boolean=True))
        elif op in ("+", "-"):
            b, a = pop(), pop()
            push(binary(a, op, b, ADD))
        elif op == "VERB":
            push(yes_no("vb=%s" % pop().at(CMP + 1), CMP))
        elif op == "ADVE":
            push(yes_no("av=%s" % pop().at(CMP + 1), CMP))
        elif op == "NOUN":
            x = pop().at(CMP + 1)
            push(yes_no("n1=%s OR n2=%s" % (x, x), OR))
        elif op == "AT":
            push(yes_no("lc=%s" % pop().at(CMP + 1), CMP))
        elif op in ("HERE", "CARR", "AVAI", "AVAIL"):
            v = pop()
            if v.is_const and v.number not in conv.objects:
                push(const(0))
                return
            i = self.obj(v)
            if op == "HERE":
                where = yes_no("o(%s)=lc" % i, CMP)
            elif op == "CARR":
                where = yes_no("o(%s)=255" % i, CMP)
            else:
                where = yes_no("o(%s)=255 OR o(%s)=lc" % (i, i), OR)
            if v.is_const:
                push(where)
            else:
                push(yes_no("h(%s)>=0 AND %s" % (i, where.at(AND + 1)), AND))
        elif op == "IN":
            r, o = pop(), pop()
            if o.is_const and o.number not in conv.objects:
                push(const(0))
                return
            i = self.obj(o)
            test = "o(%s)=%s" % (i, r.at(CMP + 1))
            if o.is_const:
                push(yes_no(test, CMP))
            else:
                push(yes_no("h(%s)>=0 AND %s" % (i, test), AND))
        elif op == "SET?":
            push(yes_no('m$(%s)="1"' % self.flag(pop()), CMP))
        elif op == "RES?":
            push(yes_no('m$(%s)<>"1"' % self.flag(pop()), CMP))
        elif op == "EQU?":
            c, v = pop(), pop()
            if c.is_const and not 0 <= c.number < 128:
                push(const(0))
            else:
                push(yes_no("n(%s)=%s" % (self.counter(c), v.at(CMP + 1)), CMP))
        elif op == "CTR":
            c = pop()
            if c.is_const and not 0 <= c.number < 128:
                push(const(0))
            else:
                push(Value("n(%s)" % self.counter(c), ATOM))
        elif op == "ROOM":
            push(Value("lc", ATOM))
        elif op == "TURN":
            push(Value("n(128)*256+n(127)", ADD))
        elif op == "NO1":
            push(Value("n1", ATOM))
        elif op == "NO2":
            push(Value("n2", ATOM))
        elif op == "VBNO":
            push(Value("vb", ATOM))
        elif op == "WITH":
            push(const(CARRIED))
        elif op == "WEIG":
            v = pop()
            if v.is_const:
                weight = conv.objects.get(v.number, {}).get("weight", 0)
                push(const(weight if v.number in conv.objects else 0))
            else:
                i = self.obj(v)
                push(Value("h(%s) AND h(%s)>0" % (i, i), AND))
        elif op == "RAND":
            v = pop()
            self.settle()
            name = self.temp()
            self.cond.items.append(("do", "LET %s=INT (RND*%s)" % (
                name, v.at(MUL + 1))))
            push(Value(name, ATOM))
        elif op == "CONN":
            v = pop()
            self.settle()
            name = self.temp()
            self.cond.items.append(("do", "PROC conn(%s)" % v.expr))
            self.cond.items.append(("do", "LET %s=cz" % name))
            push(Value(name, ATOM))
        # -- what changes the game
        elif op == "SET":
            self.act('LET m$(%s)="1"' % self.flag(pop()))
        elif op == "RESE":
            self.act('LET m$(%s)="0"' % self.flag(pop()))
        elif op == "CSET":
            c, v = pop(), pop()
            if c.is_const and not 0 <= c.number < 128:
                return
            self.act("LET n(%s)=%s" % (self.counter(c), self.byte(v)))
        elif op in ("INCR", "DECR"):
            c = pop()
            if c.is_const and not 0 <= c.number < 128:
                return
            i = self.counter(c)
            if op == "INCR":
                self.act("LET n(%s)=n(%s)+(n(%s)<255)" % (i, i, i))
            else:
                self.act("LET n(%s)=n(%s)-(n(%s)>0)" % (i, i, i))
        elif op in ("GET", "DROP", "BRIN", "FIND"):
            proc = {"GET": "coge", "DROP": "deja", "BRIN": "trae",
                    "FIND": "encuentra"}[op]
            self.act("PROC %s(%s)" % (proc, pop().expr))
            self.ends_turn()
        elif op == "SWAP":
            b, a = pop(), pop()
            self.act("PROC cambia(%s,%s)" % (a.expr, b.expr))
        elif op == "TO":
            r, o = pop(), pop()
            if o.is_const and o.number not in conv.objects:
                return
            self.act("LET o(%s)=%s" % (self.obj(o), r.expr))
        elif op == "OBJ":
            self.act("PROC nombre(%s)" % pop().expr)
        elif op == "DESC":
            self.act("PROC describe(%s)" % pop().expr)
        elif op == "LOOK":
            self.act("PROC describe(lc)")
        elif op == "GOTO":
            self.act("LET lc=%s" % pop().expr, "PROC describe(lc)")
        elif op == "MESS":
            v = pop()
            if not v.is_const or v.number in conv.messages:
                self.act("PROC di(%s)" % v.expr)
        elif op == "PRIN":
            self.act("PROC numero(%s)" % pop().expr)
        elif op == "LF":
            self.act("PROC linea")
        elif op == "LIST":
            self.act("PROC listado(%s)" % pop().expr)
        elif op == "OKAY":
            self.act("PROC di(%d)" % MSG_OKAY, "LET dn=1", "GO TO EXIT",
                     kind="exit")
        elif op == "WAIT":
            self.act("LET dn=1", "GO TO EXIT", kind="exit")
        elif op == "QUIT":
            self.act("PROC sales")
        elif op == "EXIT":
            self.act("LET ov=1", "LET dn=1")
        elif op == "HOLD":
            self.act("PROC espera(%s)" % pop().expr)
        elif op == "SAVE":
            self.act("PROC graba")
        elif op == "LOAD":
            self.act("PROC carga")
        elif op == "PICT":
            self.act("LET gr=1")
        elif op == "TEXT":
            self.act("LET gr=0", "LET tt=0")
        elif op == "STRE":
            self.act("LET mw=%s" % self.byte(pop()))
        elif op == "SOUND":
            self.act("PROC ruido(%s)" % pop().expr)
        elif op == "DRAW":
            self.act("PROC dibujo(%s)" % pop().expr)
        elif op == "DO":
            v = pop()
            self.settle()
            if v.is_const:
                if v.number not in conv.procs:
                    return
                call = "PROC hacer%d(dp+1)" % v.number
            else:
                call = "PROC hacer(%s,dp+1)" % v.expr
            self.cond.items.append(("cut", "IF dp<%d THEN %s" % (PROC_DEPTH,
                                                                   call)))
            self.ends_turn()
        elif op in ("NOP", "NOP29", "QUIET", "ENDTABLE", "OP0", "OP28",
                    "OP29", "MUSIC"):
            pass
        else:
            raise ConvertError(_("unknown opcode {name!r}", name=op))

    def bits(self, a, b, which):
        self.push(a)
        self.push(b)
        self.settle()
        b, a = self.pop(), self.pop()
        name = self.temp()
        self.cond.items.append(("do", "PROC bits(%s,%s,%d)" % (a.expr, b.expr,
                                                               which)))
        self.cond.items.append(("do", "LET %s=bz" % name))
        self.push(Value(name, ATOM))

    # -- laying it out

    def laid_out(self, condition):
        """The lines of one condition, each a list of statements; GO TO NEXT
        is the next condition and GO TO EXIT the end of the table."""
        items = condition.items
        it = self.wants_it and not condition.ends_the_turn()
        ifs = [n for n, (kind, _) in enumerate(items) if kind == "if"]
        orders = [s for kind, s in items if kind != "if"]
        cuts = [n for n, (kind, _) in enumerate(items) if kind == "cut"]
        if ifs == [0] and all(n == len(items) - 1 for n in cuts):
            statements = (["LET it=1"] if it else []) + orders
            if not statements:
                return []                   # a question nothing follows
            line = "IF %s THEN %s" % (items[0][1].expr, ": ".join(statements))
            if len(line) <= LINE_ROOM:
                return [[line]]
        lines = [[]]

        def close():
            if lines[-1]:
                lines.append([])

        for kind, what in items:
            if kind == "if":
                close()
                lines[-1].append("IF NOT %s THEN GO TO NEXT" % what.at(CMP))
                close()
                if it:
                    lines[-1].append("LET it=1")
                continue
            if sum(len(s) + 2 for s in lines[-1]) + len(what) > LINE_ROOM:
                close()
            lines[-1].append(what)
            if kind in ("cut", "exit"):
                close()
        return [line for line in lines if line]


class Converter:
    def __init__(self, ddb, name, log=False, script=False):
        self.ddb = ddb
        self.name = name
        self.log = log
        self.script = script
        self.messages = {int(k): v for k, v in ddb.get("messages", {}).items()}
        self.objects = {int(k): v for k, v in ddb.get("objects", {}).items()}
        self.rooms = {int(k): v for k, v in ddb.get("locations", {}).items()}
        self.procs = {int(k): v for k, v in (ddb.get("procs") or {}).items()}
        self.local = {int(k): v for k, v in ddb.get("lcs", {}).items()}
        if len(self.rooms) > NAME_LINE - ROOM_LINE - 1:
            raise ConvertError(_("ZX-V takes up to {most} rooms",
                                 most=NAME_LINE - ROOM_LINE - 1))
        if max(self.objects, default=0) > 255:
            raise ConvertError(_("ZX-V takes objects up to 255"))
        self.top_object = max(self.objects, default=0)
        self.noises = [a_noise(one) for one in ddb.get("sounds") or []]
        self.noises = self.noises or list(NOISES)
        if len(self.noises) >= TABLE_LINE - NOISE_LINE:
            raise ConvertError(_("ZX-V takes up to {most} noises",
                                 most=TABLE_LINE - NOISE_LINE - 1))
        # a room's description is on the line of its place in this order
        self.room_index = {n: i + 1 for i, n in enumerate(sorted(self.rooms))}
        texts = list(self.messages.values())
        texts += [o.get("name", "") for o in self.objects.values()]
        texts += [r.get("desc", "") for r in self.rooms.values()]
        texts.append(ddb.get("no_objs_msg", ""))
        texts += [c for c in ddb.get("punctuation", []) if c != "\0"]
        self.letters = Letters([expand(t) for t in texts])

    def shared(self):
        out = b""
        for name in SHARED:
            with open(os.path.join(ROOT, "zxv", name), encoding="utf-8") as f:
                out += f.read().encode("ascii")
        return out

    def listing(self):
        listing = Listing()
        self.put_data(listing)
        self.put_texts(listing)
        self.put_tables(listing)
        return self.shared() + listing.text()

    def put_data(self, listing):
        ddb = self.ddb
        punctuation = "".join(c for c in ddb.get("punctuation", [])
                              if c != "\0")
        items = [self.name + ".bin", self.name, ddb.get("init_loc", 1),
                 ddb.get("ink", 0), punctuation, int(self.log),
                 int(self.script)]
        separators = [typed(w).upper() for w in ddb.get("separators", [])]
        items += [len(separators)] + separators
        # The vocabulary in the machine's order: by kind, and within a kind
        # alphabetically by the word as it is written; see binary.py.
        kinds = []
        for key in ("verbs", "nouns", "adverbs"):
            kinds.append([(typed(w).upper(), n)
                          for w, n in sorted(ddb.get(key, {}).items())])
        kinds.append([(typed(w).upper(), 255) for w in ddb.get("pronouns", [])])
        words = [entry for kind in kinds for entry in kind]
        longest = max((len(w) for w, _ in words), default=1)
        items += [len(words), longest]
        start = 1
        for kind in kinds:
            items.append(start)
            start += len(kind)
        items.append(start)
        for word, number in words:
            items += [word, number]
        items += [len(self.objects), self.top_object]
        for n in sorted(self.objects):
            o = self.objects[n]
            items += [n, o.get("weight", 0), o.get("initial_loc", 0)]
        exits = sum(len(r.get("exits", [])) for r in self.rooms.values())
        small = [n for n in self.rooms if n <= 255]
        items += [len(self.rooms), exits, len(self.rooms) - len(small),
                  max(small, default=0)]
        for n in sorted(self.rooms):
            r = self.rooms[n]
            ways = r.get("exits", [])
            items += [n, r.get("graphic_id", 0), len(ways)]
            for way in ways:
                items += [way["dir"], way["dest"]]
        items.append(len(self.messages))
        items += sorted(self.messages)
        items.append(len(self.noises))
        data_lines(listing, DATA_LINE, items, self.letters, MESSAGE_LINE - 1)
        for n, noise in enumerate(self.noises, 1):
            mixer, steps = noise_steps(*noise)
            values = [mixer, len(steps)] + [v for one in steps for v in one]
            listing.put(NOISE_LINE + n,
                        b"DATA " + b",".join(b"%d" % v for v in values))

    def put_texts(self, listing):
        letters = self.letters
        names = set(self.objects)
        for n, text in sorted(self.messages.items()):
            if 0 <= n < 256:
                listing.put(MESSAGE_LINE + n, *text_statements(
                    text, b"t$", letters, names), b"RETURN")
        listing.put(NOTHING_LINE, *text_statements(
            self.ddb.get("no_objs_msg", ""), b"t$", letters, names), b"RETURN")
        for n, room in sorted(self.rooms.items()):
            listing.put(ROOM_LINE + self.room_index[n], *text_statements(
                room.get("desc", ""), b"t$", letters, names), b"RETURN")
        for n, obj in sorted(self.objects.items()):
            listing.put(NAME_LINE + n, *text_statements(
                obj.get("name", ""), b"n$", letters, names), b"RETURN")

    def put_tables(self, listing):
        number = TABLE_LINE
        # The high table's IF says nothing to anybody: the turn does not ask
        # after it.  The others say whether the order was taken.
        tables = [("alta", self.ddb.get("hpcs", []), False),
                  ("baja", self.ddb.get("lpcs", []), True)]
        tables += [("sala%d" % n, code, True)
                   for n, code in sorted(self.local.items())]
        tables += [("hacer%d" % n, code, True)
                   for n, code in sorted(self.procs.items())]
        for name, code, wants_it in tables:
            number = self.put_table(listing, number, name, code, wants_it)
        # which room's table, and which DO, by number
        number = self.put_switch(listing, number, "local", "lc",
                                 [(n, "sala%d" % n) for n in sorted(self.local)])
        if self.procs:
            number = self.put_switch(listing, number, "hacer", "r",
                                     [(n, "hacer%d" % n)
                                      for n in sorted(self.procs)],
                                     param="r,")

    def put_switch(self, listing, number, name, what, cases, param=""):
        listing.put(number, "DEF PROC %s(%sdp)" % (name, param))
        number += 1
        if cases:
            listing.put(number, "SELECT CASE %s" % what)
            number += 1
            for n, proc in cases:
                listing.put(number, "CASE %d: PROC %s(dp)" % (n, proc))
                number += 1
            listing.put(number, "END SELECT")
            number += 1
        listing.put(number, "END PROC")
        return number + 1

    def put_table(self, listing, number, name, code, wants_it):
        table = Table(self, name, code, wants_it)
        table.compile()
        laid = [table.laid_out(c) for c in table.conditions]
        head = ["DEF PROC %s(dp)" % name]
        if table.temps:
            head.append("LOCAL " + ",".join("s%d" % n
                                            for n in range(1, table.temps + 1)))
        # where each condition starts; an empty one starts where the next does
        at = number + len(head)
        starts = []
        for lines in laid:
            starts.append(at)
            at += len(lines)
        exit_line = at
        starts.append(exit_line)
        for n, text in enumerate(head):
            listing.put(number + n, text)
        for index, lines in enumerate(laid):
            following = starts[index + 1]
            for offset, statements in enumerate(lines):
                text = ": ".join(statements)
                text = text.replace("GO TO NEXT", "GO TO %d" % following)
                text = text.replace("GO TO EXIT", "GO TO %d" % exit_line)
                listing.put(starts[index] + offset, text)
        listing.put(exit_line, "END PROC")
        return exit_line + 1


def convert(ddb, name, log=False, script=False):
    """The listing and the file of bytes that go with it, for an adventure
    that will be on the card as `name`.bas and `name`.bin."""
    converter = Converter(ddb, name, log=log, script=script)
    return converter.listing(), data_file(ddb, converter.letters)
