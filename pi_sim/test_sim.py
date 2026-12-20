#!/usr/bin/env python3
"""Offline checks: python3 -m unittest test_sim -v"""
import copy, json, os, socketserver, threading, unittest, tempfile
import sim_server, export_to_pi

HERE = os.path.dirname(os.path.abspath(__file__))


class SimTests(unittest.TestCase):
    def test_drive_and_obstacle(self):
        r = sim_server.Robot()
        self.assertTrue(r.handle({"cmd": "drive", "left": 1, "right": 1})["ok"])
        r.t -= 2.0; s = r.handle({"cmd": "state"})
        self.assertGreater(s["x"], 0.5)
        self.assertLess(s["distance"], 1.5)
        self.assertEqual(r.handle({"cmd": "stop"})["left"], 0.0)
        self.assertFalse(r.handle({"cmd": "bogus"})["ok"])

    def test_tcp_roundtrip(self):
        socketserver.ThreadingTCPServer.daemon_threads = True
        srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), sim_server.Handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        os.environ["SIM"] = "1"
        import gpio_sim
        gpio_sim.SimLink._inst = gpio_sim.SimLink("127.0.0.1", srv.server_address[1])
        bot = gpio_sim.Robot(); bot.drive(0.5, 0.5)
        self.assertEqual(bot.state()["left"], 0.5)
        gpio_sim.PWMOutputDevice(18).value = 0.3
        self.assertEqual(bot.state()["pwm"]["18"], 0.3)
        bot.stop(); gpio_sim.SimLink._inst.sock.close(); gpio_sim.SimLink._inst = None
        srv.shutdown(); srv.server_close()


class ExportTests(unittest.TestCase):
    def setUp(self):
        self.base = json.load(open(os.path.join(HERE, "pins.sim.json")))

    def test_sim_defaults_rejected(self):
        errs, _ = export_to_pi.validate(self.base)
        self.assertTrue(any("hardware_verified" in e for e in errs))
        self.assertTrue(any("driver" in e for e in errs))

    def test_bad_pins(self):
        p = copy.deepcopy(self.base); p["motors"].update(driver="L298N", left_dir=2, right_dir=12)
        p["hardware_verified"] = True
        errs, _ = export_to_pi.validate(p)
        self.assertTrue(any("reserved" in e for e in errs))
        self.assertTrue(any("already used" in e for e in errs))

    def test_export_good(self):
        p = copy.deepcopy(self.base); p["motors"]["driver"] = "L298N"; p["hardware_verified"] = True
        with tempfile.TemporaryDirectory() as d:
            pj = os.path.join(d, "pins.json"); json.dump(p, open(pj, "w"))
            self.assertEqual(export_to_pi.main(["--pins", pj, "--out", d, "--dry-run"]), 0)
            self.assertFalse(os.path.exists(os.path.join(d, "robot")))
            self.assertEqual(export_to_pi.main(["--pins", pj, "--out", d, "--tar"]), 0)
            svc = open(os.path.join(d, "robot", "robot.service")).read()
            self.assertIn("SIM=0", svc)
            self.assertTrue(os.path.exists(os.path.join(d, "robot.tar.gz")))

    def test_missing_pins_refused(self):
        self.assertEqual(export_to_pi.main(["--pins", "/nonexistent/pins.json", "--dry-run"]), 2)


if __name__ == "__main__":
    unittest.main()
