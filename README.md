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
| `cleanup` | Set aside files left by the old Bash installer |
| `undo [--all]` | Reverse the latest command, or all of them |

`undo` does not remove packages, containers or downloaded models. Changes made with
sudo and without it are recorded separately, so undo them the same way.

## Coming from the Bash version

`sudo halo-apu doctor` lists what the old installer left, and `cleanup` moves it to
`/var/lib/halo-apu/removed`. That includes sudo rules that let some scripts run as root
without a password. Files with common names are only touched if their content shows the
old installer wrote them. z13ctl and boot loader settings are kept.

## AI apps

`halo-apu ai <app> --apply`. [More on engines](docs/llm-engines.md).

| App | Kind | Address |
| --- | --- | --- |
| `llama` (default), `llama-vulkan` | distrobox with llama.cpp | |
| `comfyui`, `vllm` | distrobox | 127.0.0.1:8000 once started |
| `ollama` (`--rocm` for ROCm) | service | 127.0.0.1:11434 |
| `lemonade` | service | 127.0.0.1:13305 |
| `gufo` (`--model ID`) | service | 127.0.0.1:8080 |
| `open-webui` | service, adds Ollama | 127.0.0.1:3000 |
| `sillytavern` | service, adds Ollama | 127.0.0.1:8001 |

Add `--remove` to remove an app. Its models and settings stay.

Services are rootless Podman units (Podman 4.4+) that start when you log in.
Run `loginctl enable-linger $USER` to start them at boot.
Images use moving tags such as `latest` and are run as their publishers ship them.

## Distributions

| System | Notes |
| --- | --- |
| Arch, CachyOS, EndeavourOS, Fedora, openSUSE, Debian, Ubuntu and derivatives | All commands |
| Bazzite and other rpm-ostree systems | `memory` and `fix` use kernel arguments; packages are layered. `virt` is refused |
| SteamOS, openSUSE MicroOS family | No package installs, `memory` or GPU fixes |

Packages your release doesn't have are skipped and listed in the plan. For example,
Ubuntu 24.04 and openSUSE Leap 16 have no Gamescope.
Only Ubuntu 24.04 has been tried so far, and without Halo hardware.

## Test

    PYTHONPATH=src python3 -m unittest discover -s tests

Testing on real hardware: [docs/testing.md](docs/testing.md).
