"""Component 680: EET story-consistent campaign boundaries and SoD backtracking.

Real WeiDU compiles synthetic EET scripts and installs component 680 into
disposable synthetic games (plus overrides, We Overwrite mutations, and corrupt
single-file isolation). No external game paths are touched.
"""

from __future__ import annotations

import shutil
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.test_utility_xp_installer import (
    MOD_NAME,
    ROOT,
    SETUP_NAME,
    WEIDU,
    ONE_EMPTY_STRING_TLK,
    _file_tree,
    _is_weidu_artifact,
    _write_key_and_bif,
)


COMPONENT = 680

IDS_FILES = {
    "ACTION.IDS": """1 ActionOverride(O:Actor*,A:Action*)
30 SetGlobal(S:Name*,S:Area*,I:Value*)
36 Continue()
108 EscapeAreaMove(S:Area*,I:X*,I:Y*,I:Face*DIR)
111 DestroySelf()
244 SaveLocation(S:Area*,S:Global*,P:Point*)
253 ContainerEnable(O:Object,I:Bool*BOOLEAN)
316 SoundActivate(O:Object*,I:State*BOOLEAN)
328 RemoveMapNote(P:Position*,I:STRREF*)
332 AddAreaFlag(I:Type*AREAFLAG)
333 RemoveAreaFlag(I:Type*AREAFLAG)
367 SetWorldmap(S:Worldmap*)
373 AddWorldmapAreaFlag(S:Area*,I:Type*WMPFLAG)
374 RemoveWorldmapAreaFlag(S:Area*,I:Type*WMPFLAG)
394 MoveContainerContents(S:Container1*,S:Container2*)
""",
    "TRIGGER.IDS": """0x400F Global(S:Name*,S:Area*,I:Value*)
0x4018 Range(O:Object*,I:Range*)
0x4023 True()
0x4034 GlobalGT(S:Name*,S:Area*,I:Value*)
0x4035 GlobalLT(S:Name*,S:Area*,I:Value*)
0x4037 StateCheck(O:Object*,I:State*State)
0x4043 InParty(O:Object*)
0x407D IsOverMe(O:Object*)
0x407E AreaCheck(S:ResRef*)
0x4089 OR(I:OrCount*)
0x40A5 Name(S:Name*,O:Object*)
0x40D3 InPartyAllowDead(O:Object*)
0x40E0 NextTriggerObject(O:Object*)
0x40E5 Switch(S:Global*,S:Area*)
""",
    "OBJECT.IDS": "1 Myself\n",
    "BOOLEAN.IDS": "5\n0 FALSE\n1 TRUE\n",
    "WMPFLAG.IDS": "4\n1 VISIBLE\n2 ENABLED\n4 EXPLORABLE\n8 EXPLORED\n",
    "AREAFLAG.IDS": "33\n64 NOTRAVEL\n",
    "STATE.IDS": "IDS V1.0\n0x00000FC0 STATE_REALLY_DEAD\n",
    "DIR.IDS": "IDS\n0 S\n2 SW\n4 W\n6 NW\n8 N\n10 NE\n12 E\n14 SE\n",
}


def make_are(area_type: int = 0) -> bytes:
    buf = bytearray(0x11C)
    buf[0:8] = b"ARE V1.0"
    struct.pack_into("<H", buf, 0x48, area_type)
    return bytes(buf)


def build_wmp(
    areas: list[tuple[str, int, int, int]],
    links: list[tuple[str, int, str, str, int, int]],
    *,
    links_before_areas: bool = False,
) -> bytes:
    """Build a valid WMAP V1.0 binary buffer with explicit N/W/S/E link slots."""
    name_to_idx = {name.upper(): i for i, (name, _, _, _) in enumerate(areas)}
    per_area_dir: list[list[list[bytes]]] = [[[] for _ in range(4)] for _ in areas]
    for src, d, dst, entry, time_h, def_e in links:
        rec = bytearray(0xD8)
        struct.pack_into("<I", rec, 0x00, name_to_idx[dst.upper()])
        eb = entry.encode("ascii")[:32]
        rec[0x04 : 0x04 + len(eb)] = eb
        struct.pack_into("<II", rec, 0x24, time_h, def_e)
        per_area_dir[name_to_idx[src.upper()]][d].append(bytes(rec))

    link_records: list[bytes] = []
    area_records = bytearray()
    for i, (name, flags, x, y) in enumerate(areas):
        arec = bytearray(0xF0)
        nb = name.upper().encode("ascii")[:8]
        arec[0x00 : len(nb)] = nb
        struct.pack_into("<IIII", arec, 0x30, flags, 0, x, y)
        struct.pack_into("<ii", arec, 0x40, -1, -1)
        for j in range(4):
            li = len(link_records)
            nl = len(per_area_dir[i][j])
            struct.pack_into("<II", arec, 0x50 + j * 8, li, nl)
            link_records.extend(per_area_dir[i][j])
        area_records.extend(arec)

    links_blob = b"".join(link_records)
    base = 0x10 + 0xB8
    if links_before_areas:
        lo = base
        ao = base + len(links_blob)
        body = links_blob + bytes(area_records)
    else:
        ao = base
        lo = base + len(area_records)
        body = bytes(area_records) + links_blob

    file_hdr = struct.pack("<8sII", b"WMAPV1.0", 1, 0x10)
    map_hdr = bytearray(0xB8)
    struct.pack_into("<IIII", map_hdr, 0x20, len(areas), ao, lo, len(link_records))
    return file_hdr + bytes(map_hdr) + body


def parse_wmp(data: bytes) -> tuple[list[tuple[str, int, int, int]], dict[tuple[str, int], list[tuple[str, str, int, int]]]]:
    assert data[:8] == b"WMAPV1.0"
    mcnt, moff = struct.unpack_from("<II", data, 0x08)
    assert mcnt >= 1
    na, ao, lo, lc = struct.unpack_from("<IIII", data, moff + 0x20)
    areas = []
    for i in range(na):
        off = ao + i * 0xF0
        name = data[off : off + 8].split(b"\x00", 1)[0].decode("ascii").upper()
        flags, _, x, y = struct.unpack_from("<IIII", data, off + 0x30)
        areas.append((name, flags, x, y))
    edges: dict[tuple[str, int], list[tuple[str, str, int, int]]] = {}
    for i, (src, _, _, _) in enumerate(areas):
        off = ao + i * 0xF0
        for j in range(4):
            li, nl = struct.unpack_from("<II", data, off + 0x50 + j * 8)
            assert li + nl <= lc
            lst = []
            for k in range(nl):
                loff = lo + (li + k) * 0xD8
                tidx = struct.unpack_from("<I", data, loff)[0]
                ent = data[loff + 4 : loff + 0x24].split(b"\x00", 1)[0].decode("ascii")
                t, de = struct.unpack_from("<II", data, loff + 0x24)
                lst.append((areas[tidx][0], ent, t, de))
            edges[(src, j)] = lst
    return areas, edges


SCRIPTS = {
    "BG2600": """IF
  Global("K#NewGame","BG2600",0)
THEN
  RESPONSE #100
    SetGlobal("K#NewGame","BG2600",1)
    RemoveWorldmapAreaFlag("AR0020",ENABLED)
    Continue()
END
""",
    "BDCUT08": """IF
  True()
THEN
  RESPONSE #100
    SetWorldmap("WORLDMAP")
    RemoveWorldmapAreaFlag("BG0100",12)
    RemoveWorldmapAreaFlag("BG0900",12)
END
""",
    "BDDEBUG": """IF
  Global("bd_debug_change_wmp","global",1)
THEN
  RESPONSE #100
    SetGlobal("bd_debug_change_wmp","global",0)
    SetWorldmap("WORLDMAP")
    RemoveWorldmapAreaFlag("BG0100",12)
END
""",
    "AR0602": """IF
  !Global("ENDOFBG1","GLOBAL",0)
  Global("K#NewGame","AR0602",0)
THEN
  RESPONSE #100
    SetGlobal("K#NewGame","AR0602",2)
    RemoveWorldmapAreaFlag("BD0010",15)
    AddWorldmapAreaFlag("AR0020",ENABLED)
END
IF
  Global("ENDOFBG1","GLOBAL",0)
  Global("K#NewGame","AR0602",0)
THEN
  RESPONSE #100
    SetGlobal("K#NewGame","AR0602",1)
    RemoveWorldmapAreaFlag("BG4800",ENABLED)
END
""",
    "AR4000": """IF
  Global("K#NewGame","AR4000",0)
  Global("ENDOFBG1","GLOBAL",0)
THEN
  RESPONSE #100
    SetGlobal("K#NewGame","AR4000",1)
    AddWorldmapAreaFlag("AR4000",EXPLORED)
    RemoveWorldmapAreaFlag("AR0020",ENABLED)
END
""",
    "BD1000": """IF
  Global("K#CleanAreaNote","BD1000",0)
  OR(3)
    GlobalGT("Chapter","GLOBAL",8)
    StateCheck("Baeloth",STATE_REALLY_DEAD)
    InPartyAllowDead("Baeloth")
THEN
  RESPONSE #100
    RemoveMapNote([2000.540],267515)
    SetGlobal("K#CleanAreaNote","BD1000",1)
    Continue()
END
IF
  Global("K#CleanArea","BD1000",0)
  GlobalGT("Chapter","GLOBAL",8)
THEN
  RESPONSE #100
    ActionOverride("BDMIZHEN",DestroySelf())
    ActionOverride("BDBANNO",DestroySelf())
    ActionOverride("BDTCRWD1",DestroySelf())
    SetGlobal("K#CleanArea","BD1000",1)
    Continue()
END
""",
    "BD7100": """IF
  Global("K#CleanArea","BD7100",0)
  GlobalGT("Chapter","GLOBAL",9)
THEN
  RESPONSE #100
    ActionOverride("BDBELEGA",DestroySelf())
    SetGlobal("K#CleanArea","BD7100",1)
    Continue()
END
""",
    "BD2000": """IF
  Global("K#CleanArea","BD2000",0)
  GlobalGT("Chapter","GLOBAL",9)
THEN
  RESPONSE #100
    ActionOverride("BDBENCE",DestroySelf())
    SetGlobal("K#CleanArea","BD2000",1)
    Continue()
END
""",
    "BD2100": """IF
  True()
THEN
  RESPONSE #100
    Continue()
END
""",
    "BD3000": """IF
  Global("bd_plot","global",402)
THEN
  RESPONSE #100
    SetGlobal("bd_plot","global",405)
    RemoveWorldmapAreaFlag("BD5000",6)
    RemoveWorldmapAreaFlag("BD7400",6)
    RemoveWorldmapAreaFlag("BD2000",6)
    RemoveAreaFlag(NOTRAVEL)
END
""",
    "BD4000": """IF
  Global("K#CleanAreaBG2","BD4000",0)
  GlobalGT("Chapter","GLOBAL",13)
THEN
  RESPONSE #100
    RemoveAreaFlag(NOTRAVEL)
    SetGlobal("K#CleanAreaBG2","BD4000",1)
    Continue()
END
IF
  Global("bd_battle","global",1)
THEN
  RESPONSE #100
    AddWorldmapAreaFlag("BD5000",6)
    AddWorldmapAreaFlag("BD7400",6)
    AddWorldmapAreaFlag("BD2000",6)
    AddAreaFlag(NOTRAVEL)
END
""",
    "BDPARTY": """IF
  Global("bd_npc_camp","locals",1)
  Name("minsc",Myself)
  Switch("bd_npc_camp_chapter","global")
  OR(2)
    !Range("ff_camp",999)
    !TriggerOverride("ff_camp",IsOverMe("minsc"))
THEN
  RESPONSE #2
    EscapeAreaMove("bd1000",100,200,E)
  RESPONSE #3
    EscapeAreaMove("bd7100",300,400,NW)
  RESPONSE #4
    EscapeAreaMove("bd3000",500,600,S)
END
IF
  GlobalLT("bd_npc_camp","locals",2)
  Global("bd_joined","locals",0)
  Name("minsc",Myself)
  TriggerOverride("ff_camp",IsOverMe("minsc"))
  Switch("bd_npc_camp_chapter","global")
THEN
  RESPONSE #2
    SetGlobal("bd_npc_camp","locals",2)
    SaveLocation("LOCALS","bd_default_loc",[100.200])
  RESPONSE #3
    SetGlobal("bd_npc_camp","locals",2)
    SaveLocation("LOCALS","bd_default_loc",[300.400])
END
""",
    "BDFIST": """IF
  GlobalGT("Chapter","GLOBAL",13)
THEN
  RESPONSE #100
    DestroySelf()
END
""",
}


