#!/usr/bin/python3
"""Generate voltage_indicator.kicad_pcb (10 V / 20 V LED level indicator).
Run with KiCad's python:  /usr/bin/python3 gen_board.py
"""
import sys, os
import pcbnew
from pcbnew import FromMM as mm, VECTOR2I, EDA_ANGLE, DEGREES_T

FP = "/usr/share/kicad/footprints"
OX, OY = 100.0, 100.0          # board origin on the KiCad sheet
W, H = 50.0, 30.0

board = pcbnew.CreateEmptyBoard()
def P(x, y): return VECTOR2I(mm(OX + x), mm(OY + y))

nets = {}
def net(name):
    if name not in nets:
        n = pcbnew.NETINFO_ITEM(board, name); board.Add(n); nets[name] = n
    return nets[name]

def place(ref, val, lib, fpname, x, y, rot, pads):
    f = pcbnew.FootprintLoad(f"{FP}/{lib}.pretty", fpname)
    f.SetReference(ref); f.SetValue(val)
    f.SetPosition(P(x, y))
    f.SetOrientation(EDA_ANGLE(rot, DEGREES_T))
    for num, nn in pads.items():
        for p in f.Pads():
            if p.GetNumber() == str(num): p.SetNet(net(nn))
    board.Add(f); return f

# ---- parts -------------------------------------------------------------
J1 = place("J1", "VIN / GND", "TerminalBlock_Phoenix", "TerminalBlock_Phoenix_MKDS-1,5-2-5.08_1x02_P5.08mm_Horizontal", 5, 13, 270, {1: "VIN", 2: "GND"})
U2 = place("U2", "L78L05_SOT-89", "Package_TO_SOT_SMD", "SOT-89-3", 14, 8, 0, {1: "+5V", 2: "GND", 3: "VINP"})
U1 = place("U1", "LM393", "Package_SO", "SOIC-8_3.9x4.9mm_P1.27mm", 30, 15, 0,
           {1: "OUT10", 2: "DIV10", 3: "VREF", 4: "GND", 5: "VREF", 6: "DIV20", 7: "OUT20", 8: "+5V"})
place("D3", "SS14", "Diode_SMD", "D_SMA", 8, 5, 270, {1: "VINP", 2: "VIN"})  # reverse-polarity protection for U2
def R(ref, val, x, y, rot, a, b): return place(ref, val, "Resistor_SMD", "R_0603_1608Metric", x, y, rot, {1: a, 2: b})
def C(ref, val, x, y, rot, a, b): return place(ref, val, "Capacitor_SMD", "C_0603_1608Metric", x, y, rot, {1: a, 2: b})
C("C1", "1u", 14, 13, 0, "VIN", "GND")
C("C2", "1u", 19.5, 5, 0, "+5V", "GND")
R("R2", "10k",   20, 19, 90, "DIV10", "GND")
R("R1", "90.9k", 20, 22, 90, "VIN", "DIV10")
R("R5", "40.2k", 24, 19, 90, "VREF", "+5V")
R("R6", "10k",   24, 22, 90, "GND", "VREF")
R("R4", "10k",   35, 19, 90, "DIV20", "GND")
R("R3", "191k",  35, 22, 90, "VIN", "DIV20")
R("R7", "1k",    36, 5, 0, "+5V", "LA1")
R("R8", "1k",    36, 9, 0, "+5V", "LA2")
def L(ref, x, y, a, k): return place(ref, "LED", "LED_SMD", "LED_0603_1608Metric", x, y, 180, {1: k, 2: a})
L("D1", 42, 5, "LA1", "OUT10")
L("D2", 42, 9, "LA2", "OUT20")

if "--dump" in sys.argv:
    for f in board.GetFootprints():
        for p in f.Pads():
            pos = p.GetPosition()
            print(f.GetReference(), p.GetNumber(), p.GetNetname(),
                  round(pcbnew.ToMM(pos.x) - OX, 3), round(pcbnew.ToMM(pos.y) - OY, 3))
    sys.exit()

# ---- routing -----------------------------------------------------------
LAY = {"F": pcbnew.F_Cu, "B": pcbnew.B_Cu}
def trk(netname, pts, w=0.25, layer="F"):
    for a, b in zip(pts, pts[1:]):
        t = pcbnew.PCB_TRACK(board)
        t.SetStart(P(*a)); t.SetEnd(P(*b)); t.SetWidth(mm(w))
        t.SetLayer(LAY[layer]); t.SetNet(net(netname)); board.Add(t)
def via(netname, x, y, dia=0.8, drill=0.4):
    v = pcbnew.PCB_VIA(board)
    v.SetPosition(P(x, y)); v.SetWidth(mm(dia)); v.SetDrill(mm(drill))
    v.SetViaType(pcbnew.VIATYPE_THROUGH); v.SetNet(net(netname)); board.Add(v)

