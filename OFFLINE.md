# ViperUltimate · 2026-12-30 离线批次 / Offline inventory

未做真机验证。以下仅核对本批本地文件，不代表所有历史版本或其他构建环境。非官方项目，不提供厂商固件下载。

| 文件 / File | Bytes | SHA-256 | 证据 / Evidence |
|---|---:|---|---|
| `ViperUltimate_007B007A_Rollback_v1.07.00.exe` | 2616161 | `ef65bc4a7324225ff109392c6f2afb149820d3e5a9f86246a396489eec73eb88` | double-build |
| `ViperUltimate_007B007A_Unlock_v1.99.00.exe` | 2617131 | `6de625021d31ea83512620fead6a2f6313addcd3dd52ff883d673c85b7d49d51` | double-build |

仅校验同名、同批次文件。PowerShell：`Get-FileHash -Algorithm SHA256 -LiteralPath 文件路径`。校验失败请停止使用。

**double-build**：核对原厂输入后，同一台 Windows 主机、两份干净源码、分离的输出与缓存，逐字节一致。不是跨平台或两种编译器复现。 / Two isolated builds on one host, byte-identical.

构建入口：`build_viperult_exe_offline.py`。原厂输入：`ViperUltimate_007B007A_Mouse_FirmwareUpdater_v1.07.00_r1.exe`，SHA-256 `8f32726790285db3066f302e8c2616530026f39f785a80f0f3bdbc05b932a3b9`。

此批使用 Zig 0.17.1。固定压缩包成员顺序、时间和属性。旧 EXE 的整体摘要不可用于新文件；与 12 月 27 日文件对比，启动程序及每个归档成员内容一致。

[本批清单](SHA256SUMS_OFFLINE.txt) · [机器可读记录](offline-bundle.json) · [仓库说明](README.md)
