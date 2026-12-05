# -*- coding: utf-8 -*-
"""Symbolize a Windows minidump without WinDbg.

VERA20k crashed with ``0xC00000FD`` (STATUS_STACK_OVERFLOW) and Windows left a
minidump under ``%LOCALAPPDATA%\\CrashDumps``.  No ``cdb``/``windbg`` is
installed here, so this script reads the dump itself (the documented MSF/MDMP
layout, no external package) and asks the system ``dbghelp.dll`` to turn
addresses into ``module!function+offset`` using the PDB that sits next to the
identical executable.

    python tools/crash_symbolize.py --dump "C:\\...\\vera20k.exe.4676.dmp"

It prints the exception record, the faulting thread, every loaded module, the
address itself, and a histogram of return-address-looking values on the
faulting stack -- a recursive call ring shows up as one address repeated dozens
of times.  The raw scan is written next to the dump as ``stack.txt``.

Read-only: it never touches the game, the mod or the engine checkout.
"""
from __future__ import annotations

import argparse
import collections
import ctypes
import os
import struct
import sys

# --- minidump stream numbers (MINIDUMP_STREAM_TYPE) -----------------------
THREAD_LIST = 3
MODULE_LIST = 4
MEMORY_LIST = 5
EXCEPTION_STREAM = 6
MEMORY64_LIST = 9

#: ``STATUS_STACK_OVERFLOW``: the crash this tool was written for.
STACK_OVERFLOW = 0xC00000FD

SYMBOL_INFO_SIZE = 88           # sizeof(SYMBOL_INFOW) with Name[1]
SYMBOL_NAME_BYTES = 4096
IMAGEHLP_LINE64_SIZE = 40       # sizeof(IMAGEHLP_LINEW64) on x64
MAX_SYM_NAME = 2000

SIZEOF_THREAD = 48              # MINIDUMP_THREAD on x64
SIZEOF_MODULE = 108             # MINIDUMP_MODULE on x64
SIZEOF_EXCEPTION = 152          # MINIDUMP_EXCEPTION on x64


def u16(buf, at):
    return struct.unpack_from("<H", buf, at)[0]


def u32(buf, at):
    return struct.unpack_from("<I", buf, at)[0]


def u64(buf, at):
    return struct.unpack_from("<Q", buf, at)[0]


def wstring(buf, at):
    """Read a MINIDUMP_STRING (u32 byte length + UTF-16LE) at ``at``."""
    length = u32(buf, at)
    return buf[at + 4:at + 4 + length].decode("utf-16-le", "replace")


class Streams:
    """The minidump header plus a stream-type -> (rva, size) map."""

    def __init__(self, buf):
        self.buf = buf
        if buf[:4] != b"MDMP":
            raise SystemExit("not a minidump (signature %r)" % buf[:4])
        self.count = u32(buf, 8)
        directory = u32(buf, 12)
        self.streams = {}
        for index in range(self.count):
            at = directory + index * 12
            kind = u32(buf, at)
            size = u32(buf, at + 4)
            rva = u32(buf, at + 8)
            self.streams[kind] = (rva, size)

    def get(self, kind):
        entry = self.streams.get(kind)
        if not entry:
            return None
        rva, size = entry
        return self.buf[rva:rva + size]


def read_modules(buf, stream):
    count = u32(stream, 0)
    modules = []
    for index in range(count):
        at = 4 + index * SIZEOF_MODULE
        base = u64(stream, at)
        size = u32(stream, at + 8)
        name_rva = u32(stream, at + 20)
        name = wstring(buf, name_rva) if 0 < name_rva < len(buf) else "?"
        modules.append({"base": base, "size": size, "name": name,
                        "end": base + size})
    return modules


def read_threads(stream):
    count = u32(stream, 0)
    threads = []
    for index in range(count):
        at = 4 + index * SIZEOF_THREAD
        threads.append({
            "id": u32(stream, at),
            "stack_start": u64(stream, at + 24),
            "stack_size": u32(stream, at + 32),
            "stack_rva": u32(stream, at + 36),
        })
    return threads


def read_exception(stream):
    return {
        "thread_id": u32(stream, 0),
        "code": u32(stream, 8),
        "flags": u32(stream, 12),
        "address": u64(stream, 24),
        "parameters": [u64(stream, 40 + 8 * n)
                       for n in range(min(u32(stream, 32), 15))],
        "context_size": u32(stream, 160),
        "context_rva": u32(stream, 164),
    }


