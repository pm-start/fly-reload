.syntax unified
.thumb
.text
.align 2
.global OriginalOptionsBuffer
.thumb_func
OriginalOptionsBuffer:
    @ Original eight-byte prologue. None of these instructions is PC-relative.
    push {r4,r5,r6,r7,lr}
    mov r7,r8
    push {r7}
    sub sp,#0x30
    ldr r3,1f
    bx r3
.align 2
1: .word 0x08088581
