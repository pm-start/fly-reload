import shutil
import tempfile
import unittest
import json
from unittest.mock import patch
from pathlib import Path

from build import ROOT, compile_c, make_hook, main
from rom_patch import PatchError, Write, patch_bytes


class HookTests(unittest.TestCase):
    def hook(self, **updates):
        hook = {"offset": "0x300", "expected_hex": "0011223344556677",
                "kind": "thumb_jump", "entry": "ScriptWrapper"}
        hook.update(updates)
        return make_hook(hook, {"ScriptWrapper": 0x08000801}, 0x800, 32, 0x1000)

    def test_eight_byte_thumb_jump_encoding(self):
        write = self.hook()
        self.assertEqual(write.data, b"\x00\x4b\x18\x47\x01\x08\x00\x08")

    def test_jump_alignment_signature_and_entry_guards(self):
        for updates in ({"offset": "0x302"}, {"expected_hex": "00112233"},
                        {"kind": "unknown"}):
            with self.assertRaises(PatchError):
                self.hook(**updates)
        with self.assertRaises(PatchError):
            make_hook({"offset": 0x300, "expected_hex": "00"*8,
                       "kind": "thumb_jump", "entry": "Bad"},
                      {"Bad": 0x08000901}, 0x800, 32, 0x1000)

    def test_explicit_long_replacement_and_length_guard(self):
        write = self.hook(replacement_hex="1020304050607080")
        self.assertEqual(write.data, bytes.fromhex("1020304050607080"))
        with self.assertRaises(PatchError):
            self.hook(replacement_hex="00")

    def test_code_hook_original_bytes_must_match(self):
        source = bytearray(b"\xff" * 0x1000)
        source[0xAC:0xB0] = b"BPRJ"
        source[0x300:0x308] = bytes.fromhex("0011223344556677")
        write = self.hook()
        patched = patch_bytes(bytes(source), [write])
        self.assertEqual(patched[0x300:0x308], write.data)
        source[0x307] ^= 1
        with self.assertRaises(PatchError):
            patch_bytes(bytes(source), [write])

    def test_reserved_option_flag_must_be_explicit_and_in_range(self):
        with tempfile.TemporaryDirectory() as directory:
            profile = Path(directory) / "profile.json"
            profile.write_text(json.dumps({"game_code": "BPRJ", "require_option_flag": True}))
            base_arguments = ["build.py", "unused-source.gba", "unused-output.gba",
                              "--offset", "0x800", "--profile", str(profile)]
            for arguments in ([], ["--option-flag", "0"], ["--option-flag", "0x900"]):
                with patch("sys.argv", base_arguments + arguments), self.assertRaises(PatchError):
                    main()


@unittest.skipUnless(all(shutil.which(tool) for tool in
                         ("clang", "ld.lld", "llvm-objcopy", "llvm-nm")),
                     "ARM C toolchain unavailable")
