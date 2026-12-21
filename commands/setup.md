# /ea setup

检查当前工程需要的工具、路径和可选依赖。默认使用只读检查。

1. 从工程配置确认构建系统和任务。工程不明确时先运行 [工程识别脚本](../tools/shared/project_detect.py)。用 [平台与工具链](../workflows/platforms.md) 选择要检查的工具。
2. 在工程根目录使用当前 Python 环境执行以下检查。将路径和工具参数替换为当前工程的实际值。

   ```text
   python "<SKILL>/tools/shared/detect_tools.py" --detect --tool uv4 --tool openocd --json
   python "<SKILL>/tools/shared/detect_tools.py" --detect --tool idf.py --json
   python "<SKILL>/tools/shared/tool_config.py" list --json
   ```

   `--tool` 可重复传入。只读探测退出码 0 表示所选工具均定位到路径，1 表示有缺项。探测仅定位文件，之后可按所选工具检查版本。ESP-IDF 应优先在已激活的 SDK 环境检查。
3. 仅在确需登记路径且目标脚本读取该配置时，使用 `tool_config.py set <工具名> <路径>` 写工程配置。用户要求共享配置时可加 `--global`。若发现路径失效，先核实工作区覆盖和实际安装位置。
4. 按任务检查可选依赖。串口脚本用 `pyserial`，串口 MCP 有自己的 [依赖和启动说明](../tools/serial-mcp/README.md)。仪器和 PDF 分别运行 [仪器依赖检查](../tools/instrument/scripts/deps_check.py) 和 [文档依赖检查](../tools/doc-reader/scripts/deps_check.py) 的 `--detect`。按需使用对应虚拟环境安装缺项。

普通安装依赖客户端原生 Skill 发现。旧版 Claude Code 的全局指针仍可通过 [register_claude_md.py](../tools/shared/register_claude_md.py) 的 `--check` 检查，用户明确要求时可以登记。当前客户端权限沿用其现有设置，安装外部工具按用户指定的平台、版本和来源执行。

返回当前工程所需工具、已定位路径或版本，以及会阻塞当前任务的缺项。
