#!/usr/bin/env python3
"""Remove the spectator-map Iron Curtain triggers.

The permanent IC was the root cause of action-46 aircraft locking onto an
invulnerable base.  The in-playfield ``ZAIKEEP`` observer anchor (SpySat clone,
transferred at 0 s) now keeps the spectator alive, so the base no longer needs
to be invincible.

Removes the trigger/event/action/tag rows whose trigger name contains
``IronCurtain`` (retail map block ids ``01000010``/``01000020``), and verifies
that no ``,109,`` action is left.

Usage:
    python tools/remove_iron_curtain.py --all
    python tools/remove_iron_curtain.py maps/SuperAI-FlatSnow-120-Center.yrm
"""

from __future__ import annotations

import argparse
import glob
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import veramap as vm  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SECTIONS = ("Triggers", "Events", "Actions", "Tags")


def _rows(text: str, section: str) -> list[str]:
    if not vm.has_section(text, section):
        return []
    return [row for row in vm.section_body(text, section).splitlines() if row.strip()]


def _replace_rows(text: str, section: str, rows: list[str]) -> str:
    span = vm.section_span(text, section)
    if not span:
        return text
    start, end = span
    header_end = text.find("\n", start) + 1
    return text[:header_end] + "\r\n".join(rows) + ("\r\n" if rows else "") + text[end:]


def _key(row: str) -> str:
    return row.split("=", 1)[0].strip()


def remove_ic(text: str) -> tuple[str, list[str]]:
    triggers = _rows(text, "Triggers")
    ic_ids = {
        _key(row) for row in triggers
        if "ironcurtain" in row.lower()
    }
    if not ic_ids:
        return text, []
    tag_ids = {
        _key(row) for row in _rows(text, "Tags")
        if _key(row) in ic_ids
        or any(ic in row for ic in ic_ids)
        or "ironcurtain" in row.lower()
    }
    for section in SECTIONS:
        rows = _rows(text, section)
        keep = [
            row for row in rows
            if _key(row) not in ic_ids and _key(row) not in tag_ids
        ]
        text = _replace_rows(text, section, keep)
    return text, sorted(ic_ids | tag_ids)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("maps", nargs="*")
    parser.add_argument("--all", action="store_true")
    args = parser.parse_args(argv)

    files = list(args.maps)
    if args.all:
        files.extend(sorted(glob.glob(os.path.join(ROOT, "maps", "*.yrm"))))
    if not files:
        parser.error("give map files or --all")

    for path in files:
        path = os.path.abspath(path)
        text = vm.read_text(path)
        updated, removed = remove_ic(text)
        triggers = " ".join(_rows(updated, "Triggers"))
        assert "ironcurtain" not in triggers.lower(), path
        assert ",109," not in " ".join(_rows(updated, "Actions")), path
        assert "RevealAll" in triggers, path
        assert "AIHunt" in triggers, path
        print("%s: removed %s" % (os.path.basename(path), removed or "nothing"))
        vm.write_text(path, updated)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
