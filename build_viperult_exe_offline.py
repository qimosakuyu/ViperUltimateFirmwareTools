"""Offline builder for Viper Ultimate (007B/007A, v1.07.00_r1) Unlock & Rollback single-file EXEs.
Rebuilds DeviceUpdater.resources via .NET ResourceReader/ResourceWriter and wraps the unpacked
official updater tree + patched resources in an auditable ZIP-SFX launcher (no hardware touched).
"""
import argparse, hashlib, json, os, shutil, struct, subprocess, tempfile, zipfile
from pathlib import Path
from output_guard import create_owned_temp, cleanup_owned_temp, publish_verified_outputs

HERE = os.path.dirname(os.path.abspath(__file__))
UNPACK_DIR = os.environ.get("VIPERULT_UNPACK_DIR") or os.path.join(HERE, "viperult_unpack")
ORIG_RES = os.path.join(UNPACK_DIR, "DeviceUpdater.resources")
THUMB_PATH = os.path.join(HERE, "hook_0b86_viperult.thumb")
OUT_DIR = os.environ.get("RAZER_OUT_DIR") or os.path.join(HERE, "out")
W64_GCC = os.environ.get("MINGW_GCC") or shutil.which("gcc") or "gcc"

def publish_build_outputs(staged_paths, final_paths, marker_path, marker_bytes, verify):
    """Single build-entrypoint wrapper for verified multi-artifact publication."""
    return publish_verified_outputs(staged_paths, final_paths, marker_path, marker_bytes, verify)

BASE = 0x00026000
OVERLAY_ADDR = 0x00041080
OVERLAY_ENTRY = 0x00041080
REPLAY_ENTRY = 0x000411EC
BL_0B_SITE = 0x000385A2
TAIL_B_SITE = 0x0003B1CC
VER_ADDR = 0x0003EB36
EXPECTED_THUMB_SHA256 = "0a5d8cbc89677e301800017f38ce02874211bb122b67489c2a432c8c0031434b"
EXPECTED_REPLAY_PROLOGUE = bytes.fromhex("70b5")
OFFICIAL_FILENAME = "ViperUltimate_007B007A_Mouse_FirmwareUpdater_v1.07.00_r1.exe"
EXPECTED_OFFICIAL_SHA256 = "8f32726790285db3066f302e8c2616530026f39f785a80f0f3bdbc05b932a3b9"

