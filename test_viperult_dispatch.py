"""Offline Unicorn 10/10 verification for Viper Ultimate (007B/007A, v1.07.00_r1 Dev2)."""
import argparse, os, shutil, struct, subprocess
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE
from unicorn.arm_const import (
    UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC,
)

HERE = os.path.dirname(os.path.abspath(__file__))
BIN_PATH = os.environ.get("VIPERULT_DEV2_BIN") or os.path.join(HERE, "viperult_unpack", "Dev2FWLine.bin")
C_PATH = os.path.join(HERE, "hook_0b86_viperult.c")
ELF_PATH = os.path.join(HERE, "hook_0b86_viperult.elf")
THUMB_PATH = os.path.join(HERE, "hook_0b86_viperult.thumb")


def _resolve_arm_tool(gcc_path: str, suffix: str) -> str:
    if os.path.isfile(gcc_path):
        ext = ".exe" if gcc_path.lower().endswith(".exe") else ""
        cand = os.path.join(os.path.dirname(gcc_path), f"arm-none-eabi-{suffix}{ext}")
        if os.path.isfile(cand):
            return cand
    return shutil.which(f"arm-none-eabi-{suffix}") or f"arm-none-eabi-{suffix}"


GCC = os.environ.get("ARM_GCC") or shutil.which("arm-none-eabi-gcc") or "arm-none-eabi-gcc"
OBJCOPY = _resolve_arm_tool(GCC, "objcopy")
NM = _resolve_arm_tool(GCC, "nm")

BASE = 0x00026000
OVERLAY_ADDR = 0x00041080
DISPATCH_ENTRY = 0x0003850C
BL_0B_SITE = 0x000385A2
STOCK_0B_HANDLER = 0x00038948
TAIL_B_SITE = 0x0003B1CC
SPI_READ = 0x0003C5FC
SPI_WRITE = 0x0003C654
PKT_FLAG = 0x20003041
PKT_BUF = 0x200038F8
PERSIST_RAM = 0x2003F000
SENTINEL = 0x2003FE00

def encode_bl(src, dst):
    off = dst - (src + 4)
    assert -(1 << 24) <= off < (1 << 24) and (off & 1) == 0
    s = (off >> 24) & 1
    i1 = (off >> 23) & 1
    i2 = (off >> 22) & 1
    j1 = (1 - i1) ^ s
    j2 = (1 - i2) ^ s
    imm10 = (off >> 12) & 0x3FF
    imm11 = (off >> 1) & 0x7FF
    hw1 = 0xF000 | (s << 10) | imm10
    hw2 = 0xD000 | (j1 << 13) | (j2 << 11) | imm11
    return struct.pack("<HH", hw1, hw2)

def encode_bw(src, dst):
    off = dst - (src + 4)
    assert -(1 << 24) <= off < (1 << 24) and (off & 1) == 0
    s = (off >> 24) & 1
    i1 = (off >> 23) & 1
    i2 = (off >> 22) & 1
    j1 = (1 - i1) ^ s
    j2 = (1 - i2) ^ s
    imm10 = (off >> 12) & 0x3FF
    imm11 = (off >> 1) & 0x7FF
    hw1 = 0xF000 | (s << 10) | imm10
    hw2 = 0x9000 | (j1 << 13) | (j2 << 11) | imm11
    return struct.pack("<HH", hw1, hw2)

def compile_hook():
    ld_script = os.path.join(HERE, "hook_viperult.ld")
    with open(ld_script, "w", encoding="utf-8") as f:
        f.write(f"""SECTIONS {{
  . = 0x{OVERLAY_ADDR:08X};
  .text : {{
    *(.text.overlay)
    *(.text.replay)
    *(.text*)
    *(.rodata*)
  }}
  /DISCARD/ : {{ *(.ARM.*) *(.comment) *(.note*) }}
}}
""")
    subprocess.run([
        GCC, "-mcpu=cortex-m4", "-mthumb", "-Os", "-ffreestanding", "-nostdlib",
        "-fno-builtin", "-ffunction-sections", "-fdata-sections",
        "-T", ld_script, C_PATH, "-o", ELF_PATH
    ], check=True)
    subprocess.run([OBJCOPY, "-O", "binary", ELF_PATH, THUMB_PATH], check=True)
    nm_out = subprocess.check_output([NM, ELF_PATH], text=True)
    syms = {}
    for line in nm_out.splitlines():
        parts = line.split()
        if len(parts) == 3:
            syms[parts[2]] = int(parts[0], 16)
    blob = open(THUMB_PATH, "rb").read()
    print(f"COMPILED: {len(blob)} B | overlay=0x{syms['overlay']:06X} post_mode_tail=0x{syms['post_mode_tail']:06X}")
    return blob, syms["overlay"], syms["post_mode_tail"]

def make_pkt(cls, cmd, args):
    pkt = bytearray(90)
    pkt[0] = 0x00
    pkt[1] = 0x1F
    pkt[5] = len(args)
    pkt[6] = cls
    pkt[7] = cmd
    for i, b in enumerate(args):
        pkt[8 + i] = b
    x = 0
    for i in range(2, 88):
        x ^= pkt[i]
    pkt[88] = x
    return pkt

