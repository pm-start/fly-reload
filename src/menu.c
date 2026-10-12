#include "menu.h"

typedef unsigned short u16;
typedef unsigned int u32;
typedef signed char s8;
typedef void (*Callback)(void);

/* Native struct offsets are unchanged: window IDs 12..14, actions 15..22,
 * count 23. A ninth row is the implicit Cancel entry; never write actions[8],
 * which aliases the count byte. This also keeps palette buffers unchanged. */
extern FlyMenuU8 *sPartyMenuInternal;
extern FlyMenuU8 gPartyMenu[];
extern FlyMenuU8 gPlayerParty[];
extern FlyMenuU8 gTasks[];
extern FlyMenuU8 gPaletteFade[];
extern Callback gFieldCallback;
extern Callback gFieldCallback2;
extern Callback gPostMenuFieldCallback;
extern u32 GetMonData(const void *, int, void *);
extern FlyMenuU8 ItemIsMail(u16);
extern FlyMenuU8 FlagGet(u16);
extern unsigned FlyFreeEnabled(void);
extern FlyMenuU8 SetUpFieldMove_Fly(void);
extern FlyMenuU8 MenuHelpers_IsLinkActive(void);
extern FlyMenuU8 MenuHelpers_InputBusy(void);
extern FlyMenuU8 InUnionRoom(void);
extern void PartyMenuRemoveWindow(FlyMenuU8 *);
extern void DisplayPartyMenuStdMessage(u32);
extern void DisplayPartyMenuMessage(const FlyMenuU8 *, FlyMenuU8);
extern void Task_ClosePartyMenu(FlyMenuU8);
extern void Task_ReturnToChooseMonAfterText(FlyMenuU8);
extern void Task_CancelAfterAorBPress(FlyMenuU8);
extern void ToggleFieldMoveDescriptionWindow(FlyMenuU8);
extern FlyMenuU8 Menu_GetCursorPos(void);
extern s8 Menu_ProcessInput(void);
extern s8 Menu_ProcessInputOther(void);
extern void PlaySE(u16);
extern void CB2_ReturnToField(void);
extern void FlyFreeStart(void);
extern const FlyMenuU8 gText_CantUseUntilNewBadge[];

/* Native callbacks remain native, including ordinary Fly's destination map. */
extern void CursorCB_Summary(FlyMenuU8);
extern void CursorCB_Switch(FlyMenuU8);
extern void CursorCB_Cancel1(FlyMenuU8);
extern void CursorCB_Item(FlyMenuU8);
extern void CursorCB_Give(FlyMenuU8);
extern void CursorCB_TakeItem(FlyMenuU8);
extern void CursorCB_Mail(FlyMenuU8);
extern void CursorCB_TakeMail(FlyMenuU8);
extern void CursorCB_Read(FlyMenuU8);
extern void CursorCB_Cancel2(FlyMenuU8);
extern void CursorCB_SendMon(FlyMenuU8);
extern void CursorCB_Enter(FlyMenuU8);
extern void CursorCB_NoEntry(FlyMenuU8);
extern void CursorCB_Store(FlyMenuU8);
extern void CursorCB_Register(FlyMenuU8);
extern void CursorCB_Trade1(FlyMenuU8);
extern void CursorCB_Trade2(FlyMenuU8);
extern void CursorCB_FieldMove(FlyMenuU8);

