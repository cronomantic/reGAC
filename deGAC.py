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
import sys
import os
import argparse
import json
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from regac.i18n import _, argparse_speaks  # noqa: E402
from regac.zxfiles import MediaError, memory_of  # noqa: E402


# Where each machine keeps the pointers to the tables.  The same interpreter
# was carried from one to the next, so the tables themselves are the same
# shape; only where they are found changes, and the pictures, which are drawn
# with each machine's own orders.
MACHINES = {
    "spectrum": {
        "model": "SPECTRUM",
        "punctuation": 0xA1E5,
        "nouns": 0xA51F,
        "adverbs": 0xA521,
        "objects": 0xA523,
        "rooms": 0xA525,
        "hpcs": 0xA527,
        "lcs": 0xA529,
        "lpcs": 0xA52B,
        "messages": 0xA52D,
        "graphics": 0xA52F,
        "tokens": 0xA531,
        "startroom": 0xA54D,
        "verbs": 0xA54F,
        "dbase": 0xA1E5,
        "min_ram": 0x4000,
        "max_ram": 0xFFFF,
        "pictures": "spectrum",
        "font": True,
    },
    "cpc": {
        "model": "CPC",
        "punctuation": 0x210C,
        "nouns": 0x4000,
        "adverbs": 0x4002,
        "objects": 0x4004,
        "rooms": 0x4006,
        "hpcs": 0x4008,
        "lcs": 0x400A,
        "lpcs": 0x400C,
        "messages": 0x400E,
        "graphics": 0x4012,
        "tokens": 0x4014,
        "startroom": 0x4018,
        "verbs": 0x4100,
        "dbase": 0x210C,
        "min_ram": 0x0000,
        "max_ram": 0xFFFF,
        "pictures": "amstrad",
        # The Amstrad's GAC keeps no letters of its own: it printed with the
        # firmware's, which are in the machine's ROM and not ours to carry.
        "font": False,
    },
    "c64": {
        "model": "C64",
        "punctuation": 0x7EBF,
        "nouns": 0x0002,
        "adverbs": 0x0004,
        "objects": 0x0006,
        "rooms": 0x0008,
        "hpcs": 0x000A,
        "lcs": 0x000C,
        "lpcs": 0x000E,
        "messages": 0x0010,
        "graphics": 0x0012,
        "tokens": 0x0014,
        "startroom": 0xA54D,
        "verbs": 0x0856,
        "dbase": 0x0002,
        "min_ram": 0x0000,
        "max_ram": 0xFFFF,
        "pictures": "amstrad",
        "font": False,
    },
}

MACHINE = MACHINES["spectrum"]

PUNCTUATION_ADDR = MACHINE["punctuation"]
NOUNS_ADDR = MACHINE["nouns"]
ADVERBS_ADDR = MACHINE["adverbs"]
OBJECTS_ADDR = MACHINE["objects"]
ROOMS_ADDR = MACHINE["rooms"]
HPCS_ADDR = MACHINE["hpcs"]
LCS_ADDR = MACHINE["lcs"]
LPCS_ADDR = MACHINE["lpcs"]
MESSAGES_ADDR = MACHINE["messages"]
GRAPHICS_ADDR = MACHINE["graphics"]
TOKENS_ADDR = MACHINE["tokens"]
STARTROOM_ADDR = MACHINE["startroom"]
VERBS_ADDR = MACHINE["verbs"]
DBASE_ADDR = MACHINE["dbase"]
MINRAM = MACHINE["min_ram"]
MAXRAM = MACHINE["max_ram"]

# The picture a room shows is 128 rows tall on every machine.  The Spectrum
# counts its y from the bottom of the screen, so a picture lives between 48
# and 175; the Amstrad counts from the bottom of the picture itself.  Ours is
# written the Spectrum's way, so the others are moved up to meet it.
PICTURE_BOTTOM = 48


# The tables a table of pointers holds, in the order they are in memory, which
# is also the order their contents follow one another through the database.
TABLES = ("nouns", "adverbs", "objects", "rooms", "hpcs", "lcs", "lpcs",
          "messages", "graphics", "tokens")


