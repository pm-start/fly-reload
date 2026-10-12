"""Build a synthetic 32 MiB BPRJ fixture; input and user saves stay unchanged.

This fixture repoints the original 43-bank root, bank 3's 66-map table,
Route 1's header and its layout. It does not represent every possible ROM hack.
"""
import argparse
import hashlib
import json
import struct
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    if args.source.resolve() == args.output.resolve() or args.output.exists():
        raise ValueError('Use a new distinct output path')
    original = args.source.read_bytes()
    if original[0xAC:0xB0] != b'BPRJ' or len(original) != 0x1000000:
        raise ValueError('This synthetic fixture expects a 16 MiB BPRJ ROM')
    data = bytearray(original) + bytearray(b'\xff' * 0x1000000)
    def u32(at):
        return struct.unpack_from('<I', data, at)[0]
    def put(at, value):
        struct.pack_into('<I', data, at, value)
    root = u32(0x54B0C) - 0x08000000
    bank = u32(root + 3 * 4) - 0x08000000
    bank_end = u32(root + 4 * 4) - 0x08000000
    if bank_end - bank != 66 * 4:
        raise ValueError('Original bank 3 table layout differs')
    header = u32(bank + 19 * 4) - 0x08000000
    layout = u32(header) - 0x08000000
    new_root, new_bank, new_header, new_layout = 0x1000000, 0x1000100, 0x1000300, 0x1000340
    data[new_root:new_root+43*4] = original[root:root+43*4]
    data[new_bank:new_bank+66*4] = original[bank:bank+66*4]
    data[new_header:new_header+28] = original[header:header+28]
    # FireRed layouts include border width/height at +24/+25 (28 bytes total).
    data[new_layout:new_layout+28] = original[layout:layout+28]
    put(0x54B0C, 0x08000000 + new_root)
    put(new_root + 3 * 4, 0x08000000 + new_bank)
    put(new_bank + 19 * 4, 0x08000000 + new_header)
    put(new_header, 0x08000000 + new_layout)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('xb') as stream:
        stream.write(data)
    result = {'source_sha256': hashlib.sha256(original).hexdigest(),
              'output_sha256': hashlib.sha256(data).hexdigest(),
              'bytes': len(data), 'root': hex(0x08000000+new_root),
              'bank3': hex(0x08000000+new_bank),
              'route1_header': hex(0x08000000+new_header),
              'route1_layout': hex(0x08000000+new_layout)}
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
