; Japanese FireRed BPRJ 1.0 destination-map Fly cruise.
; Hook: sFlyInFieldEffectFuncs[1]. No map headers/layouts are cached.
; Only task-local spare data[3..5] are used; no permanent EWRAM allocation.
; ARM7TDMI Thumb-1, built as a relocatable-at-build-time payload by armips.
.gba
.thumb
.create PAYLOAD_FILE, INJECTION_ADDRESS

FlyCruise:
    push {r4-r6,lr}
    mov r4,r0
    ldrh r5,[r4,0x0e]       ; spare data[3]: 0 waiting, 1..128 cruise, 129 done
    cmp r5,0
    bne CruiseActive
    ldrh r0,[r4,0x0c]       ; original landing timer
    cmp r0,4
    bne OriginalStep
    bl GetBird
    ldr r0,[r6,0x1c]       ; callback only; animation data/OAM remain engine owned
    str r0,[r4,0x10]       ; data[4..5], naturally word-aligned
    ldr r0,=FrozenBird+1
    str r0,[r6,0x1c]
    mov r0,0
    ldr r3,=SetCameraPanningCallback+1
    bl CallR3
    mov r5,1
    strh r5,[r4,0x0e]

CruiseActive:
    cmp r5,129
    beq OriginalStep
    cmp r5,128
    beq FinishCruise
    ; Piecewise linear pan: 0 -> -16 -> +16 -> 0. One integer shift,
    ; two engine stores per frame. Stay inside existing map buffer margins.
    cmp r5,32
    bhi PanMiddle
    mov r0,r5
    lsr r0,r0,1
    neg r0,r0
    b SetPan
PanMiddle:
    cmp r5,96
    bhi PanReturn
    mov r0,r5
    sub r0,64
    asr r0,r0,1
    b SetPan
PanReturn:
    mov r0,128
    sub r0,r0,r5
    lsr r0,r0,1
SetPan:
    mov r1,0
    ldr r3,=SetCameraPanning+1
    bl CallR3
    add r5,1
    strh r5,[r4,0x0e]
    ; Keep original helper (player attachment / gender sprite conversion),
    ; but prevent its landing countdown from expiring during cruise.
    mov r0,5
    strh r0,[r4,0x0c]
    b OriginalStep

FinishCruise:
    bl GetBird
    ldr r0,[r4,0x10]
    str r0,[r6,0x1c]
    mov r0,0
    mov r1,0
    ldr r3,=SetCameraPanning+1
    bl CallR3
    ldr r3,=InstallCameraPanAheadCallback+1
    bl CallR3
    mov r0,129
    strh r0,[r4,0x0e]
OriginalStep:
    mov r0,r4
    ldr r3,=OriginalFlyInWithBird+1
    bl CallR3
    pop {r4-r6}
    pop {r0}
    bx r0

GetBird:
    ldrh r0,[r4,0x0a]
    mov r1,0x44
    mul r0,r1
    ldr r6,=gSprites
    add r6,r6,r0
    bx lr
CallR3:
    bx r3
FrozenBird:
    bx lr
.pool
.close