def use_machine(name):
    """Point the decompiler at one machine's tables."""
    global MACHINE, PUNCTUATION_ADDR, NOUNS_ADDR, ADVERBS_ADDR, OBJECTS_ADDR
    global ROOMS_ADDR, HPCS_ADDR, LCS_ADDR, LPCS_ADDR, MESSAGES_ADDR
    global GRAPHICS_ADDR, TOKENS_ADDR, STARTROOM_ADDR, VERBS_ADDR, DBASE_ADDR
    global MINRAM, MAXRAM
    MACHINE = MACHINES[name]
    PUNCTUATION_ADDR = MACHINE["punctuation"]
    NOUNS_ADDR = MACHINE["nouns"]
    ADVERBS_ADDR = MACHINE["adverbs"]
    OBJECTS_ADDR = MACHINE["objects"]
    ROOMS_ADDR = MACHINE["rooms"]
    HPCS_ADDR = MACHINE["hpcs"]
    LCS_ADDR = MACHINE["lcs"]
    LPCS_ADDR = MACHINE["lpcs"]
    MESSAGES_ADDR = MACHINE["messages"]
    GRAPHICS_ADDR = MACHINE["graphics"]
    TOKENS_ADDR = MACHINE["tokens"]
    STARTROOM_ADDR = MACHINE["startroom"]
    VERBS_ADDR = MACHINE["verbs"]
    DBASE_ADDR = MACHINE["dbase"]
    MINRAM = MACHINE["min_ram"]
    MAXRAM = MACHINE["max_ram"]


def tables_look_right(sysram, name):
    """Whether a machine's pointers point anywhere sensible.

    What they point at lies one piece after another through the database, so
    the pointers climb, and none of them can point at anything before the
    database itself.  A weak test, but a wrong one is loud, and the way to
    get it wrong is to lay a memory image somewhere the machine would not
    have laid it, which reads as an adventure with one noun in it.
    """
    entry = MACHINES[name]
    last = entry["dbase"]
    for table in TABLES:
        at = entry[table]
        if not 0 <= at < len(sysram) - 1:
            return False
        pointer = sysram[at] | sysram[at + 1] << 8
        if not last < pointer <= 0xFFFF:
            return False
        last = pointer
    return True


def settled(sysram, name):
    """Take the machine, and say so if its tables are not where they should
    be, which means the image is not laid where the machine lays it."""
    use_machine(name)
    if not tables_look_right(sysram, name):
        print(_("The {machine} tables at ${address} do not look like "
                "pointers; is this image laid where the machine would have "
                "it?", machine=name,
                address=f"{MACHINES[name]['nouns']:04X}"), file=sys.stderr)
    return sysram


def dir_path(string):
    """_summary_

    Args:
        string (_type_): _description_

    Raises:
        NotADirectoryError: _description_

    Returns:
        _type_: _description_
    """
    if os.path.isdir(string):
        return string
    else:
        raise NotADirectoryError(string)


def file_path(string):
    """_summary_

    Args:
        string (_type_): _description_

    Raises:
        FileNotFoundError: _description_

    Returns:
        _type_: _description_
    """
    if os.path.isfile(string):
        return string
    else:
        raise FileNotFoundError(string)


def valid_path(string):
    """_summary_

    Args:
        string (_type_): _description_

    Raises:
        NotADirectoryError: _description_

    Returns:
        _type_: _description_
    """
    # a name with no folder in it is in the one it is run from
    if os.access(os.path.dirname(string) or ".", os.W_OK):
        return string
    else:
        raise NotADirectoryError(string)


