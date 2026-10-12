/* BPRJ map-streamed flight. ON owns its cinematic; OFF remains vanilla.
 * Route planning, save snapshots, speed choice and OBJ allocation happen once.
 * A caller-verified four-byte EWRAM slot holds state or an arrival token.
 */
#include "route.h"
#include "graphics.h"
typedef signed short s16;
typedef unsigned short u16;
typedef unsigned char u8;
typedef unsigned int u32;
struct Warp { signed char group,num,id,pad; s16 x,y; };
struct Task { void (*func)(u8); u8 active,prev,next,priority; s16 data[16]; };
struct Sprite { u8 header[28]; void (*callback)(struct Sprite*); u8 rest[36]; };
struct Camera { void (*callback)(struct Camera*); u32 sprite; int vx,vy,x,y; };
enum { WAIT_SOURCE, CRUISE, FADE_FINAL, TAKEOFF, FADE_ENTRY, LOAD_ENTRY, WAIT_ENTRY };
struct FlightState {
 u32 magic;
 struct Warp final;
 struct FlyRoute route;
 u8 *saveCopy;
 unsigned saveSize,frames;
 u8 index,phase,failed,targetIndex;
 s16 targetX,targetY;
 u8 axisFirst,cruiseSprite,gender,direction;
 u8 roamer[8];
 u32 rng,questRecord,securityKey;
 void (*cameraCallback)(struct Camera*);
 u8 speed,holdA,takeoffFrame,hiddenIndex;
 u8 detached,freeMode,landingRequest,transitionRequest;
 u8 *heapBase;
 unsigned heapFullSize,heapReducedSize;
 struct Warp entryWarp;
 const u32 *freeHeader;
 u16 freeWidth,freeHeight;
 u8 freeGroup,freeNum,pad[2];
 u32 sourceSaveBase;
};
extern volatile struct FlightState *FlyStateSlot;
extern volatile struct Warp sWarpDestination;
extern u8 *gSaveBlock1Ptr,*gSaveBlock2Ptr;
extern struct Sprite gSprites[];
extern struct Task gTasks[];
extern struct Camera gFieldCamera;
extern u8 gPaletteFade[],gRoamerState[],gEventObjects[],gPlayerAvatar[],gMain[];
extern u32 gRngValue,gQuestRecord;
extern u8 *gHeapBasePtr;
extern u32 gHeapSize;
extern void (*gFieldCallback)(void);
extern const u8 FlySaveBlock1Size[];
extern void *AllocZeroed(u32);
extern void Free(void*);
extern void OriginalFieldCallbackFly(void),OriginalFlyInWithBird(struct Task*);
extern unsigned FlyAnimationEnabled(void);
extern unsigned FlyFreeEnabled(void);
extern void SetMainCallback2(void (*)(void)),CB2_LoadMap(void),WarpIntoMap(void);
extern void SetCameraPanningCallback(void (*)(void)),SetCameraPanning(s16,s16),InstallCameraPanAheadCallback(void);
extern void BeginNormalPaletteFade(u32,signed char,u8,u8,u16);
extern void FadeInFromBlack(void),ScriptContext2_Enable(void),ScriptContext2_Disable(void);
extern void FreezeObjectEvents(void),UnfreezeObjectEvents(void),Overworld_ResetStateAfterFly(void);
extern void Overworld_PlaySpecialMapMusic(void);
extern void ApplyNewEncryptionKeyToAllEncryptedData(u32);
extern void QL_FinishRecordingScene(void);
extern u8 IsWeatherNotFadingIn(void),CreateTask(void (*)(u8),u8);
extern void DestroyTask(u8),NativeInitHeap(void*,u32);
extern u8 MapGridGetCollisionAt(s16,s16),MapGridGetElevationAt(s16,s16);
extern u16 MapGridGetMetatileBehaviorAt(s16,s16);
#define FLY_MAGIC 0x464C5937u
#define ARRIVAL_MAGIC 0xA7000000u
#define NO_SPRITE 64
#define HOLD_A_FRAMES 24
static struct FlightState *State(void) {
 struct FlightState *s=(struct FlightState*)FlyStateSlot;
 u32 p=(u32)s;
 if(p<0x02000000u || p>0x0203F000u || (p&3)) return 0;
 return s->magic==FLY_MAGIC?s:0;
}
static void CopyBytes(volatile u8 *to,const volatile u8 *from,unsigned n) {
 while(n--) *to++=*from++;
}
static void CopyWarp(volatile struct Warp *to,const volatile struct Warp *from) {
 CopyBytes((volatile u8*)to,(const volatile u8*)from,sizeof(struct Warp));
}
static int Min(int a,int b) { return a<b?a:b; }
static int Max(int a,int b) { return a>b?a:b; }
static void StopCamera(void) { gFieldCamera.vx=0; gFieldCamera.vy=0; }
static void HidePlayer(void) {
 unsigned obj=gPlayerAvatar[5],sprite=gPlayerAvatar[4];
 if(obj<16) gEventObjects[obj*36+1]|=0x20;
 if(sprite<64) ((u8*)&gSprites[sprite])[0x3E]|=4;
}
static void ShowPlayer(void) {
 unsigned obj=gPlayerAvatar[5],sprite=gPlayerAvatar[4];
 if(obj<16) gEventObjects[obj*36+1]&=(u8)~0x20;
 if(sprite<64) ((u8*)&gSprites[sprite])[0x3E]&=(u8)~4;
}
static unsigned FlightTaskSlotAvailable(void) {
 for(unsigned i=0;i<16;i++) if(!gTasks[i].active) return 1;
 return 0;
}
static u8 CreateFlightTask(void (*callback)(u8)) {
 /* BPRJ native CreateTask returns 0 on exhaustion, aliasing a live task. */
 return FlightTaskSlotAvailable()?CreateTask(callback,0):16;
}
static void ResumeFieldWithoutFlight(void) {
 gFieldCallback=0;
 FadeInFromBlack(); ShowPlayer(); ScriptContext2_Disable(); UnfreezeObjectEvents();
}
static void HideObjects(void) {
 for(unsigned i=0;i<16;i++) {
  u8 *event=gEventObjects+i*36;
  if(event[0]&1) {
   event[1]|=0x20;
   if(event[4]<64) ((u8*)&gSprites[event[4]])[0x3E]|=4;
  }
 }
}
static void PositionBird(u8 id,s16 x,s16 y) {
 if(id>=NO_SPRITE) return;
 u8 *sprite=(u8*)&gSprites[id];
 *(s16*)(sprite+0x20)=x; *(s16*)(sprite+0x22)=y;
 *(s16*)(sprite+0x24)=0; *(s16*)(sprite+0x26)=0;
 sprite[0x3E]&=(u8)~6;
}
static void ReleaseCruiseSprite(struct FlightState *s) {
 FlyDestroyCruiseSprite(s->cruiseSprite); s->cruiseSprite=NO_SPRITE;
}
static void FreeState(struct FlightState *s) {
 u8 detached=s->detached;
 s->magic=0;
 if(!detached) { Free(s->saveCopy); Free(s); }
 /* Detached tail is reclaimed by final InitHeap, outside the reduced heap. */
}
unsigned FlyTransitActive(void) { return State()!=0; }
unsigned FlyCameraActive(void) {
 struct FlightState *s=State();
 return s && (s->phase==CRUISE || s->phase==FADE_FINAL || s->phase==TAKEOFF || s->phase==FADE_ENTRY);
}
/* MoveSaveBlocks writes 0xD034 scratch bytes BEFORE InitHeap. State is relocated
 * before entering the temporary loader, then protected by a reduced heap size. */