# VIN
trk("VIN", [(5,13),(10,13)], 0.5)
trk("VIN", [(8,13),(8,7)], 0.5)
trk("VINP", [(8,3),(10.9,3),(10.9,9.5),(12.05,9.5)], 0.3)
trk("VIN", [(10,13),(10,26),(35,26)], 0.5)
trk("VIN", [(10,13),(13.225,13)], 0.5)
trk("VIN", [(20,22.825),(20,26)], 0.5)
trk("VIN", [(35,22.825),(35,26)], 0.5)
# +5V
trk("+5V", [(12.05,6.5),(34,6.5)], 0.5)
trk("+5V", [(18.725,6.5),(18.725,5)], 0.5)
trk("+5V", [(34,5),(34,13.095),(32.475,13.095)], 0.5)
trk("+5V", [(34,5),(35.175,5)], 0.5)
trk("+5V", [(34,9),(35.175,9)], 0.5)
via("+5V", 24, 6.5); via("+5V", 24, 17)
trk("+5V", [(24,18.175),(24,17)])
trk("+5V", [(24,6.5),(24,17)], 0.5, "B")
# GND stubs + vias (B.Cu pour)
for (px,py,vx,vy) in [(14.775,13,14.775,14.5),(12.138,8,13.6,8),(20.275,5,20.275,3.5),
                      (20,18.175,20,17),(24,22.825,24,24),(35,18.175,35,17.2),(27.525,16.905,26.3,16.905)]:
    trk("GND", [(px,py),(vx,vy)]); via("GND", vx, vy)
# dividers
trk("DIV10", [(20,19.825),(20,21.175)])
trk("DIV10", [(20,19.825),(21.5,19.825),(21.5,14.365),(27.525,14.365)])
trk("VREF", [(24,19.825),(24,21.175)])
trk("VREF", [(24,19.825),(25,19.825),(25,15.635),(27.525,15.635)])
via("VREF", 26.2, 15.635)
trk("VREF", [(26.2,15.635),(33.8,15.635),(33.8,16.905)], 0.25, "B")
trk("VREF", [(32.475,16.905),(33.8,16.905)]); via("VREF", 33.8, 16.905)
trk("DIV20", [(35,19.825),(35,21.175)])
trk("DIV20", [(35,19.825),(36.2,19.825),(36.2,15.635),(32.475,15.635)])
# LEDs
trk("LA1", [(36.825,5),(41.213,5)]); trk("LA2", [(36.825,9),(41.213,9)])
trk("OUT20", [(32.475,14.365),(44,14.365),(44,9),(42.787,9)])
trk("OUT10", [(27.525,13.095),(26.2,13.095)]); via("OUT10", 26.2, 13.095)
trk("OUT10", [(26.2,13.095),(26.2,11.5),(44.3,11.5),(44.3,5)], 0.25, "B")
via("OUT10", 44.3, 5); trk("OUT10", [(44.3,5),(42.787,5)])

# ---- outline, silk, zone ----------------------------------------------
def line(a, b, layer, w=0.1):
    s = pcbnew.PCB_SHAPE(board); s.SetShape(pcbnew.SHAPE_T_SEGMENT)
    s.SetStart(P(*a)); s.SetEnd(P(*b)); s.SetLayer(layer); s.SetWidth(mm(w)); board.Add(s)
c = [(0,0),(W,0),(W,H),(0,H),(0,0)]
for a, b in zip(c, c[1:]): line(a, b, pcbnew.Edge_Cuts)
def text(s, x, y, size=1.0):
    t = pcbnew.PCB_TEXT(board); t.SetText(s); t.SetPosition(P(x, y))
    t.SetLayer(pcbnew.F_SilkS); t.SetTextSize(VECTOR2I(mm(size), mm(size))); t.SetTextThickness(mm(0.15)); board.Add(t)
text("10V", 47, 5); text("20V", 47, 9)
text("VIN", 5, 9.5, 0.8); text("GND", 5, 22.5, 0.8)
text("Voltage Level Indicator 10V/20V", 25, 28.5, 0.8)

z = pcbnew.ZONE(board)
z.SetLayer(pcbnew.B_Cu); z.SetNet(net("GND"))
ol = z.Outline(); ol.NewOutline()
for x, y in [(0.3,0.3),(W-0.3,0.3),(W-0.3,H-0.3),(0.3,H-0.3)]: ol.Append(mm(OX+x), mm(OY+y))
z.SetMinThickness(mm(0.2)); z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
board.Add(z)

out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "voltage_indicator.kicad_pcb")
board.Save(out); print("wrote", out)

# Zone fill crashes inside the generating process, so fill in a fresh load.
b2 = pcbnew.LoadBoard(out); b2.BuildConnectivity()
pcbnew.ZONE_FILLER(b2).Fill(b2.Zones()); pcbnew.SaveBoard(out, b2)
print("zones filled")
