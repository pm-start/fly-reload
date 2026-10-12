"""Assemble an actual Fly payload and apply its verified dispatch-table hook."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from rom_patch import PatchError, Write, gba_pointer, patch_bytes, write_patched_rom

ROOT = Path(__file__).resolve().parent.parent


def number(value):
    return int(value, 0) if isinstance(value, str) else int(value)


def make_hook(hook, entry_symbols, payload_offset, payload_size, rom_size):
    """Generate a signature-checked pointer or aligned Thumb absolute jump."""
    offset = number(hook["offset"])
    expected = bytes.fromhex(hook["expected_hex"])
    if "replacement_hex" in hook:
        replacement = bytes.fromhex(hook["replacement_hex"])
    else:
        pointer = entry_symbols[hook["entry"]]
        mode = hook.get("kind", "pointer")
        pointer_offset = (pointer & ~1) - 0x08000000
        gba_pointer(pointer_offset, max(rom_size, payload_offset + payload_size), thumb=mode != "data_pointer")
        if mode == "data_pointer":
            if offset % 4 or pointer_offset % 4:
                raise PatchError("Data pointer hook and target must be word aligned")
            if not payload_offset <= pointer_offset <= payload_offset + payload_size - 4:
                raise PatchError("Data pointer target must be inside linked payload")
            replacement = (pointer & ~1).to_bytes(4, "little")
        elif not pointer & 1 or not payload_offset <= pointer_offset < payload_offset + payload_size:
            raise PatchError("Hook entry must be Thumb code inside linked payload")
        elif mode == "pointer":
            if offset % 4:
                raise PatchError("Dispatch pointer hook must be word aligned")
            replacement = pointer.to_bytes(4, "little")
        elif mode in ("thumb_jump", "thumb_abs8"):
            if offset % 4:
                raise PatchError("8-byte Thumb trampoline must be word aligned")
            # ldr r3, [pc, #0]; bx r3; .word destination|1
            replacement = b"\x00\x4b\x18\x47" + pointer.to_bytes(4, "little")
        else:
            raise PatchError("Unknown hook kind")
    if not expected or len(expected) != len(replacement):
        raise PatchError("Hook signature and replacement must have equal nonzero length")
    return Write(offset, replacement, expected=expected, label=hook.get("entry", "explicit hook"))


def run_checked(command, cwd):
    result = subprocess.run(command, cwd=cwd, capture_output=True, text=True)
    if result.returncode:
        raise PatchError("Build command failed:\n" + result.stdout + result.stderr)
    return result.stdout


def compile_c(profile, link_address, directory, region_config=None):
    """Link freestanding Thumb C at the caller's explicit ROM address.

    Mutable static data is forbidden: runtime state must use verified engine
    task storage. ROM symbols in this profile must contain the Thumb bit for
    function addresses; data pointers must remain even.
    """
    programs = {}
    for name in ("clang", "ld.lld", "llvm-objcopy", "llvm-nm"):
        programs[name] = shutil.which(name)
        if not programs[name]:
            raise PatchError(f"C backend requires {name} in PATH")
    objects = []
    region_defines = []
    if region_config is not None:
        from region_config import render_config
        config_include = directory / "region_config.inc"
        config_include.write_text(render_config(region_config), encoding="utf-8")
        region_defines.append('-DFLY_REGION_CONFIG_INCLUDE="' + config_include.as_posix() + '"')
    source_root = (ROOT / "src").resolve()
    for index, relative in enumerate(profile["sources"]):
        source = (source_root / relative).resolve()
        if not source.is_relative_to(source_root) or source.suffix not in (".c", ".s", ".S"):
            raise PatchError("C sources must be C/assembly files inside src")
        object_path = directory / f"source{index}.o"
        command = [programs["clang"], "--target=arm-none-eabi", "-mcpu=arm7tdmi", "-mthumb",
                   "-ffreestanding", "-fno-builtin", "-fno-unwind-tables",
                   "-fno-asynchronous-unwind-tables", "-fno-stack-protector", "-Os",
                   "-Wall", "-Wextra", "-Werror", "-I", str(source_root),
                   "-c", str(source), "-o", str(object_path)]
        run_checked(command + region_defines, ROOT)
        objects.append(str(object_path))
    if not objects:
        raise PatchError("C profile contains no sources")
    definitions = []
    for name, value in profile.get("symbols", {}).items():
        if not name.isidentifier():
            raise PatchError("Invalid linker symbol name")
        definitions.append(f"{name} = {hex(number(value))};")
    linker_file = directory / "flight.ld"
    linker_file.write_text("\n".join(definitions) + f"""
