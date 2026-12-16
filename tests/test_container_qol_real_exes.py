from __future__ import annotations

from pathlib import Path

import capstone
import keystone
import lupa
import pefile
import pytest
import unicorn
from unicorn import x86_const


REPO_ROOT = Path(__file__).resolve().parent.parent
CZBAG_LUA = REPO_ROOT / "chriz-bg-modpack" / "container-qol" / "czbag.lua"

GAME_EXECUTABLES = (
    ("bg1", Path.home() / "Games" / "Chriz Easy BG Stream" / "bg1" / "Baldur.exe"),
    ("bg2", Path.home() / "Games" / "Chriz Easy BG Stream" / "game" / "Baldur.exe"),
    ("iwd", Path.home() / "Games" / "Chriz Easy IWD Stream 2" / "game" / "icewind.exe"),
)


@pytest.mark.parametrize("game_name,exe_path", GAME_EXECUTABLES, ids=[g[0] for g in GAME_EXECUTABLES])
def test_real_exe_compress_items_signature_and_trampoline_emulation(game_name: str, exe_path: Path) -> None:
    if not exe_path.is_file():
        pytest.skip(f"{exe_path} not present locally")

    pe = pefile.PE(str(exe_path), fast_load=False)
    image_bytes = bytes(pe.get_memory_mapped_image())
    image_base = pe.OPTIONAL_HEADER.ImageBase

    # 1. Run real CZBAG.lua FindCompressItemsAddress() directly over the mapped PE image in lupa
    lua = lupa.LuaRuntime(unpack_returned_tuples=True)
    g = lua.globals()
    g.PE_IMG = image_bytes
    g.PE_BASE = image_base
    lua.execute(
        """
        local img = PE_IMG
        local base = PE_BASE
        local n = #img
        local sbyte = string.byte
        function EEex_ReadU8(addr)
            local off = addr - base + 1
            if off < 1 or off > n then return 0 end
            return sbyte(img, off) or 0
        end
        function EEex_ReadU16(addr)
            local off = addr - base + 1
            if off < 1 or off + 1 > n then return 0 end
            local a, b = sbyte(img, off, off + 1)
            return a + b * 256
        end
        function EEex_ReadU32(addr)
            local off = addr - base + 1
            if off < 1 or off + 3 > n then return 0 end
            local a, b, c, d = sbyte(img, off, off + 3)
            return a + b * 256 + c * 65536 + d * 16777216
        end
        function EEex_ReadLString(addr, maxLen)
            local off = addr - base + 1
            if off < 1 or off > n then return "" end
            local slice = string.sub(img, off, math.min(n, off + maxLen - 1))
            return slice:match("^([^%z]+)") or ""
        end
        """
    )
    lua.execute(CZBAG_LUA.read_text(encoding="utf-8"))

    res = lua.eval(f"CZBAG.FindCompressItemsAddress({image_base})")
    fn_compress, err = res if isinstance(res, tuple) else (res, None)
    assert err is None, f"{game_name}: {err}"
    assert fn_compress is not None

    expected_fn = 0x14024FB10 if game_name == "iwd" else 0x14024FA90
    assert fn_compress == expected_fn, f"Unexpected CompressItems VA {hex(fn_compress)} on {game_name}"

    # 2. Assemble CZBAG BuildCompressTrampoline with Keystone & execute real x64 engine + RemoveAt in Unicorn!
    ks = keystone.Ks(keystone.KS_ARCH_X86, keystone.KS_MODE_64)
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)

    code_base = 0x200000
    data_base = 0x300000
    stack_base = 0x400000
    p_store_cell = data_base
    c_store_addr = data_base + 0x100
    node1_addr = data_base + 0x300
    node2_addr = data_base + 0x400
    item1_addr = data_base + 0x500
    item2_addr = data_base + 0x600

    asm_lines = list(lua.eval(f"CZBAG.BuildCompressTrampoline({p_store_cell}, {fn_compress})").values())
    asm_str = "".join(str(x) for x in asm_lines).replace("#ENDL", "\n")
    trampoline_bytes, _ = ks.asm(asm_str, code_base)

    # Disassemble CStore::CompressItems: call[0] = CPtrList::RemoveAt (run natively!), call[1] = operator delete (stub)
    fn_off = fn_compress - image_base
    call_targets: list[int] = []
    for ins in md.disasm(image_bytes[fn_off : fn_off + 0x100], fn_compress):
        if ins.mnemonic == "call" and ins.op_str.startswith("0x"):
            call_targets.append(int(ins.op_str, 16))
        if ins.mnemonic == "ret":
            break
    assert len(call_targets) >= 2
    delete_tgt = call_targets[1]

    mu = unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_64)
    img_map_size = ((len(image_bytes) + 0xFFF) // 0x1000) * 0x1000
    mu.mem_map(image_base, img_map_size)
    mu.mem_write(image_base, image_bytes)
    mu.mem_map(code_base, 0x10000)
    mu.mem_map(data_base, 0x10000)
    mu.mem_map(stack_base, 0x10000)

    mu.mem_write(code_base, bytes(trampoline_bytes))
    mu.mem_write(delete_tgt, b"\xC3")

    freed_ptrs: list[int] = []

    def _on_delete(uc, address, _size, _user_data):
        if address == delete_tgt:
            freed_ptrs.append(uc.reg_read(x86_const.UC_X86_REG_RCX))

    mu.hook_add(unicorn.UC_HOOK_CODE, _on_delete, begin=delete_tgt, end=delete_tgt + 1)

    # CStore::m_lInventory lives at c_store + 0xA0 (m_pNodeHead at +0xA8, m_pNodeTail at +0xB0, m_nCount at +0xB8)
    mu.mem_write(item1_addr + 0x14, (0).to_bytes(4, "little"))  # stock = 0 -> must unlink & free!
    mu.mem_write(item1_addr + 0x18, (0).to_bytes(4, "little"))  # infinite = 0
    mu.mem_write(item2_addr + 0x14, (3).to_bytes(4, "little"))  # stock = 3 -> must stay!
    mu.mem_write(item2_addr + 0x18, (0).to_bytes(4, "little"))

    mu.mem_write(node1_addr + 0x00, node2_addr.to_bytes(8, "little"))
    mu.mem_write(node1_addr + 0x08, (0).to_bytes(8, "little"))
    mu.mem_write(node1_addr + 0x10, item1_addr.to_bytes(8, "little"))

    mu.mem_write(node2_addr + 0x00, (0).to_bytes(8, "little"))
    mu.mem_write(node2_addr + 0x08, node1_addr.to_bytes(8, "little"))
    mu.mem_write(node2_addr + 0x10, item2_addr.to_bytes(8, "little"))

    cptr_list = c_store_addr + 0xA0
    mu.mem_write(cptr_list + 0x08, node1_addr.to_bytes(8, "little"))  # m_pNodeHead
    mu.mem_write(cptr_list + 0x10, node2_addr.to_bytes(8, "little"))  # m_pNodeTail
    mu.mem_write(cptr_list + 0x18, (2).to_bytes(4, "little"))         # m_nCount = 2

    mu.mem_write(p_store_cell, c_store_addr.to_bytes(8, "little"))

    sentinel = code_base + 0x8000
    rsp = stack_base + 0x8000
    mu.mem_write(rsp, sentinel.to_bytes(8, "little"))
    mu.reg_write(x86_const.UC_X86_REG_RSP, rsp)
    mu.emu_start(code_base, sentinel, count=5000)

    new_head = int.from_bytes(mu.mem_read(cptr_list + 0x08, 8), "little")
    new_tail = int.from_bytes(mu.mem_read(cptr_list + 0x10, 8), "little")
    new_count = int.from_bytes(mu.mem_read(cptr_list + 0x18, 4), "little")
    assert new_head == node2_addr, f"{game_name}: expected node1 unlinked, got head={hex(new_head)}"
    assert new_tail == node2_addr, f"{game_name}: expected tail=node2, got {hex(new_tail)}"
    assert new_count == 1, f"{game_name}: expected count=1 after CompressItems, got {new_count}"
    assert freed_ptrs == [item1_addr], f"{game_name}: expected delete({hex(item1_addr)}), got {freed_ptrs}"
