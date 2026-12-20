# ViperUltimateFirmwareTools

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

- **0B:86 实时 SPI 寄存器通道 / 0B:86 Livehook SPI Bridge**: 官方固件把传感器很多隐藏开关锁死了，不让软件改。刷入魔改固件相当于给鼠标开了一扇安全的后门，让我们自己的轻量纯 C 驱动能直接调底层开关；不想玩了直接双击回滚包，一分钟恢复成 100% 官方原厂。
- **PAW3399 专用安全隔离模式 / PAW3399 DEV_SPI_PAW3399 Mode**: 老一代 Focus+ 20K（PAW3399）和新款 3950 芯片内部菜单不一样。驱动会自动认出它是 PAW3399，只给你开它真正支持且安全的功能，防乱写把鼠标写卡死。
- **硬件移动同步 / Motion Sync (USB/RF Sync)**: 开了以后传感器踩着电脑节奏交作业，跟枪丝滑不抖；关了就是不等节拍直接抢跑，极客测试延迟略低一点点，但在 2K/4K/8K 回报率下这个延迟差几乎感觉不到，追求稳健跟枪建议开。
- **禁用传感器休眠 / Disable Sensor Rest Mode**: 打狙架点不动时，原厂鼠标过一会儿会让传感器打个盹，突然出人拉枪那一下会慢半拍。开了禁用休眠就是让传感器一直瞪大眼睛不睡觉，架枪秒拉最跟手；代价是无线掉电会明显变快。
- **直线修正 / Angle Snapping**: 开了以后系统会帮你把歪一点的横线/竖线强行掰直，适合绘图或只拉纯水平线；但打 FPS 精细跟枪和斜着拉枪时会感觉被吸附发黏，竞技玩家默认关掉。

详细开/关效果、专业术语说明、大白话解读及中英刷写/回滚步骤，请直接查看 [USAGE_AND_FEATURES_ZH_EN.md](./USAGE_AND_FEATURES_ZH_EN.md)。

## 技术摘要与验证状态 / Technical Summary & Verification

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