def compile_bafs(weidu: Path, root: Path, bafs: dict[str, str]) -> None:
    staging = root / "_baf_stage"
    staging.mkdir(exist_ok=True)
    args = [str(weidu), "--no-auto-tp2", "--noautoupdate", "--no-exit-pause", "--log", str(staging / "weidu.log"), "--game", str(root), "--use-lang", "en_us"]
    for name, text in bafs.items():
        p = staging / f"{name.lower()}.baf"
        p.write_text(text, encoding="utf-8")
        args.append(str(p))
    args.extend(["--out", str(root / "override")])
    res = subprocess.run(args, cwd=root, capture_output=True, text=True, timeout=60, check=False)
    out = res.stdout + res.stderr
    assert res.returncode == 0 and "ERROR" not in out, out
    shutil.rmtree(staging)


def decompile_bcs(weidu: Path, root: Path, name: str) -> str:
    with tempfile.TemporaryDirectory(prefix="cbm-ewp-dec-") as td:
        bcs = root / "override" / f"{name.lower()}.bcs"
        res = subprocess.run(
            [str(weidu), "--no-auto-tp2", "--noautoupdate", "--no-exit-pause", "--log", str(Path(td) / "weidu.log"), "--game", str(root), "--use-lang", "en_us", str(bcs), "--out", td],
            cwd=root, capture_output=True, text=True, timeout=60, check=False,
        )
        out = res.stdout + res.stderr
        assert res.returncode == 0 and "ERROR" not in out, out
        return (Path(td) / f"{name.lower()}.baf").read_text(encoding="utf-8")


DEFAULT_AREAS = [
    ("BG0100", 3, 117, 1446),
    ("BG0900", 3, 755, 1492),
    ("BG4800", 3, 949, 2070),
    ("AR10PB", 2, 1600, 1100),   # NTotSC BG1 mod area via table
    ("MODBG1", 2, 1650, 2600),   # Unlisted mod area marked BG1AREA in .ARE
    ("MODNBR", 2, 1700, 2600),   # Unlisted mod area classified by neighbor BG4800 -> BG1
    ("BD1000", 0, 882, 1252),
    ("BD2000", 0, 1059, 1083),
    ("BD3000", 3, 556, 941),
    ("BD4000", 3, 541, 765),
    ("BD5000", 0, 759, 848),
    ("BD7000", 0, 809, 1223),    # Hidden by SoD Remix 210
    ("BD7100", 0, 1059, 1196),
    ("BD7200", 2, 1172, 1116),
    ("BD7300", 0, 589, 852),
    ("BD7400", 0, 831, 931),
    ("WIBH13", 0, 620, 990),     # Blackhearts SoD area linked to BD3000
    ("AR0020", 3, 359, 2502),
    ("AR0700", 3, 172, 2623),
    ("C0AUR1", 2, 410, 2550),    # Aura SoA area
    ("AR3000", 3, 772, 2923),    # Watcher's Keep (SHARED_SOA_TOB)
    ("AR4000", 3, 870, 3007),
    ("AR5203", 0, 1100, 3200),
    ("AR6400", 0, 1306, 3173),
]

DEFAULT_LINKS = [
    ("BG4800", 0, "AR0020", "ExitNE", 8, 1),
    ("BG4800", 0, "MODNBR", "", 2, 1),
    ("AR0020", 0, "BG4800", "CDEastExit", 8, 1),
    ("AR0020", 0, "AR3000", "EXITSW", 5, 4),
    ("BG0900", 0, "BD1000", "ExitSW", 4, 1),
    ("BD1000", 0, "BG0900", "Exit1400", 4, 1),
    ("BD3000", 0, "WIBH13", "ExitW", 2, 1),
    ("BD7400", 0, "BD5000", "EXITNE", 2, 2),
    ("AR3000", 3, "AR0020", "EXITNE", 5, 1),
    ("AR3000", 2, "AR5203", "ExitNE", 2, 1),
    ("AR5203", 2, "AR3000", "ExitW", 2, 5),
]


def stage_eet_game(
    root: Path,
    weidu: Path,
    *,
    game: str = "eet",
    areas=None,
    links=None,
    links_before_areas: bool = False,
    omit_scripts: tuple[str, ...] = (),
    policy_override: str | None = None,
    stale_scripts: bool = False,
    corrupt_target: str | None = None,
) -> Path:
    game_dir = root / "game"
    game_dir.mkdir()
    ov = game_dir / "override"
    ov.mkdir()
    shutil.copy2(ROOT / SETUP_NAME, game_dir / SETUP_NAME)
    shutil.copytree(ROOT / MOD_NAME, game_dir / MOD_NAME)

    marker = {"bg2ee": "OH6000", "eet": "OH6000", "bgee": "OH1000"}[game]
    resources: list[tuple[str, str, bytes]] = [(marker, "ARE", b"synthetic marker")]
    if game == "eet":
        (ov / "eet.flag").write_bytes(b"EET\r\n")
    _write_key_and_bif(game_dir, resources)

    (game_dir / "lang" / "en_us").mkdir(parents=True)
    (game_dir / "lang" / "en_us" / "dialog.tlk").write_bytes(ONE_EMPTY_STRING_TLK)
    (game_dir / "dialog.tlk").write_bytes(ONE_EMPTY_STRING_TLK)

    for ids_name, text in IDS_FILES.items():
        body = text if text.startswith("IDS") else "IDS V1.0\n" + text
        (ov / ids_name.lower()).write_bytes(body.encode("ascii"))
    (ov / "modbg1.are").write_bytes(make_are(0x100))

    wmp_bytes = build_wmp(
        DEFAULT_AREAS if areas is None else areas,
        DEFAULT_LINKS if links is None else links,
        links_before_areas=links_before_areas,
    )
    if corrupt_target == "wmp":
        wmp_bytes = b"BADWMP"
    (ov / "worldmap.wmp").write_bytes(wmp_bytes)

    to_compile = {k: v for k, v in SCRIPTS.items() if k not in omit_scripts}
    if stale_scripts and "BD2100" in to_compile:
        to_compile["BD2100"] = (
            'IF\n  Global("CBM_CleanJegg","BD2100",0)\nTHEN\n  RESPONSE #100\n    Continue()\nEND\n'
            + to_compile["BD2100"]
        )
    if stale_scripts and "BDPARTY" in to_compile:
        to_compile["BDPARTY"] = to_compile["BDPARTY"].replace(
            'OR(2)\n    !Range("ff_camp",999)',
            'OR(3)\n    Global("CBM_OldCamp","MYAREA",1)\n    !Range("ff_camp",999)',
        )
    compile_bafs(weidu, game_dir, to_compile)
    if corrupt_target == "bd2000":
        (ov / "bd2000.bcs").write_bytes(b"CORRUPT")

    if policy_override is not None:
        (ov / "eet_world_progression.2da").write_text(policy_override, encoding="utf-8")

    return game_dir


def run_680(weidu: Path, game_dir: Path, *, uninstall: bool = False) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            str(weidu),
            "--no-auto-tp2",
            SETUP_NAME,
            "--game",
            str(game_dir),
            "--force-uninstall-list" if uninstall else "--force-install-list",
            str(COMPONENT),
            "--language",
            "0",
            "--use-lang",
            "en_us",
            "--no-exit-pause",
            "--noautoupdate",
            "--quick-log",
        ],
        cwd=game_dir,
        capture_output=True,
        text=True,
        timeout=90,
        check=False,
    )


