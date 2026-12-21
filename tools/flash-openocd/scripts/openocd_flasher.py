#!/usr/bin/env python
"""通用嵌入式 OpenOCD 烧录工具。

这个脚本为 `flash-openocd` skill 提供可重复调用的执行入口，支持：

- 探测 OpenOCD 环境和已连接调试探针
- 扫描工作区中的 OpenOCD 配置线索
- 验证固件产物并自动识别类型
- 组装并执行 OpenOCD 烧录命令
- 支持 ELF/HEX 直接烧录和 BIN 带地址烧录
- 输出结构化的烧录结果报告
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

if sys.stdout and hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
if sys.stderr and hasattr(sys.stderr, "reconfigure"):
    try:
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

_SCRIPT_DIR = Path(__file__).resolve().parent
_SKILLS_DIR = _SCRIPT_DIR.parent.parent
for _candidate in [_SKILLS_DIR / "shared", _SKILLS_DIR.parent / "shared"]:
    if (_candidate / "tool_config.py").exists():
        sys.path.insert(0, str(_candidate))
        break
from tool_config import get_tool_path, set_tool_path
from probe import detect_probes as _shared_detect
from probe import probe_interfaces as _shared_probe


ARTIFACT_EXTENSIONS = {".elf": "elf", ".hex": "hex", ".bin": "bin", ".axf": "elf"}
ARTIFACT_PRIORITY = {"elf": 1, "hex": 2, "bin": 3}
INTERFACE_CONFIGS = {
    "stlink": "interface/stlink.cfg",
    "cmsis-dap": "interface/cmsis-dap.cfg",
    "daplink": "interface/cmsis-dap.cfg",
    "jlink": "interface/jlink.cfg",
}
INTERFACE_PRIORITY = ["stlink", "cmsis-dap", "jlink"]

@dataclass
class FlashResult:
    status: str  # success, failure, blocked
    summary: str
    command: str | None = None
    interface: str | None = None
    target_config: str | None = None
    artifact_path: str | None = None
    artifact_kind: str | None = None
    verified: bool = False
    reset: bool = False
    failure_category: str | None = None
    evidence: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# OpenOCD 探测
# ---------------------------------------------------------------------------

def check_openocd() -> tuple[bool, str | None]:
    path = _get_openocd_executable()
    if not path:
        return False, None
    try:
        result = subprocess.run(
            [path, "--version"], capture_output=True, text=True, errors="replace", timeout=5,
        )
        version = (result.stdout or result.stderr).strip().partition("\n")[0]
        return result.returncode == 0, version or None
    except (OSError, subprocess.TimeoutExpired):
        return False, None


def canonical_interface(name: str | None) -> str | None:
    if not name:
        return None
    lowered = name.lower()
    if lowered == "daplink":
        return "cmsis-dap"
    return lowered


def _get_openocd_executable() -> str | None:
    """获取 OpenOCD 可执行文件路径（配置优先于 PATH）。"""
    configured = get_tool_path("openocd")
    if configured:
        if Path(configured).is_file():
            return str(Path(configured).resolve())
        found = shutil.which(configured)
        if found:
            return found
    return shutil.which("openocd")


def probe_interfaces() -> list[tuple[str, bool, str | None]]:
    """逐接口探测 → `[(接口, 是否连接, 未连接的原因)]`。

    判据本身不在这里 —— 见 `tools/shared/probe.py`。同一段判据曾在三个脚本里各存一份
    且**三份都是错的**（错误输出里恰好含探针关键词，于是"没找到设备"被判成"已连接"），
    集中一处才能避免下次只修一处。
    """
    openocd_exec = _get_openocd_executable()
    if not openocd_exec:
        return []
    return _shared_probe(openocd_exec, INTERFACE_CONFIGS, INTERFACE_PRIORITY)


def detect_probes(with_evidence: bool = False) -> list[str]:
    """探测已连接的调试探针，返回接口名列表。

    `with_evidence=True` 时逐个打印判定依据（`--detect` 用）；内部自动选接口时保持静默。
    """
    openocd_exec = _get_openocd_executable()
    if not openocd_exec:
        return []
    return _shared_detect(openocd_exec, INTERFACE_CONFIGS, INTERFACE_PRIORITY,
                          with_evidence=with_evidence)


def choose_interface(explicit: str | None, no_detect: bool) -> str | None:
    canonical = canonical_interface(explicit)
    if canonical:
        return canonical
    if no_detect:
        return None
    available = detect_probes()
    if not available:
        return None
    if len(available) > 1:
        raise ValueError(f"检测到多个探针类型: {', '.join(available)}，请指定 --interface")
    print(f"ℹ️ 自动检测到探针: {available[0]}")
    return available[0]


# ---------------------------------------------------------------------------
# 产物验证
# ---------------------------------------------------------------------------

def identify_artifact(artifact_path: str) -> tuple[str | None, int]:
    p = Path(artifact_path)
    if not p.is_file():
        return None, 0
    ext = p.suffix.lower()
    kind = ARTIFACT_EXTENSIONS.get(ext)
    try:
        size = p.stat().st_size
    except OSError:
        size = 0
    return (kind, size) if size else (None, 0)


# ---------------------------------------------------------------------------
# 工作区配置扫描
# ---------------------------------------------------------------------------

def scan_openocd_configs(workspace: Path) -> list[dict[str, str]]:
    results: list[dict[str, str]] = []

    # openocd*.cfg 文件
    for root, _dirs, files in os.walk(workspace):
        depth = str(root).replace(str(workspace), "").count(os.sep)
        if depth > 3:
            continue
        for fname in files:
            if re.match(r"openocd.*\.cfg$", fname, re.IGNORECASE):
                fpath = Path(root) / fname
                results.append({"source": "config-file", "path": str(fpath)})

    # .vscode/launch.json
    launch_json = workspace / ".vscode" / "launch.json"
    if launch_json.exists():
        try:
            import json
            data = json.loads(launch_json.read_text(encoding="utf-8", errors="ignore"))
            for config in data.get("configurations", []):
                cfg_files = config.get("configFiles") or config.get("serverArgs") or []
                if isinstance(cfg_files, list):
                    for cf in cfg_files:
                        if isinstance(cf, str) and ".cfg" in cf:
                            results.append({"source": "launch.json", "path": cf})
        except Exception:
            pass

    return results


# ---------------------------------------------------------------------------
# 烧录命令组装与执行
# ---------------------------------------------------------------------------

def build_flash_command(
    interface: str | None,
    configs: list[str],
    targets: list[str],
    artifact: str,
    artifact_kind: str,
    base_address: str | None,
    verify: bool,
    reset: bool,
    custom_command: str | None,
    openocd_path: str | None = None,
) -> list[str] | None:
    if not openocd_path:
        openocd_path = _get_openocd_executable() or "openocd"
    cmd: list[str] = [openocd_path]

    # 接口配置
    if interface:
        icfg = INTERFACE_CONFIGS.get(interface)
        if not icfg:
            print(f"❌ 不支持的调试接口: {interface}")
            return None
        cmd.extend(["-f", icfg])

    # 额外配置
    for cfg in configs:
        cmd.extend(["-f", cfg])

    # 目标配置
    for tgt in targets:
        cmd.extend(["-f", tgt])

    # 检查是否有任何配置
    has_config = configs or targets
    if not has_config:
        print("❌ 烧录需要 OpenOCD 配置。")
        print("   请提供 --interface + --target，或 --config。")
        return None

    # 烧录命令
    if custom_command:
        cmd.extend(["-c", custom_command])
    else:
        artifact_posix = str(artifact).replace("\\", "/")
        # OpenOCD's program helper evaluates the filename again inside braces.
        if any(char in artifact_posix for char in "{}\r\n"):
            print("❌ 请将固件放到不含花括号或换行的路径。")
            return None
        program_args = ["program", "{" + artifact_posix + "}"]
        if artifact_kind == "bin":
            if not base_address or not re.fullmatch(r"0[xX][0-9a-fA-F]+|[0-9]+", base_address):
                print("❌ BIN 烧录基地址必须是十六进制或十进制整数。")
                return None
            address = int(base_address, 16 if base_address.lower().startswith("0x") else 10)
            program_args.append(hex(address))
        if verify:
            program_args.append("verify")
        if reset:
            program_args.append("reset")
        program_args.append("exit")
        cmd.extend(["-c", " ".join(program_args)])

    return cmd


def run_flash(
    cmd: list[str], verbose: bool, *, require_program: bool, require_verify: bool,
) -> tuple[bool, bool, bool, list[str]]:
    cmd_str = " ".join(cmd)
    print(f"⚡ 烧录命令: {cmd_str}")

    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True, errors="replace", timeout=60,
        )
    except subprocess.TimeoutExpired:
        return False, False, False, ["❌ OpenOCD 烧录超时（60 秒）"]
    except OSError as exc:
        return False, False, False, [f"❌ 无法运行 OpenOCD: {exc}"]

    combined = result.stdout + "\n" + result.stderr
    evidence: list[str] = []

    if verbose:
        for line in combined.strip().split("\n")[-30:]:
            if line.strip():
                evidence.append(line.strip())

    # 判断烧录结果
    combined_lower = combined.lower()
    programmed = "** programming finished **" in combined_lower
    verified = "** verified ok **" in combined_lower
    reset = "** resetting target **" in combined_lower
    if result.returncode == 0:
        if (require_program and not programmed) or (require_verify and not verified):
            evidence.extend(combined.strip().splitlines()[-15:])
            evidence.append("OpenOCD 缺少编程完成或校验通过的证据")
            return False, verified, reset, evidence
        return True, verified, reset, evidence

    # 失败分析
    last_lines = combined.strip().split("\n")[-15:]
    evidence.extend(last_lines)

    if "open failed" in combined_lower or "no device found" in combined_lower:
        evidence.insert(0, "failure_hint: connection-failure (探针未连接或驱动问题)")
    elif "target not examined" in combined_lower or "not halted" in combined_lower:
        evidence.insert(0, "failure_hint: target-response-abnormal")
    elif "invalid command" in combined_lower or "can't find" in combined_lower:
        evidence.insert(0, "failure_hint: project-config-error (配置文件无效)")

    return False, verified, reset, evidence


# ---------------------------------------------------------------------------
# 报告输出
# ---------------------------------------------------------------------------

def print_detect_report(available: bool, version: str | None,
                        probe_results: list[tuple[str, bool, str | None]]) -> None:
    print("\n📊 OpenOCD 环境探测结果：")
    status = "✅" if available else "❌"
    ver = f" ({version})" if version else ""
    print(f"  {status} openocd{ver}")
    if not available:
        return

    connected = [i for i, ok, _ in probe_results if ok]
    if connected:
        print(f"\n  已连接探针: {', '.join(connected)}")
    else:
        print("\n  ⚠️ 未检测到已连接的调试探针")

    # 逐接口列出判定依据：探针检测曾把「没找到设备」误判成「已连接」，
    # 原始错误行摆出来，AI 才能复核这一步而不是照单全收。
    if probe_results:
        print("\n  逐接口判定（原始证据）：")
        for interface, ok, reason in probe_results:
            print(f"    - {interface}: 已连接" if ok
                  else f"    - {interface}: 未连接（{reason}）")


def print_flash_report(result: FlashResult) -> None:
    icon = {"success": "✅", "failure": "❌", "blocked": "⚠️"}.get(result.status, "❓")
    print(f"\n📊 烧录结果: {icon} {result.summary}")

    if result.command:
        print(f"\n  烧录命令:   {result.command}")
    if result.interface:
        print(f"  调试接口:   {result.interface}")
    if result.target_config:
        print(f"  目标配置:   {result.target_config}")
    if result.artifact_path:
        print(f"  固件产物:   {result.artifact_path} [{result.artifact_kind or '?'}]")
    print(f"  校验: {'是' if result.verified else '否'}  复位: {'是' if result.reset else '否'}")

    if result.evidence:
        print("\n📝 证据:")
        for line in result.evidence[:15]:
            print(f"  {line}")

    if result.failure_category:
        print(f"\n  失败分类: {result.failure_category}")


def print_scan_report(configs: list[dict[str, str]]) -> None:
    if not configs:
        print("❌ 未找到 OpenOCD 配置线索")
        return
    print(f"\n📋 找到 {len(configs)} 个 OpenOCD 配置线索：")
    for i, c in enumerate(configs, 1):
        print(f"  {i}. [{c['source']}] {c['path']}")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="嵌入式 OpenOCD 烧录工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  %(prog)s --detect
  %(prog)s --scan-configs /repo/fw
  %(prog)s --artifact build/app.elf --interface stlink --target target/stm32f4x.cfg
  %(prog)s --artifact build/app.elf --config board/st_nucleo_f4.cfg
  %(prog)s --artifact build/fw.bin --target target/stm32f1x.cfg --base-address 0x08000000
        """,
    )
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--detect", action="store_true", help="探测 OpenOCD 环境和已连接探针")
    parser.add_argument(
        "--backend", choices=["openocd", "jlink-native"], default="openocd",
        help="烧录通道：openocd（默认）；jlink-native = J-Link 官方通道 + 独立回读校验",
    )
    parser.add_argument("--artifact", help="固件产物路径")
    parser.add_argument(
        "--interface",
        choices=["stlink", "cmsis-dap", "daplink", "jlink"],
        help="调试接口",
    )
    parser.add_argument("--target", action="append", default=[], help="OpenOCD 目标配置，可重复")
    parser.add_argument("--config", action="append", default=[], help="额外 OpenOCD -f 配置，可重复")
    parser.add_argument("--base-address", help="BIN 文件烧录基地址（十六进制）")
    parser.add_argument("--no-verify", action="store_true", help="跳过烧录后校验")
    parser.add_argument("--no-reset", action="store_true", help="烧录后不复位")
    parser.add_argument("--no-detect", action="store_true", help="禁止自动探测调试接口")
    modes.add_argument("--scan-configs", help="扫描指定目录中的 OpenOCD 配置线索")
    parser.add_argument("--openocd-command", help="自定义 OpenOCD 烧录命令")
    parser.add_argument("--save-config", action="store_true", help="探测成功后保存工具路径到配置")
    # --backend jlink-native 的透传参数（--interface 那组是 OpenOCD 探针名，语义不同，故单列）
    parser.add_argument("--device", help="芯片型号（jlink-native，默认 N32G4FRRE）")
    parser.add_argument("--jlink-if", dest="jlink_if", help="J-Link 接口 SWD/JTAG（jlink-native）")
    parser.add_argument("--jlink", help="JLink.exe 路径（jlink-native）")
    parser.add_argument("--settle", type=float,
                        help="编程后静置秒数（jlink-native，默认 10；刚编完立刻回读会拿到"
                             "错位/陈旧镜像，一般不要调小）")
    # 这两个此前只存在于 flash-jlink 后端，`flash.md` 却让人从**本入口**这么调 ——
    # 照文档敲必然 argparse 报错。文档没写错，是入口漏声明。
    parser.add_argument("--verify-only", action="store_true",
                        help="跳过烧录，只回读比对（jlink-native）")
    parser.add_argument("--json", action="store_true", help="额外输出 JSON 结论（jlink-native）")
    modes.add_argument("--dry-run", action="store_true", help="离线预览命令，不接触调试探针")
    parser.add_argument("-v", "--verbose", action="store_true", help="详细输出")
    return parser


