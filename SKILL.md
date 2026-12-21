---
name: ea-skill
description: 开发和验证 MCU 固件。用于 STM32、GD32、N32、ESP32 等嵌入式工程的外设接入、构建、烧录、串口、SWD/JTAG、RTT、SVD、内存分析、示波器和逻辑分析仪测试。识别 Keil、ESP-IDF、PlatformIO、Arduino、CMake、Make 和 IAR 工程，支持接入现有项目、保留变更基线和记录验证证据。
metadata:
  version: "1.3.0"
---

# EA-SKILL

按用户请求选择动作。支持自然语言和下表的 `/ea` 口令。Codex 中也可用 `$ea-skill` 调用。只加载本次任务需要的命令文档和工作流。

## 确定目标工程

- 优先采用用户指定的工程、目标和设备。已有状态时，优先读工程内 `.ea/`，否则沿用 `.em/`。开发、调试、验证和记录前读 `context.md`，用当前工程文件和设备标识核对其中的配置。
- 接入新工作区或遇到多工程时，运行 [project_detect.py](tools/shared/project_detect.py) 的 `--root <工程目录>`。结果是候选清单。按 [平台与工具链](workflows/platforms.md) 确认构建入口、具体 MCU、目标或环境。ESP32 工程另读 [ESP32 工作流](workflows/esp32.md)。
- 文档中的 `<SKILL>` 是本文件所在目录，`<STATE_DIR>` 是选定工程的状态目录。执行前替换占位符，路径含空格时依所在 shell 引用。Python 选当前环境中的 `python`、`python3` 或 Windows 的 `py -3`。

## 命令路由

| 用户要做的事 | 读取对应文档 |
|---|---|
| 检查环境，接入或恢复项目 | [setup](commands/setup.md) · [init](commands/init.md) · [si](commands/si.md) · [rec](commands/rec.md) · [stat](commands/stat.md) |
| 开发功能，读需求或器件文档，生成单测或板级用例 | [new](commands/new.md) · [doc](commands/doc.md) · [test](commands/test.md) |
| 构建固件，烧录，采集串口 | [build](commands/build.md) · [flash](commands/flash.md) · [serial](commands/serial.md) |
| 调试、查询寄存器或分析内存 | [debug](commands/debug.md) · [svd](commands/svd.md) · [size](commands/size.md) · [map](commands/map.md) |
| 采集逻辑或模拟波形 | [la](commands/la.md) · [scope](commands/scope.md) |
| 验证开发步骤，记录结果或查看用法 | [verify](commands/verify.md) · [record](commands/record.md) · [help](commands/help.md) |

## 执行约定

- `build` 只编译。用户请求烧录或板级验证时，先确认固件、芯片、板卡、下载接口和端口对应关系。烧录失败、校验不确定或缺少目标依据时停止下游硬件步骤并记录原因。运行中调试先明确操作会否暂停、复位、推进 RTT 读指针或写设备。
- 修改前遵守工程现有编码，尤其是 GBK/GB2312 的 Keil 文件。增量修改老工程，单文件预计改动 ≥30% 或触碰核心逻辑时先给方案。启动、向量表、链接脚本、`system_*.c`、已登记的板级或 SDK 配置按保护区处理，得到用户明确同意后登记到 `approvals.md`。`/ea approve <文件> <理由>` 是既有确认口令。
- 给出本次改动的 diff。先用 [git_state.py](tools/shared/git_state.py) 判断仓库能否提供工程级 diff，必要时用 [project_guard.py](tools/shared/project_guard.py) 的 `--check --diff` 与已有基线比对。已有基线不在验证时覆盖。仅在用户确认后提交本次文件，推送由用户执行。
- 新工程、存量接入和功能开发分别从 `init`、`si` 和 `new` 开始。直接构建、离线 SVD 查询和仪器数据分析可以按任务独立执行。验证记录以实际执行阶段和采集证据为准，缺设备时保留编译等可用证据并标记待验证项。
