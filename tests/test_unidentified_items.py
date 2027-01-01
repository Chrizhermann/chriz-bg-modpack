"""Lua and x64-emulated display checks, without a game process or game files."""
from pathlib import Path

import pytest
from lupa import lua51, luajit21
from keystone import Ks, KS_ARCH_X86, KS_MODE_64
from unicorn import Uc, UC_ARCH_X86, UC_MODE_64, UC_PROT_READ
from unicorn import x86_const as x86

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "chriz-bg-modpack/unidentified-items"


def hook_rows():
    rows = []
    for line in (SOURCE / "hooks.2da").read_text().splitlines()[3:]:
        name, pattern, offset, register, field, mapping = line.split()
        rows.append(dict(name=name, pattern=pattern, callOffset=int(offset),
                         itemRegister=register, fieldOffset=int(field), mapOffset=int(mapping)))
    return rows


@pytest.fixture(params=[lua51.LuaRuntime, luajit21.LuaRuntime], ids=["lua51", "luajit21"])
def runtime(request):
    lua = request.param(unpack_returned_tuples=True)
    lua.execute((SOURCE / "cbmid.lua").read_text())
    lua.execute('''
        calls = {allocated=0, freed=0, writes=0, hooks=0, disabled=0, enabled=0}
        memory, labels, patched, strings = {}, {}, {}, {}
        EEex_Active = true
        EEex_HookIntegrityWatchdogRegister = {R8=8}
        EEex_TryLabel = function(name) return labels[name] end
        EEex_ReadU8 = function(addr) assert(memory[addr], "Invalid read"); return memory[addr] end
        EEex_Read32 = function(addr)
            local n = 0
            for i=0,3 do n = n + EEex_ReadU8(addr+i) * 256^i end
            if n >= 2147483648 then n = n - 4294967296 end
            return n
        end
        EEex_WriteU8 = function(addr, val)
            assert(val == math.floor(val) and val >= 0 and val <= 255, "arg #2 too large (max: 255)")
            calls.writes=calls.writes+1; memory[addr]=val
        end
        -- InfinityLoader's EEex_Write8 is int8: code bytes above 127 are refused.
        EEex_Write8 = function(addr, val)
            assert(val == math.floor(val) and val >= -128 and val <= 127, "arg #2 too large (max: 127)")
            calls.writes=calls.writes+1; memory[addr]=val % 256
        end
        EEex_Malloc = function(size) calls.allocated=calls.allocated+1; allocationSize=size; return 0x300000 end
        EEex_Free = function(ptr) calls.freed=calls.freed+1 end
        EEex_WriteLString = function(ptr, val, size)
            if failWrite then error("simulated allocation population failure") end
            assert(size==8); strings[ptr]=val
        end
        EEex_Write64 = function(at,v) memory[at]=v end
        EEex_DisableCodeProtection = function() calls.disabled=calls.disabled+1 end
        EEex_EnableCodeProtection = function() calls.enabled=calls.enabled+1 end
        EEex_HookBeforeCallWithLabels = function(addr, labelPairs, asm)
            calls.hooks=calls.hooks+1
            assert(labelPairs[1][1]=="hook_integrity_watchdog_ignore_registers")
            assert(labelPairs[1][2][1]==8)
            patched[#patched+1] = {addr=addr, asm=asm[1]}
            for i=0,4 do memory[addr+i]=0x90 end
            if failHook == calls.hooks then error("simulated hook failure") end
        end
        config = {schema=1, fallback={inventory="NEUTRAL",ground="SACK",picture=""},
            types={[1]={inventory="AMULET",ground="GAMUL",picture="CAMUL"},
                   [72]={inventory="HAT",ground="GHAT",picture="CHAT"}}, hooks={}}
    ''')
    config = lua.globals().config
    memory = lua.globals().memory
    for index, row in enumerate(hook_rows(), 1):
        config.hooks[index] = lua.table_from(row)
        address = 0x10000 + index * 0x100
        lua.globals().labels["CBMID::" + row["name"]] = address
        prefix = bytes.fromhex(row["pattern"])
        for offset, value in enumerate(prefix):
            memory[address - len(prefix) + offset] = value
        call = b'\xe8' + (0x5000 - address - 5).to_bytes(4, 'little', signed=True)
        for offset, value in enumerate(call):
            memory[address + offset] = value
    return lua


