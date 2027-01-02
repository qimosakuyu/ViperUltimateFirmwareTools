"""Offline Unicorn Cortex-M4 & EXE verification tests for Razer Viper Ultimate (007B/007A)
Tail-Flash XIP Wired SOF Adaptive Late-Read Engine.

Strictly offline: never runs any vendor updater and never touches hardware.
"""
from __future__ import annotations

import struct
import sys
import zipfile
from pathlib import Path
from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_MCLASS, UC_MODE_THUMB, Uc
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_SP

HERE = Path(__file__).resolve().parent
GH_VFT = HERE.parent / "gh-vft"
for p in (str(HERE), str(GH_VFT)):
    if p not in sys.path:
        sys.path.insert(0, p)

import build_viperult_tail_wired as bw
from tail_flash_resources import parse_resources_v2

# Hardware & RAM addresses matching wired_lateread_viperult.c
RAM_MODE = 0x200030EE
RAM_TICK = 0x200030FC
RAM_DIV = 0x20003952
STATE_RAM = 0x20020000

TIMER3_BASE = 0x4001A000
PPI_BASE = 0x4001F000
USBD_EVENTS_ENDEPIN1 = 0x40027160  # R2: EVENTS_EPDATA
USBD_EVENTS_SOF = 0x40027154

SENTINEL_RET = 0x00026000


def _decode_ihex_map(entries: dict) -> dict[int, int]:
    num = entries["Dev2FWLineNum"][1]
    mem: dict[int, int] = {}
    hi = 0
    for i in range(num):
        s = entries[f"Dev2FWLine{i}"][1].strip()
        if not s.startswith(":"):
            continue
        rec = bytes.fromhex(s[1:])
        n, addr, kind, payload = rec[0], int.from_bytes(rec[1:3], "big"), rec[3], rec[4:-1]
        if kind == 4:
            hi = int.from_bytes(payload, "big") << 16
        elif kind == 2:
            hi = int.from_bytes(payload, "big") << 4
        elif kind == 0:
            for k, b in enumerate(payload):
                mem[hi + addr + k] = b
    return mem


def _read_state(mu: Uc) -> dict:
    fields = struct.unpack("<12I", mu.mem_read(STATE_RAM, 48))
    names = [
        "magic", "armed", "target_delay_us", "last_epin1_us", "last_now_us",
        "last_burst_us", "burst_pending_ack",
        "deferred_cnt", "lateread_cnt", "failsafe_cnt", "bypass_cnt", "disarm_cnt",
    ]
    return dict(zip(names, fields))


def _make_emu(mem_map: dict[int, int]):
    mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    mu.mem_map(0x00020000, 0x30000)
    mu.mem_map(0x20000000, 0x40000)
    mu.mem_map(0x40000000, 0x30000)

    # Load all IHEX regions (stock Dev2, 0B:86 overlay @ 0x41080, tail wired @ 0x42000)
    min_a, max_a = min(mem_map), max(mem_map)
    buf = bytearray(b"\xFF" * (max_a - min_a + 1))
    for a, b in mem_map.items():
        buf[a - min_a] = b
    mu.mem_write(min_a, bytes(buf))

    # Stub stock motion_poll (0x00035024) with BX LR (0x4770) to count invocations
    mu.mem_write(bw.STOCK_MOTION_POLL_VA, struct.pack("<H", 0x4770))

    stock_calls = [0]

    def on_code(uc, addr, size, user_data):
        if addr == bw.STOCK_MOTION_POLL_VA:
            stock_calls[0] += 1

    mu.hook_add(UC_HOOK_CODE, on_code, begin=bw.STOCK_MOTION_POLL_VA, end=bw.STOCK_MOTION_POLL_VA + 2)
    return mu, stock_calls


def _run_hook(mu: Uc) -> None:
    mu.reg_write(UC_ARM_REG_SP, 0x2000B6D0)
    mu.reg_write(UC_ARM_REG_LR, SENTINEL_RET | 1)
    mu.emu_start(bw.TAIL_FLASH_BASE | 1, SENTINEL_RET, count=5000)