def read_context(streams, exception):
    """The faulting thread's CONTEXT: the four SysV argument registers first."""
    rva = exception.get("context_rva")
    size = exception.get("context_size")
    if not rva or not size:
        return None
    context = streams.buf[rva:rva + size]
    if len(context) < 0x100:
        return None
    return {
        # AMD64 CONTEXT: Rax 0x78, Rcx 0x80, Rdx 0x88, Rbx 0x90,
        # Rsp 0x98, Rbp 0xA0, Rsi 0xA8, Rdi 0xB0, R8 0xB8, R9 0xC0, Rip 0xF8.
        "rax": u64(context, 0x78), "rcx": u64(context, 0x80),
        "rdx": u64(context, 0x88), "rbx": u64(context, 0x90),
        "rsp": u64(context, 0x98), "rbp": u64(context, 0xA0),
        "rsi": u64(context, 0xA8), "rdi": u64(context, 0xB0),
        "r8": u64(context, 0xB8), "r9": u64(context, 0xC0),
        "rip": u64(context, 0xF8),
    }


def stack_bytes(buf, streams, thread):
    """The faulting thread's stack memory, from whichever stream holds it."""
    if thread["stack_rva"] and thread["stack_size"]:
        return buf[thread["stack_rva"]:thread["stack_rva"] + thread["stack_size"]]
    start = thread["stack_start"]
    size = thread["stack_size"]
    memory = streams.get(MEMORY_LIST)
    if memory:
        count = u32(memory, 0)
        for index in range(count):
            at = 4 + index * 16
            found_start = u64(memory, at)
            found_size = u32(memory, at + 8)
            rva = u32(memory, at + 12)
            if found_start <= start < found_start + found_size:
                offset = start - found_start
                return buf[rva + offset:rva + offset + size]
    memory64 = streams.get(MEMORY64_LIST)
    if memory64:
        count = u64(memory64, 0)
        base_rva = u64(memory64, 8)
        cursor = base_rva
        for index in range(count):
            at = 16 + index * 16
            found_start = u64(memory64, at)
            found_size = u64(memory64, at + 8)
            if found_start <= start < found_start + found_size:
                offset = cursor + (start - found_start)
                return buf[offset:offset + size]
            cursor += found_size
    return b""


