# Migration from the Bash version

## Done in the foundation
Detection (data-driven generations), kernel check, dry run, undo,
gaming basics, llama.cpp ROCm toolbox, shared-memory limit, opt-in compute and
display fixes, old-install warnings.

## To port, each only after confirming it is still needed on current kernels
- amd_pstate, sg_display, ppfeaturemask, abmlevel (need evidence they still help)
- WiFi, audio, input fixes for specific devices
- Suspend hook: ASUS only, and fix the mounted-storage check first
- ASUS control through z13ctl
- Tray app
- Ollama (bound to 127.0.0.1), vLLM, ComfyUI
- Hypervisor
- Image-based distributions

## Dropped
- Running downloaded scripts as root
- HSA_OVERRIDE_GFX_VERSION
