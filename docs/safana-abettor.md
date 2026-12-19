# Safana: Bard — Abettor of Mask (`226`)

Optional component **226** (`cbm_safana_abettor`) converts Safana's joinable templates to a **Bard** with Bardic Wonders' **Abettor of Mask** kit (`C0ABETT`), removes her obsolete Thief *Set Snare* innate (`SPCL412`), and assigns a semantically resolved arcane spellbook compatible with Spell Revisions and vanilla spells alike.

## Scope

- **Requirements:** `BG:EE` or `EET`, with Bardic Wonders' Abettor of Mask kit (`C0ABETT` in `KIT.IDS`).
- **Patched creatures:** `SAFANA.CRE`, `SAFANA4.CRE`, `SAFANA6.CRE`, and `SAFANA7.CRE` (present variants only; missing variants log a line and skip).
- **Untouched:** The non-joinable Windspear Hills cameo `C6SAFA.CRE`.

## Conversion Rules (`We Overwrite`)

- Sets class to `BARD` (`CLASS.IDS`), kit to `C0ABETT` (`KIT.IDS`), secondary/tertiary class levels to `0`, and keeps primary level (`>= 1`).
- Sets pre-CLAB template skills matching `CGameSprite::JoinParty()` replay on first join:
  - **Lore:** `10 * level` (clamped `0..255`; kit CLAB `AP_C0BLORE` adjusts on first join).
  - **Pick Pockets:** `25 + 5 * (level - 1)` (clamped `0..255`; kit CLAB `AP_C0ABETT4` adds `+5 * level` on first join).
  - **Hide in Shadows, Detect Illusions, Set Traps, Open Locks, Move Silently, Find/Disarm Traps:** `0`.
- Removes `SPCL412` from known and memorized spells and clears previous kit CLAB grants.
- Preserves personal innates (such as `SPIN119`) and any priest spells.
- Resolves Bard spells semantically via `SPELL.IDS`, verifying each `.SPL` exists, is Wizard type (`1`), is not hidden in `HIDESPL.2DA`, and using the `.SPL` file's actual spell level (`+0x34`, levels `1..6`):
  - `WIZARD_FRIENDS`, `WIZARD_CHARM_PERSON`, `WIZARD_ARMOR`, `WIZARD_MAGIC_MISSILE`, `WIZARD_MIRROR_IMAGE`, `WIZARD_INVISIBILITY`, `WIZARD_MELF_ACID_ARROW`, `WIZARD_GLITTERDUST`, `WIZARD_HASTE`, `WIZARD_INVISIBILITY_10_FOOT`, `WIZARD_IMPROVED_INVISIBILITY`, `WIZARD_CONFUSION`, `WIZARD_BREACH`, `WIZARD_SPELL_SHIELD`.
- Rebuilds Wizard memorization slot counts (`levels 1..9`) from `CBRIWD7.2DA` when installed, or `MXSPLBRD.2DA` otherwise, and memorizes preferred defaults (`Magic Missile`, `Mirror Image`, `Haste`, `Improved Invisibility`, `Breach`, falling back to the first resolved spell of that level) up to available slots.

## Companion SoA Join-XP Catch-Up

Pair with components **189** (`AR0311.BCS` resets `BD_JOINXP` to `0` at Safana's SoA arrival) and **239** (discovers `SAFANA2.BCS` from `AR0311.BCS` and writes the SoA `125,000–1,250,000` `BD_JOINXP` ladder) so returning BG1/SoD Safana scales cleanly to the protagonist's SoA XP band.
