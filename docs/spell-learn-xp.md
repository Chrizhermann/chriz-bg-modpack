# Once-Per-Spell Learning XP (`cbm_once_per_spell_learn_xp`)

Component **710** (`cbm_once_per_spell_learn_xp`) is an optional **Challenge Mode** rule that prevents a single character from earning spell-learning experience (`opcode 147`, `CGameEffectLearnSpell::ApplyEffect` → `CInfGame::AddPartyXP`) more than once for the same spell across **BG:EE (including Siege of Dragonspear)**, **BG2:EE**, **EET**, and **IWD:EE**.

## Behavior

| Scenario | Vanilla Engine | With Component `710` |
|---|---|---|
| First-time learning of a spell | Awards normal XP | **Awards normal XP** |
| Learn → Erase → Re-learn the same spell on the same character | Awards XP again | **Spell re-learned; duplicate XP skipped** |
| Erase a starting, chargen, or NPC-joined spell → Re-learn from scroll | Awards XP | **Spell re-learned; duplicate XP skipped** |
| Duplicate `opcode 147` while the spell is already known | Awards XP again | **Duplicate XP skipped** |
| Failed scroll-learning roll | No XP awarded | **Spell remains uncredited; next success awards XP** |
| Second mage or bard learning the same spell for *their* first time | Awards normal XP | **Awards normal XP** |
| Repeatable innate removal (`opcode 172` / `RemoveKnownSpellInnate`) | N/A | **Ignored in assembly (never tracked)** |

Re-learning a spell into the spellbook itself remains completely intact: normal Intelligence roll, scroll consumption, and `AddKnownSpell*` proceed unchanged; only the duplicate `CInfGame::AddPartyXP` call is skipped.

---

## Requirements & Configuration

- **Target engines:** Windows x64 **2.7.3.0** (`BG:EE / SoD`, `BG2:EE / EET`, `IWD:EE`) plus backward compatibility for **BG2:EE / EET 2.6.6.0**.
- **EEex:** Requires **EEex v1.2.0** (Lua 5.2) or **v1.3.1** (LuaJIT). Launch through `InfinityLoader.exe`.
- **Installer behavior (`We Overwrite`):** If `override/M___EEex.lua` is present, component `710` copies `chriz-bg-modpack/spell-learn-xp/m_czsxp.lua` to `override/M_CZSXP.lua`, overwriting any prior copy cleanly. If `override/M___EEex.lua` is absent, WeiDU prints one notice and leaves `M_CZSXP.lua` uninstalled without failing the install.
- **No `UI.MENU` edits and zero per-tick/idle overhead:** Only hooks the exact spell-learning XP and known-spell removal paths; coexists cleanly with Component `470` (`M_CZSL.lua`), Component `709` (Container QoL), and scaling utility XP (`610` / `611`) in any load order.
- **Challenge Mode toggle:** Respects `Baldur.lua` `[Challenge Mode] OncePerSpellLearnXP` (default `1`) and `_G.CBRCHM.IsActive()` when Rebalance Component `370` is installed. Spells learned or erased while toggled off are still recorded so toggling the rule off cannot launder duplicate scribing XP.
- **Save persistence (including `LeaveParty` / `JoinParty` & re-spawned companions):** Tracks credited resrefs per character using two layers under the EEex sprite marshal handler `"CZSXP"` (`EEex_GetUDAux(sprite)["CZSXP"]`):
  1. **Direct sprite ledger:** Stored inside the character's own marshalled `CRE V1.0` both while in the party and while dismissed (`LeaveParty()`).
  2. **Companion Death-Variable mirror (`actors`):** Also mirrored by non-generic `m_scriptName` (excluding clones and generic names such as `CHARBASE`, `NONE`, `COPY`, `FAMILIAR`, `DEFAULT`, `PC`, `CHARGEN`) inside Player1's `"CZSXP"` marshal payload, so even if a hub script or campaign transition destroys and re-spawns a brand-new `.CRE` for the same companion, previously credited/erased spells stay tracked. All persisted flags are integer `1` (never Lua booleans), temporary preview/clone copies (`EEex.IsMarshallingCopy()`) and untouched characters export `{}`, and the session DV map clears on game destruction/reload.

---

## Runtime Safety

At game initialization, `override/M_CZSXP.lua` verifies `EEex_Active`, checks all required EEex/InfinityLoader APIs, matches the supported PE `TimeDateStamp` + `SizeOfImage`, locates `CGameEffectLearnSpell::ApplyEffect` (without matching or guarding `fnLearn + 0x12B..0x181` owned by Component `470`) and `CGameSprite::RemoveKnownSpell` via unique patterns, validates all byte guards, allocates a 32-byte scratch buffer and trampolines prior to touching executable code, verifies every `E9` displacement and trailing `NOP`, and rolls back all modified bytes via `EEex_WriteU8` on any error. On any Lua fault inside the XP gate, it fails soft and preserves the native XP award.

---

## Automated Verification

Covered offline in `tests/test_once_per_spell_learn_xp.py`, `tests/test_once_per_spell_learn_xp_real_exes.py`, and `tests/test_release_new_components.py`:

- Lua 5.1, Lua 5.2, and LuaJIT 2.1 startup, missing-API no-ops, PE/guard-byte/pattern rejection, fault-injection rollback, and idempotent reloads.
- Full gameplay logic & marshal round-trip checks (first learn, erase/re-learn, pre-existing spell erase/re-learn, duplicate `op147`, failed roll, per-character separation, 8-char non-NUL-terminated `CResRef`, `IsMarshallingCopy()`, numeric-only flags, and toggle-laundering protection).
- Keystone + Unicorn x64 emulation of all four trampolines verifying 16-byte stack alignment, callee-saved register preservation, `AddPartyXP` skip vs allow, Priest/Mage vs Innate offset filtering, and simultaneous coexistence with Component `470` (`m_czsl.lua`) in both load orders.
- Local verification against Steam `2.7.3.0` (`BG:EE`, `BG2:EE`, `IWD:EE`) and `BG2:EE 2.6.6.0` executables when present.
- Real WeiDU `249.00` parse-check, install (with and without EEex), `We Overwrite` reinstall, and byte-exact uninstall across synthetic `BG:EE`, `BG2:EE`, `EET`, and `IWD:EE` games plus extracted release archive verification.
