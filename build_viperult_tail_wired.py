"""Offline Tail-Flash XIP Wired SOF Late-Read builder for Razer Viper Ultimate (007B/007A, v1.07.00_r1).

Builds cleanly on top of build_viperult_exe_offline.py WITHOUT modifying hook_0b86_viperult.c
or Dev1 (wireless receiver):
  1. Loads unpacked stock Dev2FWLine.bin (0x00026000..0x00041060, 110,688 B) and verifies
     official EXE SHA-256.
  2. Applies the verified 0B:86 unlock overlay at 0x00041080 (hook_0b86_viperult.thumb) and
     internal version v1.99.00.
  3. Compiles wired_lateread_viperult.c linked at XIP Tail Flash 0x00042000 (4 KB page-aligned
     blank Flash; state RAM @ 0x20020000 above SP_INIT=0x2000B6F0, below PERSIST_RAM=0x2003F000).
  4. Patches ONLY one 4-byte call site for late-read:
       - 0x000312E0: BL 0x00035024 (stock motion_poll) -> BL 0x00042000 (viperult_wired_lateread_hook)
  5. Re-serializes DeviceUpdater.resources (.NET Resource v2), appending BOTH the 0x00041080
     overlay and the 0x00042000 tail wired engine, verifies with Windows .NET ResourceReader +
     Dev1 SHA-256 identity, and wraps into ViperUltimate_v1.99.00_tail_wired_preview.exe.

Strictly offline: never runs any vendor updater and never touches hardware.
physical_flash_verified = False.
"""
from __future__ import annotations

import os
import argparse
import hashlib
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
GH_VFT = HERE.parent / "gh-vft"
for p in (str(HERE), str(GH_VFT)):
    if p not in sys.path:
        sys.path.insert(0, p)

import build_viperult_exe_offline as bv
from tail_flash_resources import (
    TYPE_INT32,
    TYPE_STRING,
    append_dev2_tail_blocks,
    make_ihex_record,
    parse_resources_v2,
    serialize_resources_v2,
    verify_with_dotnet_reader,
)

BASE = bv.BASE                  # 0x00026000
STOCK_SIZE = 0x1B060            # END = 0x00041060
STOCK_END = BASE + STOCK_SIZE   # 0x00041060
OVERLAY_ADDR = bv.OVERLAY_ADDR  # 0x00041080
TAIL_FLASH_BASE = 0x00042000
SAFE_TAIL_MAX = 0x000E0000

MOTION_POLL_CALL_VA = 0x000312E0
STOCK_MOTION_POLL_VA = 0x00035024

STOCK_VER = "1.07.00"
GATE_VER = "1.99.00"
DEFAULT_OFFICIAL_EXE = Path(os.environ.get("RAZER_OFFICIAL_DIR", ".")) / "ViperUltimate_007B007A_Mouse_FirmwareUpdater_v1.07.00_r1.exe"
DEFAULT_OUT_EXE = HERE / "ViperUltimate_v1.99.00_tail_wired_preview.exe"


def _find_arm_tool(name: str) -> str:
    hit = shutil.which(name)
    if hit:
        return hit
    candidates = [
        Path(r"C:\Program Files (x86)\Arm GNU Toolchain arm-none-eabi\14.2 rel1\bin") / f"{name}.exe",
        Path(r"C:\Program Files (x86)\Arm GNU Toolchain arm-none-eabi\13.3 rel1\bin") / f"{name}.exe",
    ]
    for c in candidates:
        if c.is_file():
            return str(c)
    raise FileNotFoundError(f"ARM toolchain binary not found: {name}")


def encode_thumb_bl(from_va: int, to_va: int) -> bytes:
    diff = to_va - (from_va + 4)
    if diff % 2 != 0 or not (-(1 << 24) <= diff < (1 << 24)):
        raise ValueError(f"Thumb BL out of range: 0x{from_va:08X} -> 0x{to_va:08X}")
    imm24 = diff & 0x1FFFFFF
    S = (imm24 >> 24) & 1
    I1 = (imm24 >> 23) & 1
    I2 = (imm24 >> 22) & 1
    J1 = (1 - I1) ^ S
    J2 = (1 - I2) ^ S
    imm10 = (imm24 >> 12) & 0x3FF
    imm11 = (imm24 >> 1) & 0x7FF
    hw1 = 0xF000 | (S << 10) | imm10
    hw2 = 0xD000 | (J1 << 13) | (1 << 12) | (J2 << 11) | imm11
    return struct.pack("<HH", hw1, hw2)


