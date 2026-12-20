#!/usr/bin/env python3
"""Termux-side robot simulator. Listens on TCP 6001 for line-delimited JSON.

Commands (one JSON object per line):
  {"cmd":"gpio","pin":17,"value":1}
  {"cmd":"pwm","pin":12,"duty":0.6}            duty 0..1
  {"cmd":"servo","pin":18,"angle":90}         0..180
  {"cmd":"drive","left":0.5,"right":0.5}      -1..1 differential drive
  {"cmd":"stop"} | {"cmd":"state"} | {"cmd":"distance"}
Each command gets a one-line JSON reply.
"""
import argparse, json, math, socketserver, threading, time

# Simulated defaults only; real pins are validated by export_to_pi.py from pins.json.
SIM_MOTOR_PINS = {"left_pwm": 12, "right_pwm": 13}
WHEEL_BASE, MAX_SPEED = 0.15, 0.30   # m, m/s
OBSTACLES = [(1.5, 0.0, 0.2), (0.0, 1.5, 0.2)]  # (x, y, radius)


class Robot:
    def __init__(self):
        self.lock = threading.Lock()
        self.x = self.y = self.theta = 0.0
        self.left = self.right = 0.0
        self.pins, self.pwm, self.servo = {}, {}, {}
        self.t = time.monotonic()

    def step(self):
        with self.lock:
            now = time.monotonic(); dt = now - self.t; self.t = now
            vl, vr = self.left * MAX_SPEED, self.right * MAX_SPEED
            v, w = (vl + vr) / 2, (vr - vl) / WHEEL_BASE
            self.theta = (self.theta + w * dt + math.pi) % (2 * math.pi) - math.pi
            self.x += v * math.cos(self.theta) * dt
            self.y += v * math.sin(self.theta) * dt

    def distance(self):
        """Ray-cast forward to nearest obstacle (fake ultrasonic), metres, max 4."""
        best = 4.0
        dx, dy = math.cos(self.theta), math.sin(self.theta)
        for ox, oy, r in OBSTACLES:
            px, py = ox - self.x, oy - self.y
            proj = px * dx + py * dy
            if proj <= 0:
                continue
            perp2 = px * px + py * py - proj * proj
            if perp2 <= r * r:
                best = min(best, proj - math.sqrt(r * r - perp2))
        return round(max(best, 0.0), 3)

    def snapshot(self):
        return {"x": round(self.x, 3), "y": round(self.y, 3),
                "theta": round(self.theta, 3), "left": self.left, "right": self.right,
                "pins": self.pins, "pwm": self.pwm, "servo": self.servo,
                "distance": self.distance()}

    def handle(self, msg):
        self.step()
        c = msg.get("cmd")
        clamp = lambda v, lo, hi: max(lo, min(hi, float(v)))
        with self.lock:
            if c == "gpio":
                self.pins[str(int(msg["pin"]))] = 1 if msg.get("value") else 0
            elif c == "pwm":
                pin, duty = int(msg["pin"]), clamp(msg["duty"], 0, 1)
                self.pwm[str(pin)] = duty
            elif c == "servo":
                self.servo[str(int(msg["pin"]))] = clamp(msg["angle"], 0, 180)
            elif c == "drive":
                self.left, self.right = clamp(msg["left"], -1, 1), clamp(msg["right"], -1, 1)
                self.pwm[str(SIM_MOTOR_PINS["left_pwm"])] = abs(self.left)
                self.pwm[str(SIM_MOTOR_PINS["right_pwm"])] = abs(self.right)
            elif c == "stop":
                self.left = self.right = 0.0
                for k in self.pwm: self.pwm[k] = 0.0
            elif c in ("state", "distance"):
                pass
            else:
                return {"ok": False, "error": f"unknown cmd {c!r}"}
        return {"ok": True, **self.snapshot()}


ROBOT = Robot()


class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        print(f"[+] client {self.client_address}")
        for raw in self.rfile:
            line = raw.decode(errors="replace").strip()
            if not line:
                continue
            try:
                reply = ROBOT.handle(json.loads(line))
            except (ValueError, KeyError, TypeError) as e:
                reply = {"ok": False, "error": str(e)}
            self.wfile.write((json.dumps(reply) + "\n").encode())
        ROBOT.handle({"cmd": "stop"})  # fail-safe on disconnect
        print(f"[-] client {self.client_address} gone; motors stopped")


def telemetry(period):
    while True:
        ROBOT.step(); s = ROBOT.snapshot()
        print(f"pose x={s['x']:+.2f} y={s['y']:+.2f} th={s['theta']:+.2f} "
              f"L={s['left']:+.2f} R={s['right']:+.2f} d={s['distance']:.2f} "
              f"pins={s['pins']} pwm={s['pwm']} servo={s['servo']}", flush=True)
        time.sleep(period)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=6001)
    ap.add_argument("--period", type=float, default=0.5)
    a = ap.parse_args()
    socketserver.ThreadingTCPServer.allow_reuse_address = True
    with socketserver.ThreadingTCPServer((a.host, a.port), Handler) as srv:
        threading.Thread(target=telemetry, args=(a.period,), daemon=True).start()
        print(f"[i] sim_server listening on {a.host}:{a.port}")
        try: srv.serve_forever()
        except KeyboardInterrupt: pass


if __name__ == "__main__":
    main()
