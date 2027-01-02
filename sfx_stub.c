/*
 * sfx_stub.c (R2 — Hardened Windows SFX Wrapper for Viper Ultimate Updater)
 *
 * R2 Fixes (addressing Independent Audit R1 R2-06):
 * 1. Unique temp directory creation (PID + GetTickCount64 + retry loop; never reuses existing dir).
 * 2. Extraction timeout explicitly terminates & reaps child tar.exe process.
 * 3. Propagates inner ViperUltimateFWU.exe exit code as wrapper exit code.
 * 4. Recursively cleans up the temp directory on ALL exit paths (success, error, timeout).
 */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <shellapi.h>
#include <stdio.h>

static void remove_dir_recursive(const wchar_t *path) {
    wchar_t pattern[MAX_PATH], child[MAX_PATH];
    int n = _snwprintf(pattern, MAX_PATH, L"%s\\*", path);
    if (n < 0 || n >= MAX_PATH) return;
    pattern[n] = L'\0';

    WIN32_FIND_DATAW fd;
    HANDLE hFind = FindFirstFileW(pattern, &fd);
    if (hFind != INVALID_HANDLE_VALUE) {
        do {
            if (wcscmp(fd.cFileName, L".") == 0 || wcscmp(fd.cFileName, L"..") == 0) continue;
            int nc = _snwprintf(child, MAX_PATH, L"%s\\%s", path, fd.cFileName);
            if (nc < 0 || nc >= MAX_PATH) continue;
            child[nc] = L'\0';
            if (fd.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) {
                remove_dir_recursive(child);
            } else {
                SetFileAttributesW(child, FILE_ATTRIBUTE_NORMAL);
                DeleteFileW(child);
            }
        } while (FindNextFileW(hFind, &fd));
        FindClose(hFind);
    }
    SetFileAttributesW(path, FILE_ATTRIBUTE_NORMAL);
    RemoveDirectoryW(path);
}

int WINAPI WinMain(HINSTANCE hInst, HINSTANCE hPrev, LPSTR lpCmd, int nShow) {
    (void)hInst; (void)hPrev; (void)lpCmd; (void)nShow;
    wchar_t self[MAX_PATH], tmp[MAX_PATH], dir[MAX_PATH], sysdir[MAX_PATH], tar_exe[MAX_PATH], cmd[1024], exe[MAX_PATH];
    int exit_rc = 1;
    BOOL dir_created = FALSE;

    DWORD n_self = GetModuleFileNameW(NULL, self, MAX_PATH);
    if (!n_self || n_self >= MAX_PATH) return 1;
    DWORD n_tmp = GetTempPathW(MAX_PATH, tmp);
    if (!n_tmp || n_tmp >= MAX_PATH) return 2;

    /* 1. Create a strictly unique temp directory (never reuse an existing dir) */
    DWORD pid = GetCurrentProcessId();
    ULONGLONG tick = GetTickCount64();
    for (unsigned attempt = 0; attempt < 64; ++attempt) {
        int n_dir = _snwprintf(dir, MAX_PATH, L"%sRazerViperUlt_%lu_%llu_%u",
                               tmp, (unsigned long)pid, (unsigned long long)tick, attempt);
        if (n_dir < 0 || n_dir >= MAX_PATH) return 2;
        dir[n_dir] = L'\0';
        if (CreateDirectoryW(dir, NULL)) {
            dir_created = TRUE;
            break;
        }
        if (GetLastError() != ERROR_ALREADY_EXISTS) return 2;
    }
    if (!dir_created) return 2;

    /* 2. Extract appended ZIP using Windows System32 tar.exe (avoid PATH hijacking) */
    UINT n_sys = GetSystemDirectoryW(sysdir, MAX_PATH);
    if (!n_sys || n_sys >= MAX_PATH) { exit_rc = 3; goto cleanup; }
    int n_tar = _snwprintf(tar_exe, MAX_PATH, L"%s\\tar.exe", sysdir);
    if (n_tar < 0 || n_tar >= MAX_PATH) { exit_rc = 3; goto cleanup; }
    tar_exe[n_tar] = L'\0';

    int n_cmd = _snwprintf(cmd, 1024, L"\"%s\" -xf \"%s\" -C \"%s\"", tar_exe, self, dir);
    if (n_cmd < 0 || n_cmd >= 1024) { exit_rc = 3; goto cleanup; }
    cmd[n_cmd] = L'\0';

    STARTUPINFOW si = { sizeof(si) };
    PROCESS_INFORMATION pi = { 0 };
    si.dwFlags = STARTF_USESHOWWINDOW;
    si.wShowWindow = SW_HIDE;
    if (!CreateProcessW(tar_exe, cmd, NULL, NULL, FALSE, CREATE_NO_WINDOW, NULL, dir, &si, &pi)) {
        MessageBoxW(NULL, L"Failed to extract updater package.", L"Viper Ultimate Updater", MB_ICONERROR);
        exit_rc = 3;
        goto cleanup;
    }

    DWORD wres = WaitForSingleObject(pi.hProcess, 60000);
    DWORD tar_ec = 1;
    if (wres == WAIT_OBJECT_0) {
        GetExitCodeProcess(pi.hProcess, &tar_ec);
    } else {
        /* Explicit termination + reap on timeout or wait failure */
        TerminateProcess(pi.hProcess, 1);
        WaitForSingleObject(pi.hProcess, 5000);
        tar_ec = 1;
    }
    CloseHandle(pi.hProcess);
    CloseHandle(pi.hThread);

    if (wres != WAIT_OBJECT_0 || tar_ec != 0) {
        MessageBoxW(NULL, L"Package extraction timed out or returned an error.", L"Viper Ultimate Updater", MB_ICONERROR);
        exit_rc = 4;
        goto cleanup;
    }

    /* 3. Launch inner updater and propagate its real exit code */
    int n_exe = _snwprintf(exe, MAX_PATH, L"%s\\ViperUltimateFWU.exe", dir);
    if (n_exe < 0 || n_exe >= MAX_PATH) { exit_rc = 5; goto cleanup; }
    exe[n_exe] = L'\0';

    SHELLEXECUTEINFOW sei = { sizeof(sei) };
    sei.fMask = SEE_MASK_NOCLOSEPROCESS;
    sei.lpVerb = L"open";
    sei.lpFile = exe;
    sei.lpDirectory = dir;
    sei.nShow = SW_SHOWNORMAL;
    if (!ShellExecuteExW(&sei)) {
        MessageBoxW(NULL, L"Failed to launch ViperUltimateFWU.exe.", L"Viper Ultimate Updater", MB_ICONERROR);
        exit_rc = 5;
        goto cleanup;
    }

    DWORD inner_ec = 0;
    if (sei.hProcess) {
        WaitForSingleObject(sei.hProcess, INFINITE);
        GetExitCodeProcess(sei.hProcess, &inner_ec);
        CloseHandle(sei.hProcess);
    }
    exit_rc = (int)inner_ec;

cleanup:
    if (dir_created) {
        remove_dir_recursive(dir);
    }
    return exit_rc;
}
