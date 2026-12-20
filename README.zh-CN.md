# Viper Ultimate (007B/007A) 固件解放工具

- 传感器与主控：PAW3399 (Focus+ 20K) + nRF52840
- 官方基线固件：v1.07.00_r1（原包为 WinRAR5 SFX，内含 DeviceUpdater.resources 与 Dev2FWLine）
- 解锁能力：通过 0B:86 钩子开放 PAW3399 Bank 0x0D Reg 0x48（Motion Sync）读写，并在传感器复位后自动按位保留重放（post_mode_tail），配合 RazerConfig 的 DEV_SPI_PAW3399 隔离保护使用。
- 实机验证状态：physical_confirmation = false（已完成离线 Unicorn 10/10 仿真验收与输出 EXE 二次读回校验，待实机验证）。

## 离线复现与校验

1. 离线 Unicorn 仿真测试：
   python test_viperult_dispatch.py
2. 从解包后的官方目录离线生成解锁包与回滚包：
   python build_viperult_exe_offline.py

## 产物校验和（SHA-256）

- 解锁包：ViperUltimate_007B007A_Unlock_v1.99.00.exe
  SHA-256: 5d54cc95d3d9dc98eed1bfdee379d430d48c5ead8542928c98526f2876fb0a47
- 回滚包：ViperUltimate_007B007A_Rollback_v1.07.00.exe
  SHA-256: ac5473ae497b626922082db811c44688f3eed7a1e9d6ba086967a31fd23cfc73

本仓库仅包含开源补丁源码、仿真测试与离线构建脚本，不包含官方原版升级程序二进制。

> **RazerConfig v1.0.7 能力同步（Viper Ultimate (007A/007B) · DEV_SPI_PAW3399）**：已解锁 移动同步 (0D:48 bit 0) + 防休眠 (00:40 bit 7) + PAW3399 原生帧率档 (07:42: 0x2F 高速 vs 0x32 标准)。已挂钩 0x3B1CC 模式尾部重放；休眠唤醒与 07:42 实机效果需真机复测。（全部结论基于离线反汇编与仿真，未做真机实测。）
