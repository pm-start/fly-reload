"""Execute the real C controller with native-engine mocks and low EWRAM mapping.

Checks cover off/ON dispatch, complete-pixel-step camera decisions, map-index
changes, A-hold threshold, temporary-loader heap survival, security-key restore,
custom landing resource release, and full-heap reclamation after the final warp.
No ROM or save is edited by this test.
"""
from pathlib import Path
import ctypes as C
import json
import shutil
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parent.parent

HARNESS=r'''
volatile struct FlightState *FlyStateSlot;
volatile struct Warp sWarpDestination;
static u8 save1[0x3D40],save2[0xF24];
u8 *gSaveBlock1Ptr=save1,*gSaveBlock2Ptr=save2;
struct Sprite gSprites[64]; struct Task gTasks[16]; struct Camera gFieldCamera;
u8 gPaletteFade[16],gRoamerState[8],gEventObjects[16*36],gPlayerAvatar[16],gMain[0x440];
u32 gRngValue,gQuestRecord;
u8 *gHeapBasePtr; u32 gHeapSize;
void (*gFieldCallback)(void);
const u8 FlySaveBlock1Size[1]={0};
static unsigned enabled,oldOut,oldIn,destroyedGfx,allocatedGfx,freeCalls,heapCallSize;
static unsigned freeEnabled;
static unsigned qlFinishes,qlActive;
static unsigned taskCreates,fillTasksOnSeal,fadeInCalls,lastFadeFrom,lastFadeTo;
static unsigned rekeyCalls,warpCalls,resetCalls,taskDestroyed;
static u32 rekeyOld,rekeyNew;
static void (*mainCallback)(void);
static void DummyOverworld(void) {}
static void DummyCamera(struct Camera *camera) { camera->vx=camera->vy=0; }
static struct FlightState *testState;
static unsigned allocCursor;
static u8 *mockRom=(u8*)0x08000000;
static u8 collisions[400],behaviors[400],elevations[400];
void *AllocZeroed(u32 size) {
 u8 *p=gHeapBasePtr+allocCursor; allocCursor+=(size+3u)&~3u;
 for(unsigned i=0;i<size;i++) p[i]=0;
 return p;
}
void Free(void *p) { if(p) freeCalls++; }
void OriginalFieldCallbackFly(void) { oldOut++; }
void OriginalFlyInWithBird(struct Task *task) { (void)task; oldIn++; }
unsigned FlyAnimationEnabled(void) { return enabled; }
unsigned FlyFreeEnabled(void) { return freeEnabled; }
unsigned FlyPlanRoute(struct FlyRoute *route,u8 ag,u8 an,u8 bg,u8 bn) {
 route->count=1; route->maps[0].group=ag; route->maps[0].num=an;
 (void)bg;(void)bn; return 1;
}
const void *FlyMapHeader(u8 group,u8 num) { return group==3 && num<2?mockRom+0x1000+num*0x100:0; }
static unsigned GridIndex(s16 x,s16 y) {
 int tx=x-7,ty=y-7;
 return tx<0 || ty<0 || tx>=20 || ty>=20?400u:(unsigned)(ty*20+tx);
}
u8 MapGridGetCollisionAt(s16 x,s16 y) { unsigned i=GridIndex(x,y);return i<400?collisions[i]:3; }
u8 MapGridGetElevationAt(s16 x,s16 y) { unsigned i=GridIndex(x,y);return i<400?elevations[i]:0; }
u16 MapGridGetMetatileBehaviorAt(s16 x,s16 y) { unsigned i=GridIndex(x,y);return i<400?behaviors[i]:0xFF; }
u8 FlyCreateCruiseSprite(u8 gender,u8 direction) { (void)gender;(void)direction;allocatedGfx++;return 1; }
void FlyDestroyCruiseSprite(u8 id) { if(id<64) destroyedGfx++; }
void FlySetCruiseDirection(u8 id,u8 gender,u8 direction) { (void)id;(void)gender;(void)direction; }
void SetMainCallback2(void (*callback)(void)) { mainCallback=callback; }
void CB2_LoadMap(void) {}
void WarpIntoMap(void) { warpCalls++; }
void SetCameraPanningCallback(void (*callback)(void)) { (void)callback; }
void SetCameraPanning(s16 x,s16 y) { (void)x;(void)y; }
void InstallCameraPanAheadCallback(void) {}
void BeginNormalPaletteFade(u32 mask,signed char delay,u8 from,u8 to,u16 color) {
 (void)mask;(void)delay;(void)color;
 if(gPaletteFade[7]&0x80) return; /* Native refuses an already active fade. */
 lastFadeFrom=from;lastFadeTo=to;gPaletteFade[7]|=0x80;
}
static void FillTasks(void) {
 for(unsigned i=0;i<16;i++) {
  gTasks[i].active=1;gTasks[i].data[0]=(s16)(0x4000+i);
  gTasks[i].data[1]=-123;gTasks[i].data[15]=12345;
 }
}
static unsigned PoolUnchanged(void) {
 for(unsigned i=0;i<16;i++)
  if(!gTasks[i].active || gTasks[i].data[0]!=(s16)(0x4000+i) ||
     gTasks[i].data[1]!=-123 || gTasks[i].data[15]!=12345) return 0;
 return 1;
}
void FadeInFromBlack(void) {
 fadeInCalls++;gPaletteFade[7]=0;
}
void ScriptContext2_Enable(void) {}
void ScriptContext2_Disable(void) {}
void FreezeObjectEvents(void) {}
void UnfreezeObjectEvents(void) {}
void Overworld_ResetStateAfterFly(void) { resetCalls++; }
void Overworld_PlaySpecialMapMusic(void) {}
void QL_FinishRecordingScene(void) {
 qlFinishes++;
 if(fillTasksOnSeal) { fillTasksOnSeal--;FillTasks(); }
 if(qlActive==1) {
  gSaveBlock1Ptr[0x1F50]=0x5A;gQuestRecord=0;qlActive=0;
 }
}
u8 IsWeatherNotFadingIn(void) { return 1; }
u8 CreateTask(void (*func)(u8),u8 priority) {
 taskCreates++;
 for(unsigned id=0;id<16;id++) if(!gTasks[id].active) {
  gTasks[id].func=func;gTasks[id].active=1;gTasks[id].priority=priority;
  for(unsigned i=0;i<16;i++)gTasks[id].data[i]=0;
  return (u8)id;
 }
 return 0; /* Native failure value deliberately aliases active slot zero. */
}
void DestroyTask(u8 id) { gTasks[id].active=0;taskDestroyed++; }
void NativeInitHeap(void *heap,u32 size) {
 heapCallSize=size;gHeapSize=size;
 for(unsigned i=0;i<size;i++)((u8*)heap)[i]=0;
}
void ApplyNewEncryptionKeyToAllEncryptedData(u32 key) {
 rekeyCalls++;rekeyOld=*(u32*)(save2+0xF20);rekeyNew=key;
 *(u32*)(save2+0xAF8)^=rekeyOld^key;
 *(u32*)(save1+0x290)^=rekeyOld^key;
}
static void Setup(u8 *heap) {
 gSaveBlock1Ptr=save1;gSaveBlock2Ptr=save2;freeEnabled=1;
 gHeapBasePtr=heap;gHeapSize=0x1C000;allocCursor=0x1000;
 for(unsigned i=0;i<0x1C000;i++)heap[i]=0;
 for(unsigned i=0;i<sizeof(save1);i++)save1[i]=(u8)i;
 for(unsigned i=0;i<sizeof(save2);i++)save2[i]=0;
 for(unsigned i=0;i<0xA000;i++)mockRom[i]=0;
 for(unsigned i=0;i<sizeof(gEventObjects);i++)gEventObjects[i]=0;
 for(unsigned i=0;i<400;i++) { collisions[i]=behaviors[i]=0;elevations[i]=3; }
 for(unsigned i=0;i<2;i++) {
  u32 *header=(u32*)(mockRom+0x1000+i*0x100);
  u32 *layout=(u32*)(mockRom+0x2000+i*0x100);
  header[0]=(u32)layout;header[1]=(u32)(mockRom+0x4000+i*0x100);header[3]=(u32)(mockRom+0x5000+i*0x100);
  ((u8*)header)[23]=3;layout[0]=layout[1]=20;layout[4]=(u32)(mockRom+0x7000);
 }
 oldOut=oldIn=destroyedGfx=allocatedGfx=freeCalls=heapCallSize=0;
 rekeyCalls=warpCalls=resetCalls=taskDestroyed=0;FlyStateSlot=0;
 qlFinishes=qlActive=0;
 taskCreates=fillTasksOnSeal=fadeInCalls=lastFadeFrom=lastFadeTo=0;
 for(unsigned i=0;i<16;i++) {
  gTasks[i].active=0;gTasks[i].func=0;
  for(unsigned j=0;j<16;j++)gTasks[i].data[j]=0;
 }
 testState=(struct FlightState*)(heap+0x10000);
 testState->magic=FLY_MAGIC;testState->saveCopy=heap+0x8000;
 testState->saveSize=0x3D40;testState->cruiseSprite=1;
 testState->phase=CRUISE;testState->speed=8;testState->frames=64;
 testState->route.count=1;testState->route.maps[0].group=3;
 testState->final.group=3;testState->final.x=12;testState->final.y=18;
 testState->targetIndex=255;FlyStateSlot=testState;
 struct Warp *loc=(struct Warp*)(save1+4);loc->group=3;loc->num=0;
 *(s16*)save1=12;*(s16*)(save1+2)=18;
 gFieldCamera.vx=8;gFieldCamera.vy=-8;gFieldCamera.x=8;gFieldCamera.y=8;
 gFieldCamera.callback=DummyCamera;testState->cameraCallback=DummyCamera;
 gPlayerAvatar[4]=2;gPlayerAvatar[5]=0;gPaletteFade[7]=0;
 *(u16*)(gMain+0x2C)=0;*(u16*)(gMain+0x2E)=0;mainCallback=0;
 CopyBytes(testState->saveCopy,save1,sizeof(save1));
}
__declspec(dllexport) unsigned run(unsigned long long heapAddress) {
 u8 *heap=(u8*)heapAddress;
 Setup(heap);
 FlightCamera(&gFieldCamera);
 if(gFieldCamera.vx!=8 || gFieldCamera.vy!=-8 || testState->failed) return 1;
 gFieldCamera.x=gFieldCamera.y=0;FlightCamera(&gFieldCamera);
 if(testState->failed!=2 || gFieldCamera.vx || gFieldCamera.vy) return 2;
 Setup(heap);testState->route.count=2;testState->route.maps[1].group=3;
 testState->route.maps[1].num=1;((struct Warp*)(save1+4))->num=1;
 FlightCamera(&gFieldCamera);if(testState->index) return 3;
 gFieldCamera.x=gFieldCamera.y=0;FlightCamera(&gFieldCamera);
 if(testState->index!=1 || testState->failed!=2) return 4;
 Setup(heap);*(u16*)(gMain+0x2C)=1;
 for(unsigned i=0;i<23;i++)if(CheckSkip(testState))return 5;
 if(!CheckSkip(testState))return 6;
 *(u16*)(gMain+0x2C)=0;if(CheckSkip(testState)||testState->holdA)return 7;
 Setup(heap);struct FlightState *tail=DetachForEntry(testState);
 if(!tail || !tail->detached || freeCalls!=2 || (u8*)tail<heap+0xD034) return 8;
 if(tail->saveCopy[63]!=63 || tail->saveCopy[0x3D00]!=(u8)0x3D00) return 9;
 for(unsigned i=0;i<0xD034;i++)heap[i]=0xCC;
 FlyInitHeap(heap,0x1C000);
 if(heapCallSize!=tail->heapReducedSize || State()!=tail || tail->magic!=FLY_MAGIC || tail->saveCopy[63]!=63) return 10;
 Setup(heap);testState->securityKey=0x13579BDF;
 *(u32*)(save2+0xF20)=0x2468ACE0;
 *(u32*)(save2+0xAF8)=1234u^0x2468ACE0;
 *(u32*)(testState->saveCopy+0x290)=4321u^0x13579BDF;
 testState->rng=11;testState->questRecord=12;testState->gender=1;testState->direction=5;
 FinishJourney(testState,0);
 if(rekeyCalls!=1 || rekeyOld!=0x2468ACE0 || rekeyNew!=0x13579BDF || *(u32*)(save2+0xF20)!=0x13579BDF) return 11;
 if((*(u32*)(save2+0xAF8)^0x13579BDF)!=1234u || (*(u32*)(save1+0x290)^0x13579BDF)!=4321u) return 12;
 if(gRngValue!=11 || gQuestRecord!=12 || warpCalls!=1 || resetCalls!=1 || mainCallback!=CB2_LoadMap || freeCalls!=2 || destroyedGfx!=1) return 13;
 if(State() || (u32)FlyStateSlot!=(ARRIVAL_MAGIC|0x501u) || gFieldCallback!=FieldCallbackArrival) return 14;
 FlyInitHeap(heap,0x1C000);if(heapCallSize!=0x1C000) return 15;
 FieldCallbackArrival();if(FlyStateSlot || gTasks[0].func!=TaskArrival) return 16;
 for(unsigned i=0;i<28;i++)TaskArrival(0);
 if(gTasks[0].active || ((u8*)&gSprites[2])[0x3E]&4 || gEventObjects[1]&0x20 || destroyedGfx!=2) return 17;
 Setup(heap);enabled=0;FlyTravelStart();if(oldOut!=1 || oldIn || allocatedGfx) return 18;
 Setup(heap);FlyStateSlot=0;enabled=1;sWarpDestination=(struct Warp){3,0,-1,0,220,18};FlyTravelStart();
 struct FlightState *started=State();
 if(!started || oldOut || oldIn || started->speed!=8 || gTasks[0].func!=TaskJourney) return 19;
 TaskJourney(0);if(started->phase!=TAKEOFF || allocatedGfx!=1 || oldOut || oldIn) return 20;
 for(unsigned i=0;i<28;i++)TaskJourney(0);
 if(started->phase!=CRUISE || oldOut || oldIn) return 21;
 Setup(heap);testState->freeMode=1;gFieldCamera.x=gFieldCamera.y=0;
 *(u16*)(gMain+0x2C)=0x50;FlightCamera(&gFieldCamera);
 if(gFieldCamera.vx!=4 || gFieldCamera.vy!=-4 || testState->direction!=1 || testState->failed) return 22;
 *(u16*)(gMain+0x2C)=0x11;FlightCamera(&gFieldCamera);
 if(gFieldCamera.vx!=8 || gFieldCamera.vy || testState->speed!=8 || testState->failed) return 23;
 gFieldCamera.x=8;gFieldCamera.vx=4;*(u16*)(gMain+0x2C)=0x21;FlightCamera(&gFieldCamera);
 if(gFieldCamera.vx!=4 || gFieldCamera.vy) return 24;
 gFieldCamera.x=0;FlightCamera(&gFieldCamera);if(gFieldCamera.vx!=-8) return 25;
 Setup(heap);testState->freeMode=1;gFieldCamera.x=gFieldCamera.y=0;*(s16*)save1=19;*(s16*)(save1+2)=10;
 *(u16*)(gMain+0x2C)=0x10;FlightCamera(&gFieldCamera);if(gFieldCamera.vx || gFieldCamera.vy || testState->transitionRequest) return 26;
 *(u16*)(gMain+0x2C)=0x90;FlightCamera(&gFieldCamera);if(gFieldCamera.vx || gFieldCamera.vy!=4) return 27;
 u32 *conns=(u32*)(mockRom+0x5000);conns[0]=1;conns[1]=(u32)(mockRom+0x6000);
 u8 *conn=mockRom+0x6000;conn[0]=4;conn[8]=3;conn[9]=1;
 FlightCamera(&gFieldCamera);if(gFieldCamera.vx!=4 || gFieldCamera.vy || testState->transitionRequest) return 28;
 ((u32*)(mockRom+0x2100))[4]+=4;FlightCamera(&gFieldCamera);
 if(gFieldCamera.vx || gFieldCamera.vy || !testState->transitionRequest || testState->entryWarp.group!=3 || testState->entryWarp.num!=1 || testState->entryWarp.x!=0 || testState->entryWarp.y!=10) return 29;
 TaskJourney(0);if(testState->phase!=FADE_ENTRY || testState->failed || oldOut || oldIn) return 30;
 gPaletteFade[7]=0;TaskJourney(0);tail=State();
 if(!tail || !tail->detached || tail->phase!=LOAD_ENTRY || warpCalls!=1 || sWarpDestination.num!=1 || gFieldCallback!=FieldCallbackEntry) return 31;
 unsigned before=freeCalls;if(DetachForEntry(tail)!=tail || freeCalls!=before) return 32;
 ((struct Warp*)(save1+4))->num=1;*(s16*)save1=0;*(s16*)(save1+2)=10;
 FieldCallbackEntry();TaskJourney(0);
 if(tail->phase!=CRUISE || tail->takeoffFrame!=0 || oldOut || oldIn || ((s16*)((u8*)&gSprites[1]+0x22))[0]!=68) return 33;
 Setup(heap);testState->freeMode=1;gFieldCamera.x=gFieldCamera.y=0;testState->landingRequest=1;
 FlightCamera(&gFieldCamera);if(testState->failed!=2 || testState->landingRequest || testState->final.x!=12 || testState->final.y!=18) return 34;
 Setup(heap);testState->freeMode=1;gFieldCamera.x=gFieldCamera.y=0;
 for(unsigned i=0;i<400;i++)collisions[i]=3;
 testState->landingRequest=1;FlightCamera(&gFieldCamera);
 if(testState->failed || testState->landingRequest) return 35;
 for(unsigned i=0;i<400;i++)collisions[i]=0;
 FlightCamera(&gFieldCamera);if(testState->failed) return 36; /* No later surprise landing. */
 testState->landingRequest=1;FlightCamera(&gFieldCamera);if(testState->failed!=2) return 37;
 Setup(heap);testState->freeMode=1;if(!CacheFreeMap(testState)) return 38;
 unsigned index=18*20+12;behaviors[index]=0x10;if(SafeLandingTile(testState,12,18))return 39;
 behaviors[index]=0;elevations[index]=0;if(SafeLandingTile(testState,12,18))return 40;
 elevations[index]=15;if(SafeLandingTile(testState,12,18))return 41;
 elevations[index]=3;
 u8 *events=mockRom+0x4000;events[1]=1;((u32*)(events+4))[1]=(u32)(mockRom+0x4200);
 *(s16*)(mockRom+0x4200)=12;*(s16*)(mockRom+0x4202)=18;
 if(SafeLandingTile(testState,12,18))return 42;
 events[1]=0;events[2]=1;((u32*)(events+4))[2]=(u32)(mockRom+0x4200);
 if(SafeLandingTile(testState,12,18))return 43;
 events[2]=0;events[0]=1;((u32*)(events+4))[0]=(u32)(mockRom+0x4200);
 *(s16*)(mockRom+0x4204)=12;*(s16*)(mockRom+0x4206)=18;
 if(SafeLandingTile(testState,12,18))return 44;
 events[0]=0;u8 *object=gEventObjects+36;object[0]=1;
 *(s16*)(object+0x10)=19;*(s16*)(object+0x12)=25;
 if(SafeLandingTile(testState,12,18))return 45;
 object[0]=0;if(!SafeLandingTile(testState,12,18))return 46;
 Setup(heap);testState->freeMode=1;gFieldCamera.x=gFieldCamera.y=0;*(s16*)save1=19;*(s16*)(save1+2)=10;
 CacheFreeMap(testState);conns=(u32*)(mockRom+0x5000);conns[0]=2;conns[1]=(u32)(mockRom+0x6000);
 conn=mockRom+0x6000;conn[0]=4;conn[8]=3;conn[9]=1;((u32*)(mockRom+0x2100))[1]=10;
 conn+=12;conn[0]=4;conn[8]=3;conn[9]=0;
 if(FreeBorder(testState,4,10)!=0) return 47; /* First native overlap is its bad inclusive endpoint. */
 Setup(heap);FlyStateSlot=0;enabled=0;FlyFreeStart();started=State();
 if(!started || !started->freeMode || oldOut || oldIn || gTasks[0].func!=TaskJourney) return 48;
 *(u16*)(gMain+0x2C)=1;TaskJourney(0);for(unsigned i=0;i<28;i++)TaskJourney(0);
 if(started->phase!=CRUISE || started->failed || oldOut || oldIn) return 49;
 Setup(heap);FlyStateSlot=0;freeEnabled=0;FlyFreeStart();
 if(State() || oldOut || oldIn || allocatedGfx || allocCursor!=0x1000 || gFieldCallback) return 50;
 Setup(heap);u8 *original=heap+0x22000,*current=heap+0x28000;
 CopyBytes(original,save1,sizeof(save1));CopyBytes(current,save1,sizeof(save1));
 gSaveBlock1Ptr=current;testState->sourceSaveBase=(u32)original;
 testState->questRecord=(u32)original+0x1F58;
 FinishJourney(testState,0);
 if(gQuestRecord!=(u32)current+0x1F58) return 51;
 /* The final engine loader applies only current->final, after our restore. */
 gQuestRecord+=(u32)(heap+0x30000)-(u32)current;
 if(gQuestRecord!=(u32)(heap+0x30000)+0x1F58) return 52;
 Setup(heap);gSaveBlock1Ptr=current;testState->sourceSaveBase=(u32)original;
 testState->questRecord=0;FinishJourney(testState,0);if(gQuestRecord) return 53;
 Setup(heap);gSaveBlock1Ptr=current;testState->sourceSaveBase=(u32)original;
 testState->questRecord=0x0203AD00;FinishJourney(testState,0);
 if(gQuestRecord!=0x0203AD00) return 54;
 Setup(heap);gSaveBlock1Ptr=current;testState->sourceSaveBase=(u32)original;
 testState->questRecord=(u32)original+0x3D40;FinishJourney(testState,0);
 if(gQuestRecord!=(u32)original+0x3D40) return 55;
 Setup(heap);FlyStateSlot=0;enabled=1;qlActive=1;gQuestRecord=(u32)save1+0x1F58;
 FlyTravelStart();started=State();
 if(!started || qlActive || qlFinishes!=1 || started->questRecord || started->saveCopy[0x1F50]!=0x5A) return 56;
 Setup(heap);FlyStateSlot=0;freeEnabled=1;qlActive=1;gQuestRecord=(u32)save1+0x1F58;
 FlyFreeStart();started=State();
 if(!started || qlActive || qlFinishes!=1 || started->questRecord || started->saveCopy[0x1F50]!=0x5A) return 57;
 Setup(heap);FlyStateSlot=0;freeEnabled=0;qlActive=1;FlyFreeStart();
 if(qlFinishes || qlActive!=1) return 58;
 Setup(heap);qlActive=1;testState->questRecord=12;
 unsigned oldQuestByte=testState->saveCopy[0x1F50];FinishJourney(testState,0);
 if(qlActive || qlFinishes!=1 || save1[0x1F50]!=oldQuestByte || gQuestRecord!=12) return 59;
 Setup(heap);testState->freeMode=1;qlActive=1;
 FieldCallbackEntry();if(qlActive || qlFinishes!=1) return 60;
 Setup(heap);FlyStateSlot=0;FillTasks();freeEnabled=1;
 FlyFreeStart();
 if(!PoolUnchanged() || taskCreates || taskDestroyed || State() || warpCalls ||
    freeCalls || qlFinishes || allocCursor!=0x1000 || gFieldCallback) return 61;
 Setup(heap);FlyStateSlot=0;FillTasks();enabled=1;
 sWarpDestination=(struct Warp){3,1,-1,0,4,8};FlyTravelStart();
 if(!PoolUnchanged() || taskCreates || taskDestroyed || !State() || warpCalls ||
    State()->phase!=FADE_FINAL || freeCalls || oldOut || oldIn || fadeInCalls || lastFadeFrom!=16 || lastFadeTo!=16) return 62;
 SetMainCallback2(DummyOverworld); /* Native ReturnToField epilogue after callback. */
 gFieldCamera.callback(&gFieldCamera);if(warpCalls || mainCallback!=DummyOverworld) return 67;
 gPaletteFade[7]=0;gFieldCamera.callback(&gFieldCamera);
 if(!PoolUnchanged() || State() || warpCalls!=1 || mainCallback!=CB2_LoadMap || freeCalls!=2 ||
    sWarpDestination.num!=1 || gFieldCamera.callback!=DummyCamera || gFieldCamera.vx || gFieldCamera.vy || gFieldCamera.x || gFieldCamera.y) return 68;
 Setup(heap);testState->freeMode=1;tail=DetachForEntry(testState);FillTasks();
 before=freeCalls;FieldCallbackEntry();
 if(!PoolUnchanged() || taskCreates || taskDestroyed || !State() || warpCalls ||
    State()->phase!=FADE_FINAL || freeCalls!=before || fadeInCalls || lastFadeFrom!=16 || lastFadeTo!=16) return 63;
 SetMainCallback2(DummyOverworld); /* Native CB2_LoadMap2 epilogue after callback. */
 gFieldCamera.callback(&gFieldCamera);if(warpCalls || mainCallback!=DummyOverworld) return 69;
 gPaletteFade[7]=0;gFieldCamera.callback(&gFieldCamera);
 if(!PoolUnchanged() || State() || warpCalls!=1 || mainCallback!=CB2_LoadMap || freeCalls!=before ||
    gFieldCallback!=FieldCallbackArrival || sWarpDestination.num!=0 || gFieldCamera.callback!=DummyCamera) return 70;
 FlyInitHeap(heap,0x1C000);if(heapCallSize!=0x1C000) return 64;
 Setup(heap);FlyStateSlot=(struct FlightState*)(ARRIVAL_MAGIC|1u);FillTasks();
 FieldCallbackArrival();
 if(!PoolUnchanged() || taskCreates || taskDestroyed || FlyStateSlot || gFieldCallback ||
    allocatedGfx || destroyedGfx || ((u8*)&gSprites[2])[0x3E]&4 || gEventObjects[1]&0x20) return 65;
 Setup(heap);FlyStateSlot=0;freeEnabled=1;fillTasksOnSeal=1;FlyFreeStart();
 if(!PoolUnchanged() || taskCreates || taskDestroyed || State() || warpCalls ||
    freeCalls!=2 || gFieldCallback) return 66;
 return 0;
}
'''

