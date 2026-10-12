# BPRJ rev0 landing / free-flight edge APIs

Read-only investigation of the original Japanese FireRed ROM, SHA256
`1e4af44b0c75cc8649bfb8649dc4ae5850bf5358bd6b9cd0bf779c99f9db1486`.
Function addresses and instruction bytes were checked against that exact ROM;
the pret/pokefirered reference and CFRU-JP BPRJ linker names only supply names
and struct semantics. No claim of DPE/CFRU compatibility is made.

## ABI

Use Thumb addresses, listed in `landing_rom_report.json`. Native map-grid
coordinates are **SaveBlock1 local x/y + 7**, not its local x/y directly.

```c
u8 MapGridGetElevationAt(s32 x, s32 y);             // 0x08058601
u8 MapGridGetCollisionAt(s32 x, s32 y);             // 0x08058681
u32 MapGridGetMetatileBehaviorAt(s16 x, s16 y);      // 0x08058835
u32 MapGridGetMetatileAttributeAt(s16 x,s16 y,u8 a); // 0x08058805
u8 MapGridGetMetatileLayerTypeAt(s16 x,s16 y);       // 0x08058849
s32 GetMapBorderIdAt(s32 x,s32 y);                  // 0x08058BF1
bool32 CanCameraMoveInDirection(s32 direction);     // 0x08058D21
bool8 CameraMove(s32 dx,s32 dy);                    // 0x08058DED
const struct MapConnection *GetIncomingConnection(u8 direction,s32 localX,s32 localY);
                                                  // 0x08058EBD
```

Map grid blocks: bits0..9 metatile ID, bits10..11 collision0..3, bits12..15
elevation. Collision requires **exact zero**, not a bit0 test. Undefined block
`0x03FF` returns collision1. Border fallback ORs0x0C00, producing collision3.
Behavior is a **9-bit** value (`attributes & 0x1FF`). Native attribute selector0
is behavior, selector1 is terrain, selector6 is layer.

Elevation0 and15 are wildcard values for traversal. The object elevation
updater retains previous elevation at15 and avoids setting zero. Final-map
landing should conservatively reject these because the reload is constructing
a new player object. Ordinary reference town/route ground is elevation3.
Layer1 is used for legitimate floor tiles: rejecting it rejects good landing
positions. Roof/wall/cliff tiles normally have collision!=0; ordinary behavior
alone cannot identify deliberately misconfigured graphics in arbitrary hacks.

## Recommended B landing check

Only attempt when **both native camera pixel phases are zero**, stopping
camera velocities first. No need to run this per frame.

1. Check current local x/y against the current validated map layout:0<=x<width
   and0<=y<height. Do not accept the padded connected grid as local map terrain.
2. MapGridGetCollisionAt(x+7,y+7)==0.
3. Whitelist normal0x00, tall grass0x02, sand0x21. Reject water, jump edges,
   forced movement, warp/interior features, and unknown values. This is a
   conservative initial policy; it excludes some legal terrain (e.g.mountain
   top0x0C) until separately supported. A blacklist is less safe for new hacks.
4. Require0<elevation<15. Never reject layer1 categorically.
5. Check header->events even if behavior is ordinary: reject any matching
   warp coordinates, object-template origin, and coordinate-script trigger.
   Conservatively including hidden templates avoids landing on an NPC that
   reappears after final load. FlagGet may relax this if desirable.
6. Reject matching active NPC current OR previous grid coordinates; skip the
   player object ID. A conservative check can ignore height entirely. If
   height-aware, native compatibility is a==b OR a==0 OR b==0.
7. If blocked, keep flying. A bounded local search may select a nearby landing
   spot, but should move the camera there before committing; snapping Save1
   while its render cache belongs to another tile causes wrong map slices.
8. Commit a final Warp(group,map,-1,x,y), then use existing saved-state
   restoration/full-map-load/landing sequence. Native `GetCollisionAtCoords`
   is unsuitable directly: it uses stale player elevation, movement ranges,
   source-tile directional rules, and camera tracking checks.

Structs checked against reference and native object-collision disassembly:

* Current map header in RAM0x02036D30; layout ptr+0, events ptr+4,
  connections ptr+12, map type+23.
* Events20bytes: object/warp/coord/bg counts at+0/+1/+2/+3; pointers at+4/+8/+12/+16.
* Object template24bytes:local ID+0, x/y signed16+4/+6; flag ID+20.
* Warp8bytes:x/y signed16+0/+2,elevation+4,warp ID+5,mapNum+6,mapGroup+7.
* Coordinate event16bytes:x/y unsigned16+0/+2,elevation+4,trigger+6,index+8,script+12.
* Active ObjectEvent36bytes:active bit0 at+0,player bit0 at+2,sprite+4,
  elevation low nibble+0xB,current x/y+0x10/+0x12,previous x/y+0x14/+0x16.
* `DoesObjectCollideWithObjectAt(ObjectEvent*,s16 x,s16 y)` Thumb0x080631C5
  implements16-object scan of both current/previous coordinates, excludes
  the input object, and calls native height-compatibility helper0x08067C1D.

## Free-flight boundary safety

Native CameraMove **does not clamp**:if GetPostCameraMoveMapBorderId returns
CONNECTION_INVALID(-1), it still adds dx/dy to SaveBlock1. Validate before
providing nonzero camera speed. CanCameraMoveInDirection only supports native
cardinal directions1=south,2=north,3=west,4=east; it does not validate the
planner's intended target or primary tileset compatibility.

Validate every decision at a metatile boundary, finish existing step before
reversing. Keep diagonal steps inside one map. On the boundary-crossing step,
set the tangent component to zero so native connection selection and the next
map coordinate agree; never attempt crossing a corner.

For requested edge, inspect the current validated connection table in order
and select the **first native matching** candidate. Records12bytes:
direction+0,signed offset+4,mapGroup+8,mapNum+9. Native GetIncomingConnection
dereferences a null header/list on unpatched BPRJ, so avoid it without own
validation. Native overlap has inclusive upper bound:we must enforce the
stricter valid range **max(0,offset)<=perp<min(srcDim,offset+dstDim)**, for both
the old and proposed perpendicular positions. Reject invalid tables, targets
outside allowed outdoor types1/2/3/6, and bounds that don't overlap. Do not
skip an earlier matching connection and then invoke native CameraMove for a
later one:the native engine will still select the earlier connection.

After crossing by a single cardinal tile, new coordinates:

* south:newX=oldX-offset,newY=0
* north:newX=oldX-offset,newY=destHeight-1
* east:newX=0,newY=oldY-offset
* west:newX=destWidth-1,newY=oldY-offset

Identical primary tileset:pointer equality permits native camera transition,
which only reloads the secondary graphics. Differing primary tileset:stop,
fade black, full load using the existing heap-protected controller lifecycle,
then resume free flight. Don't feed the native camera a crossing speed first.

Map-data sampling in report proves collision0 includes water. Conservative
landing counts:Pallet264,Viridian830,Cerulean835,Celadon1096,OneIsland81,
Route1 596,KindleRoad459 (includes conservative event exclusions). The scan
also shows valid layer1 ground and varied safe elevations;these are evidence,
not hardcoded tile/map decisions.
