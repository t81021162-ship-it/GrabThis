# Pi robot sim workspace (Termux / Linux)

## Assets
Easiest: `pkg install curl xz-utils mtools openssl-tool qemu-utils && PI_PASS=yourpass ./fetch_assets.sh`
(official downloads.raspberrypi.com image, sha256-checked; extracts kernel/dtb, enables SSH, resizes). Manual steps:
- `raspios.img` — Raspberry Pi OS Lite **arm64** image from raspberrypi.com, unpacked. Resize to a power of 2: `qemu-img resize -f raw raspios.img 8G`.
- `kernel8.img` and `bcm2710-rpi-3-b.dtb` — copy from the image's boot (FAT) partition.
- Enable SSH + a user before first boot: on the boot partition create an empty `ssh` file and a `userconf.txt` (`pi:<openssl passwd -6 hash>`).
- Termux packages: `pkg install qemu-system-aarch64-headless qemu-utils python openssh rsync`

## Offline checks (before booting the VM)
```sh
bash -n run_pi.sh && python3 -m py_compile *.py && python3 -m unittest test_sim -v
python3 export_to_pi.py --dry-run          # fails until a reviewed pins.json exists (by design)
```

## Run
```sh
python3 sim_server.py                      # Termux tab 1: live pose/pin telemetry on :6001
./run_pi.sh                                # Termux tab 2: boots guest (serial console here)
ssh -p 2222 pi@localhost                   # tab 3
scp -P 2222 gpio_sim.py robot_demo.py pi@localhost:~
ssh -p 2222 pi@localhost 'SIM=1 python3 robot_demo.py --duration 15'
```
Guest reaches the sim at `10.0.2.2:6001` (QEMU user-net host alias). QEMU also bridges the guest's 2nd UART (`/dev/ttyS1`) to `127.0.0.1:6001`, e.g. `echo '{"cmd":"state"}' > /dev/ttyS1`.
Manual poke from host: `echo '{"cmd":"drive","left":0.5,"right":0.5}' | nc -q1 localhost 6001`

## Export to a real Pi
`pins.sim.json` = simulation defaults only; it is never exported.
```sh
python3 export_to_pi.py --init-pins        # creates pins.json: driver=CHANGE_ME, hardware_verified=false
# edit pins.json against your wiring/driver datasheet, then set "hardware_verified": true
python3 export_to_pi.py --dry-run          # validation: reserved pins (I2C/UART/ID), duplicates, PWM, I2C addrs, max_duty
python3 export_to_pi.py --tar --host raspberrypi.local --user pi
```
It writes `dist/robot/` (+ `dist/robot.tar.gz`) with a `robot.service` (`SIM=0`) and prints the rsync/scp and on-Pi verification commands. First real test: wheels off the ground, low `--speed`.
