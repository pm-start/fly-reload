#ifndef FLY_GRAPHICS_H
#define FLY_GRAPHICS_H
/* Dedicated ordinary OBJ: no affine matrix, shared palette, or RAM buffer. */
unsigned char FlyCreateCruiseSprite(unsigned char gender,unsigned char direction);
void FlySetCruiseDirection(unsigned char spriteId,unsigned char gender,unsigned char direction);
void FlyDestroyCruiseSprite(unsigned char spriteId);
#endif
