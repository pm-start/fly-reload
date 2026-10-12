"""Strict, non-destructive patch writer for Japanese FireRed and expanded ROMs.

This module supplies patch infrastructure, not a Fly implementation. Callers must
provide verified hook bytes and an assembled payload linked for its chosen offset.
"""
from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass
from pathlib import Path

ROM_BASE = 0x08000000
MAX_ROM_SIZE = 0x02000000


class PatchError(ValueError):
    pass


def gba_pointer(offset: int, rom_size: int, *, thumb: bool = False) -> int:
    if not 0 <= offset < rom_size <= MAX_ROM_SIZE:
        raise PatchError("Pointer lies outside the actual ROM")
    if thumb and offset % 2:
        raise PatchError("Thumb code offset must be halfword aligned")
    return (ROM_BASE + offset) | int(thumb)


@dataclass(frozen=True)
class Write:
    offset: int
    data: bytes
    expected: bytes | None = None
    free_fill: int | None = None
    label: str = ""


def patch_bytes(source: bytes, writes: list[Write], *, allow_extend: bool = False) -> bytes:
    """Validate every write before mutation. Extension is explicit, FF filled.

    A hook requires an exact expected-byte signature. A payload requires a
    uniform 00 or FF region; mixed regions are rejected. No automatic free-space
    search occurs because blank bytes can still belong to a map or script.
    """
    if not 0xC0 <= len(source) <= MAX_ROM_SIZE or source[0xAC:0xB0] != b"BPRJ":
        raise PatchError("Expected a Japanese FireRed BPRJ ROM of at most 32 MiB")
    if not writes:
        raise PatchError("No writes supplied")
    end_size = len(source)
    last_end = -1
    for w in sorted(writes, key=lambda item: item.offset):
        if not isinstance(w.offset, int) or w.offset < 0 or not w.data:
            raise PatchError(f"Invalid write: {w.label}")
        end = w.offset + len(w.data)
        if w.offset < 0xC0:
            raise PatchError("ROM header writes are forbidden")
        if w.offset < last_end:
            raise PatchError("Patch writes overlap")
        last_end = end
        if end > MAX_ROM_SIZE or (end > len(source) and not allow_extend):
            raise PatchError("Write exceeds permitted ROM size")
        if (w.expected is None) == (w.free_fill is None):
            raise PatchError("Write needs exactly one of expected bytes or free_fill")
        if w.expected is not None:
            if len(w.expected) != len(w.data) or source[w.offset:end] != w.expected:
                raise PatchError(f"Original bytes do not match: {w.label}")
        else:
            if w.free_fill not in (0, 0xFF):
                raise PatchError("Free-space fill must be 00 or FF")
            existing = source[w.offset:min(end, len(source))]
            if any(byte != w.free_fill for byte in existing):
                raise PatchError(f"Selected region is not uniformly free: {w.label}")
            if end > len(source) and w.free_fill != 0xFF:
                raise PatchError("Extended regions use FF fill")
        end_size = max(end_size, end)
    result = bytearray(source)
    result.extend(b"\xff" * (end_size - len(source)))
    for w in writes:
        result[w.offset:w.offset + len(w.data)] = w.data
    return bytes(result)


def write_patched_rom(source_path: Path, output_path: Path, writes: list[Write], *,
                      allow_extend: bool = False) -> dict[str, str | int]:
    """Refuse source overwrite and existing destinations; preserve all other bytes."""
    source_path, output_path = Path(source_path), Path(output_path)
    if source_path.resolve() == output_path.resolve():
        raise PatchError("Source and output must be distinct")
    if output_path.exists():
        raise PatchError("Output already exists; choose a new output filename")
    original = source_path.read_bytes()
    result = patch_bytes(original, writes, allow_extend=allow_extend)
    # Exclusive creation also closes the race with another writer.
    with output_path.open("xb") as stream:
        stream.write(result)
        stream.flush()
        os.fsync(stream.fileno())
    if output_path.read_bytes() != result:
        raise PatchError("Output verification failed")
    return {"source_sha256": hashlib.sha256(original).hexdigest(),
            "output_sha256": hashlib.sha256(result).hexdigest(),
            "source_size": len(original), "output_size": len(result)}
