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
"""The Spectrum's files read back into the 64K the machine had.

The decompiler reads memory: the adventure where the interpreter had it, so
that the pointers it follows mean something.  A snapshot is that memory,
written down one way or another, and each way is undone here:

    .sna    48K and 128K
    .z80    versions 1, 2 and 3, 48K and 128K, compressed or not
    .szx    ZX-State, its RAM pages compressed or not

A tape is not memory but what goes into it, so a tape is loaded: every block
the ROM would load goes where its header said, the way LOAD "" CODE lays it.
A block with no header in front -- what a loader of the adventure's own reads
-- has nowhere written down, so it goes where its own contents say: GAC's
database starts with the same eight marks of punctuation, at $A1E5 on every
Spectrum adventure, and a block that holds them is laid so that they land
there.  A block that does not, and has no header, is left out.

    .tap    the ROM's blocks, one after another
    .tzx    the same in TZX: standard and turbo speed blocks, and pure data

A 128K machine has eight banks and 64K of addresses; what is laid out is what
the processor saw, bank 5 at $4000, bank 2 at $8000, and at $C000 the bank
the snapshot says was paged in.  GAC is a 48K program, so that is all of it.
"""

import os
import struct
import zlib

from .i18n import _

MEMORY = 0x10000
RAM_AT = 0x4000
BANK = 0x4000

# The marks the database starts with, and where a Spectrum adventure has them.
PUNCTUATION = b"\0 .,-!?:"
PUNCTUATION_AT = 0xA1E5

# CHARS, the system variable that says where the letters are, less 256; and
# where GAC keeps an adventure's own, just under the database.  Every loader
# to hand points CHARS there before the game starts: Vajillas from its BASIC,
# with LD HL,$9681 and LD ($5C36),HL, and Bangkok from its own loader, a byte
# at a time.  A tape whose blocks never reach the system variables leaves
# CHARS at nought, which no loader of GAC's does, so it is put where they all
# put it.
CHARS = 23606
GAC_CHARS = 0x9681

SNA_HEADER = 27
SNA_48 = SNA_HEADER + 3 * BANK
SNA_128 = (SNA_48 + 4 + 5 * BANK, SNA_48 + 4 + 6 * BANK)

TZX_SIGNATURE = b"ZXTape!\x1a"
SZX_SIGNATURE = b"ZXST"


class MediaError(Exception):
    pass


def memory_of(blob, name=""):
    """The 64K a Spectrum file amounts to, as a bytearray, and what it was.

    What it is is told by what it starts with where it says so -- a TZX, a
    ZX-State -- and otherwise by its size and its name: a .sna is only a
    size, and a .z80 and a .tap start with nothing of their own.
    """
    ext = os.path.splitext(name)[1].lower()
    if blob[:8] == TZX_SIGNATURE:
        return tzx(blob), "tzx"
    if blob[:4] == SZX_SIGNATURE:
        return szx(blob), "szx"
    if ext == ".z80":
        return z80(blob), "z80"
    if ext == ".tap":
        return tap(blob), "tap"
    if len(blob) == SNA_48:
        return sna(blob), "sna"
    if len(blob) in SNA_128:
        return sna(blob), "sna"
    return None, None


# -- snapshots ---------------------------------------------------------------

def sna(blob):
    """A .sna: a header of 27 bytes and the 48K from $4000.  A 128K one goes
    on with the port the banks were paged by and the five banks left over, but
    the 48K at the front are already what was at $4000, $8000 and $C000."""
    memory = bytearray(MEMORY)
    memory[RAM_AT:] = blob[SNA_HEADER:SNA_48]
    return memory


def unpack_z80(data, size):
    """The run-length scheme of the .z80: ED ED, a count and a byte."""
    out = bytearray()
    i = 0
    while i < len(data) and len(out) < size:
        if data[i] == 0xED and i + 3 < len(data) and data[i + 1] == 0xED:
            out += bytes((data[i + 3],)) * data[i + 2]
            i += 4
        else:
            out.append(data[i])
            i += 1
    if len(out) < size:
        raise MediaError(_("a .z80 block unpacks to {got} bytes, not {size}",
                           got=len(out), size=size))
    return out[:size]


# Which page of a version 2 or 3 file is which bank, and where a 48K machine
# has it.  The 128K's pages are its banks numbered from three.
Z80_48_PAGES = {8: 0x4000, 4: 0x8000, 5: 0xC000}


def z80_is_128(version, mode):
    """Whether the hardware a .z80 names has the 128's banks.  The numbers
    moved between versions two and three."""
    if version == 2:
        return mode in (3, 4)
    return mode in (4, 5, 6, 7, 8, 9, 10, 12, 13)


def z80(blob):
    """A .z80, any version: the first header has the program counter at 6,
    and a nought there means a second header follows."""
    if len(blob) < 30:
        raise MediaError(_("too short to be a .z80"))
    memory = bytearray(MEMORY)
    pc = blob[6] | blob[7] << 8
    if pc:
        # version one: a 48K machine, the 48K in one block, maybe packed
        flags = blob[12] if blob[12] != 0xFF else 1
        data = blob[30:]
        if flags & 0x20:
            if data.endswith(b"\0\xed\xed\0"):
                data = data[:-4]
            data = unpack_z80(data, 3 * BANK)
        memory[RAM_AT:] = data[:3 * BANK]
        return memory
    extra = blob[30] | blob[31] << 8
    version = 2 if extra == 23 else 3
    mode = blob[34]
    paged = blob[35]
    banks = z80_is_128(version, mode)
    i = 32 + extra
    pages = {}
    while i + 3 <= len(blob):
        length = blob[i] | blob[i + 1] << 8
        page = blob[i + 2]
        i += 3
        if length == 0xFFFF:
            data = blob[i:i + BANK]
            i += BANK
        else:
            data = unpack_z80(blob[i:i + length], BANK)
            i += length
        pages[page] = data
    if banks:
        where = {0x4000: 5, 0x8000: 2, 0xC000: paged & 7}
        for at, bank in where.items():
            if bank + 3 in pages:
                memory[at:at + BANK] = pages[bank + 3]
    else:
        for page, at in Z80_48_PAGES.items():
            if page in pages:
                memory[at:at + BANK] = pages[page]
    return memory