SFX_STUB_C = r'''
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <shellapi.h>
#include <stdio.h>

int WINAPI WinMain(HINSTANCE hInst, HINSTANCE hPrev, LPSTR lpCmd, int nShow) {
    (void)hInst; (void)hPrev; (void)lpCmd; (void)nShow;
    wchar_t self[MAX_PATH], tmp[MAX_PATH], dir[MAX_PATH], sysdir[MAX_PATH], tar_exe[MAX_PATH], cmd[1024], exe[MAX_PATH];
    DWORD n_self = GetModuleFileNameW(NULL, self, MAX_PATH);
    if (!n_self || n_self >= MAX_PATH) return 1;
    DWORD n_tmp = GetTempPathW(MAX_PATH, tmp);
    if (!n_tmp || n_tmp >= MAX_PATH) return 2;
    int n_dir = _snwprintf(dir, MAX_PATH, L"%sRazerViperUlt_%lu", tmp, (unsigned long)GetCurrentProcessId());
    if (n_dir < 0 || n_dir >= MAX_PATH) return 2;
    dir[n_dir] = L'\0';
    if (!CreateDirectoryW(dir, NULL) && GetLastError() != ERROR_ALREADY_EXISTS) return 2;

    /* Extract appended ZIP using Windows System32 tar.exe (avoid PATH hijacking) */
    UINT n_sys = GetSystemDirectoryW(sysdir, MAX_PATH);
    if (!n_sys || n_sys >= MAX_PATH) return 3;
    int n_tar = _snwprintf(tar_exe, MAX_PATH, L"%s\\tar.exe", sysdir);
    if (n_tar < 0 || n_tar >= MAX_PATH) return 3;
    tar_exe[n_tar] = L'\0';
    int n_cmd = _snwprintf(cmd, 1024, L"\"%s\" -xf \"%s\" -C \"%s\"", tar_exe, self, dir);
    if (n_cmd < 0 || n_cmd >= 1024) return 3;
    cmd[n_cmd] = L'\0';
    STARTUPINFOW si = {0}; si.cb = sizeof(si);
    PROCESS_INFORMATION pi = { 0 };
    si.dwFlags = STARTF_USESHOWWINDOW;
    si.wShowWindow = SW_HIDE;
    if (!CreateProcessW(tar_exe, cmd, NULL, NULL, FALSE, CREATE_NO_WINDOW, NULL, dir, &si, &pi)) {
        MessageBoxW(NULL, L"Failed to extract updater package.", L"Viper Ultimate Updater", MB_ICONERROR);
        return 3;
    }
    DWORD wres = WaitForSingleObject(pi.hProcess, 60000);
    DWORD ec = 1;
    if (wres == WAIT_OBJECT_0) {
        GetExitCodeProcess(pi.hProcess, &ec);
    }
    CloseHandle(pi.hProcess);
    CloseHandle(pi.hThread);
    if (wres != WAIT_OBJECT_0 || ec != 0) {
        MessageBoxW(NULL, L"Package extraction returned an error.", L"Viper Ultimate Updater", MB_ICONERROR);
        return 4;
    }

    int n_exe = _snwprintf(exe, MAX_PATH, L"%s\\ViperUltimateFWU.exe", dir);
    if (n_exe < 0 || n_exe >= MAX_PATH) return 5;
    exe[n_exe] = L'\0';
    SHELLEXECUTEINFOW sei = {0}; sei.cbSize = sizeof(sei);
    sei.fMask = SEE_MASK_NOCLOSEPROCESS;
    sei.lpVerb = L"open";
    sei.lpFile = exe;
    sei.lpDirectory = dir;
    sei.nShow = SW_SHOWNORMAL;
    if (!ShellExecuteExW(&sei)) {
        MessageBoxW(NULL, L"Failed to launch ViperUltimateFWU.exe.", L"Viper Ultimate Updater", MB_ICONERROR);
        return 5;
    }
    if (sei.hProcess) {
        WaitForSingleObject(sei.hProcess, INFINITE);
        CloseHandle(sei.hProcess);
    }
    return 0;
}
'''

def encode_branch(src, dst, is_bl):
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
    hw2 = (0xD000 if is_bl else 0x9000) | (j1 << 13) | (j2 << 11) | imm11
    return struct.pack("<HH", hw1, hw2)

def ihex_rec(rectype, addr, payload):
    rec = bytes([len(payload), (addr >> 8) & 0xFF, addr & 0xFF, rectype]) + payload
    ck = (-sum(rec)) & 0xFF
    return ":" + (rec + bytes([ck])).hex().upper()

def build_patched_dev2_lines(bin_data):
    """Encode full Dev2 binary (0x26000..end) as Intel HEX lines matching official format."""
    lines = []
    cur_ext = -1
    for off in range(0, len(bin_data), 16):
        addr = BASE + off
        ext = addr >> 16
        if ext != cur_ext:
            lines.append(ihex_rec(4, 0, struct.pack(">H", ext)))
            cur_ext = ext
        chunk = bin_data[off : off + 16]
        lines.append(ihex_rec(0, addr & 0xFFFF, chunk))
    lines.append(":040000050002620192")
    lines.append(":00000001FF")
    return lines

