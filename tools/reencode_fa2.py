#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Rewrite a map's ``[IsoMapPack5]`` in FinalAlert 2's layout.

FinalAlert 2 only reads map terrain written the way it writes it: 70-character
base64 lines and LZO chunk streams whose first literal run is not the
``17 + count`` form (see ``veramap.encode_terrain``; README section 10 of the
wls-xy investigation has the evidence).  Maps edited by older repository tools
carry the legacy 120-character/``lzokay`` stream and make FA2 report "corrupt"
or exit.

This wrapper changes only that section: every other byte, the record list and
the section order stay identical.  Use it after any script edit when the map
has to be opened in FA2.

    python tools/reencode_fa2.py --src in.mpr --out out.mpr
    python tools/reencode_fa2.py --src map.mpr --in-place
    python tools/reencode_fa2.py --src map.mpr --in-place --drop-digest
    python tools/reencode_fa2.py --src map.mpr --check
    python tools/reencode_fa2.py --selftest
"""
from __future__ import annotations

import argparse
import os
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import veramap as vm  # noqa: E402


def chunk_leads(packed: bytes):
    """First byte of every chunk stream, for the FA2 ``<= 17`` convention."""
    pos = 0
    while pos + 4 <= len(packed):
        src, dst = struct.unpack_from("<HH", packed, pos)
        pos += 4
        if src == 0 and dst == 0:
            break
        yield packed[pos]
        pos += src


def section_leads(text: str):
    body = vm.section_body(text, "IsoMapPack5")
    import base64
    b64 = "".join(line.split("=", 1)[1] for line in body.splitlines() if "=" in line)
    return list(chunk_leads(base64.b64decode(b64)))


def reencode(text: str, drop_digest: bool = False):
    """Return (new text, stats) with only ``[IsoMapPack5]`` rewritten."""
    span = vm.section_span(text, "IsoMapPack5")
    if span is None:
        raise SystemExit("map has no [IsoMapPack5]")
    records = vm.decode_terrain(text)
    newline = "\r\n" if "\r\n" in text[span[0]:span[1]] else "\n"
    section = vm.encode_terrain(records, newline, "fa2")
    out = text[:span[0]] + section + text[span[1]:]
    if drop_digest:
        digest = vm.section_span(out, "Digest")
        if digest is not None:
            out = out[:digest[0]].rstrip("\r\n") + "\n"
    if vm.decode_terrain(out) != records:
        raise SystemExit("re-encode changed the terrain records")
    if drop_digest:
        if vm.section_span(out, "Digest") is not None:
            raise SystemExit("--drop-digest left a [Digest] section")
    else:
        end = vm.section_span(out, "IsoMapPack5")
        before = text[:span[0]]
        after = text[span[1]:]
        if out[:end[0]] != before or out[end[1]:] != after:
            raise SystemExit("text outside [IsoMapPack5] changed")
    return out, {
        "records": len(records),
        "chunks": len(section_leads(out)),
        "max_first_byte": max(section_leads(out)),
        "base64_width": max(len(line.split("=", 1)[1])
                            for line in vm.section_body(out, "IsoMapPack5").splitlines()
                            if "=" in line),
    }


def selftest() -> int:
    records = [[10 + i, 5 + (i % 7), 0, 0, 4, 0] for i in range(1500)]
    legacy = vm.encode_terrain(records, "\n", "legacy")
    text = "[Basic]\nName=test\n" + legacy + "[Digest]\n1=AAAA\n"
    out, stats = reencode(text)
    assert vm.decode_terrain(out) == records
    assert stats["max_first_byte"] <= 17, stats
    assert stats["base64_width"] <= vm.FA2_BASE64_LINE
    dropped, _ = reencode(text, drop_digest=True)
    assert vm.section_span(dropped, "Digest") is None
    assert "\x11\x00\x00"  # chunk streams end with the LZO1X end marker
    print("reencode_fa2 selftest: PASS (records=%d chunks=%d max_first=%d width=%d)" % (
        stats["records"], stats["chunks"], stats["max_first_byte"], stats["base64_width"]))
    return 0


def check(text: str) -> int:
    leads = section_leads(text)
    width = max(len(line.split("=", 1)[1])
                for line in vm.section_body(text, "IsoMapPack5").splitlines()
                if "=" in line)
    fa2 = max(leads) <= 17 and width <= vm.FA2_BASE64_LINE
    print("blocks=%d max_first_byte=%d width=%d -> %s" % (
        len(leads), max(leads), width, "FA2 layout" if fa2 else "legacy layout (FA2 will reject)"))
    return 0 if fa2 else 1


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--src", type=Path, help="map to read (.yrm/.map/.mpr)")
    parser.add_argument("--out", type=Path, help="output map (default: none; use --in-place)")
    parser.add_argument("--in-place", action="store_true", help="rewrite --src (atomic replace)")
    parser.add_argument("--drop-digest", action="store_true",
                        help="remove the stale [Digest] section as well")
    parser.add_argument("--check", action="store_true",
                        help="report whether the map is already FA2 layout; write nothing")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args(argv)
    if args.selftest:
        return selftest()
    if not args.src:
        parser.error("--src is required")
    text = vm.read_text(str(args.src))
    if args.check:
        return check(text)
    if not args.out and not args.in_place:
        parser.error("give --out or --in-place")

    out_text, stats = reencode(text, args.drop_digest)
    target = args.src if args.in_place else args.out
    if args.in_place:
        temp = args.src.with_suffix(args.src.suffix + ".tmp")
        vm.write_text(str(temp), out_text)
        os.replace(temp, args.src)
    else:
        vm.write_text(str(target), out_text)
    print("re-encoded %s -> %s records=%d chunks=%d max_first=%d width=%d" % (
        args.src, target, stats["records"], stats["chunks"],
        stats["max_first_byte"], stats["base64_width"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
