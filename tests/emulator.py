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
"""Building and running the 8 bit interpreter, headless.

sjasmplus assembles it and ZEsarUX runs it, driven over its remote protocol,
so the tests can look at what the real code left in memory and on the screen
instead of taking the assembly on trust.  Both tools live under tools/.

The awkward parts, learned the hard way: the emulator needs a couple of
seconds to finish booting its ROM before a snapshot will load, and the run has
to be polled until the program counter is actually inside our code.
"""

import contextlib
import os
import shutil
import re
import socket
import subprocess
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(ROOT, "tools")


def worker_port(first=10000):
    """A port of this worker's own, so that the suite can run several tests at
    a time.  Two sessions on one port talk to whichever emulator came first,
    so each worker gets a port to itself: xdist names them gw0, gw1 and so on,
    and the number in the name is what tells them apart.  Run on its own there
    is no name and the port is the one it always was."""
    name = os.environ.get("PYTEST_XDIST_WORKER", "")
    digits = "".join(c for c in name if c.isdigit())
    return first + (int(digits) if digits else 0)


PORT = worker_port()

# The PCW's port for which of its banks is seen at $C000, and bank 3 as it is
# written there, with the mark that says a bank number follows: see
# Session.start_code, and z80/pcw/boot.asm for the others.
PCW_TOP_PORT = 0xF3
PCW_BANK_3 = 0x80 | 3


def workers():
    """How many of these are running at once, which xdist says."""
    how_many = os.environ.get("PYTEST_XDIST_WORKER_COUNT", "1")
    return int(how_many) if how_many.isdigit() else 1


def longer(seconds, each_more=0.4):
    """A wait grown for the company the machine is keeping.

    Some waits cannot be replaced by looking at the machine -- waiting for a
    ROM to finish booting, or for a Joyce to ask for its disk -- and four
    seconds of a machine to itself are not four seconds of a machine running
    four emulators.  What comes out of a wait that fell short is not a
    failure of the test but of the waiting, and it looks like anything at
    all, which is the worst way to spend an afternoon."""
    return seconds * (1 + each_more * (workers() - 1))


BOOT_SECONDS = longer(2.5)
CODE_START = 0x8000


def find_sjasmplus():
    """In tools/, where the suite keeps it, or on the path, where the CI and
    regac itself also look for it."""
    path = os.path.join(TOOLS, "sjasmplus.exe")
    return path if os.path.isfile(path) else shutil.which("sjasmplus")


def find_zesarux():
    for entry in sorted(os.listdir(TOOLS)) if os.path.isdir(TOOLS) else []:
        path = os.path.join(TOOLS, entry, "zesarux.exe")
        if os.path.isfile(path):
            return path
    return None


def available():
    return bool(find_sjasmplus() and find_zesarux())