def game_files(game_dir: Path) -> dict[str, bytes]:
    return {k: v for k, v in _file_tree(game_dir).items() if not _is_weidu_artifact(k)}


@unittest.skipUnless(WEIDU, "WeiDU unavailable; set WEIDU or put weidu on PATH")
class EETWorldProgressionTests(unittest.TestCase):
    def test_clean_eet_install_boundaries_sod_fixes_and_byte_exact_uninstall(self) -> None:
        assert WEIDU is not None
        with tempfile.TemporaryDirectory(prefix="cbm-ewp-clean-") as raw:
            game = stage_eet_game(Path(raw), WEIDU)
            before = game_files(game)

            res = run_680(WEIDU, game)
            transcript = res.stdout + res.stderr
            self.assertEqual(0, res.returncode, transcript)
            self.assertIn("SUCCESSFULLY INSTALLED", transcript)

            _, edges = parse_wmp((game / "override" / "worldmap.wmp").read_bytes())
            self.assertNotIn("BG4800", [e[0] for e in edges[("AR0020", 0)]])
            self.assertNotIn("AR0020", [e[0] for e in edges[("BG4800", 0)]])
            self.assertNotIn("BD1000", [e[0] for e in edges[("BG0900", 0)]])
            self.assertNotIn("BG0900", [e[0] for e in edges[("BD1000", 0)]])
            self.assertIn("AR3000", [e[0] for e in edges[("AR0020", 0)]])
            self.assertIn("AR0020", [e[0] for e in edges[("AR3000", 3)]])
            self.assertIn("AR5203", [e[0] for e in edges[("AR3000", 2)]])
            self.assertIn(("BD1000", "EXITSW", 4, 4), edges[("BD7100", 0)])
            self.assertIn(("BD2000", "ExitNW", 10, 15), edges[("BD3000", 0)])
            self.assertIn(("BD3000", "ExitN", 5, 1), edges[("BD7400", 1)])
            self.assertIn(("BD3000", "ExitN", 5, 1), edges[("BD7400", 2)])

            bg2600 = decompile_bcs(WEIDU, game, "BG2600")
            self.assertIn('Global("CBM_EWP_BG1","BG2600",0)', bg2600)
            for out_area in ("BD1000", "WIBH13", "AR0020", "C0AUR1", "AR3000", "AR4000"):
                self.assertIn(f'RemoveWorldmapAreaFlag("{out_area}",15)', bg2600)
            self.assertNotIn('RemoveWorldmapAreaFlag("BG0900",15)', bg2600)
            self.assertNotIn('RemoveWorldmapAreaFlag("MODBG1",15)', bg2600)

            bdcut08 = decompile_bcs(WEIDU, game, "BDCUT08")
            self.assertNotIn(',12)', bdcut08)
            self.assertIn('SetGlobal("CBM_EWP_SOD","GLOBAL",1)', bdcut08)
            for out_area in ("BG0100", "BG0900", "BG4800", "AR10PB", "MODBG1", "MODNBR", "AR0020", "C0AUR1", "AR3000", "AR4000", "BD7000"):
                self.assertIn(f'RemoveWorldmapAreaFlag("{out_area}",15)', bdcut08)
            self.assertIn('AddWorldmapAreaFlag("BD7200",ENABLED)', bdcut08)
            self.assertIn('AddWorldmapAreaFlag("BD3000",3)', bdcut08)
            self.assertIn('AddWorldmapAreaFlag("BD4000",3)', bdcut08)

            ar0602 = decompile_bcs(WEIDU, game, "AR0602")
            for area in ("BG0900", "BG4800", "AR10PB", "BD1000", "BD4000", "WIBH13", "AR4000", "AR5203"):
                self.assertIn(f'RemoveWorldmapAreaFlag("{area}",15)', ar0602)
            self.assertIn('AddWorldmapAreaFlag("AR0020",3)', ar0602)
            self.assertIn('AddWorldmapAreaFlag("AR0700",3)', ar0602)
            self.assertIn('AddWorldmapAreaFlag("AR3000",3)', ar0602)

            ar4000 = decompile_bcs(WEIDU, game, "AR4000")
            for area in ("BG0900", "BG4800", "BD1000", "WIBH13", "AR0020", "AR0700", "C0AUR1"):
                self.assertIn(f'RemoveWorldmapAreaFlag("{area}",15)', ar4000)
            self.assertIn('AddWorldmapAreaFlag("AR4000",3)', ar4000)
            self.assertIn('AddWorldmapAreaFlag("AR3000",3)', ar4000)

            bd4000 = decompile_bcs(WEIDU, game, "BD4000")
            self.assertNotIn("RemoveAreaFlag(NOTRAVEL)", bd4000)
            self.assertNotIn('AddWorldmapAreaFlag("BD5000"', bd4000)
            self.assertNotIn('AddWorldmapAreaFlag("BD7400"', bd4000)
            self.assertNotIn('AddWorldmapAreaFlag("BD2000"', bd4000)
            self.assertIn("AddAreaFlag(NOTRAVEL)", bd4000)

            bd3000 = decompile_bcs(WEIDU, game, "BD3000")
            self.assertNotIn("RemoveWorldmapAreaFlag", bd3000)
            self.assertIn("RemoveAreaFlag(NOTRAVEL)", bd3000)

            bdparty = decompile_bcs(WEIDU, game, "BDPARTY")
            self.assertEqual(1, bdparty.count('Global("CBM_OldCamp","MYAREA",1)'))
            self.assertEqual(1, bdparty.count('Global("CBM_OldCamp","MYAREA",0)'))
            self.assertIn("OR(3)", bdparty)

            bd1000 = decompile_bcs(WEIDU, game, "BD1000")
            self.assertIn('MoveContainerContents("BD1000*PlayerChest00","BD7100*PlayerChest00")', bd1000)
            self.assertIn('ContainerEnable("PlayerChest00",FALSE)', bd1000)
            self.assertIn('GlobalGT("BD_Baeloth_Intro","GLOBAL",5)', bd1000)
            self.assertIn('ActionOverride("BDMIZHEN",DestroySelf())', bd1000)
            k_clean_area = bd1000.split('Global("K#CleanArea","BD1000",0)', 1)[1]
            self.assertNotIn('"BDBANNO"', k_clean_area)
            self.assertNotIn('"BDTCRWD1"', k_clean_area)

            bd7100 = decompile_bcs(WEIDU, game, "BD7100")
            self.assertIn('MoveContainerContents("BD7100*PlayerChest00","BD3000*PlayerChest00")', bd7100)
            self.assertIn('ActionOverride("BDOTILDA",DestroySelf())', bd7100)

            self.assertIn('ActionOverride("BDJEGG",DestroySelf())', decompile_bcs(WEIDU, game, "BD2100"))
            bd2000 = decompile_bcs(WEIDU, game, "BD2000")
            self.assertIn('ActionOverride("BDDUGRAF",DestroySelf())', bd2000)
            self.assertIn('SoundActivate("AM_Distant_Battle",FALSE)', bd2000)
            bdfist = decompile_bcs(WEIDU, game, "BDFIST")
            self.assertIn('AreaCheck("BD1000")', bdfist)
            self.assertIn('AreaCheck("BD7100")', bdfist)

            un = run_680(WEIDU, game, uninstall=True)
            self.assertEqual(0, un.returncode, un.stdout + un.stderr)
            self.assertEqual(before, game_files(game))

    def test_policy_table_overrides_toggle_boundaries_and_keepers(self) -> None:
        assert WEIDU is not None
        override = (
            "2DA V1.0\n*\n"
            "KIND TARGET ARG EXTRA\n"
            "R1 RULE BLOCK_SOD_TO_BG1 0 *\n"
            "R2 RULE WATCHERS_KEEP_IN_SOA 0 *\n"
            "R3 RULE SOD_KEEP_PRE_ASSAULT_OPEN 0 *\n"
            "R4 RULE BLOCK_TOB_TO_SOA 0 *\n"
        )
        with tempfile.TemporaryDirectory(prefix="cbm-ewp-ov-") as raw:
            game = stage_eet_game(Path(raw), WEIDU, policy_override=override)
            res = run_680(WEIDU, game)
            self.assertEqual(0, res.returncode, res.stdout + res.stderr)

            _, edges = parse_wmp((game / "override" / "worldmap.wmp").read_bytes())
            self.assertIn("BG0900", [e[0] for e in edges[("BD1000", 0)]])
            self.assertIn("BD1000", [e[0] for e in edges[("BG0900", 0)]])

            bdcut08 = decompile_bcs(WEIDU, game, "BDCUT08")
            self.assertIn('RemoveWorldmapAreaFlag("BG0100",15)', bdcut08)
            self.assertNotIn('RemoveWorldmapAreaFlag("BG4800",15)', bdcut08)
            bd1000 = decompile_bcs(WEIDU, game, "BD1000")
            self.assertIn('Global("CBM_EWP_SOD_NEW","BD1000",0)', bd1000)
            self.assertIn('RemoveWorldmapAreaFlag("BG4800",15)', bd1000)

            ar0602 = decompile_bcs(WEIDU, game, "AR0602")
            self.assertIn('RemoveWorldmapAreaFlag("AR3000",15)', ar0602)
            ar4000 = decompile_bcs(WEIDU, game, "AR4000")
            self.assertIn('AddWorldmapAreaFlag("AR3000",3)', ar4000)
            self.assertNotIn('RemoveWorldmapAreaFlag("AR0700",15)', ar4000)

            bd3000 = decompile_bcs(WEIDU, game, "BD3000")
            self.assertIn('RemoveWorldmapAreaFlag("BD5000",6)', bd3000)

    def test_we_overwrite_mutations_and_corrupt_files_isolated(self) -> None:
        assert WEIDU is not None
        mutated_links = DEFAULT_LINKS + [
            ("AR0020", 2, "BG4800", "EXTRA", 8, 1),
            ("BD7100", 0, "BD1000", "EXITSW", 4, 4),
        ]
        with tempfile.TemporaryDirectory(prefix="cbm-ewp-mut-") as raw:
            game = stage_eet_game(
                Path(raw),
                WEIDU,
                areas=list(reversed(DEFAULT_AREAS)),
                links=mutated_links,
                links_before_areas=True,
                omit_scripts=("BDDEBUG", "BDFIST"),
                stale_scripts=True,
                corrupt_target="bd2000",
            )
            before = game_files(game)
            res = run_680(WEIDU, game)
            transcript = res.stdout + res.stderr
            self.assertEqual(0, res.returncode, transcript)
            self.assertIn("SUCCESSFULLY INSTALLED", transcript)
            self.assertIn("too damaged to write", transcript)
            self.assertEqual(before["OVERRIDE/BD2000.BCS"], (game / "override" / "bd2000.bcs").read_bytes())

            _, edges = parse_wmp((game / "override" / "worldmap.wmp").read_bytes())
            self.assertNotIn("BG4800", [e[0] for e in edges[("AR0020", 2)]])
            self.assertEqual(1, [e[0] for e in edges[("BD7100", 0)]].count("BD1000"))

            bdparty = decompile_bcs(WEIDU, game, "BDPARTY")
            self.assertEqual(1, bdparty.count('Global("CBM_OldCamp","MYAREA",1)'))
            bd2100 = decompile_bcs(WEIDU, game, "BD2100")
            self.assertEqual(1, bd2100.count('Global("CBM_CleanJegg","BD2100",0)'))

            un = run_680(WEIDU, game, uninstall=True)
            self.assertEqual(0, un.returncode, un.stdout + un.stderr)
            self.assertEqual(before, game_files(game))

        with tempfile.TemporaryDirectory(prefix="cbm-ewp-badwmp-") as raw:
            game = stage_eet_game(Path(raw), WEIDU, corrupt_target="wmp")
            before = game_files(game)
            res = run_680(WEIDU, game)
            self.assertEqual(0, res.returncode, res.stdout + res.stderr)
            self.assertIn("WORLDMAP.WMP is too damaged", res.stdout + res.stderr)
            self.assertEqual(before["OVERRIDE/WORLDMAP.WMP"], (game / "override" / "worldmap.wmp").read_bytes())
            un = run_680(WEIDU, game, uninstall=True)
            self.assertEqual(before, game_files(game))

    def test_non_eet_games_are_skipped_without_changes(self) -> None:
        assert WEIDU is not None
        for game_kind in ("bg2ee", "bgee"):
            with self.subTest(game=game_kind), tempfile.TemporaryDirectory(prefix="cbm-ewp-skip-") as raw:
                game = stage_eet_game(Path(raw), WEIDU, game=game_kind)
                before = game_files(game)
                res = run_680(WEIDU, game)
                self.assertIn("SKIPPING:", res.stdout + res.stderr)
                self.assertEqual(before, game_files(game))

    def test_eeex_preserves_sever_edges_and_emits_live_backtravel_lua(self) -> None:
        assert WEIDU is not None
        from lupa import LuaRuntime

        with tempfile.TemporaryDirectory(prefix="cbm-ewp-eeex-") as raw:
            game = stage_eet_game(Path(raw), WEIDU)
            (game / "override" / "m___eeex.lua").write_text("-- eeex marker\n", encoding="ascii")
            before = game_files(game)
            res = run_680(WEIDU, game)
            self.assertEqual(0, res.returncode, res.stdout + res.stderr)
            self.assertIn("SUCCESSFULLY INSTALLED", res.stdout + res.stderr)

            # All 4 LINK_SEVER worldmap edges remain intact under EEex.
            _, edges = parse_wmp((game / "override" / "worldmap.wmp").read_bytes())
            self.assertIn("BG4800", [e[0] for e in edges[("AR0020", 0)]])
            self.assertIn("AR0020", [e[0] for e in edges[("BG4800", 0)]])
            self.assertIn("BG0900", [e[0] for e in edges[("BD1000", 0)]])
            self.assertIn("BD1000", [e[0] for e in edges[("BG0900", 0)]])

            bd1000 = decompile_bcs(WEIDU, game, "BD1000").upper()
            ar0602 = decompile_bcs(WEIDU, game, "AR0602").upper()
            ar4000 = decompile_bcs(WEIDU, game, "AR4000").upper()
            bd4000 = decompile_bcs(WEIDU, game, "BD4000").upper()
            # Prior-era flag toggling lives exclusively in M_CBMEWP.lua under EEex.
            self.assertNotIn('CBM_EWP_SOD_BACK', bd1000)
            self.assertNotIn('CBM_EWP_SOA_BACK', ar0602)
            self.assertNotIn('CBM_EWP_TOB_BACK', ar4000)
            self.assertNotIn('REMOVEWORLDMAPAREAFLAG("BG0900",15)', ar0602)
            self.assertNotIn('REMOVEWORLDMAPAREAFLAG("AR0700",15)', ar4000)
            self.assertIn('SETGLOBAL("CBM_EWP_SOA","GLOBAL",1)', ar0602)
            self.assertIn('SETGLOBAL("CBM_EWP_TOB","GLOBAL",1)', ar4000)
            self.assertIn('GLOBAL("CBR_CHM_BACKTRAVEL_OPEN","GLOBAL",1)', bd4000)
            self.assertIn("REMOVEAREAFLAG(NOTRAVEL)", bd4000)
            self.assertIn("ADDAREAFLAG(NOTRAVEL)", bd4000)
            self.assertIn('CBM_EWP_BD4000_STATE', bd4000)

            lua_path = game / "override" / "m_cbmewp.lua"
            self.assertTrue(lua_path.is_file())
            lua = LuaRuntime(unpack_returned_tuples=True)
            g = lua.globals()
            cmds = []
            globals_map = {"CBM_EWP_SOA": 1}
            area_flags = {name: flags for name, flags, _, _ in DEFAULT_AREAS}
            area_flags["BG0900"] = 7
            area_flags["BD7000"] = 0
            p0_obj = lua.table_from({"m_id": 1})
            p1_ref = [p0_obj]
            g["EEex_Active"] = True
            g["_py_getGlobal"] = lambda name: globals_map.get(name, 0)
            g["_py_getPortrait"] = lambda idx: p1_ref[0] if int(idx) == 0 else None
            g["_py_cget"] = lambda i: 1 if int(i) == 0 else 0
            g["_py_oget"] = lambda oid: p1_ref[0] if int(oid) == 1 else None
            import re as _wmp_re
            def _exec_and_apply(cmd, sp):
                cmds.append(cmd)
                m_add = _wmp_re.match(r'^AddWorldmapAreaFlag\("([^"]+)",(\d+)\)$', cmd)
                if m_add:
                    ar, mask = m_add.group(1).upper(), int(m_add.group(2))
                    area_flags[ar] = (area_flags.get(ar, 0) | mask) & 0xF
                m_rem = _wmp_re.match(r'^RemoveWorldmapAreaFlag\("([^"]+)",(\d+)\)$', cmd)
                if m_rem:
                    ar, mask = m_rem.group(1).upper(), int(m_rem.group(2))
                    area_flags[ar] = area_flags.get(ar, 0) & (~mask & 0xF)
                return True
            g["_py_exec"] = _exec_and_apply
            g["_py_getAreaFlags"] = lambda: lua.table_from(area_flags)
            lua.execute("""
            EngineGlobals = { g_pBaldurChitin = { m_pObjectGame = { m_characters = { get = function(self, i) return _py_cget(i) end } } } }
            function EEex_GameObject_Get(id) return _py_oget(id) end
            function EEex_GameState_GetGlobalInt(name) return _py_getGlobal(name) end
            function EEex_Sprite_GetInPortrait(idx) return _py_getPortrait(idx) end
            function EEex_Action_ExecuteResponseStringOnAIBaseInstantly(cmd, sp) return _py_exec(cmd, sp) end
            """)
            lua.execute(lua_path.read_text(encoding="utf-8"))
            ewp = g["CBMEWP"]
            ewp["_getAreaFlagsOverride"] = lua.eval("function() return _py_getAreaFlags() end")
            # Closing snapshots live discovered flags (BG0900=7) before clearing.
            self.assertTrue(ewp.SyncBackTravel(False))
            self.assertTrue(any(c == 'RemoveWorldmapAreaFlag("BG0900",15)' for c in cmds))
            self.assertEqual(7, ewp["_savedFlags"]["BG0900"])
            cmds.clear()
            # Reopening restores static | saved (BG0900: 3 | 7 = 7) and never exposes BD7000 or undiscovered static==0.
            self.assertTrue(ewp.SyncBackTravel(True))
            self.assertIn('AddWorldmapAreaFlag("BG0900",7)', cmds)
            self.assertFalse(any('"BD7000"' in c for c in cmds))
            self.assertFalse(any('"BD1000"' in c for c in cmds))
            cmds.clear()
            # Already synced returns true without re-issuing duplicate commands.
            self.assertTrue(ewp.SyncBackTravel(True))
            self.assertEqual([], cmds)
            # Area-first era priority: AR5203 (ToB) overrides stale CBM_EWP_SOD=1 marker.
            globals_map.clear()
            globals_map["CBM_EWP_SOD"] = 1
            p_tob = lua.table_from({"m_id": 1, "m_pArea": lua.table_from({"m_resref": lua.table_from({"get": lambda self: "AR5203"})})})
            p1_ref[0] = p_tob
            ewp.ResetCache()
            self.assertTrue(ewp.SyncBackTravel(False))
            self.assertTrue(any(c == 'RemoveWorldmapAreaFlag("AR0700",15)' for c in cmds))
            cmds.clear()
            # BLOCK_TOB_TO_SOA=0 prevents closing SoA destinations while standing in ToB
            # and restores previously closed AR0700 (saved=3).
            ewp["RULES"]["tob_to_soa"] = 0
            ewp.ResetCache()
            self.assertTrue(ewp.SyncBackTravel(False))
            self.assertFalse(any(c.startswith('RemoveWorldmapAreaFlag("AR0700"') for c in cmds))
            self.assertIn('AddWorldmapAreaFlag("AR0700",3)', cmds)
            self.assertTrue(any('"BG0900"' in c for c in cmds))
            cmds.clear()
            ewp["RULES"]["tob_to_soa"] = 1
            # Missing p0 returns false so caller retries.
            g["_py_getPortrait"] = lambda idx: None
            self.assertFalse(ewp.SyncBackTravel(True))
            # ResetCache clears key cleanly.
            ewp.ResetCache()
            self.assertIsNone(ewp["_lastKey"])
            # Must NOT call CBRCHM.GetRunProfile() when _state.profile is nil.
            get_profile_called = []
            g["_py_grp_called"] = lambda: get_profile_called.append(True)
            lua.execute("""
            CBRCHM = { _state = { profile = nil }, GetRunProfile = function() _py_grp_called() return { runId = "wrong" } end }
            """)
            p1_ref[0] = object()
            g["_py_getPortrait"] = lambda idx: p1_ref[0] if int(idx) == 0 else None
            self.assertTrue(ewp.SyncBackTravel(True))
            self.assertEqual([], get_profile_called)

            # #25: Exact AREA_ERA lookup prevents AR10PB (BG1 mod area) from being classified as SoA.
            p_ar10pb = lua.table_from({"m_id": 1, "m_pArea": lua.table_from({"m_resref": lua.table_from({"get": lambda self: "AR10PB"})})})
            p1_ref[0] = p_ar10pb
            g["_py_getPortrait"] = lambda idx: p_ar10pb if int(idx) == 0 else None
            cmds.clear()
            ewp.ResetCache()
            self.assertTrue(ewp.SyncBackTravel(False))
            self.assertFalse(any('"BG0900"' in c for c in cmds))
            self.assertFalse(any('"AR0700"' in c for c in cmds))

            # #26: Deferred marshal import merges bitwise with live flags captured before Player1 resolved,
            # AND closing with narrower live flags (BD1000=2) never clobbers imported BD1000=15.
            p1_ref[0] = p_tob
            g["_py_getPortrait"] = lambda idx: p_tob if int(idx) == 0 else None
            ewp.ResetSession()
            area_flags["BD1000"] = 15
            p1_obj = lua.table_from({"m_id": 42})
            chars = {}
            objs = {42: p1_obj}
            g["_py_cget"] = lambda i: chars.get(int(i), -1)
            g["_py_oget"] = lambda oid: objs.get(int(oid))
            lua.execute("""
            EngineGlobals = { g_pBaldurChitin = { m_pObjectGame = { m_characters = { get = function(self, i) return _py_cget(i) end } } } }
            function EEex_GameObject_Get(id) return _py_oget(id) end
            """)
            ewp["_marshalCandidates"] = lua.table_from([
                lua.table_from({"sprite": p1_obj, "flags": lua.table_from({"BG0900": 7, "BD1000": 15})})
            ])
            # Deferred marshal export before Player1 resolves must still export candidate flags!
            marshal_cbs = {}
            g["_py_regM"] = lambda name, exp_fn, imp_fn: marshal_cbs.update({str(name): (exp_fn, imp_fn)})
            lua.execute("function EEex_Sprite_AddMarshalHandlers(n, e, i) _py_regM(n, e, i) end")
            ewp["_installed"] = False
            ewp["_marshalRegistered"] = False
            ewp.ResetSession()
            lua.execute(lua_path.read_text(encoding="utf-8"))
            ewp = g["CBMEWP"]
            ewp["_getAreaFlagsOverride"] = lua.eval("function() return _py_getAreaFlags() end")
            ewp["_marshalCandidates"] = lua.table_from([
                lua.table_from({"sprite": p1_obj, "flags": lua.table_from({"BG0900": 7, "BD1000": 15})})
            ])
            exported_pre = marshal_cbs["CBM_EWP_Flags"][0](p1_obj)
            self.assertIn("BD1000=15", exported_pre["flags"])
            self.assertIn("BG0900=7", exported_pre["flags"])
            area_flags["BD1000"] = 2
            cmds.clear()
            # M02: Destructive close is deferred while Player1/marshal ownership is unresolved.
            self.assertFalse(ewp.SyncBackTravel(False))
            self.assertIsNone(ewp["_lastKey"])
            self.assertFalse(any(c.startswith("RemoveWorldmapAreaFlag(") for c in cmds))
            chars[0] = 42
            self.assertTrue(ewp.SyncBackTravel(False))
            self.assertEqual(15, ewp["_savedFlags"]["BD1000"])
            self.assertEqual(7, ewp["_savedFlags"]["BG0900"])
            # Closing again with narrower live BD1000=2 preserves bitwise-merged 15!
            ewp.ResetCache()
            area_flags["BD1000"] = 2
            self.assertTrue(ewp.SyncBackTravel(False))
            self.assertEqual(15, ewp["_savedFlags"]["BD1000"])

            # #27: Null worldmap header pointer OR missing single native reader returns false without wiping/caching.
            ewp.ResetSession()
            cmds.clear()
            ewp["_getAreaFlagsOverride"] = None
            lua.execute("""
            function EEex_UDToPtr(obj) return 100 end
            function EEex_ReadPtr(addr) return 0 end
            function EEex_ReadU32(addr) return 0 end
            function EEex_ReadU8(addr) return 0 end
            EngineGlobals = { g_pBaldurChitin = { m_pObjectGame = { m_cWorldMap = {}, m_characters = { get = function(self, i) return _py_cget(i) end } } } }
            """)
            self.assertFalse(ewp.SyncBackTravel(False))
            self.assertEqual([], cmds)
            self.assertIsNone(ewp["_lastKey"])
            lua.execute("EEex_ReadU8 = nil")
            self.assertFalse(ewp.SyncBackTravel(False))
            self.assertEqual([], cmds)
            self.assertIsNone(ewp["_lastKey"])

            # New P2: Standalone 680 + EEex listener runs when CBRCHM is absent.
            tick_listeners = []
            g["_py_addTick"] = lambda fn: tick_listeners.append(fn)
            g["_py_getPortrait"] = lambda idx: p_tob if int(idx) == 0 else None
            g["CBRCHM"] = None
            lua.execute("""
            EEex_UDToPtr = nil
            EEex_ReadPtr = nil
            EEex_ReadU32 = nil
            EEex_ReadU8 = nil
            function EEex_Opcode_AddDeferredListsResolvedListener(f) _py_addTick(f) end
            """)
            globals_map.clear()
            globals_map["CBR_CHM_BACKTRAVEL_OPEN"] = 0
            lua.execute("EngineGlobals = { g_pBaldurChitin = { m_pObjectGame = { m_worldTime = { m_gameTime = 120 }, m_characters = { get = function(self, i) return _py_cget(i) end } } } }")
            ewp["_installed"] = False
            lua.execute(lua_path.read_text(encoding="utf-8"))
            self.assertEqual(1, len(tick_listeners))
            ewp = g["CBMEWP"]
            ewp["_getAreaFlagsOverride"] = lua.eval("function() return _py_getAreaFlags() end")
            cmds.clear()
            tick_listeners[0]()
            self.assertTrue(any(c == 'RemoveWorldmapAreaFlag("AR0700",15)' for c in cmds))

            # Re-Review #14 P2-12: Existing ToB save in shared AR3000 with INTOB=1, ENDOFBG1=2, no CBM_EWP_TOB -> TOB.
            globals_map.clear()
            globals_map["INTOB"] = 1
            globals_map["ENDOFBG1"] = 2
            p_ar3000 = lua.table_from({"m_pArea": lua.table_from({"m_resref": lua.table_from({"get": lambda self: "AR3000"})})})
            g["_py_getPortrait"] = lambda idx: p_ar3000 if int(idx) == 0 else None
            ewp["RULES"]["tob_to_soa"] = 1
            ewp["RULES"]["soa_to_bg1_sod"] = 1
            ewp.ResetCache()
            cmds.clear()
            self.assertTrue(ewp.SyncBackTravel(False))
            self.assertTrue(any(c == 'RemoveWorldmapAreaFlag("AR0700",15)' for c in cmds))

            # Re-Review #14 P2-13: Close -> partial fail reopen -> immediate close still issues RemoveWorldmapAreaFlag.
            ewp.ResetSession()
            area_flags["BG0900"] = 7
            globals_map.clear()
            globals_map["CBM_EWP_SOA"] = 1
            g["_py_getPortrait"] = lambda idx: object() if int(idx) == 0 else None
            cmds.clear()
            self.assertTrue(ewp.SyncBackTravel(False))
            cmds.clear()
            fail_once = [True]
            def _exec_partial(cmd, sp):
                cmds.append(cmd)
                if fail_once[0] and '"BG0900"' in cmd:
                    fail_once[0] = False
                    return False
                return True
            g["_py_exec"] = _exec_partial
            self.assertFalse(ewp.SyncBackTravel(True))
            cmds.clear()
            import re as _wmp_re
            def _exec_and_apply(cmd, sp):
                cmds.append(cmd)
                m_add = _wmp_re.match(r'^AddWorldmapAreaFlag\("([^"]+)",(\d+)\)$', cmd)
                if m_add:
                    ar, mask = m_add.group(1).upper(), int(m_add.group(2))
                    area_flags[ar] = (area_flags.get(ar, 0) | mask) & 0xF
                m_rem = _wmp_re.match(r'^RemoveWorldmapAreaFlag\("([^"]+)",(\d+)\)$', cmd)
                if m_rem:
                    ar, mask = m_rem.group(1).upper(), int(m_rem.group(2))
                    area_flags[ar] = area_flags.get(ar, 0) & (~mask & 0xF)
                return True
            g["_py_exec"] = _exec_and_apply
            self.assertTrue(ewp.SyncBackTravel(False))
            self.assertIn('RemoveWorldmapAreaFlag("BG0900",15)', cmds)

            # Re-Review #14 P2-14: Close BG4800 in SoD (sod_to_bg1=1), transition to SoA (soa_to_bg1_sod=0) & reopen -> restored.
            ewp.ResetSession()
            area_flags["BG4800"] = 3
            ewp["RULES"]["sod_to_bg1"] = 1
            ewp["RULES"]["soa_to_bg1_sod"] = 0
            globals_map.clear()
            globals_map["CBM_EWP_SOD"] = 1
            cmds.clear()
            self.assertTrue(ewp.SyncBackTravel(False))
            self.assertEqual(3, ewp["_savedFlags"]["BG4800"])
            globals_map.clear()
            globals_map["CBM_EWP_SOA"] = 1
            cmds.clear()
            self.assertTrue(ewp.SyncBackTravel(True))
            self.assertIn('AddWorldmapAreaFlag("BG4800",3)', cmds)

            # Re-Review #15 M02: Defer closing/clearing flags while Player1 is unresolved in m_characters.
            ewp.ResetSession()
            area_flags["BD1000"] = 3
            globals_map.clear()
            globals_map["CBM_EWP_SOA"] = 1
            ewp["RULES"]["soa_to_bg1_sod"] = 1
            cmds.clear()
            env_lua = lua
            orig_eg = env_lua.globals()["EngineGlobals"]
            env_lua.execute("EngineGlobals.g_pBaldurChitin.m_pObjectGame.m_characters = { get = function() return -1 end }")
            self.assertFalse(ewp.SyncBackTravel(False))
            self.assertEqual([], cmds)
            self.assertEqual(3, area_flags["BD1000"])
            env_lua.execute("EngineGlobals.g_pBaldurChitin.m_pObjectGame.m_characters = { get = function(self, i) return _py_cget(i) end }")
            self.assertTrue(ewp.SyncBackTravel(False))
            self.assertIn('RemoveWorldmapAreaFlag("BD1000",15)', cmds)
            self.assertEqual(3, ewp["_savedFlags"]["BD1000"])

            # Re-Review #15 M04: External script restoring BD1000 flag 0 -> 7 invalidates _lastKey and re-clears.
            cmds.clear()
            area_flags["BD1000"] = 7
            self.assertTrue(ewp.SyncBackTravel(False))
            self.assertIn('RemoveWorldmapAreaFlag("BD1000",15)', cmds)
            self.assertEqual(7, ewp["_savedFlags"]["BD1000"])

            # P2-25: Older direct-SoA save in shared AR3000 with NEWGAME_SOA=1, CHAPTER=14 closes BG1/SoD.
            ewp.ResetSession()
            area_flags["BG0900"] = 7
            area_flags["BD1000"] = 3
            globals_map.clear()
            globals_map["NEWGAME_SOA"] = 1
            globals_map["CHAPTER"] = 14
            g["_py_getPortrait"] = lambda idx: p_ar3000 if int(idx) == 0 else None
            cmds.clear()
            self.assertTrue(ewp.SyncBackTravel(False))
            self.assertIn('RemoveWorldmapAreaFlag("BG0900",15)', cmds)
            self.assertIn('RemoveWorldmapAreaFlag("BD1000",15)', cmds)
            # Also BD_PLOT > 0 / CHAPTER in 8..12 classifies as SOD.
            ewp.ResetSession()
            globals_map.clear()
            globals_map["BD_PLOT"] = 10
            cmds.clear()
            self.assertTrue(ewp.SyncBackTravel(False))
            self.assertIn('RemoveWorldmapAreaFlag("BG0900",15)', cmds)
            self.assertNotIn('RemoveWorldmapAreaFlag("BD1000",15)', cmds)
            ewp.ResetSession()
            globals_map.clear()
            globals_map["CHAPTER"] = 9
            cmds.clear()
            self.assertTrue(ewp.SyncBackTravel(False))
            self.assertIn('RemoveWorldmapAreaFlag("BG0900",15)', cmds)
            self.assertNotIn('RemoveWorldmapAreaFlag("BD1000",15)', cmds)

            # P2-26a: Partial worldmap read (missing BD1000) preserves BD1000, returns False, refuses _lastKey.
            ewp.ResetSession()
            globals_map.clear()
            globals_map["CBM_EWP_SOA"] = 1
            g["_py_getPortrait"] = lambda idx: p_tob if int(idx) == 0 else None
            partial_flags = {k: v for k, v in area_flags.items() if k != "BD1000"}
            g["_py_getAreaFlags"] = lambda: lua.table_from(partial_flags)
            cmds.clear()
            self.assertFalse(ewp.SyncBackTravel(False))
            self.assertNotIn('RemoveWorldmapAreaFlag("BD1000",15)', cmds)
            self.assertIsNone(ewp["_lastKey"])
            g["_py_getAreaFlags"] = lambda: lua.table_from(area_flags)

            # P2-26b: Failed verification read when _lastKey == key clears _lastKey and returns False on close.
            cmds.clear()
            self.assertTrue(ewp.SyncBackTravel(False))
            self.assertIsNotNone(ewp["_lastKey"])
            ewp["_getAreaFlagsOverride"] = lua.eval("function() error('read fault') end")
            cmds.clear()
            self.assertFalse(ewp.SyncBackTravel(False))
            self.assertIsNone(ewp["_lastKey"])
            self.assertEqual([], cmds)
            # Re-prime cache and verify failed read on openFlag==1 clears _lastKey and falls through to re-apply.
            ewp["_getAreaFlagsOverride"] = lua.eval("function() return _py_getAreaFlags() end")
            self.assertTrue(ewp.SyncBackTravel(True))
            self.assertIsNotNone(ewp["_lastKey"])
            ewp["_getAreaFlagsOverride"] = lua.eval("function() error('read fault') end")
            cmds.clear()
            self.assertTrue(ewp.SyncBackTravel(True))
            self.assertTrue(any(c.startswith("AddWorldmapAreaFlag(") for c in cmds))
            ewp["_getAreaFlagsOverride"] = lua.eval("function() return _py_getAreaFlags() end")

            # P2-26c: Non-Remix install emits BD7000_HIDDEN = false and restores discovered BD7000.
            self.assertIs(False, ewp["BD7000_HIDDEN"])
            ewp.ResetSession()
            area_flags["BD7000"] = 7
            globals_map.clear()
            globals_map["CBM_EWP_SOA"] = 1
            cmds.clear()
            self.assertTrue(ewp.SyncBackTravel(False))
            self.assertEqual(7, ewp["_savedFlags"]["BD7000"])
            cmds.clear()
            self.assertTrue(ewp.SyncBackTravel(True))
            self.assertIn('AddWorldmapAreaFlag("BD7000",7)', cmds)
            area_flags["BD7000"] = 0

            # Astra #17 P1-7a: Explicit nil from EEex_ReadU32 aborts close without zeroing BD1000=15.
            ewp.ResetSession()
            ewp["_getAreaFlagsOverride"] = None
            area_flags["BD1000"] = 15
            globals_map.clear()
            globals_map["CBM_EWP_SOA"] = 1
            g["_py_read_u32_p17"] = lambda addr: 1 if int(addr) == 232 else None
            g["_py_read_u8_p17"] = lambda addr: ord("B") if int(addr) == 300 else (ord("D") if int(addr) == 301 else 0)
            lua.execute("""
            function EEex_UDToPtr(obj) return 100 end
            function EEex_ReadPtr(addr) return (addr == 116 and 200) or (addr == 124 and 250) or (addr == 250 and 300) or 0 end
            function EEex_ReadU32(addr) return _py_read_u32_p17(addr) end
            function EEex_ReadU8(addr) return _py_read_u8_p17(addr) end
            EngineGlobals = { g_pBaldurChitin = { m_pObjectGame = { m_cWorldMap = {}, m_characters = { get = function(self, i) return _py_cget(i) end } } } }
            """)
            cmds.clear()
            self.assertFalse(ewp.SyncBackTravel(False))
            self.assertEqual([], cmds)
            self.assertEqual(15, area_flags["BD1000"])
            ewp["_getAreaFlagsOverride"] = lua.eval("function() return _py_getAreaFlags() end")
            lua.execute("EngineGlobals = { g_pBaldurChitin = { m_pObjectGame = { m_characters = { get = function(self, i) return _py_cget(i) end } } } }")

            # Astra #17 P1-7b: After snapshot, transient Player1 lookup failure during marshal retains BD1000=15.
            ewp.ResetSession()
            area_flags["BD1000"] = 15
            globals_map.clear()
            globals_map["CBM_EWP_SOA"] = 1
            chars[0] = 42
            objs[42] = p1_obj
            self.assertTrue(ewp.SyncBackTravel(False))
            self.assertEqual(15, ewp["_savedFlags"]["BD1000"])
            chars[0] = -1  # transient Player1 lookup failure
            exported_p17 = marshal_cbs["CBM_EWP_Flags"][0](p1_obj)
            self.assertIn("BD1000=15", exported_p17["flags"])
            chars[0] = 42

            # Astra #17 P2-17: Unmapped area with ENDOFBG1=1, BD_PLOT=10, CHAPTER=13 stays SOD (does not close BD1000).
            ewp.ResetSession()
            area_flags["BD1000"] = 3
            area_flags["BG0900"] = 7
            globals_map.clear()
            globals_map["ENDOFBG1"] = 1
            globals_map["BD_PLOT"] = 10
            globals_map["CHAPTER"] = 13
            p_unmapped = lua.table_from({"m_pArea": lua.table_from({"m_resref": lua.table_from({"get": lambda self: "XX9999"})})})
            g["_py_getPortrait"] = lambda idx: p_unmapped if int(idx) == 0 else None
            cmds.clear()
            self.assertTrue(ewp.SyncBackTravel(False))
            self.assertIn('RemoveWorldmapAreaFlag("BG0900",15)', cmds)
            self.assertNotIn('RemoveWorldmapAreaFlag("BD1000",15)', cmds)

            # Astra #18 P1-7: Queued BD1000=15 exports intact both when Player1 lookup fails AND
            # when Player1 resolves on export before OnTick consumes _marshalCandidates.
            ewp.ResetSession()
            area_flags["BD1000"] = 0
            chars[0] = -1
            marshal_cbs["CBM_EWP_Flags"][1](p1_obj, lua.table_from({"flags": "BD1000=15"}))
            exported_q_nil = marshal_cbs["CBM_EWP_Flags"][0](p1_obj)
            self.assertIn("BD1000=15", exported_q_nil["flags"])
            chars[0] = 42
            objs[42] = p1_obj
            exported_q_res = marshal_cbs["CBM_EWP_Flags"][0](p1_obj)
            self.assertIn("BD1000=15", exported_q_res["flags"])
            self.assertEqual(15, ewp["_savedFlags"]["BD1000"])
            # Also confirm single _getPlayer1() lookup during export when 1st fails and 2nd would succeed.
            ewp.ResetSession()
            p1_calls = [0]
            def _cget_fail_once(i):
                if int(i) == 0:
                    p1_calls[0] += 1
                    return -1 if p1_calls[0] == 1 else 42
                return -1
            g["_py_cget"] = _cget_fail_once
            marshal_cbs["CBM_EWP_Flags"][1](p1_obj, lua.table_from({"flags": "BD1000=15"}))
            p1_calls[0] = 0
            exported_q_flip = marshal_cbs["CBM_EWP_Flags"][0](p1_obj)
            self.assertIn("BD1000=15", exported_q_flip["flags"])
            g["_py_cget"] = lambda i: chars.get(int(i), -1)

            # Astra #18 P2-ewp-identity: Direct Player1 import remembers Player1; subsequent transient
            # lookup failure exports {} on unrelated sprite and BD1000=15 on Player1.
            ewp.ResetSession()
            chars[0] = 42
            objs[42] = p1_obj
            p_other = lua.table_from({"m_id": 99})
            marshal_cbs["CBM_EWP_Flags"][1](p1_obj, lua.table_from({"flags": "BD1000=15"}))
            chars[0] = -1
            exported_other = marshal_cbs["CBM_EWP_Flags"][0](p_other)
            self.assertIsNone(exported_other["flags"])
            exported_self = marshal_cbs["CBM_EWP_Flags"][0](p1_obj)
            self.assertIn("BD1000=15", exported_self["flags"])
            chars[0] = 42

            # Astra #19 P2-13: Empty queued import on unrelated sprite 99 before Player1 (42) resolves
            # must NOT receive Player1's verified BD1000=15 flags on export when Player1 disappears again.
            ewp.ResetSession()
            chars[0] = -1
            marshal_cbs["CBM_EWP_Flags"][1](p_other, lua.table_from({"flags": ""}))
            chars[0] = 42
            objs[42] = p1_obj
            marshal_cbs["CBM_EWP_Flags"][1](p1_obj, lua.table_from({"flags": "BD1000=15"}))
            chars[0] = -1
            exported_other_p19 = marshal_cbs["CBM_EWP_Flags"][0](p_other)
            self.assertIsNone(exported_other_p19["flags"])
            exported_self_p19 = marshal_cbs["CBM_EWP_Flags"][0](p1_obj)
            self.assertIn("BD1000=15", exported_self_p19["flags"])

            # Astra #19 P2-14: Multiple queued imports for the same unresolved Player1 merge ALL entries.
            ewp.ResetSession()
            chars[0] = -1
            marshal_cbs["CBM_EWP_Flags"][1](p1_obj, lua.table_from({"flags": "BG0900=1"}))
            marshal_cbs["CBM_EWP_Flags"][1](p1_obj, lua.table_from({"flags": "BD1000=15"}))
            exported_multi_pre = marshal_cbs["CBM_EWP_Flags"][0](p1_obj)
            self.assertIn("BG0900=1", exported_multi_pre["flags"])
            self.assertIn("BD1000=15", exported_multi_pre["flags"])
            chars[0] = 42
            objs[42] = p1_obj
            exported_multi_res = marshal_cbs["CBM_EWP_Flags"][0](p1_obj)
            self.assertIn("BG0900=1", exported_multi_res["flags"])
            self.assertIn("BD1000=15", exported_multi_res["flags"])
            self.assertEqual(1, ewp["_savedFlags"]["BG0900"])
            self.assertEqual(15, ewp["_savedFlags"]["BD1000"])
            chars[0] = 42

            # Astra #21 P2-2: Unresolved Player1 with two distinct sprites sharing invalid m_id=-1 (or 0)
            # must never cross-match; unrelated sprite exports {}.
            for bad_id in (-1, 0):
                ewp.ResetSession()
                chars[0] = -1
                p_bad_a = lua.table_from({"m_id": bad_id})
                p_bad_b = lua.table_from({"m_id": bad_id})
                marshal_cbs["CBM_EWP_Flags"][1](p_bad_a, lua.table_from({"flags": "BD1000=15"}))
                marshal_cbs["CBM_EWP_Flags"][1](p_bad_b, lua.table_from({"flags": ""}))
                exported_bad_a = marshal_cbs["CBM_EWP_Flags"][0](p_bad_a)
                exported_bad_b = marshal_cbs["CBM_EWP_Flags"][0](p_bad_b)
                self.assertIn("BD1000=15", exported_bad_a["flags"])
                self.assertIsNone(exported_bad_b["flags"])
            chars[0] = 42

            # Astra #22 P2-13: Queued sprite 42 with BD1000=15 survives Player1 resolving via a different
            # wrapper whose m_id is temporarily missing, 0, or -1; SyncBackTravel(false) defers until m_id=42.
            for bad_id in (None, 0, -1):
                ewp.ResetSession()
                area_flags["BD1000"] = 0
                chars[0] = -1
                p_42 = lua.table_from({"m_id": 42})
                p_wrap_bad = lua.table_from({} if bad_id is None else {"m_id": bad_id})
                marshal_cbs["CBM_EWP_Flags"][1](p_42, lua.table_from({"flags": "BD1000=15"}))
                # Resolve Player1 via a different wrapper with invalid m_id
                chars[0] = 42
                objs[42] = p_wrap_bad
                g["_py_getPortrait"] = lambda idx: p_tob if int(idx) == 0 else None
                globals_map.clear()
                globals_map["CBM_EWP_SOA"] = 1
                cmds.clear()
                self.assertFalse(ewp.SyncBackTravel(False))
                self.assertEqual([], cmds)
                self.assertEqual(1, len(ewp["_marshalCandidates"]))
                # Unmarshal on ID-less wrapper queues instead of discarding sprite 42's candidate
                marshal_cbs["CBM_EWP_Flags"][1](p_wrap_bad, lua.table_from({"flags": "BG0900=1"}))
                self.assertEqual(2, len(ewp["_marshalCandidates"]))
                exported_42 = marshal_cbs["CBM_EWP_Flags"][0](p_42)
                self.assertIn("BD1000=15", exported_42["flags"])
                # Recover Player1 identity m_id=42 on p_42 -> queued BD1000=15 merges, while ambiguous
                # p_wrap_bad remains retained (Round 23 P2 #3) so SyncBackTravel(false) defers until resolved.
                objs[42] = p_42
                cmds.clear()
                self.assertFalse(ewp.SyncBackTravel(False))
                self.assertEqual(15, ewp["_savedFlags"]["BD1000"])
                self.assertEqual(1, len(ewp["_marshalCandidates"]))
                # Once p_wrap_bad resolves to m_id=42, queue drains and BG0900=1 merges too.
                p_wrap_bad["m_id"] = 42
                self.assertTrue(ewp.SyncBackTravel(False))
                self.assertEqual(15, ewp["_savedFlags"]["BD1000"])
                self.assertEqual(1, ewp["_savedFlags"]["BG0900"])
                self.assertEqual(0, len(ewp["_marshalCandidates"]))
            # Also confirm _rememberAuthoritativeP1 never overwrites a known positive ID with an ID-less wrapper.
            ewp.ResetSession()
            p_42_keep = lua.table_from({"m_id": 42})
            p_wrap_nil = lua.table_from({})
            chars[0] = 42
            objs[42] = p_42_keep
            marshal_cbs["CBM_EWP_Flags"][1](p_42_keep, lua.table_from({"flags": "BD1000=15"}))
            self.assertEqual(42, ewp["_lastAuthoritativeP1"]["id"])
            objs[42] = p_wrap_nil
            self.assertFalse(ewp.SyncBackTravel(False))
            self.assertEqual(42, ewp["_lastAuthoritativeP1"]["id"])
            objs[42] = p_42_keep
            chars[0] = 42

            # Astra #23 P2-3a: Queue candidate ID 42 with BD1000=15, strip cand.sprite.m_id,
            # resolve Player1 via a fresh wrapper (~= cand.sprite) with m_id=42 -> BD1000=15 preserved.
            ewp.ResetSession()
            area_flags["BD1000"] = 0
            chars[0] = -1
            p_42_orig = lua.table_from({"m_id": 42})
            p_42_fresh = lua.table_from({"m_id": 42})
            marshal_cbs["CBM_EWP_Flags"][1](p_42_orig, lua.table_from({"flags": "BD1000=15"}))
            p_42_orig["m_id"] = None
            chars[0] = 42
            objs[42] = p_42_fresh
            cmds.clear()
            self.assertTrue(ewp.SyncBackTravel(False))
            self.assertEqual(15, ewp["_savedFlags"]["BD1000"])
            self.assertEqual(0, len(ewp["_marshalCandidates"]))
            exported_fresh = marshal_cbs["CBM_EWP_Flags"][0](p_42_fresh)
            self.assertIn("BD1000=15", exported_fresh["flags"])

            # Astra #23 P2-3b: Ambiguous candidate with no m_id at Unmarshal time is retained when a
            # different wrapper resolves as Player1; SyncBackTravel(false) defers until identity resolves.
            ewp.ResetSession()
            area_flags["BD1000"] = 0
            chars[0] = -1
            p_ambig = lua.table_from({})
            marshal_cbs["CBM_EWP_Flags"][1](p_ambig, lua.table_from({"flags": "BD1000=15"}))
            chars[0] = 42
            objs[42] = p_42_fresh
            cmds.clear()
            self.assertFalse(ewp.SyncBackTravel(False))
            self.assertEqual([], cmds)
            self.assertEqual(1, len(ewp["_marshalCandidates"]))
            # Recover p_ambig.m_id = 42 -> candidate merges cleanly.
            p_ambig["m_id"] = 42
            self.assertTrue(ewp.SyncBackTravel(False))
            self.assertEqual(15, ewp["_savedFlags"]["BD1000"])
            self.assertEqual(0, len(ewp["_marshalCandidates"]))

            # Astra #23 P2-3c: m_characters:get(0) == 42 returning sprite with mismatched m_id == 99
            # is rejected as unresolved; destructive close defers and queued candidate survives.
            ewp.ResetSession()
            area_flags["BD1000"] = 0
            chars[0] = -1
            p_42_mm = lua.table_from({"m_id": 42})
            p_99_mm = lua.table_from({"m_id": 99})
            marshal_cbs["CBM_EWP_Flags"][1](p_42_mm, lua.table_from({"flags": "BD1000=15"}))
            chars[0] = 42
            objs[42] = p_99_mm
            cmds.clear()
            self.assertFalse(ewp.SyncBackTravel(False))
            self.assertEqual([], cmds)
            self.assertEqual(1, len(ewp["_marshalCandidates"]))
            objs[42] = p_42_mm
            self.assertTrue(ewp.SyncBackTravel(False))
            self.assertEqual(15, ewp["_savedFlags"]["BD1000"])

            # Astra #24 P1-2: Reverse wrapper ordering — slot 0 already resolves to ID 42 (p1_auth),
            # then Unmarshal runs with a separate ID-less wrapper carrying BD1000=15. Candidate must be
            # queued, intervening Marshal(p1_auth) must preserve BD1000=15, SyncBackTravel(false) must
            # defer destructive RemoveWorldmapAreaFlag, and populating importWrap.m_id = 42 merges cleanly.
            ewp.ResetSession()
            area_flags["BD1000"] = 0
            p1_auth = lua.table_from({"m_id": 42})
            import_wrap = lua.table_from({})
            chars[0] = 42
            objs[42] = p1_auth
            marshal_cbs["CBM_EWP_Flags"][1](import_wrap, lua.table_from({"flags": "BD1000=15"}))
            self.assertEqual(1, len(ewp["_marshalCandidates"]))
            exported_intervening = marshal_cbs["CBM_EWP_Flags"][0](p1_auth)
            self.assertIn("BD1000=15", exported_intervening["flags"])
            self.assertEqual(1, len(ewp["_marshalCandidates"]))
            cmds.clear()
            self.assertFalse(ewp.SyncBackTravel(False))
            self.assertEqual([], cmds)
            import_wrap["m_id"] = 42
            self.assertTrue(ewp.SyncBackTravel(False))
            self.assertEqual(15, ewp["_savedFlags"]["BD1000"])
            self.assertEqual(0, len(ewp["_marshalCandidates"]))

            un = run_680(WEIDU, game, uninstall=True)
            self.assertEqual(0, un.returncode, un.stdout + un.stderr)
            self.assertEqual(before, game_files(game))

    def test_eeex_emits_bd7000_hidden_true_when_sod_remix_210_installed(self) -> None:
        assert WEIDU is not None
        from lupa import LuaRuntime

        with tempfile.TemporaryDirectory(prefix="cbm-ewp-remix-") as raw:
            game = stage_eet_game(Path(raw), WEIDU)
            (game / "override" / "m___eeex.lua").write_text("-- eeex marker\n", encoding="ascii")
            (game / "weidu.log").write_text(
                "~CHRIZ-SOD-REMIX/SETUP-CHRIZ-SOD-REMIX.TP2~ #0 #210 // Hide BD7000\n",
                encoding="utf-8",
            )
            res = run_680(WEIDU, game)
            self.assertEqual(0, res.returncode, res.stdout + res.stderr)
            lua_path = game / "override" / "m_cbmewp.lua"
            lua = LuaRuntime(unpack_returned_tuples=True)
            lua.globals()["EEex_Active"] = False
            ewp = lua.execute(lua_path.read_text(encoding="utf-8"))
            self.assertIs(True, ewp["BD7000_HIDDEN"])
            # Even with saved discovered flags, BD7000 remains excluded from restoration under Remix 210.
            cmds = []
            globals_map = {"CBM_EWP_SOA": 1}
            area_flags = {name: flags for name, flags, _, _ in DEFAULT_AREAS}
            area_flags["BD7000"] = 7
            p_tob = lua.table_from({"m_id": 1, "m_pArea": lua.table_from({"m_resref": lua.table_from({"get": lambda self: "AR5203"})})})
            g = lua.globals()
            g["_py_getGlobal"] = lambda name: globals_map.get(name, 0)
            g["_py_getPortrait"] = lambda idx: p_tob if int(idx) == 0 else None
            g["_py_cget"] = lambda i: 1 if int(i) == 0 else 0
            g["_py_oget"] = lambda oid: p_tob if int(oid) == 1 else None
            g["_py_exec"] = lambda cmd, sp: (cmds.append(cmd), True)[1]
            g["_py_getAreaFlags"] = lambda: lua.table_from(area_flags)
            lua.execute("""
            EngineGlobals = { g_pBaldurChitin = { m_pObjectGame = { m_characters = { get = function(self, i) return _py_cget(i) end } } } }
            function EEex_GameObject_Get(id) return _py_oget(id) end
            function EEex_GameState_GetGlobalInt(name) return _py_getGlobal(name) end
            function EEex_Sprite_GetInPortrait(idx) return _py_getPortrait(idx) end
            function EEex_Action_ExecuteResponseStringOnAIBaseInstantly(cmd, sp) return _py_exec(cmd, sp) end
            """)
            ewp["_getAreaFlagsOverride"] = lua.eval("function() return _py_getAreaFlags() end")
            ewp["_savedFlags"] = lua.table_from({"BD7000": 7, "BG0900": 7})
            self.assertTrue(ewp.SyncBackTravel(True))
            self.assertIn('AddWorldmapAreaFlag("BG0900",7)', cmds)
            self.assertFalse(any('"BD7000"' in c for c in cmds))

    def test_eeex_recreates_missing_severed_cross_campaign_edges(self) -> None:
        assert WEIDU is not None
        severed_links = [
            lnk for lnk in DEFAULT_LINKS
            if (lnk[0], lnk[2]) not in {
                ("AR0020", "BG4800"),
                ("BG4800", "AR0020"),
                ("BD1000", "BG0900"),
                ("BG0900", "BD1000"),
            }
        ]
        with tempfile.TemporaryDirectory(prefix="cbm-ewp-restore-") as raw:
            game = stage_eet_game(Path(raw), WEIDU, links=severed_links)
            (game / "override" / "m___eeex.lua").write_text("-- eeex marker\n", encoding="ascii")
            before_edges = parse_wmp((game / "override" / "worldmap.wmp").read_bytes())[1]
            self.assertNotIn("BG4800", [e[0] for e in before_edges[("AR0020", 0)]])
            self.assertNotIn("AR0020", [e[0] for e in before_edges[("BG4800", 0)]])
            self.assertNotIn("BG0900", [e[0] for e in before_edges[("BD1000", 0)]])
            self.assertNotIn("BD1000", [e[0] for e in before_edges[("BG0900", 0)]])

            res = run_680(WEIDU, game)
            self.assertEqual(0, res.returncode, res.stdout + res.stderr)
            _, edges = parse_wmp((game / "override" / "worldmap.wmp").read_bytes())
            self.assertIn(("BG4800", "CDEastExit", 8, 1), edges[("AR0020", 0)])
            self.assertIn(("AR0020", "ExitNE", 8, 1), edges[("BG4800", 0)])
            self.assertIn(("BG0900", "Exit1400", 4, 1), edges[("BD1000", 0)])
            self.assertIn(("BD1000", "ExitSW", 4, 1), edges[("BG0900", 0)])

    def test_eeex_strips_bd4000_notravel_for_any_chapter_threshold(self) -> None:
        assert WEIDU is not None
        with tempfile.TemporaryDirectory(prefix="cbm-ewp-bd4k-") as raw:
            game = stage_eet_game(Path(raw), WEIDU)
            (game / "override" / "m___eeex.lua").write_text("-- eeex marker\n", encoding="ascii")
            compile_bafs(WEIDU, game, {
                "BD4000": """IF
  Global("K#CleanAreaBG2","BD4000",0)
  GlobalGT("Chapter","GLOBAL",14)
THEN
  RESPONSE #100
    RemoveAreaFlag(NOTRAVEL)
    SetGlobal("K#CleanAreaBG2","BD4000",1)
    Continue()
END
IF
  True()
THEN
  RESPONSE #100
    SetGlobal("Chapter","GLOBAL",14)
    RemoveAreaFlag(NOTRAVEL)
    SetGlobal("K#UncondBlock","BD4000",1)
    Continue()
END
"""
            })
            res = run_680(WEIDU, game)
            self.assertEqual(0, res.returncode, res.stdout + res.stderr)
            bd4000 = decompile_bcs(WEIDU, game, "BD4000").upper()
            blocks = bd4000.split("IF\n")[1:]
            self.assertTrue(any("K#CLEANAREABG2" in b and "REMOVEAREAFLAG(NOTRAVEL)" not in b for b in blocks), bd4000)
            self.assertTrue(any("K#UNCONDBLOCK" in b and "REMOVEAREAFLAG(NOTRAVEL)" in b for b in blocks), bd4000)
            self.assertTrue(any('GLOBAL("CBR_CHM_BACKTRAVEL_OPEN","GLOBAL",1)' in b and "REMOVEAREAFLAG(NOTRAVEL)" in b for b in blocks), bd4000)


if __name__ == "__main__":
    unittest.main()
