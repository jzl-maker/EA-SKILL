# /ea build

编译选定目标。用户请求编译并烧录时，编译成功且产物已核对后，继续按 [flash](flash.md) 执行。需要验证开发步骤时走 [verify](verify.md)。

## 选择入口

按照 [平台与工具链](../workflows/platforms.md) 复用工程既有命令。ESP32 使用 [ESP32 工作流](../workflows/esp32.md) 中的 SDK、框架和目标环境。工程有多个候选时，先核对项目文件、Target、构建目录与配置。

## Keil MDK

```text
python "<SKILL>/tools/build-keil/scripts/keil_builder.py" --list-targets --project "<工程文件>"
python "<SKILL>/tools/build-keil/scripts/keil_builder.py" --project "<工程文件>" --target "<目标名>" --log "<STATE_DIR>/logs/build_S<N>.log"
```

目标明确时传 `--target`，需要全量编译时传 `--rebuild`。Keil 工具路径可通过 `--uv4` 显式指定。首次执行且尚无状态目录时，传入合适的本地日志路径。

构建脚本从所选目标的输出目录和配置名称定位产物。`--scan-artifacts` 可单独用于人工排查，扫描结果需要核对所属目标后才能交给烧录。自定义 post-build 改名或移动产物时，根据工程配置和构建日志确认路径。

## 交付给下游

记录构建入口、目标、退出码、日志路径和产物绝对路径。Keil 增量构建可能省略 Program Size，只有非零错误或警告时脚本才打印计数。需要资源明细时使用 [size](size.md)。编译成功但未得到已确认的产物时，报告当前状态并暂停烧录。
