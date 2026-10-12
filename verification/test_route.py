"""Run the real C route planner against native synthetic map graphs.

Only the ROM-address/allocator operations and read-only configuration injection
are shimmed. ARM layout/profile compatibility is verified separately via MCP.
"""
import ctypes as C
import importlib.util
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]

class Step(C.Structure):
    _fields_ = [('group', C.c_ubyte), ('num', C.c_ubyte),
                ('direction', C.c_ubyte), ('reserved', C.c_ubyte), ('offset', C.c_int)]

class Route(C.Structure):
    _fields_ = [('count', C.c_ubyte), ('disconnected', C.c_ubyte),
                ('preEntryFade', C.c_ubyte), ('flags', C.c_ubyte),
                ('distanceTiles', C.c_uint), ('entryX', C.c_short),
                ('entryY', C.c_short), ('maps', Step * 64)]

def main():
    source = (ROOT / 'src/route.c').read_text(encoding='utf-8-sig')
    source, n = re.subn(r'static int rom\(const void \*p,FlyU32 size\) \{.*?\n\}',
        'static int rom(const void *p,FlyU32 size) { return p != 0; }', source, flags=re.S)
    assert n == 1, 'ROM shim did not match'
    source = source.replace('*(const struct Header *const *const *const *)0x08054B0C', 'hostRoot')
    source = source.replace('((AllocFn)0x08002BB1)', 'hostAlloc').replace('((FreeFn)0x08002BC5)', 'hostFree')
    source = source.replace('#include FLY_REGION_CONFIG_INCLUDE', '''
static unsigned hostConfigCount;
#define FLY_REGION_CONFIG_COUNT hostConfigCount
static struct FlyRegionEntry flyRegionEntries[64];
''')
    prefix = '''#include "route.h"
struct Header;
static const struct Header *const *const *hostRoot;
static unsigned char arena[32768];
static int allocFail,allocationCount,freeCount;
static void *hostAlloc(FlyU32 n) { allocationCount++; return allocFail || n>sizeof(arena) ? 0 : arena; }
static void hostFree(void *p) { freeCount++; }
void *memcpy(void *d,const void *s,unsigned long long n) { unsigned char *a=d; const unsigned char *b=s; while(n--) *a++=*b++; return d; }
void *memset(void *d,int v,unsigned long long n) { unsigned char *a=d; while(n--) *a++=v; return d; }
'''
    suffix = '''
static struct Header headers[1024];
static struct Layout layouts[1024];
static struct Connections lists[1024];
static struct Connection edges[1024][32];
static const unsigned char primaryTilesets[2][24];
static const struct Header *banks[2][256][256];
static const struct Header *const *roots[2][256];
static unsigned char groups[1024],numbers[1024];
__declspec(dllexport) void reset(void) {
unsigned i,j;
memset(headers,0,sizeof(headers)); memset(banks,0,sizeof(banks));
memset(lists,0,sizeof(lists));
for(i=0;i<2;i++) for(j=0;j<256;j++) roots[i][j]=banks[i][j];
hostRoot=roots[0]; allocFail=0; hostConfigCount=0; allocationCount=freeCount=0;
}
__declspec(dllexport) void map(unsigned id,unsigned g,unsigned n,int w,int h,unsigned type) {
layouts[id].width=w; layouts[id].height=h;
layouts[id].primary=primaryTilesets[0];
headers[id].layout=&layouts[id]; headers[id].type=type;
headers[id].connections=&lists[id]; lists[id].entries=edges[id];
groups[id]=g; numbers[id]=n;
banks[0][g][n]=banks[1][g][n]=&headers[id];
}
__declspec(dllexport) void altmap(unsigned id,unsigned g,unsigned n,int w,int h,unsigned type) {
map(id,g,n,w,h,type); banks[0][g][n]=0;
}
__declspec(dllexport) void edge(unsigned from,unsigned to,unsigned dir,int offset) {
unsigned n=lists[from].count++;
edges[from][n]=(struct Connection){dir,{0,0,0},offset,groups[to],numbers[to],{0,0}};
}
__declspec(dllexport) void edgecount(unsigned id,int count) { lists[id].count=count; }
__declspec(dllexport) void primary(unsigned id,unsigned index) {
layouts[id].primary=index<2?primaryTilesets[index]:0;
}
__declspec(dllexport) void fail(int v) { allocFail=v; }
__declspec(dllexport) void relocate(void) { hostRoot=roots[1]; }
__declspec(dllexport) void config(unsigned ag,unsigned an,unsigned eg,unsigned en,int x,int y) {
flyRegionEntries[hostConfigCount++]=(struct FlyRegionEntry){ag,an,eg,en,x,y};
}
__declspec(dllexport) int balanced(void) { return allocationCount==freeCount; }
__declspec(dllexport) unsigned workspace(void) { return sizeof(struct Workspace); }
'''
    with tempfile.TemporaryDirectory(prefix='fly-route-host-') as tmp:
        tmp = Path(tmp)
        (tmp/'test.c').write_text(prefix+source+suffix, encoding='utf-8')
        subprocess.run([shutil.which('clang'), '-O2', '-ffreestanding', '-fno-builtin',
                        '-c', str(tmp/'test.c'), '-I', str(ROOT/'src'), '-o', str(tmp/'test.obj')], check=True)
        subprocess.run([shutil.which('lld-link'), '/dll', '/noentry', '/nodefaultlib',
                        '/export:FlyPlanRoute', '/out:'+str(tmp/'test.dll'), str(tmp/'test.obj')], check=True)
        lib = C.CDLL(str(tmp/'test.dll'))
        lib.FlyPlanRoute.argtypes = [C.POINTER(Route), C.c_ubyte, C.c_ubyte, C.c_ubyte, C.c_ubyte]
        def plan(a, b):
            if isinstance(a, int): a=(0,a)
            if isinstance(b, int): b=(0,b)
            r=Route(); lib.FlyPlanRoute(C.byref(r),*a,*b)
            return r, [(r.maps[i].group,r.maps[i].num) for i in range(r.count)]
        def setup(n=5, maptype=3):
            lib.reset()
            for i in range(n): lib.map(i,i//256,i%256,20,20,maptype)
        def link(a,b, direction=4,offset=0):
            reverse={1:2,2:1,3:4,4:3}[direction]
            lib.edge(a,b,direction,offset); lib.edge(b,a,reverse,-offset)
        def foreign():
            setup(8)
            lib.map(1,0,1,20,20,2)
            lib.map(2,0,2,20,20,1)
            lib.map(4,0,4,20,20,1)
            link(1,3); link(2,3); link(3,4); link(4,5); link(5,6)
        setup()
        for i in range(4): link(i,i+1,4,3)
        r,p=plan(0,4)
        assert p==[(0,i) for i in range(5)] and not r.disconnected and not r.preEntryFade
        assert r.distanceTiles==92
        r,p=plan(4,0)
        assert p==[(0,i) for i in range(4,-1,-1)] and r.maps[1].offset==-3
        lib.edge(0,4,4,7); r,p=plan(0,4)
        assert p==[(0,0),(0,4)] and not r.disconnected
        # Connected route ignores an explicit foreign-region entry setting.
        lib.config(0,4,0,2,3,4); r,p=plan(0,4)
        assert p==[(0,0),(0,4)] and not r.preEntryFade
        r,p=plan(2,2); assert p==[(0,2)] and not r.disconnected
        setup(); r,p=plan(0,4)
        assert p==[(0,0),(0,4)] and r.disconnected and not r.preEntryFade
        lib.fail(1); r,p=plan(0,4); assert r.disconnected
        # Tiny maps remain eligible; invalid/interior maps never bridge.
        setup(3); lib.map(1,0,1,1,1,3); link(0,1); link(1,2)
        assert plan(0,2)[1]==[(0,0),(0,1),(0,2)]
        lib.map(1,0,1,0,1,3); assert plan(0,2)[0].disconnected
        lib.map(1,0,1,20,20,4); assert plan(0,2)[0].disconnected
        # Border gaps are not animated through uninitialized map filler.
        setup(2); link(0,1,4,20); assert plan(0,1)[0].disconnected
        setup(2); link(0,1,4,-20); assert plan(0,1)[0].disconnected
        setup(2); lib.edge(0,1,4,0); lib.edgecount(0,33)
        assert plan(0,1)[0].disconnected
        # Native camera connection loading keeps primary tiles resident. A
        # different primary tileset is a full-load/fade region boundary.
        setup(3); lib.map(1,0,1,20,20,1)
        lib.primary(1,1); lib.primary(2,1); link(0,1); link(1,2)
        r,p=plan(0,2)
        assert p==[(0,1),(0,2)] and r.preEntryFade and r.flags==4
        lib.config(0,2,0,0,-1,-1); r,p=plan(0,2)
        assert r.disconnected and not r.preEntryFade and r.flags==2
        setup(2); link(0,1); lib.primary(1,2)
        assert plan(0,1)[0].disconnected
        # Destination component entry AUTO: town before city, lowest map ID.
        foreign(); r,p=plan(0,6)
        assert p==[(0,i) for i in range(2,7)] and r.preEntryFade and not r.disconnected
        assert r.flags==4 and (r.entryX,r.entryY)==(10,10)
        assert r.distanceTiles==80 and lib.balanced()
        # Anchor match explicitly prioritizes map4, including custom position.
        foreign(); lib.config(0,5,0,4,3,4); r,p=plan(0,6)
        assert p==[(0,4),(0,5),(0,6)] and r.preEntryFade and r.flags==8
        assert (r.entryX,r.entryY)==(3,4)
        # Config JSON order is deterministic for multiple matching anchors.
        lib.config(0,6,0,2,1,1); assert plan(0,6)[1][0]==(0,4)
        # Unrelated config has no effect. Matching invalid setting fades safely.
        foreign(); lib.config(0,0,0,0,-1,-1); assert plan(0,6)[0].flags==4
        foreign(); lib.config(0,5,0,0,-1,-1); r,p=plan(0,6)
        assert r.disconnected and not r.preEntryFade and r.flags==2
        foreign(); lib.config(0,5,0,4,20,0); assert plan(0,6)[0].flags==2
        foreign(); lib.config(0,5,0,7,-1,0); assert plan(0,6)[0].flags==2
        # One-way candidates that cannot reach the goal are skipped.
        setup(5); lib.map(1,0,1,20,20,1); lib.map(2,0,2,20,20,1)
        lib.edge(4,1,3,0); link(4,3); link(3,2)
        assert plan(0,4)[1]==[(0,2),(0,3),(0,4)]
        # No town -> city; no town/city -> fade directly.
        setup(4); lib.map(1,0,1,20,20,2); link(1,2); link(2,3)
        assert plan(0,3)[1]==[(0,1),(0,2),(0,3)]
        setup(4); link(1,2); link(2,3); assert plan(0,3)[0].disconnected
        # Expanded bank, with genuinely different root data after repointing.
        setup(2); lib.altmap(2,37,200,30,24,1); lib.altmap(3,37,201,30,24,3); link(2,3)
        assert plan((0,0),(37,201))[0].disconnected
        lib.relocate(); r,p=plan((0,0),(37,201))
        assert p==[(37,200),(37,201)] and r.preEntryFade and r.flags==4
        # Exactly64 route steps succeed; longer connected routes fade, not AUTO.
        setup(64)
        for i in range(63): link(i,i+1)
        r,p=plan(0,63); assert len(p)==64 and not r.disconnected
        setup(66)
        for i in range(65): link(i,i+1)
        lib.map(3,0,3,20,20,1)
        r,p=plan(0,65); assert r.disconnected and not r.preEntryFade and r.flags==1
        # Exact256 node component is safe; node257 is a bounded fade fallback.
        setup(257); lib.map(255,0,255,20,20,1)
        for i in range(1,256): link(i,i+1)
        r,p=plan(0,(1,0)); assert p==[(0,255),(1,0)] and r.preEntryFade and r.flags==4
        setup(258); lib.map(255,0,255,20,20,1)
        for i in range(1,257): link(i,i+1)
        r,p=plan(0,(1,1)); assert r.disconnected and r.flags==1
        assert lib.FlyPlanRoute(None,0,0,0,1)==0
        assert lib.balanced()
        print('PASS: real C planner; connected/shortest/reverse, AUTO/config priority, foreign fade,')
        print('      primary-tileset fade boundaries, invalid borders/configs, one-way reachability,')
        print('      repointed expanded bank, caps/allocator.')
        print('Planner transient workspace:',lib.workspace(),'bytes. Route size:',C.sizeof(Route),'bytes.')
        C.windll.kernel32.FreeLibrary.argtypes=[C.c_void_p]
        C.windll.kernel32.FreeLibrary(lib._handle)
    # Real config parser/table emitter, including rejection of dangerous typos.
    spec=importlib.util.spec_from_file_location('region_config',ROOT/'tools/region_config.py')
    cfg=importlib.util.module_from_spec(spec); spec.loader.exec_module(cfg)
    with tempfile.TemporaryDirectory(prefix='fly-region-config-') as tmp:
        path=Path(tmp)/'regions.json'
        good={'regions':[{'anchor':[37,201],'entry':[37,200],'entry_xy':[3,4]}]}
        path.write_text(json.dumps(good),encoding='utf-8')
        rendered=cfg.render_config(path)
        assert 'FLY_REGION_CONFIG_COUNT 1' in rendered and '{37,201,37,200,3,4}' in rendered
        # Compile the actual const include too: production's zero-entry default
        # must not hide errors in the configured ARM build path.
        include=Path(tmp)/'configured.inc'; include.write_text(rendered,encoding='utf-8')
        subprocess.run([shutil.which('clang'), '--target=arm-none-eabi', '-mcpu=arm7tdmi', '-mthumb',
                        '-ffreestanding', '-fno-builtin', '-Os', '-Wall', '-Wextra', '-Werror',
                        '-DFLY_REGION_CONFIG_INCLUDE="'+include.as_posix()+'"', '-I', str(ROOT/'src'),
                        '-c', str(ROOT/'src/route.c'), '-o', str(Path(tmp)/'configured.o')],check=True)
        for bad in [
            {'regions':[{'anchor':[256,0],'entry':[0,0]}]},
            {'regions':[{'anchor':[True,0],'entry':[0,0]}]},
            {'regions':[{'anchor':[0,0],'entry':[0,0],'entry_xy':[4096,0]}]},
            {'regions':[{'anchor':[0,0],'entry':[0,0],'entry_x':[0,0]}]},
            {'regions':[{'anchor':[0,0],'entry':[0,0]}]*2},
            {'regions':[{'anchor':[0,i],'entry':[0,0]} for i in range(65)]},
            {'region':[]}, {'regions':{}}, {'regions':[{}]},
        ]:
            path.write_text(json.dumps(bad),encoding='utf-8')
            try: cfg.render_config(path)
            except ValueError: pass
            else: raise AssertionError('invalid config was accepted: '+repr(bad))
    print('PASS: config emitter schema/range/duplicates/unknown fields/64-entry cap.')

if __name__=='__main__': main()

