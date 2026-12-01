"""Real WeiDU 249 installer tests for Component 702 (Grouped Weapon Proficiencies)."""

from __future__ import annotations

from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest

from tests.test_utility_xp_installer import (
    MOD_NAME,
    ROOT,
    SETUP_NAME,
    WEIDU,
    _file_tree,
    _is_weidu_artifact,
)

COMPONENT = 702

RESOURCE_TYPES = {
    "2DA": 0x3F4,
    "ITM": 0x3ED,
    "SPL": 0x3EE,
    "EFF": 0x3F8,
    "BCS": 0x3EF,
    "IDS": 0x3F0,
    "CRE": 0x3F1,
    "ARE": 0x3F2,
}

EXPECTED_GROUP_MAP = {
    89: 90, 90: 90, 93: 90,
    94: 95, 95: 95,
    91: 91, 96: 91,
    97: 101, 101: 101, 102: 101, 115: 101,
    100: 100,
    92: 92,
    98: 98, 99: 98,
    104: 104, 105: 104,
    103: 107, 106: 107, 107: 107,
}

ALL_WEAP_ROWS = [
    ("LARGE_SWORD_BG1", 0, 1, 1, 0, 5, 0, 0, 1, 2, 0, 2, 2, 2, 2, 2),
    ("BASTARDSWORD", 89, 2, 2, 0, 5, 0, 0, 1, 2, 0, 2, 2, 2, 2, 2),
    ("LONGSWORD", 90, 2, 2, 0, 5, 0, 1, 1, 2, 0, 2, 2, 2, 2, 2),
    ("SHORTSWORD", 91, 2, 2, 0, 5, 0, 1, 1, 2, 0, 2, 2, 2, 2, 2),
    ("AXE", 92, 2, 2, 0, 5, 0, 0, 1, 2, 0, 2, 2, 2, 2, 2),
    ("TWOHANDEDSWORD", 93, 2, 2, 0, 5, 0, 0, 1, 2, 0, 2, 2, 2, 2, 2),
    ("KATANA", 94, 2, 2, 0, 5, 0, 1, 1, 2, 0, 2, 2, 2, 2, 2),
    ("SCIMITARWAKISASHININJATO", 95, 2, 2, 0, 5, 0, 1, 1, 2, 1, 2, 2, 2, 2, 2),
    ("DAGGER", 96, 2, 2, 1, 5, 0, 1, 1, 2, 1, 2, 2, 2, 2, 2),
    ("WARHAMMER", 97, 2, 2, 0, 5, 1, 0, 1, 2, 0, 2, 2, 2, 2, 2),
    ("CLUB", 115, 2, 2, 0, 5, 1, 1, 1, 2, 1, 2, 2, 2, 2, 2),
    ("SPEAR", 98, 2, 2, 0, 5, 0, 0, 1, 2, 1, 2, 2, 2, 2, 2),
    ("HALBERD", 99, 2, 2, 0, 5, 0, 0, 1, 2, 0, 2, 2, 2, 2, 2),
    ("FLAILMORNINGSTAR", 100, 2, 2, 0, 5, 1, 0, 1, 2, 0, 2, 2, 2, 2, 2),
    ("MACE", 101, 2, 2, 0, 5, 1, 0, 1, 2, 0, 2, 2, 2, 2, 2),
    ("QUARTERSTAFF", 102, 2, 2, 1, 5, 1, 1, 1, 2, 1, 2, 2, 2, 2, 2),
    ("CROSSBOW", 103, 2, 2, 0, 5, 0, 1, 1, 2, 0, 2, 2, 2, 2, 2),
    ("LONGBOW", 104, 2, 2, 0, 5, 0, 0, 1, 2, 0, 2, 2, 2, 2, 2),
    ("SHORTBOW", 105, 2, 2, 0, 5, 0, 1, 1, 2, 0, 2, 2, 2, 2, 2),
    ("DART", 106, 2, 2, 1, 5, 0, 1, 1, 2, 1, 2, 2, 2, 2, 2),
    ("SLING", 107, 2, 2, 1, 5, 1, 1, 1, 2, 1, 2, 2, 2, 2, 2),
    ("2HANDED", 111, 2, 2, 0, 2, 2, 1, 1, 2, 1, 2, 2, 2, 2, 2),
    ("SWORDANDSHIELD", 112, 2, 2, 0, 2, 2, 0, 1, 2, 1, 2, 2, 2, 2, 2),
    ("SINGLEWEAPON", 113, 2, 2, 0, 2, 2, 2, 1, 2, 1, 2, 2, 2, 2, 2),
    ("2WEAPON", 114, 2, 2, 0, 3, 2, 3, 2, 3, 2, 3, 3, 3, 3, 3),
    ("EXTRA2", 116, 4294967296, 4294967296, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0),
]

