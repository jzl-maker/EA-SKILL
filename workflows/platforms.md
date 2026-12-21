# 平台与工具链

先查工程现有的 README、CI、构建脚本及配置，沿用其版本和命令。使用当前 SDK 对应的原厂手册、勘误、板级资料和锁定文件核对芯片、外设、引脚和工具配置。

## 识别构建入口

```text
python "<SKILL>/tools/shared/project_detect.py" --root "<工程目录>"
```

输出 JSON 中的 `directory`、`entry` 相对于 `root`。默认扫描根目录及下方三层，可用 `--depth` 调整。脚本从工程文件提取候选，跳过常见生成目录。PlatformIO 的 `environments` 和 `esp32_hint` 仅来自主配置中的直接声明，`extends`、额外配置及继承后的板卡设置以 PlatformIO 自己解析的结果为准。裸 `.ioc` 是板级配置线索，需从生成的工程或 CI 确认构建入口。

当同一固件有多种入口，先用用户明确指定的目标和项目维护的 CI、说明或 `project.json` 定位。发现多个仍然合理的候选时，列出具体路径和目标供选择。工程候选为空时检查显式路径及自定义构建入口。

## 构建与下游工具

| 工程 | 检查与构建 | 烧录、调试依据 |
|---|---|---|
| Keil MDK | Windows 下确认 UV4、工程和 Target，使用 [Keil 构建脚本](../commands/build.md) | 用已配置的 OpenOCD 或 SEGGER J-Link 原生后端 |
| ESP-IDF | 激活工程所用 SDK，沿用 `idf.py` 构建目录和配置 | 从同一构建目录走框架烧录，使用匹配 ELF，见 [ESP32 工作流](esp32.md) |
| PlatformIO | `pio run -e <env>`，核对活动配置和构建目录 | 用同一环境和已确认端口上传，ESP32 项目见 [ESP32 工作流](esp32.md) |
| Arduino CLI | 按工程实际 FQBN 和输出目录编译 | 沿用同一 FQBN、产物目录及确认的端口 |
| CMake | 优先现有 preset 和交叉编译环境，如 `cmake --preset <configure-preset>` 与 `cmake --build --preset <build-preset>`。已有构建树可直接用 `cmake --build <build-dir>` | 使用项目的下载目标或已有板级脚本。给 OpenOCD/J-Link 前确认 MCU、探针和产物格式 |
| Make | 沿用项目的工作目录、交叉编译器、变量和目标，如 `make -C <root> <target>` | 检查项目已有的烧录目标是否匹配板卡、探针和固件 |
| IAR EWARM | 使用已安装版本的 IarBuild，按项目 CI 或本机帮助核对 `IarBuild <file.ewp> -build <configuration>` | 使用项目已有的下载配置，或核对 ELF/HEX 与现有探针的兼容性 |

Keil 有专用包装器。其他构建系统通过项目原有命令调用工具链，保留命令、工作目录、实际退出码和日志。CMake、Make、IAR 的识别结果本身不说明项目一定是 MCU 固件，也不说明所有烧录后端都支持该板卡。

在现有 `project.json` 和 `context.md` 中复用工具链、芯片、板卡、目标、配置与已确认的设备信息。阶段交接再补充本次产物的绝对路径、格式、构建标识或内容哈希、下载地址来源和日志路径。仅发布同一目标对应的产物。BIN 必须明确基地址，分区型镜像应使用框架的实际烧录清单。

## 参考来源

- Agent Skills 的元数据和按需加载约定见 [Agent Skills 规范](https://agentskills.io/specification)。
- 工程识别和阶段交接参考 [embed-ai-tool](https://github.com/LeoKemp223/embed-ai-tool) 与 [embed-toolkit](https://github.com/pioneerAlone/embed-toolkit)。板卡信息的组织参考 [mcu-skills](https://github.com/alexex1993/mcu-skills)。
- 命令参数查对应版本的官方手册。[Keil µVision](https://www.keil.com/support/man/docs/uv4cl/uv4cl_commandline.htm) · [ESP-IDF CLI](https://docs.espressif.com/projects/esp-idf/en/stable/esp32/api-guides/tools/idf-py.html) · [PlatformIO CLI](https://docs.platformio.org/en/latest/core/userguide/cmd_run.html) · [Arduino CLI](https://docs.arduino.cc/arduino-cli/commands-reference/arduino-cli_upload) · [CMake CLI](https://cmake.org/cmake/help/latest/manual/cmake.1.html) · [OpenOCD](https://openocd.org/doc/html/Flash-Programming.html) · [J-Link Commander](https://kb.segger.com/J-Link_Commander)。
