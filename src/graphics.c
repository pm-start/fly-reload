#include "graphics.h"
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
struct Sprite { u8 header[28]; void (*callback)(struct Sprite*); u8 rest[36]; };
struct SpriteSheet { const u8 *data; u16 size,tag; };
struct SpritePalette { const u16 *data; u16 tag; };
struct SpriteFrameImage { const u8 *data; u16 size,pad; };
struct SpriteTemplate {
 u16 tileTag,paletteTag;
 const u16 *oam;
 const u32 *const *anims;
 const void *images;
 const u16 *const *affineAnims;
 void (*callback)(struct Sprite*);
};
extern struct Sprite gSprites[];
extern u16 GetSpriteTileStartByTag(u16),LoadSpriteSheet(const struct SpriteSheet*);
extern u8 IndexOfSpritePaletteTag(u16),LoadSpritePalette(const struct SpritePalette*);
extern u8 CreateSprite(const struct SpriteTemplate*,signed short,signed short,u8);
extern void DestroySprite(struct Sprite*),FreeSpriteTilesByTag(u16),FreeSpritePaletteByTag(u16);
extern void RequestSpriteFrameImageCopy(u16,u16,const struct SpriteFrameImage*);
#include "flight_sprite_data.inc"

#define FLY_GFX_TAG 0x7F00
#define NO_SPRITE 64
/* A 64x64 4bpp frame occupies 64 8x8 tiles. Store only up/mid/down; the fourth
 * animation phase reuses mid, saving 32 KiB of ROM and 2 KiB of OBJ VRAM. */
static const u32 wingAnimation[]={
 (8u<<16)|0,(8u<<16)|64,(8u<<16)|128,(8u<<16)|64,0x0000FFFEu
};
static const u32 *const wingAnimations[]={wingAnimation};
static const u16 affineEnd[]={0x7FFF,0,0,0};
static const u16 *const affineAnimations[]={affineEnd};
static const u16 normalOam[]={0,0xC000,0,0};
static void CruiseSprite(struct Sprite *sprite) {
 ((u8*)sprite)[0x3E]&=(u8)~6;
}
static const struct SpriteTemplate birdTemplate={
 FLY_GFX_TAG,FLY_GFX_TAG,normalOam,wingAnimations,0,affineAnimations,CruiseSprite
};
u8 FlyCreateCruiseSprite(u8 gender,u8 direction) {
 struct SpriteSheet birdSheet={sFlightTiles[gender&1][direction&7],6144,FLY_GFX_TAG};
 struct SpritePalette birdPalette={sFlightPalette[gender&1],FLY_GFX_TAG};
 /* An expanded ROM may already own this tag. Never reuse or recolor it. */
 if(GetSpriteTileStartByTag(FLY_GFX_TAG)!=0xFFFF ||
    IndexOfSpritePaletteTag(FLY_GFX_TAG)!=255) return NO_SPRITE;
 /* JP LoadSpriteSheet returns zero on allocation failure, which is also a
  * valid tile start. The registered tag is the unambiguous success check. */
 LoadSpriteSheet(&birdSheet);
 if(GetSpriteTileStartByTag(FLY_GFX_TAG)==0xFFFF) return NO_SPRITE;
 if(LoadSpritePalette(&birdPalette)==255) {
  FreeSpriteTilesByTag(FLY_GFX_TAG); return NO_SPRITE;
 }
 u8 id=CreateSprite(&birdTemplate,120,68,0);
 if(id>=NO_SPRITE) {
  FreeSpritePaletteByTag(FLY_GFX_TAG);
  FreeSpriteTilesByTag(FLY_GFX_TAG);
  return NO_SPRITE;
 }
 ((u8*)&gSprites[id])[0x3E]&=(u8)~6;
 return id;
}
void FlySetCruiseDirection(u8 id,u8 gender,u8 direction) {
 if(id>=NO_SPRITE) return;
 u16 tile=GetSpriteTileStartByTag(FLY_GFX_TAG);
 if(tile==0xFFFF) return;
 /* Upload the selected ROM sheet during VBlank, once per turn. Wing animation
  * only changes OAM tile offsets; it never uploads graphics each frame. */
 struct SpriteFrameImage image={sFlightTiles[gender&1][direction&7],6144,0};
 RequestSpriteFrameImageCopy(0,tile,&image);
}
void FlyDestroyCruiseSprite(u8 id) {
 if(id>=NO_SPRITE) return;
 DestroySprite(&gSprites[id]);
 FreeSpriteTilesByTag(FLY_GFX_TAG);
 FreeSpritePaletteByTag(FLY_GFX_TAG);
}