void FlyInitHeap(void *heap,u32 size) {
 struct FlightState *s=State();
 if(s && s->detached && (u8*)heap==s->heapBase && size==s->heapFullSize)
  size=s->heapReducedSize;
 NativeInitHeap(heap,size);
}
static struct FlightState *DetachForEntry(struct FlightState *s) {
 if(s->detached) return s; /* Free flight can cross several tileset boundaries. */
 u8 *base=gHeapBasePtr;
 u32 full=gHeapSize;
 unsigned reserve=(sizeof(*s)+s->saveSize+3u)&~3u;
 if((u32)base<0x02000000u || (u32)base+full>0x02040000u || full<reserve+0xE000u) return 0;
 unsigned reduced=(full-reserve)&~3u;
 struct FlightState *tail=(struct FlightState*)(base+reduced);
 /* Source is fully black and no old engine allocation is used after this. */
 CopyBytes((u8*)tail,(const u8*)s,sizeof(*s));
 tail->saveCopy=(u8*)tail+sizeof(*tail);
 CopyBytes(tail->saveCopy,s->saveCopy,s->saveSize);
 tail->detached=1; tail->heapBase=base;
 tail->heapFullSize=full; tail->heapReducedSize=reduced;
 FreeState(s);
 FlyStateSlot=tail;
 return tail;
}
static unsigned RomRange(u32 pointer,unsigned size) {
 return pointer>=0x08000000u && pointer<=0x0A000000u-size && !(pointer&3u);
}
static unsigned EventListRange(u32 pointer,unsigned size,unsigned kind) {
 unsigned alignment=kind==1?1u:3u; /* WarpEvent has only 16-bit members. */
 return pointer>=0x08000000u && pointer<=0x0A000000u-size && !(pointer&alignment);
}
static unsigned CacheFreeMap(struct FlightState *s) {
 const struct Warp *loc=(const struct Warp*)(gSaveBlock1Ptr+4);
 if(s->freeHeader && s->freeGroup==(u8)loc->group && s->freeNum==(u8)loc->num) return 1;
 const u32 *header=(const u32*)FlyMapHeader((u8)loc->group,(u8)loc->num);
 if(!header || !RomRange(header[0],28)) return 0;
 const u32 *layout=(const u32*)header[0];
 if(!layout[0] || !layout[1] || layout[0]>4096 || layout[1]>4096) return 0;
 unsigned type=((const u8*)header)[23];
 if(type<1 || type>3) return 0;
 s->freeHeader=header; s->freeWidth=(u16)layout[0]; s->freeHeight=(u16)layout[1];
 s->freeGroup=(u8)loc->group; s->freeNum=(u8)loc->num;
 s->index++;
 return 1;
}
/* A real reload respawns event objects at template coordinates. Reject both
 * their live positions and template positions, all warps and coordinate scripts.
 * Bounds and pointer checks are deliberately conservative on unfamiliar maps. */