COLS = [
    "MAGE", "FIGHTER", "CLERIC", "THIEF", "BARD", "PALADIN",
    "DRUID", "RANGER", "FIGHTER_THIEF", "FIGHTER_CLERIC", "CUSTOM_KIT", "ALAGHOR",
]


def _build_tlk(strings: list[str]) -> bytes:
    entries = bytearray()
    blob = bytearray()
    for text in strings:
        raw = text.encode("utf-8")
        entries.extend(struct.pack("<H8sIIII", 3 if raw else 0, b"\0" * 8, 0, 0, len(blob), len(raw)))
        blob.extend(raw)
    str_off = 18 + len(strings) * 26
    header = struct.pack("<8sHII", b"TLK V1  ", 0, len(strings), str_off)
    return header + entries + blob


def _read_tlk(tlk_bytes: bytes, strref: int) -> str:
    cnt, str_off = struct.unpack_from("<II", tlk_bytes, 10)
    if strref < 0 or strref >= cnt:
        return ""
    off = 18 + strref * 26
    _, _, _, _, s_off, s_len = struct.unpack_from("<H8sIIII", tlk_bytes, off)
    return tlk_bytes[str_off + s_off : str_off + s_off + s_len].decode("utf-8", "replace")


def _build_weapprof() -> bytes:
    lines = [
        "2DA V1.0",
        "0",
        "ID NAME_REF DESC_REF " + " ".join(COLS),
    ]
    for row in ALL_WEAP_ROWS:
        lines.append(" ".join(str(x) for x in row))
    return ("\r\n".join(lines) + "\r\n").encode("ascii")


def _build_racethac() -> bytes:
    lines = [
        "2DA V1.0",
        "0",
        "LABEL HUMAN ELF HALFLING CUSTOM_RACE",
    ]
    for row in ALL_WEAP_ROWS[1:-1]:
        lbl, rid = row[0], row[1]
        elf = 1 if rid in (90, 91, 104, 105) else 0
        hlf = 1 if rid == 107 else 0
        cst = 2 if rid == 89 else (1 if rid == 96 else 0)
        lines.append(f"{rid} {lbl} 0 {elf} {hlf} {cst}")
    return ("\r\n".join(lines) + "\r\n").encode("ascii")


def _build_stats_ids() -> bytes:
    lines = [
        "IDS V1.0",
        "88 STONESKINS",
        "89 PROFICIENCYBASTARDSWORD",
        "90 PROFICIENCYLONGSWORD",
        "91 PROFICIENCYSHORTSWORD",
        "92 PROFICIENCYAXE",
        "93 PROFICIENCYTWOHANDEDSWORD",
        "94 PROFICIENCYKATANA",
        "95 PROFICIENCYSCIMITARWAKISASHININJATO",
        "96 PROFICIENCYDAGGER",
        "97 PROFICIENCYWARHAMMER",
        "98 PROFICIENCYSPEAR",
        "99 PROFICIENCYHALBERD",
        "100 PROFICIENCYFLAILMORNINGSTAR",
        "101 PROFICIENCYMACE",
        "102 PROFICIENCYQUARTERSTAFF",
        "103 PROFICIENCYCROSSBOW",
        "104 PROFICIENCYLONGBOW",
        "105 PROFICIENCYSHORTBOW",
        "106 PROFICIENCYDART",
        "107 PROFICIENCYSLING",
        "108 PROFICIENCYBLACKJACK",
        "109 CLERIC_HALLOW",
        "110 CLERIC_ARMOR_OF_FAITH",
        "111 PROFICIENCY2HANDED",
        "112 PROFICIENCYSWORDANDSHIELD",
        "113 PROFICIENCYSINGLEWEAPON",
        "114 PROFICIENCY2WEAPON",
        "115 PROFICIENCYCLUB",
    ]
    return ("\r\n".join(lines) + "\r\n").encode("ascii")


def _build_itm(
    prof: int,
    cat: int = 20,
    flags: int = 4,
    unid_ref: int = 1,
    id_ref: int = 1,
    eq_effects: list[tuple[int, int, int]] | None = None,
    ab_effects: list[tuple[int, int, int]] | None = None,
) -> bytes:
    eq = eq_effects or []
    ab = ab_effects or []
    hdr = bytearray(0x72)
    hdr[0:8] = b"ITM V1  "
    struct.pack_into("<II", hdr, 0x08, 1, 1)
    struct.pack_into("<I", hdr, 0x18, flags)
    struct.pack_into("<H", hdr, 0x1C, cat)
    hdr[0x31] = prof
    struct.pack_into("<II", hdr, 0x50, unid_ref, id_ref)
    ab_cnt = 1 if ab else 0
    ab_off = 0x72
    fx_off = 0x72 + ab_cnt * 0x38
    struct.pack_into("<IHIHH", hdr, 0x64, ab_off, ab_cnt, fx_off, 0, len(eq))
    ab_bytes = bytearray()
    if ab_cnt:
        ab_bytes = bytearray(0x38)
        ab_bytes[0] = 1
        struct.pack_into("<HH", ab_bytes, 0x1E, len(ab), len(eq))
    fx_bytes = bytearray()
    for op, p1, p2 in eq + ab:
        blk = bytearray(0x30)
        struct.pack_into("<HBBII", blk, 0, op, 1, 0, p1, p2)
        blk[0x0C] = 2
        blk[0x12] = 100
        fx_bytes.extend(blk)
    return bytes(hdr + ab_bytes + fx_bytes)


