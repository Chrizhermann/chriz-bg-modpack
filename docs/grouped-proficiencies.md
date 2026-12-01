# Classic Grouped Weapon Proficiencies (Component 702)

Component **702** (`cbm_grouped_proficiencies`) replaces the 20 fine-grained BG2/Enhanced Edition weapon proficiencies with **9 unified weapon groups** while preserving all **4 fighting styles** (`2HANDED`, `SWORDANDSHIELD`, `SINGLEWEAPON`, `2WEAPON`) across **BG:EE**, **SoD**, **BG2:EE**, **EET**, and **IWD:EE** (`2.7.3.0`). No EEex is required.

## The 9 Weapon Groups

| Group ID | `WEAPPROF` Label | Included Vanilla Weapons |
|---:|---|---|
| `90` | `LARGE_SWORDS` | Bastard Sword (`89`), Long Sword (`90`), Two-Handed Sword (`93`) |
| `95` | `CURVED_BLADES` | Katana (`94`), Scimitar / Wakizashi / Ninjato (`95`) |
| `91` | `SMALL_SWORDS` | Short Sword (`91`), Dagger (`96`) |
| `101` | `BLUNT_WEAPONS` | War Hammer (`97`), Mace (`101`), Quarterstaff (`102`), Club (`115`) |
| `100` | `SPIKED_WEAPONS` | Flail / Morning Star (`100`) |
| `92` | `AXES` | Battle Axe / Throwing Axe (`92`) |
| `98` | `POLEARMS` | Spear (`98`), Halberd (`99`) |
| `104` | `BOWS` | Longbow (`104`), Shortbow (`105`) |
| `107` | `MISSILE_WEAPONS` | Crossbow (`103`), Dart (`106`), Sling (`107`) |

## Key Behavior

- **Class Usability Remains Independent:** Merging proficiencies changes training groups and `WEAPPROF.2DA` caps (`max` across each group), not item usability flags (for example, Druids train `CURVED_BLADES` (`1`) and still wield scimitars rather than katanas; Clerics train `MISSILE_WEAPONS` and still wield slings rather than crossbows).
- **Item, Spell, Effect & Script Alignment:** Updates every `.ITM` header byte `0x31` and item description proficiency line (via fresh strrefs, never mutating shared base strrefs), remaps `opcode 233` low-word stat IDs across `.ITM`, `.SPL`, `.EFF`, and `.CRE` (preserving increment-mode high words and EE spell-state sentinels `109`/`110`), updates `RACETHAC.2DA` (when present), updates `CBKWPN.2DA` `PROF` rows (`chriz-bg-kits`) with deduplication, and updates `CheckStat*` triggers in `.BCS` scripts alongside `STATS.IDS`.
- **Companion Pip Reallocation:** Detects joinable companions via `PDIALOG.2DA` and `CAMPAIGN.2DA` (`BGDIALOG`, `BDDIALOG`, `25DIALOG`), preserves their total pip budget across `89..107, 111..115`, caps merged groups against the character's resolved `WEAPPROF` column (including kits, dual-classes, and `CBRKPKIT.2DA` multiclass kit redirects), and redistributes freed pips deterministically to carried weapons, curated companion preferences, and context-appropriate fighting styles.
- **Load Order:** Install late (after item, spell, kit, companion, and `EET_end` passes) so every added weapon, kit column, and companion template is covered in one pass.
