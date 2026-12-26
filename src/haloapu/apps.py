"""Local AI apps, all in containers. Servers are published on localhost only."""

import re
from pathlib import Path

from .actions import AtUndo, Run, WriteFile, invoking_user
from .packages import ensure

# Interactive toolboxes: name -> (box name, image)
# Flags are the ones the image publisher gives for rootless Podman.
TOOLBOXES = {
    "llama": ("halo-ai", "docker.io/kyuz0/amd-strix-halo-toolboxes:rocm-10.0"),
    "llama-vulkan": ("halo-ai-vulkan", "docker.io/kyuz0/amd-strix-halo-toolboxes:vulkan-radv"),
    "comfyui": ("halo-comfyui", "docker.io/kyuz0/amd-strix-halo-comfyui:latest"),
    "vllm": ("halo-vllm", "docker.io/kyuz0/vllm-therock-gfx1151:latest"),
}
SERVICES = ("ollama", "lemonade", "gufo", "open-webui", "sillytavern")
NEEDS_OLLAMA = ("open-webui", "sillytavern")
GUFO_MODEL = "qwen4-35b-a3b-q4"  # Gufo's quickstart model; wants 64 GiB of memory
NPU = Path("/dev/accel/accel0")
NAMES = tuple(TOOLBOXES) + SERVICES

def _box_flags(name):
    devices = "--device /dev/dri" if name == "llama-vulkan" else "--device /dev/dri --device /dev/kfd"
    # start-vllm listens on every interface unless HOST says otherwise.
    env = " --env HOST=127.0.0.1" if name == "vllm" else ""
    return f"{devices} --group-add keep-groups --security-opt seccomp=unconfined{env}"


NOTES = {
    "llama": "Enter it with: distrobox enter halo-ai",
    "llama-vulkan": "Enter it with: distrobox enter halo-ai-vulkan",
    "comfyui": "Start it with: distrobox enter halo-comfyui, then start_comfy_ui. "
               "It opens on http://127.0.0.1:8000.",
    "vllm": "Start it with: distrobox enter halo-vllm, then start-vllm. If you run vLLM by hand, "
            "pass --host 127.0.0.1: it listens on every interface by default.",
    "ollama": "Ollama: http://127.0.0.1:11434",
    "open-webui": "Open WebUI: http://127.0.0.1:3000 (create the admin account right away)",
    "lemonade": "Lemonade: http://127.0.0.1:13305. Pick backends (including Gufo) in its app. "
                "In Open WebUI, add http://halo-apu-lemonade:13305/api/v1.",
    "gufo": "Gufo: http://127.0.0.1:8080/v1. The first start downloads about 37 GB; watch it with "
            "journalctl --user -u halo-apu-gufo -f. In Open WebUI, add http://halo-apu-gufo:8080/v1.",
    "sillytavern": "SillyTavern: http://127.0.0.1:8001. In it, use http://halo-apu-ollama:11434 for Ollama.",
}

NETWORK = "[Network]\nNetworkName=halo-apu\n"
# PodmanArgs, not GroupAdd: Podman 4.9 (Ubuntu 24.04) rejects the GroupAdd key.
GPU = "AddDevice=/dev/dri\nPodmanArgs=--group-add=keep-groups\nSecurityLabelDisable=true\n"


def _container(name, image, port, volumes, extra="", timeout="1800"):
    mounts = "".join(f"Volume={volume}\n" for volume in volumes)
    return (
        "# Managed by halo-apu\n"
        f"[Unit]\nDescription=halo-apu {name}\n\n"
        f"[Container]\nContainerName=halo-apu-{name}\nImage={image}\n"
        f"Network=halo-apu.network\nPublishPort=127.0.0.1:{port}\n{mounts}{extra}\n"
        # First start pulls the image, which can take a long time.
        f"[Service]\nRestart=on-failure\nTimeoutStartSec={timeout}\n\n"
        "[Install]\nWantedBy=default.target\n"
    )


