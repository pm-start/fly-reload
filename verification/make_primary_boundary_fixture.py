"""Clone Route 1's primary tileset descriptor to force a distinct pointer.

Graphics/data stay identical; this tests the native full-load flight boundary.
The input must already be the corrected 32 MiB repointed BPRJ fixture.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_bytes()
if len(source) != 0x2000000 or source[0xAC:0xB0] != b"BPRJ":
    raise ValueError("Expected corrected 32 MiB BPRJ fixture")
data = bytearray(source)

def u32(offset):
    return struct.unpack_from("<I", data, offset)[0]

def rom_offset(pointer):
    offset = pointer - 0x08000000
    if pointer & 3 or not 0 <= offset < len(data):
        raise ValueError(f"Invalid ROM pointer {pointer:08x}")
    return offset

root = rom_offset(u32(0x54B0C))
bank = rom_offset(u32(root + 3 * 4))
header = rom_offset(u32(bank + 19 * 4))
layout = rom_offset(u32(header))
original_primary = u32(layout + 16)
original_descriptor = rom_offset(original_primary)
new_descriptor = 0x1000360
if data[new_descriptor:new_descriptor + 24] != bytes([0xFF]) * 24:
    raise ValueError("Primary descriptor reservation is occupied")
data[new_descriptor:new_descriptor + 24] = data[original_descriptor:original_descriptor + 24]
struct.pack_into("<I", data, layout + 16, 0x08000000 + new_descriptor)
assert data[new_descriptor:new_descriptor + 24] == source[original_descriptor:original_descriptor + 24]
args.output.parent.mkdir(parents=True, exist_ok=True)
with args.output.open("xb") as stream:
    stream.write(data)
manifest = {
    "source": str(args.source.resolve()), "output": str(args.output.resolve()),
    "source_sha256": hashlib.sha256(source).hexdigest(),
    "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data),
    "root": hex(root + 0x08000000), "route1_header": hex(header + 0x08000000),
    "route1_layout": hex(layout + 0x08000000),
    "original_primary": hex(original_primary),
    "copied_primary": hex(0x08000000 + new_descriptor),
    "descriptor_identical": True,
}
args.output.with_suffix(".json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
print(json.dumps(manifest))
