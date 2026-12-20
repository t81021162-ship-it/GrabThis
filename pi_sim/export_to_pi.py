#!/usr/bin/env python3
"""Package the workspace into a Pi-ready bundle (SIM=0).

  python3 export_to_pi.py --init-pins           # write pins.json template from sim defaults (unverified)
  python3 export_to_pi.py --dry-run             # validate + show plan, write nothing
  python3 export_to_pi.py --out dist --tar      # stage dist/robot/ and dist/robot.tar.gz

Safety: refuses to export unless pins.json exists, validates, and has "hardware_verified": true.
Sim defaults (pins.sim.json) are never exported as the hardware map.
"""
import argparse, json, os, shutil, sys, tarfile

HERE = os.path.dirname(os.path.abspath(__file__))
FILES = ["gpio_sim.py", "robot_demo.py"]
# BCM pins that are not safe for motor outputs: I2C(2,3), UART(14,15), ID EEPROM(0,1).
RESERVED = {0: "ID_SD", 1: "ID_SC", 2: "I2C SDA", 3: "I2C SCL", 14: "UART TX", 15: "UART RX"}
HW_PWM = {12, 13, 18, 19}
MOTOR_KEYS = ["left_pwm", "right_pwm", "left_dir", "right_dir"]


def validate(p):
    errs, warn, used = [], [], {}

    def claim(name, pin, allow_none=False):
        if pin is None and allow_none:
            return
        if not isinstance(pin, int) or not 0 <= pin <= 27:
            errs.append(f"{name}: BCM pin must be int 0..27, got {pin!r}"); return
        if pin in RESERVED:
            errs.append(f"{name}: pin {pin} reserved ({RESERVED[pin]})")
        if pin in used:
            errs.append(f"{name}: pin {pin} already used by {used[pin]}")
        used[pin] = name

    m = p.get("motors") or {}
    for k in MOTOR_KEYS:
        if k not in m: errs.append(f"motors.{k} missing")
        else: claim(f"motors.{k}", m[k])
    for k in ("left_pwm", "right_pwm"):
        if m.get(k) not in HW_PWM and isinstance(m.get(k), int):
            warn.append(f"motors.{k}={m[k]} is not a hardware PWM pin {sorted(HW_PWM)} (software PWM)")
    if m.get("driver") in (None, "", "sim", "CHANGE_ME"):
        errs.append("motors.driver must name the real driver (e.g. 'L298N', 'TB6612'), not 'sim'")
    u = p.get("ultrasonic") or {}
    for k in ("trigger", "echo"):
        claim(f"ultrasonic.{k}", u.get(k))
    for n, pin in (p.get("servos") or {}).items():
        claim(f"servos.{n}", pin)
    i2c = p.get("i2c") or {}
    if i2c.get("bus") not in (0, 1):
        errs.append("i2c.bus must be 0 or 1")
    for n, addr in (i2c.get("devices") or {}).items():
        a = int(addr, 16) if isinstance(addr, str) else addr
        if not isinstance(a, int) or not 0x03 <= a <= 0x77:
            errs.append(f"i2c.devices.{n}: address {addr!r} out of 0x03..0x77")
    s = p.get("safety") or {}
    md = s.get("max_duty")
    if not isinstance(md, (int, float)) or not 0 < md <= 1:
        errs.append("safety.max_duty must be in (0, 1]")
    elif md > 0.8:
        warn.append(f"safety.max_duty={md} is high for first power-on")
    claim("safety.estop_pin", s.get("estop_pin"), allow_none=True)
    if s.get("estop_pin") is None:
        warn.append("safety.estop_pin not set (no hardware e-stop)")
    if not isinstance(s.get("watchdog_s"), (int, float)) or s["watchdog_s"] <= 0:
        errs.append("safety.watchdog_s must be > 0")
    if p.get("hardware_verified") is not True:
        errs.append('"hardware_verified" must be true (set it only after checking wiring against the driver datasheet)')
    return errs, warn