static unsigned LandingEventsClear(struct FlightState *s,int x,int y) {
 u32 pointer=s->freeHeader[1];
 if(pointer) {
  if(!RomRange(pointer,20)) return 0;
  const u8 *events=(const u8*)pointer;
  const u32 *lists=(const u32*)(events+4);
  static const u8 strides[3]={24,8,16};
  for(unsigned kind=0;kind<3;kind++) {
   unsigned count=events[kind],stride=strides[kind];
   if(!count) continue;
   if(!EventListRange(lists[kind],count*stride,kind)) return 0;
   const u8 *event=(const u8*)lists[kind];
   unsigned offset=kind==0?4:0;
   for(unsigned i=0;i<count;i++,event+=stride)
    if(*(const s16*)(event+offset)==x && *(const s16*)(event+offset+2)==y) return 0;
  }
 }
 int gridX=x+7,gridY=y+7;
 for(unsigned i=0;i<16;i++) {
  const u8 *event=gEventObjects+i*36;
  if(i==gPlayerAvatar[5] || !(event[0]&1)) continue;
  if((*(const s16*)(event+0x10)==gridX && *(const s16*)(event+0x12)==gridY) ||
     (*(const s16*)(event+0x14)==gridX && *(const s16*)(event+0x16)==gridY)) return 0;
 }
 return 1;
}
static unsigned SafeLandingTile(struct FlightState *s,int x,int y) {
 if(x<0 || y<0 || x>=s->freeWidth || y>=s->freeHeight) return 0;
 if(MapGridGetCollisionAt((s16)(x+7),(s16)(y+7))!=0) return 0;
 unsigned behavior=MapGridGetMetatileBehaviorAt((s16)(x+7),(s16)(y+7));
 /* Ordinary floor, grass and sand only: unknown extensions, water, ledges,
  * forced movement, stairs and doors cannot be assumed safe for a foot landing. */
 if(behavior!=0 && behavior!=2 && behavior!=0x21) return 0;
 unsigned elevation=MapGridGetElevationAt((s16)(x+7),(s16)(y+7));
 if(elevation==0 || elevation>=15) return 0;
 return LandingEventsClear(s,x,y);
}
static unsigned SelectFreeLanding(struct FlightState *s,int x,int y) {
 /* At most 25 tiles, only on B. Stay in this map; never search its border filler. */
 for(int radius=0;radius<=2;radius++) {
  for(int dy=-radius;dy<=radius;dy++) for(int dx=-radius;dx<=radius;dx++) {
   if(radius && dx>-radius && dx<radius && dy>-radius && dy<radius) continue;
   int tx=x+dx,ty=y+dy;
   if(!SafeLandingTile(s,tx,ty)) continue;
   s->final=(struct Warp){(signed char)s->freeGroup,(signed char)s->freeNum,-1,0,(s16)tx,(s16)ty};
   s->failed=2;
   return 1;
  }
 }
 return 0;
}
/* Return 0 for a blocked edge, 1 for native streaming, 2 for a full tileset load.
 * Unlike native GetIncomingConnection, this cannot dereference absent headers
 * or accept the inclusive upper-overlap endpoint one tile beyond the next map. */
