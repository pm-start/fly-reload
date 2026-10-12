# Camera and map loader findings (JP BPRJ)

Read-only native ROM analysis by `/root/camera_render`, 2026-10-12. Addresses below were verified against `Pocket Monsters - FireRed (Japan).gba`, SHA-256 `1e4af44b0c75cc8649bfb8649dc4ae5850bf5358bd6b9cd0bf779c99f9db1486`, not inferred from the US address map. This document records static evidence; it is not an emulator test result.

## Camera phases and diagonal rendering

- Native `CameraUpdateNoObjectRefresh` starts at `0x0805A5AC`. The callback is called before velocities are consumed. Camera velocity fields are `+8/+12`; fractional offsets are `+16/+20`.
- Native map coordinates advance at the **start** of a 16-pixel step, while the screen finishes the remaining fractional pixels. Coordinate equality alone is not an arrival condition. Both fractional offsets must also be zero.
- The native Y reversal branch at `0x0805A604..0x0805A616` sets `r5` (delta X), not `r6` (delta Y). This matches the corresponding upstream `field_camera.c` defect. A change of velocity sign while the corresponding phase is nonzero can displace the map and redraw the wrong axis.
- Continue the previously selected X/Y velocities while either phase is nonzero. Change speed/direction, cross a border, or finish only when both offsets are zero. Pixel speeds 1/2/4/8 divide 16; arbitrary pixel speeds do not offer the same bound.
- Native diagonal movement already redraws both axes sequentially. `RedrawMapSlicesForCameraUpdate` at `0x08059FE8` independently dispatches X and Y slices. A row and column each cover all 16 metatiles, including their shared corner. No full-map redraw per frame or replacement redraw loop is required.
- `CameraMove` is `0x08058DEC`, tile-offset movement is `0x08059E74`, slice redraw is `0x08059FE8`, and background pixel-offset movement is `0x08059E90`.
- Connected transitions must align to the overlap interval before crossing a border, avoiding an invalid diagonal corner.

## Full map loader and transit state

- `MoveSaveBlocks_ResetHeap` starts at `0x0804B85C`. First 8 bytes: `f0b557464e464546`.
- Before it invokes `InitHeap`, it uses `0x02000000..0x0200D034` as raw scratch storage: SaveBlock2 `0xF24`, SaveBlock1 `0x3D40`, then PokemonStorage `0x83D0`.
- Native `InitHeap` starts at `0x08002B80`. First 8 bytes: `00b5044a1060044a`. Pointer and size globals are `0x03000A38` and `0x03000A3C`.
- At `0x0804B8DA`, `InitHeap` receives base `0x02000000`, size `0x1C000`. Hooking only InitHeap is too late to preserve allocated transit state near the heap base: the save copies have already overwritten it.
- Relocate the flight state and its snapshot to a reserved heap tail **before** the MoveSaveBlocks entry, and reduce InitHeap's size while transit is active. The tail must lie beyond `0x0200D034` and hold the combined state, SaveBlock1 snapshot, and alignment.
- Native field callback for Fly is `0x08083ED4`; it invokes `FadeInFromBlack` at `0x0807D360`. Task_UseFly calls `IsWeatherNotFadingIn` at `0x0807A1D0` before the effect starts.

## Save encryption across a full map load

- MoveSaveBlocks creates a new random key, calls native rekey at `0x0804B8FA`, then writes SaveBlock2 `+0xF20` at `0x0804B908`.
- `ApplyNewEncryptionKeyToAllEncryptedData` starts at `0x0804BD5C`; Thumb symbol is `0x0804BD5D`, argument `r0=newKey`. First 8 bytes: `30b5041c104d2868`.
- It rekeys SaveBlock1 game stats, bag, money `+0x290`, coins `+0x294`, Trainer Tower best time `+0x3D38`, and SaveBlock2 berry powder `+0xAF8`.
- The word/hword helpers read the current SaveBlock2 `+0xF20`, XOR old and requested keys, and do not assign the key field themselves.
- Before restoring a source SaveBlock1 snapshot, rekey the **live** SaveBlock1 and SaveBlock2 to the captured source key, assign live SaveBlock2 `+0xF20` to that key, then restore the source SaveBlock1. This also preserves berry powder correctly without rewinding unrelated SaveBlock2 data or the play clock.

## Tileset constraint for expanded maps

Native connected-camera transition at `0x08055124` reloads the secondary tileset and secondary palettes. It assumes connected maps share their primary tileset. A custom edge connecting different primary tilesets needs a fade and full map load; native seamless scrolling alone cannot make that edge correct.

Restoring only the source MapHeader and SaveBlock1 after loading a destination does not restore the map-view/metatile buffers. Start the revised flight from the loaded source map, or fully reload the intended intermediate map under a fade.

## Evidence files

- `camera_field_camera.c` and `camera_load_save.c`: upstream decomp reference.
- `camera_native_disasm.txt`, `camera_slice_disasm.txt`, `camera_move_disasm.txt`: native JP camera code.
- `camera_fly_disasm.txt`, `camera_heap_disasm.txt`, `camera_encryption_disasm.txt`: native JP loader/callback/rekey code.