def compile_tail_engine() -> bytes:
    gcc = _find_arm_tool("arm-none-eabi-gcc")
    objcopy = _find_arm_tool("arm-none-eabi-objcopy")
    c_src = HERE / "wired_lateread_viperult.c"
    ld_src = HERE / "wired_lateread_viperult.ld"
    with tempfile.TemporaryDirectory() as td_dir:
        elf = Path(td_dir) / "tail.elf"
        bin_path = Path(td_dir) / "tail.bin"
        subprocess.run(
            [
                gcc,
                "-mcpu=cortex-m4",
                "-mthumb",
                "-Os",
                "-ffreestanding",
                "-fno-builtin",
                "-fno-exceptions",
                "-fno-unwind-tables",
                "-nostdlib",
                "-Wall",
                "-Wextra",
                f"-T{ld_src}",
                str(c_src),
                "-o",
                str(elf),
            ],
            check=True,
        )
        subprocess.run([objcopy, "-O", "binary", str(elf), str(bin_path)], check=True)
        blob = bin_path.read_bytes()
    if len(blob) % 4 != 0:
        blob += b"\xFF" * (4 - (len(blob) % 4))
    assert 64 <= len(blob) <= 0x1000, f"Unexpected tail size: {len(blob)}"
    assert TAIL_FLASH_BASE + len(blob) <= SAFE_TAIL_MAX
    return blob


def compile_sfx_stub_portable(stub_exe: Path, work_dir: Path) -> None:
    if shutil.which(bv.W64_GCC):
        bv.compile_stub(str(stub_exe))
        return
    zig = shutil.which("zig")
    if not zig:
        raise FileNotFoundError("Neither MinGW gcc nor zig found to compile SFX stub")
    stub_c = work_dir / "sfx_stub.c"
    stub_c.write_text((HERE / "sfx_stub.c").read_text(encoding="utf-8"), encoding="utf-8")
    subprocess.run(
        [
            zig, "cc", "-target", "x86_64-windows-gnu",
            "-Os", "-s", "-mwindows", "-Wall", "-Wextra",
            str(stub_c), "-o", str(stub_exe), "-lshell32",
        ],
        check=True,
    )


def sha256_dev1(entries: dict) -> str:
    h = hashlib.sha256()
    dev1_keys = sorted(
        k for k in entries
        if k.startswith("Dev1FWLine") or k in ("Dev1FWLineNum", "DevFWVer1")
    )
    for k in dev1_keys:
        h.update(f"{k}={entries[k]}\n".encode("utf-8"))
    return h.hexdigest()


