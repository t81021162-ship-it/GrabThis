#!/usr/bin/env python3
"""Hardware abstraction shim.

SIM=1 (default): talk JSON to sim_server.py at SIM_HOST:SIM_PORT (10.0.2.2:6001 = QEMU host).
SIM=0: use gpiozero on real pins (pin numbers come from pins.json via load_pins()).
"""
import json, os, socket, threading

SIM = os.environ.get("SIM", "1") != "0"
SIM_HOST = os.environ.get("SIM_HOST", "10.0.2.2")
SIM_PORT = int(os.environ.get("SIM_PORT", "6001"))


def load_pins(path=None):
    path = path or os.environ.get("PINS_JSON", os.path.join(os.path.dirname(os.path.abspath(__file__)), "pins.json"))
    with open(path) as f:
        return json.load(f)


class SimLink:
    _inst = None

    def __init__(self, host=SIM_HOST, port=SIM_PORT, timeout=3.0):
        self.sock = socket.create_connection((host, port), timeout=timeout)
        self.f = self.sock.makefile("rw")
        self.lock = threading.Lock()

    @classmethod
    def get(cls):
        if cls._inst is None:
            cls._inst = cls()
        return cls._inst

    def send(self, **msg):
        with self.lock:
            self.f.write(json.dumps(msg) + "\n"); self.f.flush()
            line = self.f.readline()
        if not line:
            raise ConnectionError("sim_server closed connection")
        return json.loads(line)


# --- gpiozero-style helpers -------------------------------------------------
class OutputDevice:
    def __init__(self, pin):
        self.pin = pin
        self._dev = None if SIM else __import__("gpiozero").OutputDevice(pin)
    def on(self):
        SimLink.get().send(cmd="gpio", pin=self.pin, value=1) if SIM else self._dev.on()
    def off(self):
        SimLink.get().send(cmd="gpio", pin=self.pin, value=0) if SIM else self._dev.off()


class PWMOutputDevice:
    def __init__(self, pin, frequency=1000):
        self.pin = pin
        self._dev = None if SIM else __import__("gpiozero").PWMOutputDevice(pin, frequency=frequency)
    @property
    def value(self):
        return self._v if SIM else self._dev.value
    @value.setter
    def value(self, duty):
        duty = max(0.0, min(1.0, float(duty))); self._v = duty
        if SIM: SimLink.get().send(cmd="pwm", pin=self.pin, duty=duty)
        else: self._dev.value = duty


class AngularServo:
    def __init__(self, pin):
        self.pin = pin
        self._dev = None if SIM else __import__("gpiozero").AngularServo(pin, min_angle=0, max_angle=180)
    def set_angle(self, a):
        a = max(0.0, min(180.0, float(a)))
        if SIM: SimLink.get().send(cmd="servo", pin=self.pin, angle=a)
        else: self._dev.angle = a


class Robot:
    """Differential drive. Sim: high-level drive cmd. Real: DIR+PWM per side from pins.json."""
    def __init__(self, pins=None):
        self.max_duty = 1.0
        if not SIM:
            pins = pins or load_pins()
            m = pins["motors"]; self.max_duty = float(pins["safety"]["max_duty"])
            self._l = (OutputDevice(m["left_dir"]), PWMOutputDevice(m["left_pwm"]))
            self._r = (OutputDevice(m["right_dir"]), PWMOutputDevice(m["right_pwm"]))
            from gpiozero import DistanceSensor
            u = pins["ultrasonic"]; self._us = DistanceSensor(echo=u["echo"], trigger=u["trigger"], max_distance=4)

    def drive(self, left, right):
        left = max(-1.0, min(1.0, left)) * self.max_duty
        right = max(-1.0, min(1.0, right)) * self.max_duty
        if SIM:
            return SimLink.get().send(cmd="drive", left=left, right=right)
        for (d, p), v in ((self._l, left), (self._r, right)):
            (d.on() if v >= 0 else d.off()); p.value = abs(v)

    def stop(self):
        if SIM:
            return SimLink.get().send(cmd="stop")
        for d, p in (self._l, self._r):
            p.value = 0

    def distance(self):
        return SimLink.get().send(cmd="distance")["distance"] if SIM else self._us.distance

    def state(self):
        return SimLink.get().send(cmd="state") if SIM else {}
