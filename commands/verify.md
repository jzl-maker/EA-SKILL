# /ea verify s<N>

验证 `/ea new` 分配的开发步骤。默认验证选定目标的构建和可用的板级行为，支持 `--build-only`，也接受明确的自然语言范围。

1. 定位 `.ea/` 或旧版 `.em/`，读取 `context.md` 和对应的步骤、需求及验收条件。把 `state.md` 和 `project-spec.md` 的步骤更新为验证中。
2. 按 [固件验证流程](../workflows/verify-flow.md) 执行构建、保护区审计、板级烧录、运行取证和业务检查。独立阶段可在后续阶段受阻时完成。任何未审批的保护区改动均在写板前处理。
3. 从 [HVR 模板](../templates/hvr-template.md) 创建 `<STATE_DIR>/checkpoints/HVR-<步骤>-<序号>.md`。记录实际执行命令、工具版本、目标、产物、证据和未覆盖的检查。按已完成的验收条件更新状态。缺人工或硬件证据时保持待验证并写明条件。
4. 报告本次改动。用 [git_state.py](../tools/shared/git_state.py) 检查 Git 适用性，必要时用 `project_guard.py --check --diff` 输出基线差异。
5. 若有已验证的改动，可以给出 commit 建议和本次文件清单。仅在用户确认后暂存指定路径和提交。如果暂存区有其他工作，先保护这些变更。

生成或维护多轮人工验证时，参照 [HVR 记录流程](../workflows/hvr-workflow.md)。
