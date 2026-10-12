"""Run the real party-menu C with native mocks; verify JP ROM table ABI.

No ROM or save is modified. Covers the nine-row field-move edge case,
Cancel/A/B dispatch, native Fly preservation, and HM eligibility gates.
"""
from pathlib import Path
import ctypes as C
import json
import re
import shutil
import struct
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent.parent
ROM = Path(r'C:\Users\liru55\Documents\PokemonStart解凍\Pocket Monsters - FireRed (Japan).gba')

HARNESS = r'''
static FlyMenuU8 internal[0x238];
FlyMenuU8 *sPartyMenuInternal=internal;
FlyMenuU8 gPartyMenu[32],gPlayerParty[600],gTasks[640],gPaletteFade[16];
Callback gFieldCallback,gFieldCallback2,gPostMenuFieldCallback;
const FlyMenuU8 gText_CantUseUntilNewBadge[]={0xFF};
static u16 moves[6][4],species[6],held[6];
static unsigned reads,actionCalled,badge=1,allowed=1,freeEnabled=1,link,unionRoom,busy;
static unsigned closed,removed,stdMessage,textMessage,freeCalled;
static unsigned description,inputOther;
static FlyMenuU8 cursor;
static s8 input;
static FlyMenuTask taskCallback;
static Callback exitCallback;
u32 GetMonData(const void *p,int field,void *output) {
    unsigned slot=((const FlyMenuU8*)p-gPlayerParty)/100;(void)output;reads++;
    if(field>=13 && field<17)return moves[slot][field-13];
    if(field==11)return species[slot];
    if(field==12)return held[slot];
    return 0;
}
FlyMenuU8 ItemIsMail(u16 item){return item==121;}
FlyMenuU8 FlagGet(u16 flag){return flag==0x822 ? badge : 0;}
unsigned FlyFreeEnabled(void){return freeEnabled;}
FlyMenuU8 SetUpFieldMove_Fly(void){return allowed;}
FlyMenuU8 MenuHelpers_IsLinkActive(void){return link;}
FlyMenuU8 InUnionRoom(void){return unionRoom;}
FlyMenuU8 MenuHelpers_InputBusy(void){return busy;}
void PartyMenuRemoveWindow(FlyMenuU8 *p){*p=255;removed++;}
void DisplayPartyMenuStdMessage(u32 message){stdMessage=message;}
void DisplayPartyMenuMessage(const FlyMenuU8 *p,FlyMenuU8 wait){(void)p;(void)wait;textMessage++;}
void Task_ClosePartyMenu(FlyMenuU8 id){(void)id;closed++;}
void Task_ReturnToChooseMonAfterText(FlyMenuU8 id){(void)id;}
void Task_CancelAfterAorBPress(FlyMenuU8 id){(void)id;}
void ToggleFieldMoveDescriptionWindow(FlyMenuU8 id){description=id;}
FlyMenuU8 Menu_GetCursorPos(void){return cursor;}
s8 Menu_ProcessInput(void){return input;}
s8 Menu_ProcessInputOther(void){inputOther++;return input;}
void PlaySE(u16 id){(void)id;}
void CB2_ReturnToField(void){}
void FlyFreeStart(void){freeCalled++;}
void FlyMenuHostSetTask(FlyMenuU8 id,FlyMenuTask cb){(void)id;taskCallback=cb;}
void FlyMenuHostSetExit(Callback cb){exitCallback=cb;}
#define ACTION(name,id) void name(FlyMenuU8 task){(void)task;actionCalled=id;}
ACTION(CursorCB_Summary,0) ACTION(CursorCB_Switch,1) ACTION(CursorCB_Cancel1,2)
ACTION(CursorCB_Item,3) ACTION(CursorCB_Give,4) ACTION(CursorCB_TakeItem,5)
ACTION(CursorCB_Mail,6) ACTION(CursorCB_TakeMail,7) ACTION(CursorCB_Read,8)
ACTION(CursorCB_Cancel2,9) ACTION(CursorCB_SendMon,10) ACTION(CursorCB_Enter,12)
ACTION(CursorCB_NoEntry,13) ACTION(CursorCB_Store,14) ACTION(CursorCB_Register,15)
ACTION(CursorCB_Trade1,16) ACTION(CursorCB_Trade2,17) ACTION(CursorCB_FieldMove,20)
static void Reset(void){
    for(unsigned i=0;i<sizeof(internal);i++)internal[i]=0xA5;
    for(unsigned i=0;i<sizeof(gTasks);i++)gTasks[i]=0;
    for(unsigned i=0;i<6;i++){species[i]=held[i]=0;for(unsigned j=0;j<4;j++)moves[i][j]=0;}
    species[0]=25;badge=allowed=freeEnabled=1;link=unionRoom=busy=0;
    gPaletteFade[7]=0;gFieldCallback=gFieldCallback2=gPostMenuFieldCallback=0;
    exitCallback=0;taskCallback=0;actionCalled=255;input=-2;cursor=0;
    reads=closed=removed=stdMessage=textMessage=freeCalled=description=inputOther=0;
}
__declspec(dllexport) unsigned run(void){
    Reset();FlyPartyBuildActions(gPlayerParty,0);
    if(internal[23]!=3 || FlyPartyActionAt(0)!=0 || FlyPartyActionAt(1)!=3 || FlyPartyActionAt(2)!=2)return 1;
    if(reads!=6 || internal[24]!=0xA5)return 2;
    Reset();moves[0][0]=19;FlyPartyBuildActions(gPlayerParty,0);
    if(internal[23]!=5 || FlyPartyActionAt(1)!=20 || FlyPartyActionAt(2)!=30)return 3;
    if(FlyPartyActionAt(4)!=2 || FlyPartyActionAt(255)!=2)return 4;
    Reset();species[1]=1;held[0]=121;moves[0][0]=148;moves[0][1]=19;moves[0][2]=15;moves[0][3]=57;
    FlyPartyBuildActions(gPlayerParty,0);
    static const FlyMenuU8 expected[9]={0,18,20,30,19,22,1,6,2};
    if(internal[23]!=9)return 5;
    for(unsigned i=0;i<9;i++)if(FlyPartyActionAt(i)!=expected[i])return 6;
    for(unsigned i=24;i<sizeof(internal);i++)if(internal[i]!=0xA5)return 7;
    input=8;cursor=8;FlyPartyInput(0);
    if(actionCalled!=2 || description!=2)return 8;
    actionCalled=255;input=-1;FlyPartyInput(0);if(actionCalled!=2)return 9;
    input=2;cursor=2;FlyPartyInput(0);if(actionCalled!=20 || closed)return 10;
    input=3;cursor=3;FlyPartyInput(0);
    if(!closed || gFieldCallback!=FlyFreeStart || exitCallback!=CB2_ReturnToField || gFieldCallback2 || gPostMenuFieldCallback)return 11;
    if(description!=30)return 12;
    gFieldCallback();if(freeCalled!=1)return 13;
    Reset();badge=0;FlyPartyFreeCommand(0);
    if(textMessage!=1 || taskCallback!=Task_ReturnToChooseMonAfterText || closed || gFieldCallback)return 14;
    Reset();allowed=0;FlyPartyFreeCommand(0);
    if(stdMessage!=13 || taskCallback!=Task_CancelAfterAorBPress || closed)return 15;
    Reset();link=1;FlyPartyFreeCommand(0);if(stdMessage!=13 || closed)return 16;
    Reset();unionRoom=1;FlyPartyFreeCommand(0);if(stdMessage!=13 || closed)return 17;
    Reset();moves[0][0]=19;FlyPartyBuildActions(gPlayerParty,0);
    input=2;gPaletteFade[7]=0x80;FlyPartyInput(0);if(closed || removed)return 18;
    gPaletteFade[7]=0;busy=1;FlyPartyInput(0);if(closed || removed)return 19;
    busy=0;input=9;FlyPartyInput(0);if(closed || removed)return 20;
    Reset();moves[0][0]=moves[0][1]=moves[0][2]=moves[0][3]=19;species[1]=1;
    FlyPartyBuildActions(gPlayerParty,0);
    unsigned sightseeing=0;for(unsigned i=0;i<internal[23];i++)if(FlyPartyActionAt(i)==30)sightseeing++;
    if(internal[23]!=9 || sightseeing!=1 || internal[24]!=0xA5)return 21;
    Reset();FlyPartyBuildActions(gPlayerParty,0);input=0;FlyPartyInput(0);
    if(inputOther!=1 || actionCalled!=0)return 22;
    Reset();freeEnabled=0;moves[0][0]=19;FlyPartyBuildActions(gPlayerParty,0);
    if(internal[23]!=4 || FlyPartyActionAt(1)!=20 || FlyPartyActionAt(2)!=3 || FlyPartyActionAt(3)!=2)return 23;
    /* A stale enabled-menu selection must not bypass the new flag. */
    Reset();moves[0][0]=19;FlyPartyBuildActions(gPlayerParty,0);freeEnabled=0;
    input=2;cursor=2;FlyPartyInput(0);
    if(stdMessage!=13 || taskCallback!=Task_CancelAfterAorBPress || closed || gFieldCallback)return 24;
    return 0;
}
'''

