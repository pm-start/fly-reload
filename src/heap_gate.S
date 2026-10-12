.syntax unified
.cpu arm7tdmi
.thumb
.text
.align 2
.global NativeInitHeap
.type NativeInitHeap,%function
.thumb_func
NativeInitHeap:
    @ Exact BPRJ InitHeap prologue. FlyInitHeap calls this trampoline.
    push {lr}
    ldr r2,=0x03000A38
    str r0,[r2]
    ldr r2,=0x03000A3C
    ldr r3,=0x08002B89
    bx r3
.size NativeInitHeap,.-NativeInitHeap
.ltorg
