import tempfile
import unittest
from pathlib import Path

from rom_patch import MAX_ROM_SIZE, PatchError, Write, gba_pointer, patch_bytes, write_patched_rom


def rom(size=0x1000):
    data = bytearray(b"\xff" * size)
    data[0xAC:0xB0] = b"BPRJ"
    data[0x200:0x204] = b"HOOK"
    return bytes(data)


class SafetyTests(unittest.TestCase):
    def test_preserves_expanded_tail(self):
        source = bytearray(rom(0x1000001))
        source[-7:] = b"MAPTAIL"
        patched = patch_bytes(bytes(source), [Write(0x200, b"NEW!", expected=b"HOOK")])
        self.assertEqual(len(patched), len(source))
        self.assertEqual(patched[0x204:], source[0x204:])
        self.assertEqual(patched[:0x200], source[:0x200])

    def test_mismatch_refused(self):
        with self.assertRaises(PatchError):
            patch_bytes(rom(), [Write(0x200, b"NEW!", expected=b"NOPE")])

    def test_payload_occupied_or_mixed_refused(self):
        for offset in (0x200, 0x203):
            with self.assertRaises(PatchError):
                patch_bytes(rom(), [Write(offset, b"PAYLOAD", free_fill=0xFF)])

    def test_overlap_refused(self):
        with self.assertRaises(PatchError):
            patch_bytes(rom(), [Write(0x300, b"AB", free_fill=0xFF),
                                Write(0x301, b"CD", free_fill=0xFF)])

    def test_extension_explicit_and_preserves_gap(self):
        write = Write(0x1100, b"AB", free_fill=0xFF)
        with self.assertRaises(PatchError):
            patch_bytes(rom(), [write])
        patched = patch_bytes(rom(), [write], allow_extend=True)
        self.assertEqual(patched[:0x1000], rom())
        self.assertEqual(patched[0x1000:0x1100], b"\xff" * 0x100)
        self.assertEqual(patched[0x1100:], b"AB")

    def test_header_and_size_guard(self):
        for source in (b"short", rom().replace(b"BPRJ", b"BPRE")):
            with self.assertRaises(PatchError):
                patch_bytes(source, [Write(0x300, b"A", free_fill=0xFF)])
        with self.assertRaises(PatchError):
            patch_bytes(rom(), [Write(MAX_ROM_SIZE, b"A", free_fill=0xFF)], allow_extend=True)
        with self.assertRaises(PatchError):
            patch_bytes(rom(), [Write(0xAC, b"ABCD", expected=b"BPRJ")])

    def test_pointer_actual_bounds_and_thumb_alignment(self):
        self.assertEqual(gba_pointer(0x200, 0x1000, thumb=True), 0x08000201)
        for offset in (-1, 0x1000):
            with self.assertRaises(PatchError):
                gba_pointer(offset, 0x1000)
        with self.assertRaises(PatchError):
            gba_pointer(0x201, 0x1000, thumb=True)

    def test_files_source_preserved_and_destination_exclusive(self):
        with tempfile.TemporaryDirectory() as directory:
            source, output = Path(directory)/"in.gba", Path(directory)/"out.gba"
            source.write_bytes(rom())
            writes = [Write(0x200, b"NEW!", expected=b"HOOK")]
            with self.assertRaises(PatchError):
                write_patched_rom(source, source, writes)
            report = write_patched_rom(source, output, writes)
            self.assertEqual(source.read_bytes(), rom())
            self.assertEqual(report["output_size"], 0x1000)
            with self.assertRaises(PatchError):
                write_patched_rom(source, output, writes)


if __name__ == "__main__":
    unittest.main()
