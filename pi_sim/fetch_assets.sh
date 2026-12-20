#!/usr/bin/env bash
# Download Raspberry Pi OS Lite arm64 from the official server and extract
# raspios.img, kernel8.img and bcm2710-rpi-3-b.dtb (no root needed).
# Termux: pkg install curl xz-utils mtools qemu-utils
set -euo pipefail
cd "$(dirname "$0")"
URL="${URL:-$(curl -sIL https://downloads.raspberrypi.com/raspios_lite_arm64_latest | awk 'tolower($1)=="location:"{u=$2} END{print u}' | tr -d '\r')}"
[[ -n "$URL" ]] || { echo "[x] could not resolve latest image URL" >&2; exit 1; }
XZ="$(basename "$URL")"
for t in curl xz mcopy sha256sum; do command -v $t >/dev/null || { echo "[x] missing $t (pkg install curl xz-utils mtools)" >&2; exit 1; }; done
echo "[i] $URL"
[[ -f "$XZ" ]] || curl -fL -C - -o "$XZ.part" "$URL" && { [[ -f "$XZ" ]] || mv "$XZ.part" "$XZ"; }
curl -fsL "$URL.sha256" | awk -v f="$XZ" '{print $1"  "f}' | sha256sum -c -
[[ -f raspios.img ]] || { xz -dkc "$XZ" > raspios.img.tmp && mv raspios.img.tmp raspios.img; } || { rm -f raspios.img.tmp; echo "[x] unpack failed (need ~4.5G free: df -h ~)" >&2; exit 1; }
# Boot partition = first partition; read its start sector from the MBR (bytes 454..457, little-endian).
start=$(od -An -t u4 -j 454 -N 4 raspios.img | tr -d ' ')
export MTOOLS_SKIP_CHECK=1
mcopy -o -i "raspios.img@@$((start*512))" ::kernel8.img ./kernel8.img
mcopy -o -i "raspios.img@@$((start*512))" ::bcm2710-rpi-3-b.dtb ./bcm2710-rpi-3-b.dtb
# Enable SSH and create user pi (password from PI_PASS, default "raspberry" - change it after login).
: > ssh.tmp; mcopy -o -i "raspios.img@@$((start*512))" ssh.tmp ::ssh; rm -f ssh.tmp
if command -v openssl >/dev/null; then
  echo "pi:$(openssl passwd -6 "${PI_PASS:-raspberry}")" > userconf.tmp
  mcopy -o -i "raspios.img@@$((start*512))" userconf.tmp ::userconf.txt; rm -f userconf.tmp
  echo "[i] SSH enabled; login pi / ${PI_PASS:-raspberry}"
else echo "[!] openssl missing (pkg install openssl-tool): userconf.txt not written" >&2; fi
size=$(stat -c %s raspios.img); p=1; while (( p < size )); do p=$((p*2)); done
if (( p != size )); then
  if command -v qemu-img >/dev/null; then qemu-img resize -f raw raspios.img "$p"; else truncate -s "$p" raspios.img; fi
fi
ls -lh raspios.img kernel8.img bcm2710-rpi-3-b.dtb
echo "[i] Done. Next: python3 sim_server.py  then  ./run_pi.sh"