def load_file(file_path, machine=None):
    """The 64K the machine had, and which machine it was.

    The Amstrad and Commodore snapshots say so at the front.  A Spectrum's
    snapshots and tapes -- .sna, .z80, .szx, .tap, .tzx -- are read by
    regac/zxfiles.py, which knows them by their marks, their names and their
    sizes.  A plain memory image, which is what comes off an Amstrad disk,
    says nothing at all, so that one has to be told.
    """
    with open(file_path, "rb") as file:
        blob = file.read()

    if blob[:8] == b"MV - SNA":
        # A CPCEMU snapshot: a header of 256 bytes and then the memory.
        return settled(list(blob[0x100:0x100 + 0x10000]) + [0] * 0x10000,
                       machine or "cpc")

    if blob[:19] == b"VICE Snapshot File":
        # Untested: written from the reference decompiler, which looks for the
        # block of memory by name and takes what follows it.
        at = blob[:256].find(b"C64MEM")
        if at < 0:
            sys.exit(_("No C64MEM block in that snapshot"))
        return settled(list(blob[at + 0x1A:at + 0x1A + 0x10000]) + [0] * 0x10000,
                       machine or "c64")

    if machine in (None, "spectrum"):
        # A Spectrum's snapshots and tapes, whichever way they are written:
        # see regac/zxfiles.py.
        try:
            memory, kind = memory_of(blob, file_path)
        except (MediaError, ValueError, IndexError, zlib.error) as e:
            sys.exit(_("ERROR: {name}: {what}", name=file_path, what=e))
        if memory is not None:
            print(_("Read as a Spectrum {kind}", kind=kind))
            return settled(list(memory), "spectrum")

    if len(blob) >= 0x10000:
        # A plain image of the memory, where a byte's address is where it sits
        if machine is None:
            sys.exit(_("Say which machine that memory image is from, with "
                       "-m"))
        return settled(list(blob[:0x10000]), machine)

    sys.exit(_("ERROR: {name} is neither a Spectrum snapshot or tape nor an "
               "Amstrad or Commodore snapshot; a plain image of the memory "
               "has to be 64K, and -m say which machine", name=file_path))


def peek1(sysram, addr):
    # Addresses are 16 bit and wrap round, as they do on the Z80 itself.  The
    # token table of some adventures runs past the top of memory and relies on
    # it.
    addr &= MAXRAM
    if addr < MINRAM:
        return 0xFF
    return sysram[addr]


def peek2(sysram, addr):
    addr &= MAXRAM
    if addr < MINRAM:
        return 0xFF
    return sysram[addr] + 256 * peek1(sysram, addr + 1)


# The interpreter keeps a few words of its own as plain letters, each one
# ended by $FF and a carriage return: a memory full complaint, the word it
# writes when the player is carrying nothing, and the prompt that asks for a
# name.  The word is not in the database anywhere -- proved by changing it in
# the machine and watching MegaCorp answer "Llevo conmigo:XXXX" -- and it is
# the only text of an adventure that lives in the interpreter instead.  Which
# is why the eight we have do not all say the same: MegaCorp says "nada", La
# guerra de las vajillas says "NADA", and Bangkok and the Quijote never
# translated it and still say "nothing".
NOTHING_AFTER = b"Memory full"      # the landmark just before it
NOTHING_AT = 20                     # how far past the start of it the word is
NOTHING_ENDS = 0xFF

# The Amstrad's interpreter does not keep the word with the others: it prints
# it where it is used, straight after listing what the player carries --
# call $0560, which lists, ret nz if it listed anything, and then call $2240,
# which prints the letters that follow the call up to $FF and carries on after
# them.  Read at $05A4 of the three Amstrad adventures we have, which all say
# "nothing": none of them translated it.
NOTHING_INLINE = bytes((0xCD, 0x60, 0x05, 0xC0, 0xCD, 0x40, 0x22))

# Where to look, in order, and how far past the landmark the word starts.
NOTHING_LANDMARKS = ((NOTHING_AFTER, NOTHING_AT),
                     (NOTHING_INLINE, len(NOTHING_INLINE)))


def word_for_nothing(sysram, otherwise="Nothing"):
    """What this adventure's interpreter writes for having none."""
    blob = bytes(byte & 0xFF for byte in sysram)
    for landmark, past in NOTHING_LANDMARKS:
        at = blob.find(landmark)
        if at < 0:
            continue
        at += past
        end = blob.find(bytes((NOTHING_ENDS,)), at)
        if end < 0 or end - at > 32:
            continue
        word = blob[at:end].decode("latin-1").rstrip()
        if word:
            return word
    return otherwise            # another machine's interpreter, or none


def find_token(sysram, token):
    addr = peek2(sysram, TOKENS_ADDR)
    while token > 0:
        length = peek1(sysram, addr)
        addr += 1
        addr += length
        token -= 1
    return addr + 1


