# Spell & Buff-Expiry Audio Leveling (Component 703)

Component **703** (`cbm_spell_audio_leveling`) eliminates harsh, overdriven, and infinitely looping spell audio across **BG:EE**, **SoD**, **BG2:EE**, **EET**, and **IWD:EE** (`2.7.3.0`) without modifying third-party spell definitions.

## What Changes

1. **Silent Ground-Hazard Loops:** Replaces the hardcoded 100%-ambient looping sounds on **Grease** (`ARE_M01`, `EFF_M31B`), **Web** (`ARE_M03`, `EFF_M19`), and **Entangle** (`ARE_P01`) with silent `.wav` assets so lingering zones no longer drone continuously at full speaker volume.
2. **Normalized Cast/Deployment Projectiles:** Updates `GREASE.PRO` (`CBMGRFIR` / `CBMGRHIT`) and `WEB.PRO` (`TRA_47` / `CBMWEBHT`) plus `EFF_M31A` to play normalized, brief deployment cues without clipping.
3. **18 Leveled Overdriven Spell & Buff-Expiry Sounds:** Replaces the loudest clipping vanilla `.wav` files (`CAS_P04`, `EFF_E05`–`EFF_E07`, `EFF_M01`, `EFF_M03`, `EFF_M07`, `EFF_M11A`, `EFF_M35`, `EFF_M37`, `EFF_P02`, `EFF_P19`, `EFF_P88`, `EFF_P92`, `MISC_04A`, `MISC_06B`, `TRA_04C`, `TRA_09`) with peak-leveled `<= -6.0 dBFS` zero-clipping assets.
4. **Rest/Travel & Multi-Target Sound Coalescing (EEex, optional):** When **EEex** is installed, installs `M_CBMSND.lua` + `CBMSND.db` (`CGameEffectPlaySound::ApplyEffect` hook) to coalesce identical same-tick sound effects (multi-target hits/entangles) and collapse simultaneous buff-expiry chimes after Resting or Worldmap Travel into a single clean cue. Coexists idempotently (`CBMSND.hook.done`) when `chriz-bg-magic` is also present. Without EEex, all `.wav` and projectile improvements still install.

## Load Order

- Supports **BG:EE, SoD, BG2:EE, EET, and IWD:EE**.
- Install late alongside `701`/`702` (after EEex and `EET_end`).