class CLinkTests(unittest.TestCase):
    def compile_source(self, text):
        with tempfile.TemporaryDirectory(prefix="link-test-", dir=ROOT / "src") as source_dir:
            source = Path(source_dir) / "probe.c"
            source.write_text(text, encoding="ascii")
            with tempfile.TemporaryDirectory() as build_dir:
                return compile_c({"sources": [str(source.relative_to(ROOT / "src"))],
                                  "entry": "Hook"}, 0x09000000, Path(build_dir))

    def test_thumb_link_and_compact_rom_layout(self):
        payload, symbols = self.compile_source("unsigned Hook(unsigned n) { return n + 1; }")
        self.assertLess(len(payload), 32)
        self.assertEqual(symbols["Hook"], 0x09000001)
        # Both profile hook forms use the actual symbol from the linked C ELF.
        for kind, signature in (("pointer", "00"*4), ("thumb_jump", "00"*8)):
            hook = make_hook({"offset": 0x300, "expected_hex": signature,
                              "entry": "Hook", "kind": kind},
                             symbols, 0x1000000, len(payload), 0x1000000)
            self.assertEqual(hook.data[-4:], b"\x01\x00\x00\x09")

    def test_mutable_ram_rejected(self):
        for declaration in ("volatile unsigned state;", "volatile unsigned state = 7;"):
            with self.assertRaises(PatchError):
                self.compile_source(declaration + " unsigned Hook(void) { return ++state; }")

    def test_c_cli_needs_no_armips_and_preserves_source(self):
        with tempfile.TemporaryDirectory(prefix="cli-test-", dir=ROOT / "src") as directory:
            directory = Path(directory)
            source_c = directory / "probe.c"
            source_c.write_text("unsigned Hook(unsigned n) { return n + 1; }", encoding="ascii")
            profile = directory / "profile.json"
            profile.write_text(json.dumps({"game_code": "BPRJ", "build_kind": "c",
                "sources": [str(source_c.relative_to(ROOT / "src"))], "entry": "Hook",
                "hooks": [{"offset": "0x300", "expected_hex": "00000000", "entry": "Hook"}]}))
            source_rom, output = directory / "source.gba", directory / "output.gba"
            data = bytearray(b"\xff" * 0x1000)
            data[0xAC:0xB0], data[0x300:0x304] = b"BPRJ", b"\x00" * 4
            source_rom.write_bytes(data)
            find_program = shutil.which
            with patch("sys.argv", ["build.py", str(source_rom), str(output), "--offset", "0x800",
                                    "--profile", str(profile), "--check"]), \
                 patch("build.shutil.which", side_effect=lambda name: None if name == "armips" else find_program(name)), \
                 patch("builtins.print"):
                main()
            self.assertFalse(output.exists())
            self.assertEqual(source_rom.read_bytes(), data)


class DataPointerTests(unittest.TestCase):
    def test_data_pointer_is_even_and_inside_payload(self):
        hook = {"offset": 0x300, "expected_hex": "00000000",
                "entry": "Table", "kind": "data_pointer"}
        write = make_hook(hook, {"Table": 0x08000805}, 0x800, 32, 0x1000)
        self.assertEqual(write.data, bytes.fromhex("04080008"))
        for pointer in (0x08000803, 0x080007FD, 0x08000821):
            with self.assertRaises(PatchError):
                make_hook(hook, {"Table": pointer}, 0x800, 32, 0x1000)
        with self.assertRaises(PatchError):
            make_hook(dict(hook, offset=0x302), {"Table": 0x08000805}, 0x800, 32, 0x1000)

    def test_free_flight_flag_is_explicit_valid_and_independent(self):
        with tempfile.TemporaryDirectory(prefix="free-flag-", dir=ROOT / "work") as directory:
            directory = Path(directory)
            profile = directory / "profile.json"
            profile.write_text(json.dumps({"game_code": "BPRJ", "build_kind": "c", "require_free_flight_flag": True}), encoding="utf-8")
            base = ["build.py", str(directory / "source.gba"), str(directory / "output.gba"),
                    "--offset", "0x800", "--profile", str(profile)]
            cases = [([], "requires --free-flight-flag"),
                     (["--free-flight-flag", "0"], "ordinary FireRed"),
                     (["--free-flight-flag", "0x900"], "ordinary FireRed"),
                     (["--free-flight-flag", "0x8FE", "--option-flag", "0x8FE"], "distinct")]
            for flags, message in cases:
                with self.subTest(flags=flags), patch("sys.argv", base + flags):
                    with self.assertRaisesRegex(PatchError, message):
                        main()

    def test_region_config_rejected_for_non_c_profile(self):
        with tempfile.TemporaryDirectory(prefix="region-cli-", dir=ROOT / "work") as directory:
            directory = Path(directory)
            profile = directory / "profile.json"
            profile.write_text(json.dumps({"game_code": "BPRJ", "build_kind": "armips"}), encoding="utf-8")
            with patch("sys.argv", ["build.py", str(directory / "source.gba"),
                       str(directory / "output.gba"), "--offset", "0x800",
                       "--profile", str(profile), "--region-config", str(directory / "config.json")]):
                with self.assertRaisesRegex(PatchError, "requires a C"):
                    main()

if __name__ == "__main__":
    unittest.main()
