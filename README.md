# halo-apu-linux-setup

Linux setup for AMD Halo APUs (Strix Halo, Gorgon Halo): gaming and local AI.
**Status: early rewrite of strix-halo-linux-setup. Not yet tested on hardware.**
The previous Bash version is on the `main` branch.

## Install

Needs Python 3.11+. From a clone:

    pipx install .              # or: pipx install '.[tray]' for the tray menu
    halo-apu doctor

Or run it without installing: `PYTHONPATH=src python3 -m haloapu doctor`.
`sudo` doesn't see pipx's folder, so use `sudo "$(command -v halo-apu)" ...`.

## Use

Every command that changes something only **shows the plan** until you add `--apply`.
It tells you when `sudo` is needed.

| Command | What it does |
| --- | --- |
| `doctor` | Hardware, kernel, GPU firmware (with sudo), leftovers from the Bash installer |
| `gaming [--steam] [--lutris]` | GameMode, MangoHud, Gamescope; CachyOS gets its gaming packages |
| `ai [app]` | Local AI apps, below |
| `memory --gpu-gib N` | Raise the GPU shared-memory limit |
| `virt` | KVM/QEMU and virt-manager |
| `power [quiet\|balanced\|performance] [--tdp W]` | Power profile; `--tdp` needs a Z13 with z13ctl |
| `battery N` | Stop charging at N percent |
| `rgb --color C` / `rgb --off` | Z13 lighting through z13ctl |
| `fix [name]` | Opt-in fix for one symptom; no name lists them |
| `tray` | Power menu in the system tray |
| `undo` | Restore changed files and stop services it started |

`undo` does not remove packages, containers or downloaded models. Changes made with
sudo and without it are recorded separately: run `undo` both ways.

## AI apps

`halo-apu ai <app> --apply`. [More on engines](docs/llm-engines.md).

| App | Kind | Address |
| --- | --- | --- |
| `llama` (default), `llama-vulkan` | distrobox with llama.cpp | |
| `comfyui`, `vllm` | distrobox | |
| `ollama` (`--rocm` for ROCm) | service | 127.0.0.1:11434 |
| `lemonade` | service | 127.0.0.1:13305 |
| `gufo` (`--model ID`) | service | 127.0.0.1:8080 |
| `open-webui` | service, adds Ollama | 127.0.0.1:3000 |
| `sillytavern` | service, adds Ollama | 127.0.0.1:8000 |

Services are rootless Podman units (Podman 4.4+) that start when you log in.
Run `loginctl enable-linger $USER` to start them at boot.
Images use moving tags such as `latest` and are run as their publishers ship them.

## Limits

- `--steam` needs multilib (Arch), RPM Fusion (Fedora) or i386 (Debian/Ubuntu) enabled.
- Package availability differs by release and has only been spot-checked on Ubuntu 24.04.
- Image-based systems (such as Bazzite): `ai` works if Podman (and distrobox for
  toolboxes) is present; power, battery and lighting work; package installs are refused.

## Test

    PYTHONPATH=src python3 -m unittest discover -s tests
