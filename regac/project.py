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
"""The project file: what is of the machine rather than of the adventure.

An adventure says nothing about banks, loading screens or how big its pictures
should be drawn; those are decisions about where it is going, and they belong
together in one file rather than scattered through a dozen command lines.  So:

    name   = "megacorp"
    source = "megacorp.json"

    [targets.spectrum128]
    screen = "carga.scr"

    [targets.pcw]
    screen = "carga.pcw"
    scale  = [2, 1]

and `regac make` does the rest: builds the database each machine wants, in the
banks it asked for, assembles the interpreter for it, and puts the media where
the output says.

What is *not* in the project file is anything the machine decides for itself.
Which of a Spectrum's pages the banks go in, where the interpreter loads, how
big a screen dump is: those are facts about the machine, and they live in the
table below or in the machine's own source.
"""

import os
import shutil
import subprocess
import sys
import tomllib

from .i18n import _
from .media import MSX_SCREEN_BYTES, NEXT_SCREEN_BYTES, msx_screen


class ProjectError(Exception):
    pass


class Target:
    """One machine, and everything it takes to build for it.

    `database` and `defs` are where that machine's own source expects to find
    them, so they are written next to it and not into the output: they are
    part of the build, not of what is handed over.  `regac make` does it in a
    copy of the interpreters, and not where they are installed.
    """

    def __init__(self, machine, folder, source, database, banks="none",
                 defs=None, media=(), release=None, binary=None, boot=None,
                 screen_bytes=0, screen_when="release", scales=(1,),
                 assembler="sjasmplus", boot_source=None, most_banks=None):
        self.machine = machine          # what regac build calls it
        self.folder = folder            # where its interpreter lives
        self.source = source            # and which file of it to assemble
        self.database = database
        self.banks = banks              # the default, which a project may change
        self.defs = defs                # the include regac build writes
        self.media = media              # what the assembler leaves behind
        self.release = release          # or the machine regac release knows
        self.binary = binary            # what it puts on the medium
        self.boot = boot                # and the loader that goes in front
        # the source of that loader, when it is a file of its own that the
        # interpreter's assembly does not write: the PCW's.  A clean checkout
        # has no boot.bin, and make read one only because the tests had left
        # it behind -- found by the release built on GitHub.
        self.boot_source = boot_source
        self.screen_bytes = screen_bytes
        self.screen_when = screen_when  # "assembly" or "release"
        self.scales = scales            # the widths a picture may be drawn at
        self.assembler = assembler      # sjasmplus, or NASM for the PC
        # how many banks the machine has pages for: what its game*.asm has a
        # DB_PAGE for, and an ASSERT holds it to where there is one
        self.most_banks = most_banks

    def at(self, *names):
        return os.path.join(self.folder, *names)


SPECTRUM = os.path.join("z80", "spectrum")
CPC = os.path.join("z80", "cpc")
PCW = os.path.join("z80", "pcw")
MSX = os.path.join("z80", "msx")
NEXT = os.path.join("z80", "next")
PC = "x86"
ZXV = "zxv"

