# Rasaad's BG1 quest: restrict forced interactions to the quest areas

Component **136**, label `cbm_rasaad_gamaz_guard`, prevents a misplaced BG1
quest helper from summoning Rasaad or changing/starting his dialogue elsewhere.
It supports BG:EE, BG:EE with SoD, and EET. It needs `RSGAMAZ.BCS`; EEex, SCS,
Spell Revisions, and a particular language are not dependencies.

## Diagnosis

Gamaz's script can move an absent Rasaad to the player's current area, set his
joined dialogue, and force conversations. Three of those blocks lack an area
condition. The entrance monk's `RSDMNK05.BCS` has the same unbounded pull/reset
behavior. Both occur in the clean BG:EE 2.7.3.0 resources, before EET or other
mods are installed.

EET preserves Rasaad across campaigns, so a BG1 helper that becomes active in a
BG2 area can interfere with the same Rasaad who should be in Trademeet. Source
comparison found the missing boundary in vanilla BG:EE, not an EET-added
summoning action. Dialogue file names change during EET import/finalization,
but that does not create the original unrestricted action.

A separate observed problem involved pending Gamaz travel to `OH3100` that
persisted across saves and later activated in another area. The destination
matches his original `EscapeAreaObjectMove` action. The duplication and
persistence of that travel state have not been reproduced or explained. The
[IESDP travel-effect reference](https://gibberlings3.github.io/iesdp/opcodes/bgee.htm#op186)
documents pending travel state and saving risks; that general warning does not
establish the cause of this particular failure.

## Changes and preservation

The component adds conditions to response blocks in two scripts:

| Script | Allowed locations for its forced Rasaad interactions |
|---|---|
| `RSGAMAZ.BCS` | `OH3000`, `OH3010`, or `OH3100` |
| `RSDMNK05.BCS`, if present | `OH3000` |

It identifies `MoveGlobalObjectOffScreen` targeting Rasaad and Rasaad's
`SetDialog`/`SetDialogue` or `StartDialogNoSet` actions by their native action
IDs and target objects. It does not depend on block numbers, exact condition
counts, dialogue names, localized text, or decompiler aliases. Every matching
block is handled, including duplicates and differently weighted responses.

The conditions are inserted directly into compiled BCS before any existing OR
group. All original conditions, response weights, actions and unrelated blocks
retain their exact bytes. An already area-limited interaction may receive a
redundant conjunction with the same allowed locations. A second application
does not duplicate this component's prefix. Scripts without matching
interactions are reported with zero matching blocks and remain unchanged.

There is no chapter cutoff or actor deletion. EET's
[travel policy](https://github.com/Gibberlings3/EET/blob/c26a11a69cd662b768a0cf1f44b3f930b3bf12d7/EET/readme-EET.html#L52)
allows returning to discovered campaign areas; this component does not impose
a new restriction on backtracking. It also does not assert that every unfinished
BG1 quest can be completed in every later campaign state.

The component does not modify CRE/DLG files, travel actions/effects, quest
variables, rewards, equipment, or saves. It prevents the proved off-map Rasaad
interference, not the separate travel malfunction or every possible interaction
from another mod.

## Installation and existing saves

Install after mods that change these scripts. Both EET's intermediate BG1
dialogue names and its merged names are supported. Installing after EET
finalization is also supported; the component makes no dialogue changes.

Missing `RSGAMAZ.BCS` or `RSDMNK05.BCS` is logged without aborting or skipping
installation, and each script is handled independently. Unreadable or damaged
scripts are skipped individually (`is too damaged to write`) without modifying
their bytes or affecting the sibling script. Uninstalling restores the previous
resource bytes.

After loading with the patched resources, the new conditions govern future
evaluations of these scripts. Already queued actions, misplaced Rasaad actors,
changed dialogue assignments, and saved pending travel effects are not undone.
Existing corruption needs a separately scoped save repair. Do not overwrite
resources or reinstall mods while the game is running.

## Validation

Real WeiDU 249 tests run in disposable synthetic games. They cover BG:EE BIF
resources, EET override resources before and after dialogue-name merging,
IDS aliases, extra/reordered conditions and actions, multiple response weights,
non-Rasaad targets, LF/CRLF, already-patched input, missing/malformed resources,
optional monk handling, rollback, repeat installation, and byte-exact uninstall.
The optional SR case adds a marker and unrelated spell resource to verify
independence and preservation; it is not a full Spell Revisions installation.

The generated predicates accept all three Gamaz quest areas and reject unrelated
BG1, SoD, and SoA areas. Copied native 2.7.3.0 resources are also exercised without
writing to their source installation. All 14 focused test methods passed on
2026-10-31 (13 synthetic cases and the separate native-resource case). Four
component/catalog checks and seven package-builder checks also passed. These are
installer, predicate, and preservation checks, not live-engine acceptance.

The general patch still needs an isolated 2.7.3.0 engine test: exercise each
legitimate quest interaction; place each helper in an unrelated area with
Rasaad absent; verify that Rasaad stays in place with his dialogue unchanged;
then save/reload. Reproduce the original pending-travel failure separately
before changing travel behavior. Successful manual loading of an independently
repaired save does not validate this component.
