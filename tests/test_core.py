import tempfile
import unittest
from unittest import mock
from pathlib import Path

from haloapu import actions, apps, controls, features, firmware, hardware, legacy, packages, system, tray


def fake_root(cpu, kib=131_000_000):
    root = Path(tempfile.mkdtemp())
    (root / "proc").mkdir()
    (root / "proc/cpuinfo").write_text(f"model name\t: {cpu}\n")
    (root / "proc/meminfo").write_text(f"MemTotal: {kib} kB\n")
    return root


def sysinfo(family="arch", distro="arch", kernel="6.19.1"):
    return system.System(distro, family, kernel, False)


class Detection(unittest.TestCase):
    def test_generations(self):
        cases = {
            "AMD RYZEN AI MAX+ 395 w/ Radeon 8060S": "Strix Halo",
            "AMD Ryzen AI Max+ PRO 495 w/ Radeon 8065S": "Gorgon Halo",
            "AMD Ryzen AI MAX 385 w/ Radeon 8050S": "Strix Halo",
            "AMD Ryzen AI 9 HX 370 w/ Radeon 890M": None,
        }
        for cpu, expected in cases.items():
            self.assertEqual(hardware.detect(fake_root(cpu)).generation, expected, cpu)


class Kernel(unittest.TestCase):
    def test_minimums(self):
        cases = [
            ("arch", "6.18.3-arch1", False),
            ("arch", "6.18.4-arch1", True),
            ("ubuntu", "6.17.0-19-generic", True),
            ("ubuntu", "6.17.0-18-generic", False),
            ("ubuntu", "6.14.0-1018-oem", True),
        ]
        for distro, kernel, expected in cases:
            got = system.kernel_status(sysinfo(distro=distro, kernel=kernel))[0]
            self.assertEqual(got, expected, kernel)


def as_alice():
    return mock.patch.object(apps, "invoking_user", return_value=mock.Mock(pw_dir="/home/alice"))


def as_alice_virt():
    return mock.patch.object(features, "invoking_user", return_value=mock.Mock(pw_name="alice"))


class Features(unittest.TestCase):
    machine = hardware.detect(fake_root("AMD RYZEN AI MAX+ 395"))

    @as_alice()
    @as_alice_virt()
    def test_every_family_has_a_plan(self, *_):
        for family in packages.INSTALL:
            s = sysinfo(family)
            self.assertTrue(features.gaming(self.machine, s, steam=True, lutris=True))
            self.assertTrue(features.virt(self.machine, s))
            for name in apps.NAMES:
                self.assertTrue(apps.plan(self.machine, s, name), name)
            self.assertTrue(features.memory(self.machine, s, 96))

    def test_memory_limits(self):
        with self.assertRaises(ValueError):
            features.memory(self.machine, sysinfo(), 125)
        content = features.memory(self.machine, sysinfo(), 96)[0].content
        self.assertIn("pages_limit=25165824", content)


class Undo(unittest.TestCase):
    def test_restores_and_removes(self):
        d = Path(tempfile.mkdtemp())
        (d / "old").write_text("before")
        journal = d / "journal.json"
        plan = [actions.WriteFile(d / "old", "after"), actions.WriteFile(d / "new", "x")]
        actions.apply(plan, journal)
        actions.apply(plan, journal)  # second run must not overwrite the backup
        actions.undo(journal)
        self.assertEqual((d / "old").read_text(), "before")
        self.assertFalse((d / "new").exists())


class Fixes(unittest.TestCase):
    machine = hardware.detect(fake_root("AMD RYZEN AI MAX+ 395"))

    def test_display_fixes_replace_each_other(self):
        a = features.fix(self.machine, sysinfo(), "display-artifacts")[0]
        b = features.fix(self.machine, sysinfo(), "display-freeze")[0]
        self.assertEqual(a.path, b.path)
        self.assertIn("dcdebugmask=0x410", b.content)


class Legacy(unittest.TestCase):
    def test_flags_old_hook_and_cmdline(self):
        root = fake_root("x")
        self.assertEqual(legacy.warnings(root), [])
        (root / legacy.HOOK).parent.mkdir(parents=True)
        (root / legacy.HOOK).write_text('if ! mount | grep -q "x"; then')
        self.assertEqual(len(legacy.warnings(root)), 1)
        (root / "proc/cmdline").write_text("quiet amdgpu.dcdebugmask=0x600")
        self.assertEqual(len(legacy.warnings(root)), 2)


class Firmware(unittest.TestCase):
    def test_reads_mes_not_kiq(self):
        root = fake_root("x")
        d = root / "sys/kernel/debug/dri/0"
        d.mkdir(parents=True)
        (d / "amdgpu_firmware_info").write_text(
            "MES_KIQ feature version: 6, firmware version: 0x0000006f\n"
            "MES feature version: 1, firmware version: 0x00000083\n")
        self.assertEqual(firmware.mes_version(root), 0x83)
        self.assertIn("WARNING", firmware.status(0x83))
        self.assertIn("WARNING", firmware.status(0x7e))
        self.assertIn("no known problem", firmware.status(0x80))


