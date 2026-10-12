.syntax unified
.cpu arm7tdmi
.thumb
.section .text
.align 2
.global FlyPartyRenderAction
.thumb_func
FlyPartyRenderAction:
    /* Native render loop: r5=row, r0=window. The absolute hook consumes r3,
     * so reconstruct its native text Y after the C call. Push eight bytes
     * to preserve the native stack alignment. */
    push {r0, r3}
    movs r0, r5
    bl FlyPartyActionAt
    movs r1, r0
    lsls r1, r1, #3
    ldr r2, =FlyPartyCursorOptions
    adds r1, r1, r2
    pop {r0, r3}
    lsls r3, r5, #4
    adds r3, r3, #2
    ldr r2, =0x0812272D
    bx r2
    .align 2