def ps_quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def rebuild_resources(orig_res, out_res, new_ver, new_dev2_lines=None):
    """Use .NET System.Resources.ResourceReader/ResourceWriter to rebuild DeviceUpdater.resources cleanly."""
    lines_file = out_res + ".dev2lines.txt"
    if os.path.lexists(out_res):
        raise FileExistsError(f"Refusing to overwrite existing resources output: {out_res}")
    if new_dev2_lines is not None and os.path.lexists(lines_file):
        raise FileExistsError(f"Refusing to overwrite existing temporary lines file: {lines_file}")
    if new_dev2_lines is not None:
        with open(lines_file, "x", encoding="utf-8") as f:
            for ln in new_dev2_lines:
                f.write(ln + "\n")
    ps = f'''
$rr = New-Object System.Resources.ResourceReader({ps_quote(orig_res)})
$rw = New-Object System.Resources.ResourceWriter({ps_quote(out_res)})
$e = $rr.GetEnumerator()
$replaceLines = { "$true" if new_dev2_lines is not None else "$false" }
while ($e.MoveNext()) {{
    $k = [string]$e.Key
    $v = $e.Value
    if ($replaceLines -and $k.StartsWith("Dev2FWLine")) {{ continue }}
    if ($k -eq "DevFWVer2") {{ $v = {ps_quote(new_ver)} }}
    $rw.AddResource($k, $v)
}}
$rr.Close()
if ($replaceLines) {{
    $idx = 0
    foreach ($ln in (Get-Content -LiteralPath {ps_quote(lines_file)})) {{
        $rw.AddResource("Dev2FWLine$idx", $ln)
        $idx++
    }}
    $rw.AddResource("Dev2FWLineNum", [int]$idx)
}}
$rw.Generate()
$rw.Close()
'''
    subprocess.run(["powershell.exe", "-NoProfile", "-Command", ps], check=True)
    if os.path.exists(lines_file):
        os.remove(lines_file)

def compile_stub(stub_exe):
    stub_c = os.path.splitext(stub_exe)[0] + ".c"
    if os.path.lexists(stub_c) or os.path.lexists(stub_exe):
        raise FileExistsError("Refusing to overwrite an existing SFX stub or source file")
    with open(stub_c, "x", encoding="utf-8") as f:
        f.write(SFX_STUB_C)
    if shutil.which(W64_GCC):
        subprocess.run([W64_GCC, "-Os", "-s", "-mwindows", "-Wall", "-Wextra", stub_c, "-o", stub_exe, "-lshell32"], check=True)
    elif shutil.which("zig"):
        subprocess.run(["zig", "cc", "-target", "x86_64-windows-gnu", "-Os", "-s", "-Wl,--subsystem,windows", "-Wall", "-Wextra", stub_c, "-o", stub_exe, "-lshell32"], check=True)
    else:
        raise FileNotFoundError(f"Neither {W64_GCC} nor zig found in PATH to compile SFX launcher stub")

