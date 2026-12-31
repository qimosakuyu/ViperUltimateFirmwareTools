# ViperUltimateFirmwareTools 毒蝰终极版固件解放工具箱

> **2026-12-30 · 离线校验 / Offline only** · [本批文件与验证范围](OFFLINE.md) · [SHA-256](SHA256SUMS_OFFLINE.txt) · [JSON](offline-bundle.json)
> 未做真机刷写、掉电或恢复验收。仓库不分发厂商二进制。 / No device or recovery test; no vendor binaries.

> ViperUltimateFirmwareTools — Razer Viper Ultimate Firmware Unlock Toolkit

## 1. 仓库定位与硬件范围 / Overview & Hardware Scope

- **适用型号 / Supported Models**: Razer Viper Ultimate（毒蝰终极版，USB 0x007A / 无线 0x007B） / Razer Viper Ultimate (USB 0x007A / Wireless 0x007B)
- **光学传感器 / Optical Sensor**: PAW3399 (Focus+ 20K, nRF52840)
- **官方基线固件 / Stock Base Firmware**: v1.07.00_r1
- **配套仓库 / Companion Repo**: https://github.com/qimosakuyu/RazerConfig
- **开源协议 / License**: 自定义非商用与实质二次开发协议（可自用/改 UI/优化底层，严禁商用与原样搬运换皮，详见 LICENSE） / Non-Commercial & Substantive Derivative License (see LICENSE)

## 2. 功能详解（真实寄存器 + 全部档位 + 大白话手感 / Detailed Features）

### 2.1 本仓库实际固件能力与 PAW3399 安全隔离（毒蝰终极版 · 007A/007B · PAW3399 · v1.07.00_r1 基线）
- **实际能力**: 通过 `0B:86` 实时 SPI 读写（op=1/2/3/4）+ RAM 16 槽模式切换自动重放，配合 RazerConfig 的 `DEV_SPI_PAW3399` 安全白名单，精确开放 PAW3399（Focus+ 20K）原生支持的 **3 项底层传感器高级功能**：**传感器扫描帧率 2 档**（`07:42`）、**硬件移动同步 Motion Sync**（`0D:48` bit0）、**禁用传感器休眠**（`00:40` bit7）。
- **安全隔离**: RazerConfig 通过 `DEV_SPI_PAW3399` 自动屏蔽不兼容的 PAW3950 专属寄存器（直线修正、落地响应、静止死区、高 DPI 4 档平滑、动态降频），防止误写导致传感器异常。
- **大白话解释（断电边界）**: 改好的设置缓存在鼠标内存（RAM，最多 16 槽）里，切换 DPI 和回报率不掉；无线鼠标彻底关电源开关或没电重启后会恢复原厂默认，重开 RazerConfig 点一下配置档即可一键恢复。
- **English**: Adds a `0B:86` live SPI bridge + 16-slot RAM replay table with strict `DEV_SPI_PAW3399` isolation in RazerConfig, exposing exactly 3 verified PAW3399 features (2-level Sensor FPS, Motion Sync, Disable Rest).

### 2.2 PAW3399 传感器扫描帧率 2 档 / PAW3399 Sensor FPS Presets（`07:42`，共 2 档）
- **全部可选档位**:
  1. **PAW3399 高速有线档候选（`0x2F`）**：源码包含该寄存器值映射；无线设备是否接受、实际帧率、延迟与功耗变化均未实测。
  2. **PAW3399 标准无线档候选（`0x32`）**：源码将其列为标准档候选值；实际运行模式与续航效果未验证。
- **English**: Source maps candidate values for PAW3399 register `07:42` (`0x2F` / `0x32`). Hardware acceptance, actual capture rate, latency, and power impact are **NOT VERIFIED**.

### 2.3 硬件移动同步 / Motion Sync（`0D:48` bit0，开 / 关）
- **开了有什么用（ON）**: 源码请求将传感器采样与 1000Hz 轮询节拍对齐；设备端是否执行及轨迹变化未实测。
- **关了有什么用（OFF）**: 源码选择异步采样候选；相位等待估算不是端到端延迟测量。
- **大白话体感（证据边界）**: 1000Hz 对应 1ms 报告周期；半周期仅是理想相位模型估算，不代表实测延迟。同步效果、端到端延迟与主观跟枪差异均未测量，不提供竞技场景推荐。
- **English**: Requests PAW3399 SPI sampling alignment to the 1000Hz polling clock (`0D:48` bit0). Device behavior, jitter reduction, and end-to-end latency are **NOT VERIFIED**; phase estimates are not measurements.

### 2.4 禁用传感器休眠 / Disable Sensor Rest Mode（`00:40` bit7，开 / 关）
- **开 vs 关**：源码请求设置 PAW3399 `00:40` bit7；实体设备是否接受、Rest 状态变化、首帧唤醒延迟及无线续航影响均未完成真机验证，不提供竞技或日常使用推荐。
- **English**: Requests a change to PAW3399 Run/Rest control (`00:40` bit7). Device acceptance, Rest-state transitions, wake latency, and battery impact are **NOT VERIFIED**.

## 3. 离线构建与验证边界 / Offline Build & Validation Boundary

> **仅限离线研究 / Offline research only**：本仓库没有独立真机刷写、功能读回、断电保持、无线稳定性或官方恢复验收。生成的 Unlock/Rollback 文件均为离线研究候选，不是经验证的设备更新器。
> **不要运行候选 EXE，不要连接设备刷写、降级或恢复，不要执行 USB/HID 写操作。**
> Do not run generated candidates or use them to flash, downgrade, recover, or write to USB/HID devices.

- 允许范围：源码阅读、离线构建、静态分析、模拟测试、文件完整性与 SHA-256 校验。
- NOT VERIFIED：实体设备是否接受候选包、传感器实际表现、无线/电池行为、接收器状态及官方回滚效果。
- 源码中的设备白名单或寄存器映射只证明存在相应代码，不证明实体设备已识别或功能已经生效。