def get_message_len(sysram, addr, length):
    msg = []
    for n in range(0, length, 2):
        w = peek2(sysram, addr + n)
        top = (w >> 14) & 3
        if top == 3:
            a = (w >> 11) & 7  # The punctuation ending
            b = peek1(sysram, PUNCTUATION_ADDR + a)  #
            if b == 0:
                return msg  # End of string
            a = w & 0xFF
            while a > 0:
                msg += [b]
                a -= 1
        else:
            token = find_token(sysram, w & 0x7FF)
            do_loop = True
            while do_loop:
                if top == 0:
                    a = peek1(sysram, token)
                    top = 1
                elif top == 1:
                    a = peek1(sysram, token)
                    if (a & 0x40) != 0:
                        a |= 0x20
                elif top == 2:
                    a = peek1(sysram, token)
                msg += [(a & 0x7F)]
                token += 1
                do_loop = (a & 0x80) == 0
            a = (w >> 11) & 7
            b = peek1(sysram, PUNCTUATION_ADDR + a)
            if b == 0:
                return msg  # End of string
            msg += [b]
    return msg


def get_messages(sysram):
    result = {}
    msg_addr = peek2(sysram, MESSAGES_ADDR)
    id = peek1(sysram, msg_addr)
    while id != 0:
        length = peek1(sysram, msg_addr + 1)
        msg_addr += 2
        msg = get_message_len(sysram, msg_addr, length)
        result[id] = bytearray(msg).decode("ascii")
        msg_addr += length
        id = peek1(sysram, msg_addr)
    return result


def get_objects(sysram):
    result = {}
    objects = peek2(sysram, OBJECTS_ADDR)
    id = peek1(sysram, objects)
    while id != 0:
        obj = {}
        length = peek1(sysram, objects + 1)
        objects += 2
        obj["weight"] = peek1(sysram, objects)
        obj["initial_loc"] = peek2(sysram, objects + 1)
        name = get_message_len(sysram, objects + 3, length - 3)
        obj["name"] = bytearray(name).decode("ascii")
        result[id] = obj
        objects += length
        id = peek1(sysram, objects)
    return result


def get_rooms(sysram):
    result = {}
    rooms = peek2(sysram, ROOMS_ADDR)
    id = peek2(sysram, rooms)
    while id != 0:
        room = {}
        length = peek2(sysram, rooms + 2)
        rooms += 4
        base = rooms
        room["graphic_id"] = peek2(sysram, rooms)
        rooms += 2
        exits = []
        while peek1(sysram, rooms) != 0:
            dir = peek1(sysram, rooms)
            dest = peek2(sysram, rooms + 1)
            exits.append({"dir": dir, "dest": dest})
            rooms += 3
        room["exits"] = exits
        rooms += 1
        desc = get_message_len(sysram, rooms, length - (rooms - base))
        room["desc"] = bytearray(desc).decode("ascii")
        result[id] = room
        rooms = base + length
        id = peek2(sysram, rooms)
    return result


