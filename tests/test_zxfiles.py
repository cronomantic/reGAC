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
"""The Spectrum's files read back into memory: see regac/zxfiles.py.

Each format is written here, the way its description has it, out of a 48K
that is known, and read back: what comes out has to be that 48K.  Where the
adventures and their tapes are to hand -- snapshots/ and juegos/, which are
not in the repository -- a tape has to give deGAC the same database its
snapshot gives.
"""

import json
import os
import random
import struct
import subprocess
import sys
import zlib

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from regac.zxfiles import (CHARS, GAC_CHARS, PUNCTUATION,  # noqa: E402
                           PUNCTUATION_AT, MediaError, memory_of)

BANK = 0x4000


def a_48k(seed=1):
    """A 48K with something in every byte, runs of the same byte to pack,
    ED bytes to escape, and GAC's punctuation where GAC has it."""
    rng = random.Random(seed)
    ram = bytearray(rng.randrange(256) for _ in range(3 * BANK))
    ram[0x1000:0x1400] = bytes(1024)                 # a run, to be packed
    ram[0x2000:0x2010] = b"\xed" * 16                # and one of ED
    ram[0x3000:0x3003] = b"\xed\x00\xed"
    at = PUNCTUATION_AT - BANK
    ram[at:at + len(PUNCTUATION)] = PUNCTUATION
    return ram


def memory(ram):
    return bytes(BANK) + bytes(ram)


def packed(data):
    """The .z80's run-length scheme: five or more of a byte, or two or more
    of ED, as ED ED count byte; and a single ED is never followed by a byte
    that would start a run."""
    out = bytearray()
    i = 0
    while i < len(data):
        byte = data[i]
        run = 1
        while i + run < len(data) and data[i + run] == byte and run < 255:
            run += 1
        if run >= 5 or (byte == 0xED and run >= 2):
            out += bytes((0xED, 0xED, run, byte))
            i += run
        elif byte == 0xED:
            out.append(byte)
            i += 1
            if i < len(data):           # the byte after a lone ED goes plain
                out.append(data[i])
                i += 1
        else:
            out.append(byte)
            i += 1
    return bytes(out)


def sna_48(ram):
    return bytes(27) + bytes(ram)


def sna_128(banks, paged):
    """The 48K that was in view, the port that paged it, and the other five
    banks in order."""
    seen = banks[5] + banks[2] + banks[paged]
    rest = b"".join(banks[n] for n in range(8) if n not in (5, 2, paged))
    return bytes(27) + seen + bytes((0, 0, paged, 0)) + rest


def z80_v1(ram, compressed=True):
    header = bytearray(30)
    header[6] = 0x00
    header[7] = 0x80                     # a program counter: version one
    if compressed:
        header[12] = 0x20
        return bytes(header) + packed(ram) + b"\0\xed\xed\0"
    return bytes(header) + bytes(ram)


def z80_v3(pages, mode, paged=0, compressed=True):
    header = bytearray(30)               # program counter nought: v2 or v3
    extra = bytearray(54)
    extra[2] = mode
    extra[3] = paged
    out = bytes(header) + struct.pack("<H", len(extra)) + bytes(extra)
    for page, data in pages.items():
        if compressed:
            body = packed(data)
            out += struct.pack("<HB", len(body), page) + body
        else:
            out += struct.pack("<HB", 0xFFFF, page) + bytes(data)
    return out


def szx(banks, model, paged=0, compressed=True):
    out = b"ZXST" + bytes((1, 4, model, 0))
    spcr = bytes((0, paged)) + bytes(6)
    out += b"SPCR" + struct.pack("<I", len(spcr)) + spcr
    for number, data in banks.items():
        body = zlib.compress(bytes(data)) if compressed else bytes(data)
        chunk = struct.pack("<HB", 1 if compressed else 0, number) + body
        out += b"RAMP" + struct.pack("<I", len(chunk)) + chunk
    return out


def tape_block(flag, data):
    body = bytes((flag,)) + bytes(data)
    check = 0
    for byte in body:
        check ^= byte
    return body + bytes((check,))


def code_header(name, start, length):
    return tape_block(0, bytes((3,)) + name.ljust(10).encode("ascii")
                      + struct.pack("<HHH", length, start, 32768))


def tap(blocks):
    return b"".join(struct.pack("<H", len(b)) + b for b in blocks)