def service_text(user, dest):
    return f"""[Unit]
Description=Robot control loop (real hardware)
After=network-online.target
[Service]
Type=simple
User={user}
WorkingDirectory={dest}
Environment=SIM=0
Environment=PINS_JSON={dest}/pins.json
Environment=GPIOZERO_PIN_FACTORY=lgpio
ExecStart=/usr/bin/python3 {dest}/robot_demo.py --duration 86400
Restart=on-failure
RestartSec=3
[Install]
WantedBy=multi-user.target
"""


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pins", default=os.path.join(HERE, "pins.json"))
    ap.add_argument("--out", default=os.path.join(HERE, "dist"))
    ap.add_argument("--tar", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--init-pins", action="store_true")
    ap.add_argument("--host", default="raspberrypi.local")
    ap.add_argument("--user", default="pi")
    a = ap.parse_args(argv)
    dest = f"/home/{a.user}/robot"

    if a.init_pins:
        if os.path.exists(a.pins):
            print(f"[x] {a.pins} exists; not overwriting"); return 1
        tpl = json.load(open(os.path.join(HERE, "pins.sim.json")))
        tpl.pop("_note", None); tpl["motors"]["driver"] = "CHANGE_ME"; tpl["hardware_verified"] = False
        json.dump(tpl, open(a.pins, "w"), indent=2)
        print(f"[i] wrote {a.pins} (unverified). Edit, then set hardware_verified=true."); return 0

    if not os.path.exists(a.pins):
        print(f"[x] {a.pins} not found. Run --init-pins and review it. Sim defaults are never exported."); return 2
    pins = json.load(open(a.pins))
    errs, warn = validate(pins)
    for w in warn: print(f"[!] {w}")
    for e in errs: print(f"[x] {e}")
    stage = os.path.join(a.out, "robot")
    plan = [*(f"copy {f}" for f in FILES), "write pins.json (normalized)", "write robot.service (SIM=0)"]
    if a.tar: plan.append(f"tar {stage}.tar.gz")
    print("[i] plan:\n    " + "\n    ".join(plan))
    if errs:
        print(f"[x] validation failed ({len(errs)} error(s)); nothing exported"); return 3
    if a.dry_run:
        print("[i] dry run OK; nothing written"); return 0

    shutil.rmtree(stage, ignore_errors=True); os.makedirs(stage)
    for f in FILES: shutil.copy2(os.path.join(HERE, f), stage)
    with open(os.path.join(stage, "pins.json"), "w") as f: json.dump(pins, f, indent=2, sort_keys=True)
    with open(os.path.join(stage, "robot.service"), "w") as f: f.write(service_text(a.user, dest))
    if a.tar:
        with tarfile.open(stage + ".tar.gz", "w:gz") as t: t.add(stage, arcname="robot")
    h = f"{a.user}@{a.host}"
    print(f"""[i] staged {stage}
Copy:
  rsync -av --delete {stage}/ {h}:{dest}/
  # or: scp {stage}.tar.gz {h}:~ && ssh {h} 'tar xzf robot.tar.gz'
On the Pi (wheels OFF the ground first):
  ssh {h} 'sudo apt install -y python3-gpiozero python3-lgpio i2c-tools'
  ssh {h} 'sudo raspi-config nonint do_i2c 0 && i2cdetect -y {pins["i2c"]["bus"]}'
  ssh {h} 'cd {dest} && python3 -c "import json;print(json.load(open(\\"pins.json\\"))[\\"motors\\"])"'
  ssh {h} 'cd {dest} && SIM=0 PINS_JSON={dest}/pins.json timeout 5 python3 robot_demo.py --speed 0.2 --duration 3'
  ssh {h} 'sudo cp {dest}/robot.service /etc/systemd/system/ && sudo systemctl daemon-reload && sudo systemctl enable --now robot && systemctl status robot --no-pager'""")
    return 0


if __name__ == "__main__":
    sys.exit(main())