def snapshot(lua):
    return dict(lua.globals().memory.items())


def test_all_hooks_and_process_lifetime_mapping(runtime):
    g = runtime.globals()
    assert g.CBMID.install(g.config) is True
    assert g.calls.hooks == 4
    assert g.calls.disabled == g.calls.enabled == 1
    # A pre-existing configuration's donor and fallback artwork is ignored.
    assert g.strings[0x300000] == 'IBAG02\0\0'
    assert g.strings[0x300000 + 2 * 32] == 'IAMUL02\0'
    assert g.strings[0x300000 + 4 * 32] == 'IBELT01\0'
    assert g.strings[0x300000 + 73 * 32] == '1HELM01\0'
    assert g.strings[0x300000 + 16] == 'CBAG02\0\0'
    # A UI/script reload must not patch a hook twice or free its data.
    runtime.execute((SOURCE / "cbmid.lua").read_text())
    assert g.CBMID.install(g.config) is False
    assert g.calls.hooks == 4 and g.calls.allocated == 1 and g.calls.freed == 0


@pytest.mark.parametrize('bad', ['missing_label', 'changed_prefix', 'changed_call', 'wrong_target'])
def test_all_sites_validated_before_any_native_write(runtime, bad):
    g = runtime.globals()
    address = g.labels['CBMID::LuaPicture']
    if bad == 'missing_label': g.labels['CBMID::LuaPicture'] = None
    if bad == 'changed_prefix': g.memory[address - 1] = 0
    if bad == 'changed_call': g.memory[address] = 0xE9
    if bad == 'wrong_target': g.memory[address + 1] = (g.memory[address + 1] + 1) % 256
    before = snapshot(runtime)
    with pytest.raises(Exception): g.CBMID.install(g.config)
    assert snapshot(runtime) == before
    assert g.calls.allocated == g.calls.hooks == g.calls.disabled == 0


@pytest.mark.parametrize('failure', [1, 2, 3, 4])
def test_partial_install_rolls_back_every_original_call(runtime, failure):
    g = runtime.globals()
    before = snapshot(runtime)
    g.failHook = failure
    with pytest.raises(Exception, match='simulated hook failure'): g.CBMID.install(g.config)
    assert snapshot(runtime) == before
    assert g.calls.freed == 1 and g.calls.enabled == 1
    assert g.CBMID_State is None


def test_failed_population_frees_buffer_without_changing_code(runtime):
    g = runtime.globals()
    g.failWrite = True
    with pytest.raises(Exception): g.CBMID.install(g.config)
    assert g.calls.freed == 1 and g.calls.disabled == g.calls.hooks == 0


@pytest.mark.parametrize('bad', ['schema', 'resref', 'type', 'duplicate', 'register', 'missing_eeex'])
def test_invalid_configuration_refuses_before_mutation(runtime, bad):
    g = runtime.globals()
    if bad == 'schema': g.config.schema = 2
    if bad == 'resref': g.CBMID.fallback.inventory = 'TOOLONGICON'
    if bad == 'type': g.CBMID.types[65536] = g.CBMID.fallback
    if bad == 'duplicate': g.config.hooks[4] = g.config.hooks[1]
    if bad == 'register': g.config.hooks[4].itemRegister = 'rax'
    if bad == 'missing_eeex': g.EEex_Active = False
    with pytest.raises(Exception): g.CBMID.install(g.config)
    assert g.calls.allocated == g.calls.hooks == g.calls.disabled == 0


