# ESP32 开发适配

识别到 ESP32 系列或 Espressif 工程时加载本文件。本文的平台规则优先于命令文档中的 Keil、ARM、SWD、GBK 和 J-Link 默认值；未覆盖的状态管理、增量修改和审批规则保持不变。

## 工程识别与接入

- 优先沿用已有框架，不迁移 ESP-IDF、PlatformIO 或 Arduino，不自动升级 SDK。
- 有 `platformio.ini` 时按 PlatformIO 管理，读取选中的 `[env:...]`、`board`、`framework`、`platform`、构建参数和分区配置；多个环境且未指定时只确认目标环境。
- ESP-IDF 优先核对根 `CMakeLists.txt` 引用的 `project.cmake`。组件 manifest 与 sdkconfig 可作为补充线索；入口为 `app_main()`，组件为 `main/` 和 `components/`。
- Arduino 从 `.ino`、`setup()`、`loop()` 识别；使用项目实际 FQBN，不凭 ESP32 系列名猜开发板。
- 从 `CONFIG_IDF_TARGET`、CMake 配置、PlatformIO board 定义或 FQBN 核对具体芯片。配置互相冲突时停下确认，不自动执行 `set-target`。
- 区分 Xtensa 与 RISC-V，不使用 `arm-none-eabi-*`、Thumb 地址修正、Cortex-M 寄存器或 `0x08000000` 固件地址。
- 记录框架与版本、芯片/模组/板型、构建目录、环境或 FQBN、串口、下载和日志波特率、Flash 容量/模式/频率、PSRAM 类型/容量、分区表、控制台类型与调试接口。
- 记录任务/优先级/核亲和性、事件循环、组件依赖、外设引脚和 DMA 缓冲归属。源码保持已有编码，ESP32 新文件默认 UTF-8。
- 不把 `build/`、`.pio/`、`managed_components/`、SDK、虚拟环境和 `.git/` 中的文件纳入项目源码扫描或基线。
- 在 `project.json` 中保留原结构，按需补充 `toolchain.framework`、`sdk_version`、`build_dir`、`environment`、`fqbn`；串口和存储配置写入 context，不写入 Wi-Fi 密码、令牌或密钥。

## 环境与构建

在工程根目录执行，先确认工具可用。Windows 优先复用已激活的 ESP-IDF 终端；缺环境时使用对应 SDK 的 `export.ps1`，不要全局更改 Python 或 PATH。

| 框架 | 环境检查 | 编译 |
|------|----------|------|
| ESP-IDF | `idf.py --version` | `idf.py build` |
| PlatformIO | `pio --version` | `pio run -e <env>` |
| Arduino CLI | `arduino-cli version`、`arduino-cli core list` | `arduino-cli compile --fqbn <fqbn> --output-dir <build-dir> <sketch-dir>` |

读取已有 SDK 锁定和组件依赖；缺失工具时只报告所需工具，不要求安装 Keil、J-Link 或通用 xpack OpenOCD。需要 JTAG 时使用该 ESP-IDF 版本附带的 Espressif OpenOCD。

以退出码判定编译结果，保存日志到 `<STATE_DIR>/logs/`。从实际构建配置定位本次 ELF、BIN、MAP 与烧录参数，不按修改时间挑选其他环境的固件。ESP-IDF 默认产物在 `build/`，PlatformIO 在 `.pio/build/<env>/`；构建目录覆盖时以实际配置为准。项目指定了 ESP-IDF `-B <build-dir>` 时，构建、烧录和 monitor 复用该参数或同一 preset。

`/ea build` 只编译，不自动烧录。只有明确请求烧录或执行 `/ea verify` 时进入硬件写入。

## 烧录与串口

| 框架 | 烧录 | 日志 |
|------|------|------|
| ESP-IDF | `idf.py -p <port> flash` | `idf.py -p <port> monitor` |
| PlatformIO | `pio run -e <env> -t upload --upload-port <port>` | `pio device monitor -e <env> -p <port> -b <baud>` |
| Arduino CLI | `arduino-cli upload --fqbn <fqbn> -p <port> --input-dir <build-dir> <sketch-dir>` | `arduino-cli monitor -p <port> --config baudrate=<baud>` |

