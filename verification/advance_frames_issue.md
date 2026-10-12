# mGBA bridge frame-advance regression

Reproduced on the unmodified Japanese FireRed ROM in dedicated temporary mGBA instance, TCP 8766, PID 19912. The normal Pallet overworld had been reached and saved through ordinary game inputs before this check.

`mgba_advance_frames` with `{ "count": 1 }` failed to return. This reproduction does not include the flight patch.

In the installed `mcp-mgba/lua/bridge.lua`, `cmd_advance_frames` synchronously calls `advance_one()` in a loop; this build resolves `advance_one` to `emu:runFrame()`. Incoming requests are handled from a registered `frame` callback. Calling `runFrame()` from the frame callback appears to reenter the emulator and stall its script/request processing. This is an inference from the control flow and the vanilla reproduction, not a debugger-confirmed mutex diagnosis.

Use ordinary real-time playback, MCP button queues, memory reads, and screenshots instead. Do not use `mgba_advance_frames` on this build during patch validation. Test saves and snapshots remain under `%TMP%`.
