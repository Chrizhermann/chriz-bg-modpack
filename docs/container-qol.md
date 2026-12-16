# Container Quality of Life (`709`, `cbm_container_qol`)

Adds seamless quality-of-life interactions directly inside **party-owned inventory containers** (Scroll Cases, Bags of Holding, Potion Cases, Gem Bags, Ammo Belts) across **BG:EE, SoD, BG2:EE, EET, and IWD:EE (`2.7.3.0`, EEex `v1.2.0` & `v1.3.1`)** without modifying `UI.MENU` on disk or adding TLK strings.

## Strict Own-Inventory Security Gate

All Component `709` features activate **only** when the active `STORE_BUYSELL` panel is an open container that actually belongs in a party member's inventory (`m_nStoreType == 5`, `m_pBag == nil`, `storeScreen:IsCloseBagButtonClickable() == false`, party proprietor/none, container resref owned in portrait slots `0..5` `0..38`, `WORLD_CONTAINER` closed). It **never** activates in merchant shops, fences, bags opened inside a merchant window, unbought containers, or world/ground containers.

## Features

1. **Direct Write Magic from Containers:** Right-click any identified arcane scroll inside an own Scroll Case or Bag of Holding and click **Write Magic** (`Write Magic` / `Zauber schreiben`) directly from the description screen — even when your character's 16-slot backpack is completely full. Enforces all vanilla rules (`INTMOD.2DA` max spell level, max spells per level, learn roll, active Mage/Bard spellbook and inactive dual-class check, specialist opposed schools, already-known refusal without consuming the scroll, and Component `470` `m_czsl.lua` compatibility), plays native sounds (`GAM_44` / `EFF_M10`), and refreshes the container cleanly via `CStore::CompressItems`.
2. **Live Scroll Status Highlighting:** Identified arcane scrolls inside party containers display live learn-status icons and labels for the currently selected portrait character and update immediately when switching portraits:
   - Green (`STORTIN3`) + `• Learnable` / `• Lernbar`
   - Normal tint + `• Known` / `• Bekannt`
   - Red (`STORTINT`) + `• Barred` / `• Gesperrt`
   - Normal tint + `• INT/Max` (INT too low or spell level cap reached)
3. **Direct Identify Inside Containers:**
   - **Passive Lore:** Right-clicking an unidentified container item automatically identifies it in place whenever the selected character's Lore meets or exceeds the item's Lore requirement.
   - **Identify Dialog (`Spell` / `Scroll`):** Clicking the left **Identify** button opens stock `ITEM_IDENTIFY` in place, supporting both memorized *Identify* (`SPWI110`) and *Identify* scrolls (`SCRL75`) from the character's backpack (`15..34`) or directly from inside the open container itself.
4. **Out-of-Combat Potions & Single-Use Stat Tomes:** Right-clicking identified potions or single-use self stat tomes (such as `BOOK03`–`BOOK08`) inside an own container allows drinking/reading directly **only when out of combat and outside cutscenes**. During combat or cutscenes the button is strictly disabled.
5. **Store All (`Alle einlagern` / `Store All`):** Adds a stock-styled button inside own containers to move valid non-bag items from the selected character's backpack into the container while respecting container slot capacity and honoring any active [Default UI Search (`706`)](default-ui-search.md) filter.

## In-Game Toggle & Uninstall

- Can be toggled live under **Options -> EEex -> Container QoL / Behälter-Komfort** (saved to `Baldur.lua`).
- Safe to uninstall cleanly; removes only `override/M_CZBAG.lua`, `override/CZBAG.lua`, and `override/CZBAG.menu`.