def tzx(blocks, turbo=()):
    out = b"ZXTape!\x1a\x01\x14"
    text = b"made by the tests"
    out += bytes((0x30, len(text))) + text           # a block to step over
    for n, block in enumerate(blocks):
        if n in turbo:
            out += bytes((0x11,)) + bytes(15) + struct.pack(
                "<I", len(block))[:3] + block
        else:
            out += bytes((0x10,)) + struct.pack("<HH", 1000, len(block)) + block
    return out


# -- snapshots ---------------------------------------------------------------

def test_a_48k_sna():
    ram = a_48k()
    assert memory_of(sna_48(ram), "x.sna") == (bytearray(memory(ram)), "sna")


@pytest.mark.parametrize("paged", [0, 3, 7])
def test_a_128k_sna_shows_the_bank_that_was_paged_in(paged):
    banks = [bytes([n]) * BANK for n in range(8)]
    got, kind = memory_of(sna_128(banks, paged), "x.sna")
    assert kind == "sna"
    assert got[0x4000:0x8000] == banks[5]
    assert got[0x8000:0xC000] == banks[2]
    assert got[0xC000:] == banks[paged]


@pytest.mark.parametrize("compressed", [True, False])
def test_a_z80_of_version_one(compressed):
    ram = a_48k(2)
    got, kind = memory_of(z80_v1(ram, compressed), "x.Z80")
    assert kind == "z80"
    assert got == bytearray(memory(ram))


@pytest.mark.parametrize("compressed", [True, False])
def test_a_z80_of_version_three_for_a_48k(compressed):
    ram = a_48k(3)
    pages = {8: ram[:BANK], 4: ram[BANK:2 * BANK], 5: ram[2 * BANK:]}
    got, _ = memory_of(z80_v3(pages, mode=0, compressed=compressed), "x.z80")
    assert got == bytearray(memory(ram))


def test_a_z80_of_version_three_for_a_128k():
    banks = [bytes([n]) * BANK for n in range(8)]
    pages = {n + 3: banks[n] for n in range(8)}
    got, _ = memory_of(z80_v3(pages, mode=4, paged=6), "x.z80")
    assert got[0x4000:0x8000] == banks[5]
    assert got[0x8000:0xC000] == banks[2]
    assert got[0xC000:] == banks[6]


def test_a_z80_of_version_two_for_a_128k():
    """Version two numbered the 128 as three; three numbers it four."""
    banks = [bytes([n]) * BANK for n in range(8)]
    pages = {n + 3: banks[n] for n in range(8)}
    blob = bytearray(z80_v3(pages, mode=3, paged=1))
    blob[30:32] = struct.pack("<H", 23)              # version two's header
    blob = bytes(blob[:32 + 23]) + bytes(blob[32 + 54:])
    got, _ = memory_of(blob, "x.z80")
    assert got[0xC000:] == banks[1]


@pytest.mark.parametrize("compressed", [True, False])
def test_a_szx_of_a_48k(compressed):
    ram = a_48k(4)
    banks = {5: ram[:BANK], 2: ram[BANK:2 * BANK], 0: ram[2 * BANK:]}
    got, kind = memory_of(szx(banks, model=1, compressed=compressed), "x.szx")
    assert kind == "szx"
    assert got == bytearray(memory(ram))


def test_a_szx_of_a_128k():
    banks = {n: bytes([n]) * BANK for n in range(8)}
    got, _ = memory_of(szx(banks, model=2, paged=4), "x.szx")
    assert got[0xC000:] == banks[4]


# -- tapes -------------------------------------------------------------------

def a_tape(ram):
    """A loader in BASIC that nothing lays, the screen with a header, and the
    rest as a CODE block with one."""
    basic = bytes((0, 10, 5, 0, 0xEF, 0x22, 0x22, 0xAF, 0x0D))
    head = bytes((0,)) + b"GAC".ljust(10) + struct.pack("<HHH", len(basic),
                                                        10, len(basic))
    return [tape_block(0, head), tape_block(0xFF, basic),
            code_header("pantalla", 0x4000, 6912),
            tape_block(0xFF, ram[:6912]),
            code_header("juego", 0x4000 + 6912, len(ram) - 6912),
            tape_block(0xFF, ram[6912:])]


def test_a_tap_lays_its_code_where_its_headers_say():
    ram = a_48k(5)
    got, kind = memory_of(tap(a_tape(ram)), "x.tap")
    assert kind == "tap"
    assert got[0x4000:] == ram