def units(name, rocm=False, model=GUFO_MODEL):
    if name == "lemonade":
        devices = GPU + "AddDevice=/dev/kfd\n" + (f"AddDevice={NPU}\n" if NPU.exists() else "")
        volumes = [f"halo-apu-lemonade-{volume}:/opt/lemonade/{path}" for volume, path in (
            ("models", ".cache/huggingface"), ("llama", "llama"),
            ("data", ".cache/lemonade"), ("config", ".config/lemonade"))]
        return _container(name, "ghcr.io/lemonade-sdk/lemonade-server:latest", "13305:13305",
                          volumes, devices)
    if name == "gufo":
        # Follows the unit published in gufo-org/toolboxes. No auth, so localhost only.
        extra = (GPU + "AddDevice=/dev/kfd\nUlimit=memlock=-1\nUserNS=keep-id:uid=1000,gid=1000\n"
                 "Environment=GUFO_MODELS_DIR=/models\nEnvironment=XDG_CACHE_HOME=/var/cache\n"
                 f"Exec=gufo serve llm --model {model} --served-model-name {model} "
                 "--host 0.0.0.0 --port 8080 --cache-disk /var/cache/gufo/continuation\n")
        # No start timeout: it would cut off the model download.
        return _container(name, "ghcr.io/gufo-org/toolboxes/gufo-runtime:latest", "8080:8080",
                          ["%h/.local/share/gufo/models:/models", "%h/.local/state/gufo:/var/cache/gufo"],
                          extra, timeout="infinity")
    if name == "ollama":
        image = "docker.io/ollama/ollama" + (":rocm" if rocm else ":latest")
        extra = GPU + ("AddDevice=/dev/kfd\n" if rocm else "")
        return _container(name, image, "11434:11434", ["halo-apu-ollama:/root/.ollama"], extra)
    if name == "open-webui":
        return _container(name, "ghcr.io/open-webui/open-webui:main", "3000:8080",
                          ["halo-apu-open-webui:/app/backend/data"],
                          "Environment=OLLAMA_BASE_URL=http://halo-apu-ollama:11434\n")
    # Its IP whitelist rejects container traffic. The port is localhost only.
    return _container(name, "ghcr.io/sillytavern/sillytavern:latest", "8001:8000",
                      ["halo-apu-st-config:/home/node/app/config",
                       "halo-apu-st-data:/home/node/app/data"],
                      "Environment=SILLYTAVERN_WHITELISTMODE=false\n")


def plan(machine, system, name, rocm=False, model=None):
    if name in TOOLBOXES:
        box, image = TOOLBOXES[name]
        create = Run(("distrobox", "create", "--yes", "--name", box, "--image", image,
                      "--additional-flags", _box_flags(name)), as_user=True)
        return ensure(system, ("podman", "distrobox")) + [create]

    if name == "gufo":
        if not model and machine.ram_gib < 60:
            raise RuntimeError(f"{GUFO_MODEL} needs 64 GiB; pick a smaller one with --model")
        if model and not re.fullmatch(r"[A-Za-z0-9._-]+", model):
            raise ValueError("--model is a Gufo model ID, without spaces or slashes")
    names = ["ollama", name] if name in NEEDS_OLLAMA else [name]
    directory = Path(invoking_user().pw_dir) / ".config/containers/systemd"
    reload = ("systemctl", "--user", "daemon-reload")
    steps = ensure(system, ("podman",)) + [AtUndo(reload, as_user=True)]
    steps.append(WriteFile(directory / "halo-apu.network", "# Managed by halo-apu\n" + NETWORK,
                           as_user=True))
    if name == "gufo":
        home = Path(invoking_user().pw_dir)
        folders = (str(home / ".local/share/gufo/models"), str(home / ".local/state/gufo"))
        steps.append(Run(("mkdir", "-p", *folders), as_user=True))
    for unit in names:
        # Don't swap an existing Ollama backend just because a web UI was added.
        path = directory / f"halo-apu-{unit}.container"
        if unit != name and path.exists():
            continue
        steps.append(WriteFile(path, units(unit, rocm, model or GUFO_MODEL), as_user=True))
    steps.append(Run(reload, as_user=True))
    for unit in names:
        service = f"halo-apu-{unit}.service"
        steps.append(Run(("systemctl", "--user", "restart", service), as_user=True,
                         undo=("systemctl", "--user", "stop", service)))
    return steps


def remove(name):
    """Remove one app. Models and settings stay in their volumes and folders."""
    if name in TOOLBOXES:
        return [Run(("distrobox", "rm", "--force", TOOLBOXES[name][0]), as_user=True)]
    unit = Path(invoking_user().pw_dir) / f".config/containers/systemd/halo-apu-{name}.container"
    if not unit.exists():
        raise RuntimeError(f"{name} is not installed")
    reload = ("systemctl", "--user", "daemon-reload")
    return [AtUndo(reload, as_user=True),
            Run(("systemctl", "--user", "stop", f"halo-apu-{name}.service"), as_user=True),
            WriteFile(unit, None, as_user=True), Run(reload, as_user=True)]