# What each machine needs.  A tape is written by the assembler itself, because
# on a Spectrum the medium is blocks of the very thing being assembled; a disk
# is put together afterwards by regac release.
TARGETS = {
    "spectrum48": Target(
        machine="spectrum48", folder=SPECTRUM, source="game.asm",
        database="game.rgac", media=("game.tap",),
        screen_bytes=6912, screen_when="assembly",
    ),
    "spectrum128": Target(
        machine="spectrum128", folder=SPECTRUM, source="game128.asm",
        database="game128.rgac", banks="16k", defs="banks.inc",
        most_banks=6,
        media=("game128.tap",),
        screen_bytes=6912, screen_when="assembly",
    ),
    "plus3": Target(
        machine="spectrum128", folder=SPECTRUM, source="game3.asm",
        database="game3.rgac", banks="16k", defs="banks3.inc",
        most_banks=4,
        release="plus3", binary="game3_code.bin", boot="game3_boot.bin",
        screen_bytes=6912, screen_when="assembly",
    ),
    # The two Amstrads are two machines and not one.  A 464 has a tape and
    # sixty four kilobytes; a 6128 has a disk and another sixty four, and
    # uses them for the database the way a +3 does.  What they share is the
    # interpreter; what differs is the map, the medium and the memory, so
    # they are two targets and not one with a flag.
    "cpc464": Target(
        machine="cpc", folder=CPC, source="game.asm", database="game.rgac",
        release="cpc464", binary="game.bin",
        screen_bytes=0x4000,
    ),
    "cpc6128": Target(
        machine="cpc", folder=CPC, source="game6128.asm",
        database="game6128.rgac", banks="16k", defs="banks6128.inc",
        most_banks=4,
        release="cpc6128", binary="game6128.bin",
        screen_bytes=0x4000,
    ),
    "next": Target(
        machine="next", folder=NEXT, source="game.asm", database="game.rgac",
        banks="16k", defs="banks.inc", media=("game.nex",),
        most_banks=6,
        screen_bytes=NEXT_SCREEN_BYTES, screen_when="assembly",
    ),
    "msx": Target(
        machine="msx", folder=MSX, source="game.asm", database="game.rgac",
        release="msx", binary="game.bin",
        screen_bytes=MSX_SCREEN_BYTES,
    ),
    "pcw": Target(
        machine="pcw", folder=PCW, source="game.asm", database="game.rgac",
        banks="16k", defs="banks.inc", most_banks=6,
        release="pcw", binary="game_code.bin", boot="boot.bin",
        boot_source="boot.asm",
        screen_bytes=2 * 16 * 720, scales=(1, 2),
    ),
    # A PC with a CGA, which is 8086 and not Z80: NASM makes a flat image with
    # the database inside it, and regac puts the .EXE header in front.  The
    # database is in banks of sixty four kilobytes, which on a PC is loading
    # a segment -- see x86/database.asm.
    "pc": Target(
        machine="pc", folder=PC, source="game.asm", database="game.rgac",
        banks="64k", release="pc", binary="game.bin", assembler="nasm",
    ),
    # ZX-V, which takes no interpreter at all: the adventure is converted
    # into a program in the machine's own BASIC, by regac/zxv.py, and that
    # and its data are what go on the card.  Nothing is assembled.
    "zxv": Target(
        machine="zxv", folder=ZXV, source=None, database=None,
        assembler=None,
    ),
}

# What a machine that is not built by assembling may be told: nothing, so far.
# A loading screen, banks and a scale are all things an interpreter in
# assembler is told about.
CONVERTED = {"zxv": set()}

# What a target may say for itself, and nothing else: a name that is not here
# is a mistake, and saying so beats building the wrong thing quietly.
TARGET_KEYS = {"banks", "screen", "scale"}
PROJECT_KEYS = {"name", "source", "output", "targets"}


def read(path):
    """Read a project file and check it says things that exist."""
    with open(path, "rb") as f:
        project = tomllib.load(f)
    strange = set(project) - PROJECT_KEYS
    if strange:
        raise ProjectError(_("{path}: {keys} means nothing here", path=path,
                             keys=", ".join(sorted(strange))))
    for wanted in ("name", "source"):
        if wanted not in project:
            raise ProjectError(_("{path}: it does not say what {key} is",
                                 path=path, key=wanted))
    targets = project.get("targets") or {}
    if not targets:
        raise ProjectError(_("{path}: it does not say which machines to "
                             "build for", path=path))
    for name, settings in targets.items():
        if name not in TARGETS:
            raise ProjectError(_("{path}: there is no {machine}; try one of "
                                 "{machines}", path=path, machine=name,
                                 machines=", ".join(sorted(TARGETS))))
        strange = set(settings) - CONVERTED.get(name, TARGET_KEYS)
        if strange:
            raise ProjectError(_("{path}: {machine} says {keys}, which means "
                                 "nothing", path=path, machine=name,
                                 keys=", ".join(sorted(strange))))
        scale = settings.get("scale")
        if scale is not None:
            across, down = wide(scale)
            if across not in TARGETS[name].scales or down != 1:
                raise ProjectError(_(
                    "{path}: {machine} cannot draw at {across} by {down}; it "
                    "draws at {scales} across and one down", path=path,
                    machine=name, across=across, down=down,
                    scales=", ".join(str(s) for s in TARGETS[name].scales))
                )
    project.setdefault("output", "release")
    return project


