#!/usr/bin/env python
"""自动探测嵌入式开发工具路径并注册到 tool_config。"""

from __future__ import annotations

import argparse
import io
import json
import os
import shutil
import sys
from pathlib import Path

try:
    import winreg
except ImportError:  # 非 Windows
    winreg = None

if sys.stdout and hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
elif sys.stdout:
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
if sys.stderr and hasattr(sys.stderr, "reconfigure"):
    try:
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
elif sys.stderr:
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

# 本脚本位于 EA-SKILL/tools/shared/，tool_config.py 同目录
_THIS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(_THIS_DIR))
from tool_config import set_tool_path, list_tools

CLI_TOOLS = {
    "idf.py": ["idf.py", "idf"],
    "pio": ["pio", "platformio"],
    "arduino-cli": ["arduino-cli"],
    "cmake": ["cmake"],
    "make": ["make", "gmake"],
    "iarbuild": ["IarBuild.exe", "iarbuild"],
}

# ── 探测策略 ──────────────────────────────────────────────

TOOL_CHECKS: dict[str, list[str | Path]] = {
    "uv4": [
        # PATH 查找
        "UV4.exe",
        # Keil MDK 常见安装路径
        "C:/Keil_v5/UV4/UV4.exe",
        "C:/Keil/UV4/UV4.exe",
        "C:/Program Files/Keil/UV4/UV4.exe",
        "C:/Program Files (x86)/Keil/UV4/UV4.exe",
        "C:/Program Files/MDK/UV4/UV4.exe",
        "C:/Program Files (x86)/MDK/UV4/UV4.exe",
    ],
    "openocd": [
        "openocd",
        "openocd.exe",
        # xpack 常见路径
        str(Path.home() / "AppData/Local/xpack-openocd/*/bin/openocd.exe"),
        "C:/Program Files/xpack-openocd/*/bin/openocd.exe",
        "C:/Program Files (x86)/xpack-openocd/*/bin/openocd.exe",
        "C:/OpenOCD*/bin/openocd.exe",
        "D:/OpenOCD*/bin/openocd.exe",
        # xpack 两层结构: D:/OpenOCD/xpack-openocd-0.12.0-7/bin/openocd.exe
        "D:/OpenOCD*/xpack-openocd-*/bin/openocd.exe",
        "C:/OpenOCD*/xpack-openocd-*/bin/openocd.exe",
    ],
    "jlink": [
        "JLink.exe",
        "JLink",
        "C:/Program Files/SEGGER/JLink*/JLink.exe",
        "C:/Program Files (x86)/SEGGER/JLink*/JLink.exe",
    ],
    "logic2": [
        "Logic.exe",
        str(Path.home() / "AppData/Local/Programs/Saleae/Logic 2/Logic.exe"),
        str(Path.home() / "AppData/Local/Saleae/Logic 2/Logic.exe"),
        "C:/Program Files/Saleae/Logic 2/Logic.exe",
        "C:/Program Files (x86)/Saleae/Logic 2/Logic.exe",
    ],
}

# 额外检查的环境变量位置
ENV_HINTS: dict[str, list[str]] = {
    "uv4": ["MDK_PATH", "KEIL_PATH", "UV4_PATH"],
    "openocd": ["OPENOCD_PATH", "OPENOCD_HOME"],
    "jlink": ["JLINK_PATH", "SEGGER_PATH", "JLink_PATH"],
    "logic2": ["LOGIC2_PATH", "SALEAE_PATH"],
    "idf.py": ["IDF_PATH"],
}


def _reg_get(subkey: str, value: str) -> str | None:
    """遍历 HKLM/HKCU 读取注册表字符串值，失败返回 None。"""
    if winreg is None:
        return None
    for hkey in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        try:
            with winreg.OpenKey(hkey, subkey) as k:
                v, _ = winreg.QueryValueEx(k, value)
                return str(v)
        except OSError:
            continue
    return None


def _registry_find() -> dict[str, str]:
    """Windows 注册表探测：Keil UV4 / SEGGER J-Link 都会写入安装路径。"""
    result: dict[str, str] = {}

    # Keil MDK: HKLM\SOFTWARE\WOW6432Node\Keil\Products\MDK\Path = D:\...\Keil5\ARM
    keil_path = (
        _reg_get(r"SOFTWARE\WOW6432Node\Keil\Products\MDK", "Path")
        or _reg_get(r"SOFTWARE\Keil\Products\MDK", "Path")
    )
    if keil_path:
        base = Path(keil_path)
        # Path 通常指向 ...\Keil5\ARM，UV4.exe 在 ...\Keil5\UV4\
        for cand in (base.parent / "UV4", base / "UV4", base.parent.parent / "UV4"):
            exe = cand / "UV4.exe"
            if exe.is_file():
                result["uv4"] = os.path.normpath(str(exe))
                break

    # SEGGER J-Link: HKLM\SOFTWARE\SEGGER\J-Link\InstallPath = D:\...\JLink
    seg = (
        _reg_get(r"SOFTWARE\SEGGER\J-Link", "InstallPath")
        or _reg_get(r"SOFTWARE\WOW6432Node\SEGGER\J-Link", "InstallPath")
    )
    if seg:
        exe = Path(seg) / "JLink.exe"
        if exe.is_file():
            result["jlink"] = os.path.normpath(str(exe))

    return result


