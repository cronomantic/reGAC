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
"""An adventure converted to ZX-V's BASIC, played on the machine.

regac/zxv.py turns an adventure into a listing; this puts it on a card the
way a player would have it -- the .bas and the .bin -- and loads it with LOAD
and RUN.  Built with log and script, the program reads its orders from
ordenes.txt instead of the keyboard, because a key typed while a picture is
being drawn would be lost, and writes everything it prints to salida.txt as
well as to the screen.  What it says is held to runGAC.py, line by line, at
the Spectrum's thirty two columns.
"""

import io
import contextlib
import json
import os
import sys

try:
    import pytest
except ImportError:
    pytest = None

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import zxv  # noqa: E402
from regac.play import interpreter_class, orders_of  # noqa: E402
from regac.viewer import read_adventure  # noqa: E402
from regac.zxv import convert  # noqa: E402

FARO = os.path.join(ROOT, "ejemplo", "faro.gac")
SOLUTION = os.path.join(ROOT, "ejemplo", "solucion.txt")
COLUMNS = 32

if pytest is not None:
    needs_tools = pytest.mark.skipif(
        not zxv.available(), reason="zxv-cli and zxv-check must be in tools/zxv/")
    is_slow = pytest.mark.skipif(
        not os.environ.get("REGAC_SLOW"),
        reason="set REGAC_SLOW=1: each walk is minutes of the machine")
else:

    def needs_tools(func):
        return func

    is_slow = needs_tools


def played(ddb, name, orders, card, frames):
    """Play `orders` at the converted adventure and give back what it said,
    with its user defined graphics turned back into the letters they draw."""
    from regac.zxv import Converter

    os.makedirs(card, exist_ok=True)
    listing, data = convert(ddb, name, log=True, script=True)
    for suffix, content in ((".bas", listing), (".bin", data)):
        with open(os.path.join(card, name + suffix), "wb") as f:
            f.write(content)
    with open(os.path.join(card, "ordenes.txt"), "w", encoding="latin-1",
              newline="\n") as f:
        f.write("".join(order + "\n" for order in orders))
    zxv.type_in(card, 'LOAD "%s.bas"\\nRUN\\n' % name, frames)
    assert os.path.exists(os.path.join(card, "fin.txt")), (
        "the game never got to its end: an error, or too few frames")
    with open(os.path.join(card, "salida.txt"), "rb") as f:
        said = f.read().decode("latin-1")
    letters = Converter(ddb, name).letters
    back = {chr(code): char for char, code in letters.udg.items()}
    return "".join(back.get(c, c) for c in said)


def reference(ddb, orders):
    """What runGAC.py says to the same orders, cut at the screen's width the
    way the machine cuts it: runGAC leaves that to the terminal."""
    base = interpreter_class()
    orders = list(orders)

    class Scripted(base):
        def input(self):
            self.line_remain = self.width
            if not orders:
                return None
            order = orders.pop(0)
            print(order)
            return order

        def wait_key_or_timeout(self, timeout_frames):
            return True

    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        game = Scripted(ddb, COLUMNS)
        assert game.start_adventure()
        while not game.main_loop():
            pass
        game.tell_the_score()
    lines = []
    for line in out.getvalue().split("\n"):
        while len(line) > COLUMNS:
            lines.append(line[:COLUMNS])
            line = line[COLUMNS:]
        lines.append(line)
    return lines


def same(ddb, orders, zx):
    """The two, line by line, blank lines and trailing spaces apart."""
    tidy = [line.rstrip() for line in reference(ddb, orders) if line.strip()]
    ours = [line.rstrip() for line in zx.splitlines() if line.strip()]
    return tidy, ours


@needs_tools
def test_the_listing_reads(tmp_path):
    ddb = read_adventure(FARO, "spectrum")
    listing, _ = convert(ddb, "faro")
    assert zxv.check(listing.decode("latin-1"), str(tmp_path)) == ""


@needs_tools
def test_the_lighthouse_is_won_as_runGAC_wins_it(tmp_path):
    ddb = read_adventure(FARO, "spectrum")
    with open(SOLUTION, encoding="utf-8") as f:
        orders = orders_of(f.read())
    zx = played(ddb, "faro", orders, str(tmp_path / "card"), frames=8000)
    tidy, ours = same(ddb, orders, zx)
    assert ours == tidy
    assert "Fin de la aventura" in " ".join(zx.split())