static unsigned FreeBorder(struct FlightState *s,int direction,int perpendicular) {
 u32 pointer=s->freeHeader[3];
 if(!RomRange(pointer,8)) return 0;
 const u32 *connections=(const u32*)pointer;
 unsigned count=connections[0];
 if(!count || count>64 || !RomRange(connections[1],count*12)) return 0;
 const u8 *connection=(const u8*)connections[1];
 for(unsigned i=0;i<count;i++,connection+=12) {
  if(connection[0]!=direction) continue;
  int offset=*(const int*)(connection+4);
  if(offset<-4096 || offset>4096) return 0;
  const u32 *next=(const u32*)FlyMapHeader(connection[8],connection[9]);
  if(!next || !RomRange(next[0],28)) return 0;
  const u32 *layout=(const u32*)next[0];
  if(!layout[0] || !layout[1] || layout[0]>4096 || layout[1]>4096) return 0;
  int dimension=(int)layout[direction<3?0:1];
  int sourceDimension=direction<3?s->freeWidth:s->freeHeight;
  int lower=Max(0,offset),upper=Min(sourceDimension,offset+dimension);
  if(perpendicular<lower || perpendicular>upper) continue;
  /* Native selects the FIRST inclusive overlap. Do not skip its invalid upper
   * endpoint then let native silently choose it instead of our later match. */
  int mapped=perpendicular-offset;
  if(mapped<0 || mapped>=dimension || ((const u8*)next)[23]<1 || ((const u8*)next)[23]>3) return 0;
  const u32 *currentLayout=(const u32*)s->freeHeader[0];
  if(currentLayout[4]==layout[4]) return 1;
  int x=direction<3?mapped:direction==4?0:(int)layout[0]-1;
  int y=direction<3?(direction==1?0:(int)layout[1]-1):mapped;
  s->entryWarp=(struct Warp){(signed char)connection[8],(signed char)connection[9],-1,0,(s16)x,(s16)y};
  s->transitionRequest=1;
  return 2;
 }
 return 0;
}
static void FreeFlightCamera(struct FlightState *s,struct Camera *camera) {
 unsigned oldMapIndex=s->index;
 if(!CacheFreeMap(s)) return;
 if(s->index!=oldMapIndex) QL_FinishRecordingScene();
 int x=*(s16*)gSaveBlock1Ptr,y=*(s16*)(gSaveBlock1Ptr+2);
 if(x<0 || y<0 || x>=s->freeWidth || y>=s->freeHeight) return;
 if(s->landingRequest) {
  s->landingRequest=0;
  if(SelectFreeLanding(s,x,y)) return;
 }
 u16 held=*(volatile u16*)(gMain+0x2C);
 int dx=((held&0x10)!=0)-((held&0x20)!=0);
 int dy=((held&0x80)!=0)-((held&0x40)!=0);
 int outsideX=x+dx<0 || x+dx>=s->freeWidth;
 int outsideY=y+dy<0 || y+dy>=s->freeHeight;
 if(outsideX && outsideY) return; /* No diagonal crossing of map corners. */
 if(outsideX) {
  unsigned crossing=FreeBorder(s,dx<0?3:4,y);
  if(crossing==2) return;
  if(!crossing) dx=0;
  else dy=0; /* Native connection selection uses the old perpendicular coordinate. */
 } else if(outsideY) {
  unsigned crossing=FreeBorder(s,dy<0?2:1,x);
  if(crossing==2) return;
  if(!crossing) dy=0;
  else dx=0;
 }
 unsigned speed=(held&1u)?8:4;
 s->speed=(u8)speed;
 camera->vx=dx*(int)speed; camera->vy=dy*(int)speed;
 if(dx || dy) {
  u8 direction=dy<0?(dx<0?7:dx>0?1:0):dy>0?(dx<0?5:dx>0?3:4):dx>0?2:6;
  if(direction!=s->direction) {
   s->direction=direction;
   FlySetCruiseDirection(s->cruiseSprite,s->gender,direction);
  }
 }
}
/* Wait for BOTH axes to finish their 16-pixel step before turning/changing map.
 * Native Save1 positions advance at step start. Reversing earlier exposes the
 * native Y-reversal bug and leaves missing map slices at connected borders. */