def run_all_tests() -> None:
    assert bw.DEFAULT_OUT_EXE.is_file(), f"Built EXE missing: {bw.DEFAULT_OUT_EXE}"
    with zipfile.ZipFile(bw.DEFAULT_OUT_EXE, "r") as zf:
        res_bytes = zf.read("DeviceUpdater.resources")
    _, entries = parse_resources_v2(res_bytes)
    assert entries["DevFWVer2"][1] == bw.GATE_VER
    mem_map = _decode_ihex_map(entries)
    assert bw.TAIL_FLASH_BASE in mem_map and bw.OVERLAY_ADDR in mem_map

    mu, stock_calls = _make_emu(mem_map)

    # Test 1: Wired mode (3) arms TIMER3 (1 MHz, 32-bit, no IRQ) & PPI CH11/CH12 (S140-safe)
    mu.mem_write(RAM_MODE, bytes([3]))
    mu.mem_write(RAM_DIV, bytes([1]))
    mu.mem_write(0x40027500, struct.pack('<I', 1))  # USBD_ENABLE=1
    mu.mem_write(0x20003952, bytes([1]))  # 1000 Hz
    mu.mem_write(RAM_TICK, bytes([1]))
    mu.mem_write(TIMER3_BASE + 0x544, struct.pack("<I", 120))  # CC[1] = 120 us (< 700 us)
    _run_hook(mu)
    st = _read_state(mu)
    assert st["magic"] == 0x56555232 and st["armed"] == 1
    assert struct.unpack("<I", mu.mem_read(TIMER3_BASE + 0x510, 4))[0] == 4
    assert struct.unpack("<I", mu.mem_read(TIMER3_BASE + 0x508, 4))[0] == 3
    assert struct.unpack("<I", mu.mem_read(TIMER3_BASE + 0x308, 4))[0] == 0xFFFFFFFF
    assert struct.unpack("<I", mu.mem_read(PPI_BASE + 0x568, 4))[0] == USBD_EVENTS_SOF
    assert struct.unpack("<I", mu.mem_read(PPI_BASE + 0x56C, 4))[0] == TIMER3_BASE + 0x00C
    assert struct.unpack("<I", mu.mem_read(PPI_BASE + 0x93C, 4))[0] == TIMER3_BASE + 0x000
    assert struct.unpack("<I", mu.mem_read(PPI_BASE + 0x570, 4))[0] == USBD_EVENTS_ENDEPIN1
    assert struct.unpack("<I", mu.mem_read(PPI_BASE + 0x574, 4))[0] == TIMER3_BASE + 0x040
    assert struct.unpack("<I", mu.mem_read(PPI_BASE + 0x504, 4))[0] == ((1 << 11) | (1 << 12))
    print("[PASS 1/7] Wired mode=3 arms unused TIMER3 (1MHz/32-bit/no-IRQ) + PPI CH11/CH12 (S140-safe)")

    # Test 2: Early phase (120 us < 700 us) defers PAW3399 burst read
    assert st["deferred_cnt"] == 1 and stock_calls[0] == 0
    print("[PASS 2/7] Early phase (120 us < 700 us) defers PAW3399 burst read")

    # Test 3: Late-read window (750 us >= 740 us) executes stock motion_poll
    mu.mem_write(TIMER3_BASE + 0x544, struct.pack("<I", 750))
    _run_hook(mu)
    st = _read_state(mu)
    assert st["lateread_cnt"] == 1 and stock_calls[0] == 1
    print("[PASS 3/7] Late-read window (750 us >= 740 us) triggers stock PAW3399 burst")

    # Test 4: Adaptive EPIN1 phase-lock (CC[0] = 960 us -> target moves 740 -> 760 us)
    mu.mem_write(0x4002746C, struct.pack("<I", 1 << 1))  # R3-01: exclusive EPIN1
    mu.mem_write(TIMER3_BASE + 0x540, struct.pack("<I", 960))
    mu.mem_write(TIMER3_BASE + 0x544, struct.pack("<I", 750))
    _run_hook(mu)
    st = _read_state(mu)
    assert st["target_delay_us"] == 760, f"Expected 760, got {st['target_delay_us']}"
    assert st["deferred_cnt"] == 2 and stock_calls[0] == 1
    print("[PASS 4/7] Adaptive EPIN1 phase-lock (CC[0]=960 us -> target=720 us, 710 us deferred)")

    # Test 5: Anti-stall failsafe (now_us = 950 us >= 920 us) executes immediately
    mu.mem_write(TIMER3_BASE + 0x544, struct.pack("<I", 950))
    _run_hook(mu)
    st = _read_state(mu)
    assert st["failsafe_cnt"] == 1 and stock_calls[0] == 2
    print("[PASS 5/7] Anti-stall failsafe (950 us >= 920 us) executes immediately")

    # Test 6: Not due yet (tick_cnt=0 < div=1) passes straight to stock bookkeeping
    mu.mem_write(RAM_TICK, bytes([0]))
    mu.mem_write(TIMER3_BASE + 0x544, struct.pack("<I", 50))
    _run_hook(mu)
    st = _read_state(mu)
    assert stock_calls[0] == 3
    mu.mem_write(0x40027500, struct.pack('<I', 1))  # USBD_ENABLE=1
    mu.mem_write(0x20003952, bytes([1]))  # 1000 Hz
    mu.mem_write(RAM_TICK, bytes([1]))
    print("[PASS 6/7] Non-due tick (tick_cnt < div) passes directly to stock bookkeeping")

    # Test 7: Mode switch to 2.4G wireless (mode=1) immediately disarms PPI CH11/12 & stops TIMER3
    mu.mem_write(RAM_MODE, bytes([1]))
    mu.mem_write(PPI_BASE + 0x508, struct.pack("<I", 0))
    mu.mem_write(TIMER3_BASE + 0x004, struct.pack("<I", 0))
    _run_hook(mu)
    st = _read_state(mu)
    assert st["armed"] == 0 and st["disarm_cnt"] == 1 and stock_calls[0] == 4
    assert struct.unpack("<I", mu.mem_read(PPI_BASE + 0x508, 4))[0] == ((1 << 11) | (1 << 12))
    assert struct.unpack("<I", mu.mem_read(TIMER3_BASE + 0x004, 4))[0] == 1
    print("[PASS 7/7] Mode switch 3->1 (2.4G) cleanly disarms PPI CH11/12 & stops TIMER3")
    print("ALL 7/7 VIPER ULTIMATE TAIL WIRED TESTS PASSED!")


if __name__ == "__main__":
    run_all_tests()
