# Voltage level indicator (10 V / 20 V)

50 x 30 mm, 2-layer board. LED D1 lights at Vin >= ~10 V, D2 at Vin >= ~20 V (both on above 20 V).
Input range: about 8 V to 30 V DC (U2 is an L78L05). D3 (SS14) protects the regulator from reversed input; the dividers sit before D3 so thresholds stay accurate.

- U2 L78L05 makes +5 V. R5/R6 (40.2k/10k) make a ~1.0 V reference.
- R1/R2 (90.9k/10k) and R3/R4 (191k/10k) scale VIN so that 10 V and 20 V both equal ~1.0 V.
- U1 LM393 compares each divided voltage to the reference. Its open-collector output pulls the LED cathode low when VIN is above the threshold.
- No hysteresis, so an LED may flicker when VIN sits right at a threshold.

`gen_board.py` regenerates `voltage_indicator.kicad_pcb` (KiCad 7, run with `/usr/bin/python3`).

Fabrication files: `voltage_indicator_gerbers.zip` (Gerbers + drill).