static void FlightCamera(struct Camera *camera) {
 struct FlightState *s=State();
 int oldVx=camera->vx,oldVy=camera->vy;
 camera->vx=0; camera->vy=0;
 if(!s || s->phase!=CRUISE || s->failed) return;
 if(camera->x || camera->y) { camera->vx=oldVx; camera->vy=oldVy; return; }
 if(s->freeMode) { FreeFlightCamera(s,camera); return; }
 const struct Warp *loc=(const struct Warp*)(gSaveBlock1Ptr+4);
 const struct FlyRouteStep *cur=&s->route.maps[s->index];
 if((u8)loc->group!=cur->group || (u8)loc->num!=cur->num) {
  if(s->index+1<s->route.count) {
   const struct FlyRouteStep *next=&s->route.maps[s->index+1];
   if((u8)loc->group==next->group && (u8)loc->num==next->num) {
    s->index++; cur=next; QL_FinishRecordingScene();
   }
   else { s->failed=1; return; }
  } else { s->failed=1; return; }
 }
 if(s->route.disconnected) { s->failed=1; return; }
 int x=*(s16*)gSaveBlock1Ptr,y=*(s16*)(gSaveBlock1Ptr+2);
 if(s->targetIndex!=s->index) {
  int tx,ty;
  s->axisFirst=0;
  if(s->index+1==s->route.count) { tx=s->final.x; ty=s->final.y; }
  else {
   const struct FlyRouteStep *next=&s->route.maps[s->index+1];
   const u32 *h=(const u32*)FlyMapHeader(cur->group,cur->num);
   const u32 *nh=(const u32*)FlyMapHeader(next->group,next->num);
   if(!h || !nh || !h[0] || !nh[0]) { s->failed=1; return; }
   const u32 *a=(const u32*)h[0],*b=(const u32*)nh[0];
   int lo,hi;
   if(next->direction==1 || next->direction==2) {
    lo=Max(0,next->offset); hi=Min((int)a[0],next->offset+(int)b[0])-1;
    if(hi<lo) { s->failed=1; return; }
    tx=(lo+hi)/2; ty=next->direction==1?(int)a[1]:-1;
   } else {
    lo=Max(0,next->offset); hi=Min((int)a[1],next->offset+(int)b[1])-1;
    if(hi<lo) { s->failed=1; return; }
    ty=(lo+hi)/2; tx=next->direction==4?(int)a[0]:-1;
    s->axisFirst=1;
   }
  }
  s->targetX=(s16)tx; s->targetY=(s16)ty; s->targetIndex=s->index;
 }
 int tx=s->targetX,ty=s->targetY;
 if(x<tx) camera->vx=s->speed; else if(x>tx) camera->vx=-s->speed;
 if(y<ty) camera->vy=s->speed; else if(y>ty) camera->vy=-s->speed;
 /* Align connection overlap before crossing. Never cross a map corner. */
 if(s->index+1<s->route.count) {
  if(s->axisFirst) {
   if(y!=ty && (tx-x==1 || x-tx==1)) camera->vx=0;
  } else if(x!=tx && (ty-y==1 || y-ty==1)) camera->vy=0;
 }
 if(camera->vx || camera->vy) {
  u8 direction=camera->vy<0?(camera->vx<0?7:camera->vx>0?1:0):
   camera->vy>0?(camera->vx<0?5:camera->vx>0?3:4):camera->vx>0?2:6;
  if(direction!=s->direction) {
   s->direction=direction;
   FlySetCruiseDirection(s->cruiseSprite,s->gender,direction);
  }
 } else if(s->index+1==s->route.count && s->frames>=32) s->failed=2;
}
static void TaskJourney(u8 taskId);
static void FieldCallbackArrival(void);
static void FieldCallbackEntry(void);
static void BeginTakeoff(struct FlightState *s) {
 s->cameraCallback=gFieldCamera.callback;
 SetCameraPanningCallback(0); SetCameraPanning(0,0);
 gFieldCamera.callback=FlightCamera; gFieldCamera.x=0; gFieldCamera.y=0;
 s->cruiseSprite=FlyCreateCruiseSprite(s->gender,s->direction);
 HideObjects();
 s->hiddenIndex=s->index; s->takeoffFrame=0;
 PositionBird(s->cruiseSprite,120,96); s->phase=TAKEOFF;
}
static void BeginFinalFade(struct FlightState *s) {
 StopCamera(); BeginNormalPaletteFade(0xFFFFFFFFu,0,0,16,0); s->phase=FADE_FINAL;
}
static void FinishJourney(struct FlightState *s,u8 taskId) {
 u32 arrival=ARRIVAL_MAGIC | (u32)s->gender | ((u32)s->direction<<8);
 StopCamera(); gFieldCamera.callback=s->cameraCallback;
 SetCameraPanning(0,0); InstallCameraPanAheadCallback();
 ReleaseCruiseSprite(s);
 /* Seal any temporary scene coherently BEFORE replacing its Save1 data. */
 QL_FinishRecordingScene();
 /* Temporary map loading rotates the Save2 security key. Convert all LIVE
  * encrypted fields (including Save2 Berry Powder) back to the saved key before
  * restoring old Save1 ciphertext. This retains clock and options in Save2. */
 if(*(u32*)(gSaveBlock2Ptr+0xF20)!=s->securityKey) {
  ApplyNewEncryptionKeyToAllEncryptedData(s->securityKey);
  *(u32*)(gSaveBlock2Ptr+0xF20)=s->securityKey;
 }
 CopyBytes(gSaveBlock1Ptr,s->saveCopy,s->saveSize);
 CopyWarp(&sWarpDestination,&s->final);
 gRngValue=s->rng;
 /* QL_AddASLROffset adjusts this Save1-resident pointer during every real map
  * load. Restore its source-relative offset at the CURRENT Save1 base so the
  * final native relocation adds exactly its own current-to-final delta. */
 u32 quest=s->questRecord;
 if(s->sourceSaveBase && quest>=s->sourceSaveBase && quest-s->sourceSaveBase<s->saveSize)
  quest=(u32)gSaveBlock1Ptr+(quest-s->sourceSaveBase);
 gQuestRecord=quest;
 CopyBytes(gRoamerState,s->roamer,8);
 FreeState(s); FlyStateSlot=(struct FlightState*)arrival;
 if(taskId<16) DestroyTask(taskId);
 Overworld_ResetStateAfterFly(); WarpIntoMap();
 gFieldCallback=FieldCallbackArrival; SetMainCallback2(CB2_LoadMap);
}
static void DeferredJourneyFinish(struct Camera *camera) {
 camera->vx=camera->vy=camera->x=camera->y=0;
 struct FlightState *s=State();
 if(s && !(gPaletteFade[7]&0x80)) FinishJourney(s,16);
}
static void QueueJourneyFinish(struct FlightState *s) {
 /* Loader/ReturnToField epilogues overwrite callback2 AFTER field callbacks.
  * A task-free camera callback runs only on the subsequent Overworld frame.
  * Preserve black until then; do not flash a temporary entry map into view. */
 StopCamera(); gFieldCamera.x=gFieldCamera.y=0;
 SetCameraPanningCallback(0); SetCameraPanning(0,0);
 s->phase=FADE_FINAL;
 gFieldCamera.callback=DeferredJourneyFinish;
 BeginNormalPaletteFade(0xFFFFFFFFu,0,16,16,0);
}
static void LoadEntry(struct FlightState *s,u8 taskId) {
 StopCamera(); ReleaseCruiseSprite(s);
 struct FlightState *tail=DetachForEntry(s);
 if(!tail) { FinishJourney(s,taskId); return; }
 tail->phase=LOAD_ENTRY;
 struct Warp entry=tail->freeMode?tail->entryWarp:(struct Warp){(signed char)tail->route.maps[0].group,(signed char)tail->route.maps[0].num,-1,0,tail->route.entryX,tail->route.entryY};
 CopyWarp(&sWarpDestination,&entry);
 DestroyTask(taskId); WarpIntoMap();
 gFieldCallback=FieldCallbackEntry; SetMainCallback2(CB2_LoadMap);
}
static int CheckSkip(struct FlightState *s) {
 if(*(volatile u16*)(gMain+0x2C)&1u) {
  if(s->holdA<HOLD_A_FRAMES) s->holdA++;
 } else s->holdA=0;
 return s->holdA==HOLD_A_FRAMES;
}
static void TaskJourney(u8 taskId) {
 struct FlightState *s=State();
 if(!s) { DestroyTask(taskId); ScriptContext2_Disable(); UnfreezeObjectEvents(); ShowPlayer(); return; }
 if(s->phase==WAIT_SOURCE || s->phase==WAIT_ENTRY) {
  if(!IsWeatherNotFadingIn() || (gPaletteFade[7]&0x80)) return;
  if(!s->freeMode && CheckSkip(s)) { BeginFinalFade(s); return; }
  if(s->phase==WAIT_SOURCE && s->route.preEntryFade) {
   BeginNormalPaletteFade(0xFFFFFFFFu,0,0,16,0); s->phase=FADE_ENTRY;
  } else {
   unsigned resumedFree=s->freeMode && s->phase==WAIT_ENTRY;
   BeginTakeoff(s);
   if(resumedFree) { PositionBird(s->cruiseSprite,120,68); s->phase=CRUISE; }
  }
  return;
 }
 if(s->phase==FADE_ENTRY) {
  if(!s->freeMode && CheckSkip(s)) { s->phase=FADE_FINAL; return; }
  if(!(gPaletteFade[7]&0x80)) LoadEntry(s,taskId);
  return;
 }
 if(s->phase==TAKEOFF) {
  if(!s->freeMode && CheckSkip(s)) { BeginFinalFade(s); return; }
  unsigned frame=++s->takeoffFrame;
  PositionBird(s->cruiseSprite,120,(s16)(96-frame));
  if(frame>=28) { s->phase=CRUISE; s->frames=0; }
  return;
 }
 if(s->phase==CRUISE) {
  s->frames++;
  if(s->hiddenIndex!=s->index) { FreezeObjectEvents(); HideObjects(); s->hiddenIndex=s->index; }
  HidePlayer();
  if(s->freeMode) {
   if(*(volatile u16*)(gMain+0x2E)&2u) s->landingRequest=1;
   if(s->transitionRequest) {
    s->transitionRequest=0; StopCamera();
    BeginNormalPaletteFade(0xFFFFFFFFu,0,0,16,0); s->phase=FADE_ENTRY;
   } else if(s->failed) BeginFinalFade(s);
  } else {
   if(s->frames>36000) s->failed=1;
   if(CheckSkip(s) || s->failed) BeginFinalFade(s);
  }
 } else if(s->phase==FADE_FINAL && !(gPaletteFade[7]&0x80)) FinishJourney(s,taskId);
}
static void FieldCallbackEntry(void) {
 struct FlightState *s=State(); gFieldCallback=0;
 if(!s) { FadeInFromBlack(); ScriptContext2_Disable(); UnfreezeObjectEvents(); return; }
 QL_FinishRecordingScene();
 s->index=0; s->targetIndex=255; s->failed=0; s->phase=WAIT_ENTRY;
 if(s->freeMode) { s->freeHeader=0; s->landingRequest=0; s->transitionRequest=0; }
 s->cameraCallback=gFieldCamera.callback;
 Overworld_PlaySpecialMapMusic();
 HideObjects(); ScriptContext2_Enable(); FreezeObjectEvents();
 if(CreateFlightTask(TaskJourney)>=16) QueueJourneyFinish(s);
 else FadeInFromBlack();
}
static void TaskArrival(u8 taskId) {
 struct Task *task=&gTasks[taskId];
 HidePlayer();
 if(!task->data[0]) {
  if(!IsWeatherNotFadingIn() || (gPaletteFade[7]&0x80)) return;
  task->data[1]=FlyCreateCruiseSprite((u8)task->data[2],(u8)task->data[3]);
  task->data[0]=1;
 }
 unsigned frame=(unsigned)(u16)task->data[4]+1;
 task->data[4]=(s16)frame;
 PositionBird((u8)task->data[1],120,(s16)(68+frame));
 if(frame>=28) {
  FlyDestroyCruiseSprite((u8)task->data[1]); ShowPlayer();
  ScriptContext2_Disable(); UnfreezeObjectEvents(); DestroyTask(taskId);
 }
}
static void FieldCallbackArrival(void) {
 u32 token=(u32)FlyStateSlot; FlyStateSlot=0; gFieldCallback=0;
 Overworld_PlaySpecialMapMusic();
 HidePlayer(); ScriptContext2_Enable(); FreezeObjectEvents(); FadeInFromBlack();
 u8 id=CreateFlightTask(TaskArrival);
 if(id>=16) {
  /* No landing task/sprite was allocated; never touch another task's data. */
  ShowPlayer(); ScriptContext2_Disable(); UnfreezeObjectEvents(); return;
 }
 gTasks[id].data[1]=NO_SPRITE;
 gTasks[id].data[2]=(s16)(token&1u); gTasks[id].data[3]=(s16)((token>>8)&7u);
}
void FlyTravelStart(void) {
 if(!FlyAnimationEnabled()) { OriginalFieldCallbackFly(); return; }
 struct FlightState *old=State();
 if(old) { ReleaseCruiseSprite(old); FreeState(old); }
 FlyStateSlot=0;
 struct FlightState *s=AllocZeroed(sizeof(*s));
 if(!s) { OriginalFieldCallbackFly(); return; }
 s->cruiseSprite=NO_SPRITE; s->gender=gSaveBlock2Ptr[8]&1u; s->direction=0;
 const struct Warp *loc=(const struct Warp*)(gSaveBlock1Ptr+4);
 CopyWarp(&s->final,&sWarpDestination);
 FlyPlanRoute(&s->route,(u8)loc->group,(u8)loc->num,(u8)s->final.group,(u8)s->final.num);
 s->saveSize=(unsigned)FlySaveBlock1Size;
 if(s->saveSize>=8 && s->saveSize<=0x8000) s->saveCopy=AllocZeroed(s->saveSize);
 if(!s->saveCopy) { Free(s); OriginalFieldCallbackFly(); return; }
 /* Locked field controls do not stop RunQuestLogCB. Finish normal recording
  * once before snapshotting so the cinematic cannot advance its action buffer. */
 QL_FinishRecordingScene();
 CopyBytes(s->saveCopy,gSaveBlock1Ptr,s->saveSize);
 s->rng=gRngValue; s->questRecord=gQuestRecord; CopyBytes(s->roamer,gRoamerState,8);
 s->sourceSaveBase=(u32)gSaveBlock1Ptr;
 s->securityKey=*(u32*)(gSaveBlock2Ptr+0xF20);
 s->targetIndex=255; s->hiddenIndex=255;
 u32 distance=s->route.distanceTiles;
 if(s->route.count==1) {
  int dx=(int)s->final.x-*(s16*)gSaveBlock1Ptr;
  int dy=(int)s->final.y-*(s16*)(gSaveBlock1Ptr+2);
  distance=(u32)(dx<0?-dx:dx)+(u32)(dy<0?-dy:dy);
 }
 s->speed=distance<48?2:distance<160?4:8;
 s->phase=WAIT_SOURCE; s->magic=FLY_MAGIC; FlyStateSlot=s;
 s->cameraCallback=gFieldCamera.callback; gFieldCallback=0;
 ScriptContext2_Enable(); FreezeObjectEvents();
 if(CreateFlightTask(TaskJourney)>=16) QueueJourneyFinish(s);
 else FadeInFromBlack();
}
/* Contract: install as gFieldCallback while returning from the party menu.
 * It runs after ReturnToField reset its heap; it is independent of Fly ON/OFF. */
