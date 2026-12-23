# halo-apu-linux-setup

Linux setup for AMD Halo APUs (Strix Halo, Gorgon Halo): gaming and local AI.
**Status: early rewrite of strix-halo-linux-setup. Not yet tested on hardware.**
The previous Bash version is on the `main` branch.

## Use

Needs Python 3.11+. From a clone, with no install step:

    PYTHONPATH=src python3 -m haloapu doctor
    PYTHONPATH=src python3 -m haloapu gaming            # shows the plan only
    sudo env PYTHONPATH=src python3 -m haloapu gaming --apply
    sudo env PYTHONPATH=src python3 -m haloapu undo

Commands: `doctor`, `gaming [--steam]`, `ai`, `memory --gpu-gib N`, `fix [name]`, `undo`.
`doctor` checks GPU firmware (with sudo) and warns about leftovers from the old Bash installer.

- Nothing changes without `--apply`.
- `undo` restores changed files. It does not remove packages or containers.
- `--steam` needs multilib (Arch), RPM Fusion (Fedora) or i386 (Debian/Ubuntu) enabled.
- Package availability differs by release and has not been verified per distro.
- Image-based systems (such as Bazzite) are detected and refused for now.

## Test

    PYTHONPATH=src python3 -m unittest discover -s tests
