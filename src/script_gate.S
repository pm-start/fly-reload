.syntax unified
.cpu arm7tdmi
.thumb
.text
.align 2
.global FlyMapScriptGate
.type FlyMapScriptGate,%function
.thumb_func
FlyMapScriptGate:
    push {r0,lr}
    bl FlyTransitActive
    cmp r0,#0
    beq 1f
    add sp,#4
    pop {r1}
    movs r0,#0
    bx r1
1:
    pop {r0}
    pop {r3}
    push {r3}
    lsls r0,r0,#24
    lsrs r1,r0,#24
    ldr r0,=0x02036d30
    ldr r3,=0x08069449
    bx r3
.size FlyMapScriptGate,.-FlyMapScriptGate
.ltorg
