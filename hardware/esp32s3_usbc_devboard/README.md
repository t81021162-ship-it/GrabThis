# ESP32-S3 USB-C dev board

34 x 44 mm, 2-layer. ESP32-S3-WROOM-1 module, USB-C connector wired straight to the chip's native USB (GPIO19 = D-, GPIO20 = D+). No USB-serial chip is needed.

- Power: USB VBUS goes to an AP2112K-3.3 LDO (U1) with 10 uF caps and a power LED. CC1/CC2 each have a 5.1k pulldown so a USB-C host supplies 5 V.
- Buttons: EN (reset) with a 10k pull-up and 1 uF cap, and BOOT (GPIO0).
- Headers: J2 (3V3, IO4, IO6, IO15, IO17, IO8), J3 (IO11, IO9, IO3), J4 (5V, GND, 3V3).
- Flashing: hold BOOT, tap EN, release BOOT. The chip then shows up as a USB serial/JTAG device (esptool, Arduino or ESP-IDF).
- Keep the antenna end (left edge) free of metal, cases and ground. The board has a keep-out there.

The board was auto-routed by `router.py` from `gen_board.py` (KiCad 7: `/usr/bin/python3 gen_board.py`). DRC reports 0 errors and 0 unconnected pads. It is unbuilt and untested, so review it in KiCad before ordering.
Fab files: `esp32s3_usbc_devboard_gerbers.zip` (Gerbers + drill).