def _build_spl(effects: list[tuple[int, int, int]]) -> bytes:
    hdr = bytearray(0x72)
    hdr[0:8] = b"SPL V1  "
    struct.pack_into("<II", hdr, 0x08, 1, 1)
    ab_off = 0x72
    fx_off = 0x72 + 0x28
    struct.pack_into("<IHIHH", hdr, 0x64, ab_off, 1, fx_off, 0, 0)
    ab = bytearray(0x28)
    ab[0] = 1
    struct.pack_into("<HH", ab, 0x1E, len(effects), 0)
    fx = bytearray()
    for op, p1, p2 in effects:
        blk = bytearray(0x30)
        struct.pack_into("<HBBII", blk, 0, op, 1, 0, p1, p2)
        blk[0x0C] = 1
        blk[0x12] = 100
        fx.extend(blk)
    return bytes(hdr + ab + fx)


def _build_eff(opcode: int, p1: int, p2: int) -> bytes:
    eff = bytearray(0x110)
    eff[0:8] = b"EFF V2.0"
    eff[8:16] = b"EFF V2.0"
    struct.pack_into("<IIIII", eff, 0x10, opcode, 1, 0, p1, p2)
    return bytes(eff)


def _fx_v1(opcode: int, p1: int, p2: int) -> bytes:
    blk = bytearray(0x30)
    struct.pack_into("<HBBII", blk, 0, opcode, 1, 0, p1, p2)
    blk[0x0C] = 9
    blk[0x12] = 100
    return bytes(blk)


def _fx_v2(opcode: int, p1: int, p2: int) -> bytes:
    blk = bytearray(0x108)
    struct.pack_into("<IIIIII", blk, 8, opcode, 1, 0, p1, p2, 9)
    struct.pack_into("<H", blk, 0x24, 100)
    blk[0xA8:0xB0] = b"SENTINEL"
    return bytes(blk)


def _build_cre(
    *,
    dv: str,
    cls: int,
    kit: int = 0x40000000,
    dual_flags: int = 0,
    lvl1: int = 8,
    lvl2: int = 0,
    fx_ver: int = 1,
    effects: list[tuple[int, int, int]] | None = None,
    items: list[tuple[str, int]] | None = None,
    effects_before_slots: bool = False,
) -> bytes:
    cre = bytearray(0x2D4)
    cre[0:8] = b"CRE V1.0"
    struct.pack_into("<II", cre, 0x08, 1, 1)
    struct.pack_into("<H", cre, 0x10, dual_flags)
    cre[0x33] = fx_ver
    cre[0x234] = lvl1
    cre[0x235] = lvl2
    # Encoded CRE kit swaps high/low words relative to KITIDS.
    enc_kit = ((kit & 0xFFFF) << 16) | ((kit >> 16) & 0xFFFF)
    struct.pack_into("<I", cre, 0x244, enc_kit)
    cre[0x273] = cls
    dv_b = dv.encode("ascii")[:31]
    cre[0x280 : 0x280 + len(dv_b)] = dv_b

    fx_list = effects or []
    fx_bytes = bytearray()
    for op, p1, p2 in fx_list:
        fx_bytes.extend(_fx_v2(op, p1, p2) if fx_ver == 1 else _fx_v1(op, p1, p2))

    slot_tbl = bytearray(b"\xFF\xFF" * 40)
    itm_tbl = bytearray()
    for idx, (resref, slot) in enumerate(items or []):
        struct.pack_into("<H", slot_tbl, slot * 2, idx)
        entry = bytearray(20)
        rb = resref.encode("ascii")[:8]
        entry[: len(rb)] = rb
        itm_tbl.extend(entry)

    off = 0x2D4
    if effects_before_slots:
        fx_off = off
        off += len(fx_bytes)
        slot_off = off
        off += len(slot_tbl)
        itm_off = off
        payload = fx_bytes + slot_tbl + itm_tbl
    else:
        slot_off = off
        off += len(slot_tbl)
        itm_off = off
        off += len(itm_tbl)
        fx_off = off
        payload = slot_tbl + itm_tbl + fx_bytes

    struct.pack_into("<II", cre, 0x2A0, 0x2D4, 0)
    struct.pack_into("<II", cre, 0x2A8, 0x2D4, 0)
    struct.pack_into("<II", cre, 0x2B0, 0x2D4, 0)
    struct.pack_into("<III", cre, 0x2B8, slot_off, itm_off, len(items or []))
    struct.pack_into("<II", cre, 0x2C4, fx_off, len(fx_list))
    return bytes(cre + payload)


