#ifndef FLY_OPTIONS_H
#define FLY_OPTIONS_H
/* Ordinary persistent event flag: set = vanilla Fly; clear = map flight.
 * The installer must reserve this flag in a modified ROM's event scripts. */
unsigned FlyAnimationEnabled(void);
/* Independent persistent unlock: set = free flight available; clear = hidden. */
unsigned FlyFreeEnabled(void);
unsigned FlyOptionsInput(void);
void FlyOptionsNames(void);
void FlyOptionsBuffer(unsigned char row);
void FlyOptionsCursor(unsigned short row);
#endif
