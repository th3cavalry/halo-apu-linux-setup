import argparse
import os
import subprocess
import sys

from . import __version__, actions, apps, cleanup, controls, features, hardware, report, tray
from . import system as osinfo

DISTRO_COMMANDS = ("gaming", "memory", "virt")  # need a supported distro
REBOOT = ("memory", "fix", "virt")


def build_parser():
    p = argparse.ArgumentParser(prog="halo-apu", description="Linux setup for AMD Halo APUs")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("doctor", help="report hardware, distro and kernel")
    u = sub.add_parser("undo", help="reverse the latest command that changed something")
    u.add_argument("--all", action="store_true", help="reverse every command")
    sub.add_parser("tray", help="system tray menu")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--apply", action="store_true", help="make the changes (default: only show them)")

    def command(name, help):
        return sub.add_parser(name, parents=[common], help=help)

    g = command("gaming", "GameMode, MangoHud, Gamescope")
    g.add_argument("--steam", action="store_true", help="also install Steam")
    g.add_argument("--lutris", action="store_true", help="also install Lutris")
    a = command("ai", "local AI apps in containers")
    a.add_argument("app", nargs="?", choices=apps.NAMES, default="llama")
    a.add_argument("--rocm", action="store_true", help="use Ollama's ROCm image instead of Vulkan")
    a.add_argument("--model", help="model ID for gufo")
    a.add_argument("--remove", action="store_true", help="remove the app, keeping its models")
    command("cleanup", "set aside files left by the old Bash installer")
    command("virt", "KVM/QEMU and virt-manager")
    m = command("memory", "raise the GPU shared-memory limit")
    m.add_argument("--gpu-gib", type=int, required=True)
    f = command("fix", "opt-in fix for a specific symptom")
    f.add_argument("name", nargs="?", choices=sorted(features.SYMPTOMS), help="omit to list")
    w = command("power", "power profile and TDP")
    w.add_argument("profile", nargs="?", choices=sorted(controls.PROFILES))
    w.add_argument("--tdp", type=int, help="watts (Z13 with z13ctl)")
    b = command("battery", "stop charging at a percentage")
    b.add_argument("limit", type=int)
    r = command("rgb", "keyboard and lightbar (Z13 with z13ctl)")
    r.add_argument("--color")
    r.add_argument("--brightness", choices=("low", "medium", "high"))
    r.add_argument("--off", action="store_true")
    return p


def make_plan(args, machine, system) -> list:
    if args.command == "cleanup":  # works on any machine the old installer ran on
        return cleanup.plan(system)
    if not machine.generation:
        raise RuntimeError(f"not a known Halo APU: {machine.cpu}")
    if args.command in DISTRO_COMMANDS:
        if not system.family:
            raise RuntimeError(f"unsupported distribution: {system.distro}")
    if args.command == "gaming":
        steps, missing = features.gaming(machine, system, args.steam, args.lutris)
        if missing:
            print(f"Not in your repositories, skipping: {', '.join(missing)}")
        return steps
    if args.command == "ai":
        if args.remove:
            return apps.remove(args.app)
        return apps.plan(machine, system, args.app, args.rocm, args.model)
    if args.command == "virt":
        return features.virt(machine, system)
    if args.command == "memory":
        return features.memory(machine, system, args.gpu_gib)
    if args.command == "fix":
        return features.fix(machine, system, args.name)
    if args.command == "power":
        return controls.power(machine, args.profile, args.tdp)
    if args.command == "battery":
        return controls.battery(machine, args.limit)
    return controls.rgb(machine, args.color, args.brightness, args.off)


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "tray":
        return tray.run()
    machine, system = hardware.detect(), osinfo.detect()
    if args.command == "doctor":
        return report.doctor(machine, system)
    if args.command == "fix" and not args.name:
        for name, symptom in features.SYMPTOMS.items():
            print(f"{name:20} {symptom}")
        return 0
    try:
        if args.command == "undo":
            done = actions.undo(everything=args.all)
            hint = "" if os.geteuid() == 0 else " (changes made with sudo need `sudo halo-apu undo`)"
            print("\n".join(done) or "nothing to undo" + hint)
            if any("modprobe.d" in item or "kargs" in item for item in done):
                print("Reboot to finish.")
            return 0
        plan = make_plan(args, machine, system)
        if not plan:
            print("Nothing to do.")
            return 0
        for step in plan:
            print(" -", step.describe())
        if not args.apply:
            sudo = " (with sudo)" if actions.needs_root(plan) else ""
            print(f"Dry run. Add --apply{sudo} to make these changes.")
            return 0
        if actions.needs_root(plan) and os.geteuid() != 0:
            raise RuntimeError("--apply needs sudo for this")
        words = sys.argv[1:] if argv is None else argv
        actions.apply(plan, label=" ".join(word for word in words if word != "--apply"))
        reboot = args.command in REBOOT or (args.command == "gaming" and system.ostree)
        print("Done." + (" Reboot to apply." if reboot else ""))
        if args.command == "cleanup":
            print("\n".join(cleanup.AFTER))
        if args.command == "ai" and not args.remove:
            print(apps.NOTES[args.app])
        return 0
    except (RuntimeError, ValueError, OSError, subprocess.CalledProcessError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