def main():
    source=(ROOT/'src/menu.c').read_text(encoding='utf-8')
    rom=ROM.read_bytes()
    profile=json.loads((ROOT/'src/final_profile.json').read_text(encoding='utf-8'))
    options=source.split('FlyPartyCursorOptions[31] = {',1)[1].split('\n};',1)[0]
    native_entries=re.findall(r'\{NATIVE_TEXT\((0x[0-9A-F]+)\), ([A-Za-z0-9_]+)\}',options)
    assert len(native_entries)==30
    for i,(address,callback) in enumerate(native_entries):
        actual=struct.unpack_from('<II',rom,0x419DA8+i*8)
        expected=(int(address,0),int(profile['symbols'][callback],0))
        assert actual==expected,(i,actual,expected)
    descriptions=source.split('FlyPartyDescriptions[13] = {',1)[1].split('\n};',1)[0]
    pointers=[int(x,0) for x in re.findall(r'NATIVE_TEXT\((0x[0-9A-F]+)\)',descriptions)]
    assert pointers==list(struct.unpack_from('<12I',rom,0x419B0C))
    for hook in profile['hooks']:
        if hook.get('entry','').startswith('FlyParty'):
            offset=int(hook['offset'],0);expected=bytes.fromhex(hook['expected_hex'])
            assert rom[offset:offset+len(expected)]==expected,hook
    with tempfile.TemporaryDirectory(prefix='fly-menu-host-') as temp:
        temp=Path(temp)
        (temp/'test.c').write_text(source+HARNESS,encoding='utf-8')
        subprocess.run([shutil.which('clang'),'-O2','-ffreestanding','-fno-builtin',
                       '-DFLY_MENU_HOST_TEST','-c',str(temp/'test.c'),'-I',str(ROOT/'src'),
                       '-o',str(temp/'test.obj')],check=True)
        subprocess.run([shutil.which('lld-link'),'/dll','/noentry','/nodefaultlib',
                        '/out:'+str(temp/'test.dll'),str(temp/'test.obj')],check=True)
        lib=C.CDLL(str(temp/'test.dll'))
        lib.run.restype=C.c_uint
        failed=lib.run()
        C.WinDLL('kernel32').FreeLibrary(C.c_void_p(lib._handle))
        assert failed==0,f'Party menu scenario {failed} failed'
    print(json.dumps({'menu_scenarios':24,'preserved_native_options':30,
                      'preserved_native_descriptions':12,'result':'PASS'}))

if __name__=='__main__':main()