static const FlyMenuU8 sSightseeing[] = {0x25, 0x03, 0x27, 0x2E, 0xFF}; /* ゆうらん */
static const FlyMenuU8 sSightseeingDescription[] = {
    0x3D, 0x25, 0x03, 0x16, 0x00, 0x0F, 0x27, 0x2D, 0x00,
    0x14, 0x47, 0x1F, 0x0D, 0xFF /* じゆうに そらを とびます */
};
#define NATIVE_TEXT(address) ((const FlyMenuU8 *)(address))
const struct FlyPartyCursorOption FlyPartyCursorOptions[31] = {
    {NATIVE_TEXT(0x083DDDC2), CursorCB_Summary},
    {NATIVE_TEXT(0x083DDDBC), CursorCB_Switch},
    {NATIVE_TEXT(0x083DD805), CursorCB_Cancel1},
    {NATIVE_TEXT(0x083DD810), CursorCB_Item},
    {NATIVE_TEXT(0x083DD7F3), CursorCB_Give},
    {NATIVE_TEXT(0x083DD819), CursorCB_TakeItem},
    {NATIVE_TEXT(0x083DD815), CursorCB_Mail},
    {NATIVE_TEXT(0x083DDDDD), CursorCB_TakeMail},
    {NATIVE_TEXT(0x083DDDE4), CursorCB_Read},
    {NATIVE_TEXT(0x083DD805), CursorCB_Cancel2},
    {NATIVE_TEXT(0x083DDDAF), CursorCB_SendMon},
    {NATIVE_TEXT(0x083DDDB5), CursorCB_SendMon},
    {NATIVE_TEXT(0x083DDDD0), CursorCB_Enter},
    {NATIVE_TEXT(0x083DDDD6), CursorCB_NoEntry},
    {NATIVE_TEXT(0x083DD81E), CursorCB_Store},
    {NATIVE_TEXT(0x083E14EC), CursorCB_Register},
    {NATIVE_TEXT(0x083DDDEB), CursorCB_Trade1},
    {NATIVE_TEXT(0x083DDDEB), CursorCB_Trade2},
    {NATIVE_TEXT(0x08204B00), CursorCB_FieldMove},
    {NATIVE_TEXT(0x082046D8), CursorCB_FieldMove},
    {NATIVE_TEXT(0x082046F8), CursorCB_FieldMove},
    {NATIVE_TEXT(0x08204890), CursorCB_FieldMove},
    {NATIVE_TEXT(0x08204828), CursorCB_FieldMove},
    {NATIVE_TEXT(0x08204E28), CursorCB_FieldMove},
    {NATIVE_TEXT(0x08204A58), CursorCB_FieldMove},
    {NATIVE_TEXT(0x08204980), CursorCB_FieldMove},
    {NATIVE_TEXT(0x08204938), CursorCB_FieldMove},
    {NATIVE_TEXT(0x08204CE0), CursorCB_FieldMove},
    {NATIVE_TEXT(0x08204A98), CursorCB_FieldMove},
    {NATIVE_TEXT(0x08204D90), CursorCB_FieldMove},
    {sSightseeing, FlyPartyFreeCommand}
};
const FlyMenuU8 *const FlyPartyDescriptions[13] = {
    NATIVE_TEXT(0x083DE5F8), NATIVE_TEXT(0x083DE5CB),
    NATIVE_TEXT(0x083DE5D5), NATIVE_TEXT(0x083DE5ED),
    NATIVE_TEXT(0x083DE5E1), NATIVE_TEXT(0x083DE601),
    NATIVE_TEXT(0x083DE60D), NATIVE_TEXT(0x083DE644),
    NATIVE_TEXT(0x083DE622), NATIVE_TEXT(0x083DE639),
    NATIVE_TEXT(0x083DE639), NATIVE_TEXT(0x083DE62D),
    sSightseeingDescription
};

static void AppendAction(FlyMenuU8 action)
{
    FlyMenuU8 count = sPartyMenuInternal[23];
    if (count < 8)
        sPartyMenuInternal[15 + count] = action;
    if (count < 9)
        sPartyMenuInternal[23] = count + 1;
}

void FlyPartyBuildActions(void *party, FlyMenuU8 slot)
{
    static const u16 fieldMoves[12] = {
        148, 15, 19, 70, 57, 249, 127, 100, 91, 208, 135, 230
    };
    const FlyMenuU8 *mon = (const FlyMenuU8 *)party + (u32)slot * 100;
    FlyMenuU8 i, j, sightseeingAdded = 0;
    unsigned sightseeingEnabled = FlyFreeEnabled();
    sPartyMenuInternal[23] = 0;
    AppendAction(0);
    for (i = 0; i < 4; ++i) {
        /* One decrypt/read per move, instead of up to twelve. */
        u16 move = GetMonData(mon, 13 + i, 0);
        for (j = 0; j < 12; ++j) {
            if (move != fieldMoves[j])
                continue;
            AppendAction(18 + j);
            if (move == 19 && sightseeingEnabled == 1 && !sightseeingAdded) {
                AppendAction(FLY_PARTY_FREE);
                sightseeingAdded = 1;
            }
            break;
        }
    }
    if (GetMonData((const FlyMenuU8 *)party + 100, 11, 0))
        AppendAction(1);
    AppendAction(ItemIsMail(GetMonData(mon, 12, 0)) ? 6 : 3);
    AppendAction(FLY_PARTY_CANCEL);
}

