# Generic artwork for unidentified items

Component **630** (`cbm_unidentified_appearance`, marker `CBMID.MRK`) has
been available since v0.2.0-alpha.8. The physical item groups below ship in v0.2.0-alpha.42.

## What it does

An unknown mace looks like a plain mace. An unknown belt looks like a plain
belt, whether cursed or ordinary. Identifying one copy reveals its own artwork
and leaves every other copy alone. Chain mail, plate, leather and mage robes
have separate pictures even though all are armor.

The component replaces inventory, ground and item-description artwork at display
time. Native inventory/dragging/quick-item paths and the engine's item-to-Lua
conversion are covered; no `UI.menu` replacement is installed. The default EET UI
is the acceptance target. UIs using the same engine item fields may work without
an adaptation, but are not separately certified.

It does **not** change names, descriptions, prices, item abilities, curses,
resrefs or saved-item data. It is an artwork-hiding option, not an attempt to
remove every possible clue about an item. It does not change creature equipment
animations. The physical group comes from the unsigned item type at
`0x1C` plus equipment animation at `0x22` and proficiency at `0x31` where
needed. Shared shapes such as chain and splint use one base. Miscellaneous
and unknown categories use a closed pouch.

## Requirements and installation

- Windows BG2EE/EET and EEex / InfinityLoader. The initial native-code audit used
  BG2EE **2.7.3.0**, EEex **1.2.0**, and the CEBG default EET setup. Other executable
  layouts are not promised: missing/ambiguous signatures are rejected.
- Close the game, install after EEex and item/artwork mods, and launch through
  `InfinityLoader.exe`. No need to install Randomiser.
- CIR now includes the same display for its active campaigns. With 630
  installed, the four display hooks run once and also cover ordinary saves.
  Only CIR sets identification on loot and merchant stock.
- Keep the separate legacy Item Randomiser 570 appearance option off with 630.
- Existing saves are not rewritten and no new campaign state is stored. This
  is not a released CEBG hotpatch; do not overlay it onto a running installation.
  Install/uninstall with WeiDU and the game closed.

The installer writes the hook definitions in `CBMIDCFG.lua`. The runtime
references base artwork directly in the installed game, so an edited or
missing donor ITM cannot select a broken or unique image for a whole group.
This also applies to mod items. No replacement BAMs are distributed.

Uninstallation restores the original loader database and any replaced component
files through normal WeiDU backups. The executable on disk, ITMs, UI.menu,
dialog.tlk, game settings and saves are never patched by this component.

## Implementation evidence

The four entries in `unidentified-items/hooks.2da` point immediately before native
`CResRef::operator=` calls. They replace only the source pointer (R8) when the item
instance's identified bit is clear. All other registers and flags are preserved.
The process-owned artwork table contains resref strings, not CItem/resource
pointers, and survives loading another game without retaining old game objects.

| Native path | Item pointer | Header source field | Purpose |
|---|---|---|---|
| CItem::GetItemIcon | RDI | 0x3A | Inventory, dragging and native quick-item callers |
| CItem::GetGroundIcon | RDI | 0x44 | Ground artwork |
| CItem::PushToLua | RBX | 0x3A | Shops, containers and other Lua item icons |
| CItem::PushToLua | RBX | 0x58 | Item-description picture |

These paths were inspected offline using the installed executable and matching
EEex function-name database. The identified bit is bit 0 at CItem+0x24, not the
ITM header flags. Item type is the unsigned word at ITM+0x1C. The single shared
ITM icon field is why permanently changing ITMs would not satisfy this feature.
Audited executable SHA-256:
`b51093a49140b2b8a7c046b4652bb8e535be24ebbc12b1d735e0b94217a14d57`.
Each catalog signature occurred exactly once in that executable.
See the [ITM format](https://gibberlings3.github.io/iesdp/file_formats/ie_formats/itm_v1.htm)
and [WeiDU documentation](https://weidu.org/~thebigg/README-WeiDU.html).

Both installer and startup checks require every hook site. Startup also verifies
all four calls share the same copy-function target before changing any native
code. A failed hook installation restores all original call bytes. A second
bootstrap is a no-op. Runtime failure is reported, not silently called success.

## Verification

BG2:EE 2.7.3.0 with EEex 1.3.1, isolated lab, 2027-01-02. CIR alone showed
the base pictures on activating a configured revision. Two copies of the
same mace showed generic and real artwork side by side. The ordinary and
cursed belts matched while unidentified. Identifying items restored their own
artwork. With 630 and CIR installed together a reloaded game showed the
same grouped icons, known merchant stock and mixed bag contents. A separate
resource check found all 143 referenced BAMs in BG:EE with SoD, BG2:EE and
two EET installations. EET gameplay, the drag cursor and multiplayer remain
outside this lab pass.

The Lua and x64 tests cover startup, rollback, registers, all four display
paths, subtype selection, inactive campaigns and unknown item types.
WeiDU fixtures exercise install, reinstall, uninstall, prerequisite checks,
edited and missing donors, and preservation of unrelated files.

## Earlier checks

September 27 verification: **228 Lua/emulated-native checks**, **21 WeiDU 249
installer checks**, and **4 public-surface checks** pass. The wider repository
run passed 612 tests initially; 37 strict file-preservation checks rejected the
unexpected debug filename produced by running a renamed WeiDU executable. With
the identical binary copied locally under its normal `weidu.exe` name, all 37
passed unchanged (649 passed across the run/recheck; 5 existing opt-in checks
remain skipped). TP2/TPA parse checks and `git diff --check` pass. No test assertion
was weakened to accommodate the runner issue. The final focused run also loads
each generated config through Lua and the production validator.

The remaining native acceptance check, when a disposable copy of the **default
setup** is available, is below. It was not an additional gate for alpha.8 and
was not performed during its release preparation. Use a copy without Randomiser
570:

1. Open the game with InfinityLoader; confirm no Lua/native initialization error.
2. Compare two different unidentified items of the same category, including a
   cursed item. Check inventory, shops, bags/containers, ground and drag cursor.
3. Inspect the description image. Identify one item: its correct original image
   should return immediately. An unidentified duplicate must remain generic.
4. Check quick slots/equipped unidentified items and ordinary identified gear.
   Confirm powers, charges, prices, names and descriptions remain normal.
5. Save/reload, switch to another save and repeat the identification check.
6. Close the game, uninstall 630, restart and confirm normal artwork is restored.

No live install or save was changed during implementation. Do not describe the
component as accepted for the default setup until this checklist passes.