def get_graphics_spectrum(sysram):
    result = {}
    gfx = peek2(sysram, GRAPHICS_ADDR)
    id = peek2(sysram, gfx)
    while id != 0:
        length = peek2(sysram, gfx + 2)
        if length <= 4:  # No valid record has a length of <= 4, so bail out
            return result
        gfx += 4
        length -= 4
        base = gfx
        num_inst = peek1(sysram, gfx)
        gfx += 1
        inst = []
        while num_inst > 0:
            cmd = peek1(sysram, gfx)
            gfx += 1
            num_inst -= 1
            param = []
            param.append(peek1(sysram, gfx + 0))
            param.append(peek1(sysram, gfx + 1))
            param.append(peek1(sysram, gfx + 2))
            param.append(peek1(sysram, gfx + 3))
            if cmd == 0x01:
                inst.append(
                    (
                        "BORDER",
                        param[0],
                    )
                )
                gfx += 1
            elif cmd == 0x02:
                inst.append(
                    (
                        "PLOT",
                        param[0],
                        param[1],
                    )
                )
                gfx += 2
            elif cmd == 0x03:
                inst.append(
                    (
                        "ELLIPSE",
                        param[0],
                        param[1],
                        param[2],
                        param[3],
                    )
                )
                gfx += 4
            elif cmd == 0x04:
                inst.append(
                    (
                        "FILL",
                        param[0],
                        param[1],
                    )
                )
                gfx += 2
            elif cmd == 0x05:
                inst.append(
                    (
                        "BGFILL",
                        param[0],
                        param[1],
                    )
                )
                gfx += 2
            elif cmd == 0x06:
                inst.append(
                    (
                        "SHADE",
                        param[0],
                        param[1],
                    )
                )
                gfx += 2
            elif cmd == 0x07:
                inst.append(
                    (
                        "CALL",
                        param[1] * 256 + param[0],
                    )
                )
                gfx += 2
            elif cmd == 0x08:
                inst.append(
                    (
                        "RECT",
                        param[0],
                        param[1],
                        param[2],
                        param[3],
                    )
                )
                gfx += 4
            elif cmd == 0x09:
                inst.append(
                    (
                        "LINE",
                        param[0],
                        param[1],
                        param[2],
                        param[3],
                    )
                )
                gfx += 4
            elif cmd == 0x10:
                inst.append(
                    (
                        "INK",
                        param[0],
                    )
                )
                gfx += 1
            elif cmd == 0x11:
                inst.append(
                    (
                        "PAPER",
                        param[0],
                    )
                )
                gfx += 1
            elif cmd == 0x12:
                inst.append(
                    (
                        "BRIGHT",
                        param[0],
                    )
                )
                gfx += 1
            elif cmd == 0x13:
                inst.append(
                    (
                        "FLASH",
                        param[0],
                    )
                )
                gfx += 1
            else:
                inst.append(("UNKNOWN", cmd))
        result[id] = inst
        gfx = base + length
        id = peek2(sysram, gfx)
    return result


# What the Amstrad and the Commodore call each order.  The numbers are not
# the Spectrum's, and there are fewer of them: no border, no background fill,
# no half tone.  Anything not named here sets the pen to its own low bits.
AMSTRAD_COMMANDS = {
    0x01: ("LINE", 4),
    0x02: ("ELLIPSE", 4),
    0x03: ("FILL", 2),
    0x08: ("RECT", 4),
    0x09: ("PENS", 2),
    0x0A: ("CALL", 2),
    0x0B: ("PLOT", 2),
}


def get_graphics_amstrad(sysram):
    """The pictures of an Amstrad or a Commodore, and the inks of each.

    The orders are the same shapes as the Spectrum's but numbered differently,
    and the second byte of every pair carries bit 7, which the interpreter
    takes off as it reads: that is why a picture is 128 rows tall there too.
    Each record opens with eight bytes that are not orders at all, four pairs
    of them, which read as the four inks that picture wants.
    """
    pictures = {}
    inks = {}
    gfx = peek2(sysram, GRAPHICS_ADDR)
    while True:
        id = peek2(sysram, gfx)
        if id == 0:
            return pictures, inks
        length = peek2(sysram, gfx + 2)
        if length <= 8:  # no record is shorter than its own inks
            return pictures, inks
        at = gfx + 4
        end = at + length
        # Those eight are not orders: changing them on the machine changes
        # nothing about what it draws, so the interpreter steps over them.
        # What is kept of each is the five bits the firmware keeps, because
        # the colour was typed as a letter and what got stored is the letter:
        # GAC asks for "Colours (A..Z or SPACE)" and hands the character
        # straight to the firmware, which reads A or a as 1, Z or z as 26 and
        # a space as black.
        inks[id] = [peek1(sysram, at + n) & 0x1F for n in range(8)]
        at += 8
        inst = []
        while at < end:
            cmd = peek1(sysram, at)
            at += 1
            if cmd == 0:
                break
            name, argc = AMSTRAD_COMMANDS.get(cmd, (None, 0))
            args = [peek1(sysram, at + n) for n in range(argc)]
            at += argc
            if name is None:
                inst.append(("INK", cmd & 3))
            elif name == "PENS":
                # The two pens a fill weaves together.  They are not the pen
                # the outlines are drawn in, which is a different order
                # altogether, so this keeps its own name.
                inst.append(("PENS", args[0] & 3, args[1] & 3))
            elif name == "CALL":
                inst.append(("CALL", args[0] + 256 * (args[1] & 0x7F)))
            elif argc == 2:
                inst.append((name, args[0], (args[1] & 0x7F) + PICTURE_BOTTOM))
            else:
                inst.append(
                    (
                        name,
                        args[0],
                        (args[1] & 0x7F) + PICTURE_BOTTOM,
                        args[2],
                        (args[3] & 0x7F) + PICTURE_BOTTOM,
                    )
                )
        pictures[id] = inst
        gfx = end
    return pictures, inks


