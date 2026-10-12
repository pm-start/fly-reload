#ifndef FLY_ROUTE_H
#define FLY_ROUTE_H
typedef unsigned char FlyU8;
typedef unsigned short FlyU16;
typedef unsigned int FlyU32;
typedef int FlyS32;
typedef short FlyS16;
#define FLY_ROUTE_MAX 64
#define FLY_ROUTE_CAP_EXCEEDED 1
#define FLY_ROUTE_BAD_CONFIG 2
#define FLY_ROUTE_AUTO_ENTRY 4
#define FLY_ROUTE_CONFIG_ENTRY 8
struct FlyRouteStep { FlyU8 group, num, direction, reserved; FlyS32 offset; };
struct FlyRoute {
    FlyU8 count, disconnected, preEntryFade, flags;
    FlyU32 distanceTiles;
    FlyS16 entryX, entryY;
    struct FlyRouteStep maps[FLY_ROUTE_MAX];
};
/* Connected routes include source and goal. Foreign routes start at the entry
 * and set preEntryFade. Disconnected fallback contains only source and goal.
 * Bounds: 256 discovered maps, 32 connections/map, 64 route steps. */
unsigned FlyPlanRoute(struct FlyRoute *, FlyU8, FlyU8, FlyU8, FlyU8);
const void *FlyMapHeader(FlyU8, FlyU8);
#endif
