# Migration from the Bash version

## Done in the foundation
Detection (data-driven generations), kernel check, dry run, undo,
gaming basics, llama.cpp ROCm toolbox, shared-memory limit, opt-in compute and
display fixes, old-install warnings.

## To port, each only after confirming it is still needed on current kernels
- Copilot-key remap and Z13 keyboard wake, as opt-ins (see kernel-audit.md)
- Power profiles: z13ctl on ASUS, desktop power profiles elsewhere
- ASUS control through z13ctl
- Tray app
- Ollama (bound to 127.0.0.1), vLLM, ComfyUI
- Hypervisor
- Image-based distributions

## Dropped
- Running downloaded scripts as root
- HSA_OVERRIDE_GFX_VERSION