Z13 = hardware.Machine("cpu", "ASUS", "ROG Flow Z13 GZ302EA", "Strix Halo", "gfx1151", 128)
OTHER = hardware.Machine("cpu", "HP", "ZBook", "Strix Halo", "gfx1151", 64)


class Apps(unittest.TestCase):
    def test_services_are_localhost_only(self):
        for name in apps.SERVICES:
            self.assertIn("PublishPort=127.0.0.1:", apps.units(name), name)

    def test_ollama_backends(self):
        self.assertIn("ollama:latest", apps.units("ollama"))
        self.assertNotIn("/dev/kfd", apps.units("ollama"))
        self.assertIn("/dev/kfd", apps.units("ollama", rocm=True))

    @as_alice()
    def test_web_ui_brings_ollama_and_needs_no_root_when_podman_exists(self, _):
        with mock.patch.object(packages.shutil, "which", return_value="/usr/bin/x"):
            plan = apps.plan(Z13, sysinfo(), "open-webui")
        self.assertFalse(actions.needs_root(plan))
        files = [a.path.name for a in plan if isinstance(a, actions.WriteFile)]
        self.assertEqual(files, ["halo-apu.network", "halo-apu-ollama.container",
                                 "halo-apu-open-webui.container"])

    def test_atomic_cannot_install(self):
        atomic = system.System("bazzite", "fedora", "6.19", True)
        with mock.patch.object(packages.shutil, "which", return_value=None):
            with self.assertRaises(RuntimeError):
                apps.plan(Z13, atomic, "llama")


class Gufo(unittest.TestCase):
    @as_alice()
    def test_memory_and_model_checks(self, _):
        small = hardware.Machine("cpu", "x", "y", "Strix Halo", "gfx1151", 32)
        with self.assertRaises(RuntimeError):
            apps.plan(small, sysinfo(), "gufo")
        with self.assertRaises(ValueError):
            apps.plan(Z13, sysinfo(), "gufo", model="a b")
        unit = apps.units("gufo", model="qwen4-35b-a3b-q4")
        self.assertIn("TimeoutStartSec=infinity", unit)
        self.assertIn("PublishPort=127.0.0.1:8080:8080", unit)


class Gaming(unittest.TestCase):
    def test_no_gamescope_on_debian_family(self):
        self.assertNotIn("gamescope", features.gaming(Z13, sysinfo("debian", "ubuntu"))[0].argv)
        self.assertIn("gamescope", features.gaming(Z13, sysinfo())[0].argv)


class Controls(unittest.TestCase):
    def test_z13_uses_z13ctl(self):
        with mock.patch.object(controls.shutil, "which", return_value="/usr/bin/x"):
            self.assertEqual(controls.power(Z13, "quiet", 30)[0].argv[0], "z13ctl")
            self.assertEqual(controls.power(OTHER, "quiet")[0].argv,
                             ("powerprofilesctl", "set", "power-saver"))
            with self.assertRaises(RuntimeError):
                controls.rgb(OTHER, color="red")
            with self.assertRaises(ValueError):
                controls.power(Z13, tdp=200)

    def test_generic_battery_limit(self):
        root = fake_root("x")
        with self.assertRaises(RuntimeError):
            controls.battery(OTHER, 80, root)
        bat = root / "sys/class/power_supply/BAT0"
        bat.mkdir(parents=True)
        (bat / "charge_control_end_threshold").write_text("100")
        content = controls.battery(OTHER, 80, root)[0].content
        self.assertIn("w /sys/class/power_supply/BAT0/charge_control_end_threshold - - - - 80", content)

    def test_tray_hides_z13_menus_elsewhere(self):
        self.assertEqual({group for group, *_ in tray.entries(OTHER)}, {"Power"})

    def test_z13_only_fixes(self):
        with self.assertRaises(RuntimeError):
            features.fix(OTHER, sysinfo(), "copilot-key")
        self.assertTrue(features.fix(Z13, sysinfo(), "keyboard-wake"))


class UndoCommands(unittest.TestCase):
    def test_reload_runs_after_file_is_removed(self):
        d = Path(tempfile.mkdtemp())
        journal, log = d / "journal.json", d / "log"
        record = ("sh", "-c", f"ls {d} | grep -c unit >> {log}")
        plan = [actions.Run(("true",), undo=record), actions.WriteFile(d / "unit", "x"),
                actions.Run(("true",), undo=("true",))]
        actions.apply(plan, journal)
        actions.apply(plan, journal)  # no duplicate undo commands
        self.assertEqual(len(actions.undo(journal)), 3)
        self.assertEqual(log.read_text().strip(), "0")
