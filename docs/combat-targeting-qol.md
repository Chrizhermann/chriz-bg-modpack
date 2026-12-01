# Combat & Targeting Quality of Life (Component 704)

Component **704** (`cbm_combat_targeting_qol`) brings three EEex engine quality-of-life upgrades across **BG:EE**, **SoD**, **BG2:EE**, **EET**, and **IWD:EE** (`2.7.3.0`):

## What Changes

1. **Ranged & Summoned Weapon Depletion Safety + Quick Weapon Target Retention (`M_CBMRNG.lua`, `CBMRNG.db`):**
   - When a party member's conjured ranged weapon (e.g., *Melf's Minute Meteors*, *Energy Blades*), thrown stack, or quiver stack runs out of charges or expires mid-fight, switches to another equipped compatible quiver or thrown weapon if available.
   - If no ranged option remains, equips a melee weapon instead of bare fists (`SLOT_FIST`) and halts the active `Attack` order so ranged characters hold position instead of charging into melee.
   - Switching weapons manually via an actionbar Quick Weapon slot while attacking preserves the active attack target.
2. **Interrupted Item Windup Personal-Round Refund (`M_CBMUSE.lua`, `CBMUSE.db`):**
   - Wands, scrolls, potions, and usable items mark the 6-second personal round cooldown (`m_castCounter = 0`) at windup start before delivery occurs.
   - If the windup is cancelled or interrupted before projectile/effect delivery (`UseItem` / `UseItemPoint`), refunds `m_castCounter = -1` cleanly while keeping pre-existing cooldowns untouched.
3. **4:3 Isometric Cone Hit Geometry & Smooth Cone AoE Templates (`M_CBMCON.lua`, `CBMCON.db`):**
   - Aligns both `CProjectileArea::AreaEffect` cone/reflex hit checks and `CInfinity::RenderAOE` targeting overlays in true `4:3` isometric ground space anchored on the caster.
   - Renders continuous cursor-aimed overlays with `2°` arc steps (`DrawEllipseArc`) and applies a `24 px` close-range forward grace window so targets directly in front of the caster are not skipped by a zero-width cone tip.

## Coexistence & Load Order

- Supports **BG:EE, SoD, BG2:EE, EET, and IWD:EE (`2.7.3.0`)** with **EEex**.
- Idempotent alongside `chriz-bg-magic` (shared `CBMRNG`, `CBMUSE`, and `CBMCON` module names and `.hook.done` guards).
- Install late alongside `701`–`703` (after EEex and `EET_end`).

## Verification

- **Live `IWD:EE 2.7.3.0 + EEex v1.3.1` (`Icewind.exe`, quiet lab, `10/10` passed, `0.0` audio peak, zero crash dumps):** confirmed all 3 hooks active (`CBMRNG`, `CBMUSE`, `CBMCON`), *Melf's Minute Meteors* last-charge depletion & mid-attack expiry auto-equipping melee instead of bare fists and halting `Attack`, two-quiver sequential exhaustion holding position, manual Quick Weapon switch preserving the active target, interrupted `UseItem` / `UseItemPoint` windup refunding `m_castCounter` while keeping pre-existing cooldowns, `4:3` ground-space South *Cone of Cold* hit/miss angles, and `24 px` point-blank forward grace while sparing behind-caster targets.
- **Live `BG2:EE 2.7.3.0 + EEex v1.3.1`:** shared `CBMRNG`/`CBMUSE`/`CBMCON` hook logic previously verified live across 10/10 Engine-QoL checks in `chriz-bg-magic`.
- **Offline CI:** WeiDU `249.00` TP2/TPA parse-checks, `2.7.3.0` executable pattern uniqueness checks across `BG:EE`, `BG2:EE`, and `IWD:EE`, Lua `5.2` / LuaJIT `2.1` unit checks, synthetic WeiDU install/uninstall across all 4 engines with and without EEex, and deterministic archive builds (`tools/build_release.py`).
