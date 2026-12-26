# Old workarounds vs. current kernels

Checked 2026-12-23 against `main`. The new minimum is kernel 6.18.4 (or Ubuntu's
backports). Verdicts come from reading the old code and published reports, not
from tests on hardware.

| Old workaround | Old condition | Verdict | Basis |
| --- | --- | --- | --- |
| hid_asus `enable_touchpad`, reload service | < 6.17 | Drop | below new minimum |
| Tablet-mode daemon | < 6.17 | Drop | below new minimum; native switch [1] |
| mt7925e `disable_aspm` | < 6.17 | Opt-in `fix wifi-drops` | some still report drops [2] |
| WiFi power saving off | always | Part of `fix wifi-drops` | [2] |
| CS35L41 softdep | < 6.19 | Drop | current releases support the amps [1] |
| i2c_hid_acpi quirk | always | Drop | no evidence found that it helps |
| `amd_pstate=guided` | always | Drop | many kernels already default to active |
| `ppfeaturemask`, `sg_display`, `abmlevel` | always | Drop for now | no current evidence found |
| `cwsr_enable=0` | always | Opt-in `fix compute-hang` | reports conflict [3] |
| `dcdebugmask` | always | Opt-in display fixes | symptom-specific [4] |
| `amdgpu.gttsize`, `amd_iommu=off` | docs | Replaced by `memory` (TTM limit) | AMD guide [5] |
| Early KMS for amdgpu (Arch) | always | Drop | mkinitcpio's `kms` hook covers it |
| SOF firmware install | always | Drop | left to distro packages |
| Suspend hook | always | Drop | risky; needs a reproduced problem first |
| `rrcfg` refresh-rate tool | feature | Drop | desktop settings cover it |
| Copilot-to-Insert remap | preference | Opt-in `fix copilot-key` | not a fix |
| `vm.max_map_count` sysctl | gaming | Drop | judgment: recent distros raise it |
| HSA_OVERRIDE_GFX_VERSION | ROCm < 7.2 | Drop | current ROCm supports gfx1151 |

## New since the old script

- **Bad MES firmware.** 0x83 causes hangs under ROCm; below 0x7f the kernel's
  compute workaround stays off. `sudo halo-apu doctor` checks both [6][7].
- **Kernel regressions happen.** Reports exist for specific releases, so keep a
  previous kernel installed. No versions are blocked.

## Open

- Palm detection on the Z13 keyboard touchpad has an upstream bug report [8].
- A high memory limit may affect suspend: a [OneXPlayer Apex project](https://github.com/mazillka/onexplayer-apex-bazzite-fixes) removes one it lists as known problematic.
- None of the above is verified on hardware.

[1]: https://github.com/yeutterg/omarchy-rog-flow-z13
[2]: https://framework.wiki/docs/problems/mediatek-mt7925-wifi-issues/
[3]: https://github.com/ROCm/ROCm/issues/5724
[4]: https://github.com/skorphil/amd-ryzen-ai-gpu-fix
[5]: https://rocm.docs.amd.com/en/latest/how-to/system-optimization/strixhalo.html
[6]: https://bugs.launchpad.net/bugs/2129150
[7]: https://blog.otama-playground.com/en/posts/20260523/202605231800
[8]: https://ratatoskr.run/linux-usb/2026/07/17287288/t
