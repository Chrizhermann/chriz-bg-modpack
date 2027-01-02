# Changelog

## v0.2.0-alpha.44 - 2027-01-02

- Infinity UI++ with EEex (705) now loads character portraits without confirming a choice while the list is being built. Existing Baldur’s Gate installations can update the one script and keep their saves. IWD uses its original character creation flow.

## v0.2.0-alpha.43 - 2027-01-02

- Component 695 now helps early parties in Shadows of Amn. Each extra living member adds 70% to shared XP below 500,000 XP and 35% up to 1,250,000 XP. Rates apply individually and include banked XP and the retired class.
- BG1 keeps its 16,000 XP cutoff. Siege of Dragonspear and Throne of Bhaal get no party bonus. Solo XP, direct awards, recruitment and chapter caps are unchanged.
- Existing games with component 695 can use the [one-file update](https://github.com/Chrizhermann/chriz-bg-modpack/releases/download/v0.2.0-alpha.43/party-xp-update-v0.2.0-alpha.43.zip) and continue the same save.

## v0.2.0-alpha.42 - 2027-01-02

- Component 630 shows a plain base picture by item kind. Armour, robes, weapons and shields have distinct shapes. Cursed items use the same picture as their peers until identification.
- Fixed the broken junk picture on unidentified items. Unknown categories use a closed pouch.
- Shares the display with Chriz Item Randomiser 1.1.3 so the two components can run together.

## v0.2.0-alpha.41 - 2027-01-02

- Fixed a disabled **Level Up** button after dual-classing with Campaign XP Caps (650, 651, 652). Without an old-class bank, the engine now handles the new class's level-up directly. The shared XP limit still applies.
- Chapter caps now recognize playable Candlekeep at Chapter 0. The prologue and Chapters 1 and 2 share the opening 16,000 XP limit.
- Fixed old-class advancement with banked XP, including the initial choice screen, engine table access, weapon rows and compatibility with Chriz BG Rebalance 411.
- Existing alpha.40 installations can use the [small Campaign XP update](https://github.com/Chrizhermann/chriz-bg-modpack/releases/tag/v0.2.0-alpha.41).

## v0.2.0-alpha.40 - 2026-12-31

Alpha.40 fixes dual-classing under **650 / 652 (`dual_reward_receipts.lua`)** on live EEex builds:

- **Fix dual-class confirmation no-op (`dual_reward_receipts.lua`):** `m_baseStats.m_proficiencies` is an EEex fixed-size array `userdata` (`0..14`), not a plain Lua table; indexing it with `[i]` returned `nil` and caused `CBMBank_CaptureDualPreview` (`CBMR_StartEditing`) to abort before opening the dual-class screen (the confirmation modal closed and nothing happened). `CaptureState` now reads `base.m_proficiencies:get(i)`, restoring normal dual-class entry and commit across BG1, SoD, SoA, and ToB on both active and paused Challenge Mode runs. Offline tests now model `m_proficiencies` as a `:get(i)`-only array so bracket indexing cannot regress.

## v0.2.0-alpha.39 - 2026-12-29

Alpha.39 fixes Character Record Banked XP presentation in **650 / 652 (`bank_record.lua`)** so banked experience and the active chapter/campaign cap actually appear on game launch across both default and alternative UIs:

- **Fix startup hook ordering & `nil` scrollbar guard (`bank_record.lua`):** `M_CBMBNK.lua` initializes inside `EEex_GameState_AddInitializedListener`, after `dimmInit()->uiLoadMenu()` has already fired `AfterMainFileLoaded`; `bank_record.Install()` now hooks an already-loaded `CHARACTER` menu immediately (while keeping reload listeners for `F5` and campaign UI switches) and safely guards `item.scrollbar.bam:get()` returning `nil` on EEex `v1.3.1`.
- **Default UI & EET SoD GUI:** Displays a compact `Banked XP: N (<Phase> Cap: M)` line directly below `Next Level` (above `Proficiencies`) on the default **Information** tab, alongside the full cap/release explanation on the **Class** tab — including `0` banked XP, single/multi/dual classes, live Challenge Mode pause notices, and strict isolation from Biography/Skills/Combat Stats/Attribute help text.
- **Alternative UI skins:** Adds clean adapters (zero `UI.MENU` edits) for **LeUI** (BG1/BG2/SoD `recordInfos`), **Infinity UI++** (Information Tab 1 + Class Tab 3), and **Dragonspear UI++** (Overview + Class tab).

## v0.2.0-alpha.38 - 2026-12-28

Alpha.38 makes the remaining three Modpack Challenge Mode rules dormant-safe and live-toggleable under EEex (`CBRCHM`) so a single standard installation supports *Chriz Challenge (Gold)*, *Adventurer's Run (Silver)*, and *Custom Run*:

- **235 — Baeloth Spellbook (`cbm_baeloth_spellbook.tpa`):** When `override/M___EEex.lua` is present, leaves `BAELOTH.CRE` and `BAELOT7.CRE` untouched on disk and emits `override/M_CBMBAE.lua`, normalizing Baeloth on spawn/join only while `CBRCHM.IsRuleActive("BaelothSpellbook")` is active (using baked `SPLSRCKN` allowances and `op172`/`op171`); without EEex, keeps standalone static normalization intact.
- **652 — Chapter XP Caps Baeloth Gate (`cbm_chapter_xp_caps.tpa`, `cbm_baeloth_chapter_gate.baf`):** Gates Baeloth's `BAINVI.BCS` entrance on `OR(2) Global("CBR_CHM_CAPS_PAUSED","GLOBAL",1) GlobalGT("Chapter","GLOBAL",4)` so pausing Chapter XP caps restores vanilla Baeloth timing immediately.
- **680 — EET World Progression (`cbm_eet_world_progression.tpa`):** Under EEex, preserves all four `LINK_SEVER` worldmap edges (`AR0020 <-> BG4800`, `BD1000 <-> BG0900`) and restores missing direction-0 cross-campaign edges, moves prior-era worldmap flag toggling into `override/M_CBMEWP.lua` (`CBMEWP.SyncBackTravel(isOpen)` with standalone 30-tick fallback when `CBRCHM` is absent), and gates `BD4000` `RemoveAreaFlag(NOTRAVEL)` on `Global("CBR_CHM_BACKTRAVEL_OPEN","GLOBAL",1)`.

## v0.2.0-alpha.37 - 2026-12-28

Alpha.37 wires live Challenge Mode (`CBRCHM`) synchronization across the four Modpack Challenge Mode companion modules so all 15 rules can be toggled live from *Options -> EEex Options -> Challenge Mode* (with purity confirmation when disabling a Core Purity rule on a pure save):

- **696 — Combat Quick Loot (`m_czql.lua`):** Adds live `CZCombatQuickLoot.IsEnabled()` / `SetEnabled()` synchronized with `CBRCHM.IsRuleActive("NoCombatQuickLoot")`.
- **710 — Once-per-spell learning XP (`m_czsxp.lua`):** Adds live `CZSpellLearnXP.IsEnabled()` / `SetEnabled()` synchronized with `CBRCHM.IsRuleActive("OncePerSpellLearnXP")`.
- **701 — Store Vigilance & Fence (`czstl.lua`):** Synchronizes `CZSTL` with `CBRCHM.IsRuleActive("StoreVigilance")`, updating the `Store & Fence` EEex option cleanly and wiring purity confirmation when disabling on a pure save.
- **650 / 652 — Campaign XP Banking & Chapter Caps (`bank_runtime.lua`, `cap_hook.lua`, `native_account.lua`, `bank_record.lua`):** Adds safe boolean-gated live cap pausing (`_G.CBMBank_ChallengeCapActive` + `CBMBank_OnCapToggleChanged`) keeping all native XP callbacks strictly callback-lifetime-safe (`151/151` static lifetime assertions passing) and displaying a paused notice on the Character Record when turned off.

## v0.2.0-alpha.36 - 2026-12-20

Alpha.36 refines **701: Store & Fence (`cbm_store_vigilance_and_fence`, `CZSTL.lua`)** with an immersive default word-tier readout, an optional `Show Exact Steal Numbers` transparency toggle (`+Alert`), and automatic hiding when the selected character cannot pick pockets:

- **Immersive 6-Tier Word Readout (Default Mode, Zero Raw Numbers):** Replaces raw percentages, `(+N Vig)`, and `(0/100)` counters in `CZSTL_StatusWell` and combat-log messages with six color-coded risk tiers (`Almost Certain`, `Likely`, `Even Odds`, `Risky`, `Long Shot`, `Near Impossible`) plus the merchant's vigilance stage (`Unnoticed`, `Watched`, `On Alert`, `Locked Down`).
- **`Show Exact Steal Numbers` Toggle (`EEex Options -> Store & Fence`):** Adds a live `[Merchant Vigilance] ShowExactNumbers` toggle (`default = 0`) displaying `Steal: X% (+Y Alert)` (replacing the opaque `Vig` abbreviation), `(vig/100)`, and full combat-log roll breakdowns when enabled for testing or full transparency.
- **Auto-Hide Without `Pick Pockets`:** Automatically hides the `Tier I`–`IV` security badge and steal-odds trough whenever the selected store character lacks active `Pick Pockets` capability (`pickPockets <= 0` or native `IsStealEnabled` disabled by class/armor), while keeping `UNDERWORLD FENCE`, `BANNED` fine payment, and active `+10% Buy Prices` (`Merchant Wary`) notices visible for all party shoppers. See the [Store Vigilance & Fence guide](docs/store-vigilance.md).

## v0.2.0-alpha.35 - 2026-12-20

Alpha.35 adds optional Challenge Mode **710: Once-per-spell learning XP (`cbm_once_per_spell_learn_xp`)**:

- **710 — Challenge Mode: Once-per-spell learning XP (`cbm_once_per_spell_learn_xp`, `override/M_CZSXP.lua`):** Prevents a single character from earning spell-learning XP (`opcode 147`) more than once for the same spell across `BG:EE`, `SoD`, `BG2:EE`, `EET`, and `IWD:EE` (`2.7.3.0` + `BG2:EE/EET 2.6.6.0`, EEex `v1.2.0`/`v1.3.1`), blocking learn → erase → re-learn loops, erasing starting/NPC spells to re-scribe them, and duplicate `op147` grants while keeping re-learning into the spellbook intact and allowing other party members to earn first-time XP. Dual-layer EEex marshalling (`"CZSXP"` on each sprite plus Player1's `actors[DV]` save ledger) persists across saves, `LeaveParty()` → `JoinParty()`, and respawned companion `.CRE`s sharing the same Death Variable. Respects `[Challenge Mode] OncePerSpellLearnXP` and `CBRCHM.IsActive()`, ignores innate removals (`op172`), and coexists with Component `470` (`M_CZSL.lua`). See the [Once-per-spell learning XP guide](docs/spell-learn-xp.md).

## v0.2.0-alpha.34 - 2026-12-19

Alpha.34 adds **226: Safana: Bard - Abettor of Mask (`cbm_safana_abettor`)** and fixes SoA join-XP catch-up for **Safana in Amn** (`189`, `239`) and returning BG1 **Xan / Yeslick** (`199`):

- **226 — Safana: Bard - Abettor of Mask (`cbm_safana_abettor`):** Converts joinable Safana templates (`SAFANA`, `SAFANA4`, `SAFANA6`, `SAFANA7`; leaves non-joinable `C6SAFA` untouched) to Bard / `C0ABETT`, removes `SPCL412`, preserves personal innates (`SPIN119`), sets pre-CLAB Lore and Pick Pockets (zeroing disabled thief skills), builds a semantic `SPELL.IDS` L1–L5 spellbook respecting actual `.SPL` levels and `HIDESPL.2DA`, and populates Wizard slots from `CBRIWD7.2DA` (or `MXSPLBRD.2DA`). See the [Safana Abettor guide](docs/safana-abettor.md).
- **189 — Safana in Amn (`cbm_safana_inventory`):** Resets `BD_JOINXP` to `0` inside `AR0311.BCS`'s one-shot SoA arrival block alongside `DestroyAllEquipment()`.
- **199 — EET companion continuity (`cbm_companion_continuity`):** Resets `BD_JOINXP` to `0` on SoA arrival for returning BG1 Xan (`AR1000.BCS`) and Yeslick (`AR2010.BCS`), keeping `O#XanExperienceSet = 3` so Xan's legacy additive catch-up stays disabled.
- **239 — EET join-XP catch-up (`cbm_eet_join_xp`):** Scans SoA area scripts (`AR0000`–`AR2999`, excluding Watcher's Keep `AR30*` and ToB) read-only for `ActionOverride("<DV>",ChangeAIScript("<SCRIPT>",OVERRIDE))` when a `PDIALOG.2DA` DV lacks a `PartyBG2` marker, discovering `SAFANA2.BCS` automatically and installing the SoA `125,000–1,250,000` `BD_JOINXP` ladder.

## v0.2.0-alpha.33 - 2026-12-17

Alpha.33 ships **708: In-Game Quality of Life Options (`cbm_quality_of_life_options`, `M_CBMQOL.lua`)** and **709: Container QoL (`cbm_container_qol`, `M_CZBAG.lua` / `CZBAG.lua` / `CZBAG.MENU`)** across `BG:EE`, `SoD`, `BG2:EE`, `EET`, and `IWD:EE` (`2.7.3.0` + EEex) without modifying `UI.MENU` on disk:

- **708 — In-Game Quality of Life Options (`cbm_quality_of_life_options`, `override/M_CBMQOL.lua`):** Adds a dedicated **Quality of Life** tab under **Options -> EEex** persisted in `Baldur.lua` with live toggles for Out-of-Combat Movement Speed (`Off` / `+50%` / `+100%` / `+150%`), Out-of-Combat Casting Speed, Affect Familiars & Summons, Fast Trap Detection (`15 ↔ 100` ticks), and Unpaused Inventory (`Off` / `In Combat Only` / `Always`). See the [Quality of Life Options guide](docs/quality-of-life-options.md).
- **709 — Container QoL: Store All + Direct Scroll, Identify & Potion Use (`cbm_container_qol`, `override/M_CZBAG.lua`, `CZBAG.lua`, `CZBAG.MENU`):**
  - **Store All:** Adds a native `Store All` action inside party-owned holding containers (`Scroll Case`, `Potion Case`, `Gem Bag`, `Ammo Belt`, `Bag of Holding`, and compatible bags) across `STORE_BUYSELL` and `STORE_CHOOSER`.
  - **Identify & Lore:** Automatically checks full-party Lore to identify matching items inside owned containers cleanly, and adds an in-container `Identify` flow powered by memorized `Identify` spells or `Identify` scrolls without pulling items into a full backpack first.
  - **Direct Scroll Learning & Consume:** Adds green learnable-scroll tinting and a direct `Write Magic` flow for arcane scrolls, plus out-of-combat `Drink` / `Read Tome` actions directly out of owned containers — strictly gated to bags owned in active party inventory (never merchant or fence windows) via an EEex runtime `CStore::CompressItems` trampoline. See the [Container QoL guide](docs/container-qol.md).

## v0.2.0-alpha.32 - 2026-12-10

Alpha.32 adds **706: Purist Default UI Search (`cbm_default_ui_search`, `CZSRC.lua` / `CZSRC.MENU`)** for default Infinity Engine UIs across `BG:EE`, `SoD`, `BG2:EE`, `EET`, and `IWD:EE` (`2.7.3.0` + EEex) without modifying `UI.MENU` on disk:

- **Inventory, Party & Closed Holding Container Search (`CZSRC_INV`):** Adds a clean carved stone magnifier button (`CZSRCSB.BAM` in BioWare's unused `(458, 154)` recess, or `(462, 361)` on IWD:EE) plus `Ctrl+F` / `Esc` hotkeys to search equipped slots, backpacks, quick slots, visible ground piles, and **closed holding containers** (*Bag of Holding*, *Ammo Belt*, *Potion Case*, *Scroll Case*, *Gem Bag*, and modded containers) across all 6 party members, with native `STONSLOT` slot highlighting, 1-click companion selection, and direct pre-filtered container opening.
- **Shop & Open Container Search (`CZSRC_STO`):** Embeds sunken search inputs above both `store.storeItems` and `store.groupItems` in `STORE_BUYSELL` with transparent index remapping (`SelectStoreItem`, `SetStoreItemCount`, `SelectGroupItem`, `SetGroupItemCount`, `OnBuyItemButtonClick`, `OnSellItemButtonClick`), full `701: Store & Fence` compatibility, and real-time open-container snapshot caching.
- **Zero-Cost Idle & Overhaul Skin Safety:** `0.0 ms` world/combat idle overhead and automatic no-op when overhaul UI skins (`Infinity UI++`, `Dragonspear UI++`, non-864×710 `LeUI`) are active. See the [Default UI Search guide](docs/default-ui-search.md).

## v0.2.0-alpha.31 - 2026-12-09

Alpha.31 overhauls the **701: Store & Fence (`cbm_store_vigilance_and_fence`, `CZSTL.lua` / `CZSTL.MENU`)** in-game UI so stealing status and caught consequences feel native to Baldur's Gate & Icewind Dale:

- **Carved Stone-Well HUD in `STORE_CHOOSER` (Default UIs):** Removes the procedural grey `rectangle 3` overlay (`CZSTL_StatusBadge`) and renders the store security tier (`Tier I`–`IV`, `UNDERWORLD FENCE`, or `BANNED`) directly inside the stone plaque above `DONE` (`CZSTL_TierBadge`) alongside a clean 2-line steal chance & vigilance readout inside the bottom carved stone trough (`CZSTL_StatusWell`, strictly right of all 4 `BUTTON_storechooser_0`–`3` panel tabs with zero overlap).
- **Wide Native `GUIERR6` Caught & Warning Dialog (`CZSTL_CAUGHT`):** Replaces the small grey modal and tiny circular prompt with the game's wide `657×234` carved stone banner (`GUIERR6`) and `302×44` stone buttons (`GUIOSTCL`), displaying atmospheric in-world RPG prose for both minor hand-slap warnings (`Step Back`) and major lock-downs with full wording (`Pay <N> Gold` / `Refuse (-<N> Reputation)`, zero shorthand abbreviations), plus stack-count stripping on item names.
- **Custom-UI Compatibility & Stability:** Runs `CScreenStore:UpdateBuySellPanel()` strictly **before** pushing any modal popup (`0xC0000005` guard on `Baldur.exe 2.7.3.0`), moves `CZSTL.OnTick()` onto `CZSTL_PROTO_FineButton` so tick throttling works even when custom UI layouts skip `STORE_CHOOSER` injection, adapts `CZSTL_CAUGHT` button BAMs on non-standard skins, and skips bottom stone-well labels automatically on custom UIs (`Lefreut's Enhanced UI`, `Infinity UI++`, `Dragonspear UI++`) while keeping `CZSTL_FineButton`, `CZSTL_CAUGHT`, and combat-log messages active. Feedback from players on custom UIs is welcome on Discord!

## v0.2.0-alpha.30 - 2026-12-09

Alpha.30 adds **705: Infinity UI++ HUD & effect bar frame throttle (`cbm_infinity_ui_frame_throttle`)** and eliminates per-frame / 15 Hz background CPU/FPS bottlenecks and an `EEex_Options` tab-switch crash across UI, stealth, quick-loot, and XP components:

- **705 (`cbm_infinity_ui_frame_throttle`)**: Installs `M_CBMUIP.lua` when EEex is active to throttle **Infinity UI++**'s per-frame `RG_RADAR_PC` effect-bar and NPC-bar scans and cache `IDS` lookups, restoring smooth high-FPS frame pacing with party members on Uncap FPS. See the [Infinity UI++ Frame Throttle guide](docs/infinity-ui-frame-throttle.md).
- **701 (`cbm_store_vigilance`, `CZSTL.lua`)**: Fixes a C++ access violation crash in `EEex_Options` when switching away from `Store & Fence` without an open store (`M._IsStoreScreenActive()` guard before touching `_G.storeScreen`), skips unchanged INI writes on tab close, preserves/sorts `CZSTL_Tab` labels across `L_en_US` translation reloads (`uiStrings[k] == k`), throttles background stack protection (`400 ms` menu-open / `2000 ms` world-idle), and consolidates portrait inventory scans to one `pcall` per portrait.
- **696 (`cbm_combat_quickloot`, `M_CZQL.lua`)**: Eliminates idle `15 Hz` enemy area/LOS scans completely when Combat Quick Loot is closed (`0` idle scans/sec), fast-paths active `m_combatCounter > 0`, lazily pre-parses `'[ENEMY]'` / `'See([EVILCUTOFF])'` conditionals once instead of per tick, and deduplicates `50 ms` actionbar polling.
- **698 (`cbm_area_effects_clear_on_leave`, `M_CZRMFX.lua`)**: Adds a `1000 ms` throttle on repeated same-area hazard-free `ListsResolved` passes.
- **610 / 611 (`cbmuxrt.lua`, `cbmsxrt.lua`)**: Adds early-exit deduplication when state/XP are unchanged plus `250 ms` UI throttling.

## v0.2.0-alpha.29 - 2026-12-06

Alpha.29 fixes `.CHR` character export/import reconciliation in the Candlekeep Prologue (`CHAPTER == 0`) for **650 / 652: Campaign XP Banking (`cbm_campaign_xp` / `cbm_chapter_xp_caps`)**:

- **Prologue `.CHR` export & import (`R.Export`, `R.ReconcileCHR`, `R.ManualOwnership`)**:
  - `R.Export` now writes `chrTransfer` receipts when exporting a provisional Candlekeep Prologue (`state.initializing == true`) character via `.CHR` while still suppressing receipts on incomplete banking/dual transactions.
  - `R.ReconcileCHR` cleanly reconciles `initializing == true` `.CHR` imports both **with** `chrTransfer` and automatically **without** `chrTransfer` (healing already affected saves on load instead of rejecting them and leaving characters permanently stuck in `initializing + chrPending` with a disabled Level-Up button across all chapters).
  - Preserves retired dual-class `retiredThreshold` separation on prologue seeds, wraps non-initializing `.CHR` imports entering `CHAPTER == 0` into deferred reconciled seeds (clearing stale `dualPreview`), and promotes/validates reconciled or initialized party slots inside `R.ManualOwnership` even when saves unmarshal paused with `GetCharacterIndex == -1` during `OnLoaded`. See the [Campaign XP Banking guide](docs/campaign-xp-banking.md).

## v0.2.0-alpha.28 - 2026-12-02

Alpha.28 adds **704: Combat & Targeting Quality of Life (`cbm_combat_targeting_qol`)** across `BG:EE`, `SoD`, `BG2:EE`, `EET`, and `IWD:EE` (`2.7.3.0`) with **EEex**:

- **704 (`cbm_combat_targeting_qol`)**: Installs `M_CBMRNG.lua` + `CBMRNG.db` (ranged & conjured weapon depletion safety preventing bare-fisted melee charges, backup ranged weapon/quiver auto-switching, and manual Quick Weapon target preservation), `M_CBMUSE.lua` + `CBMUSE.db` (refunds `m_castCounter` personal round on interrupted wand/scroll/potion/item windups without clearing pre-existing cooldowns), and `M_CBMCON.lua` + `CBMCON.db` (true `4:3` isometric ground-space cone hit geometry & smooth `2°` cursor-aimed overlays with `24 px` close-range forward grace), coexisting idempotently alongside `chriz-bg-magic`. See the [Combat & Targeting QoL guide](docs/combat-targeting-qol.md).

## v0.2.0-alpha.27 - 2026-12-02

Alpha.27 adds **703: Spell & Buff-Expiry Audio Leveling (`cbm_spell_audio_leveling`)** across `BG:EE`, `SoD`, `BG2:EE`, `EET`, and `IWD:EE` (`2.7.3.0`):

- **703 (`cbm_spell_audio_leveling`)**: Silences the hardcoded continuous ground-area loops on **Grease** (`ARE_M01`, `EFF_M31B`), **Web** (`ARE_M03`, `EFF_M19`), and **Entangle** (`ARE_P01`), updates `GREASE.PRO` / `WEB.PRO` to normalized deployment cues (`CBMGRFIR`/`CBMGRHIT`, `TRA_47`/`CBMWEBHT`), replaces 18 overdriven/clipping spell and buff-expiry `.wav` files with peak-leveled `<= -6.0 dBFS` assets without touching any `.SPL` files, and (with EEex installed) activates `M_CBMSND.lua` + `CBMSND.db` to coalesce same-tick duplicate `opcode 174` cues and collapse simultaneous Rest/Travel buff-expiry bursts into a single chime. See the [Spell Audio Leveling guide](docs/spell-audio-leveling.md).

## v0.2.0-alpha.26 - 2026-12-01

Alpha.26 fixes **640: Legacy UI text compatibility (`cbm_legacy_ui_strings`)** with standalone **Dragonspear UI++ `22.01.3`** on `2.7.3.0`:

- **640 (`cbm_legacy_ui_strings`)**: Bridges `getUiString(...)` through any active `_G.t(...)` wrapper (with re-entrancy guard and multi-value return preservation) while keeping `t == getUiString` initially. On `2.7.3.0`, `Baldur.exe` calls `getUiString` directly when parsing `UI.MENU`, which previously bypassed `M_dui.lua`'s lazy `t()` translation wrapper and left `UIStrings` nil when EET's `START` menu ran `duiInitSettings({ eet = true })`, causing a black main menu with missing background and buttons.

## v0.2.0-alpha.25 - 2026-12-01

Alpha.25 adds **702: Classic Grouped Weapon Proficiencies (`cbm_grouped_proficiencies`)** across `BG:EE`, `SoD`, `BG2:EE`, `EET`, and `IWD:EE` (`2.7.3.0`) without requiring EEex:

- **702 (`cbm_grouped_proficiencies`)**: Adds Classic Grouped Weapon Proficiencies (**9 weapon groups** + **4 unchanged fighting styles**) across `BG:EE`, `SoD`, `BG2:EE`, `EET`, and `IWD:EE` in pure WeiDU: maps all `.ITM` proficiency bytes/descriptions, `WEAPPROF.2DA` caps, `RACETHAC.2DA`, `CBKWPN.2DA`, `.SPL`/`.EFF`/`.BCS` `op233`/`CheckStat*` references, `STATS.IDS`, and non-joinable/joinable `.CRE` pip allocations (preserving companion pip budgets across `PDIALOG`/`CAMPAIGN` tables). See the [Grouped Proficiencies guide](docs/grouped-proficiencies.md).

## v0.2.0-alpha.24 - 2026-11-29

Alpha.24 adds **701: Merchant Vigilance, Store Stealing & Fence Economy (`cbm_store_vigilance_and_fence`)** across Windows x64 `BG:EE`, `SoD`, `BG2:EE`, `EET`, and `IWD:EE` (`2.7.3.0`) with EEex (`v1.2.0` / `v1.3.1`):

- **701 (`cbm_store_vigilance_and_fence`)**: Replaces vanilla Infinity Engine shop stealing with four store security tiers (`Tier I`–`IV` curated + automatic stock/header classifier), calibrated S-curve `Pick Pockets` rolls against bundle value, bulk (`Bag of Holding` relief via `BAG04`/`BAG19`–`BAG31`/`BAGH01`–`BAGH03`), surface `Reputation`, and four visible vigilance stages (`Unnoticed`, `Watched`, `On Alert`, `Locked Down`) with persistent `PermanentFloor` ledgers and anti-rest XP/purchase decay. Suppresses town-wide `StealFailed` hostility in favor of no-reload-safe warning/markup (`+10%`) and major-incident `Pay Fine` / `Refuse & Leave` (`Reputation` loss + establishment-wide ban), prevents inventory stack-laundering of `Stolen` (`0x04`) items, locks `Steal` at all `Fences` (`0x1000`), applies a `20%` underworld fence cut in BG1/SoD/BG2/EET and a `65%` frontier risk commission in `IWD:EE`, enables shop stealing + curated frontier Fences in `IWD:EE` (including **Whitcomb** at *The Root Cellar* in Kuldahar alongside **Dirty Llew**, **Nym**, and **Hobart**, plus live `.SAV`-cached `CStore` header upgrades for existing saves and automatic relocation of stock `IWD:EE`'s overlapping `STEAL_BUTTON` to `(644, 539)`), updates `STRREF_GUI_HELP_PICK_POCKETS` in `ENGINEST.2DA`, and adds a live `EEex Options -> Store & Fence` toggle. See the [Store Vigilance & Fence guide](docs/store-vigilance.md).

## v0.2.0-alpha.23 - 2026-11-29

Alpha.23 adds **136: Rasaad: restrict Gamaz's forced interactions to his BG1 quest areas (`cbm_rasaad_gamaz_guard`)**:

- **136 (`cbm_rasaad_gamaz_guard`)**: Adds area conditions (`OH3000`, `OH3010`, `OH3100` on `RSGAMAZ.BCS`; `OH3000` on `RSDMNK05.BCS`) to blocks that summon Rasaad (`MoveGlobalObjectOffScreen`) or rewrite/start his dialogue (`SetDialog`/`SetDialogue`/`StartDialogNoSet`), preventing a misplaced BG1 quest actor from pulling Rasaad off-map or overwriting his dialogue later in `BG:EE` or `EET`. Preserves all original bytes outside the added guard conditions, handles missing or damaged scripts cleanly without aborting installation (`We Overwrite`), and does not alter saves or the separate Gamaz travel issue. See the [Rasaad quest guard guide](docs/rasaad-gamaz-guard.md).

## v0.2.0-alpha.22 - 2026-11-27

Alpha.22 adds two mutually exclusive **Unpaused Inventory** components across Windows x64 `BG:EE`, `SoD`, `BG2:EE`, `EET`, and `IWD:EE` (`2.7.3.0` + `2.6.6.0` fallback) with EEex (`v1.2.0` / `v1.3.1`):

- **699 (`cbm_unpaused_inventory_always`)**: Opening `CScreenInventory` in singleplayer cancels any active pause (spacebar, clock, Auto-Pause) without displaying `"Game Paused"` or playing the pause sound, restarts `CInfGame::m_worldTimer` if `CScreenWorld::EngineDeactivated` stopped it, suppresses pause requests while Inventory stays open, and leaves the game unpaused on close (switching directly to another pausing screen such as Record, Spellbook, Map, or Options still pauses natively).
- **700 (`cbm_unpaused_inventory_combat`)**: Out of combat, keeps 100% native Inventory pause behavior. While in combat (area battle song / combat counter `> 0`, or any living party member seeing `[EVILCUTOFF]`), cancels pause / suppresses pause in Inventory just like `699`, and automatically unpauses on the next asynchronous frame if combat starts while already paused in Inventory. See the [Unpaused Inventory guide](docs/unpaused-inventory.md).

## v0.2.0-alpha.21 - 2026-11-27

Alpha.21 adds **696: Disable Quick Loot in combat (`cbm_no_combat_quickloot`)**:

- **696 (`cbm_no_combat_quickloot`)**: Challenge Mode / optional tactical rule
  that completely disables **Quick Loot** (`WORLD_QUICKLOOT`) while in combat
  across **BG:EE, SoD, BG2:EE, EET, and IWD:EE** with EEex (`v1.2.0` /
  `v1.3.1`), forcing ground/corpse looting at the item's location during fights
  and automatically restoring Quick Loot once combat ends (when it was active
  before combat). Covers the actionbar/sidebar toggle (including InfinityUI++
  `messagesRect` alignment), native Quick Loot hotkey (`OnKeyDown`), slot
  clicks/mass-pick/scrolling, `[Challenge Mode] NoCombatQuickLoot`, and live
  `CBRCHM` Challenge Mode toggles. See the
  [Combat Quick Loot guide](docs/combat-quickloot.md).

## v0.2.0-alpha.20 - 2026-11-27

Alpha.20 adds **697: Watcher's Keep: instant teleporters (`cbm_watchers_keep_teleporters`)** and **698: Clear lingering room effects when leaving an area or hazard room (`cbm_area_effects_clear_on_leave`)**:

- **697 (`cbm_watchers_keep_teleporters`)**: Overwrites all 36 Watcher's Keep portal cutscenes (`CUT202A`–`CUT202ZH`, `CUT211A`, `CUT246A`) and the `AR3001` mirror-portal script (`ITPORTAL`) from complete authored `.BAF` files (`We Overwrite`), removing `FadeToColor`, `FadeFromColor`, and black-screen `Wait(1)`/`Wait(2)` stalls while preserving every quest/item/statue gate, autosave, exact party placement, `CUT202Z`'s Carston cutscene handoff (`cut207a`), and a crisp portal flash + `M52` audio cue (`ICRMPARI` / `ICRMPAR2`). Supports **BG2:EE** and **EET** without EEex. See the [Watcher's Keep Teleporters guide](docs/watchers-keep-teleporters.md).
- **698 (`cbm_area_effects_clear_on_leave`)**: Installs `override/M_CZRMFX.lua` for **BG:EE**, **SoD**, **BG2:EE**, and **EET** with EEex (`v1.2.0` / `v1.3.1`), stripping lingering room-pulsed hazard effects the moment you leave their room or area instead of waiting up to 14 seconds: Dead Magic (`SPIN646` in `AR3004`, `AR3008`, `BD0063`), Wild Magic (`SPIN645` in `AR3005`, `AR3009`, `OH6000`–`OH6200`; `SPIN778` dynamic), Vicross (`OHNWILDX` in `OH6400`), and Watcher's Keep Level 2 Ice Library Slow Freeze (`SPIN628` / `SPIN628A` outside Ice Library bounds or `AR3016`), plus custom modded areas pulsing those resrefs. Enemy combat debuffs (`SPIN550B`, `SPIN992B`, `SPIN689D`, `SPIN779`, `SPCL132`, `SPWM128`) and Black Pits II `OHBANTIM` are never stripped, and paused transitions refresh the actionbar on frame 0 so spellcasting buttons un-grey right away. See the [Lingering Room Effects guide](docs/area-effects-clear.md).

## v0.2.0-alpha.19 - 2026-11-26

Alpha.19 adds **695: Early Party XP Boost for BG1 (`cbm_bg1_early_party_xp`)**:

- **695 (`cbm_bg1_early_party_xp`)**: Encourages recruiting a full party early in
  **Baldur's Gate 1** instead of solo-farming before collecting companions.
  Adds +70% party-divided XP per additional living companion (`STATE_DEAD`
  clear) on top of the base share (`1.0×` solo / `1.7×` duo / `2.4×` trio /
  `3.1×` four / `3.8×` five / `4.5×` six → `100% / 85% / 80% / 77.5% / 76% /
  75%` per member), rounded before integer division so small early kills/traps
  still scale. Each living protagonist and companion is capped individually at
  **16,000 total XP** (active XP + retired dual-class XP via `XPLEVEL.2DA` and
  `CBMBank.old.total` when `650` is active), never reducing a character's base
  `1/N` share. Scoped strictly to BG1 in **BG:EE** (`2.7.3.0`) and **EET**
  (`2.7.3.0` / `2.6.6.0` fallback) with EEex (`v1.2.0` / `v1.3.1`); never
  active in solo play, SoD, SoA, ToB, Black Pits, Tutorial, or IWD:EE, and
  coexists cleanly with Challenge Mode XP banking (`650`–`652`). See the
  [BG1 Early-Party XP Boost guide](docs/bg1-early-party-xp.md).

## v0.2.0-alpha.18 - 2026-11-23

Alpha.18 adds **470: Rules-as-Written spell scroll learning fix** and integrates **690: Fast Traps** across Windows x64 `2.7.3.0` EE engines with EEex (`BG:EE/SoD`, `BG2:EE`, `EET`, `IWD:EE`):

- **470 (`cbm_scroll_learn_fix`)**: Restricts the ±15% specialist
  spell-learning modifier (`opcode 147`, `CGameEffectLearnSpell::ApplyEffect`)
  to Mage-class characters carrying one of the 8 wizard specialist school
  masks (`0x0040`–`0x2000`), fixing the vanilla EE engine bug where kitted
  Bards (**Blade**, **Jester**, **Skald**, mod kits), **Wild Mages**, and
  kitted dual-class Mages suffered −15% on all regular scrolls, and custom
  specialists (such as Red Wizard) failed to match their own school(s). Supports
  Windows x64 **BG:EE (including SoD), BG2:EE, EET, and IWD:EE `2.7.3.0`**
  with EEex (`v1.2.0` / `v1.3.1`). Installs `override/M_CZSL.lua` when
  `override/M___EEex.lua` is present (and logs a clean inactive notice without
  aborting if EEex is missing). See the
  [Spell Learning RAW Fix guide](docs/scroll-learn-fix.md).
- **690 (`cbm_fast_traps`)**: Integrated *Chriz Fast Traps* into the modpack.
  While **Find Traps** is active, checks doors, containers, and floor traps
  every **15 AI ticks** (~1 second at normal game speed) instead of every 100
  (~6.67 seconds) across Windows x64 **BG:EE (including SoD), BG2:EE, EET, and
  IWD:EE `2.7.3.0`** with EEex (`v1.2.0` / `v1.3.1`), while leaving Detect
  Illusion, passive secret-door searches, skill thresholds, range, visibility,
  incapacitation, and Time Stop native. Installs `override/M_CZFT.lua` when
  `override/M___EEex.lua` is present (and logs a clean inactive notice without
  aborting if EEex is missing). See the
  [Fast Traps guide](docs/fast-traps.md).

## v0.2.0-alpha.17 - 2026-11-22

Alpha.17 adds **680: EET story-consistent campaign boundaries and SoD
backtracking fixes**. EET keeps one unified install, continuous campaigns, and
all four starting campaigns (BG1, SoD, SoA, ToB), while eliminating
cross-campaign backtracking exploits and fixing SoD chapter 8–10 backtracking
side effects:

- **680 (`cbm_eet_world_progression`)**: Table-driven via
  `chriz-bg-modpack/data/eet_world_progression.2da` (with optional override in
  `override/EET_WORLD_PROGRESSION.2DA`). Severs `AR0020 <-> BG4800` and
  `BD1000 <-> BG0900`, clears out-of-era worldmap flags (`15`) on all four
  campaign start/transition scripts while restoring active campaign static
  flags (`BD7200`, `BD3000`, `BD4000`, Athkatla, `AR4000`), keeps Watcher's Keep
  (`AR3000`) open in both SoA and ToB without allowing ToB-to-SoA travel, keeps
  Dragonspear closed from SoA/ToB, preserves Ch. 8–10 road backtracking past the
  Coalition Camp siege until entering `BD4000`, guards `BDPARTY.BCS` `ff_camp`
  checks against abandoned camps, forwards/locks abandoned `PlayerChest00`
  chests, protects un-triggered Baeloth pit scenes in `BD1000`, and cleans up
  leftover camp guards, `BDOTILDA`, `BD2000` siege audio/actors, and duplicate
  `BDJEGG` in defended `BD2100`. See the
  [EET world progression guide](docs/eet-world-progression.md).

## v0.2.0-alpha.16 - 2026-11-08

Alpha.16 makes every component write the result it decided, whatever the game
files held before. Hand-edited values, another mod's version of the same file,
changed text, and missing or extra old pieces no longer stop the install, print
a compatibility warning, or skip a component.

Components still need their supported game type and any kit, resource, or
component they genuinely build on; EEex features still need EEex. A truly absent
optional target or one resource too damaged to change leaves out only that
piece. Native Windows features still check the game executable before changing
memory. See the [overwrite scope and evidence](docs/we-overwrite.md).

## v0.2.0-alpha.15 - 2026-11-03

Alpha.15 adds one optional component: Marek carries the Boomerang Dagger +2 in
BG1 (**670**), for games without BG1 NPC Project's Kivan quest. Nothing appears
in the game except the dagger. Collection selection is decided separately.

- **670: Marek carries the Boomerang Dagger +2 in BG1.** The dagger's only BG1
  or SoD source was BG1 NPC Project's Kivan quest. The new optional component
  puts one, unidentified and droppable, into the backpack of both Marek
  creatures: the first meeting in the north-east district (`MAREK`) and the
  antidote fight at the Blushing Mermaid (`MAREK1`). Only one of them can die,
  so one dagger drops. His other items and other mods' changes stay as they
  are. When the Kivan quest's Shipwreck's Coast script already creates the
  dagger, the installer says so and changes nothing; it checks the script
  itself, because on EET that mod is logged in the BG:EE game's `WeiDU.log`.
  See the [Marek guide](docs/marek-boomerang-dagger.md).

## v0.2.0-alpha.14 - 2026-10-26

Alpha.14 fixes two problems. Scrolls at the reader's level (**430**) now stay on
for the whole session. With campaign XP banking (**650**), a character's script
variables no longer go missing from saves after the bank could not take one of
that character's XP changes. Both write technical information to the loader log
only (`InfinityLoader.log` in the game folder), with one exception for 430,
described below. Collection selection is decided separately.

- **430: scrolls keep the reader's level for the whole session.** Alpha.11 to
  alpha.13 tracked the game's actions by memory address, but the game destroys
  most actions without the one destructor they watched. After a load, a new
  game, an NPC joining or opening a container, they showed "copied action
  construction overlaps an existing lifetime" or "scroll carrier born twice
  without destruction" in an EEex message box, and scrolls cast at their normal
  level until the game was restarted. A queued scroll cast now carries its
  reader in the game's own copy of the action, so no action is tracked by
  address. Checked in a lab game on BG2:EE 2.7.3.0 with EET, Spell Revisions and
  EEex v1.3.1; see the [scroll casting guide](docs/scroll-casting.md).
- **430: nothing in the game, except one box in one rare case.** When 430 turns
  itself off, at startup or later, scrolls cast at their normal level and saves
  stay usable. The loader log gets this line, with the technical cause on the
  next line: "Scrolls at the reader's level (Modpack 430) are turned off for this
  session, so scrolls cast at their normal level. Your saves stay usable." A
  problem found during play is logged the next time any creature starts an
  action. Before, an EEex message box showed it, and alpha.13 waited for a script
  event such as a creature shouting, which in a quiet scene could take minutes.
  The one box: if 430 fails to start and cannot take all of its changes back out
  of the running game, loading or saving a game in that session is not safe.
  Then the cause line in the loader log says so, and one message box appears
  while the game starts, before the main menu: "chriz-bg-modpack: scrolls at the
  reader's level could not start cleanly. Please quit and restart the game
  before you load or save a game." Saves already on disk are not affected. This
  case was never seen in a game; the offline tests force it.
- **430: saves made while it was off load cleanly.** A save made while 430 was
  turned off, or not installed, no longer turns it off when loaded. Such a save
  keeps each creature's earlier scroll data unchanged, and once the game has
  saved that creature again the data no longer matches its effects. 430 now
  drops that data for that creature only and names the creature in the loader
  log; its effects keep their levels, and spells they cast later use their
  normal level. Before, the message box showed "saved effect record count
  mismatch" or "saved effect record identity mismatch", and every scroll cast
  used its normal level until the game was restarted. Scroll data that is
  malformed, internally inconsistent or of an unknown version still turns 430
  off; damage that leaves it well formed looks outdated and is dropped the same
  way.
- **430: safer after a problem.** Once its runtime reports a problem, every
  later scroll cast uses its normal level until the game is restarted, also a
  cast queued before the problem; that one could still use the reader's level
  before. A game call on an unexpected thread is now passed to the game
  unchanged and reported the same way; before, it could crash the game. Loading
  430's startup script a second time now turns 430 off for that session, and the
  loader log says so; before, only the second load was refused, and 430 stayed
  on. One game process can queue 1,048,576 scroll casts at the reader's level,
  far more than a long session uses; later ones use their normal level, and the
  loader log says so. Its loader-log lines now start with `[CBM scroll]` instead
  of `[CBM scroll trial]`.
- **650: script variables survive saving and loading again**
  ([chriz-bg-collection#19](https://github.com/Chrizhermann/chriz-bg-collection/issues/19)).
  Up to alpha.13, an XP change through the XP effect (opcode 104) that the bank
  could not take was reported to the game as failed. The game then retried it on
  every pass and stopped processing that character's later effects, so script
  variables set behind it were missing from saves and after loading. Now no such
  change holds up the character's other effects. Checked in lab games on BG2:EE
  2.7.3.0 with EET and EEex v1.3.1, also with the release candidate's package;
  see the banking guide's [Lab checks](docs/campaign-xp-banking.md#lab-checks).
- **650: rare cases accepted for this release.** In these cases an XP change is
  not banked the normal way. Nothing about them is shown in the game; the loader
  log counts them once per loaded game. Details are in
  [Remaining limits](docs/campaign-xp-banking.md#remaining-limits).
  - If the bank fails or refuses an XP change, the game applies it the usual
    way, as without 650. The cap still applies while the character's bank
    account is in order; if the account itself is at fault, that character's XP
    is not capped.
  - While a save is written, or while another XP change of the same character is
    in progress, the change waits and is processed at that character's next
    effect update.
  - If the character's XP or the change itself changed while the bank prepared
    it, the bank tries once more, then applies it the usual way. At most 64 such
    retries wait at a time; with all 64 waiting, a further one is applied the
    usual way at once. No change waits for good.
  - Only if the bank cannot withdraw what it had already recorded does the change
    end without XP. Its amount stays in the bank's unresolved journal and is not
    added twice. That character then gets XP the usual way and is not capped,
    also after saving and loading, until resolving such journals is
    implemented.
  - If the bank sees that the character was removed or replaced while it
    prepared a change, nothing is written; when it cannot tell, the change is
    not dropped.
  - If a character is created or destroyed outside the game's main thread,
    banking switches off for the rest of the session, and later XP changes are
    applied the usual way. A change in progress for a character at that moment
    writes nothing there, and a script `ChangeStat` change is kept unapplied for
    the session and listed in the loader log. Saves made after that keep every
    character with a bank account out of banking, also after a restart, so their
    XP is not capped; `CBMBank_Status()` says so. A static check of the game's
    threads found no way for this to happen, but it cannot rule one out.
  - A script `ChangeStat` XP change the bank refuses is no longer dropped: the
    game applies it the usual way, and the next cap check caps it again. A
    refused change that sets XP to a value no longer leaves an unresolved journal
    behind.
  - An account can hold more XP than the game's per-character limit of
    4,294,967,295. When the game replaces the stored XP the usual way, the
    account is corrected to what the game stored, at the next cap check and in
    saves.
- **650: startup problems go to the loader log only.** A startup failure is no
  longer shown in the game's message log. The loader log keeps the reason, and
  `CBMBank_Status()` in the cheat console shows it.
- Build records: 650's package now records how each of its native DLLs was
  built. Each build compiles a frozen copy of the sources in a folder of its own,
  so the DLL does not depend on that folder, and each DLL carries the digest of
  its inputs and its build's identifier. A build records a DLL once, after its
  checks, and only if it can tie the DLL to itself. The package check fails when
  a source, header or build script changed since, or a DLL carries other inputs.
  `CBMScroll.dll` (430) rebuilds byte for byte from its sources, but only from
  the same folder path: the compiler derives some internal names from where the
  source files are. Its build record now says that component 430 installs it.

## v0.2.0-alpha.13 - 2026-10-20

- Add **460**: the party AI uses Defensive Stance only while **Use special
  abilities** is on. EET adds a BG1-only Defensive Stance block to the default
  party AI script `BDDEFAI` without that check, so the protagonist and other
  characters on the default script kept entering the stance with the option off
  ([Gibberlings3/EET#210](https://github.com/Gibberlings3/EET/issues/210)).
  The component reads the party AI scripts from `PARTYAI.2DA` and adds the check
  to each block that uses `SPDWD02` without it; other blocks and scripts keep
  their bytes. Existing saves use the fix after a restart. No collection
  selection changes.
- **650/651**: banking now really works; it was checked in game on EEex 1.2.0
  and v1.3.1. Alpha.11 and alpha.12 never wrote the two actor-lifetime hooks
  inside `EEex.dll`: EEex's hook writer
  cannot reach `EEex.dll` from its code pages beside the game and silently left
  the entries unchanged. Banking still started, but no character got a bank
  account, so every permanent XP award was refused: XP stayed unchanged and
  nothing was banked. The bank now places its own small relay pages beside
  `EEex.dll`, writes those two entries itself, restores the original memory
  protection, and refuses to start if any of its hooks, in the game or in
  `EEex.dll`, was not written. A startup failure leaves XP uncapped and
  unbanked as before, and is now also shown in the game's message log once per
  loaded game; `CBMBank_Status()` repeats it. XP refused under alpha.11/12 is
  not restored. A new game's main character now gets its account at its first
  cap check; until its first XP change, every cap check used to fail.
- **652** (`cbm_campaign_xp_chapters`): optional, experimental chapter-by-chapter
  XP caps across BG1, SoD, SoA, and ToB (requires **650**, mutually exclusive
  with **651**). Caps usable XP per chapter (BG1: Ch. 1-2 16k, Ch. 3 20k,
  Ch. 4 32k, Ch. 5 64k, Ch. 6 85k, Ch. 7 161k; SoD: Ch. 7 161k, Ch. 8 200k,
  Ch. 9 250k, Ch. 10 350k, Ch. 11 420k, Ch. 12-13 500k; SoA: Ch. 1/EET 13 500k,
  Ch. 2/EET 14 1,000k, Ch. 3/EET 15 2,500k, Ch. 4/EET 16 2,900k, Ch. 5/EET 17
  3,250k, Ch. 6-7/EET 18-19 3,500k; ToB: Ch. 8/EET 20 5,000k, Ch. 9/EET 21
  8,000k, Ch. 10/EET 22 8,900k), banks excess XP and releases it as chapters
  advance, and gates Baeloth's Larswood spawn (`BAINVI.BCS`) to Chapter 5+
  when `BAINVI.BCS` is present. If another mod replaced his entrance scene or
  the script is not valid, the caps still install, `BAINVI.BCS` stays
  unchanged and the installer warns. Compatible with `cdtweaks` component 2090.
- Add optional **239** for EET: EET's own SoA join-XP ladder and ToB raise for
  every joinable NPC whose scripts lack them, found from EET's campaign tables
  and NPC transitions rather than a list of NPCs. Existing catch-ups of any
  owner, SCS customization and a second installation are left unchanged. See the
  [EET join-XP guide](docs/eet-join-xp.md).
- **237/238** now recognise an existing catch-up ladder under EET's
  `TRIGGER.IDS`, where WeiDU decompiles `InParty(Myself)` as
  `IsValidForPartyDialogue(Myself)`. Before, they added their ladder even next
  to an existing one.
- Add optional **135 — Dorn's BG1 ambush: no camera lock on Senjak**. The ambush
  cutscene locked the camera on Senjak, and only a completed conversation
  released it. After a stalled conversation, leaving the area crashed the game.
  135 removes the lock from `CUTDN1B.BCS` without touching the rest of the
  scene, and adds a one-shot release to `SENJACK.BCS` once Senjak is no longer
  neutral. His hostility behavior is unchanged. Works on BG:EE and EET; already
  fixed scripts stay unchanged. See the [Dorn ambush guide](docs/dorn-ambush-camera.md).
  No collection selection changes.

## v0.2.0-alpha.12 - 2026-10-14

- Add five independent, optional companion stat components: Rasaad DEX 17/CON 16
  (**230**), Dorn CON 16 (**231**), Eldoth STR 17/CON 16/WIS 9/INT 14 (**232**),
  Garrick DEX 17/INT 15 (**233**) and Quayle CON 15 (**234**). Cover 35 named
  creature resources across BG:EE, SoD, BG2:EE and EET, including later-campaign
  appearances. Patch the variants present, in override or BIFF archives, and warn
  about missing ones without requiring a complete family.
- The selected scores are authoritative: incoming scores, class, kit, level, XP
  and HP never gate the change. Clear Eldoth's exceptional strength with STR 17.
  Stored HP, every other field and saved actors stay unchanged. Install after
  other companion stat/class/kit changes, before the companion first appears.
  No collection selection changes. See the
  [companion stat guide](docs/companion-stats.md).
- **196** (Faldorn Avenger) and **197** (Dynaheir Haste) no longer require every
  creature variant. They patch each variant that exists and name missing ones in
  installer warnings; with none present they install and change nothing. The
  class, kit and death-variable checks on patched variants are unchanged.
- Release builds package exactly the committed files. The builder refuses an
  input whose bytes differ from the commit, such as a CRLF copy from a Windows
  checkout, so a local build and the CI build of a release are byte-identical.
  Installed content is unchanged.
- All alpha.11 components remain available. No unrelated defaults changed.
  In-game acceptance of 230-234 is still pending.

## v0.2.0-alpha.11 - 2026-10-13

- Add independent **237/238** options for Fade/Evandra first-recruitment SoA
  XP catch-up, using protagonist thresholds through 1,250,000 XP. Preserve higher
  earned XP, normal leveling and unrelated companion data; complete even when
  no award is needed so rejoining cannot farm XP. Use private SoA script copies
  for new recruitment actors, preserving existing actors and ToB behavior.
  Retain recognized existing catch-up providers, including SCS customization.
- Replace **430** with reader-level scroll casting: arcane and divine scrolls use
  the reader's active caster level of that type; other legitimate readers use half
  their highest active class level, rounded down, minimum 1. Dormant dual classes
  do not count. The installer resolves the installed spells, including Spell
  Revisions, keeps scroll learning and genuine fixed protection scrolls unchanged,
  and reports ambiguous abilities it leaves alone. Windows EEex; install after all
  spell and item changes and reinstall 430 if they change later.
- Add optional, experimental **650/651**: BG1 161,000 and SoD 500,000 campaign
  caps with excess XP banked for later campaigns (651 adds a 2,950,000 SoA cap).
  Existing XP and levels are kept on adoption. Dual-classing keeps old- and
  new-class XP separate. With no bank, a dual between level thresholds counts the
  retired level's installed `XPLEVEL` threshold and drops the progress above it,
  as in vanilla: a Fighter 7 at 80,000 XP uses 64,000 of BG1's cap, leaving
  97,000. A positive bank keeps the exact pre-dual usable XP. The default
  character record's Class tab shows **Banked XP** with the usable limit and when
  the bank becomes usable; other interfaces keep the notices and the
  `CBMBank_Status()` console command. Do not remove 650 or EEex from a run with
  banked XP: uninstalling does not cash out the bank.
- The first launches in a real game (CEBG lab: game 2.7.3.0, EEex 1.2) found
  startup problems that offline checks could not show; all are fixed:
  - **430** accepts the 16-byte jump EEex really writes at its Unmarshal hook.
  - **650** accepts the call form EEex writes for its stats hooks (`40 E8`),
    writes its code bytes unsigned, hands 64-bit DLL addresses to EEex's
    assembler as numbers (the game's Lua rounded them to scientific notation in
    text), and starts once the game object exists instead of when its file
    loads. Scroll casting starts the bank first, because it chains onto the
    bank's actor hook.
  - Both now start in the lab: banking reports that it initialized and scroll
    casting verifies its native carriers. Gameplay acceptance is still pending.
- If banking cannot start, it logs why, and Imoen's Spellhold XP (620) and the
  237/238 catch-up keep their pre-650 behavior.
- Add optional **660 — Degrodel: hand over the Helm of Balduran or keep it and
  fight him**. Handing it over keeps the normal reward and ending. Refusing makes
  Degrodel stay and fight with the same servants; you keep the helm and the
  quest closes with a short journal note. No extra difficulty is added. Supports
  EET and BG:EE, with or without SCS. The installer skips with a reason, changing
  nothing, when the hand-in cannot be identified safely. See the
  [Degrodel guide](docs/degrodel-fight.md).
- No unrelated defaults changed. In-game acceptance of 237/238, 430, 650/651 and
  660 is still pending; see the component guides for the short checks.

## v0.2.0-alpha.10 - 2026-10-07

The alpha.9 tag was an unpublished release candidate. Alpha.10 includes its
companion changes and corrects Linux test-fixture log filename casing.

- Add independently selectable **235 — Baeloth: standard sorcerer spells known
  (major rebalance)** for the planned Challenge Mode. Normalize his BG1 and fresh
  SoD recruitment books against installed known-spell allowances, with Identify
  for the SR level-seven pick and Blindness without SR. Preserve daily cast
  limits, existing readiness, later level-up choices and unrelated fields.
  Install after NPC spellbook writers, including optional SR component 60.
  This is not an unconditional collection default or an existing-save repair.

- Add **236 — Edwin Red Wizard: correct spell slots and removable amulet**.
  Remove inherited bonus slots and the amulet's slot bonus; the selected kit
  supplies its promised +1 alongside the native specialist +1. Both BG2 and
  EET's BG1 amulets can be removed. Cover the EET recruitment template missed
  by Artisan's conversion, without undoing a different selected kit.
  Requires Artisan NPC 5102; install immediately after it and before SR 60.
  Existing saved actors are not rewritten.
- Generate the new slot spell from source and retain unrelated creature/item
  effects. Refuse conflicting older private slot fixes instead of stacking them.
- Keep every alpha.8 option available, with no default or balance changes to
  unrelated components. Collection defaults and download pins are separate.

## v0.2.0-alpha.8 - 2026-09-29

- Add **224 — Evandra: Sorcerer**, restoring the collection's missing class
  preference with a legal starting spellbook for Spell Revisions or vanilla.
  Keep her stored level and XP so recruitment level-ups remain available.
- Add independent **225 — Evandra: Chriz's custom portrait**, using Christopher's
  approved ChatGPT-created artwork. No save editing is required
  for actors already using Evandra's standard portrait resource name.

- Add **611 — Story-based utility XP**: BG1 rewards throughout BG1 and SoD,
  then native BG2 rewards from SoA through ToB. Include the approved EE Fixpack
  correction for BG1/SoD level-16+ locks (155 XP). Use EET campaign flags and
  handle direct starts, reloads and unsupported states without editing saves.
- Keep **610** unchanged as the smooth protagonist-XP alternative, with reciprocal
  installer exclusions. Neither mode uses party-average XP.

- Add optional **630 — Generic artwork for unidentified items**. Unidentified
  items share artwork by item category, including cursed items. Identified copies
  retain their own artwork. No item powers, descriptions, string references or
  saved items are rewritten.
- Independent of Randomiser; ordinary loot randomization remains compatible.
  Choose either this component or Randomiser's cursed-appearance option, not both.
- Windows BG2EE/EET with EEex; native game-code signatures are checked before
  installation and again at startup. Live UI acceptance is still pending.

- Add independent **640 — Legacy UI text compatibility** for LeUI and
  Dragonspear UI. Restore the old `t()` helper through `getUiString` when needed,
  before skin loaders capture it, and preserve any already-working `t()`.
  Install after the UI provider and before Bubb's Spell Menu. No HGO dependency.

- Verify the new components through focused automated and extracted-package
  installer checks. No running-game or save changes were performed for this
  release, and no full collection/live acceptance claim is made.

## v0.2.0-alpha.7 - 2026-09-19

### Fixed

- Fix component **140** rejecting different incoming Mazzy proficiencies and
  component **170** rejecting different Xan HP, levels or proficiency records.
  Explicit recruitment variants now select their authored builds. Mazzy, Xan
  and Fade replace their complete weapon/style allocations; missing, duplicate
  and previously modified proficiencies are normalized without retaining stray
  pips. Incoming XP is preserved and is not used as an identity fingerprint.
- Apply the same policy to Fade **110**, including its authored thief skills.
  Fade and Xan derive split levels from the installed XP tables without
  requiring the original source levels or exact XP values. Xan requires the
  target Eldritch Knight kit, not a particular incoming specialist kit.
  Both conversions clear former dual-class flags and remove identifiable
  previous-kit grants while preserving personal abilities and unrelated effects.
- Skie's narrow skill repair **160/195** transfers the actual Move Silently
  points to Open Locks, instead of recognizing only fixed example allocations.
  Already-transferred skills are unchanged; unrepresentable totals report the
  actual 255-point storage limit.
- Hexxat Fighter/Thief **222** replaces the full proficiency allocation using
  its existing weapon preferences and the installed point budget and caps.
- Share proficiency clearing across these presets and Sarah **190**. Remove
  increment-mode weapon records as well as ordinary pips, while preserving
  EE's repurposed spell-state fields and unrelated effects.
- Fix dispel component **410** rejecting valid casting-first effect layouts,
  including the layout produced by WeiDU's casting-effect helper. Follow actual
  indexes for all effect slices; preserve casting hooks, per-tier effects and
  Keldorn's installed scaling. Yeslick retains the intended 40-level, 1.5x
  hostile-only dispel progression, including when the input uses shared or
  differently arranged effect lists.

These changes have automated installer coverage; native gameplay acceptance
and testing against the reporter's installation remain separate.

## v0.2.0-alpha.6 - 2026-09-16

### Added

- Add optional component **188** (`cbm_yeslick_alaghor`) for the missing BG1
  Fighter/Alaghor recruitment preset. It requires YeslickNPC 1, resolves the
  installed kit and priest-level ability delivery, and preserves the entire
  build apart from the kit field. Install before 199/EET_end and actor creation.
- Respect the vanilla option and reject conflicting custom builds. Preserve
  native level-dependent grants without baking early or duplicate abilities.
- Document a bounded existing-save migration and component-410 tail-patch
  proposal. Neither was applied. Component 410 and continuity 199 are unchanged.

- Add EET actor continuity as **199** for PPG Xan v19 and Yeslick v5. Preserve
  permanent development and the original build, clear imported equipment, and
  use native later-campaign presentation. Install after companion conversions
  and before EET_end; a new game is required.
- Add Safana in Amn v0.5's one-time SoA arrival equipment cleanup as **189**.
- Add Imoen Spellhold party-average XP as **620**, capped at 3M mage XP. Install
  after EEex, EET_end and every IMOEN2.BCS replacer; independent of utility XP 610.
- Preserve public alpha.5 behavior and component numbers, including Sarah Archer
  190, conversions 192-198/220-223, and the private Sarah portrait reservation 191.
  The older unpublished continuity 190 / Safana 191 numbers must not be used.
- Windows packaging includes the WeiDU 249 executable, license/notices, SHA-256
  checksum and per-file contents manifest. Native companion recruitment,
  transition, level-up and save/reload checks remain for the full collection
  candidate; this release does not migrate existing saved actors.

## v0.2.0-alpha.5 - 2026-09-06

### Fixed

- Component `170` resolves Xan's source Enchanter kit through the canonical
  `MAGESCHOOL_ENCHANTER` symbol in installed `KIT.IDS`. The Eldritch Knight
  conversion and CRE kit encoding are unchanged.
- Component `192` accepts a stale count on Viconia's final populated priest
  memorization row when the declared ranges form an unambiguous contiguous
  prefix. It corrects that row and following empty indices to the actual table
  length, preserving every existing memorized spell and flag. Ambiguous ranges
  still fail; class, skill, proficiency, ability and spell-slot policy is unchanged.
- Authored regressions cover both observed stale-range shapes, invalid metadata,
  canonical kit symbols, install scope and byte-exact uninstall restoration.

## v0.2.0-alpha.4 - 2026-09-05

### Added

- Optional Yoshimo Swashbuckler (`220`), plus mutually exclusive Hexxat
  Shadowdancer (`221`), Fighter/Thief (`222`) and Assassin (`223`) choices.
- Installed-table thief-skill allocation and kit resolution support vanilla kits
  or Artisan revisions. Old class abilities are removed selectively; Hexxat's
  vampire powers, equipment and quest state are preserved, and Clara is untouched.
- Fighter/Thief rebuilds levels, HP, THAC0, saves, lore and proficiencies while
  retaining total XP and recruitment level-up opportunities. Extra Domination
  uses retain their original total-XP milestones.
- The public companion guide and focused installer/package acceptance tests.

### Compatibility and verification

- New choices use `220`-`223` to preserve all existing public component IDs.
  The earlier unpublished `190`-`193` draft numbers must not be used for these
  choices. No existing component was renumbered.
- Install after kit/progression changes and before the companion first appears
  in the saved world. EEex and Artisan's Kitpack are optional for these choices.
- Focused synthetic tests cover BG2EE/EET, altered kit rules, wrong/missing data,
  script scope, option exclusion, rollback and byte-exact uninstall. All four
  options also passed disposable installs against copied pristine and modded
  resources. Live recruitment remains untested; a broad live test pass is not
  a release blocker after source review.

## v0.2.0-alpha.3 - 2026-09-05

### Added

- Component `610`, progressive XP for lockpicking, trap disarming and spell
  learning in BG2EE/EET. It keeps early rewards small and approaches native BG2
  rewards using the protagonist's total XP plus a retired dual class's level
  threshold. Multiclass, triple-class and both dual directions share that scale.
- Scribing reaches 1,000 XP per spell level at 440,000 progression XP, including
  low-level catch-up spells learned by newly recruited mages and bards.
- Editable anchors, category multipliers and rounding in `CBMUXPC.lua`; settings
  apply to existing saves after a restart. Final party awards round up to 10 XP
  by default (the tested 732 XP scribing example becomes 740).
- Lua 5.1/LuaJIT regression tests and real WeiDU synthetic install/uninstall
  checks, plus component 610 acceptance from the extracted release package.

### Compatibility and verification

- Component 610 requires EEex. Install after other utility-XP tweaks and launch
  through InfinityLoader. Native XP sharing and caps remain in force.
- In a disposable EET installation, startup, load/save and an actual scribing
  award passed. The maintainer confirmed the test worked. The later rounding
  adjustment is covered by automated tests; live lock/trap awards and the full
  class matrix were not exhaustively tested.
- The native adapter preserves trailing unnamed XPBONUS padding columns and
  rejects interior gaps before writing. The included `docs/utility-xp.md` explains
  the curve, settings, sources and validation limits.
- Source filenames support Linux WeiDU, and the installer test harness supports
  Windows temporary paths containing `~`. The alpha.2 tag failed the latter
  build check and was not published as a release.

## v0.2.0-alpha.1 - 2026-09-04

First public alpha.

### Added

- NPC and collection fixes: Fade Fighter/Thief (`110`), BG1NPC Kivan quest/SCS
  guard (`130`), Mazzy proficiencies (`140`), Skie thief skills (`160`), and EET
  Xan Eldritch Knight reconciliation (`170`).
- Optional Sarah Archer conversion (`190`) with Long Bow 3, Long Sword 1, Short
  Bow 2, Two-Handed Weapon Style 0, and Two-Weapon Style 2. Omitting it leaves a
  normally installed Sarah unchanged.
- Collection-oriented NPC defaults: permanent Viconia Cleric/Thief (`192`),
  Shar-Teel Wizard Slayer (`193`), Kagain Dwarven Defender (`194`), atomic Skie
  Swashbuckler plus skill correction (`195`), Faldorn Avenger (`196`), Dynaheir
  Haste (`197`), and Kivan Archer (`198`).
- Spell and compatibility fixes: Branwen Spiritual Hammer (`400`), Yeslick and
  Keldorn Dispel Magic (`410`), Use Any Item scroll caster level (`430`),
  Ascension/EE Fixpack Slayer transformation (`440`), and SCS/EE Fixpack
  shapechange (`450`).
- Deterministic, allowlisted release packaging with an official pinned WeiDU
  249.00 AMD64 executable, recorded checksums, license text, and package contents.
- Generated-fixture and synthetic-game coverage for component behavior,
  fail-closed guards, idempotence, installer paths, and uninstall restoration.

### Compatibility and collection notes

- Xan component `170` requires Artisan's Kitpack `20000` and Artisan's NPC
  component `20002` first.
- Garrick remains an external collection selection through Artisan's component
  `99001`; no duplicate component is provided here.
- Kagain component `194` should follow Artisan's Kitpack `v1.3.1` when that mod is
  present, preserving the corrected Dwarven Defender Shield Bash grant.
- Components `440` and `450` are independently expressed compatibility patches
  intended to run after their relevant Ascension, SCS, and EE Fixpack components.

### Not included

- Component `191` and the owner's custom Sarah portrait are private/unavailable
  publicly and are not bundled.
- Components `199` and `600` are reserved or deferred and are absent rather than
  exposed as installer-time failure stubs.
- Live-game acceptance has not yet been performed; this alpha's current evidence
  is automated fixture and synthetic-game testing.
