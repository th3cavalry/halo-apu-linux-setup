import tempfile
import unittest
from unittest import mock
from pathlib import Path

from haloapu import (actions, apps, cleanup, controls, features, firmware, hardware, kernelopts,
                     legacy, packages, report, system, tray)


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
            ("linuxmint", "6.17.0-19-generic", True),
            ("pop", "6.17.9-76061709-generic", False),  # not an Ubuntu ABI number
            ("debian", "6.17.0-19-amd64", False),
        ]
        for distro, kernel, expected in cases:
            family = "arch" if distro == "arch" else "debian"
            got = system.kernel_status(sysinfo(family, distro, kernel))[0]
            self.assertEqual(got, expected, kernel)


def as_alice():
    return mock.patch.object(apps, "invoking_user", return_value=mock.Mock(pw_dir="/home/alice"))


def as_alice_virt():
    return mock.patch.object(features, "invoking_user", return_value=mock.Mock(pw_name="alice"))


def tools(*names):
    """Pretend only these commands are installed, and every package exists."""
    fake = lambda name: f"/usr/bin/{name}" if name in names else None
    return mock.patch.multiple(packages, which=fake), mock.patch.object(kernelopts, "which", fake)


class WithTools(unittest.TestCase):
    TOOLS = ("mkinitcpio",)

    def setUp(self):
        for patch in (*tools(*self.TOOLS),
                      mock.patch.object(features, "available", return_value=True)):
            patch.start()
            self.addCleanup(patch.stop)


class Features(WithTools):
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
        content = features.memory(self.machine, sysinfo(), 96)[1].content
        self.assertIn("pages_limit=25165824", content)


class Undo(unittest.TestCase):
    def test_restores_and_removes(self):
        d = Path(tempfile.mkdtemp())
        (d / "old").write_text("before")
        journal = d / "journal.json"
        plan = [actions.WriteFile(d / "old", "after"), actions.WriteFile(d / "new", "x")]
        actions.apply(plan, journal)
        actions.apply(plan, journal)  # second run must not overwrite the backup
        actions.undo(journal, everything=True)
        self.assertEqual((d / "old").read_text(), "before")
        self.assertFalse((d / "new").exists())


class Fixes(WithTools):
    machine = hardware.detect(fake_root("AMD RYZEN AI MAX+ 395"))

    def test_display_fixes_replace_each_other(self):
        a = features.fix(self.machine, sysinfo(), "display-artifacts")[1]
        b = features.fix(self.machine, sysinfo(), "display-freeze")[1]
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

    def test_toolbox_flags(self):
        self.assertIn("HOST=127.0.0.1", apps._box_flags("vllm"))
        self.assertIn("/dev/kfd", apps._box_flags("llama"))
        self.assertNotIn("/dev/kfd", apps._box_flags("llama-vulkan"))

    def test_ollama_backends(self):
        self.assertIn("ollama:latest", apps.units("ollama"))
        self.assertNotIn("/dev/kfd", apps.units("ollama"))
        self.assertIn("/dev/kfd", apps.units("ollama", rocm=True))

    @as_alice()
    def test_web_ui_brings_ollama_and_needs_no_root_when_podman_exists(self, _):
        with mock.patch.object(packages, "which", return_value="/usr/bin/x"):
            plan = apps.plan(Z13, sysinfo(), "open-webui")
        self.assertFalse(actions.needs_root(plan))
        files = [a.path.name for a in plan if isinstance(a, actions.WriteFile)]
        self.assertEqual(files, ["halo-apu.network", "halo-apu-ollama.container",
                                 "halo-apu-open-webui.container"])

    def test_atomic_cannot_install(self):
        atomic = system.System("bazzite", "fedora", "6.19", True)
        with mock.patch.object(packages, "which", return_value=None):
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
    def test_skips_packages_the_release_lacks(self):
        leap = sysinfo("suse", "opensuse-leap")
        with mock.patch.object(features, "available", lambda _, name: name == "gamemode"):
            steps, missing = features.gaming(Z13, leap)
            self.assertEqual(steps[-1].argv[-1], "gamemode")
            self.assertEqual(missing, ["mangohud", "gamescope"])
            with self.assertRaisesRegex(RuntimeError, "non-OSS"):
                features.gaming(Z13, leap, steam=True)

    def test_bazzite_is_pointed_elsewhere(self):
        bazzite = system.System("bazzite", "fedora", "7.0", True, True)
        for command in (features.gaming, features.virt):
            with self.assertRaisesRegex(RuntimeError, "Bazzite"):
                command(Z13, bazzite)


