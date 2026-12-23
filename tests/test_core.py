import tempfile
import unittest
from pathlib import Path

from haloapu import actions, features, firmware, hardware, legacy, system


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


class Features(unittest.TestCase):
    machine = hardware.detect(fake_root("AMD RYZEN AI MAX+ 395"))

    def test_every_family_has_a_plan(self):
        for family in features.INSTALL:
            s = sysinfo(family)
            self.assertTrue(features.gaming(self.machine, s, steam=True))
            self.assertTrue(features.ai(self.machine, s))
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