def get_graphics(sysram):
    if MACHINE["pictures"] == "spectrum":
        return get_graphics_spectrum(sysram), {}
    return get_graphics_amstrad(sysram)


def get_cond(sysram, cond):
    result = []
    while True:
        bt = peek1(sysram, cond)
        if bt == 0:
            return (cond + 1, result)
        if (bt & 0x80) != 0:
            s0 = (bt & 0x7F) * 256 + peek1(sysram, cond + 1)
            result.append(("PUSH", s0))
            cond += 2
        else:
            cond += 1
            bt = bt & 0x3F
            if bt == 0x00:
                result.append(("OP0",))
                return (cond, result)
            elif bt == 0x01:
                result.append(("AND",))
            elif bt == 0x02:
                result.append(("OR",))
            elif bt == 0x03:
                result.append(("NOT",))
            elif bt == 0x04:
                result.append(("XOR",))
            elif bt == 0x05:
                result.append(("HOLD",))
            elif bt == 0x06:
                result.append(("GET",))
            elif bt == 0x07:
                result.append(("DROP",))
            elif bt == 0x08:
                result.append(("SWAP",))
            elif bt == 0x09:
                result.append(("TO",))
            elif bt == 0x0A:
                result.append(("OBJ",))
            elif bt == 0x0B:
                result.append(("SET",))
            elif bt == 0x0C:
                result.append(("RESE",))
            elif bt == 0x0D:
                result.append(("SET?",))
            elif bt == 0x0E:
                result.append(("RES?",))
            elif bt == 0x0F:
                result.append(("CSET",))
            elif bt == 0x10:
                result.append(("CTR",))
            elif bt == 0x11:
                result.append(("DECR",))
            elif bt == 0x12:
                result.append(("INCR",))
            elif bt == 0x13:
                result.append(("EQU?",))
            elif bt == 0x14:
                result.append(("DESC",))
            elif bt == 0x15:
                result.append(("LOOK",))
            elif bt == 0x16:
                result.append(("MESS",))
            elif bt == 0x17:
                result.append(("PRIN",))
            elif bt == 0x18:
                result.append(("RAND",))
            elif bt == 0x19:
                result.append(("<",))
            elif bt == 0x1A:
                result.append((">",))
            elif bt == 0x1B:
                result.append(("=",))
            elif bt == 0x1C:
                result.append(("SAVE",))
            elif bt == 0x1D:
                result.append(("LOAD",))
            elif bt == 0x1E:
                result.append(("HERE",))
            elif bt == 0x1F:
                result.append(("AVAI",))
            elif bt == 0x20:
                result.append(("CARR",))
            elif bt == 0x21:
                result.append(("+",))
            elif bt == 0x22:
                result.append(("-",))
            elif bt == 0x23:
                result.append(("TURN",))
            elif bt == 0x24:
                result.append(("AT",))
            elif bt == 0x25:
                result.append(("BRIN",))
            elif bt == 0x26:
                result.append(("FIND",))
            elif bt == 0x27:
                result.append(("IN",))
            # 0x28 and 0x29 are no-ops */
            elif bt in (0x28, 0x29):
                result.append(("NOP",))
            elif bt == 0x2A:
                result.append(("OKAY",))
            elif bt == 0x2B:
                result.append(("WAIT",))
            elif bt == 0x2C:
                result.append(("QUIT",))
            elif bt == 0x2D:
                result.append(("EXIT",))
            elif bt == 0x2E:
                result.append(("ROOM",))
            elif bt == 0x2F:
                result.append(("NOUN",))
            elif bt == 0x30:
                result.append(("VERB",))
            elif bt == 0x31:
                result.append(("ADVE",))
            elif bt == 0x32:
                result.append(("GOTO",))
            elif bt == 0x33:
                result.append(("NO1",))
            elif bt == 0x34:
                result.append(("NO2",))
            elif bt == 0x35:
                result.append(("VBNO",))
            elif bt == 0x36:
                result.append(("LIST",))
            elif bt == 0x37:
                result.append(("PICT",))
            elif bt == 0x38:
                result.append(("TEXT",))
            elif bt == 0x39:
                result.append(("CONN",))
            elif bt == 0x3A:
                result.append(("WEIG",))
            elif bt == 0x3B:
                result.append(("WITH",))
            elif bt == 0x3C:
                result.append(("STRE",))
            elif bt == 0x3D:
                result.append(("LF",))
            elif bt == 0x3E:
                result.append(("IF",))
            elif bt == 0x3F:
                result.append(("END",))
            else:
                result.append(("UNKNOWN", bt))