class Symbols:
    """dbghelp wrapper: load one module from its exe and resolve addresses."""

    def __init__(self, exe, search_path):
        self.dbghelp = ctypes.WinDLL("dbghelp")
        kernel32 = ctypes.WinDLL("kernel32")
        kernel32.GetCurrentProcess.restype = ctypes.c_void_p
        self.process = kernel32.GetCurrentProcess()
        self.loaded = {}
        ok = self.dbghelp.SymInitializeW(ctypes.c_void_p(self.process),
                                         ctypes.c_wchar_p(search_path), False)
        if not ok:
            raise OSError("SymInitializeW failed")
        self.exe = exe
        self.max_sym = MAX_SYM_NAME
        self.symbol_list = {}
        self.buffer = ctypes.create_string_buffer(
            SYMBOL_INFO_SIZE + SYMBOL_NAME_BYTES)
        self.line = ctypes.create_string_buffer(IMAGEHLP_LINE64_SIZE)

    def load(self, base, size, exe=None):
        if base in self.loaded:
            return
        ok = self.dbghelp.SymLoadModuleExW(
            ctypes.c_void_p(self.process), None,
            ctypes.c_wchar_p(exe or self.exe), None,
            ctypes.c_uint64(base), ctypes.c_uint32(size), None, 0)
        self.loaded[base] = bool(ok)

    def resolve(self, address):
        """(name, displacement, file:line or None) for an absolute address."""
        struct.pack_into("<I", self.buffer, 0, SYMBOL_INFO_SIZE)
        struct.pack_into("<I", self.buffer, 76, 0)          # NameLen
        struct.pack_into("<I", self.buffer, 80, MAX_SYM_NAME)  # MaxNameLen
        displacement = ctypes.c_uint64(0)
        ok = self.dbghelp.SymFromAddrW(
            ctypes.c_void_p(self.process), ctypes.c_uint64(address),
            ctypes.byref(displacement), ctypes.byref(self.buffer))
        if not ok:
            return None
        name_len = struct.unpack_from("<I", self.buffer, 76)[0]
        raw = bytes(self.buffer)[84:84 + name_len * 2]
        name = raw.decode("utf-16-le", "replace")
        size = struct.unpack_from("<I", self.buffer, 28)[0]
        where = None
        struct.pack_into("<I", self.line, 0, IMAGEHLP_LINE64_SIZE)
        if self.dbghelp.SymGetLineFromAddrW64(
                ctypes.c_void_p(self.process), ctypes.c_uint64(address),
                ctypes.byref(ctypes.c_uint32(0)), ctypes.byref(self.line)):
            line_no = struct.unpack_from("<I", self.line, 16)[0]
            file_ptr = ctypes.c_void_p.from_buffer(self.line, 24).value
            if file_ptr:
                where = "%s:%d" % (ctypes.c_wchar_p(file_ptr).value, line_no)
        return name, displacement.value, where, size

    def enumerate(self, base):
        """Every symbol of the module: a sorted (address, name) list.

        ``SymFromAddr`` answers the nearest preceding symbol even when the
        address lies past it, so a large displacement can be a plain
        misattribution.  Enumerating lets us bracket an address between two
        entry points and report the real one.
        """
        if base in self.symbol_list:
            return self.symbol_list[base]
        collected = []
        callback_type = ctypes.WINFUNCTYPE(
            ctypes.c_int, ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p)

        def on_symbol(info, symbol_size, context):
            try:
                # SYMBOL_INFOW on x64: Value at +48, Address at +56.
                address = struct.unpack_from("<Q", ctypes.string_at(info, 64), 56)[0]
                name_len = struct.unpack_from("<I", ctypes.string_at(info, 80), 76)[0]
                raw = ctypes.string_at(info + 84, name_len * 2)
                collected.append((address,
                                  raw.decode("utf-16-le", "replace").rstrip("\x00")))
            except (ValueError, OSError):
                pass
            return True

        callback = callback_type(on_symbol)
        self.dbghelp.SymEnumSymbolsW(
            ctypes.c_void_p(self.process), ctypes.c_uint64(base), None,
            callback, None)
        collected.sort()
        self.symbol_list[base] = collected
        return collected

    def describe_exact(self, base, address):
        """The function that truly contains ``address``, from the symbol list."""
        symbols = self.enumerate(base)
        if not symbols:
            return None
        import bisect
        index = bisect.bisect_right(symbols, (address, "\uffff")) - 1
        if index < 0:
            return None
        symbol_address, name = symbols[index]
        span = (symbols[index + 1][0] - symbol_address
                if index + 1 < len(symbols) else 0)
        return name, address - symbol_address, span


