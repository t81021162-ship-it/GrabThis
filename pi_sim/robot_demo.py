#!/usr/bin/env python3
"""Drive/turn/stop demo with obstacle stop. Run in guest: SIM=1 python3 robot_demo.py"""
import argparse, time
from gpio_sim import Robot, SIM


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--speed", type=float, default=0.6)
    ap.add_argument("--stop-dist", type=float, default=0.30)
    ap.add_argument("--duration", type=float, default=20.0)
    a = ap.parse_args()
    bot = Robot()
    print(f"[i] SIM={int(SIM)} speed={a.speed} stop_dist={a.stop_dist}")
    t_end = time.time() + a.duration
    try:
        while time.time() < t_end:
            d = bot.distance()
            if d < a.stop_dist:
                print(f"[!] obstacle at {d:.2f} m -> stop, turn left")
                bot.stop(); time.sleep(0.3)
                bot.drive(-a.speed, a.speed); time.sleep(1.0)
                continue
            bot.drive(a.speed, a.speed)
            print(f"fwd d={d:.2f} state={bot.state() if SIM else ''}")
            time.sleep(0.2)
    except KeyboardInterrupt:
        pass
    finally:
        bot.stop(); print("[i] stopped")


if __name__ == "__main__":
    main()
