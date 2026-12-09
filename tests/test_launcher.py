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
"""The tools from a folder that is not reGAC's, with nothing installed.

Decided by the user: an adventure's project lives in a folder of its own, not
in reGAC's, and nothing is to be set in the environment to reach reGAC from
there.  regac.py, deGAC.py and runGAC.py are scripts, and a script finds the
package beside it.
"""

import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXAMPLE = os.path.join(ROOT, "ejemplo")


def away(tmp_path):
    """The example, copied to a folder of its own, and an environment that
    says nothing of where reGAC is."""
    for name in ("faro.gac", "faro.toml", "solucion.txt", "letras.bin"):
        shutil.copy(os.path.join(EXAMPLE, name), tmp_path)
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    return env


# -S leaves out site-packages, where a test environment has reGAC installed:
# so the scripts are held to finding it themselves, as the system's Python
# with nothing installed would have them do.


def test_regac_py_works_from_another_folder(tmp_path):
    env = away(tmp_path)
    done = subprocess.run(
        [sys.executable, "-S", os.path.join(ROOT, "regac.py"), "play", "faro.gac",
         "solucion.txt", "--expect", "Fin de la aventura"],
        cwd=tmp_path, env=env, capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr


def test_regac_py_converts_from_another_folder(tmp_path):
    """And what it writes, it writes where it is told, which is relative to
    where it was called from and not to reGAC."""
    env = away(tmp_path)
    done = subprocess.run(
        [sys.executable, "-S", os.path.join(ROOT, "regac.py"), "zxv", "faro.gac",
         "tarjeta"],
        cwd=tmp_path, env=env, capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr
    assert (tmp_path / "tarjeta" / "faro.bas").exists()


def test_rungac_reads_a_source_from_another_folder(tmp_path):
    env = away(tmp_path)
    done = subprocess.run(
        [sys.executable, "-S", os.path.join(ROOT, "runGAC.py"), "faro.gac"],
        cwd=tmp_path, env=env, input="MIRAR\n", capture_output=True,
        text=True, encoding="utf-8", errors="replace")
    assert done.returncode == 0, done.stdout + done.stderr
    assert "faro" in done.stdout


def test_the_package_is_still_the_package():
    """regac.py beside regac/: the folder wins, so the package is what an
    import of regac finds, and what python -m regac runs."""
    done = subprocess.run(
        [sys.executable, "-c", "import regac; print(regac.__file__)"],
        cwd=ROOT, capture_output=True, text=True)
    assert done.stdout.strip().endswith(os.path.join("regac", "__init__.py"))