def module_for(modules, address):
    for module in modules:
        if module["base"] <= address < module["end"]:
            return module
    return None


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, OSError):
        pass
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dump", required=True)
    parser.add_argument("--exe", default=os.environ.get("VERA20K_EXE", ""))
    parser.add_argument("--pdb-dir", default=os.environ.get("VERA20K_PDB_DIR", ""))
    parser.add_argument("--top", type=int, default=12,
                        help="how many repeated stack addresses to symbolize")
    parser.add_argument("--stack-order", type=int, default=0,
                        help="also print N deepest and N outermost symbolized frames")
    parser.add_argument("--exact", action="store_true",
                        help="bracket candidate addresses between enumerated symbols")
    args = parser.parse_args()
    if not args.exe:
        raise SystemExit("--exe is required (or set VERA20K_EXE)")

    with open(args.dump, "rb") as handle:
        buf = handle.read()
    streams = Streams(buf)
    print("dump     %s (%.1f MB)" % (args.dump, len(buf) / 1048576.0))

    modules = read_modules(buf, streams.get(MODULE_LIST) or b"")
    print("modules  %d" % len(modules))
    for module in modules:
        print("  %016X %-8d %s" % (module["base"], module["size"], module["name"]))

    exception = read_exception(streams.get(EXCEPTION_STREAM) or b"")
    code = exception["code"]
    print("\nexception 0x%08X %s" % (code, {
        STACK_OVERFLOW: "(STATUS_STACK_OVERFLOW)",
    }.get(code, "")))
    print("  fault address %016X" % exception["address"])
    print("  faulting thread %d" % exception["thread_id"])
    print("  parameters %s" % ", ".join("0x%X" % p for p in exception["parameters"]))
    registers = read_context(streams, exception)
    if registers:
        # can_load_query(sim, carrier, from, rules) keeps its arguments in
        # rcx/rdx/r8 even when the fault is the stack probe in its prologue.
        print("  registers rcx=0x%(rcx)X rdx=0x%(rdx)X r8=0x%(r8)X r9=0x%(r9)X"
              % registers)
        print("            rsp=0x%(rsp)X rip=0x%(rip)X" % registers)

    # --pdb-dir 可省：缺省时只用 exe 同目录（PDB 与它放在一起的常规布局）。
    symbol_paths = [os.path.dirname(os.path.abspath(args.exe))]
    if args.pdb_dir:
        symbol_paths.append(os.path.abspath(args.pdb_dir))
    symbols = Symbols(args.exe, os.pathsep.join(symbol_paths))
    for module in modules:
        if module["name"].lower().endswith("vera20k.exe"):
            symbols.load(module["base"], module["size"], args.exe)

    def describe(address):
        info = symbols.resolve(address)
        if not info:
            return "??"
        name, displacement, where, size = info
        text = "%s+0x%X" % (name, displacement) if displacement else name
        if size and displacement >= size:
            text += " ?!outside-symbol(size=0x%X)" % size
        if where:
            text += "  (%s)" % where
        return text

    fault_module = module_for(modules, exception["address"])
    print("\nfault function: %s" % describe(exception["address"]))
    if fault_module:
        print("  in module %s at RVA 0x%X"
              % (fault_module["name"], exception["address"] - fault_module["base"]))

    thread = next((t for t in read_threads(streams.get(THREAD_LIST) or b"")
                   if t["id"] == exception["thread_id"]), None)
    if thread is None:
        print("\nno thread record for %d" % exception["thread_id"])
        return 1
    stack = stack_bytes(buf, streams, thread)
    print("\nstack    0x%X + 0x%X (%d bytes captured)"
          % (thread["stack_start"], thread["stack_size"], len(stack)))
    if not stack:
        return 1

    # A stack overflow leaves the recursive return address repeated many times.
    image = fault_module or next(
        (m for m in modules if m["name"].lower().endswith("vera20k.exe")), None)
    if image is None:
        print("no vera20k image in the module list")
        return 1
    hits = collections.Counter()
    for offset in range(0, len(stack) - 8, 8):
        value = u64(stack, offset)
        if image["base"] <= value < image["end"]:
            hits[value] += 1
    print("code-like stack words: %d, distinct %d" % (sum(hits.values()), len(hits)))

    report = ["dump %s" % args.dump,
              "exception 0x%08X address %016X thread %d"
              % (code, exception["address"], exception["thread_id"]),
              "fault function: %s" % describe(exception["address"]),
              "", "top repeated stack addresses:"]
    print("\ntop repeated stack addresses (call-ring candidates):")
    for address, count in hits.most_common(args.top):
        line = "%016X  x%-4d  %s" % (address, count, describe(address))
        if args.exact:
            exact = symbols.describe_exact(image["base"], address)
            if exact:
                line += "   | exact: %s+0x%X (span 0x%X)" % exact
        print("  " + line)
        report.append(line)

    if args.stack_order:
        # Stack grows down: the lowest words are the deepest frames, the
        # highest are the code that started the chain.  Print both ends so the
        # entry point of the recursion is visible, not just the ring.
        ordered = [(thread["stack_start"] + at, u64(stack, at))
                   for at in range(0, len(stack) - 8, 8)
                   if image["base"] <= u64(stack, at) < image["end"]]
        print("\ndeepest %d frames (low addresses):" % args.stack_order)
        report.append("")
        report.append("deepest frames:")
        for address, value in ordered[:args.stack_order]:
            line = "%016X  %s" % (address, describe(value))
            print("  " + line)
            report.append("deepest " + line)
        print("\noutermost %d frames (high addresses, where the chain started):"
              % args.stack_order)
        report.append("")
        report.append("outermost frames:")
        for address, value in ordered[-args.stack_order:]:
            line = "%016X  %s" % (address, describe(value))
            print("  " + line)
            report.append("outermost " + line)

    out_dir = os.path.dirname(os.path.abspath(args.dump))
    out_path = os.path.join(out_dir, "stack.txt")
    with open(out_path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(report) + "\n")
    print("\nwrote %s" % out_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
