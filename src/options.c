/* BPRJ 1.0 native options menu extension. Keep all six stock settings and
 * their native save writer; add a seventh setting followed by Cancel.
 * No allocated state, frame polling, map table, or extra save block. */
#include "options.h"
typedef unsigned char u8;
typedef unsigned short u16;
struct Options { u16 value[7], cursor; u8 loadState,state,paletteState; };
extern struct Options *sOptionMenuPtr;
extern const u8 NativeOptionNames[];
extern const u8 FlyOptionDisableFlag[];
extern const u8 FlyFreeEnableFlag[];
extern u8 gMain[];
extern unsigned FlagGet(u16);
extern void FlagSet(u16), FlagClear(u16);
extern void OriginalOptionsBuffer(u8);
extern void FillWindowPixelBuffer(u8,u8);
extern void FillWindowPixelRect(u8,u8,u8,u8,u8,u8);
extern void CopyWindowToVram(u8,u8);
extern void SetGpuReg(u8,u16);
extern void AddTextPrinterParameterized(u8,u8,const u8*,u8,u8,u8,void*);
extern void AddTextPrinterParameterized3(u8,u8,u8,u8,const u8*,u8,const u8*);
/* Japanese Gen III character encoding. ひこうえんしゅつ / ON / OFF */
static const u8 flightName[]={0x1b,0x0a,0x03,0x04,0x2e,0x0c,0x35,0x12,0xff};
static const u8 enabled[]={0xc9,0xc8,0xff};
static const u8 disabled[]={0xc9,0xc0,0xc0,0xff};
static const u8 colors[]={0,5,4};
#define FONT 2
#define PITCH 12
unsigned FlyAnimationEnabled(void) {
    return !FlagGet((u16)(unsigned)FlyOptionDisableFlag);
}
unsigned FlyFreeEnabled(void) {
return FlagGet((u16)(unsigned)FlyFreeEnableFlag) != 0;
}
void FlyOptionsNames(void) {
    const u8 *const *names=(const u8 *const *)NativeOptionNames;
    FillWindowPixelBuffer(1,0x11);
    for(unsigned i=0;i<8;i++) {
        const u8 *name=i==6?flightName:names[i==7?6:i];
        AddTextPrinterParameterized(1,FONT,name,8,i*PITCH,0xff,0);
    }
    FlyOptionsBuffer(6);
}
void FlyOptionsBuffer(u8 row) {
    if(row<6) { OriginalOptionsBuffer(row); return; }
    if(row==6) {
        FillWindowPixelRect(1,1,130,6*PITCH,70,PITCH);
        AddTextPrinterParameterized3(1,FONT,130,6*PITCH,colors,0xff,
                                     FlyAnimationEnabled()?enabled:disabled);
        CopyWindowToVram(1,3);
    }
}
void FlyOptionsCursor(u16 row) {
    unsigned y=56+row*PITCH;
    SetGpuReg(0x44,(y<<8)|(y+PITCH));
    SetGpuReg(0x40,0x10e0);
}
unsigned FlyOptionsInput(void) {
    struct Options *m=sOptionMenuPtr;
    u16 keys=*(volatile u16*)(gMain+0x30);
    u16 fresh=*(volatile u16*)(gMain+0x2e);
    unsigned row=m->cursor;
    static const u8 counts[]={3,2,2,2,3,10};
    if(keys&(0x10|0x20)) {
        if(row==6) {
            u16 flag=(u16)(unsigned)FlyOptionDisableFlag;
            if(FlagGet(flag)) FlagClear(flag); else FlagSet(flag);
            return 4;
        }
        if(row>=6) return 0;
        unsigned value=m->value[row], count=counts[row];
        if(keys&0x10) value=value+1>=count?0:value+1;
        else value=value?value-1:count-1;
        m->value[row]=value;
        return row==5?2:4;
    }
    if(keys&0x40) { m->cursor=row?row-1:7; return 3; }
    if(keys&0x80) { m->cursor=row>=7?0:row+1; return 3; }
    if(fresh&3) return 1;
    return 0;
}
