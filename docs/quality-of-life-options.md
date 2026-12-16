# In-Game Quality of Life Options (Component 708)

Adds a dedicated **Quality of Life** tab under **Options -> EEex Options** across **BG:EE, SoD, BG2:EE, EET, and IWD:EE** (`2.7.3.0`, EEex `v1.2.0` and `v1.3.1`, Lua 5.2 and LuaJIT 2.1).

All settings save to `Baldur.lua` (`[Quality of Life]`) and apply **live in-game without restarting or reinstalling**, leaving zero permanent effects in save files.

## Options

- **Out-of-Combat Movement Speed** (`Off` [default] / `+50%` / `+100%` / `+150%`):
  - Multiplies movement speed while out of combat (works alongside Free Action and existing movement bonuses, safely clamped to `40`).
  - Drops immediately when combat starts, an enemy enters sight, or a cutscene runs.
  - Detects Tweaks Anthology's `A7_WLK1` auto-haste spell and avoids double-stacking.
- **Faster Casting Out of Combat** (`Off` [default] / `On`):
  - Grants instant casting (`m_nMentalSpeed >= 10`) and aura cleansing (`m_bAuraCleansing = 1`) for party members outside combat, restoring exact prior values on combat start.
- **Speed Boost for Summons & Familiars** (`On` [default] / `Off`):
  - Extends Out-of-Combat Movement Speed to party familiars and allied summons when movement speed boost is enabled.
- **Fast Traps (~1s Find Traps)** (`On` [default] / `Off`):
  - Checks traps every 15 AI ticks (~1 second) while Find Traps is active instead of 100 ticks (~6.7 seconds), without changing Detect Illusion or passive secret-door detection. Toggling Off restores vanilla 100-tick timing immediately.
- **Unpaused Inventory** (`Off` [default] / `In Combat Only` / `Always`):
  - Controls whether opening Inventory pauses singleplayer gameplay. Inherits an existing `CZINVUCF.lua` mode if no INI preference is saved yet.
