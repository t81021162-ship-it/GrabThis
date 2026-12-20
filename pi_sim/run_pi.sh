#!/usr/bin/env bash
# Launch an emulated Raspberry Pi 3B (ARM64) headless under QEMU (Termux or Linux).
# Needs in this directory: raspios.img, kernel8.img, one *.dtb (e.g. bcm2710-rpi-3-b.dtb).
# Forwards host:2222 -> guest:22 and bridges the guest's 2nd serial port to TCP 6001.
set -euo pipefail
cd "$(dirname "$0")"

SSH_PORT="${SSH_PORT:-2222}"
BRIDGE_PORT="${BRIDGE_PORT:-6001}"
IMG="raspios.img"; KERNEL="kernel8.img"
DTB="${DTB:-$(ls -1 ./*.dtb 2>/dev/null | head -n1 || true)}"

missing=0
command -v qemu-system-aarch64 >/dev/null 2>&1 || {
  echo "[x] qemu-system-aarch64 not found. Termux: pkg install qemu-system-aarch64-headless" >&2; missing=1; }
for f in "$IMG" "$KERNEL"; do [[ -f "$f" ]] || { echo "[x] missing $f" >&2; missing=1; }; done
[[ -n "$DTB" && -f "$DTB" ]] || { echo "[x] missing .dtb (copy bcm2710-rpi-3-b.dtb from the image boot partition)" >&2; missing=1; }
(( missing == 0 )) || { echo "See README_SIM.md 'Assets'." >&2; exit 1; }

# raspi3b requires the SD image size to be a power of two.
size=$(stat -c %s "$IMG" 2>/dev/null || stat -f %z "$IMG")
if (( (size & (size - 1)) != 0 )); then
  echo "[!] $IMG size ($size) is not a power of 2. Fix with: qemu-img resize -f raw $IMG 8G" >&2; exit 1
fi

echo "[i] Booting with $DTB. SSH: ssh -p $SSH_PORT pi@localhost  | bridge: tcp:$BRIDGE_PORT"
echo "[i] Start sim_server.py (port $BRIDGE_PORT) first. Guest reaches it two ways:"
echo "    TCP 10.0.2.2:$BRIDGE_PORT (gpio_sim.py) or 2nd serial port (/dev/ttyS1) bridged by QEMU."
exec qemu-system-aarch64 \
  -M raspi3b -cpu cortex-a53 -m 1G -smp 4 -nographic \
  -kernel "$KERNEL" -dtb "$DTB" \
  -drive "file=$IMG,format=raw,if=sd" \
  -append "rw earlycon=pl011,0x3f201000 console=ttyAMA0 loglevel=4 root=/dev/mmcblk0p2 rootwait dwc_otg.fiq_fsm_enable=0" \
  -netdev "user,id=net0,hostfwd=tcp::${SSH_PORT}-:22" \
  -device usb-net,netdev=net0 \
  -chardev "socket,id=bridge0,host=127.0.0.1,port=${BRIDGE_PORT},server=off,reconnect=2" \
  -serial mon:stdio -serial chardev:bridge0