SECTIONS {{
 . = {hex(link_address)};
 .text : {{ *(.text.entry*) *(.text*) *(.rodata*) }}
 .data : {{ *(.data*) }}
 .bss (NOLOAD) : {{ *(.bss*) *(COMMON) }}
 ASSERT(SIZEOF(.data) == 0, "Mutable static data is forbidden")
 ASSERT(SIZEOF(.bss) == 0, "Static RAM allocation is forbidden")
 /DISCARD/ : {{ *(.ARM.exidx*) *(.ARM.extab*) *(.comment*) }}
}}
""", encoding="ascii")
    elf_file, payload_file = directory / "flight.elf", directory / "flight.bin"
    run_checked([programs["ld.lld"], "-T", str(linker_file), "--entry=" + profile["entry"],
                 "-o", str(elf_file)] + objects, ROOT)
    run_checked([programs["llvm-objcopy"], "-O", "binary", str(elf_file), str(payload_file)], ROOT)
    symbols = {}
    for line in run_checked([programs["llvm-nm"], "--defined-only", str(elf_file)], ROOT).splitlines():
        parts = line.split()
        if len(parts) == 3 and parts[1] in ("t", "T"):
            symbols[parts[2]] = int(parts[0], 16) | 1
    return payload_file.read_bytes(), symbols


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--offset", type=lambda s: int(s, 0), required=True,
                        help="Explicit free ROM file offset for linked payload")
    parser.add_argument("--profile", type=Path, default=ROOT / "src" / "jp_profile.json")
    parser.add_argument("--region-config", type=Path,
                        help="Optional region-entry JSON overrides; otherwise use automatic entries")
    parser.add_argument("--armips", type=Path)
    parser.add_argument("--allow-extend", action="store_true")
    parser.add_argument("--free-fill", type=lambda s: int(s, 0), choices=[0, 255], default=255)
    parser.add_argument("--check", action="store_true", help="Assemble and validate without creating output")
    parser.add_argument("--state-address", type=lambda s: int(s, 0),
                        help="Explicit verified unused 4-byte EWRAM slot for C controller state")
    parser.add_argument("--option-flag", type=lambda s: int(s, 0),
                        help="Explicit unused ordinary FireRed event flag ID (1..0x8FF)")
    parser.add_argument("--free-flight-flag", type=lambda s: int(s, 0),
                        help="Explicit unused ordinary event flag: set enables Yuran (1..0x8FF)")
    args = parser.parse_args()
    profile = json.loads(args.profile.read_text(encoding="utf-8"))
    if args.region_config is not None and profile.get("build_kind") != "c":
        raise PatchError("--region-config requires a C build profile")
    if profile.get("game_code") != "BPRJ":
        raise PatchError("Profile must specify BPRJ")
    if profile.get("require_free_flight_flag") and args.free_flight_flag is None:
        raise PatchError("This profile requires --free-flight-flag for a reserved event flag")
    if args.free_flight_flag is not None:
        if not 1 <= args.free_flight_flag <= 0x8FF:
            raise PatchError("Free flight flag must be an ordinary FireRed flag ID 1..0x8FF")
        if args.option_flag == args.free_flight_flag:
            raise PatchError("Free flight and automatic animation flags must be distinct")
        profile.setdefault("symbols", {})["FlyFreeEnableFlag"] = args.free_flight_flag
    if profile.get("require_state_address") and args.state_address is None:
        raise PatchError("This controller requires --state-address for a verified unused 4-byte EWRAM slot")
    if args.state_address is not None:
        if args.state_address % 4 or not 0x02000000 <= args.state_address <= 0x0203FFFC:
            raise PatchError("State address must be a word-aligned 4-byte EWRAM slot")
        profile.setdefault("symbols", {})["FlyStateSlot"] = args.state_address
    if profile.get("require_option_flag") and args.option_flag is None:
        raise PatchError("This profile requires --option-flag for a verified unused ordinary event flag")
    if args.option_flag is not None:
        if not 1 <= args.option_flag <= 0x8FF:
            raise PatchError("Option flag must be an ordinary original FireRed flag ID from 1 to 0x8FF")
        profile.setdefault("symbols", {})["FlyOptionDisableFlag"] = args.option_flag
        profile["symbols"]["FlyDisableFlagId"] = args.option_flag
    source = args.source.read_bytes()
    if args.source.resolve() == args.output.resolve() or args.output.exists():
        raise PatchError("Choose a new output distinct from source")
    if args.offset < 0xC0 or args.offset % 4:
        raise PatchError("Payload offset must be outside header and word aligned")
    # Check link address now; actual payload extent is checked after assembly.
    link_address = gba_pointer(args.offset, max(len(source), args.offset + 1))
    assembler = args.armips or os.environ.get("ARMIPS") or shutil.which("armips")
    if profile.get("build_kind", "armips") == "armips" and not assembler:
        candidate = ROOT.parents[1] / "bw" / "Naming-screen-BW" / "tools" / "armips.exe"
        assembler = candidate if candidate.is_file() else None
    if profile.get("build_kind", "armips") == "armips" and not assembler:
        raise PatchError("armips is required; supply --armips or ARMIPS")
    scratch = ROOT / "work"
    scratch.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="build-", dir=scratch) as directory:
        directory = Path(directory)
        if profile.get("build_kind", "armips") == "c":
            payload, entry_symbols = compile_c(profile, link_address, directory, args.region_config)
        elif profile.get("build_kind", "armips") == "armips":
            payload_file = directory / "flight.bin"
            command = [str(assembler), str(ROOT / "src" / "flight.asm"),
                       "-strequ", "PAYLOAD_FILE", payload_file.as_posix(),
                       "-definelabel", "INJECTION_ADDRESS", hex(link_address), "-erroronwarning"]
            for name, value in profile.get("symbols", {}).items():
                if not name.isidentifier():
                    raise PatchError("Invalid assembler symbol name")
                command += ["-definelabel", name, hex(number(value))]
            run_checked(command, ROOT / "src")
            payload, entry_symbols = payload_file.read_bytes(), {"entry": link_address | 1}
        else:
            raise PatchError("Unknown build_kind")
    hooks = profile.get("hooks") or [{"offset": profile["hook_offset"],
                                      "expected_hex": profile["expected_hook_hex"], "entry": "entry"}]
    writes = [Write(args.offset, payload, free_fill=args.free_fill, label="Fly payload")]
    for hook in hooks:
        writes.append(make_hook(hook, entry_symbols, args.offset, len(payload), len(source)))
    result = patch_bytes(source, writes, allow_extend=args.allow_extend)
    report = {"payload_offset": hex(args.offset), "payload_size": len(payload),
              "hook_offsets": [hook["offset"] for hook in hooks], "output_size": len(result),
              "check_only": args.check}
    if not args.check:
        report.update(write_patched_rom(args.source, args.output, writes,
                                        allow_extend=args.allow_extend))
        report["output"] = str(args.output.resolve())
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (PatchError, OSError, KeyError, ValueError) as error:
        print(f"Build refused: {error}", file=sys.stderr)
        sys.exit(1)
