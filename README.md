<div align="center">

# EA-SKILL · 嵌入式 AI 开发管家

**用 Codex、Claude Code 等支持 Agent Skills 的客户端开发和验证嵌入式固件。**

```
输入 $ea-skill 给 LED 加 500ms 定时翻转，先编译验证。
```

```
[build]  Keil MDK 编译通过 ✅   (0 errors, 0 warnings)
[flash]  OpenOCD 烧录完成 ✅   (N32G4FR, 12.4s)
[scope]  CHAN1: 1.00kHz 方波, Vpp 3.08V, 50% 占空比 ✅   ← 真机实测
[svd]    RCC.CR = 0x0100XX00 → HSEON 已置位 ✅
```

测不准的时候，它不会硬给你一个数：

```
[scope]  ⚠️ 占空比在窗口内变化：逐周期 20.0% → 79.5%（极差 59.5 个百分点）
             上面报的 duty_pct=49.75% 只是整段窗口的均值      →  退出码 2
```

</div>

## 🎯 为什么值得用

| 痛点 | EA-SKILL 解决 |
|------|----------------|
| 需求说不清楚，做完才发现理解偏了 | `/ea new` 阶段 0 主动提问澄清（每题带推荐答案）→ 确认方案再动手 |
| 需求文档 / 引脚表 / 芯片手册得手抄进对话 | `/ea doc` 直接解析 PDF / Word / Excel |
| 编译烧录要在 Keil/OpenOCD 之间来回点 | 单独编译用 `/ea build`，需要写板时明确请求编译并烧录 |
| 查寄存器要翻 1500 页参考手册 | `/ea svd` 免断点读值 + 位域/枚举自动解码 |
| 调变量要打断点 halt 住 CPU，中断就停 | **OpenOCD 免断点内存监控**，运行中实时采样 |
| 看波形要手动抓示波器再导出分析 | `/ea scope` 直接 SCPI 抓取 + 测量 + 出图 |
| 测出一个数，但不知道它可不可信 | 削顶/平线/不等周期/**占空比在变**一律标注 + 退出码 2，不静默给均值 |
| 固件超 Flash/RAM 了才知道 | `/ea size` 编译即报占用率 + 超限预警 |

## ✨ 差异化亮点

- 🧭 **需求澄清**：描述不规范先提问坐实（9 维度扫描 + 带推荐答案的选择题），避免嵌入式返工（改引脚=改板）
- 📄 **文档直读**：PDF / Word / Excel 转 Markdown；DOCX/XLSX 零依赖，只有 PDF 需要装包
- 🔓 **免断点调试**：OpenOCD TCL 协议直接读内存，CPU 不 halt，中断/外设持续运行
- 📖 **SVD 寄存器地图**：自动发现 Keil Pack SVD，derivedFrom 继承展开，免查手册
- 🔬 **仪器直连**：Rigol 示波器（SCPI 抓取/测量）+ Saleae 逻辑分析仪 + 正点原子 DS100 CSV 解析
- 🎯 **不给会误导判断的数**：数据不可信时明说而不是硬报一个值——削顶/平线/噪声边沿/不等周期/占空比在窗口内变化，全部进 `warnings` 并置退出码 `2`，按 rc 分支就不会把"取到但不可信"当成成功
- 🧪 **无硬件回归测试**：用合成数据和工具替身回归关键路径，见 [测试说明](tests/README.md)
- 🧱 **硬件红线保护**：禁止 AI 改启动文件/链接脚本/中断向量表，需 `/ea approve` 显式授权
- 🛡️ **AI 行为约束**：增量修改默认给 diff，防 AI 整文件重写搞坏工程

## 安装和使用

把仓库克隆或解压到客户端发现技能的目录，文件夹命名为 `ea-skill`。

| 客户端 | 安装位置 | 调用方式 |
|---|---|---|
| Codex | 项目内 `.agents/skills/ea-skill/` 或个人 `~/.agents/skills/ea-skill/` | `$ea-skill 帮我编译当前固件` |
| Claude Code | 项目内 `.claude/skills/ea-skill/` 或个人 `~/.claude/skills/ea-skill/` | `/ea-skill build` 或自然语言 |

[Codex 技能文档](https://developers.openai.com/codex/skills) · [Claude Code 技能文档](https://code.claude.com/docs/en/skills)

在固件工程根目录让 EA-SKILL 执行 `setup` 检查需要的工具。需要长期维护的现有工程可用 `/ea si .` 建立项目上下文和基线。直接编译、查询 SVD 或离线处理仪器数据，可从对应命令开始。

| 目标 | 用法 |
|---|---|
| 只编译 | `/ea build` |
| 构建并烧录 | 明确请求编译并烧录到指定板卡 |
| 验证某一步 | `/ea verify s<N>`，按项目记录构建、烧录、日志、业务和人工证据 |
| 仅验证构建 | `/ea verify s<N> --build-only` |

工程识别支持 Keil、ESP-IDF、PlatformIO、Arduino、CMake、Make 和 IAR。可用的烧录、调试和资源分析功能取决于 MCU、工程配置和本机工具。见 [平台与工具链](workflows/platforms.md) 和 [使用手册](USAGE.md)。

## 📦 命令总览（20 个）

| 分类 | 命令 |
|------|------|
| 环境 / 项目 | `/ea setup` `/ea init` `/ea si` `/ea rec` |
| 开发 / 测试 | `/ea new`（含需求澄清）`/ea doc`（PDF/Word/Excel）`/ea test` |
| 构建 / 烧录 | `/ea build` `/ea flash` |
| 调试 / 寄存器 | `/ea debug` `/ea svd` |
| 仪器 | `/ea la`（逻辑分析仪）`/ea scope`（示波器） |
| 资源分析 | `/ea size`（Flash/RAM/栈）`/ea map`（.map 解析） |
| 验证 / 记录 | `/ea verify` `/ea record` `/ea stat` `/ea help` |

## ✅ 真机验证

| 能力 | 硬件 | 状态 |
|------|------|------|
| 烧录 | ST-Link / DAP | ✅ |
| 波形抓取/测量 | Rigol DS1074Z / DS2302A | ✅ |
| 深内存抓取（`--mode RAW`） | Rigol DS2302A（140 万点 @2 GSa/s） | ✅ |
| CSV 解析 | 正点原子 DS100 | ✅ |
| SVD 寄存器地图 | N32G4FR | ✅ |
| OpenOCD 免断点 | ST-Link/DAP | ⏳ 待实机 |

## 🔧 系统要求

推荐 Python 3.10+。Keil MDK 构建需要 Windows。其他构建系统、下载工具和仪器依赖按项目选择，见 [平台与工具链](workflows/platforms.md)。

## 🧱 目录结构

```
EA-SKILL/
├── SKILL.md          # 入口（命令表 + 红线）
├── commands/         # 20 个命令文档（AI 按需读取，不污染上下文）
├── workflows/        # 平台选择 / 固件验证 / HVR / 需求澄清
├── tools/            # build / flash / serial / debug / svd / instrument / doc-reader / resource ...
├── tests/            # 无硬件回归测试
└── mcp-servers/      # 串口 MCP
```

## 📄 License

[MIT](LICENSE) © 2026 jzl-maker

---

**Star 一下 ⭐，让嵌入式开发更 AI。**
