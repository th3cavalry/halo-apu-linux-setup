# Hardware test checklist

Nothing here is verified yet. Work top to bottom; each step says how to go back.
Save your work first, and keep a second kernel installed.

Report: the `doctor` output, which steps passed, and any error text.
`doctor` prints hardware, versions and settings, no names or serial numbers.

1. **Detection.** `sudo halo-apu doctor`. Check that Platform, Distro and Kernel are right,
   and that firmware, `/dev/kfd` and GPU memory are readable.
2. **Plans.** Run `gaming`, `virt`, `memory --gpu-gib 64` and `ai gufo` without `--apply`.
   Check that the commands suit your distribution.
3. **Old install, if any.** `cleanup`, then with sudo and `--apply`. Reboot. Check WiFi,
   sound, keyboard and touchpad. Go back: `sudo halo-apu undo`.
4. **Memory.** `memory --gpu-gib N --apply`, with N about 32 below your total. Reboot.
   `doctor` should show the new limit. Test suspend too: one community project lists a
   high limit among settings it removes. Go back: `sudo halo-apu undo`, reboot.
5. **llama.cpp.** `ai llama-vulkan`, then `ai llama`. In each box, `llama-cli --list-devices`
   should show the GPU.
6. **Gufo and Lemonade.** One at a time. Check the addresses answer, the GPU is used, and
   another computer on your network can *not* connect. Go back: `ai NAME --remove --apply`.
7. **Power.** `power quiet`, `power performance`; on laptops, `battery 80`, then check that
   charging stops there and that it survives a reboot.
8. **Z13 only.** `rgb`, `power --tdp 30`, `fix copilot-key`, `fix keyboard-wake`.
9. **Tray.** `halo-apu tray` in your desktop session.

Only try other `fix` commands if you have that symptom.