# What the game leaves of the BASIC's memory, at the end of a walk, has to be
# enough for what a walk may not have done: SAVE's copy of the game, some six
# hundred bytes at Bangkok, and DO's eight levels of LOCAL.  Bangkok's second
# part, the largest, ends with about six thousand.
LEFT_AT_LEAST = 4096


def a_walk(ddb):
    """For an adventure with no walk of its own: a look, the inventory, the
    ways it knows, taking and examining six of its nouns, dropping one, a word
    it does not, and the ways again."""
    verbs = {w.upper() for w in ddb.get("verbs", {})}
    nouns = [w.upper() for w, _ in sorted(ddb.get("nouns", {}).items(),
                                          key=lambda x: x[1])][:6]

    def known(*words):
        return next((w for w in words if w in verbs), None)

    orders = [w for w in (known("MIRAR", "REDESCRIBIR", "LOOK"),
                          known("INVENTARIO", "I")) if w]
    ways = [w for w in ("NORTE", "SUR", "ESTE", "OESTE", "SUBIR", "BAJAR",
                        "ARRIBA", "ABAJO", "ENTRAR", "SALIR", "N", "S", "E",
                        "O") if w in verbs][:8]
    take, look, drop = (known("COGER", "COGE"), known("EXAMINAR", "EXAMINA"),
                        known("DEJAR", "DEJA"))
    orders += ways[:4]
    for noun in nouns:
        orders += [f"{verb} {noun}" for verb in (take, look) if verb]
    if drop and nouns:
        orders.append(f"{drop} {nouns[0]}")
    return orders + ["XYZZY"] + ways[4:] + ways[:2]


def left(card):
    """What FREE said when the game ended, which it writes in fin.txt."""
    with open(os.path.join(card, "fin.txt"), encoding="latin-1") as f:
        return int(f.read().split()[1])


@needs_tools
@is_slow
@pytest.mark.parametrize("name", ["megacorp2", "Bangkok2", "quijote2",
                                  "megacorp1", "Bangkok1", "quijote1",
                                  "vajillas1", "vajillas2"])
def test_a_walk_says_what_runGAC_says(tmp_path, name):
    """The mirror's walks where there is one, and one out of the vocabulary
    where there is not: every adventure there is, on the machine."""
    from test_mirror_z80 import WALKS

    with open(os.path.join(ROOT, "snapshots", name + ".json"),
              encoding="utf-8") as f:
        ddb = json.load(f)
    orders = WALKS.get(name) or a_walk(ddb)
    card = str(tmp_path / "card")
    zx = played(ddb, name.lower(), orders, card, frames=40000)
    tidy, ours = same(ddb, orders, zx)
    assert ours == tidy
    assert left(card) >= LEFT_AT_LEAST, left(card)


# -- noises ------------------------------------------------------------------

EFFECTS = os.path.join(ROOT, "z80", "common", "effects.asm")
SAMPLE_HZ = 48000


def test_the_noises_are_the_machines():
    """The five an adventure has when it names none: the table every machine
    plays, which is in effects.asm when the adventure has none of its own."""
    from regac.zxv import NOISES

    names = {"OUT_OF_TONE": 0, "OUT_OF_NOISE": 1, "OUT_OF_BOTH": 2}
    with open(EFFECTS, encoding="utf-8") as f:
        text = f.read()
    ours = text.split("ELSE", 1)[1].split("ENDIF", 1)[0]
    table = []
    for line in ours.splitlines():
        line = line.split(";")[0].strip()
        if line.startswith("db"):
            *numbers, out_of = (v.strip() for v in line[2:].split(","))
            table.append(tuple(int(v) for v in numbers) + (names[out_of],))
    assert table == NOISES


