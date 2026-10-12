"""Build the optional JP-only RAM initializer; never edits a save or ROM."""
from pathlib import Path
import subprocess
import shutil
import json

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'work' / 'debug-init'
OUT.mkdir(parents=True, exist_ok=True)
LD = OUT / 'debug.ld'
LD.write_text('''SECTIONS {
 . = 0x0203FA00;
 .text : { *(.text.entry*) *(.text*) *(.rodata*) }
 .data : { *(.data*) }
 .bss (NOLOAD) : { *(.bss*) *(COMMON) }
 ASSERT(SIZEOF(.text) <= 0x500, "debug payload exceeds reserved transient RAM")
 ASSERT(SIZEOF(.data) == 0, "data not supported")
 ASSERT(SIZEOF(.bss) == 0, "bss not supported")
 /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment*) }
}
''', encoding='ascii')
commands = [
 ['clang','--target=arm-none-eabi','-mcpu=arm7tdmi','-mthumb','-ffreestanding',
  '-fno-builtin','-fno-unwind-tables','-fno-asynchronous-unwind-tables','-Os',
  '-Wall','-Wextra','-Werror','-c',str(ROOT/'src'/'debug_init.c'),'-o',str(OUT/'debug.o')],
 ['ld.lld','-T',str(LD),'--entry=DebugInit','-o',str(OUT/'debug.elf'),str(OUT/'debug.o')],
 ['llvm-objcopy','-O','binary',str(OUT/'debug.elf'),str(OUT/'debug.bin')],
]
for command in commands:
    command[0] = shutil.which(command[0]) or command[0]
    subprocess.run(command,check=True)
print(f'Debug initializer: {OUT / "debug.bin"} ({(OUT / "debug.bin").stat().st_size} bytes)')
symbols = {}
for line in subprocess.check_output([shutil.which('llvm-nm'),'--defined-only',str(OUT/'debug.elf')],text=True).splitlines():
    parts = line.split()
    if len(parts) == 3 and parts[1] in ('t','T'):
        symbols[parts[2]] = int(parts[0],16) | 1
(OUT/'symbols.json').write_text(json.dumps(symbols,indent=2),encoding='ascii')