def _read_cre_op233(cre_bytes: bytes) -> list[tuple[int, int]]:
    fx_ver = cre_bytes[0x33]
    fx_off, fx_cnt = struct.unpack_from("<II", cre_bytes, 0x2C4)
    stride = 0x108 if fx_ver == 1 else 0x30
    out = []
    for i in range(fx_cnt):
        at = fx_off + i * stride
        op = struct.unpack_from("<I", cre_bytes, at + 8)[0] if fx_ver == 1 else struct.unpack_from("<H", cre_bytes, at)[0]
        if op == 233:
            p1, p2 = struct.unpack_from("<II", cre_bytes, at + (0x14 if fx_ver == 1 else 0x04))
            out.append((p2, p1))
    return out


def _write_key_and_bif(root: Path, resources: list[tuple[str, str, bytes]]) -> None:
    bif_path = root / "data" / "gp702.bif"
    bif_path.parent.mkdir(parents=True, exist_ok=True)
    table_off = 0x14
    payload_off = table_off + len(resources) * 0x10
    table = bytearray()
    payloads = bytearray()
    for idx, (resref, ext, payload) in enumerate(resources):
        table.extend(struct.pack("<IIIHH", idx, payload_off + len(payloads), len(payload), RESOURCE_TYPES[ext], 0))
        payloads.extend(payload)
    bif_path.write_bytes(struct.pack("<4s4sIII", b"BIFF", b"V1  ", len(resources), 0, table_off) + table + payloads)

    bif_name = b"data\\gp702.bif\0"
    bif_table_off = 0x18
    res_table_off = bif_table_off + 0x0C
    names_off = res_table_off + len(resources) * 0x0E
    key = bytearray(struct.pack("<8sIIII", b"KEY V1  ", 1, len(resources), bif_table_off, res_table_off))
    key.extend(struct.pack("<IIHH", len(payloads) + payload_off, names_off, len(bif_name), 0))
    for idx, (resref, ext, _) in enumerate(resources):
        key.extend(struct.pack("<8sHI", resref.encode("ascii").ljust(8, b"\0"), RESOURCE_TYPES[ext], idx))
    key.extend(bif_name)
    (root / "chitin.key").write_bytes(key)