def test_a_tzx_lays_its_code_where_its_headers_say():
    ram = a_48k(6)
    got, kind = memory_of(tzx(a_tape(ram), turbo={5}), "x.tzx")
    assert kind == "tzx"
    assert got[0x4000:] == ram


def test_a_block_with_no_header_goes_where_its_database_says():
    """What a loader of the game's own reads: nothing says where, but GAC's
    punctuation does."""
    ram = a_48k(7)
    start = 0x5DFC - 0x4000                          # Bangkok's, as it happens
    blocks = [tape_block(0xFF, ram[:6912]),          # a headerless screen
              tape_block(0xFF, ram[start:])]
    got, _ = memory_of(tzx(blocks), "x.tzx")
    assert got[0x5DFC:] == ram[start:]
    assert got[0x4000:0x5B00] == bytes(6912), "a screen goes nowhere"


def test_a_tape_that_never_sets_its_letters_gets_gacs():
    ram = a_48k(8)
    start = 0x6000 - 0x4000
    got, _ = memory_of(tap([code_header("juego", 0x6000, len(ram) - start),
                            tape_block(0xFF, ram[start:])]), "x.tap")
    assert got[CHARS] | got[CHARS + 1] << 8 == GAC_CHARS
    # and one that loads the system variables keeps what they say
    got, _ = memory_of(tap(a_tape(ram)), "x.tap")
    assert got[CHARS:CHARS + 2] == ram[CHARS - 0x4000:CHARS - 0x4000 + 2]


def test_a_tape_with_nothing_to_lay_says_so():
    with pytest.raises(MediaError):
        memory_of(tap([tape_block(0xFF, b"nothing of GAC's")]), "x.tap")


def test_what_it_is_not_is_left_alone():
    assert memory_of(b"MV - SNA" + bytes(300), "x.sna") == (None, None)
    assert memory_of(bytes(1000), "x.bin") == (None, None)


# -- the adventures themselves, where they are to hand -----------------------

TAPES = {
    "quijote1": os.path.join("Don_Quijote", "Don Quijote - Side 1.tzx"),
    "megacorp2": os.path.join("megacorp", "Megacorp - Part 2.tzx"),
    "vajillas1": os.path.join("LaGuerraDeLasVajillas",
                              "La Guerra De Las Vajillas - Side A.tzx"),
    "Bangkok2": os.path.join("LosPajarosDeBangkok",
                             "Los Pajaros De Bangkok - Side B.tzx"),
}


@pytest.mark.parametrize("name", sorted(TAPES))
def test_a_tape_gives_what_its_snapshot_gives(tmp_path, name):
    """A whole memory loaded off the tape (Quijote, MegaCorp), a CODE block
    after the BASIC (Vajillas), and a block with no header that a loader of
    its own reads (Bangkok): each decompiles to what its snapshot does."""
    tape = os.path.join(ROOT, "juegos", TAPES[name])
    snapshot = os.path.join(ROOT, "snapshots", name + ".sna")
    if not (os.path.exists(tape) and os.path.exists(snapshot)):
        pytest.skip("the adventures are not in the repository")
    out = {}
    for what, path in (("tape", tape), ("snapshot", snapshot)):
        where = str(tmp_path / (what + ".json"))
        subprocess.run([sys.executable, os.path.join(ROOT, "deGAC.py"), path,
                        where], check=True, capture_output=True, cwd=ROOT)
        with open(where, encoding="utf-8") as f:
            out[what] = json.load(f)
    assert out["tape"] == out["snapshot"]


def test_degac_writes_source_when_asked_for_it(tmp_path):
    """With an output ending in .gac, deGAC writes what regac decompile
    would write from its JSON: the rescue in one order."""
    snapshot = os.path.join(ROOT, "snapshots", "quijote1.sna")
    if not os.path.exists(snapshot):
        pytest.skip("the adventures are not in the repository")
    straight = tmp_path / "quijote1.gac"
    via = tmp_path / "via" / "quijote1.gac"
    via.parent.mkdir()
    database = tmp_path / "via" / "quijote1.json"
    for out in (straight, database):
        subprocess.run([sys.executable, os.path.join(ROOT, "deGAC.py"),
                        snapshot, str(out)], check=True, capture_output=True,
                       cwd=ROOT)
    subprocess.run([sys.executable, "-m", "regac", "decompile", str(database),
                    str(via)], check=True, capture_output=True, cwd=ROOT)
    assert straight.read_text(encoding="utf-8") == via.read_text(
        encoding="utf-8")
