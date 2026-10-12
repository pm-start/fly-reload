#ifndef FLY_REGION_CONFIG_H
#define FLY_REGION_CONFIG_H
#include "route.h"
/* An anchor identifies the goal's connected component. Explicit entries take
 * precedence over automatic town selection. -1,-1 means the map center. */
struct FlyRegionEntry {
    FlyU8 anchorGroup, anchorNum, entryGroup, entryNum;
    FlyS16 x, y;
};
#ifndef FLY_REGION_CONFIG_INCLUDE
#define FLY_REGION_CONFIG_INCLUDE "region_config.inc"
#endif
#endif
