# 人工验证请求 [{{HVR_ID}}]

> EA-SKILL 纯嵌入式 HVR 模板。由 `workflows/verify-flow.md` 在 verify 阶段加载注入。

**验证类型**: {{VERIFICATION_TYPE}}
**所属步骤**: {{STEP_NAME}}
**前置条件**: {{PREREQUISITES}}
**芯片**: {{CHIP}}
**调试器**: {{INTERFACE}}

---

## 一、嵌入式执行记录

**工程 / 配置 / 产物**：{{PROJECT_TARGET_ARTIFACT}}

| 阶段 | 工具 | 状态 | 证据或原因 |
|------|------|------|------------|
| 编译 | {{BUILD_TOOL}} | 待执行 | 命令、目标、退出码、产物与日志 |
| 保护区审计 | project_guard | 待执行 | 基线、差异、审批 |
| 烧录与校验 | {{FLASH_TOOL}} | 待执行 | 板卡、下载参数、结果与日志 |
| 启动与业务检查 | {{RUN_TOOL}} | 待执行 | 串口、RTT、调试、仪器或人工观察 |

状态填写通过、失败、受阻或跳过。记录未覆盖的验收项及证据位置。

---

## 二、操作清单（人工执行）

### 步骤 1：烧录前
- [ ] {{FLASH_PRE_1}}
- [ ] {{FLASH_PRE_2}}

### 步骤 2：硬件连接
- [ ] {{HARDWARE_STEP_1}}
- [ ] {{HARDWARE_STEP_2}}
- [ ] {{HARDWARE_STEP_3}}
- [ ] {{HARDWARE_STEP_4}}

### 步骤 3：上电观察
- [ ] {{OBSERVE_STEP_1}}
- [ ] {{OBSERVE_STEP_2}}
- [ ] {{OBSERVE_STEP_3}}

### 步骤 4：波形检查（如有逻辑分析仪）
- [ ] {{WAVEFORM_STEP_1}}
- [ ] {{WAVEFORM_STEP_2}}
- [ ] {{WAVEFORM_STEP_3}}

---

## 三、预期结果
- {{EXPECTED_1}}
- {{EXPECTED_2}}
- {{EXPECTED_3}}

---

## 四、实际结果（人工填写）

### 串口输出
```
[粘贴串口启动日志]
```

### 波形观察
- [ ] {{WAVEFORM_CHECK_1}}
- [ ] {{WAVEFORM_CHECK_2}}
- [ ] {{WAVEFORM_CHECK_3}}

### 物理现象
[LED 闪烁频率、电平、按键响应等 — 用户口述]

---

## 五、结论

- [ ] ✅ 通过
- [ ] ❌ 失败
- [ ] ⚠️ 部分通过（备注）：________________

---

## 六、AI 工具执行记录

| 时间 | 工具 | 命令 | 结果 |
|------|------|------|------|
| {{ts}} | build-keil | `keil_builder.py --project xx --target xx` | ✅/❌ |
| {{ts}} | flash-openocd | `openocd_flasher.py --interface xx ...` | ✅/❌ |
| {{ts}} | jlink-debug | `jlink_debug.py --regs / --rtt ...` | ✅/❌ |
| {{ts}} | serial-monitor | `serial_monitor.py --port xx --baud xx ...` | ✅/❌ |

---

## 七、共同决策（AI + 用户）

[本次验证中达成的共同决策，会同步到 decisions.md]

---

**提交结果命令**：
- 通过：`/ea record {{STEP_ID}}-通过`（输出修改记录）
- 失败：`/ea debug {{STEP_ID}}-<现象描述>`（先更新本 HVR，再定位根因）
