@ Standalone travel_profile default. The final profile links options.c instead.
.syntax unified
.cpu arm7tdmi
.thumb
.text
.align 2
.global FlyAnimationEnabled
.type FlyAnimationEnabled,%function
.thumb_func
FlyAnimationEnabled:
    movs r0,#1
    bx lr
.size FlyAnimationEnabled,.-FlyAnimationEnabled
.global FlyFreeEnabled
.type FlyFreeEnabled,%function
.thumb_func
FlyFreeEnabled:
    movs r0,#1
    bx lr
.size FlyFreeEnabled,.-FlyFreeEnabled