class SyntheticGroupedProfGame:
    def __init__(self, root: Path, *, mode: str = "bg2ee") -> None:
        self.root = root
        self.mode = mode
        self.override = root / "override"
        self.override.mkdir(parents=True)
        shutil.copy2(ROOT / SETUP_NAME, root / SETUP_NAME)
        shutil.copytree(ROOT / MOD_NAME, root / MOD_NAME)

        tlk_strings = [
            "",
            "STATISTICS:\r\n\r\nDamage: 1d8\r\nProficiency Type: Long Sword\r\nType: One-handed",
            "Generic Weapon",
            "STATISTICS:\r\n\r\nSchaden: 1W8\r\nFertigkeit: Bastardschwert\r\nTyp: 1-händig",
        ]
        lang = root / "lang" / "en_us"
        lang.mkdir(parents=True)
        (lang / "dialog.tlk").write_bytes(_build_tlk(tlk_strings))

        class_ids = (
            "IDS V1.0\r\n1 MAGE\r\n2 FIGHTER\r\n3 CLERIC\r\n4 THIEF\r\n5 BARD\r\n"
            "6 PALADIN\r\n7 FIGHTER_MAGE\r\n8 FIGHTER_CLERIC\r\n9 FIGHTER_THIEF\r\n"
            "11 DRUID\r\n12 RANGER\r\n19 SORCERER\r\n"
        ).encode("ascii")
        trigger_ids = (
            "IDS V1.0\r\n"
            "0x4044 CheckStat(O:Object*,I:Value*,I:StatNum*Stats)\r\n"
            "0x4045 CheckStatGT(O:Object*,I:Value*,I:StatNum*Stats)\r\n"
            "0x4046 CheckStatLT(O:Object*,I:Value*,I:StatNum*Stats)\r\n"
        ).encode("ascii")
        action_ids = b"IDS V1.0\r\n0 NoAction()\r\n"
        object_ids = b"IDS V1.0\r\n1 Myself\r\n"
        kitlist = (
            "2DA V1.0\r\n*\r\n"
            "ROWNAME LOWER MIXED HELP ABILITIES PROFICIENCY UNUSABLE CLASS KITIDS\r\n"
            "0 RESERVE * * * * * * *\r\n"
            "1 CUSTOM_KIT 1 1 1 CLABFI02 13 0x00004000 2 0x00004001\r\n"
            "2 ALAGHOR 1 1 1 CLABPR01 14 0x00004000 3 0x00004002\r\n"
        ).encode("ascii")
        pdialog = (
            "2DA V1.0\r\n*\r\nPOST_DIALOG_FILE JOIN_DIALOG_FILE DREAM_SCRIPT_FILE\r\n"
            "KELDORN KELDORP KELDORJ KELDORD\r\n"
            "MAZZY MAZZYP MAZZYJ MAZZYD\r\n"
            "YESLICK YESLICKP YESLICKJ YESLICKD\r\n"
            "CUSTOMFT CUSTP CUSTJ CUSTD\r\n"
        ).encode("ascii")

        resources: list[tuple[str, str, bytes]] = [
            ("WEAPPROF", "2DA", _build_weapprof()),
            ("STATS", "IDS", _build_stats_ids()),
            ("CLASS", "IDS", class_ids),
            ("TRIGGER", "IDS", trigger_ids),
            ("ACTION", "IDS", action_ids),
            ("OBJECT", "IDS", object_ids),
            ("KITLIST", "2DA", kitlist),
            ("PDIALOG", "2DA", pdialog),
        ]

        if mode in ("bg2ee", "eet"):
            resources.append(("RACETHAC", "2DA", _build_racethac()))
        if mode == "eet":
            resources.append((
                "CAMPAIGN",
                "2DA",
                (
                    "2DA V1.0\r\n*\r\nWORLDSCRIPT PDIALOG\r\n"
                    "SOA BALDUR PDIALOG\r\n"
                    "SOD BDBALDUR BDDIALOG\r\n"
                ).encode("ascii"),
            ))
            resources.append((
                "BDDIALOG",
                "2DA",
                b"2DA V1.0\r\n*\r\nPOST JOIN DREAM\r\nBDCOMP BDCOMPP BDCOMPJ BDCOMPD\r\n",
            ))
            # Markers for GAME_IS ~eet~
            resources.append(("OH6000", "ARE", b"ARE V1.0" + b"\0" * 0x100))
            (self.override / "eet.flag").write_bytes(b"synthetic EET marker\r\n")
        elif mode == "bg2ee":
            resources.append(("OH6000", "ARE", b"ARE V1.0" + b"\0" * 0x100))
        elif mode == "iwdee":
            resources.append(("HOWPARTY", "2DA", b"2DA V1.0\r\n*\r\n"))

        # Weapons for all 20 vanilla proficiency IDs + 1 ring (untouched) + German weapon
        for pid in sorted(EXPECTED_GROUP_MAP):
            resources.append((f"WP{pid}", "ITM", _build_itm(pid, cat=20, unid_ref=1, id_ref=1)))
        resources.append(("DEWPN", "ITM", _build_itm(89, cat=20, unid_ref=3, id_ref=3)))
        resources.append(("RING01", "ITM", _build_itm(0, cat=10, unid_ref=2, id_ref=2)))
        resources.append(("EQ233", "ITM", _build_itm(94, eq_effects=[(233, 2, 94), (233, 1, (1 << 16) | 96)])))
        resources.append(("SHLD01", "ITM", _build_itm(0, cat=12, unid_ref=2, id_ref=2)))

        # Spells and EFFs
        resources.append(("SPL233", "SPL", _build_spl([(233, 1, 94), (233, 1, (1 << 16) | 96)])))
        resources.append(("EFF233", "EFF", _build_eff(233, 2, 103)))

        # Creatures
        resources.extend([
            ("CREV1NJ", "CRE", _build_cre(dv="MOBS", cls=2, fx_ver=0, effects=[(233, 2, 89), (233, 3, 93), (233, 1, 109), (233, 1, (1 << 16) | 96)])),
            ("CREV2NJ", "CRE", _build_cre(dv="MOBV2", cls=2, fx_ver=1, effects=[(233, 1, 91), (233, 4, 96), (233, 1, 110)])),
            # Keldorn: Paladin (cap 2) with Longsword 2 + Bastard 1 + 2H 2 + Crossbow 2 = 7 pips -> Large 2, Missile 2, 2H Style 2, Blunt 1
            ("KELDOR9", "CRE", _build_cre(
                dv="KELDORN", cls=6, fx_ver=1,
                effects=[(233, 2, 90), (233, 1, 89), (233, 2, 93), (233, 2, 103)],
                items=[("WP93", 9), ("WP103", 10)],
                effects_before_slots=True,
            )),
            # Mazzy: intentional over-cap Shortbow 5 -> Bows 5 preserved
            ("MAZZY9", "CRE", _build_cre(dv="MAZZY", cls=2, fx_ver=1, effects=[(233, 5, 105), (233, 2, 91)])),
            # Custom F/T with 1 Shortsword + 1 Dagger -> 2 Small Swords
            ("CUSTFT", "CRE", _build_cre(dv="CUSTOMFT", cls=9, fx_ver=1, effects=[(233, 1, 91), (233, 1, 96), (233, 1, 114)])),
            # Yeslick F/C with ALAGHOR kit via CBRKPKIT redirect
            ("YESL5", "CRE", _build_cre(dv="YESLICK", cls=8, kit=0x00004002, fx_ver=1, effects=[(233, 2, 97), (233, 1, 101), (233, 1, 112)])),
        ])
        if mode == "eet":
            resources.append(("BDCOMP", "CRE", _build_cre(dv="BDCOMP", cls=6, fx_ver=1, effects=[(233, 2, 89), (233, 2, 90)], items=[("WP98", 9), ("SHLD01", 2)])))

        _write_key_and_bif(root, resources)

        # Optional cbkwpn.2da + cbrkpkit.2da + a compiled bcs (lowercase for Linux WeiDU)
        (self.override / "cbkwpn.2da").write_text(
            "2DA V1.0\r\n*\r\nCLASS KIT TARGET_TYPE TARGET_ID RULE\r\n"
            "TEM_LS * 16386 PROF 90 ALLOW\r\n"
            "TEM_BS * 16386 PROF 89 ALLOW\r\n"
            "SHAR_DG * 16387 PROF 96 ALLOW\r\n",
            encoding="ascii",
        )
        (self.override / "cbrkpkit.2da").write_text(
            "2DA V1.0\r\n*\r\nCLASS KIT TABLE\r\n"
            "YESL_FC 8 16386 ALAGHOR\r\n",
            encoding="ascii",
        )

        # Compile a minimal BCS checking CheckStatGT(Myself,0,PROFICIENCYKATANA)
        baf = root / "test702.baf"
        baf.write_text('IF\r\n  CheckStatGT(Myself,0,PROFICIENCYKATANA)\r\nTHEN\r\n  RESPONSE #100\r\n    NoAction()\r\nEND\r\n', encoding="ascii")
        res = subprocess.run(
            [str(WEIDU), "--game", str(root), "--no-exit-pause", "--noautoupdate", "--no-auto-tp2", "--use-lang", "en_us", str(baf), "--out", str(self.override)],
            cwd=root, capture_output=True, text=True, timeout=30, check=False,
        )
        assert res.returncode == 0, res.stdout + res.stderr
        assert self.has_override("test702.bcs"), "test702.bcs missing"
        baf.unlink()

    def override_file(self, name: str) -> Path:
        target = name.lower()
        for entry in self.override.iterdir():
            if entry.name.lower() == target:
                return entry
        raise FileNotFoundError(self.override / name)

    def has_override(self, name: str) -> bool:
        target = name.lower()
        return any(entry.name.lower() == target for entry in self.override.iterdir())

    def run_weidu(self, *, uninstall: bool = False) -> subprocess.CompletedProcess[str]:
        flag = "--force-uninstall-list" if uninstall else "--force-install-list"
        return subprocess.run(
            [
                str(WEIDU), SETUP_NAME, "--game", str(self.root),
                flag, str(COMPONENT), "--language", "0", "--use-lang", "en_us",
                "--no-exit-pause", "--noautoupdate", "--no-auto-tp2", "--quick-log",
            ],
            cwd=self.root, capture_output=True, text=True, timeout=60, check=False,
        )


