# Component 706 — Default UI Search (`cbm_default_ui_search`)

Purist Default UI search bars for **BG:EE, SoD, BG2:EE, EET, and IWD:EE (`2.7.3.0` + EEex)** without patching `UI.MENU` on disk and without altering the classic Infinity Engine look.

## Features

1. **Inventory + Party-Wide & Closed-Bag Search (`INVENTORY` + `CZSRC_INV`):**
   - Adds a single carved-stone magnifying-glass button (`CZSRCSB.BAM`, `50×52`) into BioWare's unused pre-carved stone recess at `(458..465, 154)` on BG:EE / SoD / BG2:EE / EET (or `(462, 361)` on IWD:EE where `(464, 154)` holds the second color swatch), plus `Ctrl+F` / `Esc`.
   - Keeps the normal Inventory view 99 % vanilla until opened.
   - Searches equipped slots, quick slots, backpacks, **closed holding containers** (*Bag of Holding*, *Ammo Belt*, *Potion Case*, *Scroll Case*, *Gem Bag*, and modded containers) across all **6 party members** (`EEex_Sprite_GetInPortrait(0..5)`), plus the active character's visible ground pile (`ground0..7`).
   - Dims non-matching occupied slots (`ignoreEvents` keeps drag-and-drop and right-click inspect native) and highlights matching slots and bags containing matches with native `STONSLOT` frame `2`.
   - Supports **1-click companion jump** (`Select Owner`) and **direct bag opening** (`Open Bag`), which switches to the owner if needed, opens the container via `Infinity_OpenInventoryContainer`, and pre-fills the container search bar.
   - Respects identification flags (`flags & 1`): unidentified items are searched and displayed only under their generic unidentified name.
2. **Shops & Open Holding Containers (`STORE_BUYSELL` + `CZSRC_STO`):**
   - Adds sunken dark-stone search inputs above both the store/container list (`store.storeItems`) and the party inventory/sell list (`store.groupItems`), shifting the lists down by `28 px` at runtime.
   - Covers every merchant shop and every opened holding container with `origIndex` remapping on `SelectStoreItem`, `SetStoreItemCount`, `SelectGroupItem`, and `SetGroupItemCount`, preserving multi-select, stack splitting, right-click descriptions, buying, selling, and Modpack `701` (*Merchant Vigilance & Store Stealing*).
3. **Zero Idle Cost & Overhaul Skin Guard:**
   - Zero world-screen or combat hooks; `0.0 ms` idle cost when Inventory/Store screens are closed.
   - Automatically stays inactive if an overhaul skin (`Infinity UI++`, `Dragonspear UI++`, or non-864×710 `LeUI`) replaced the Default UI.