def wide(scale):
    """A scale as a pair, whether it was written as one number or as two."""
    if isinstance(scale, int):
        return scale, 1
    if (not isinstance(scale, list) or len(scale) != 2
            or not all(isinstance(n, int) for n in scale)):
        raise ProjectError(_("a scale is one number or two, as scale = 2 or "
                             "scale = [2, 1], not {scale!r}", scale=scale))
    return scale[0], scale[1]


def find_assembler():
    """sjasmplus, in tools/ as the tests keep it, or wherever the path has it."""
    here = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "tools", "sjasmplus.exe")
    if os.path.isfile(here):
        return here
    found = shutil.which("sjasmplus")
    if not found:
        raise ProjectError(_("sjasmplus is not in tools/ and not on the path"))
    return found


def find_nasm():
    """NASM, in tools/ or wherever the path has it: the PC's assembler."""
    here = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "tools", "nasm.exe")
    if os.path.isfile(here):
        return here
    found = shutil.which("nasm")
    if not found:
        raise ProjectError(_("nasm is not in tools/ and not on the path"))
    return found


def assemble(target, root, defines=()):
    """Assemble one machine's interpreter where it sits."""
    folder = os.path.join(root, target.folder)
    if target.assembler == "nasm":
        return assemble_nasm(target, folder, defines)
    if target.boot_source:
        sjasmplus(folder, target.boot_source)
    return sjasmplus(folder, target.source, defines)


def sjasmplus(folder, source, defines=()):
    """Assemble one file where it sits; the listing it wrote.  Beside it goes
    the address of every label, in symbols_of(listing): what the report of
    the memory is read from, and written even when an ASSERT fails."""
    listing = os.path.splitext(source)[0] + ".lst"
    table = symbols_of(os.path.join(folder, listing))
    if os.path.exists(table):
        os.remove(table)                # not last build's, if this one fails
    result = subprocess.run(
        [find_assembler(), f"--lst={listing}", f"--sym={os.path.basename(table)}"]
        + [f"-D{name}" for name in defines]
        + [source],
        cwd=folder, capture_output=True, text=True,
    )
    if result.returncode != 0:
        raise ProjectError(
            _("{source} did not assemble:", source=source) + "\n"
            + result.stdout + "\n" + result.stderr)
    return os.path.join(folder, listing)


def symbols_of(listing):
    """Where sjasmplus wrote the labels of what it wrote that listing of."""
    return os.path.splitext(listing)[0] + ".sym"


def assemble_nasm(target, folder, defines):
    """The PC's: a flat binary, with the database it names taken in whole.  A
    define is a name, or a name and what it stands for."""
    listing = os.path.splitext(target.source)[0] + ".lst"
    command = [find_nasm(), "-f", "bin", "-I" + os.path.join(folder, ""),
               "-o", target.binary, "-l", listing,
               f'-DDATABASE="{target.database}"']
    for define in defines:
        command.append(f"-D{define}")
    result = subprocess.run(command + [target.source], cwd=folder,
                            capture_output=True, text=True)
    if result.returncode != 0:
        raise ProjectError(
            _("{source} did not assemble:", source=target.source) + chr(10)
            + result.stdout + chr(10) + result.stderr)
    return os.path.join(folder, listing)


def screen_for(target, path, root):
    """Read a loading screen and make sure it is that machine's own."""
    with open(os.path.join(root, path), "rb") as f:
        screen = f.read()
    if target.machine == "msx":
        screen = msx_screen(screen)
    if len(screen) != target.screen_bytes:
        raise ProjectError(_("{path} is {size} bytes and a {machine} screen "
                             "is {wanted}", path=path, size=len(screen),
                             machine=target.machine,
                             wanted=target.screen_bytes))
    return screen