def delegate_jlink_native(args) -> int:
    """把烧录转交给 `tools/flash-jlink/scripts/jlink_flasher.py`。

    为什么要有这条通道：J-Link 接了探针时 OpenOCD 的 libusb 后端拿不到设备句柄
    （`LIBUSB_ERROR_NOT_SUPPORTED`，SEGGER 驱动独占），`interface/jlink.cfg` 也救不了
    —— 那是驱动层的事，与 transport 无关。此时只剩 JLink 官方通道，且它能回读比对，
    不必再靠"J-Link 说校验通过"这一句自证。

    必须在 `check_openocd()` 之前分流：这条通道根本不需要 OpenOCD，被它拦下就白搭。
    """
    backend_dir = Path(__file__).resolve().parents[2] / "flash-jlink" / "scripts"
    backend = backend_dir / "jlink_flasher.py"
    if not backend.exists():
        print(f"❌ 未找到 J-Link 烧录后端: {backend}")
        print("   → 该后端随 skill 一同分发；若被裁剪，请用 --backend openocd 或补回该目录")
        return 1
    sys.path.insert(0, str(backend_dir))
    import jlink_flasher

    argv = ["--artifact", args.artifact]
    if args.base_address:
        argv += ["--base-address", args.base_address]
    if args.device:
        argv += ["--device", args.device]
    if args.jlink_if:
        argv += ["--if", args.jlink_if]
    if args.jlink:
        argv += ["--jlink", args.jlink]
    if args.no_verify:
        argv.append("--no-verify")
    if args.no_reset:
        argv.append("--no-reset")
    if args.dry_run:
        argv.append("--dry-run")
    if getattr(args, "settle", None) is not None:
        argv += ["--settle", str(args.settle)]
    if args.verify_only:
        argv.append("--verify-only")
    if args.json:
        argv.append("--json")

    print("🔀 通道: jlink-native（J-Link 官方通道 + 独立回读校验）")
    return jlink_flasher.main(argv)


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    # J-Link 原生通道分流（必须在 check_openocd() 之前 —— 它不需要 OpenOCD）
    if args.backend == "jlink-native":
        if args.detect or args.scan_configs:
            parser.error("J-Link 原生环境探测请使用 jlink_debug.py --detect")
        if not args.artifact:
            print("❌ 请提供 --artifact（固件产物路径）。")
            return 1
        return delegate_jlink_native(args)

    if args.verify_only:
        parser.error("--verify-only 仅支持 --backend jlink-native")

    # 探测模式
    if args.detect:
        available, version = check_openocd()
        probe_results = probe_interfaces() if available else []
        print_detect_report(available, version, probe_results)
        if args.save_config and available:
            ocd_path = shutil.which("openocd")
            if ocd_path:
                cfg_path = set_tool_path("openocd", ocd_path)
                print(f"  💾 已保存到 {cfg_path}")
        return 0 if available else 1

    # 扫描配置模式
    if args.scan_configs:
        configs = scan_openocd_configs(Path(args.scan_configs).resolve())
        print_scan_report(configs)
        return 0 if configs else 1

    # 烧录模式
    if not args.artifact:
        print("❌ 请提供 --artifact（固件产物路径）。")
        return 1

    # 检查 openocd
    if not args.dry_run and not check_openocd()[0]:
        print("❌ 未找到 openocd，请先安装。")
        return 1

    # 验证产物
    artifact_path = str(Path(args.artifact).resolve())
    kind, size = identify_artifact(artifact_path)
    if kind is None:
        print(f"❌ 产物不存在或类型无法识别: {artifact_path}")
        return 1
    print(f"📦 固件产物: {artifact_path} [{kind.upper()}, {size / 1024:.1f} KB]")

    # BIN 需要基地址
    if kind == "bin" and not args.base_address:
        print("❌ BIN 文件必须提供 --base-address（烧录基地址）。")
        result = FlashResult(
            status="blocked",
            summary="BIN 文件缺少烧录基地址",
            artifact_path=artifact_path,
            artifact_kind=kind,
            failure_category="artifact-missing",
        )
        print_flash_report(result)
        return 1

    # 选择接口
    try:
        interface = choose_interface(args.interface, args.no_detect or args.dry_run)
    except ValueError as exc:
        print(f"❌ {exc}")
        return 1

    verify = not args.no_verify
    reset = not args.no_reset

    # 解析 openocd 执行路径
    openocd_path = _get_openocd_executable()

    # 组装命令
    cmd = build_flash_command(
        interface=interface,
        configs=args.config,
        targets=args.target,
        artifact=artifact_path,
        artifact_kind=kind,
        base_address=args.base_address,
        verify=verify,
        reset=reset,
        custom_command=args.openocd_command,
        openocd_path=openocd_path,
    )
    if cmd is None:
        return 1

    if args.dry_run:
        print("dry-run: " + json.dumps(cmd, ensure_ascii=False))
        return 0

    cmd_str = " ".join(cmd)

    # 执行烧录
    native_program = not args.openocd_command
    ok, verified, reset_reported, evidence = run_flash(
        cmd, verbose=args.verbose, require_program=native_program,
        require_verify=native_program and verify,
    )

    # 分析失败分类
    failure_category = None
    if not ok:
        for line in evidence:
            if "connection-failure" in line:
                failure_category = "connection-failure"
                break
            if "target-response-abnormal" in line:
                failure_category = "target-response-abnormal"
                break
            if "project-config-error" in line:
                failure_category = "project-config-error"
                break
        if not failure_category:
            failure_category = "program-result-unconfirmed"

    target_str = ", ".join(args.target) if args.target else None

    result = FlashResult(
        status="success" if ok else "failure",
        summary=("自定义 OpenOCD 命令执行完成" if args.openocd_command else "烧录成功")
        if ok else "烧录失败或缺少成功证据",
        command=cmd_str,
        interface=interface,
        target_config=target_str,
        artifact_path=artifact_path,
        artifact_kind=kind,
        verified=ok and verified,
        reset=ok and reset_reported,
        failure_category=failure_category,
        evidence=evidence,
    )
    print_flash_report(result)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
