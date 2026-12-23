import argparse
import os
import subprocess
import sys

from . import __version__, actions, features, firmware, hardware, legacy
from . import system as osinfo


def doctor(machine, system) -> int:
    ok, why = osinfo.kernel_status(system)
    print(f"CPU       {machine.cpu}")
    print(f"Platform  {machine.generation or 'not a known Halo APU'} ({machine.gfx or '-'})")
    print(f"Device    {machine.vendor} {machine.product}")
    print(f"Memory    {machine.ram_gib} GiB visible to the OS")
    print(f"Distro    {system.distro} (family: {system.family or 'unsupported'}, atomic: {system.atomic})")
    print(f"Kernel    {system.kernel}: {'OK' if ok else 'WARNING'}, {why}")
    print(f"MES fw    {firmware.status(firmware.mes_version())}")
    for warning in legacy.warnings():
        print(f"WARNING   {warning}")
    return 0 if ok and machine.generation and system.family else 1


def build_parser():
    p = argparse.ArgumentParser(prog="halo-apu", description="Linux setup for AMD Halo APUs")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("doctor", help="report hardware, distro and kernel")
    sub.add_parser("undo", help="restore files this tool changed")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--apply", action="store_true", help="make the changes (default: only show them)")
    g = sub.add_parser("gaming", parents=[common], help="GameMode, MangoHud, Gamescope")
    g.add_argument("--steam", action="store_true", help="also install Steam")
    sub.add_parser("ai", parents=[common], help="llama.cpp ROCm toolbox")
    m = sub.add_parser("memory", parents=[common], help="raise the GPU shared-memory limit")
    m.add_argument("--gpu-gib", type=int, required=True)
    f = sub.add_parser("fix", parents=[common], help="opt-in fix for a specific symptom")
    f.add_argument("name", nargs="?", choices=sorted(features.SYMPTOMS), help="omit to list")
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    machine, system = hardware.detect(), osinfo.detect()
    if args.command == "doctor":
        return doctor(machine, system)
    if args.command == "fix" and not args.name:
        for name, symptom in features.SYMPTOMS.items():
            print(f"{name:20} {symptom}")
        return 0
    try:
        if args.command == "undo":
            if os.geteuid() != 0:
                raise RuntimeError("undo needs sudo")
            restored = actions.undo()
            print("\n".join(restored) or "nothing to undo")
            if any("modprobe.d" in path for path in restored):
                print("Rebuild your initramfs and reboot to finish.")
            return 0
        if not machine.generation:
            raise RuntimeError(f"not a known Halo APU: {machine.cpu}")
        if not system.family:
            raise RuntimeError(f"unsupported distribution: {system.distro}")
        if system.atomic:
            raise RuntimeError("image-based systems are not supported yet")
        if args.command == "gaming":
            plan = features.gaming(machine, system, args.steam)
        elif args.command == "ai":
            plan = features.ai(machine, system)
        elif args.command == "fix":
            plan = features.fix(machine, system, args.name)
        else:
            plan = features.memory(machine, system, args.gpu_gib)
        for step in plan:
            print(" -", step.describe())
        if not args.apply:
            print("Dry run. Add --apply (with sudo) to make these changes.")
            return 0
        if os.geteuid() != 0:
            raise RuntimeError("--apply needs sudo")
        actions.apply(plan)
        print("Done." + (" Reboot to apply." if args.command in ("memory", "fix") else ""))
        return 0
    except (RuntimeError, ValueError, OSError, subprocess.CalledProcessError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
