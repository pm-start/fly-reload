.syntax unified
.cpu arm7tdmi
.thumb
.text
.align 2
.global FlyCameraUpdateGate
.type FlyCameraUpdateGate,%function
.thumb_func
FlyCameraUpdateGate:
    push {r0,lr}
    bl FlyCameraActive
    cmp r0,#0
    beq 1f
    pop {r0}
    pop {r3}
    mov lr,r3
    ldr r3,=0x0805a5ad
    bx r3
1:
    pop {r0}
    pop {r3}
    mov lr,r3
    push {r4-r7,lr}
    mov r7,r8
    push {r7}
    ldr r6,=0x03005090
    ldr r3,=0x0805a475
    bx r3
.size FlyCameraUpdateGate,.-FlyCameraUpdateGate
.ltorg