void FlyFreeStart(void) {
 gFieldCallback=0;
 if(!FlyFreeEnabled()) {
  ResumeFieldWithoutFlight(); return;
 }
 if(State()) return;
 FlyStateSlot=0;
 if(!FlightTaskSlotAvailable()) { ResumeFieldWithoutFlight(); return; }
 struct FlightState *s=AllocZeroed(sizeof(*s));
 if(!s) { FadeInFromBlack(); ScriptContext2_Disable(); UnfreezeObjectEvents(); return; }
 s->freeMode=1; s->cruiseSprite=NO_SPRITE;
 if(!CacheFreeMap(s)) {
  Free(s); FadeInFromBlack(); ScriptContext2_Disable(); UnfreezeObjectEvents(); return;
 }
 const struct Warp *loc=(const struct Warp*)(gSaveBlock1Ptr+4);
 s->final=(struct Warp){loc->group,loc->num,-1,0,*(s16*)gSaveBlock1Ptr,*(s16*)(gSaveBlock1Ptr+2)};
 s->saveSize=(unsigned)FlySaveBlock1Size;
 if(s->saveSize>=8 && s->saveSize<=0x8000) s->saveCopy=AllocZeroed(s->saveSize);
 if(!s->saveCopy) { Free(s); FadeInFromBlack(); ScriptContext2_Disable(); UnfreezeObjectEvents(); return; }
 QL_FinishRecordingScene();
 CopyBytes(s->saveCopy,gSaveBlock1Ptr,s->saveSize);
 s->rng=gRngValue; s->questRecord=gQuestRecord; CopyBytes(s->roamer,gRoamerState,8);
 s->sourceSaveBase=(u32)gSaveBlock1Ptr;
 s->securityKey=*(u32*)(gSaveBlock2Ptr+0xF20);
 s->gender=gSaveBlock2Ptr[8]&1u; s->speed=4; s->hiddenIndex=255;
 s->cameraCallback=gFieldCamera.callback;
 s->phase=WAIT_SOURCE; s->magic=FLY_MAGIC; FlyStateSlot=s;
 ScriptContext2_Enable(); FreezeObjectEvents();
 if(CreateFlightTask(TaskJourney)>=16) {
  FreeState(s); FlyStateSlot=0; ResumeFieldWithoutFlight();
 } else FadeInFromBlack();
}
/* Compatibility exports: new ON flow never enters native Fly field effects. */
void FlyBeginCameraTravel(void) { CB2_LoadMap(); }
void FlyTravelCruise(struct Task *task) { OriginalFlyInWithBird(task); }