def sounding(path):
    """When the recording sounds: (from, to, hertz at the start, hertz at the
    end) for every stretch, counted in windows of five thousandths."""
    import struct
    import wave

    with wave.open(path) as w:
        n = w.getnframes()
        both = struct.unpack("<%dh" % (2 * n), w.readframes(n))
    mono = [(both[2 * i] + both[2 * i + 1]) / 2 for i in range(n)]

    def loud(a, b):
        part = mono[a:b]
        mean = sum(part) / len(part)
        return (sum((x - mean) ** 2 for x in part) / len(part)) ** 0.5

    def hertz(a, b):
        part = mono[a:b]
        mean = sum(part) / len(part)
        crossings = sum(1 for i in range(1, len(part))
                        if (part[i - 1] - mean) * (part[i] - mean) < 0)
        return crossings / 2 / ((b - a) / SAMPLE_HZ)

    window = SAMPLE_HZ // 200
    out, on = [], None
    for at in range(0, n - window, window):
        if loud(at, at + window) > 300:
            on = at if on is None else on
        elif on is not None:
            out.append((on, at, hertz(on, on + 800), hertz(at - 800, at)))
            on = None
    return out


@needs_tools
def test_a_noise_lasts_and_moves_as_on_the_machines(tmp_path):
    """Played by game.bas's own PROC ruido: noise one rises, two falls, and
    each lasts what the speaker of a Spectrum takes over it, to a frame."""
    from regac.zxv import NOISE_LINE, NOISES, noise_steps

    with open(os.path.join(ROOT, "zxv", "game.bas"), encoding="utf-8") as f:
        shared = f.read().splitlines()
    program = ["10 LET nz=5: PROC ruido(1): PAUSE 50: PROC ruido(2): STOP"]
    program += [line for line in shared                 # PROC ruido
                if 3981 <= int(line.split()[0]) <= 3987]
    for n, noise in enumerate(NOISES, 1):
        mixer, steps = noise_steps(*noise)
        values = [mixer, len(steps)] + [v for one in steps for v in one]
        program.append("%d DATA %s" % (NOISE_LINE + n,
                                       ",".join(str(v) for v in values)))
    card = tmp_path / "card"
    card.mkdir()
    (card / "t.bas").write_text("\n".join(program) + "\n", newline="\n")
    wav = str(tmp_path / "t.wav")
    zxv.type_in(str(card), 'LOAD "t.bas"\nRUN\n', 300, wav=wav)
    heard = sounding(wav)
    assert len(heard) == 2, heard
    for (start, end, first, last), noise in zip(heard, NOISES[:2]):
        pitch, waves, step, _ = noise
        cycles = 0
        for _ in range(waves):
            cycles += 16 * pitch + 100
            pitch = max(1, min(255, pitch + step))
        lasts = (end - start) / SAMPLE_HZ
        assert abs(lasts - cycles / 3500000) < 1 / 60 + 0.005, (noise, lasts)
        assert (first < last) == (noise[2] < 0), (noise, first, last)


# -- the command ---------------------------------------------------------------

def test_the_command_writes_what_convert_gives(tmp_path):
    import subprocess

    done = subprocess.run(
        [sys.executable, "-m", "regac", "zxv", FARO, str(tmp_path)],
        cwd=ROOT, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    listing, data = convert(read_adventure(FARO, "zxv"), "faro")
    assert (tmp_path / "faro.bas").read_bytes() == listing
    assert (tmp_path / "faro.bin").read_bytes() == data


def test_the_command_will_not_take_a_name_the_card_cannot(tmp_path):
    import subprocess

    done = subprocess.run(
        [sys.executable, "-m", "regac", "zxv", FARO, str(tmp_path),
         "--name", "el faro"],
        cwd=ROOT, capture_output=True, text=True)
    assert done.returncode != 0
    assert not os.listdir(tmp_path)


def test_make_converts_it_too(tmp_path):
    import subprocess

    done = subprocess.run(
        [sys.executable, "-m", "regac", "make",
         os.path.join(ROOT, "ejemplo", "faro.toml"), "-t", "zxv",
         "-o", str(tmp_path)],
        cwd=ROOT, capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr
    listing, data = convert(read_adventure(FARO, "zxv"), "faro")
    assert (tmp_path / "zxv" / "faro.bas").read_bytes() == listing
    assert (tmp_path / "zxv" / "faro.bin").read_bytes() == data
