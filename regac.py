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
"""regac, from wherever it is called, with nothing installed:

    python E:\\proyectos\\reGAC\\regac.py make faro.toml

the same as `python -m regac` from this folder, or `regac` once installed.
It is what deGAC.py and runGAC.py already were: a script, and Python puts the
folder of a script it runs where it looks for what it imports, which is where
the package is.  `python -m regac` looks in the folder it is run from, so it
does not find the package from anywhere else; this does.

It can be called regac.py beside the folder regac/ because a package wins
over a module of the same name: `import regac`, and `python -m regac`, still
find the folder.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from regac.__main__ import main  # noqa: E402

if __name__ == "__main__":
    main()
