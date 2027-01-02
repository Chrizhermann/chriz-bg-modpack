# Infinity UI++ Frame Throttle (Component 705)

Component **705** (`cbm_infinity_ui_frame_throttle`) fixes a severe per-frame FPS drop when **Infinity UI++** (`v1.17`–`v1.31+`) is combined with **EEex** on **BG:EE**, **SoD**, **BG2:EE**, **EET**, and **IWD:EE** (`2.7.3.0`).

## Character creation in Baldur's Gate

With EEex, Infinity UI++ briefly opens the portrait screen inside the gender screen's open handler. During that nested call, component 705 initializes the custom portrait list for rendering and leaves the choice to the player. Outside that call the original portrait handler still runs. Icewind Dale uses its own flow.

Tested with Infinity UI++ 1.28 and EEex 1.3.1 on BG2:EE 2.7.3.0 and EET. The first visit previously logged an error on `currentPortrait`. Picking a portrait, moving to Race & Class, going back and changing gender all completed without a Lua traceback.

## Why FPS Dropped Per Companion

When *"EEex enable PC Effects"* (`RG_RADAR_PC`) or *"EEex show NPC bar"* (`RADAR`) is enabled in Infinity UI++, hidden `0x0` menu widgets re-evaluate Lua callbacks (`rgRadarSearchSpritesPc()`, `my_screen_radar_Search_sprites()`, `rgRadarInspectSprite()`, `rgGetRadarPcOrder()`, `rgRadarUpdateHotkeySlotPosition(0)`, and `rgGetRadarEfectsArea()`) on **every rendered frame** with no throttling:

- `my_screen_radar_Search_sprites()` scans `EEex_Sprite_GetAllOfTypeStringInRange(toon, "[ANYONE]", 448|9999, false)` for every party member on every frame, reads all 39 equipment/inventory slots (`Sprite_Items`), and fetches active timed-effect names and full spell descriptions from `dialog.tlk` (`Infinity_FetchString`).
- `my_screen_radar_Inspect_sprite()` reloads `"RACE"` and `"CLASS"` IDS tables every frame with `:free()` commented out.

## What Changes (`override/M_CBMUIP.lua`)

1. **250 ms refresh pacing:** Wraps Infinity UI++'s per-frame HUD/radar update functions after `UI.MENU` loads so full effect refreshes run at 4 Hz (`250 ms`) instead of 60–144+ Hz, while invalidating immediately on party changes, hotkey toggles, swapping party order, or opening the `RADAR` NPC bar.
2. **Party-only fast path for HUD effect icons:** While only *"EEex enable PC Effects"* (`RG_RADAR_PC`) is visible and the NPC `RADAR` bar is closed, skips the range creature search and 39-slot item scans while preserving full `RG_RADAR_EFFDESC` click popups and expiration overlays.
3. **Scoped TLK cache & IDS leak fix:** Caches `dialog.tlk` lookups across radar refreshes and caches `"RACE"` / `"CLASS"` IDS handles cleanly across frames.
4. **No-op when Infinity UI++ is absent:** Exits cleanly with zero runtime overhead on Vanilla UI, Dragonspear UI++, and LeUI.

## Coexistence & Load Order

- Supports **BG:EE, SoD, BG2:EE, EET, and IWD:EE (`2.7.3.0`)** with **EEex**.
- Install anywhere after EEex (recommended late alongside `701`–`704`).
- Can also be dropped directly into an existing modded install's `override/` folder as `M_CBMUIP.lua` without reinstalling.

## Verification

- **Offline CI:** WeiDU `249.00` TPA/TP2 parse-checks, Lua `5.1` / `5.2` / LuaJIT `2.1` simulation against Infinity UI++ `v1.28`/`v1.31` HUD and radar callbacks (verifying 120 FPS area-scan/item-scan elimination, 4 Hz refresh cadence, TLK caching, zero IDS leaks, immediate party-change and NPC-bar invalidation, and clean no-op when Infinity UI++ is absent), and synthetic WeiDU install/reinstall/uninstall across `BG:EE`, `BG2:EE`, `EET`, and `IWD:EE`.