def build_exe(official_exe: Path, out_exe: Path) -> dict:
    assert official_exe.is_file(), f"Missing official stock EXE: {official_exe}"
    got_sha = hashlib.sha256(official_exe.read_bytes()).hexdigest().lower()
    assert got_sha == bv.EXPECTED_OFFICIAL_SHA256, f"Official EXE SHA-256 mismatch: {got_sha}"

    unpack_dir = Path(bv.UNPACK_DIR)
    orig_res = unpack_dir / "DeviceUpdater.resources"
    stock_bin_path = unpack_dir / "Dev2FWLine.bin"
    assert orig_res.is_file() and stock_bin_path.is_file(), "Missing unpacked stock files in viperult_unpack"

    stock_dev2 = stock_bin_path.read_bytes()
    assert len(stock_dev2) == STOCK_SIZE, f"Unexpected stock Dev2 size: 0x{len(stock_dev2):X}"

    overlay = Path(bv.THUMB_PATH).read_bytes()
    assert hashlib.sha256(overlay).hexdigest().lower() == bv.EXPECTED_THUMB_SHA256
    assert overlay[bv.REPLAY_ENTRY - OVERLAY_ADDR : bv.REPLAY_ENTRY - OVERLAY_ADDR + 2] == bv.EXPECTED_REPLAY_PROLOGUE

    # 1. Patch stock Dev2 image (existing 0B:86 unlock + internal v1.99.00 + our single BL @ 0x312E0)
    patched = bytearray(stock_dev2)
    assert patched[bv.BL_0B_SITE - BASE : bv.BL_0B_SITE - BASE + 4] == bytes.fromhex("00f0d1f9")
    assert patched[bv.TAIL_B_SITE - BASE : bv.TAIL_B_SITE - BASE + 4] == bytes.fromhex("01f042ba")
    assert patched[bv.VER_ADDR - BASE : bv.VER_ADDR - BASE + 3] == bytes([1, 7, 0])
    patched[bv.BL_0B_SITE - BASE : bv.BL_0B_SITE - BASE + 4] = bv.encode_branch(bv.BL_0B_SITE, bv.OVERLAY_ENTRY, True)
    patched[bv.TAIL_B_SITE - BASE : bv.TAIL_B_SITE - BASE + 4] = bv.encode_branch(bv.TAIL_B_SITE, bv.REPLAY_ENTRY, False)
    patched[bv.VER_ADDR - BASE : bv.VER_ADDR - BASE + 3] = bytes([1, 99, 0])

    call_off = MOTION_POLL_CALL_VA - BASE
    expected_bl = encode_thumb_bl(MOTION_POLL_CALL_VA, STOCK_MOTION_POLL_VA)
    actual_bl = bytes(patched[call_off : call_off + 4])
    assert actual_bl == expected_bl, f"Call site mismatch @ 0x{MOTION_POLL_CALL_VA:08X}: {actual_bl.hex()} != {expected_bl.hex()}"
    patched[call_off : call_off + 4] = encode_thumb_bl(MOTION_POLL_CALL_VA, TAIL_FLASH_BASE)

    # 2. Compile Tail-Flash XIP engine @ 0x00042000
    tail_blob = compile_tail_engine()

    # 3. Re-serialize DeviceUpdater.resources v2 with both 0x00041080 overlay & 0x00042000 tail engine
    header, entries = parse_resources_v2(orig_res.read_bytes())
    dev1_hash_before = sha256_dev1(entries)

    ver_tc, ver_val = entries["DevFWVer2"]
    assert ver_tc == TYPE_STRING and ver_val == STOCK_VER, f"Unexpected DevFWVer2: {ver_val}"
    entries["DevFWVer2"] = (TYPE_STRING, GATE_VER)

    line_items = sorted(
        (int(k[10:]), k, entries[k][1])
        for k in entries
        if k.startswith("Dev2FWLine") and k[10:].isdigit()
    )
    old_dev2_num = len(line_items)
    assert entries["Dev2FWLineNum"] == (TYPE_INT32, old_dev2_num)

    cur_base = 0
    updated_lines = 0
    for _, key, raw_line in line_items:
        s = raw_line.strip()
        rec = bytes.fromhex(s[1:])
        n, addr, kind, payload = rec[0], int.from_bytes(rec[1:3], "big"), rec[3], rec[4:-1]
        if kind == 4:
            cur_base = int.from_bytes(payload, "big") << 16
            continue
        if kind == 2:
            cur_base = int.from_bytes(payload, "big") << 4
            continue
        if kind != 0:
            continue
        va = cur_base + addr
        if BASE <= va < BASE + len(patched):
            np = bytes(patched[va - BASE : va - BASE + n])
            if np != payload:
                entries[key] = (TYPE_STRING, make_ihex_record(addr, 0x00, np))
                updated_lines += 1

    new_entries = append_dev2_tail_blocks(
        entries,
        [
            (OVERLAY_ADDR, overlay),
            (TAIL_FLASH_BASE, tail_blob),
        ],
        safe_min=STOCK_END,
        safe_max=SAFE_TAIL_MAX,
    )
    new_dev2_num = new_entries["Dev2FWLineNum"][1]
    added_lines = new_dev2_num - old_dev2_num

    dev1_hash_after = sha256_dev1(new_entries)
    assert dev1_hash_before == dev1_hash_after, "Dev1 wireless receiver hash changed!"

    new_res_bytes = serialize_resources_v2(header, new_entries)
    verify_with_dotnet_reader(
        new_res_bytes,
        {"COUNT": len(new_entries), "DEV2NUM": new_dev2_num},
    )

    # 4. Build ZIP-SFX EXE via existing auditable SFX stub
    with tempfile.TemporaryDirectory() as td_dir:
        td_path = Path(td_dir)
        stub_exe = td_path / "sfx_stub.exe"
        res_tmp = td_path / "DeviceUpdater_tail_wired.resources"
        res_tmp.write_bytes(new_res_bytes)
        compile_sfx_stub_portable(stub_exe, td_path)
        stub_bytes = stub_exe.read_bytes()
        bv.build_sfx_exe(stub_bytes, str(res_tmp), str(out_exe))

    bv.verify_sfx(str(out_exe), GATE_VER, True, expected_lines=new_dev2_num)

    out_bytes = out_exe.read_bytes()
    return {
        "out_exe": str(out_exe),
        "out_size": len(out_bytes),
        "out_sha256": hashlib.sha256(out_bytes).hexdigest(),
        "tail_va": f"0x{TAIL_FLASH_BASE:08X}",
        "tail_end": f"0x{TAIL_FLASH_BASE + len(tail_blob):08X}",
        "tail_size": len(tail_blob),
        "updated_lines": updated_lines,
        "old_dev2_num": old_dev2_num,
        "new_dev2_num": new_dev2_num,
        "added_lines": added_lines,
        "dev1_sha256": dev1_hash_after,
        "physical_flash_verified": False,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stock-exe", type=Path, default=DEFAULT_OFFICIAL_EXE)
    ap.add_argument("--out-exe", type=Path, default=DEFAULT_OUT_EXE)
    args = ap.parse_args()
    info = build_exe(args.stock_exe, args.out_exe)
    for k, v in info.items():
        print(f"{k}: {v}")


if __name__ == "__main__":
    main()
