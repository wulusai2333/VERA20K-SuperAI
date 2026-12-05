# -*- coding: utf-8 -*-
"""Thin read/edit verbs for an existing ``.yrm``; not another generator.

Every verb is one call into ``tools/veramap.py`` (the map codec / INI helpers)
or ``tools/build_maps.py`` (whose ``info``/``uniform`` behaviour this wraps).
Nothing here re-implements terrain, LZO or trigger encoding, and an edit only
touches the section it names -- so a diff after ``waypoints``/``lighting``/``set``
shows exactly the requested keys.

    python map_edit.py info    --src maps/<map>.yrm
    python map_edit.py read    --src maps/<map>.yrm --out <copy>        # round-trip
    python map_edit.py set     --src <in> --out <out> --set Lighting:Ambient=0.9
    python map_edit.py waypoints --src <in> --out <out> --set 0=123456
    python map_edit.py objects  --src <in> --out <out> --add 165000=<Object> [--remove 165000]
    python map_edit.py terrain --src <in> --out <out> --tile 418 --z 4 [--newline lf]
    python map_edit.py lighting --src <in> --out <out> --set Ambient=0.9 --set Red=1.0
    python map_edit.py build   --case cases/<name> --out <map>
    python map_edit.py build   --case cases/<name> --case-dir <dir>

The ``build`` verb always needs an explicit destination: the case's own
``build.out`` points at a tracked map, so falling back to it would overwrite
``maps/*.yrm`` as a side effect.  ``--out`` names the file (or a directory),
``--case-dir`` keeps the case's ``build.out`` basename under that directory.

``objects`` is the only verb allowed to create a section, and only ``[Terrain]``:
a map with no terrain objects gains that one section for the row it was asked
for (nothing else moves).  The generic ``set`` verb still refuses to invent a
section, so a typo cannot silently append a block.

Not implemented yet (deliberately): triggers, overlay.  OverlayPack /
PreviewPack are documented-only; no codec lives in this repository.

Exit codes: 0 success, 1 assertion/edit failure, 2 usage/IO failure.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import map_codec as mc  # noqa: E402

vm = mc.vm


def repo_path(path: str) -> str:
    return path if os.path.isabs(path) else os.path.join(mc.REPO_ROOT, path)


def _digest(path: str) -> str:
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def _print_summary(path: str, text: str) -> None:
    print("file      :", path)
    print("bytes     :", len(text))
    print("sections  :", len(mc.section_names(text)))
    print("size      :", vm.map_size(text))
    print("local size:", vm.local_size(text))
    print("waypoints :", len([1 for row in mc.section_rows(text, "Waypoints")
                              if "=" in row]))
    with open(path, "rb") as handle:
        print("sha256    :", hashlib.sha256(handle.read()).hexdigest()[:16])


# ------------------------------------------------------------------- verbs
def cmd_info(args):
    """Print what a map contains, through ``build_maps.info`` (same fields)."""
    path = repo_path(args.src)
    if not os.path.isfile(path):
        raise SystemExit("no such map: %s" % path)
    tools = os.path.join(mc.REPO_ROOT, "tools")
    if tools not in sys.path:
        sys.path.insert(0, tools)
    import build_maps  # noqa: E402  (thin wrapper over the existing reporter)
    build_maps.cmd_info(types.SimpleNamespace(src=path))
    return 0


def cmd_read(args):
    """Load a map, report it, and optionally write the unchanged bytes back.

    The read/write pair uses ``veramap.read_text``/``write_text`` (latin-1
    byte round-trip), so a copy is identical outside line endings by
    construction; ``--out`` exists to prove that on a case fixture.
    """
    path = repo_path(args.src)
    text = mc.read_map(path)
    _print_summary(path, text)
    if args.out:
        out = repo_path(args.out)
        mc.write_map(out, text)
        same = open(path, "rb").read() == open(out, "rb").read()
        print("written   :", out, "(byte-identical)" if same else "(differs)")
        if not same:
            raise SystemExit("round-trip changed bytes")
    return 0


def _parse_assignments(pairs, label):
    out = []
    for pair in pairs or []:
        if "=" not in pair:
            raise SystemExit("%s expects KEY=VALUE, got %r" % (label, pair))
        key, value = pair.split("=", 1)
        out.append((key.strip(), value.strip()))
    return out


def cmd_set(args):
    """Set one or more ``Section:Key=Value`` pairs, touching only those keys."""
    text = mc.read_map(repo_path(args.src))
    if not args.set:
        raise SystemExit("set needs at least one --set Section:Key=Value")
    for pair in args.set:
        if ":" not in pair:
            raise SystemExit("set expects Section:Key=Value, got %r" % pair)
        section, assignment = pair.split(":", 1)
        key, value = (assignment.split("=", 1) + [None])[:2]
        if value is None:
            raise SystemExit("set expects Section:Key=Value, got %r" % pair)
        text = mc.set_section_key(text, section.strip(), key.strip(), value.strip())
    out = repo_path(args.out)
    mc.write_map(out, text)
    print("written %s (%d bytes); %d key(s) changed"
          % (out, len(text), len(args.set)))
    return 0


def cmd_waypoints(args):
    """Override specific waypoint cells (packed ``y*1000+x`` or ``x,y``)."""
    text = mc.read_map(repo_path(args.src))
    changed = 0
    for pair in _parse_assignments(args.set, "--set"):
        index, cell = pair
        if not index.isdigit():
            raise SystemExit("waypoint index must be a number: %r" % index)
        if "," in cell:
            x, y = (int(part) for part in cell.split(",", 1))
            packed = vm.pack_cell(x, y)
        else:
            packed = int(cell)
        text = vm.set_waypoint(text, int(index), packed)
        changed += 1
    for pair in args.cell or []:
        index, cell = pair.split("=", 1)
        x, y = (int(part) for part in cell.split(",", 1))
        text = vm.set_waypoint(text, int(index), vm.pack_cell(x, y))
        changed += 1
    if not changed:
        raise SystemExit("waypoints needs --set INDEX=CELL or --cell INDEX=X,Y")
    out = repo_path(args.out)
    mc.write_map(out, text)
    print("written %s (%d bytes); %d waypoint(s) changed"
          % (out, len(text), changed))
    return 0


def cmd_objects(args):
    """Add/remove ``[Terrain]`` rows (the one controlled section creation).

    ``--add PACKED=OBJECT`` creates ``[Terrain]`` when the map has none, and
    otherwise inserts/replaces that single key before the section's trailing
    blank lines; ``--remove PACKED`` drops one row.  Nothing else in the file
    moves, so the diff is the object rows and (only on the first add) the
    ``[Terrain]`` header.
    """
    text = mc.read_map(repo_path(args.src))
    added = removed = 0
    for packed, name in _parse_assignments(args.add, "--add"):
        if not packed.isdigit():
            raise SystemExit("object cell must be packed y*1000+x, got %r" % packed)
        if not name:
            raise SystemExit("object needs a type name, got %r" % packed)
        text = mc.set_section_key(text, "Terrain", packed, name, create=True)
        added += 1
    for packed in args.remove or []:
        cell = packed.strip()
        if not cell.isdigit():
            raise SystemExit("--remove expects packed y*1000+x, got %r" % cell)
        try:
            text = mc.remove_section_row(text, "Terrain", cell)
        except KeyError as exc:
            raise SystemExit("objects: cannot remove %s: %s" % (cell, exc))
        removed += 1
    if not added and not removed:
        raise SystemExit("objects needs --add PACKED=OBJECT and/or --remove PACKED")
    out = repo_path(args.out)
    mc.write_map(out, text)
    print("written %s (%d bytes); %d object row(s) added, %d removed"
          % (out, len(text), added, removed))
    return 0


def cmd_terrain(args):
    """Rewrite every cell to one tile/height (wraps ``veramap.uniform_terrain``)."""
    text = mc.read_map(repo_path(args.src))
    newline = "\r\n" if args.newline == "crlf" else "\n"
    text, count = vm.uniform_terrain(text, args.tile, args.sub, args.z,
                                     newline=newline)
    out = repo_path(args.out)
    mc.write_map(out, text)
    print("written %s (%d bytes); %d cells -> tile %d/%d z=%d"
          % (out, len(text), count, args.tile, args.sub, args.z))
    return 0


def cmd_lighting(args):
    """Set keys inside an existing ``[Lighting]`` section only."""
    text = mc.read_map(repo_path(args.src))
    if not vm.has_section(text, "Lighting"):
        raise SystemExit("map has no [Lighting] section; refusing to create one")
    pairs = _parse_assignments(args.set, "--set")
    if not pairs:
        raise SystemExit("lighting needs at least one --set Key=Value")
    for key, value in pairs:
        text = mc.set_section_key(text, "Lighting", key, value)
    out = repo_path(args.out)
    mc.write_map(out, text)
    print("written %s (%d bytes); %d lighting key(s) changed"
          % (out, len(text), len(pairs)))
    return 0


def cmd_build(args):
    """Build a case map through ``build_map.py`` (the only generator).

    ``--out`` and ``--case-dir`` are mutually exclusive and one is mandatory:
    the case's ``build.out`` points into ``maps/``, and reusing it implicitly is
    what overwrote a tracked map.
    """
    if bool(args.out) == bool(args.case_dir):
        print("build: 必须且只能给 --out <map> 或 --case-dir <dir> 之一；"
              "case 的 build.out 指向仓库内地图，禁止隐式覆盖", file=sys.stderr)
        return 2
    if args.case_dir and os.path.exists(repo_path(args.case_dir)) \
            and not os.path.isdir(repo_path(args.case_dir)):
        print("build: --case-dir 不是目录：%s" % args.case_dir, file=sys.stderr)
        return 2
    import build_map
    build, expect = build_map.load_case(args.case)
    text, report, problems = build_map.build_text(build, expect)
    build_map.print_report(report, problems)
    if problems:
        raise SystemExit("build assertions failed: %s" % "; ".join(problems[:4]))
    if args.out:
        out = repo_path(args.out)
        if args.out.endswith((os.sep, "/", "\\")) or os.path.isdir(out):
            out = os.path.join(out, os.path.basename(build["out"]))
    else:
        out = os.path.join(repo_path(args.case_dir), os.path.basename(build["out"]))
    mc.write_map(out, text)
    print("written %s (%d bytes)" % (out, len(text)))
    return 0


# ---------------------------------------------------------------------- CLI
def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command")

    info = sub.add_parser("info", help="print map contents")
    info.add_argument("--src", required=True)
    info.set_defaults(func=cmd_info)

    read = sub.add_parser("read", help="read (and optionally write back unchanged)")
    read.add_argument("--src", required=True)
    read.add_argument("--out", default=None)
    read.set_defaults(func=cmd_read)

    editor = sub.add_parser("set", help="set Section:Key=Value pairs")
    editor.add_argument("--src", required=True)
    editor.add_argument("--out", required=True)
    editor.add_argument("--set", action="append", default=[],
                        metavar="SECTION:KEY=VALUE")
    editor.set_defaults(func=cmd_set)

    points = sub.add_parser("waypoints", help="override waypoint cells")
    points.add_argument("--src", required=True)
    points.add_argument("--out", required=True)
    points.add_argument("--set", action="append", default=[],
                        metavar="INDEX=PACKED")
    points.add_argument("--cell", action="append", default=[],
                        metavar="INDEX=X,Y")
    points.set_defaults(func=cmd_waypoints)

    objects = sub.add_parser("objects", help="add/remove [Terrain] objects")
    objects.add_argument("--src", required=True)
    objects.add_argument("--out", required=True)
    objects.add_argument("--add", action="append", default=[],
                         metavar="PACKED=OBJECT")
    objects.add_argument("--remove", action="append", default=[],
                         metavar="PACKED")
    objects.set_defaults(func=cmd_objects)

    terrain = sub.add_parser("terrain", help="uniform tile/height")
    terrain.add_argument("--src", required=True)
    terrain.add_argument("--out", required=True)
    terrain.add_argument("--tile", type=int, required=True)
    terrain.add_argument("--sub", type=int, default=0)
    terrain.add_argument("--z", type=int, default=4)
    terrain.add_argument("--newline", choices=("crlf", "lf"), default="lf")
    terrain.set_defaults(func=cmd_terrain)

    lighting = sub.add_parser("lighting", help="set [Lighting] keys")
    lighting.add_argument("--src", required=True)
    lighting.add_argument("--out", required=True)
    lighting.add_argument("--set", action="append", default=[],
                          metavar="KEY=VALUE")
    lighting.set_defaults(func=cmd_lighting)

    build = sub.add_parser("build", help="build a case map (delegates)")
    build.add_argument("--case", required=True)
    build.add_argument("--out", default=None,
                       help="output map, or a directory (basename from the case)")
    build.add_argument("--case-dir", default=None,
                       help="write the case's build.out basename under this directory")
    build.set_defaults(func=cmd_build)

    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return 2
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
