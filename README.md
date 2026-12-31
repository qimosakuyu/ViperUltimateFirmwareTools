# ViperUltimateFirmwareTools

> [!WARNING]
> **使用前必读 · 非官方 · 本批仅离线验证**　实验性固件研究工具，不是官方更新器。错刷可能造成鼠标或接收器永久失效，回滚不保证成功。普通调参无需刷固件。
> [完整风险和责任边界 / Read before use](DISCLAIMER.md) · [许可 / License](LICENSE) · [反馈 / Issues](https://github.com/qimosakuyu/ViperUltimateFirmwareTools/issues)
> Experimental firmware tools. The mouse or receiver can become permanently unusable. Recovery is not guaranteed. Offline checks only; no hardware validation.

> **2026-12-30 · 离线校验 / Offline only** · [本批文件与验证范围](OFFLINE.md) · [SHA-256](SHA256SUMS_OFFLINE.txt) · [JSON](offline-bundle.json)
> 未做真机刷写、掉电或恢复验收。仓库不分发厂商二进制。 / No device or recovery test; no vendor binaries.
> **证据边界 / Evidence Boundary**：本仓库当前只有离线反汇编、构建、仿真与文件校验证据；功能说明描述设计意图，不代表实体设备已生效。未完成独立真机验收前，不得宣称可刷写、可持久化、可降级或可恢复。


> [!CAUTION]
> **真机刷写状态 / Physical Flashing Status**：本仓库尚未完成实体设备刷写、功能读回、断电保持、唤醒稳定性及官方恢复验收。本文不提供经验证的刷写步骤；在独立真机验收完成前，请勿运行候选升级器或回滚器。

> **下载前必看 / Before Downloading**：本仓库遵守零厂商专有分发原则，**Releases 中只放 SHA-256 校验文件，不提供现成 EXE**。请先从[雷蛇官方支持页](https://mysupport.razer.com)下载对应型号的原版升级器，再按下方命令在自己电脑上离线合成解锁包与回滚包。

**ViperUltimateFirmwareTools 毒蝰终极版固件解放工具箱**  
**ViperUltimateFirmwareTools — Razer Viper Ultimate Firmware Unlock Toolkit**

> **完整中英使用说明与功能详解（含开/关对比 + 专业术语 + 大白话）**: 请阅读 [USAGE_AND_FEATURES_ZH_EN.md](./USAGE_AND_FEATURES_ZH_EN.md)  
> **Full Bilingual Usage & Feature Guide (ON/OFF + Technical + Plain Language)**: See [USAGE_AND_FEATURES_ZH_EN.md](./USAGE_AND_FEATURES_ZH_EN.md)

## 硬件与固件信息 / Hardware & Firmware Info

- **Model / 型号**: Razer Viper Ultimate（毒蝰终极版，USB 0x007A / 无线 0x007B）
- **Sensor / 传感器**: PAW3399 (Focus+ 20K, nRF52840)
- **Stock Base / 官方基线**: v1.07.00_r1
- **Companion Driver / 配套驱动**: https://github.com/qimosakuyu/RazerConfig
- **License / 协议**: 自定义非商用与实质二次开发协议（可自用、可改 UI/优化底层，严禁商用与原样搬运换皮，详见 [LICENSE](./LICENSE)）

## 核心解锁功能速览 / Key Features at a Glance

- **0B:86 实时 SPI 通道 + PAW3399 隔离 / 0B:86 Livehook + DEV_SPI_PAW3399**：离线候选包含 SPI 通道和模式重放逻辑；实体设备是否接受、运行期是否稳定及是否兼容配套驱动均未完成真机验证。
- **PAW3399 传感器帧率预设候选（`07:42`）**：离线协议映射包含 `0x2F` 与 `0x32` 两个候选值；无线模式下是否接受、实际帧率/延迟/功耗变化均未实测，不宣称突破原厂限制。
- **硬件移动同步 / Motion Sync（`0D:48` bit0）**: 对齐 1000Hz 轮询节拍让跟枪更平滑均匀；由于本机最高 1000Hz，开启理论平均增加约 0.5ms 延迟（最坏约 1.0ms），按手感喜好自由开关。
- **禁用传感器休眠 / Disable Sensor Rest Mode（`00:40` bit7）**: 阻止传感器静止降频休眠，架枪秒拉零唤醒延迟（代价是无线续航缩短）。

详细寄存器实值、大白话手感说明、断电边界及中英离线构建与验证边界说明，请直接查看 [USAGE_AND_FEATURES_ZH_EN.md](./USAGE_AND_FEATURES_ZH_EN.md)。

## 技术摘要与验证状态 / Technical Summary & Verification

- 官方基线固件：v1.07.00_r1（原包为 WinRAR5 SFX，内含 DeviceUpdater.resources 与 Dev2FWLine）
- 解锁能力：通过 0B:86 钩子 + RAM 16 槽自动重放（post_mode_tail），配合 RazerConfig 的 DEV_SPI_PAW3399 隔离保护，开放 PAW3399 扫描帧率 2 档（07:42：0x2F/0x32）、Motion Sync（0D:48 bit0）与禁用休眠（00:40 bit7）。
- 实机验证状态：physical_confirmation = false（已完成离线 Unicorn 10/10 仿真验收与输出 EXE 二次读回校验，待实机验证）。

## 离线复现与校验（3 步本地合成） / 3-Step Offline Build

- **前置环境**：Windows + Python 3.10+ + 7-Zip / WinRAR（用于解压官方 WinRAR5 自解压包）+ MinGW-w64 `gcc` 或 `zig`（自动回退 `zig cc`，可选传 `--gcc` 或设环境变量 `MINGW_GCC`）。
- **步骤 1（自备官方原版）**：前往[雷蛇官方支持页](https://mysupport.razer.com)搜索并下载 `Viper Ultimate` 官方原版升级器 `v1.07.00_r1`，用 7-Zip / WinRAR 右键解压到一个目录（例如 `.\stock_unpacked`）。
- **步骤 2（本地合成解锁包与回滚包）**：
```powershell
python build_viperult_exe_offline.py --official ".\ViperUltimate_007B007A_Mouse_FirmwareUpdater_v1.07.00_r1.exe" --unpack-dir ".\stock_unpacked" --out-dir ".\out"
# （可选）运行离线 Unicorn 仿真测试（需先 pip install unicorn）：
python test_viperult_dispatch.py
```
- **步骤 3（核对 SHA-256）**：
```powershell
Get-FileHash ".\out\*.exe" -Algorithm SHA256
```

## 产物校验和（SHA-256）

- 解锁包：ViperUltimate_007B007A_Unlock_v1.99.00.exe
  SHA-256: 6de625021d31ea83512620fead6a2f6313addcd3dd52ff883d673c85b7d49d51
- 回滚包：ViperUltimate_007B007A_Rollback_v1.07.00.exe
  SHA-256: ef65bc4a7324225ff109392c6f2afb149820d3e5a9f86246a396489eec73eb88

本仓库仅包含开源补丁源码、仿真测试与离线构建脚本，不包含官方原版升级程序二进制。

> **RazerConfig v1.0.7 离线协议映射（Viper Ultimate / DEV_SPI_PAW3399）**：候选补丁包含移动同步（0D:48 bit 0）、传感器休眠位（00:40 bit 7）与 PAW3399 帧率预设（07:42:0x2F/0x32）的离线读改写/重放逻辑。实体设备是否接受、运行期是否保持及唤醒后是否被覆盖均未验证。

## 验证状态与使用边界 / Verification Status & Usage Boundary

- **当前状态**：本仓库目前只有离线分析、构建、仿真与文件校验证据；尚未完成对应型号的真机刷写、功能读回、断电保持、唤醒稳定性及官方恢复验收（如适用）。因此，当前不能宣称固件钩子已在实体设备生效，也不能承诺修改包或回滚包可被设备接受。
- **如何判定真机生效**：必须在精确型号、硬件版本、连接方式和固件版本均匹配的实体设备上完成刷写与读回验证，并保存原始日志和设备状态证据。仅凭驱动界面选项亮起、离线仿真或文件哈希一致，均不足以证明固件已生效。
- **雷云（Razer Synapse）兼容性**：当前没有足够的真机证据确认与雷云同时运行或切换时的行为；不要把未经验证的经验描述当作兼容性保证。
- **风险底线**：在真机刷写、异常恢复与官方回退路径完成独立验证前，不建议在唯一主力设备上尝试本仓库的实验候选。离线生成回退候选不等于设备一定接受降级。

<!-- LEGAL-NOTICE:START -->
## 安全红线与免责声明 / Safety Redline & Disclaimer
- **刷前四项自检**：① 核对精确型号与 USB PID（严禁跨型号混刷）；② 校验文件 SHA-256；③ 备好原厂回滚包；④ 知晓刷写可能导致保修失效或设备变砖，风险自担。
- **非官方与零原厂二进制 / Non-Affiliation & No Binaries**：独立社区研究项目，与 Razer Inc. 及 PixArt Imaging 无隶属关系，不含亦不分发任何受版权保护的原厂固件镜像；依据本仓 [LICENSE](LICENSE)（非商用许可）按原样（AS-IS）提供，反作弊与赛事合规由用户自负。
- **免费防骗 / Free & Anti-Scam**：完整源码与脚本均在 GitHub 免费获取，严禁商用与二手平台付费倒卖；作者不提供付费售后，请警惕二次打包篡改。
- **权利人通道与完整条款 / Contact & Full Terms**：权利人如有异议请通过 [GitHub Issues](https://github.com/qimosakuyu/ViperUltimateFirmwareTools/issues) 联系核实处理；完整条款见 [DISCLAIMER.md](https://github.com/qimosakuyu/qimosakuyu/blob/main/DISCLAIMER.md)。
<!-- LEGAL-NOTICE:END -->