def find_tool(name: str, checks: list[str | Path]) -> str | None:
    """依次尝试 PATH 查找、路径校验、通配符扫描。"""
    for candidate in checks:
        candidate_str = str(candidate)
        # 先试 shutil.which（处理 PATH 和扩展名）
        found = shutil.which(candidate_str)
        if found:
            return os.path.normpath(found)

        # 通配符路径（含 *）
        if "*" in candidate_str:
            from glob import glob
            matches = sorted(path for path in glob(candidate_str) if Path(path).is_file())
            if matches:
                return os.path.normpath(matches[0])

        # 精确路径校验
        p = Path(candidate_str)
        if p.is_file():
            return os.path.normpath(str(p.resolve()))

    # 环境变量探测
    for env_key in ENV_HINTS.get(name, []):
        env_val = os.environ.get(env_key)
        if env_val:
            env_path = Path(env_val)
            if env_path.is_dir():
                # 如果是目录，找里面的可执行文件
                exe_name = {
                    "uv4": "UV4.exe",
                    "openocd": "openocd.exe",
                    "jlink": "JLink.exe",
                    "logic2": "Logic.exe",
                }.get(name, name)
                for exe in env_path.rglob(exe_name):
                    return os.path.normpath(str(exe))
            elif env_path.is_file():
                return os.path.normpath(str(env_path))

    return None


def detect_only(workspace: Path, names: list[str], as_json: bool) -> int:
    configured = list_tools(workspace)
    registry = _registry_find() if any(name in TOOL_CHECKS for name in names) else {}
    available = {}
    for name in names:
        info = configured.get(name)
        if info and Path(info["path"]).is_file():
            available[name] = info
            continue
        path = registry.get(name) or find_tool(name, (TOOL_CHECKS | CLI_TOOLS)[name])
        available[name] = {"path": path, "source": "detected" if path else None}
        if info:
            available[name]["invalid_configured_path"] = info["path"]

    if as_json:
        print(json.dumps(available, ensure_ascii=False, indent=2))
    else:
        for name, info in available.items():
            print(f"{name}: {info['path'] or '未找到'}")
            if "invalid_configured_path" in info:
                print(f"  配置路径已失效: {info['invalid_configured_path']}")
    return 0 if all(info["path"] for info in available.values()) else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--detect", action="store_true", help="只探测，不写配置")
    parser.add_argument("--workspace", type=Path, default=Path.cwd())
    parser.add_argument("--tool", action="append", choices=sorted(TOOL_CHECKS | CLI_TOOLS),
                        help="只检查指定工具，可多次传入")
    parser.add_argument("--json", action="store_true", help="只输出 JSON")
    args = parser.parse_args()
    if args.detect or args.tool or args.json:
        return detect_only(args.workspace, args.tool or list(TOOL_CHECKS), args.json)
    if args.workspace != Path.cwd():
        parser.error("--workspace 需要搭配 --detect、--tool 或 --json")

    print("🔧 EA-SKILL 工具路径自动探测\n")

    found_count = 0
    reused_count = 0
    missing: list[str] = []

    # 注册表探测优先（Keil / SEGGER 安装必写注册表，能覆盖非标准安装路径）
    reg_found = _registry_find()
    if reg_found:
        print("  [注册表] 命中:")
        for name, path in reg_found.items():
            print(f"    {name}: {path}")

    # 配置要先读。此前这段是"先报未自动找到，最后才列已注册工具"，于是**同一个工具
    # 在同一份输出里既'找不到'又'已注册'**（logic2 就这样），看的人只会以为工具坏了。
    # 真相是两句话在说两件事：前者=本次自动探测没命中，后者=配置里早就有了。
    # 分不清就得对账，所以先拿到配置，逐工具把这两种情况**分开说**。
    existing = list_tools()

    for tool_name, checks in TOOL_CHECKS.items():
        path = reg_found.get(tool_name) or find_tool(tool_name, checks)
        if path:
            print(f"  ✅ {tool_name}: {path}")
            set_tool_path(tool_name, path, global_=True)
            found_count += 1
        elif tool_name in existing:
            info = existing[tool_name]
            print(f"  🔁 {tool_name}: 本次未自动找到，但配置里已有 → 沿用 "
                  f"{info['path']} ({info['source']})")
            reused_count += 1
        else:
            print(f"  ⬜ {tool_name}: 未找到（PATH / 常见安装路径 / 环境变量均未命中）")
            missing.append(tool_name)

    print(f"\n{'═' * 50}")
    print(f"结果: {found_count} 个自动找到并注册, {reused_count} 个沿用已有配置, "
          f"{len(missing)} 个需手动配置\n")

    if missing:
        print("以下工具需手动注册: " + ", ".join(missing))
        print("  python EA-SKILL/tools/shared/tool_config.py set <工具名> <完整路径> --global")
        print("  或先设好环境变量（如 LOGIC2_PATH 指向安装目录）再重跑本脚本")

    print("\n当前已注册工具（各脚本实际读取的就是这份）:")
    if existing:
        for name, info in existing.items():
            print(f"  {name}: {info['path']} ({info['source']})")
    else:
        print("  (无)")

    # 退出码表示"还有没有工具没配好"，而不是"这次有没有新发现"：全部已就绪（自动找到
    # 的 + 早先注册沿用的）就应当算成功，否则调用方会以为要去修一个其实好着的环境。
    return 0 if not missing else 1


if __name__ == "__main__":
    sys.exit(main())
