"""Read-only BPRJ rev0 landing ABI / map-data evidence. No save writes."""
from pathlib import Path
import hashlib, json, struct, sys
from collections import Counter
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB

ROM = Path(r'C:\Users\liru55\Documents\PokemonStart解凍\Pocket Monsters - FireRed (Japan).gba')
rom = ROM.read_bytes()
assert hashlib.sha256(rom).hexdigest() == '1e4af44b0c75cc8649bfb8649dc4ae5850bf5358bd6b9cd0bf779c99f9db1486'
def read(a, fmt):
    return struct.unpack_from('<'+fmt, rom, a-0x08000000)
def ptr(a): return read(a, 'I')[0]
root = ptr(0x08054B0C)
def header(g,n): return ptr(ptr(root+4*g)+4*n)
def sample(g,n):
    h=header(g,n)
    layout,events=read(h,'II')
    w,ht,border,grid,primary,secondary=read(layout,'iiIIII')
    attrs=[ptr(primary+20),ptr(secondary+20)]
    cnt=read(events,'BBBB')
    ep=read(events+4,'IIII')
    blocked=set()
    for count,base,stride,off in ((cnt[0],ep[0],24,4),(cnt[1],ep[1],8,0),(cnt[2],ep[2],16,0)):
        for i in range(count): blocked.add(read(base+i*stride+off,'hh'))
    counts=Counter(); safe=[]; rejected=[]
    for y in range(ht):
        for x in range(w):
            b=read(grid+2*(y*w+x),'H')[0]
            metatile=b&1023
            attr=ptr(attrs[0]+4*metatile) if metatile<640 else ptr(attrs[1]+4*(metatile-640))
            behavior=attr&511; collision=(b>>10)&3; elevation=b>>12; layer=(attr>>29)&3
            if collision==0:
                counts[f'behavior={behavior:03X},elevation={elevation},layer={layer}']+=1
                if behavior in (0,2,0x21) and 0<elevation<15 and (x,y) not in blocked:
                    safe.append([x,y,metatile,behavior,elevation,layer])
                elif len(rejected)<20:
                    rejected.append([x,y,metatile,behavior,elevation,layer,'event' if (x,y) in blocked else 'behavior/elevation'])
    return dict(map=[g,n],header=f'0x{h:08X}',layout=f'0x{layout:08X}',size=[w,ht],
                passable_groups=dict(counts),safe_count=len(safe),safe_examples=safe[:12],
                rejected_passable_examples=rejected,blocked_event_tiles=sorted(blocked))
functions={
 'MapGridGetElevationAt':(0x08058600,0x08058680,'u8(s32 gridX,s32 gridY)'),
 'MapGridGetCollisionAt':(0x08058680,0x08058704,'u8(s32 gridX,s32 gridY)'),
 'MapGridGetMetatileIdAt':(0x08058704,0x080587D8,'u32(s32 gridX,s32 gridY)'),
 'MapGridGetMetatileAttributeAt':(0x08058804,0x08058834,'u32(s16 gridX,s16 gridY,u8 attribute)'),
 'MapGridGetMetatileBehaviorAt':(0x08058834,0x08058848,'u32(s16 gridX,s16 gridY)'),
 'MapGridGetMetatileLayerTypeAt':(0x08058848,0x08058860,'u8(s16 gridX,s16 gridY)'),
 'GetMapBorderIdAt':(0x08058BF0,0x08058CF8,'s32(s32 gridX,s32 gridY)'),
 'CanCameraMoveInDirection':(0x08058D20,0x08058D68,'bool32(s32 direction)'),
 'CameraMove':(0x08058DEC,0x08058EBC,'bool8(s32 dx,s32 dy)'),
 'GetIncomingConnection':(0x08058EBC,0x08058F14,'const MapConnection*(u8 direction,s32 localX,s32 localY)'),
 'DoesObjectCollideWithObjectAt':(0x080631C4,0x0806323C,'bool8(ObjectEvent*,s16 gridX,s16 gridY)'),
 'IsElevationMismatchAt':(0x08067A70,0x08067AAC,'bool8(u8 elevation,s16 gridX,s16 gridY)'),
}
md=Cs(CS_ARCH_ARM,CS_MODE_THUMB)
report=dict(rom=str(ROM),sha256=hashlib.sha256(rom).hexdigest(),functions={
 k:dict(entry=f'0x{a:08X}',thumb=f'0x{a|1:08X}',prototype=proto,first8=rom[a-0x08000000:a-0x08000000+8].hex())
 for k,(a,b,proto) in functions.items()},maps=[sample(3,n) for n in (0,1,3,6,12,19,45)])
out=Path(sys.argv[1]); out.mkdir(parents=True,exist_ok=True)
(out/'landing_rom_report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
(out/'landing_rom_disasm.txt').write_text('\n\n'.join(k+'\n'+'\n'.join(f'{i.address:08X}: {i.mnemonic:8} {i.op_str}' for i in md.disasm(rom[a-0x08000000:b-0x08000000],a)) for k,(a,b,_) in functions.items()),encoding='utf-8')
print(json.dumps(dict(functions=report['functions'],maps=[dict(map=m['map'],size=m['size'],safe_count=m['safe_count'],passable_groups=m['passable_groups'],safe_examples=m['safe_examples'][:3]) for m in report['maps']]),indent=2))
