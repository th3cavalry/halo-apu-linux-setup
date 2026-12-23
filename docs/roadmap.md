# Migration from the Bash version

## Ported
Detection, kernel and firmware checks, dry run, undo, gaming, AI apps, shared-memory
limit, virtual machines, power, battery, lighting, tray, opt-in fixes,
old-install warnings.

## Before 7.0
- Test on Strix Halo and Gorgon Halo hardware (see llm-engines.md and kernel-audit.md)
- Package names on Arch, Fedora, openSUSE and Debian
- Add a LICENSE file

## Later
- `gaming` and `virt` on image-based distributions
- Palm detection on the Z13 touchpad, once fixed upstream

## Not ported
- LM Studio, text-generation-webui, LibreChat: install from their own projects
- VirtualBox, the refresh-rate tool, Python AI libraries on the host
- Running downloaded scripts as root; HSA_OVERRIDE_GFX_VERSION
