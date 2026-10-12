.syntax unified
.cpu arm7tdmi
.thumb
.text
.align 2
.global FlyMapNamePopupGate
.type FlyMapNamePopupGate,%function
.thumb_func
FlyMapNamePopupGate:
    push {r0,lr}
    bl FlyTransitActive
    cmp r0,#0
    beq 1f
    pop {r0}
    pop {r3}
    bx r3
1:
    pop {r0}
    pop {r3}
    mov lr,r3
    @ Replay the exact BPRJ ShowMapNamePopup prologue when flight is inactive.
    push {r4-r6,lr}
    adds r6,r0,#0
    movs r0,#0x80
    lsls r0,r0,#7
    ldr r3,=0x08097b09
    bx r3
.size FlyMapNamePopupGate,.-FlyMapNamePopupGate
.ltorg
