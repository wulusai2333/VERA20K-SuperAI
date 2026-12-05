#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Skill wrapper: ``tools/terrain_codec.py`` with the map's theater INI filled in.

``tools/terrain_codec.py`` is the implementation -- export / import / patch /
lookup / render / verify / info, all of them.  This file only forwards to it.
The one added behaviour is the theater table: a map stores ``[Map] Theater=``
(snow/temperate/desert/urban), while the encoder wants the retail ``*md.ini``
whose ``[TileSetNNNN]`` groups define the absolute tile ranges.  The wrapper
reads ``[Map]`` once, asks ``theater_terrain.ini_path`` for that INI, and
appends ``--theater-ini <path>`` when the file exists.  Any failure to read or
parse the map is a skip, never an error: the wrapped command still runs and
reports its own problem.

Wrapper-only flags (everything else belongs to ``tools/terrain_codec.py``):

    --selftest         synthetic 10x4 map checks; no real map is read
    --no-theater-ini   do not append the automatic ``--theater-ini``

``import`` and ``patch`` never get the automatic flag: they re-encode a table
the caller already supplied and the theater table does not change that path.

    python terrain_codec.py --selftest
    python terrain_codec.py info   --src in.yrm
    python terrain_codec.py export --src in.yrm --out cells.csv
    python terrain_codec.py export --src in.yrm --out records.csv --grain record
    python terrain_codec.py import --src in.yrm --table cells.csv --out out.yrm
    python terrain_codec.py patch  --src in.yrm --patch fix.csv --dry-run
    python terrain_codec.py lookup --src in.yrm --sector E1
    python terrain_codec.py lookup --src in.yrm --cell 12,34 --radius 2
    python terrain_codec.py render --src in.yrm --sector E1 --view both --out E1.png
    python terrain_codec.py verify --src in.yrm --roundtrip

``--help`` is forwarded to the implementation, so it prints the main tool's
help (including ``--sector-size`` / ``--tick-step`` / ``--max-edge`` /
``--theater-ini``); the two wrapper-only flags above are documented here only.

