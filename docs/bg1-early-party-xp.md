# Early-party XP in BG1 and Shadows of Amn

Component **695** rewards recruiting companions early. It applies to shared XP
in BG1 and Shadows of Amn on Windows with EEex (BG:EE, BG2:EE and EET).
Solo play, Siege of Dragonspear, Throne of Bhaal, Black Pits and the tutorial
keep their normal awards. The SoA extension ships in v0.2.0-alpha.43.

## What each character earns

Each additional living member adds the percentage below to the original party
reward. The game divides the resulting pool among living members. Each member
uses their own XP tier, so two characters can earn different shares of one kill.

| Campaign | Total XP of this character | Added per extra living member | Share of a 6,000 XP award with six alive |
| --- | ---: | ---: | ---: |
| BG1 | Below 16,000 | 70% | 4,500 |
| SoA | Below 500,000 | 70% | 4,500 |
| SoA | 500,000 to 1,249,999 | 35% | 2,750 |
| Either | At or above the last threshold | 0% | 1,000 |

These examples assume the award stays in one tier. A character with 497,750
XP in SoA uses half of that award to reach 500,000 (+2,250). The second half
earns 1,375 at the reduced rate. The character receives 3,625 XP in total.
At the final threshold, only the bonus can be clipped. A character at
1,249,999 XP still receives the entire 1,000 XP regular share.

- Each pool is rounded before division. Remaining points go to living portraits
  in order. The party message shows the sum of the actual shares.
- Total XP includes banked XP and the retired class of dual-class characters.
  Multiclass XP counts once. Switching classes never restarts the bonus.
- The SoA rate depends on current XP, regardless of whether the party played
  or skipped SoD or started directly in SoA. Chapter caps still govern usable
  XP. Any excess stays subject to normal banking.
- The boost applies only to awards through `CInfGame::AddPartyXP`, including
  shared kill and quest XP. Direct awards and one-time recruitment XP stay
  unchanged. Other party members never surrender XP to pay for the bonus.

## Existing installations

The original WeiDU label `cbm_bg1_early_party_xp` and file name stay the same.
For a game with 695 already installed, close the game and launcher, back up
your saves and `override/M_CZXPBG.lua`, then replace that file with the updated
runtime and restart with EEex. The next shared award uses the new rules, even
on an existing save. There is no retroactive XP or change to recruitment.
Restoring the old file restores the old rules for future awards. Load the
pre-update save to undo XP already earned. Install 695 through WeiDU if it
was never installed.

## Technical notes

- EET uses campaign `BG1` in chapters 0 through 7 and `SOA` in chapters 13
  through 19 with `ENDOFBG1=2` or a direct SoA start. Standalone BG2:EE can
  use an unnamed campaign in chapters 1 through 7. The presence of EET's
  `BGSTARTA.2DA` rules out that standalone path, including in mod areas.
- For duals, the retired class contributes the greater of its level threshold
  and the recorded old-class total. The runtime reads the installed XP table
  and includes stock fallback thresholds through the last bonus tier.
- The installer writes `override/M_CZXPBG.lua` when EEex is present. Without
  EEex it prints a notice and leaves the game files alone.

## SoA lab checks (2027-01-02)

The labs used separate existing BG2:EE and EET saves on 2.7.3.0 with EEex
1.3.1. XP and chapter values were controlled to exercise the thresholds.

- Standalone BG2:EE in chapter 1 reported an empty campaign name. Three
  living members gained 4,800, 3,400 and 2,000 from a 6,000 XP award.
  A second case checked crossing both thresholds and retaining base XP.
- In EET the same 6,000 XP gave four members 1,500 each before the update.
  After the update the protagonist and Edwin gained 4,650 each. Imoen gained
  3,075 with 460,000 active XP and 40,000 from her retired class. Cernd
  gained 1,500 with 1,250,000 total XP including banked XP. The same split
  held in chapters 13, 14 and 15 as the usable XP cap changed.
- Both games preserved direct awards and the new split after saving, exiting
  and reloading. Restoring the old Lua file in EET kept earned XP and
  restored the original split on the next award.

These checks cover XP mechanics. Campaign pacing still needs playtesting.

## Previous BG1 verification (alpha.19)

- Covered offline in `tests/test_bg1_early_party_xp.py` and `tests/test_release_new_components.py`:
  - Lua 5.1 / Lua 5.2 / LuaJIT 2.1 math, rounding, remainder distribution, portrait-slot mapping with dead intermediate slots, per-character `16,000` clipping, dual-class (`old + new`) total XP for both protagonist and companions, `CBMBank.old.total` integration, and campaign/area gating.
  - Native PE/byte guard validation, real `EEex v1.3.1` `EEex_PreprocessAssembly` + Keystone x64 assembly & Unicorn CPU emulation of both trampolines and `CBM_BG1EarlyPartyXP_Plan` call contract, rollback on injected JIT/write failures, and real `2.7.3.0` / `2.6.6.0` PE binary checks (plus `IWD:EE` rejection).
  - Real WeiDU 249.00 install, `We Overwrite` reinstall, missing-EEex clean no-op, BG2:EE exclusion, extracted release-ZIP acceptance, and byte-exact uninstall restoration.
- Covered live in quiet labs (`2026-11-27`, hidden desktop, `tripped=false`, `max_job_audio_peak=0.0`, `27/27` checks passed):
  - **Standalone `BG:EE 2.7.3.0` + `EEex v1.3.1` (`6/6`):** hook installed on build `0x6A18D6DC`, empty `CAMPAIGN.2DA` (`m_sCurrentCampaign == ""`) recognized in `AR2600`, `N = 1` solo `+100`, `N = 2` `+85/+85`, `16,000` cap clips protagonist bonus while companion receives full `+170`, `ENDOFBG1=1` disables boost (`+50/+50`).
  - **`EET 2.7.3.0` + `EEex v1.3.1` (`21/21` across 3 runs):** standalone `N = 2..6` (`+85/+85`, `7 -> +6/+6`, `+80×3`, `+78/+78/+77/+77`, `+76×5`, `+75×6`), dead intermediate slot `1` exclusion (`[80, 0, 80, 80]`), `16,000` cap clipping for protagonist/companion/both, live dual-class `XPLEVEL.2DA` threshold resolution (`Fighter 5 -> Mage 1` and `Thief 4 -> Mage 1`), `AddXPObject` untouched, `ENDOFBG1=1` / `CHAPTER=8` / SoD campaign (`campaign == "SOD"`) gating, and full coexistence with Challenge Mode `650` + `652` (`chapter_caps` `CH1` `16,000` gate: `+85/+85` below cap with `0` banked; at `15,950` + `200` gives protagonist exact `100` base share -> `16,050` total, `16,000` usable, `50` banked, `0` bonus XP pushed to bank, companion `+170`).