def szx(blob):
    """A ZX-State: a header of eight bytes and then chunks, each a name of
    four letters and a length.  RAMP is a page of RAM, zlib'd when its first
    bit says so, and SPCR has the port that paged them in."""
    memory = bytearray(MEMORY)
    model = blob[6]
    i = 8
    pages = {}
    paged = 0
    while i + 8 <= len(blob):
        tag = blob[i:i + 4]
        size = struct.unpack("<I", blob[i + 4:i + 8])[0]
        body = blob[i + 8:i + 8 + size]
        i += 8 + size
        if tag == b"RAMP":
            flags = body[0] | body[1] << 8
            data = body[3:]
            if flags & 1:
                data = zlib.decompress(data)
            pages[body[2]] = data[:BANK]
        elif tag == b"SPCR":
            paged = body[1]
    # 16K and 48K machines are models nought and one; their pages are the
    # banks a 128 would have at the same addresses
    where = {0x4000: 5, 0x8000: 2, 0xC000: 0 if model <= 1 else paged & 7}
    for at, bank in where.items():
        if bank in pages:
            memory[at:at + BANK] = pages[bank]
    return memory


# -- tapes -------------------------------------------------------------------

def lay(blocks):
    """Load a tape's blocks: a CODE header says where the block after it
    goes, and a block with no header goes where the database in it says, or
    nowhere.  What each block is, is its flag byte and what follows, the
    checksum at the end left off."""
    memory = bytearray(MEMORY)
    laid = 0
    reached_chars = False
    wanted = None
    for block in blocks:
        if len(block) < 2:
            continue
        flag, data = block[0], block[1:-1]
        if flag == 0 and len(data) == 17:
            kind = data[0]
            length = data[11] | data[12] << 8
            start = data[13] | data[14] << 8
            # BASIC and arrays have nowhere in memory to go of their own
            wanted = (start, length) if kind == 3 else None
            continue
        if wanted is not None:
            start, length = wanted
            wanted = None
            data = data[:length]
        else:
            found = data.find(PUNCTUATION)
            if found < 0:
                continue
            start = PUNCTUATION_AT - found
        if start < 0:
            continue
        data = data[:MEMORY - start]
        memory[start:start + len(data)] = data
        laid += 1
        reached_chars = reached_chars or start <= CHARS < start + len(data)
    if not laid:
        raise MediaError(_("nothing on that tape goes anywhere in memory"))
    if not reached_chars:
        memory[CHARS] = GAC_CHARS & 0xFF
        memory[CHARS + 1] = GAC_CHARS >> 8
    return memory


def tap(blob):
    blocks = []
    i = 0
    while i + 2 <= len(blob):
        length = blob[i] | blob[i + 1] << 8
        blocks.append(blob[i + 2:i + 2 + length])
        i += 2 + length
    return lay(blocks)


def tzx_blocks(blob):
    """The data of every block of a TZX that holds bytes for the ROM or for a
    loader of the game's own, in order.  The rest -- tones, pauses, texts,
    groups -- is stepped over, each by the length its kind has."""
    i = 10
    out = []

    def word(at):
        return blob[at] | blob[at + 1] << 8

    def three(at):
        return blob[at] | blob[at + 1] << 8 | blob[at + 2] << 16

    def dword(at):
        return struct.unpack("<I", blob[at:at + 4])[0]

    while i < len(blob):
        kind = blob[i]
        i += 1
        if kind == 0x10:                        # standard speed
            n = word(i + 2)
            out.append(blob[i + 4:i + 4 + n])
            i += 4 + n
        elif kind == 0x11:                      # turbo speed
            n = three(i + 15)
            out.append(blob[i + 18:i + 18 + n])
            i += 18 + n
        elif kind == 0x14:                      # pure data
            n = three(i + 7)
            out.append(blob[i + 10:i + 10 + n])
            i += 10 + n
        elif kind == 0x12:
            i += 4
        elif kind == 0x13:
            i += 1 + 2 * blob[i]
        elif kind == 0x15:                      # a recording of the signal
            i += 8 + three(i + 5)
        elif kind == 0x18 or kind == 0x19:      # CSW, generalised data
            i += 4 + dword(i)
        elif kind == 0x20 or kind == 0x23 or kind == 0x24:
            i += 2
        elif kind == 0x21 or kind == 0x30:
            i += 1 + blob[i]
        elif kind in (0x22, 0x25, 0x27):
            pass
        elif kind == 0x26:
            i += 2 + 2 * word(i)
        elif kind == 0x28 or kind == 0x32:
            i += 2 + word(i)
        elif kind == 0x2A:
            i += 4
        elif kind == 0x2B:
            i += 5
        elif kind == 0x31:
            i += 2 + blob[i + 1]
        elif kind == 0x33:
            i += 1 + 3 * blob[i]
        elif kind == 0x35:
            i += 20 + dword(i + 16)
        elif kind == 0x5A:                      # tapes glued together
            i += 9
        else:
            raise MediaError(_("a TZX block of kind {kind} at {at}, which "
                               "this does not know", kind=f"${kind:02X}",
                               at=i - 1))
    return out


def tzx(blob):
    return lay(tzx_blocks(blob))