FlyMenuU8 FlyPartyActionAt(FlyMenuU8 index)
{
    if (index >= sPartyMenuInternal[23] || index >= 8)
        return FLY_PARTY_CANCEL;
    return sPartyMenuInternal[15 + index];
}

static void SetTaskCallback(FlyMenuU8 taskId, FlyMenuTask callback)
{
#ifdef FLY_MENU_HOST_TEST
    extern void FlyMenuHostSetTask(FlyMenuU8, FlyMenuTask);
    FlyMenuHostSetTask(taskId, callback);
#else
    *(FlyMenuTask *)(gTasks + (u32)taskId * 40) = callback;
#endif
}

static void SetPartyExit(Callback callback)
{
#ifdef FLY_MENU_HOST_TEST
    extern void FlyMenuHostSetExit(Callback);
    FlyMenuHostSetExit(callback);
#else
    *(Callback *)gPartyMenu = callback;
#endif
}

void FlyPartyInput(FlyMenuU8 taskId)
{
    s8 input;
    FlyMenuU8 cursor, action;
    short *lastCursor = (short *)(gTasks + (u32)taskId * 40 + 8);
    if ((gPaletteFade[7] & 0x80) || MenuHelpers_InputBusy() == 1)
        return;
    input = (sPartyMenuInternal[23] <= 3)
        ? Menu_ProcessInputOther() : Menu_ProcessInput();
    cursor = Menu_GetCursorPos();
    if (*lastCursor != cursor) {
        ToggleFieldMoveDescriptionWindow(FlyPartyActionAt(cursor));
        *lastCursor = cursor;
    }
    if (input == -2)
        return;
    if (input == -1) {
        PlaySE(5);
        action = FlyPartyActionAt(sPartyMenuInternal[23] - 1);
    } else {
        if (input < 0 || (FlyMenuU8)input >= sPartyMenuInternal[23])
            return;
        action = FlyPartyActionAt((FlyMenuU8)input);
    }
    PartyMenuRemoveWindow(sPartyMenuInternal + 14);
    if (action <= FLY_PARTY_FREE)
        FlyPartyCursorOptions[action].callback(taskId);
}

void FlyPartyFreeCommand(FlyMenuU8 taskId)
{
    PlaySE(5);
    PartyMenuRemoveWindow(sPartyMenuInternal + 12);
    PartyMenuRemoveWindow(sPartyMenuInternal + 13);
    /* Recheck the positive enable flag in case a script changes it while
     * the party menu is open. Ordinary Fly remains available. */
    if (FlyFreeEnabled() != 1 || MenuHelpers_IsLinkActive() == 1 || InUnionRoom() == 1) {
        DisplayPartyMenuStdMessage(13);
        SetTaskCallback(taskId, Task_CancelAfterAorBPress);
    } else if (FlagGet(0x822) != 1) { /* Same badge as native HM Fly. */
        DisplayPartyMenuMessage(gText_CantUseUntilNewBadge, 1);
        SetTaskCallback(taskId, Task_ReturnToChooseMonAfterText);
    } else if (SetUpFieldMove_Fly() == 1) {
        gFieldCallback2 = 0;
        gPostMenuFieldCallback = 0;
        gFieldCallback = FlyFreeStart;
        SetPartyExit(CB2_ReturnToField);
        Task_ClosePartyMenu(taskId);
    } else {
        DisplayPartyMenuStdMessage(13);
        SetTaskCallback(taskId, Task_CancelAfterAorBPress);
    }
}