Exit codes are ``terrain_codec``'s own: 0 success, 2 input/format error,
3 verification failure, 4 overwrite protection.  ``--selftest`` returns 0 only
when every synthetic check passes.
"""
from __future__ import annotations

import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.dirname(HERE)
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(SKILL_DIR)))
TOOLS_DIR = os.path.join(REPO_ROOT, "tools")

#: tools/ has to win the name ``terrain_codec``: this file has the same
#: basename, so putting scripts/ first would make the import pull the wrapper
#: in again (a partially initialised module with no ``main``).
if TOOLS_DIR not in sys.path:
    sys.path.insert(0, TOOLS_DIR)

import terrain_codec as tc  # noqa: E402  (the implementation, not this file)

if HERE not in sys.path:
    sys.path.append(HERE)  # appended, so ``terrain_codec`` still means tools/
import theater_terrain as tt  # noqa: E402  (same-dir sibling: theater -> INI)

THEATER_INI = "--theater-ini"
NO_THEATER_INI = "--no-theater-ini"
#: Commands whose write path never consults the theater table.
THEATER_INI_SKIP = ("import", "patch")


def _option(argv, name):
    """Value of ``--name value`` or ``--name=value``; ``None`` when absent."""
    for index, token in enumerate(argv):
        if token == name:
            return argv[index + 1] if index + 1 < len(argv) else None
        if token.startswith(name + "="):
            return token.split("=", 1)[1]
    return None


def theater_ini_for(src):
    """Retail theater INI for the map's ``[Map] Theater=``, or ``None``.

    Only ``[Map]`` is read, never the terrain payload.  Every failure is a
    skip: a missing map, no ``[Map]`` section, an unknown theater name, or a
    checkout without the gitignored retail snapshot all leave the wrapped
    command unchanged so it can report the real problem itself.
    """
    if not src:
        return None
    try:
        text = tc.vm.read_text(os.path.abspath(src))
        path = tt.ini_path(tt.theater_of(text))
    except (SystemExit, Exception):  # noqa: BLE001 - a convenience, never fatal
        return None
    return path if os.path.isfile(path) else None


def forwarded_argv(argv):
    """``argv`` for ``terrain_codec.main``: wrapper flags handled, INI injected."""
    argv = list(argv)
    disabled = NO_THEATER_INI in argv
    if disabled:
        argv = [token for token in argv if token != NO_THEATER_INI]
    if disabled or not argv or argv[0] in THEATER_INI_SKIP:
        return argv
    if _option(argv, THEATER_INI) is not None:  # explicit choice wins
        return argv
    path = theater_ini_for(_option(argv, "--src"))
    if path is None:
        return argv
    return argv + [THEATER_INI, path]


def fail(message):
    print("terrain_codec: FAIL %s" % message, file=sys.stderr)
    raise SystemExit(2)


def synthetic_map(width, height, newline="\n"):
    """Map text for a fully covered ``width x height`` diamond.

    One ground record per display cell, one pair record wherever the pair
    falls inside the diamond (every column but the last), so the stream has
    exactly ``height * (2 * width - 1)`` records -- the same count
    ``terrain_codec`` calls "fully covered" and the shape retail maps carry.
    """
    records = {}
    for y in range(height):
        for x in range(width):
            ground = (x + y + 1, y - x + width)
            records[ground] = [ground[0], ground[1], 0, 0, 4, 0]
            if x < width - 1:
                pair = (x + y + 2, y - x + width)
                records[pair] = [pair[0], pair[1], 0, 0, 4, 0]
    rows = [records[key] for key in sorted(records, key=lambda key: (key[1], key[0]))]
    return ("[Basic]\nName=terrain-codec-selftest\n\n"
            "[Map]\nSize=0,0,%d,%d\nLocalSize=0,0,%d,%d\nTheater=Temperate\n\n%s"
            % (width, height, width, height,
               tc.vm.encode_terrain(rows, newline)))


def selftest():
    """Synthetic map only: the codec contract, the wrapper contract, no real map."""
    checks = []

    def check(name, condition):
        if not condition:
            fail("selftest: %s" % name)
        checks.append(name)

    if getattr(tc.vm, "lzokay", None) is None:
        fail("selftest needs the LZO codec: "
             "python -m pip install -r tools/requirements.txt")

    with tempfile.TemporaryDirectory(prefix="ra2-terrain-codec-") as tmp:
        path = os.path.join(tmp, "selftest.yrm")
        with open(path, "wb") as handle:
            handle.write(synthetic_map(10, 4).encode("latin-1"))

        mt = tc.load_terrain(path)
        check("10x4 map loads as 40 display cells", len(mt.cells) == 40)
        check("fully covered 10x4 map has 76 records", len(mt.records) == 76)
        # A sector is clipped to the map, never padded: a 10-wide map's A1
        # ends at x=9 even though the default sector edge is 16.
        check("default sector 16 clips A1 to the map",
              tc.sector_bounds(mt, "A1") == (0, 0, 9, 3))
        mt8 = tc.load_terrain(path, sector_size=8)
        check("--sector-size 8 moves the A/B boundary",
              tc.sector_bounds(mt8, "B1") == (8, 0, 9, 3))
        check("cell (8,0) carries sector B1 at size 8",
              mt8.cells[(8, 0)].sector_id == "B1")

        out_dir = os.path.join(tmp, "out")
        code = tc.main(["verify", "--src", path, "--roundtrip", "--out", out_dir])
        check("verify --roundtrip exits 0", code == 0)
        roundtrip = os.path.join(out_dir, "selftest.yrm.roundtrip.yrm")
        check("roundtrip artifact exists", os.path.isfile(roundtrip))
        check("roundtrip keeps the source SHA-256",
              os.path.isfile(roundtrip)
              and tc._sha256(path) == tc._sha256(roundtrip))

        scratch = tc._default_dir(path)
        root = os.environ.get("MAP_CODEC_TMP") or tempfile.gettempdir()
        under_root = os.path.normcase(os.path.abspath(scratch)).startswith(
            os.path.normcase(os.path.abspath(root)) + os.sep)
        check("default scratch dir lives under the OS temp root", under_root)
        if not os.environ.get("MAP_CODEC_TMP"):
            check("default scratch dir is outside the repository",
                  not os.path.normcase(os.path.abspath(scratch)).startswith(
                      os.path.normcase(REPO_ROOT) + os.sep))

        # Wrapper contract: the auto flag is appended exactly once, an explicit
        # one wins, --no-theater-ini disables it, import/patch never get it.
        check("--no-theater-ini is removed from the forwarded argv",
              forwarded_argv([NO_THEATER_INI, "info", "--src", path])
              == ["info", "--src", path])
        explicit = ["info", "--src", path, THEATER_INI, "explicit.ini"]
        check("an explicit --theater-ini is left alone",
              forwarded_argv(explicit) == explicit)
        no_auto = forwarded_argv(["import", "--src", path, "--table", "t.csv"])
        check("import is never given the auto theater INI",
              no_auto[0] == "import" and THEATER_INI not in no_auto)
        ini = theater_ini_for(path)
        if ini is None:
            print("selftest: retail theater INI absent, auto --theater-ini "
                  "check skipped")
        else:
            check("a lookup gets the map's theater INI appended",
                  forwarded_argv(["lookup", "--src", path, "--sector", "A1"])
                  [-2:] == [THEATER_INI, ini])

        try:
            from PIL import Image
        except ImportError:
            print("selftest: Pillow absent, render check skipped "
                  "(python -m pip install Pillow)")
        else:
            png = os.path.join(tmp, "top.png")
            code = tc.main(["render", "--src", path, "--view", "top",
                            "--scale", "8", "--out", png, "--force"])
            check("render --view top exits 0", code == 0)
            with Image.open(png) as image:
                check("render wrote a readable PNG",
                      image.size[0] > 0 and image.size[1] > 0)

    print("selftest: %d checks PASS" % len(checks))
    return 0


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["--selftest"]:
        return selftest()
    return tc.main(forwarded_argv(argv))


if __name__ == "__main__":
    sys.exit(main())