def main():
    source=(ROOT/'src/travel.c').read_text(encoding='utf-8')
    # Production uses a linker absolute constant for this addressless size.
    # The host DLL supplies the same numeric value directly.
    source=source.replace('s->saveSize=(unsigned)FlySaveBlock1Size;', 's->saveSize=0x3D40;')
    kernel=C.WinDLL('kernel32', use_last_error=True)
    kernel.VirtualAlloc.argtypes=[C.c_void_p,C.c_size_t,C.c_ulong,C.c_ulong]
    kernel.VirtualAlloc.restype=C.c_void_p
    kernel.VirtualFree.argtypes=[C.c_void_p,C.c_size_t,C.c_ulong]
    heap=kernel.VirtualAlloc(C.c_void_p(0x02000000),0x40000,0x3000,0x04)
    if heap!=0x02000000:
        raise OSError('Cannot allocate synthetic EWRAM at 0x02000000')
    rom=kernel.VirtualAlloc(C.c_void_p(0x08000000),0x10000,0x3000,0x04)
    if rom!=0x08000000:
        kernel.VirtualFree(C.c_void_p(heap),0,0x8000)
        raise OSError('Cannot allocate synthetic ROM at 0x08000000')
    try:
        with tempfile.TemporaryDirectory(prefix='fly-travel-host-') as temp:
            temp=Path(temp)
            (temp/'test.c').write_text(source+HARNESS,encoding='utf-8')
            subprocess.run([shutil.which('clang'),'-O2','-ffreestanding','-fno-builtin',
                            '-Wno-pointer-to-int-cast','-Wno-int-to-pointer-cast',
                            '-c',str(temp/'test.c'),'-I',str(ROOT/'src'),'-o',str(temp/'test.obj')],check=True)
            subprocess.run([shutil.which('lld-link'),'/dll','/noentry','/nodefaultlib',
                            '/out:'+str(temp/'test.dll'),str(temp/'test.obj')],check=True)
            lib=C.CDLL(str(temp/'test.dll'))
            lib.run.argtypes=[C.c_ulonglong];lib.run.restype=C.c_uint
            failed=lib.run(heap)
            if failed: raise AssertionError(f'C controller scenario {failed} failed')
            # Release the DLL before Windows TemporaryDirectory cleanup.
            kernel.FreeLibrary.argtypes=[C.c_void_p]
            kernel.FreeLibrary(C.c_void_p(lib._handle))
            del lib
        print(json.dumps({'controller_scenarios':70,'result':'PASS'}))
    finally:
        kernel.VirtualFree(C.c_void_p(heap),0,0x8000)
        kernel.VirtualFree(C.c_void_p(rom),0,0x8000)

if __name__=='__main__':main()