def assemble(source, listing=None, defines=()):
    """Assemble one file where it sits.  Returns the listing path.

    `defines` are handed to the assembler as it would be from a makefile,
    which is how a build says things that are not the adventure's business:
    whether there is a loading screen, for one."""
    sjasmplus = find_sjasmplus()
    if not sjasmplus:
        raise RuntimeError("sjasmplus is not in tools/")
    folder = os.path.dirname(os.path.abspath(source))
    listing = listing or os.path.join(folder, "out.lst")
    result = subprocess.run(
        [sjasmplus, f"--lst={listing}"]
        + [f"-D{name}" for name in defines]
        + [os.path.basename(source)],
        cwd=folder,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(f"sjasmplus failed:\n{result.stdout}\n{result.stderr}")
    return listing


def label_address(listing, label):
    """Where a label ended up, read out of the sjasmplus listing."""
    # A listing row is line number, address, the bytes assembled there, then
    # the source; a label may sit after its own data bytes.  The pluses say
    # how deep in includes the line is, and eat the space before the address
    # when there are two of them, so there may be no space at all there.
    pattern = re.compile(
        r"^\s*\d+[+~]*\s*([0-9A-Fa-f]{4})\s+(?:[0-9A-Fa-f]{2}[.\s]+)*"
        + re.escape(label)
        + r":"
    )
    with open(listing, encoding="utf-8", errors="ignore") as f:
        for line in f:
            found = pattern.search(line)
            if found:
                return int(found.group(1), 16)
    raise KeyError(f"no label {label!r} in {listing}")


def asking(lines, prompt):
    """Whether the turn is over and the machine is asking again: the last line
    with anything on it is the prompt, and nothing has been typed after it."""
    written = [line for line in lines if line.strip()]
    return bool(written) and written[-1].strip() == prompt.strip()


def asked(reader, prompt, timeout=30.0):
    """Wait until the machine is asking for an order, and has been asking for
    a whole look, and give back what was read.

    The second half is the point.  Printing the prompt and reading the
    keyboard are not the same instant, and a key pressed in between is a key
    nobody hears: the first letter of an order went missing that way, on the
    slowest machine, twice in a run of the suite.  Waiting to see the same
    screen twice gives the machine a whole look of the poller to get from one
    to the other, and costs that look when the prompt was already there.
    """
    return until(reader, lambda lines: asking(lines, prompt), timeout=timeout,
                 steady=True)


def until(reader, ready, timeout=30.0, every=0.5, steady=False):
    """Let the machine run until what is read is ready, and give that back.

    Reading a screen is each machine's own business, so the reader is handed
    in.  What this is for is typing: waiting for a description to begin is
    not waiting for the turn to be over, and a key pressed while the rest of
    it is still going out has nowhere to go -- the interpreter looks at the
    keyboard only while it asks, which is what the original does and what a
    person sees.  Eight tests typed too early and dropped the first letter of
    an order now and then; whether they did depended on how fast they were
    polling, so it showed on one machine and not another and looked like the
    interpreter's fault.

    With `steady`, what is read has to be ready **and the same as the look
    before it**, for the reason `asked` gives.
    """
    deadline = time.time() + longer(timeout)
    what = reader()
    while time.time() < deadline:
        last, what = what, reader()
        if ready(what) and (not steady or what == last):
            return what
        time.sleep(every)
    return what


# The eight marks GAC ends a word with, less the space and the end of string
# marker.  Every one of the adventures we have uses the same table.
WORD_MARKS = ".,-!?:"


def wrapped(texts, width, marks=WORD_MARKS):
    """What print_text should come to, line by line.

    A word ends at a space or at a mark of punctuation -- the original's text
    is words with a terminator of three bits each, and it prints them one at
    a time -- a word that does not fit goes whole onto the next line, and the
    mark or space that ended it follows it wherever it went.  A line that
    fills itself exactly ends there and is not ended again.

    A word has to end **before** the last column and not on it: the original
    leaves that one empty.  Found by playing MegaCorp on the original and on
    ours at once, in test_mirror_z80: its street in Nyhmir says "Paseantes de
    varias razas", where the razas ends exactly at the edge, and the original
    puts it on the next line.

    And what ends a word is held back until it is known whether the next one
    fits: if it does not, the separator goes down with it, so a line that has
    been broken begins with the space that was in front of the word.  That is
    what centres text in the original, and it is what its own code does --
    see doc/pendiente.md for the reading of it.

    Each text is a message of its own and the build that prints them ends a
    line after each one.
    """
    lines, line = [], ""

    def put(char):
        nonlocal line
        line += char
        if len(line) >= width:
            lines.append(line)
            line = ""

    def end_line():
        nonlocal line
        lines.append(line)
        line = ""

    def word(sep, run, in_run):
        nonlocal line
        crowded = len(line) + len(sep) + len(run) >= width
        if sep and not in_run:
            put(sep)                    # one that ends a word stays put
            sep = ""
        if crowded and line:
            end_line()
        for char in sep + run:          # one out of a run goes down with it
            put(char)

    for text in texts:
        run, sep, in_run = "", "", False
        for char in text:
            if char != " " and char not in marks:
                run += char
                continue
            if run:
                word(sep, run, in_run)
                run, in_run = "", False
            elif sep:
                # two separators running: the one held goes out now, and from
                # the column before last it takes the line with it
                put(sep)
                if len(line) == width - 1:
                    end_line()
                in_run = True
            else:
                in_run = False
            sep = char
        if run:
            word(sep, run, in_run)
        elif sep:
            put(sep)
        lines.append(line)              # the new line after each message
        line = ""
    return [one.rstrip() for one in lines if one.strip()]


class Session:
    """A running ZEsarUX, talked to over its remote protocol."""

    # The few machines whose pretty name has nothing of their name in it, so
    # that asking the emulator what it is can still be compared with what was
    # asked for.  P341 comes back as "ZX Spectrum +3 (ROM v4.1)", and the Next
    # is asked for by the name of the board it runs on.
    PRETTY = {"P341": "ZX Spectrum +3", "TBBlue": "ZX Spectrum Next"}

    def __init__(self, machine="48k", port=PORT, extra=()):
        emulator = find_zesarux()
        if not emulator:
            raise RuntimeError("ZEsarUX is not in tools/")
        # Nobody else may be on that port.  One emulator at a time is not a
        # style rule, it is how this works: two sessions on one port both talk
        # to whichever came first, so one run writes its build into the other's
        # machine and both come out wrong.  Three separate hunts have started
        # here, so it is checked before anything is launched.
        self.process = self.socket = None
        self.machine = machine
        # The keys the emulator has been told are down and not yet up: see
        # held, which has to press them again.
        self.down = set()
        try:
            already = socket.create_connection(("127.0.0.1", port), timeout=0.5)
        except OSError:
            pass
        else:
            already.close()
            raise RuntimeError(
                f"something is already listening on port {port}: another "
                "emulator is running, and two of them share one machine"
            )
        self.process = subprocess.Popen(
            [
                emulator, "--noconfigfile", "--machine", machine,
                "--vo", "null", "--ao", "null",
                "--enable-remoteprotocol", "--remoteprotocol-port", str(port),
            ] + list(extra),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        for _ in range(40):
            try:
                self.socket = socket.create_connection(("127.0.0.1", port), timeout=1.0)
                break
            except OSError:
                time.sleep(0.25)
        if self.socket is None:
            self.close()
            raise RuntimeError("ZEsarUX never opened its remote protocol port")
        self.socket.settimeout(8.0)
        self.__drain()
        # And make sure it is ours.  An emulator left behind by a killed run
        # still holds the port, and a session that connects to it looks like a
        # machine that has gone mad: code written into a Spectrum that was
        # asked to be an MSX, memory that reads back as somebody else's ROM.
        # It has cost hours twice, so it is asked outright.
        running = self.command("get-current-machine").strip().splitlines()
        # The name it gives back is the pretty one -- "CPC 6128" for CPC6128,
        # "Amstrad PCW 8256" for PCW8256 -- so the spaces go before comparing.
        def plain(name):
            return "".join(name.lower().split())

        wanted = plain(self.PRETTY.get(machine, machine))
        if running and wanted not in plain(running[0]):
            self.close()
            raise RuntimeError(
                f"asked for {machine} but the emulator on port {port} is "
                f"{running[0]!r}: something else is still running"
            )

    def __drain(self):
        data = b""
        while True:
            try:
                chunk = self.socket.recv(65536)
            except socket.timeout:
                break
            if not chunk:
                break
            data += chunk
            # The prompt is a different one while the processor is held,
            # and not knowing it cost every order given in that state the
            # whole of the socket's timeout.  That was taken for a while for
            # the emulator running slower after a stop, which it does not.
            if data.endswith(b"command> ") or data.endswith(b"command@cpu-step> "):
                break
        return data.decode("latin-1")

    def command(self, text):
        said = text.split()
        if len(said) == 3 and said[0] == "send-keys-event":
            if said[2] == "0":
                self.down.discard(said[1])
            else:
                self.down.add(said[1])
        self.socket.sendall(text.encode("latin-1") + b"\n")
        return self.__drain()

    def load(self, path):
        # The ROM has to finish booting or the snapshot will not take.
        time.sleep(BOOT_SECONDS)
        return self.command(f"smartload {os.path.abspath(path)}")

    def pc(self):
        reply = self.command("get-registers")
        found = re.search(r"PC=([0-9A-Fa-f]{4})", reply)
        return int(found.group(1), 16) if found else None

    # The emulator's memory zones.  Reading without one gives what the
    # processor would read, which on an Amstrad is the upper ROM at $C000 and
    # not the screen underneath it: a loading screen put up by BASIC is
    # invisible that way until the interpreter pages the ROM out.  Zone zero
    # is the machine's RAM, as it is laid out.
    RAM = 0

    MAPPED = -1  # what the processor itself would see

    # Where the Next's own page zero begins inside that zone.  The emulator
    # keeps a quarter of a megabyte of its own in front of it, so page p of
    # the machine is at (p + 32) * 8192 and not at p * 8192; layer 2, which is
    # pages sixteen to twenty one, is therefore at 48 * 8192.  Measured by
    # writing through a mapped window and looking for it.
    NEXT_PAGE_0 = 32 * 8192

    def read(self, address, length, zone=None):
        # A zone is set for this read and put back afterwards.  Leaving it set
        # is a trap: everything else, the flag a test waits on included, would
        # then be looked for in the video chip's memory or wherever it was
        # pointed, and a run that works looks like one that hangs.
        if zone is not None:
            self.command(f"set-memory-zone {zone}")
        out = bytearray()
        while length:
            piece = min(length, 1024)
            reply = self.command(f"read-memory {address} {piece}")
            digits = "".join(re.findall(r"[0-9A-Fa-f]{2}", reply.split("\n", 1)[0]))
            out += bytes.fromhex(digits[: piece * 2])
            address += piece
            length -= piece
        if zone is not None:
            self.command(f"set-memory-zone {self.MAPPED}")
        return bytes(out)

    def start_code(self, blob, at, flag, wanted=0xFF, tries=3, timeout=25.0):
        """Put a build in memory, start it, and say whether it got going.

        Writing straight into a running machine is how the Amstrads and the
        PCW are driven, and on the PCW it is now and then too early: with no
        disk in it that machine is still busy with the loader its keyboard
        gave it, and once in a while that treads on what has just been
        written.

        Two things are done about it.  The machine is **held for the whole of
        the writing**, so that nothing of its own runs between the first byte
        and the jump and there is no moment to tread in; and what was written
        is **read back and compared** before the processor is pointed at it.
        The second is what the first cannot promise: a byte that went astray
        before the hold began would otherwise be found by the eye instead, as
        a picture with points the reference has not got -- which is what
        test_graphics_pcw used to show every few runs, once a run and never
        the same drawing twice.  Looking at whether it reached its mark does
        not catch that, because code with a byte changed can still finish.

        If the check fails, or the mark never arrives, the whole thing is put
        back and tried again.

        And on the PCW the loader is caught with whatever map it has at that
        moment, which is not always the one a boot sector is started with:
        one run in five or so the top of memory is bank 7 and not bank 3, and
        the keyboard, which the controller keeps in the last sixteen bytes of
        bank 3, is not at $FFF0 -- every key reads as up, and the test that
        holds one fails.  So bank 3 is put back at $C000 before the jump, as
        the boot sector would have it; the build itself is far below.
        """
        def start():
            if self.machine.upper().startswith("PCW"):
                self.command(f"write-port {PCW_TOP_PORT} {PCW_BANK_3}")
            self.command(f"set-register PC={at:04X}H")

        for attempt in range(tries):
            if not self.put(blob, at, tries=1, then=start):
                continue
            if self.wait_for(flag, wanted, timeout=timeout, every=0.2):
                return True
        return False

    def put(self, blob, at, tries=3, then=None):
        """Write something into the machine and make sure it landed whole.

        The machine is held for the whole of it, so that nothing of its own
        runs between the first byte and the last, and what was written is
        read back and compared before the hold is let go.  `then` is anything
        that has to happen while it is still held -- pointing the processor
        at what has just arrived, which is what start_code wants -- and it is
        only done once the check has passed.  Says whether it landed.

        A single byte written as a signal to code that is already running is
        not this: that one is meant to be seen and changed, so there is
        nothing to read back and nothing to gain by stopping the machine to
        write it.
        """
        for attempt in range(tries):
            with self.held():
                for offset in range(0, len(blob), 512):
                    piece = blob[offset:offset + 512]
                    self.command(
                        f"write-memory-raw {at + offset} " + piece.hex().upper()
                    )
                if self.read(at, len(blob)) != blob:
                    continue            # the hold is let go on the way out
                if then is not None:
                    then()
                return True
        return False

    def jump(self, at):
        """Point the processor at `at` with the machine held still.

        Writing the program counter of a processor that is running is not
        safe: the emulator takes its orders on a thread of its own, and a
        counter changed between an instruction's first byte and the rest
        finishes that instruction with bytes from the new place -- a CALL whose
        address comes out of whatever is there.  The Next's picture test caught
        that sending the machine into its database; see doc/pendiente.md.  So
        the processor is stopped for the moment the counter is written."""
        with self.held():
            self.command(f"set-register PC={at:04X}H")

    @contextlib.contextmanager
    def held(self):
        """The machine stopped for as long as the block lasts, and let go at
        the end of it.  Anything that sets up more than the program counter --
        a stack pointer, memory the running code might read -- goes in here
        whole: a register changed while the processor runs is changed under
        whatever it happens to be doing.

        **Stopping lets go of every key**, and that is the emulator's doing:
        going into its step mode empties the keyboard, as its debugger does,
        so a key held down came back up and the machine saw it let go.
        Measured on the CPC, the MSX and the PCW alike, and it is the going
        in and not the coming out: a key sent down while the machine is
        stopped is still down after.  So the keys that were down are sent
        down again as soon as it stops, and a key held across a jump stays
        held."""
        self.command("enter-cpu-step")
        for code in sorted(self.down):
            self.command(f"send-keys-event {code} 1")
        try:
            yield self
        finally:
            self.command("exit-cpu-step")

    def wait_for(self, address, wanted, timeout=20.0, every=0.4):
        """Run until a byte in memory takes a value, and say whether it did.
        Look often when what happens after the wait is being measured, because
        whatever runs between the end and the next look is counted too.

        The wait is in seconds of ours, and what it is waiting for happens in
        the machine's, which are not the same length when several emulators
        are sharing one processor: see `longer`."""
        deadline = time.time() + longer(timeout)
        while time.time() < deadline:
            time.sleep(every)
            if self.pc() and self.read(address, 1)[0] == wanted:
                return True
        return False

    def wait_in(self, low, high, timeout=20.0, every=0.02):
        """Run until the program counter is somewhere between those two, and
        say whether it got there.

        What this is for is waiting for a ROM to finish booting.  The usual
        way was to sleep for as long as it usually takes, and that is a guess
        with a machine on the other end of it: measured on a 48, the boot
        takes between 2,35 and 2,71 seconds against a sleep of three, and the
        three are spent whether it took two or four.

        Where it matters is the tape tests.  A tape starts rolling when the
        emulator starts and does not wait, so every tenth of a second spent
        not looking is tape gone past, and a block that has gone past leaves
        the ROM waiting for a leader that is never coming back -- which reads
        as an interpreter that cannot load.  Eight goes each way: seven of
        eight asleep, eight of eight looking.
        """
        deadline = time.time() + longer(timeout)
        while time.time() < deadline:
            if low <= self.pc() <= high:
                return True
            time.sleep(every)
        return False

    def seconds_until(self, flag, hz, wanted=0xFF, timeout=120.0):
        """Seconds of the real machine, at `hz`, from the partial counter being
        cleared to the byte at `flag` taking `wanted`; None if it never does.

        The emulator's cycle counter is exact, but nothing stops it: a
        breakpoint on the loop a build parks in was set for a long time on the
        belief that it froze the counter with the machine, and it does not --
        outside the emulator's step mode a breakpoint fires and the machine
        carries on, and in step mode the run that would wait for it brings the
        emulator down.  So whatever passes between the flag going up and it
        being looked at is counted too.  Looked at every half second that
        added three tenths to every picture; every hundredth, it adds about
        that and no more.

        And it looks at the flag and nothing else: asking for the registers
        this often brings the emulator down, where reading a byte does not,
        which is why this is not `wait_for`.  See doc/pendiente.md, «El reloj
        de las pruebas contaba de más»."""
        deadline = time.time() + longer(timeout)
        while time.time() < deadline:
            if self.read(flag, 1)[0] == wanted:
                reply = self.command("get-tstates-partial")
                return int(reply.split("\n")[0].strip()) / hz
            time.sleep(0.01)
        return None

    def wait_for_change(self, address, was, timeout=20.0, every=0.05):
        """The other way round from `wait_for`: run until a byte stops being
        what it was, and say whether it did.  What it is for is proving that
        something is still running rather than waiting for it to arrive at an
        answer -- put a value of one's own where the machine writes every time
        round its loop, and the loop itself takes it away."""
        deadline = time.time() + longer(timeout)
        while time.time() < deadline:
            time.sleep(every)
            if self.pc() and self.read(address, 1)[0] != was:
                return True
        return False

    # Where each key sits in the Spectrum matrix: which half row, which bit.
    KEY_MATRIX = {}
    for _row, _keys in enumerate([
        ".ZXCV", "ASDFG", "QWERT", "12345", "09876", "POIUY",
        "@LKJH", " .MNB",
    ]):
        for _bit, _key in enumerate(_keys):
            if _key != ".":
                # "@" stands for enter, which has no printable character
                KEY_MATRIX[chr(13) if _key == "@" else _key] = (_row, _bit)

    # The two shifts, which have no character of their own, and the marks
    # that need one held with them.  A full stop on a Spectrum is symbol
    # shift and M together.
    SYMBOL_SHIFT = (7, 1)
    CAPS_SHIFT = (0, 0)
    SYMBOLS = {".": "M", ",": "N", "-": "J", "!": "1", "?": "C", ":": "Z"}

    def hold(self, row=None, bit=None):
        """Hold one key down, or let everything go when given nothing."""
        rows = ["FF"] * 8
        if row is not None:
            rows[row] = f"{0xFF ^ (1 << bit):02X}"
        return self.command("set-ui-io-ports " + "".join(rows) + "00")

    def hold_both(self, first, second):
        """Hold two keys at once, which is how a mark is typed."""
        rows = [0xFF] * 8
        for row, bit in (first, second):
            rows[row] ^= 1 << bit
        return self.command(
            "set-ui-io-ports " + "".join(f"{r:02X}" for r in rows) + "00"
        )

    # What an MSX keeps its typing in, and the two pointers that say how
    # much of it there is: where the next character will be taken from, and
    # where the next one typed would go.
    MSX_KEYBUF = 0xFBF0
    MSX_PUTPNT = 0xF3F8
    MSX_GETPNT = 0xF3FA

    def msx_type(self, text):
        """Type a whole line at an MSX's BASIC, by putting it in the buffer
        the keyboard fills and saying it is full.

        Sending the keys themselves does not do here: the marks an order needs
        -- the quotes, the colon, the comma of `BLOAD"CAS:",R` -- never arrive,
        whether they are sent as keys or as a string, and a command without
        them is not the command.  What BASIC reads is this buffer, so this is
        what is written.
        """
        data = text.encode("ascii")
        end = self.MSX_KEYBUF + len(data)
        self.command(f"write-memory-raw {self.MSX_KEYBUF} " + data.hex().upper())
        # Both pointers in one go, in the order they sit in memory.
        pair = "".join(f"{v & 0xFF:02X}{v >> 8:02X}" for v in (end, self.MSX_KEYBUF))
        return self.command(f"write-memory-raw {self.MSX_PUTPNT} " + pair)

    # How long to wait before pressing a key again straight after letting it
    # go.  Every interpreter here decides what a typed key is by the Spectrum
    # ROM's rules, as the original did, and those forget a key five frames
    # after it is let go: pressed again sooner, it is the same key still held,
    # and a double letter comes out single.  The emulators run a Next at about
    # a quarter of its speed and the rest at about half, so a tenth of a
    # second of the machine's is up to four tenths of ours.
    SAME_KEY_GAP = 0.5

    def type(self, text, hold_for=0.12):
        """Type at the keyboard, one key at a time, letting each go before the
        next.  Driving the matrix directly keeps the timing ours rather than
        the emulator's, which drops keys when they are sent in a stream."""
        last = None
        for char in text.upper():
            if char == last:
                time.sleep(self.SAME_KEY_GAP)
            last = char
            with_shift = self.SYMBOLS.get(char)
            if with_shift:
                self.hold_both(self.SYMBOL_SHIFT, self.KEY_MATRIX[with_shift])
            else:
                where = self.KEY_MATRIX.get(char)
                if where is None:
                    continue
                self.hold(*where)
            time.sleep(hold_for)
            self.hold()
            time.sleep(hold_for)

    # Most of the emulator's key numbers are the ASCII of what is printed on
    # the key, but not all: these are the ones that are not.
    EVENT_KEYS = {chr(13): 129, chr(10): 129, chr(8): 132, ".": 183}

    # The marks that share a key with something else need shift held down,
    # and the emulator counts shift as a key of its own; 133 is one of the
    # three numbers that behave as one.  The pairs are an Amstrad's, which is
    # where this is needed: typing LOAD"NAME at its BASIC wants a quote.
    SHIFT_KEY = 133
    SHIFTED = {'"': "2", "!": "1", "#": "3", "$": "4", "%": "5", "&": "6",
               "'": "7", "(": "8", ")": "9", "=": "-", "*": ":", "+": ";",
               "<": ",", ">": ".", "?": "/"}

    def type_keys(self, text, hold_for=0.06):
        """Type at a keyboard the matrix cannot be reached through, which is
        every machine here but the Spectrum.  The emulator will press and
        release a key on demand, which comes to the same thing and keeps the
        timing ours: sending a whole string at it drops letters.  The codes
        are ASCII, a letter in lower case, and enter is 129."""
        last = None
        for char in text:
            with_shift = self.SHIFTED.get(char)
            base = with_shift or char
            code = self.EVENT_KEYS.get(base, ord(base.lower()))
            if code == last:
                # The same key twice running needs a gap between them or the
                # machine takes it for one long press: "&3FFF" comes out as
                # "&3FF" without this.
                time.sleep(self.SAME_KEY_GAP)
            if with_shift:
                self.command(f"send-keys-event {self.SHIFT_KEY} 1")
                time.sleep(hold_for)
            self.command(f"send-keys-event {code} 1")
            time.sleep(hold_for)
            self.command(f"send-keys-event {code} 0")
            if with_shift:
                self.command(f"send-keys-event {self.SHIFT_KEY} 0")
            last = code
            time.sleep(hold_for)

    def keys(self, text, pause=100):
        """Type something, as if at the keyboard.  The pause is how long each
        key is held, in milliseconds."""
        return self.command(f"send-keys-string {pause} {text}")

    def enter(self, pause=100):
        return self.command(f"send-keys-ascii {pause} 13")

    def close(self):
        try:
            if self.socket:
                self.command("quit")
                self.socket.close()
        except OSError:
            pass
        try:
            self.process.terminate()
            self.process.wait(timeout=5)
        except Exception:
            self.process.kill()


def run(snapshot, listing, flag="done_flag", flag_value=0xFF, reads=(), machine="48k"):
    """Load a snapshot, wait for the program to say it finished, and read
    memory.  `reads` is a list of (address, length)."""
    session = Session(machine=machine)
    try:
        session.load(snapshot)
        address = label_address(listing, flag)
        finished = session.wait_for(address, flag_value)
        return finished, [session.read(start, size) for start, size in reads]
    finally:
        session.close()