def get_hpcs(sysram):
    cond = peek2(sysram, HPCS_ADDR)
    cond, result = get_cond(sysram, cond)
    return result


def get_lpcs(sysram):
    cond = peek2(sysram, LPCS_ADDR)
    cond, result = get_cond(sysram, cond)
    return result


def get_lcs(sysram):
    cond = peek2(sysram, LCS_ADDR)
    result = {}
    room = peek2(sysram, cond)
    while room != 0:
        cond, res = get_cond(sysram, cond + 2)
        result[room] = res
        room = peek2(sysram, cond)
    return result


def mirror_byte(c):
    o = 0
    for n in range(0, 8):
        o = o << 1
        o |= c & 1
        c = c >> 1
    return o & 0xFF


def stand_in_font():
    """The letters an adventure gets when it brings none of its own: Modern
    DOS 8x8, the CGA's, which is in the public domain -- see
    regac/moderndos.py.  The machine's own are in its ROM and not ours."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from regac.moderndos import letters
    print(_("This adventure printed with its machine's own letters, which "
            "are not in it: it gets Modern DOS 8x8 instead"))
    return letters()


def get_font(sysram):
    font = []
    fontbase = peek2(sysram, 23606) + 256
    if fontbase < 0x5B00:  # Using ROM font
        return font
    for n in range(0, 96):
        for m in range(0, 8):
            font.append(peek1(sysram, fontbase + (8 * n) + m))
    return font


def get_words(sysram, addr):
    words = {}
    while True:
        word = []
        id = peek1(sysram, addr)
        if id == 0:
            return words
        addr += 1
        token = find_token(sysram, 0x7FF & peek2(sysram, addr))
        do_loop = True
        while do_loop:
            a = peek1(sysram, token)
            word.append(a & 0x7F)
            token += 1
            do_loop = (a & 0x80) == 0
        addr += 2
        word = bytearray(word).decode("ascii")
        words[word] = id


def get_verbs(sysram):
    addr = VERBS_ADDR
    return get_words(sysram, addr)


def get_nouns(sysram):
    addr = peek2(sysram, NOUNS_ADDR)
    return get_words(sysram, addr)


def get_adverbs(sysram):
    addr = peek2(sysram, ADVERBS_ADDR)
    return get_words(sysram, addr)


def get_database(sysram):
    database = {}

    font = get_font(sysram) if MACHINE["font"] else []
    if not font and MACHINE["model"] != "C64":
        font = stand_in_font()
    verbs = get_verbs(sysram)
    nouns = get_nouns(sysram)
    adverbs = get_adverbs(sysram)
    messages = get_messages(sysram)
    objects = get_objects(sysram)
    rooms = get_rooms(sysram)
    hpcs = get_hpcs(sysram)
    lpcs = get_lpcs(sysram)
    lcs = get_lcs(sysram)
    gfx, inks = get_graphics(sysram)

    database["font"] = [0 for x in range(8 * 32)] + font
    database["verbs"] = verbs
    database["nouns"] = {}
    database["pronouns"] = []
    for k, v in nouns.items():
        if v == 255:  # Pronoun detected
            database["pronouns"].append(k)
        else:
            database["nouns"][k] = v
    database["adverbs"] = adverbs
    database["messages"] = messages
    database["objects"] = objects
    database["locations"] = rooms
    database["hpcs"] = hpcs
    database["lpcs"] = lpcs
    database["lcs"] = lcs
    database["gfx"] = gfx
    if inks:
        # What the Amstrad keeps at the head of every picture.  It has no
        # place among the orders, and throwing it away would lose the only
        # record of what colour that picture was meant to be.
        database["gfx_inks"] = inks
    database["model"] = MACHINE["model"]
    database["punctuation"] = list("\0 .,-!?:")
    # GAC parts one order from the next at a mark of punctuation and at two
    # words, THEN and AND.  The marks are in its database; the words are not,
    # they are in its interpreter -- measured on the machine, because typing
    # XYZZY THEN SUR at MegaCorp makes it complain about the first word and
    # then walk south, where XYZZY SUR simply walks south and so does XYZZY Y
    # SUR.  They are written out here so that a recompiled original parts
    # orders where it always did, and so that the words belong to the
    # adventure: ours has none of its own, and an adventure written from now
    # on names the ones it wants.
    database["separators"] = ["THEN", "AND"]
    database["init_loc"] = peek2(sysram, STARTROOM_ADDR)
    database["no_objs_msg"] = word_for_nothing(sysram)

    print(_("font {n}", n=len(font)))
    print(_("verbs {n}", n=len(verbs)))
    print(_("nouns {n}", n=len(nouns)))
    print(_("adverbs {n}", n=len(adverbs)))
    print(_("messages {n}", n=len(messages)))
    print(_("objects  {n}", n=len(objects)))
    print(_("locations {n}", n=len(rooms)))
    print(_("hpcs {n}", n=len(hpcs)))
    print(_("lpcs {n}", n=len(lpcs)))
    print(_("lcs {n}", n=len(lcs)))
    print(_("gfx {n}", n=len(gfx)))

    return database


def main():
    if sys.version_info[0] < 3:  # Python 2
        sys.exit(_("ERROR: Invalid python version"))

    version = "1.0.0"
    program = "GAC decoder " + version
    exec = "deGAC"

    argparse_speaks()
    arg_parser = argparse.ArgumentParser(sys.argv[0], description=program)
    arg_parser.add_argument(
        "input_path",
        type=file_path,
        metavar=_("INPUT_FILE"),
        help=_("a Spectrum snapshot (.sna, .z80, .szx) or tape (.tap, "
               ".tzx), an Amstrad or Commodore snapshot, or a plain image "
               "of the memory"),
    )
    arg_parser.add_argument(
        "-m",
        "--machine",
        choices=sorted(MACHINES),
        help=_("which machine it came off; only needed for a plain image"),
    )
    arg_parser.add_argument(
        "output_path",
        type=valid_path,
        metavar=_("OUTPUT PATHS"),
        help=_("the source to write, if it ends in .gac, or else the JSON "
               "database"),
    )

    try:
        args = arg_parser.parse_args()
    except FileNotFoundError as f1:
        sys.exit(_("ERROR: File not found: {name}", name=f1))
    except NotADirectoryError as f2:
        sys.exit(_("ERROR: Not a valid path: {name}", name=f2))

    print(_("Processing file {name}...", name=args.input_path))

    sysram = load_file(args.input_path, args.machine)
    print(_("Reading it as {model}", model=MACHINE["model"]))

    # The 8 bytes that should be at PUNCTUATION. UnGAC uses this as a magic number  to detect a GAC database.
    punc_magic = list("\0 .,-!?:".encode(encoding="ascii"))
    if (sysram[PUNCTUATION_ADDR : PUNCTUATION_ADDR + len(punc_magic)]) != punc_magic:
        sys.exit(_("Magic characters not found"))

    ddb = get_database(sysram)
    ddb_json = json.dumps(ddb)

    if args.output_path.lower().endswith(".gac"):
        # Straight to source, which is what somebody rescuing an adventure
        # wants: the same that regac decompile makes of the JSON, so the
        # database goes through JSON first, as it would through a file.
        from regac.srcgen import generate

        name = os.path.splitext(os.path.basename(args.output_path))[0]
        with open(args.output_path, "w", encoding="utf-8") as file:
            file.write(generate(json.loads(ddb_json), name))
    else:
        with open(args.output_path, "w") as file:
            file.write(ddb_json)
    print(f"{args.input_path} -> {args.output_path}")


if __name__ == "__main__":
    main()
