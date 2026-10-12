/* TEST ONLY: one-shot RAM callback. Never linked into the retail Fly patch.
 * JP FireRed BPRJ 1.0 entry points from CFRU-JP/BPRJ.ld.
 * Applies targeted RAM conditions, then uses the normal game save UI.
 */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;

#define MAIL ((volatile u32 *)0x0203F9C0)
#define MAIN_CALLBACK (*(volatile u32 *)0x03003134)
#define PARTY ((void *)0x020241E4)
#define PARTY_COUNT (*(volatile u8 *)0x02023F89)
#define SAVE2 (*(u8 * volatile *)0x0300504C)
#define CREATE_MON ((void (*)(void *,u16,u8,u8,u8,u32,u8,u32))0x0803D1C1)
#define SET_MON_DATA ((void (*)(void *,int,const void *))0x0803FA71)
#define GET_MON_DATA ((u32 (*)(void *,int,void *))0x0803F355)
#define FLAG_SET ((void (*)(u16))0x0806DE75)
#define FLAG_GET ((u8 (*)(u16))0x0806DEC5)

__attribute__((section(".text.entry"))) void DebugInit(void)
{
    u8 *save2;
    u16 fly = 19;
    u8 flyPP = 15;
    u16 flag;
    unsigned int i;
    /* Restore the real callback before invoking any engine function. */
    MAIN_CALLBACK = MAIL[0];
    MAIL[1] = 1;
    save2 = SAVE2;
    if ((u32)save2 < 0x02000000 || (u32)save2 > 0x0203F000) {
        MAIL[1] = 0xBAD;
        return;
    }
    for (i = 0; i < 8; ++i)
        save2[i] = 0xFF;
    save2[0] = 3; /* Japanese charmap: う */
    save2[1] = 2; /* Japanese charmap: い */
    CREATE_MON(PARTY, 25, 50, 31, 1, 0x20261012, 0, 0);
    SET_MON_DATA(PARTY, 13, &fly);  /* MON_DATA_MOVE1 */
    SET_MON_DATA(PARTY, 17, &flyPP); /* MON_DATA_PP1 */
    PARTY_COUNT = 1;
    /* Eight badges plus the party menu, exactly as requested. */
    for (flag = 0x820; flag <= 0x828; ++flag)
        FLAG_SET(flag);
    /* All 18 towns + Route 4 and 10 healing/Fly destinations.
     * No dungeon-visit, story-completion or arbitrary event flags. */
    for (flag = 0x890; flag <= 0x8A3; ++flag)
        FLAG_SET(flag);
    FLAG_SET(0x845); /* Sevii map 1 / 2 / 3 */
    FLAG_SET(0x846); /* Sevii map 4 / 5 / 6 / 7 */
    FLAG_SET(0x8FE); /* Reference-profile Yuran unlock; debug-only code. */
    MAIL[2] = GET_MON_DATA(PARTY, 11, (void *)0); /* species */
    MAIL[3] = GET_MON_DATA(PARTY, 13, (void *)0); /* move1 */
    MAIL[4] = GET_MON_DATA(PARTY, 56, (void *)0); /* level */
    MAIL[5] = GET_MON_DATA(PARTY, 57, (void *)0); /* current HP */
    MAIL[6] = PARTY_COUNT;
    MAIL[7] = save2[0] | (save2[1] << 8) | (save2[2] << 16);
    MAIL[1] = 0x464C5955; /* FLYU: initialization completed */
}

/* Read back the conditions after an ordinary reset/Continue. This callback
 * does not initialize the party, name, flags, or any persistent game data. */
void DebugInspect(void)
{
    u16 flag;
    u32 badges = 0, destinations = 0;
    u8 *save2;
    MAIN_CALLBACK = MAIL[0];
    save2 = SAVE2;
    MAIL[2] = GET_MON_DATA(PARTY, 11, (void *)0);
    MAIL[3] = GET_MON_DATA(PARTY, 13, (void *)0);
    MAIL[4] = GET_MON_DATA(PARTY, 56, (void *)0);
    MAIL[5] = GET_MON_DATA(PARTY, 57, (void *)0);
    MAIL[6] = PARTY_COUNT;
    MAIL[7] = save2[0] | (save2[1] << 8) | (save2[2] << 16);
    for (flag = 0x820; flag <= 0x827; ++flag)
        badges += FLAG_GET(flag) != 0;
    for (flag = 0x890; flag <= 0x8A3; ++flag)
        destinations += FLAG_GET(flag) != 0;
    MAIL[8] = badges;
    MAIL[9] = destinations;
    MAIL[10] = (FLAG_GET(0x845) != 0) + (FLAG_GET(0x846) != 0);
    MAIL[1] = 0x464C5955;
}
