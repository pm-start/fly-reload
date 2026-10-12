#ifndef FLY_MENU_H
#define FLY_MENU_H

typedef unsigned char FlyMenuU8;
typedef void (*FlyMenuTask)(FlyMenuU8);
struct FlyPartyCursorOption {
    const FlyMenuU8 *text;
    FlyMenuTask callback;
};
/* IDs 0..29 preserve the Japanese FR cursor options. */
enum { FLY_PARTY_CANCEL = 2, FLY_PARTY_FLY = 20, FLY_PARTY_FREE = 30 };
extern const struct FlyPartyCursorOption FlyPartyCursorOptions[31];
extern const FlyMenuU8 *const FlyPartyDescriptions[13];
void FlyPartyBuildActions(void *party, FlyMenuU8 slot);
FlyMenuU8 FlyPartyActionAt(FlyMenuU8 index);
void FlyPartyInput(FlyMenuU8 taskId);
void FlyPartyFreeCommand(FlyMenuU8 taskId);
#endif