- 使用工程下载配置和构建生成的分区/地址参数。单独使用 esptool 时先检查其版本帮助，再按本次构建的 `flash_args` 或 `flasher_args.json` 执行；不猜 bootloader、分区表或 app 的偏移。
- 不把 ELF 当作裸 Flash 镜像，不沿用 ARM 烧录脚本的默认芯片、基址或 STM32 target。
- 烧录前释放串口，结束自己启动的监控进程，不强制杀掉用户进程。UART、USB CDC、USB Serial/JTAG 按实际控制台配置选择，USB 复位后重新核对枚举端口。
- 不默认执行 `erase-flash`、覆盖 NVS/OTA 数据、修改 eFuse、关闭安全启动或 Flash 加密；涉及这些操作必须单独明确授权。
- ESP-IDF monitor 支持启动日志和 panic 解码；无 SDK monitor 时可使用现有 `serial-monitor` 的 `--port --baud --duration --save`，不传其 ARM OpenOCD 自动复位参数。
- 先启动监听，再用框架支持的复位操作或人工复位。采集任务须有明确结束条件，ESP-IDF monitor 用 Ctrl+] 退出，不让交互进程无限阻塞。

## 开发约束

- 按实际 ESP-IDF/Arduino core 版本选 API，不混用不同大版本的 I2C、I2S、ADC、LEDC 驱动；组件依赖使用工程现有 CMake/manifest 方式声明。
- 修改引脚前核对板级原理图、strapping、Flash/PSRAM 占用、输入专用引脚、USB/JTAG 和外设能力，不套用经典 ESP32 的引脚限制到所有系列。
- 不硬编码双核或核 1；核数与可用核以目标和配置为准。ISR 不阻塞、不分配堆、不写 NVS，使用对应 `FromISR` 接口和必要的任务切换。
- `IRAM_ATTR` 不能单独保证 cache-disabled 安全；检查中断处理完整调用链和数据所在内存。不因加了属性就宣称可在 Flash 操作期间执行。
- DMA 缓冲按实际外设、芯片、SDK 的对齐和内存能力分配；不默认认为 PSRAM 可用于所有 DMA。
- ESP-IDF 的任务栈大小及高水位通常以字节计，核对当前 API，不套用上游 FreeRTOS 的 word 单位。
- 不以关闭任务/中断看门狗、关闭 brownout 或持续忙等掩盖问题。跨任务数据使用现有同步机制，避免 Wi-Fi/BLE 回调和事件循环中执行长耗时业务。
- NVS 仅在配置实际变化且需要持久化时提交，不在主循环冗余写入。已有 NVS 初始化失败处理不得擅自改成自动擦除。
- 摄像头/LCD/I2S 项目检查 PSRAM、帧缓冲数量、像素格式、总线带宽、DMA 内存与任务栈；仅修改本次功能相关配置。

## 调试、资源与验证

- `/ea debug` 默认从串口 `ESP_LOGx`、reset reason、panic/backtrace 和当前 ELF 取证，不要求 RTT 或 J-Link。
- panic 地址用与固件完全匹配的 ELF 和工具链解码，优先使用 IDF monitor；必要时用 SDK 提供的 Xtensa/RISC-V `addr2line`。固件/ELF 不匹配时不得给出确定函数结论。
- 已配置 core dump 时按该 SDK 的工具帮助解码；未配置时先说明配置影响并获批，不自动改分区。
- JTAG 仅在板型、接线和芯片支持已确认时启用。原生 ESP-IDF 使用 `idf.py openocd` 与 `idf.py gdb` 及实际 board 配置；不调用现有 ARM 专用调试脚本，不承诺运行中读取完全无干扰。
- `/ea size` 原生 ESP-IDF 使用 `idf.py size`、`idf.py size-components`、`idf.py size-files`；PlatformIO 使用 `pio run -e <env> -t size`，Arduino 使用构建报告和匹配工具链的 `size`。
- `/ea map` 使用本次 GCC MAP 和 SDK 资源报告；查符号使用匹配工具链的 `nm -S --size-sort <elf>`，不交给 Keil MAP 解析器。静态 RAM/Flash 使用量不能替代运行时堆、最大连续块、PSRAM 与各任务栈余量。
- `/ea verify` 执行框架编译、保护区审计、授权烧录、串口启动与业务检查。JTAG 是可选项；缺板卡/串口标记为未验证，不判固件失败，也不把仅编译通过当成板级验证通过。
- 验证记录使用实际工具名、芯片、环境、固件路径和覆盖项；不填虚构的 J-Link PC/SP 或 RTT 结果。
- 分区表（含自定义 CSV）、`sdkconfig`/`sdkconfig.defaults*`、`platformio.ini`、启动/链接配置及安全配置属于保护区。在 `project.json.protected_files` 登记项目内的相对路径，使自定义文件也参与基线审计。构建生成的 sdkconfig 差异必须审计，不能静默接受。