def run_sim(blob, ov_addr, rep_addr):
    raw = bytearray(open(BIN_PATH, "rb").read())
    # Verify stock bytes at hook sites
    assert raw[BL_0B_SITE - BASE : BL_0B_SITE - BASE + 4] == bytes.fromhex("00f0d1f9"), "BL_0B mismatch"
    assert raw[TAIL_B_SITE - BASE : TAIL_B_SITE - BASE + 4] == bytes.fromhex("01f042ba"), "TAIL_B mismatch"
    raw[BL_0B_SITE - BASE : BL_0B_SITE - BASE + 4] = encode_bl(BL_0B_SITE, ov_addr)
    raw[TAIL_B_SITE - BASE : TAIL_B_SITE - BASE + 4] = encode_bw(TAIL_B_SITE, rep_addr)

    mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    mu.mem_map(0x00020000, 0x00040000)
    mu.mem_map(0x20000000, 0x00040000)
    mu.mem_write(BASE, bytes(raw))
    mu.mem_write(OVERLAY_ADDR, blob)

    state = {"bank": 0, "regs": {(0x0D, 0x48): 0xDD}, "log": [], "stock_0b_called": 0, "rb_override": None}

    def hook_code(uc, address, size, user_data):
        if address == SPI_WRITE:
            reg = uc.reg_read(UC_ARM_REG_R0) & 0xFF
            val = uc.reg_read(UC_ARM_REG_R1) & 0xFF
            state["log"].append(("W", state["bank"], reg, val))
            if reg == 0x7F:
                state["bank"] = val
            else:
                state["regs"][(state["bank"], reg)] = val
            uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))
        elif address == SPI_READ:
            reg = uc.reg_read(UC_ARM_REG_R0) & 0xFF
            val = state["regs"].get((state["bank"], reg), 0x00)
            ov = state.get("rb_override")
            if ov is not None and (state["bank"], reg) in ov:
                val = ov[(state["bank"], reg)]
            state["log"].append(("R", state["bank"], reg, val))
            uc.reg_write(UC_ARM_REG_R0, val)
            uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))
        elif address == STOCK_0B_HANDLER:
            state["stock_0b_called"] += 1
            uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))

    mu.hook_add(UC_HOOK_CODE, hook_code, begin=STOCK_0B_HANDLER, end=STOCK_0B_HANDLER + 2)
    mu.hook_add(UC_HOOK_CODE, hook_code, begin=SPI_READ, end=SPI_READ + 2)
    mu.hook_add(UC_HOOK_CODE, hook_code, begin=SPI_WRITE, end=SPI_WRITE + 2)

    def send_pkt(pkt):
        state["log"].clear()
        mu.mem_write(PKT_FLAG, b"\x01")
        mu.mem_write(PKT_BUF, bytes(pkt))
        mu.reg_write(UC_ARM_REG_SP, 0x2000B6F0)
        mu.reg_write(UC_ARM_REG_LR, SENTINEL | 1)
        mu.emu_start(DISPATCH_ENTRY | 1, SENTINEL, count=50000)
        return bytes(mu.mem_read(PKT_BUF, 90)), mu.mem_read(PKT_FLAG, 1)[0]

    # T1: Non-0B:86 passthrough (0B:82)
    r, flg = send_pkt(make_pkt(0x0B, 0x82, [0, 0]))
    assert state["stock_0b_called"] == 1 and r[0] == 2 and flg == 0, f"T1 fail {r[:12]}"
    print("PASS T1: non-0B:86 passthrough to stock 0B handler")

    # T2: Invalid len (3) -> status=5
    r, _ = send_pkt(make_pkt(0x0B, 0x86, [2, 13, 0x48]))
    assert r[0] == 5 and len(state["log"]) == 0
    print("PASS T2: invalid len rejected status=5")

    # T3: Invalid op (0 and 5) -> status=5
    for bad_op in (0, 5):
        r, _ = send_pkt(make_pkt(0x0B, 0x86, [bad_op, 13, 0x48, 0]))
        assert r[0] == 5 and len(state["log"]) == 0
    print("PASS T3: invalid op rejected status=5")

    # T4: Invalid bank/reg -> status=5
    for b, rg in ((0x19, 0x48), (0x0D, 0x7F)):
        r, _ = send_pkt(make_pkt(0x0B, 0x86, [2, b, rg, 0]))
        assert r[0] == 5 and len(state["log"]) == 0
    print("PASS T4: out-of-range bank/reg rejected status=5")

    # T5: Read 0D:48 -> 0xDD + bank restored to 0
    r, flg = send_pkt(make_pkt(0x0B, 0x86, [2, 0x0D, 0x48, 0]))
    assert r[0] == 2 and r[8:12] == bytes([0xAA, 0x0D, 0x48, 0xDD]) and state["bank"] == 0 and flg == 0
    print("PASS T5: read 0D:48 returns 0xDD with bank restored")

    # T6: Write 0D:48 = 0xDC -> written + persisted
    r, _ = send_pkt(make_pkt(0x0B, 0x86, [1, 0x0D, 0x48, 0xDC]))
    assert r[0] == 2 and r[8:12] == bytes([0xAA, 0x0D, 0x48, 0xDC]) and state["regs"][(0x0D, 0x48)] == 0xDC
    print("PASS T6: write 0D:48=0xDC persisted")

    # T7: Update same key 0D:48 = 0xDE -> count stays 1 (dedup)
    r, _ = send_pkt(make_pkt(0x0B, 0x86, [1, 0x0D, 0x48, 0xDE]))
    r4, _ = send_pkt(make_pkt(0x0B, 0x86, [4, 0, 0, 0]))
    assert r[0] == 2 and r4[0] == 2 and r4[8:12] == bytes([0xAA, 0, 0, 1])
    print("PASS T7: persist dedup keeps count=1")

    # T8: Sensor reset sets 0D:48=0xFD (upper bits 0xFC, bit0=1); post_mode_tail RMWs bit0 -> 0xFC
    state["regs"][(0x0D, 0x48)] = 0xFD
    state["bank"] = 0x0D
    state["log"].clear()
    mu.reg_write(UC_ARM_REG_R0, 0x7F)
    mu.reg_write(UC_ARM_REG_R1, 0x00)
    mu.reg_write(UC_ARM_REG_SP, 0x2000B6F0)
    mu.reg_write(UC_ARM_REG_LR, SENTINEL | 1)
    mu.emu_start(TAIL_B_SITE | 1, SENTINEL, count=50000)
    assert state["bank"] == 0 and state["regs"][(0x0D, 0x48)] == 0xFC, f"T8 fail reg={hex(state['regs'][(0x0D,0x48)])}"
    print("PASS T8: post_mode_tail RMW preserves upper 7 bits (0xFD -> 0xFC)")

    # T9: op=3 clear persist -> count=0, post_mode_tail no longer overwrites
    r3, _ = send_pkt(make_pkt(0x0B, 0x86, [3, 0, 0, 0]))
    r4, _ = send_pkt(make_pkt(0x0B, 0x86, [4, 0, 0, 0]))
    assert r3[0] == 2 and r4[8:12] == bytes([0xAA, 0, 0, 0])
    state["regs"][(0x0D, 0x48)] = 0xDD
    mu.reg_write(UC_ARM_REG_R0, 0x7F)
    mu.reg_write(UC_ARM_REG_R1, 0x00)
    mu.reg_write(UC_ARM_REG_SP, 0x2000B6F0)
    mu.reg_write(UC_ARM_REG_LR, SENTINEL | 1)
    mu.emu_start(TAIL_B_SITE | 1, SENTINEL, count=50000)
    assert state["regs"][(0x0D, 0x48)] == 0xDD
    print("PASS T9: op=3 clears persist; post_mode_tail leaves 0D:48 untouched")

    # T10: Reply checksum valid on 0B:86
    r, _ = send_pkt(make_pkt(0x0B, 0x86, [2, 0x0D, 0x48, 0]))
    x = 0
    for i in range(2, 88):
        x ^= r[i]
    assert x == r[88] and r[0] == 2
    print("PASS T10: Razer 90-byte reply checksum verified")

    # T11: SPI readback mismatch on write -> status=3, code 0xDD, bank restored, persist table unpolluted
    cnt_before = send_pkt(make_pkt(0x0B, 0x86, [4, 0, 0, 0]))[0][11]
    state["rb_override"] = {(0x0D, 0x49): 0x00}  # force readback to differ from written 0x5A
    r, flg = send_pkt(make_pkt(0x0B, 0x86, [1, 0x0D, 0x49, 0x5A]))
    state["rb_override"] = None
    assert r[0] == 3 and r[8] == 0xDD, f"T11 fail status/code: {r[:12].hex()}"
    assert state["bank"] == 0, f"T11 fail bank not restored: {state['bank']}"
    r4, _ = send_pkt(make_pkt(0x0B, 0x86, [4, 0, 0, 0]))
    assert r4[8:12] == bytes([0xAA, 0, 0, cnt_before]), f"T11 fail persist table polluted: {r4[8:12].hex()}"
    print("PASS T11: SPI readback mismatch -> 0xDD, bank restored, persist table unpolluted")
    print("ALL 11/11 VIPER ULTIMATE UNICORN TESTS PASSED")

if __name__ == "__main__":
    _ap = argparse.ArgumentParser(description="Offline Unicorn verification for Viper Ultimate 0B:86")
    _ap.add_argument("--bin", dest="dev2_bin", default=None, help="Path to unpacked Dev2FWLine.bin (or set VIPERULT_DEV2_BIN)")
    _ap.add_argument("--gcc", default=None, help="Path to arm-none-eabi-gcc (or set ARM_GCC)")
    _args = _ap.parse_args()
    if _args.dev2_bin:
        BIN_PATH = _args.dev2_bin
    if _args.gcc:
        GCC = _args.gcc
        OBJCOPY = _resolve_arm_tool(GCC, "objcopy")
        NM = _resolve_arm_tool(GCC, "nm")
    blob, ov, rep = compile_hook()
    run_sim(blob, ov, rep)