@unittest.skipIf(WEIDU is None, "WeiDU executable not found")
class GroupedProficienciesInstallerTests(unittest.TestCase):
    def test_bg2ee_eet_iwdee_install_reinstall_and_byte_exact_uninstall(self) -> None:
        for mode in ("bg2ee", "eet", "iwdee"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory(prefix=f"cbm-gp702-{mode}-") as raw:
                game = SyntheticGroupedProfGame(Path(raw) / "game", mode=mode)
                before = {k: v for k, v in _file_tree(game.root).items() if not _is_weidu_artifact(k)}

                first = game.run_weidu()
                self.assertEqual(0, first.returncode, first.stdout + first.stderr)
                self.assertIn("SUCCESSFULLY INSTALLED", first.stdout + first.stderr)
                self.assertNotIn("INSTALLED WITH WARNINGS", (first.stdout + first.stderr).upper())

                tlk = (game.root / "lang" / "en_us" / "dialog.tlk").read_bytes()
                # Shared base strref 1 must remain unmodified!
                self.assertIn("Proficiency Type: Long Sword", _read_tlk(tlk, 1))

                # 1. Items: 0x31 mapped, descriptions updated via fresh strrefs, ring byte-identical
                for old_id, expected_id in EXPECTED_GROUP_MAP.items():
                    itm = game.override_file(f"WP{old_id}.ITM").read_bytes()
                    self.assertEqual(expected_id, itm[0x31])
                    u_ref = struct.unpack_from("<i", itm, 0x50)[0]
                    self.assertGreater(u_ref, 3)
                    self.assertNotIn("Long Sword", _read_tlk(tlk, u_ref))

                de_itm = game.override_file("DEWPN.ITM").read_bytes()
                self.assertEqual(90, de_itm[0x31])
                self.assertIn("Fertigkeit: Large Swords", _read_tlk(tlk, struct.unpack_from("<i", de_itm, 0x50)[0]))
                self.assertFalse(game.has_override("RING01.ITM"))

                eq_itm = game.override_file("EQ233.ITM").read_bytes()
                self.assertEqual(95, eq_itm[0x31])
                fx_off = struct.unpack_from("<I", eq_itm, 0x6A)[0]
                self.assertEqual((95, 0), struct.unpack_from("<HH", eq_itm, fx_off + 0x08))
                self.assertEqual((91, 1), struct.unpack_from("<HH", eq_itm, fx_off + 0x30 + 0x08))

                # 2. WEAPPROF.2DA: 9 groups merged, 11 retired zeroed, styles & EXTRA2 preserved
                wp_lines = game.override_file("WEAPPROF.2DA").read_text(encoding="ascii").splitlines()
                wp_by_id = {}
                for line in wp_lines[3:]:
                    toks = line.split()
                    if len(toks) > 4 and toks[1].isdigit():
                        wp_by_id[int(toks[1])] = toks
                self.assertEqual("LARGE_SWORDS", wp_by_id[90][0])
                self.assertEqual("CURVED_BLADES", wp_by_id[95][0])
                self.assertEqual("1", wp_by_id[95][10])  # DRUID scimitar -> Curved Blades 1
                self.assertEqual("0", wp_by_id[90][10])  # DRUID Large Swords 0
                self.assertEqual("1", wp_by_id[107][6])  # CLERIC Sling -> Missile Weapons 1
                for ret_id in (89, 93, 94, 96, 97, 99, 102, 103, 105, 106, 115):
                    self.assertEqual(f"UNUSED_{ret_id}", wp_by_id[ret_id][0])
                    self.assertEqual(["0"] * len(COLS), wp_by_id[ret_id][4:])
                self.assertEqual("3", wp_by_id[114][5])  # 2WEAPON untouched
                self.assertEqual("EXTRA2", wp_by_id[116][0])
                self.assertIn("<DOTS5>", _read_tlk(tlk, int(wp_by_id[90][3])))

                # 3. RACETHAC.2DA (when present)
                if mode in ("bg2ee", "eet"):
                    rt_lines = game.override_file("RACETHAC.2DA").read_text(encoding="ascii").splitlines()
                    rt_by_id = {int(l.split()[0]): l.split() for l in rt_lines[3:] if l.split() and l.split()[0].isdigit()}
                    self.assertEqual("2", rt_by_id[90][5])  # CUSTOM_RACE max(89=2,90=0,93=0)
                    self.assertEqual("1", rt_by_id[91][5])  # CUSTOM_RACE max(91=0,96=1)
                    self.assertEqual("0", rt_by_id[89][5])
                else:
                    self.assertFalse(game.has_override("RACETHAC.2DA"))

                # 4. CBKWPN.2DA remapped & deduplicated (90 + 89 -> single 90)
                cbk_rows = [l.split() for l in game.override_file("CBKWPN.2DA").read_text(encoding="ascii").splitlines()[3:] if l.split()]
                self.assertEqual(2, len(cbk_rows))
                self.assertEqual(["90", "91"], [r[4] for r in cbk_rows])

                # 5. SPL, EFF, BCS, STATS.IDS
                spl = game.override_file("SPL233.SPL").read_bytes()
                spl_fx = struct.unpack_from("<I", spl, 0x6A)[0]
                self.assertEqual((95, 0), struct.unpack_from("<HH", spl, spl_fx + 0x08))
                self.assertEqual((91, 1), struct.unpack_from("<HH", spl, spl_fx + 0x30 + 0x08))
                eff = game.override_file("EFF233.EFF").read_bytes()
                self.assertEqual(107, struct.unpack_from("<I", eff, 0x20)[0])
                bcs_txt = game.override_file("TEST702.BCS").read_text(encoding="ascii")
                self.assertIn("95", bcs_txt)
                stats_txt = game.override_file("STATS.IDS").read_text(encoding="ascii")
                self.assertIn("95 PROFICIENCYCURVEDBLADES", stats_txt)
                self.assertIn("89 UNUSEDPROF89", stats_txt)
                self.assertIn("109 CLERIC_HALLOW", stats_txt)

                # 6. CREs (V1/V2 non-joinable, Keldorn slot-growing reallocation, Mazzy 5-pip, F/T 1+1->2, Yeslick CBRKPKIT)
                v1_nj = _read_cre_op233(game.override_file("CREV1NJ.CRE").read_bytes())
                self.assertEqual([(90, 3), (109, 1), ((1 << 16) | 91, 1)], v1_nj)
                v2_nj = game.override_file("CREV2NJ.CRE").read_bytes()
                self.assertEqual(1, v2_nj[0x33])
                self.assertEqual([(91, 4), (110, 1)], _read_cre_op233(v2_nj))

                keldorn = dict(_read_cre_op233(game.override_file("KELDOR9.CRE").read_bytes()))
                self.assertEqual(7, sum(keldorn.values()))
                self.assertEqual(2, keldorn[90])
                self.assertEqual(2, keldorn[107])
                self.assertEqual(2, keldorn[111])

                mazzy = dict(_read_cre_op233(game.override_file("MAZZY9.CRE").read_bytes()))
                self.assertEqual({104: 5, 91: 2}, mazzy)

                custft = dict(_read_cre_op233(game.override_file("CUSTFT.CRE").read_bytes()))
                self.assertEqual({91: 2, 114: 1}, custft)

                yeslick = dict(_read_cre_op233(game.override_file("YESL5.CRE").read_bytes()))
                self.assertEqual(4, sum(yeslick.values()))
                self.assertEqual(2, yeslick[101])

                if mode == "eet":
                    bdcomp = dict(_read_cre_op233(game.override_file("BDCOMP.CRE").read_bytes()))
                    self.assertEqual(4, sum(bdcomp.values()))
                    self.assertEqual(2, bdcomp[90])
                    self.assertGreaterEqual(bdcomp.get(98, 0) + bdcomp.get(112, 0), 2)

                # 7. Idempotent reinstall + byte-exact uninstall
                second = game.run_weidu()
                self.assertEqual(0, second.returncode, second.stdout + second.stderr)
                self.assertNotIn("INSTALLED WITH WARNINGS", (second.stdout + second.stderr).upper())

                uninst = game.run_weidu(uninstall=True)
                self.assertEqual(0, uninst.returncode, uninst.stdout + uninst.stderr)
                before_no_tlk = {k: v for k, v in before.items() if not k.endswith("DIALOG.TLK")}
                after_no_tlk = {
                    k: v for k, v in _file_tree(game.root).items()
                    if not _is_weidu_artifact(k) and not k.endswith("DIALOG.TLK")
                }
                self.assertEqual(before_no_tlk, after_no_tlk)
                tlk_after = (game.root / "lang" / "en_us" / "dialog.tlk").read_bytes()
                self.assertEqual("Proficiency Type: Long Sword", _read_tlk(tlk_after, 1).splitlines()[-2])
                self.assertEqual("Generic Weapon", _read_tlk(tlk_after, 2))

    def test_we_overwrite_and_dual_class_reallocation(self) -> None:
        with tempfile.TemporaryDirectory(prefix="cbm-gp702-dc-") as raw:
            game = SyntheticGroupedProfGame(Path(raw) / "game", mode="bg2ee")
            # Hand-edit weapprof.2da and add a reactivated Fighter(7)->Cleric(8) dual-class companion
            wp_path = game.override / "weapprof.2da"
            wp_path.write_text(
                game.override_file("weapprof.2da").read_text(encoding="ascii")
                if game.has_override("weapprof.2da") else _build_weapprof().decode("ascii"),
                encoding="ascii",
            )
            with open(game.override / "anomen.cre", "wb") as f:
                f.write(_build_cre(
                    dv="ANOMEN", cls=8, dual_flags=0x0008, lvl1=7, lvl2=8, fx_ver=1,
                    effects=[(233, 2, 101), (233, 2, 97), (233, 2, 100)],
                ))
            # Add ANOMEN to pdialog.2da in override
            (game.override / "pdialog.2da").write_text(
                "2DA V1.0\r\n*\r\nPOST_DIALOG_FILE JOIN_DIALOG_FILE DREAM_SCRIPT_FILE\r\n"
                "KELDORN KELDORP KELDORJ KELDORD\r\n"
                "ANOMEN ANOMENP ANOMENJ ANOMEND\r\n",
                encoding="ascii",
            )
            res = game.run_weidu()
            self.assertEqual(0, res.returncode, res.stdout + res.stderr)
            anomen = dict(_read_cre_op233(game.override_file("ANOMEN.CRE").read_bytes()))
            # Reactivated Fighter(7)->Cleric(8) keeps Fighter cap 5 on Blunt (101) -> 2+2=4, plus Spiked (100) 2
            self.assertEqual({101: 4, 100: 2}, anomen)


if __name__ == "__main__":
    unittest.main()