@pytest.mark.parametrize('hook', hook_rows(), ids=lambda h: h['name'])
@pytest.mark.parametrize('item_type,anim,prof,icon', [
    (0, '', 0, 'IBAG02'), (1, '', 0, 'IAMUL02'), (35, '', 0, 'IWAND03'),
    (72, '', 0, '1HELM01'), (73, '', 0, 'IBAG02'), (255, '', 0, 'IBAG02'),
    (65535, '', 0, 'IBAG02'), (2, '2A', 0, 'ILEAT01'), (2, '3A', 0, 'ICHAN01'),
    (2, '4A', 0, 'IPLAT01'), (2, '2W', 0, 'ICLCK09'), (2, '4W', 0, 'ICLCK09'),
    (3, '4W', 0, 'IBELT01'), (17, 'MC', 101, 'IBLUN04'), (17, '', 115, 'IBLUN01'),
    (12, 'D4', 0, 'ISHLDL01'), (15, 'BS', 105, 'IBOW05'), (20, 'S2', 93, 'ISW2H01'),
    (20, 'SC', 95, 'ISW1H20'), (19, '', 95, 'ISW1H46'), (20, 'S1', 95, 'ISW1H48'),
])
@pytest.mark.parametrize('flags', [0, 1, 2, 3, 0x80, 0x81, 0xFFFFFFFF])
def test_x64_stub_preserves_everything_except_unidentified_art(hook, item_type, anim, prof, icon, flags):
    # Run the ACTUAL generated assembly, not a Python translation of its logic.
    lua = lua51.LuaRuntime(unpack_returned_tuples=True)
    lua.execute((SOURCE / 'cbmid.lua').read_text())
    code, stack, item, header, buffer = 0x100000, 0x200000, 0x300000, 0x400000, 0x123450000
    max_type = 72
    art = lua.globals().CBMID
    enabled = buffer + 0xF00
    assembly = art.assembly(lua.table_from(hook), buffer, max_type, enabled)
    encoded, _ = Ks(KS_ARCH_X86, KS_MODE_64).asm(assembly, addr=code)
    uc = Uc(UC_ARCH_X86, UC_MODE_64)
    for address in [code, stack, item, header, buffer]: uc.mem_map(address, 0x1000)
    uc.mem_write(code, bytes(encoded))
    uc.mem_write(item + 0x24, flags.to_bytes(4, 'little'))
    uc.mem_write(header + 0x1C, item_type.to_bytes(2, 'little'))
    uc.mem_write(header + 0x22, anim.encode().ljust(2, b'\0'))
    uc.mem_write(header + 0x31, bytes([prof]))
    uc.mem_write(enabled, (1).to_bytes(8, 'little'))
    # Write protection catches any attempted change to the item/resource/map.
    for address in [item, header, buffer]: uc.mem_protect(address, 0x1000, UC_PROT_READ)
    registers = [getattr(x86, 'UC_X86_REG_' + name) for name in
                 ['RAX', 'RBX', 'RCX', 'RDX', 'RSI', 'RDI', 'RBP', 'RSP',
                  'R8', 'R9', 'R10', 'R11', 'R12', 'R13', 'R14', 'R15', 'EFLAGS']]
    for index, register in enumerate(registers): uc.reg_write(register, 0xF1230000 + index)
    uc.reg_write(x86.UC_X86_REG_RSP, stack + 0x800)
    uc.reg_write(getattr(x86, 'UC_X86_REG_' + hook['itemRegister'].upper()), item)
    uc.reg_write(x86.UC_X86_REG_R8, header + hook['fieldOffset'])
    uc.reg_write(x86.UC_X86_REG_EFLAGS, 0xAD7)
    before = {r: uc.reg_read(r) for r in registers}
    uc.emu_start(code, code + len(encoded))
    after = {r: uc.reg_read(r) for r in registers}
    expected = before.copy()
    if not flags & 1:
        entry = item_type + 1 if item_type <= max_type else 0
        row = art.types[item_type] or art.fallback
        if row.inventory != icon:
            variant = next(i for i, v in art.variants.items() if v[1] == item_type and v[2].inventory == icon)
            entry = max_type + 1 + variant
        expected[x86.UC_X86_REG_R8] = buffer + entry * 32 + hook['mapOffset']
    assert after == expected

    # CIR without 630 must leave an unrelated save completely alone.
    uc.mem_write(enabled, bytes(8))
    for reg, value in before.items():
        uc.reg_write(reg, value)
    uc.emu_start(code, code + len(encoded))
    assert {r: uc.reg_read(r) for r in registers} == before


def test_global_component_after_campaign_runtime_reuses_hooks(runtime):
    g = runtime.globals()
    assert g.CBMID.install(g.config, 0xABC000)
    assert not g.CBMID_State["global"]
    runtime.execute((SOURCE / "cbmid.lua").read_text())
    assert not g.CBMID.install(g.config)
    assert g.CBMID_State["global"] and g.memory[0xABC000] == 1
    assert g.calls.hooks == 4
    assert all("MISC59" not in ref and "CBMNTRL" not in ref for ref in g.strings.values())