def build_sfx_exe(stub_bytes, res_path, out_exe):
    if os.path.lexists(out_exe):
        raise FileExistsError(f"Output already exists; choose a new path to preserve the existing artifact: {out_exe}")
    with tempfile.NamedTemporaryFile(suffix=".zip", delete=False) as tf:
        zpath = tf.name
    try:
        with zipfile.ZipFile(zpath, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
            # Pin order and ZIP metadata; never include build-time file timestamps.
            for root, dirs, files in os.walk(UNPACK_DIR):
                dirs.sort()
                for fn in sorted(files):
                    if fn in ("overlay.rar", "Dev1FWLine.bin", "Dev2FWLine.bin"):
                        continue
                    full = os.path.join(root, fn)
                    rel = os.path.relpath(full, UNPACK_DIR).replace(os.sep, "/")
                    source = res_path if rel == "DeviceUpdater.resources" else full
                    info = zipfile.ZipInfo(rel, (1980, 1, 1, 0, 0, 0))
                    info.create_system = 0
                    info.external_attr = 0x20
                    with open(source, "rb") as member:
                        zf.writestr(info, member.read(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=6)
        tmp_exe, tmp_stream, tmp_identity = create_owned_temp(out_exe)
        try:
            with tmp_stream as out:
                out.write(stub_bytes)
                with open(zpath, "rb") as zf_in:
                    shutil.copyfileobj(zf_in, out)
                out.flush()
                os.fsync(out.fileno())
            os.link(tmp_exe, out_exe)
            os.remove(tmp_exe)
        finally:
            cleanup_owned_temp(tmp_exe, tmp_identity)
    finally:
        if os.path.exists(zpath):
            os.remove(zpath)

def verify_sfx(exe_path, expected_ver, expect_patched, expected_lines=None):
    with zipfile.ZipFile(exe_path, "r") as zf:
        assert zf.testzip() is None, "ZIP CRC verification failed"
        names = set(zf.namelist())
        assert "ViperUltimateFWU.exe" in names and "DeviceUpdater.resources" in names
        assert "zh-CN/ViperUltimateFWU.resources.dll" in names
        res_bytes = zf.read("DeviceUpdater.resources")
    with tempfile.NamedTemporaryFile(suffix=".resources", delete=False) as tf:
        tf.write(res_bytes)
        rpath = tf.name
    try:
        ps = f'''
$rr = New-Object System.Resources.ResourceReader({ps_quote(rpath)})
$d = @{{}}
$e = $rr.GetEnumerator()
while ($e.MoveNext()) {{ $d[[string]$e.Key] = $e.Value }}
$rr.Close()
$cnt = ($d.Keys | Where-Object {{ $_ -match "^Dev2FWLine\\d+$" }}).Count
Write-Output ("VER=" + $d["DevFWVer2"] + " LINES=" + $cnt + " LINENUM=" + $d["Dev2FWLineNum"])
'''
        out = subprocess.check_output(["powershell.exe", "-NoProfile", "-Command", ps], text=True).strip()
        assert f"VER={expected_ver}" in out.split(), f"Version mismatch: {out}"
        if expect_patched:
            exp = expected_lines if expected_lines is not None else 6958
            assert f"LINES={exp} LINENUM={exp}" in out, f"Expected extended {exp} lines+num: {out}"
        else:
            assert "LINES=6923 LINENUM=6923" in out, f"Expected stock 6923 lines+num: {out}"
        with open(exe_path, "rb") as f:
            sha = hashlib.sha256(f.read()).hexdigest()
        print(f"VERIFIED {os.path.basename(exe_path)}: {os.path.getsize(exe_path)} B | {out} | SHA256={sha}")
        return sha
    finally:
        os.remove(rpath)

def main():
    global UNPACK_DIR, ORIG_RES, OUT_DIR, W64_GCC
    ap = argparse.ArgumentParser(description="Offline builder for Viper Ultimate Unlock & Rollback EXEs")
    ap.add_argument("--unpack-dir", default=None, help="Directory with unpacked stock updater files (or set VIPERULT_UNPACK_DIR)")
    ap.add_argument("--out-dir", default=None, help="Output directory (default: ./out or RAZER_OUT_DIR)")
    ap.add_argument("--gcc", default=None, help="Path to MinGW-w64 gcc (or set MINGW_GCC)")
    ap.add_argument("--official", default=None, help="Path to official stock updater EXE (or set VIPERULT_STOCK)")
    args = ap.parse_args()
    if args.unpack_dir:
        UNPACK_DIR = args.unpack_dir
        ORIG_RES = os.path.join(UNPACK_DIR, "DeviceUpdater.resources")
    if args.out_dir:
        OUT_DIR = args.out_dir
    if args.gcc:
        W64_GCC = args.gcc
    official_exe = args.official or os.environ.get("VIPERULT_STOCK") or os.path.join(HERE, OFFICIAL_FILENAME)
    if not (os.path.isfile(official_exe)):
        raise RuntimeError(f"Missing official stock EXE: {official_exe} (pass --official or set VIPERULT_STOCK)")
    with open(official_exe, "rb") as f:
        got_official_sha = hashlib.sha256(f.read()).hexdigest().lower()
    if not (got_official_sha == EXPECTED_OFFICIAL_SHA256):
        raise RuntimeError(f"Official EXE SHA-256 mismatch: got {got_official_sha}, expected {EXPECTED_OFFICIAL_SHA256}")
    assert os.path.abspath(OUT_DIR) != os.path.abspath(UNPACK_DIR), "Refusing to overlap OUT_DIR with UNPACK_DIR"
    os.makedirs(OUT_DIR, exist_ok=True)
    expected_outputs = (
        os.path.join(OUT_DIR, "ViperUltimate_007B007A_Unlock_v1.99.00.exe"),
        os.path.join(OUT_DIR, "ViperUltimate_007B007A_Rollback_v1.07.00.exe"),
        os.path.join(OUT_DIR, "ViperUltimate_007B007A_v1.99.00-build-complete.json"),
    )
    for output_path in expected_outputs:
        if os.path.lexists(output_path):
            raise FileExistsError(f"Refusing to overwrite existing build output: {output_path}")
    with tempfile.TemporaryDirectory(prefix="viperult-build-", dir=OUT_DIR) as build_dir:
        stub_exe = os.path.join(build_dir, "sfx_stub.exe")
        compile_stub(stub_exe)
        with open(stub_exe, "rb") as f:
            stub_bytes = f.read()
        # PE offset validation for the compiled SFX launcher stub
        if len(stub_bytes) < 0x40 or stub_bytes[:2] != b"MZ":
            raise RuntimeError("SFX stub is not a valid MZ/PE executable")
        e_lfanew = struct.unpack_from("<I", stub_bytes, 0x3C)[0]
        if e_lfanew <= 0 or e_lfanew + 4 > len(stub_bytes) or stub_bytes[e_lfanew : e_lfanew + 4] != b"PE\x00\x00":
            raise RuntimeError(f"SFX stub PE header offset out of range or invalid: 0x{e_lfanew:X}")
    
        # Build patched Dev2 binary (prefer Dev2FWLine.bin, else decode Dev2FWLine* from DeviceUpdater.resources)
        dev2_bin_path = os.path.join(UNPACK_DIR, "Dev2FWLine.bin")
        if os.path.isfile(dev2_bin_path):
            with open(dev2_bin_path, "rb") as f:
                stock_bin = f.read()
        else:
            ps_dump = f"""
    $rr = New-Object System.Resources.ResourceReader({ps_quote(ORIG_RES)})
    $d = @{{}}
    $e = $rr.GetEnumerator()
    while ($e.MoveNext()) {{ $k = [string]$e.Key; if ($k -match "^Dev2FWLine(\\d+)$") {{ $d[[int]$Matches[1]] = [string]$e.Value }} }}
    $rr.Close()
    foreach ($idx in ($d.Keys | Sort-Object)) {{ Write-Output $d[$idx] }}
    """
            ihex_lines = subprocess.check_output(["powershell.exe", "-NoProfile", "-Command", ps_dump], text=True).splitlines()
            segs, hi = {}, 0
            for line_no, ln in enumerate(ihex_lines, 1):
                ln = ln.strip()
                if not ln.startswith(":"): continue
                try:
                    raw = bytes.fromhex(ln[1:])
                except ValueError:
                    raise RuntimeError(f"Malformed IHEX hex at line {line_no}")
                if len(raw) < 5 or len(raw) != 5 + raw[0]:
                    raise RuntimeError(f"Malformed IHEX record length at line {line_no}")
                if (sum(raw) & 0xFF) != 0:
                    raise RuntimeError(f"IHEX checksum mismatch at line {line_no}")
                cnt, addr, rtype = raw[0], (raw[1] << 8) | raw[2], raw[3]
                if rtype == 4:
                    if cnt != 2:
                        raise RuntimeError(f"Malformed IHEX ext-lin-addr record at line {line_no}")
                    hi = (raw[4] << 8) | raw[5]
                elif rtype == 5:
                    # Intel HEX type 5 = 32-bit start linear address; legal trailer in official resources.
                    if cnt != 4:
                        raise RuntimeError(f"Malformed IHEX start-linear-addr record at line {line_no}")
                elif rtype == 1:
                    break  # EOF record
                elif rtype == 0:
                    va = (hi << 16) | addr
                    for i, b in enumerate(raw[4:4 + cnt]): segs[va + i] = b
                else:
                    raise RuntimeError(f"Unsupported IHEX record type {rtype} at line {line_no}")
            if not segs or min(segs) != BASE:
                raise RuntimeError(f"Failed to decode Dev2FWLine from {ORIG_RES}")
            hi_end = max(segs) + 1
            if len(segs) != (hi_end - min(segs)):
                raise RuntimeError("IHEX address holes detected in Dev2FWLine (non-contiguous image)")
            buf = bytearray([0xFF] * (hi_end - BASE))
            for va, b in segs.items(): buf[va - BASE] = b
            stock_bin = bytes(buf)
        with open(THUMB_PATH, "rb") as f:
            overlay = f.read()
        if not (hashlib.sha256(overlay).hexdigest().lower() == EXPECTED_THUMB_SHA256):
            raise RuntimeError("hook_0b86_viperult.thumb SHA-256 mismatch")
        assert overlay[REPLAY_ENTRY - OVERLAY_ADDR : REPLAY_ENTRY - OVERLAY_ADDR + 2] == EXPECTED_REPLAY_PROLOGUE, "REPLAY_ENTRY prologue mismatch"
        patched = bytearray(stock_bin)
        assert patched[BL_0B_SITE - BASE : BL_0B_SITE - BASE + 4] == bytes.fromhex("00f0d1f9")
        assert patched[TAIL_B_SITE - BASE : TAIL_B_SITE - BASE + 4] == bytes.fromhex("01f042ba")
        assert patched[VER_ADDR - BASE : VER_ADDR - BASE + 3] == bytes([1, 7, 0])
        patched[BL_0B_SITE - BASE : BL_0B_SITE - BASE + 4] = encode_branch(BL_0B_SITE, OVERLAY_ENTRY, True)
        patched[TAIL_B_SITE - BASE : TAIL_B_SITE - BASE + 4] = encode_branch(TAIL_B_SITE, REPLAY_ENTRY, False)
        patched[VER_ADDR - BASE : VER_ADDR - BASE + 3] = bytes([1, 99, 0])  # v1.99.00
        pad_len = (OVERLAY_ADDR - BASE) - len(patched)
        assert pad_len >= 0
        patched.extend(b"\xFF" * pad_len)
        patched.extend(overlay)
        dev2_lines = build_patched_dev2_lines(bytes(patched))
    
        res_unlock = os.path.join(build_dir, "DeviceUpdater_Unlock.resources")
        res_rollback = os.path.join(build_dir, "DeviceUpdater_Rollback.resources")
        rebuild_resources(ORIG_RES, res_unlock, "1.99.00", dev2_lines)
        rebuild_resources(ORIG_RES, res_rollback, "9.99.99", None)
    
        staged_unlock = os.path.join(build_dir, "ViperUltimate_007B007A_Unlock_v1.99.00.exe")
        staged_rollback = os.path.join(build_dir, "ViperUltimate_007B007A_Rollback_v1.07.00.exe")
        build_sfx_exe(stub_bytes, res_unlock, staged_unlock)
        build_sfx_exe(stub_bytes, res_rollback, staged_rollback)

        out_unlock = os.path.join(OUT_DIR, "ViperUltimate_007B007A_Unlock_v1.99.00.exe")
        out_rollback = os.path.join(OUT_DIR, "ViperUltimate_007B007A_Rollback_v1.07.00.exe")
        completion_marker = os.path.join(OUT_DIR, "ViperUltimate_007B007A_v1.99.00-build-complete.json")
        expected = {
            "ViperUltimate_007B007A_Unlock_v1.99.00.exe": ("1.99.00", True, len(dev2_lines)),
            "ViperUltimate_007B007A_Rollback_v1.07.00.exe": ("9.99.99", False, None),
        }
        def verify_output(path):
            version, patched_flag, expected_lines = expected[os.path.basename(path)]
            return verify_sfx(str(path), version, patched_flag, expected_lines=expected_lines)

        artifact_records = []
        for staged_path in (staged_unlock, staged_rollback):
            with open(staged_path, "rb") as artifact:
                raw = artifact.read()
            artifact_records.append({
                "name": os.path.basename(staged_path),
                "size_bytes": len(raw),
                "sha256": hashlib.sha256(raw).hexdigest(),
            })
        marker_bytes = (json.dumps({
            "status": "VERIFIED_COMPLETE",
            "artifacts": artifact_records,
        }, ensure_ascii=False, indent=2) + "\\n").encode("utf-8")
        publish_build_outputs(
            [Path(staged_unlock), Path(staged_rollback)],
            [Path(out_unlock), Path(out_rollback)],
            Path(completion_marker),
            marker_bytes,
            verify_output,
        )
        print("VIPER_ULTIMATE_EXES_VERIFIED_OK")

if __name__ == "__main__":
    main()
