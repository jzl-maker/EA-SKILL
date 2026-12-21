"""Regression coverage for target selection and hardware-free build/flash paths."""

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SHARED = ROOT / "tools/shared"


def load_tool(name, relative_path):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative_path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def run_tool(path, *args, **kwargs):
    return subprocess.run(
        [sys.executable, str(path), *map(str, args)], capture_output=True,
        text=True, encoding="utf-8", **kwargs,
    )


keil = load_tool("keil_builder", "tools/build-keil/scripts/keil_builder.py")
openocd = load_tool("openocd_flasher", "tools/flash-openocd/scripts/openocd_flasher.py")


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="EA tests ")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def write(self, path, content):
        file = self.root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(content, encoding="utf-8")
        return file

    def test_detects_firmware_entries_without_generated_projects(self):
        self.write("STM32/MDK-ARM/board.uvproj", "")
        self.write("STM32/MDK-ARM/board.uvprojx", "")
        self.write("STM32/iar/board.ewp", "")
        self.write("esp/CMakeLists.txt", 'include(\n "$ENV{IDF_PATH}/tools/cmake/project.cmake"\n)\nproject(esp)')
        self.write("esp/main/CMakeLists.txt", "idf_component_register(SRCS main.c)")
        self.write("generic/CMakeLists.txt", "project(firmware)")
        self.write("sketch/sketch.ino", "void setup() {}")
        self.write("make/Makefile", "all:")
        self.write("pio/platformio.ini", "[env:bench]\nplatform = espressif32\n[env:prod]\n")
        self.write("esp/managed_components/sample/platformio.ini", "")
        self.write("build-old/sketch/sketch.ino", "")
        result = run_tool(SHARED / "project_detect.py", "--root", self.root)
        self.assertEqual(result.returncode, 0, result.stderr)
        candidates = json.loads(result.stdout)["candidates"]
        self.assertCountEqual(
            [item["build_system"] for item in candidates],
            ["keil", "iar", "esp-idf", "cmake", "arduino", "make", "platformio"],
        )
        self.assertIn("STM32/MDK-ARM/board.uvprojx", [item["entry"] for item in candidates])
        pio = next(item for item in candidates if item["build_system"] == "platformio")
        self.assertEqual(pio["environments"], ["bench", "prod"])
        self.assertTrue(pio["esp32_hint"])

    def test_selected_tool_check_is_read_only(self):
        tool = self.write("bin/local-cmake", "")
        config = self.write(".ea_skill.json", json.dumps({"tools": {"cmake": str(tool)}}))
        before = config.read_bytes()
        env = {**os.environ, "APPDATA": str(self.root / "config"), "XDG_CONFIG_HOME": str(self.root / "config")}
        result = run_tool(
            SHARED / "detect_tools.py", "--detect", "--tool", "cmake", "--json",
            "--workspace", self.root, env=env,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), {"cmake": {"path": str(tool), "source": "workspace"}})
        self.assertEqual(config.read_bytes(), before)
        self.assertFalse((self.root / "config").exists())

    def test_keil_resolves_only_selected_target_artifacts(self):
        project = self.write("Keil Project/app.uvprojx", "")
        selected = self.write("Keil Project/Objects/app.v2.axf", "firmware")
        self.write("Keil Project/Objects/another_target.axf", "x" * 4096)
        self.write("Keil Project/Objects/other/app.v2.hex", ":00000001FF")
        target = keil.KeilTarget("Debug", "MCU", "Objects", "app.v2", "ARMCLANG", False, False)
        self.assertEqual([a.path for a in keil.target_artifacts(project, target)], [selected])
        selected.unlink()
        self.assertEqual(keil.target_artifacts(project, target), [])

    def test_keil_fresh_log_is_used_and_parent_directory_is_created(self):
        log = self.root / ".ea/logs/build.log"
        project = self.write("app.uvprojx", "")

        def fake_uv4(cmd, **kwargs):
            Path(cmd[-1]).write_text("0 Error(s), 1 Warning(s).", encoding="utf-8")
            return subprocess.CompletedProcess(cmd, 1)

        with patch.object(keil.subprocess, "run", side_effect=fake_uv4):
            result = keil.run_keil_build("fake.exe", project, "Debug", False, log)
        self.assertTrue(result.ok)
        self.assertEqual(result.warnings, 1)
        self.assertIn("1 Warning(s)", log.read_text(encoding="utf-8"))

    def test_keil_old_log_cannot_make_missing_current_log_succeed(self):
        log = self.write("build.log", "0 Error(s), 0 Warning(s).")
        project = self.write("app.uvprojx", "")
        with patch.object(keil.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)):
            result = keil.run_keil_build("fake.exe", project, "Debug", False, log)
        self.assertFalse(result.ok)
        self.assertIn("0 Error(s)", log.read_text(encoding="utf-8"))

    def test_openocd_builds_program_with_address_and_filename_as_one_argument(self):
        artifact = self.write("artifacts/firmware [debug].bin", "firmware")
        command = openocd.build_flash_command(
            "jlink", [], ["target/test.cfg"], str(artifact), "bin",
            "0x08000000", True, True, None, "openocd",
        )
        self.assertEqual(command[-2:], [
            "-c", f"program {{{artifact.as_posix()}}} 0x8000000 verify reset exit",
        ])

    def test_openocd_rejects_unsupported_verify_only_before_touching_probe(self):
        with (
            patch.object(sys, "argv", ["openocd_flasher.py", "--verify-only", "--artifact", "test.hex"]),
            patch.object(openocd, "check_openocd") as check_tool,
            self.assertRaises(SystemExit) as raised,
        ):
            openocd.main()
        self.assertEqual(raised.exception.code, 2)
        check_tool.assert_not_called()

    def test_openocd_dry_run_does_not_start_tools_or_probe(self):
        path = self.write("app.hex", ":00000001FF")
        args = ["openocd_flasher.py", "--dry-run", "--artifact", str(path),
                "--interface", "stlink", "--target", "target/test.cfg"]
        with (
            patch.object(sys, "argv", args),
            patch.object(openocd, "check_openocd") as check_tool,
            patch.object(openocd, "detect_probes") as detect_probes,
            patch.object(openocd, "run_flash") as flash,
        ):
            self.assertEqual(openocd.main(), 0)
        check_tool.assert_not_called()
        detect_probes.assert_not_called()
        flash.assert_not_called()

    def test_openocd_does_not_select_a_probe_when_multiple_types_match(self):
        with patch.object(openocd, "detect_probes", return_value=["stlink", "cmsis-dap"]):
            with self.assertRaisesRegex(ValueError, "--interface"):
                openocd.choose_interface(None, False)
            self.assertEqual(openocd.choose_interface("stlink", False), "stlink")

    def test_openocd_zero_exit_requires_requested_evidence(self):
        logs = [
            ("** Programming Finished **\nUnverified", (False, False, False)),
            ("** Programming Finished **\n** Verified OK **\n** Resetting Target **", (True, True, True)),
        ]
        for log, expected in logs:
            with self.subTest(log=log):
                process = subprocess.CompletedProcess([], 0, stdout=log, stderr="")
                with patch.object(openocd.subprocess, "run", return_value=process):
                    result = openocd.run_flash(
                        ["openocd"], False, require_program=True, require_verify=True,
                    )
                self.assertEqual(result[:3], expected)

    def test_new_protected_files_block_and_show_their_diff(self):
        context = self.write(".ea/context.md", "## 关键文件基线（project_guard）\n\n## 学习记录\n保留\n")
        self.write(".ea/project.json", json.dumps({"protected_files": ["board/pins[rev].txt"]}))
        snapshot = run_tool(SHARED / "project_guard.py", "--snapshot", "--root", self.root)
        self.assertEqual(snapshot.returncode, 0, snapshot.stderr)
        self.assertTrue(context.read_text(encoding="utf-8").endswith("## 学习记录\n保留\n"))
        self.write("board/pins[rev].txt", "pin=PA1")
        self.write("partition.ld", "MEMORY {}")
        result = run_tool(SHARED / "project_guard.py", "--check", "--root", self.root)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("+pin=PA1", result.stdout)
        self.assertIn("+MEMORY {}", result.stdout)
        for name in ("board/pins[rev].txt", "partition.ld"):
            approved = run_tool(SHARED / "project_guard.py", "--root", self.root, "--approve", name, "test")
            self.assertEqual(approved.returncode, 0, approved.stderr)
        result = run_tool(SHARED / "project_guard.py", "--check", "--root", self.root)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