class ImageBased(unittest.TestCase):
    ostree = system.System("bazzite", "fedora", "7.0", True, True)

    def options(self, pending):
        with mock.patch.object(kernelopts, "_pending_kargs", return_value=pending.split()):
            return features.memory(Z13, self.ostree, 96)

    def test_detection(self):
        root = fake_root("x")
        (root / "etc").mkdir()
        (root / "etc/os-release").write_text('ID=steamos\nID_LIKE=arch\n')
        found = system.detect(root, "6.18.4")
        self.assertTrue(found.atomic)
        self.assertFalse(found.ostree)
        with self.assertRaises(RuntimeError):
            features.memory(Z13, found, 96)

    def test_kernel_arguments(self):
        run = self.options("quiet rw")[0]
        self.assertEqual(run.argv[2:], ("--append-if-missing=ttm.pages_limit=25165824",))
        self.assertEqual(run.undo[2:], ("--delete-if-present=ttm.pages_limit=25165824",))

    def test_replaces_an_old_value_and_restores_it(self):
        run = self.options("quiet ttm.pages_limit=5")[0]
        self.assertIn("--delete-if-present=ttm.pages_limit=5", run.argv)
        self.assertIn("--append-if-missing=ttm.pages_limit=5", run.undo)

    def test_already_set(self):
        self.assertEqual(self.options("ttm.pages_limit=25165824"), [])


class Rebuild(unittest.TestCase):
    def command(self, family, *installed):
        with tools(*installed)[1]:
            return kernelopts.rebuild_command(sysinfo(family))[0]

    def test_choice(self):
        self.assertEqual(self.command("arch", "mkinitcpio", "limine-mkinitcpio"), "limine-mkinitcpio")
        self.assertEqual(self.command("arch", "dracut", "dracut-rebuild"), "dracut-rebuild")
        self.assertEqual(self.command("fedora", "dracut"), "dracut")
        with self.assertRaises(RuntimeError):
            self.command("arch", "dracut")


class Cleanup(WithTools):
    def setUp(self):
        super().setUp()
        self.root = fake_root("x")
        self.home = Path(tempfile.mkdtemp())
        patch = mock.patch.object(cleanup, "invoking_user", return_value=mock.Mock(pw_dir=str(self.home)))
        patch.start()
        self.addCleanup(patch.stop)

    def add(self, name, text="x"):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def test_leaves_the_users_own_files(self):
        self.add("etc/modprobe.d/amdgpu.conf", "options amdgpu ppfeaturemask=0xffffffff")
        self.add("etc/modprobe.d/mt7925.conf", "options mt7925e disable_aspm=1")
        self.assertEqual(cleanup.plan(sysinfo(), self.root), [])

    def test_finds_old_files(self):
        self.add("etc/sudoers.d/strix-halo")
        self.add("etc/modprobe.d/hid-asus.conf", "# ASUS HID configuration for GZ302")
        self.add("etc/systemd/system/reload-hid_asus.service", "Description=GZ302")
        steps = cleanup.plan(sysinfo(), self.root)
        self.assertEqual(sum(isinstance(step, actions.SetAside) for step in steps), 3)
        self.assertEqual(steps[0].argv, ("systemctl", "disable", "--now", "reload-hid_asus.service"))
        self.assertEqual(steps[-1].argv, ("mkinitcpio", "-P"))

    def test_set_aside_and_undo(self):
        rule = self.add("etc/sudoers.d/strix-halo")
        rule.chmod(0o440)
        binary = self.root / "usr/local/share/strix-halo/icon"
        binary.parent.mkdir(parents=True)
        binary.write_bytes(b"\xff\x00")
        journal = self.root / "state/journal.json"
        actions.apply(cleanup.plan(sysinfo(), self.root), journal)
        self.assertEqual(cleanup.find(self.root), [])
        actions.undo(journal)
        self.assertEqual(rule.stat().st_mode & 0o777, 0o440)
        self.assertEqual(binary.read_bytes(), b"\xff\x00")


class Report(unittest.TestCase):
    def test_gpu_memory(self):
        root = fake_root("x")
        device = root / "sys/class/drm/card1/device"
        device.mkdir(parents=True)
        (device / "mem_info_vram_total").write_text(str(512 << 20))
        (device / "mem_info_gtt_total").write_text(str(96 << 30))
        limit = root / "sys/module/ttm/parameters/pages_limit"
        limit.parent.mkdir(parents=True)
        limit.write_text("25165824")
        self.assertEqual(report.gpu_memory(root), "0.5 GiB reserved in BIOS, 96 GiB shared, limit 96 GiB")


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
        self.assertEqual(len(actions.undo(journal)), 3)
        self.assertEqual(log.read_text().strip(), "0")

    def test_undo_reverses_one_command_at_a_time(self):
        d = Path(tempfile.mkdtemp())
        journal = d / "journal.json"
        actions.apply([actions.WriteFile(d / "a", "1")], journal, "first")
        actions.apply([actions.WriteFile(d / "b", "2")], journal, "second")
        actions.apply([actions.Run(("true",))], journal, "nothing to reverse")
        self.assertIn("undid: halo-apu second", actions.undo(journal))
        self.assertTrue((d / "a").exists())
        self.assertFalse((d / "b").exists())
        actions.undo(journal)
        self.assertFalse((d / "a").exists())
        self.assertEqual(actions.undo(journal), [])
