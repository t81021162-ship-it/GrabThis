#!/usr/bin/python3
"""ESP32-S3 USB-C dev board generator.  Run: /usr/bin/python3 gen_board.py
Places parts, auto-routes on 2 layers, adds a GND pour, writes esp32s3_usbc_devboard.kicad_pcb"""
import os, sys
import pcbnew
from pcbnew import FromMM as mm, VECTOR2I, EDA_ANGLE, DEGREES_T
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import router as RT

FP = "/usr/share/kicad/footprints"
OX, OY = 100.0, 100.0
W, H = 34.0, 44.0
board = pcbnew.CreateEmptyBoard()
ds = board.GetDesignSettings()
ds.m_MinClearance = mm(0.15); ds.m_TrackMinWidth = mm(0.15); ds.m_ViasMinSize = mm(0.5); ds.m_MinThroughDrill = mm(0.2)
ds.m_CopperEdgeClearance = mm(0.3)
ds.m_NetSettings.m_DefaultNetClass.SetClearance(mm(0.15))
ds.m_NetSettings.m_DefaultNetClass.SetTrackWidth(mm(0.3))
def P(x, y): return VECTOR2I(mm(OX + x), mm(OY + y))
nets = {}
def net(n):
    if n not in nets:
        it = pcbnew.NETINFO_ITEM(board, n); board.Add(it); nets[n] = it
    return nets[n]

def place(ref, val, lib, name, x, y, rot, padnets, flip=False):
    f = pcbnew.FootprintLoad(f"{FP}/{lib}.pretty", name)
    f.SetReference(ref); f.SetValue(val); f.SetPosition(P(x, y))
    f.SetOrientation(EDA_ANGLE(rot, DEGREES_T))
    for p in f.Pads():
        if p.GetNumber() in padnets: p.SetNet(net(padnets[p.GetNumber()]))
    board.Add(f)
    if flip: f.Flip(P(x, y), False)
    return f
def two(ref, val, kind, x, y, rot, a, b, flip=False):
    lib, nm = {"R": ("Resistor_SMD", "R_0603_1608Metric"), "C": ("Capacitor_SMD", "C_0603_1608Metric"),
               "C8": ("Capacitor_SMD", "C_0805_2012Metric"), "D": ("LED_SMD", "LED_0603_1608Metric")}[kind]
    return place(ref, val, lib, nm, x, y, rot, {"1": a, "2": b}, flip)

# ---------------- parts ----------------
mod = {"1": "GND", "2": "3V3", "3": "EN", "4": "IO4", "6": "IO6", "8": "IO15", "10": "IO17", "12": "IO8",
       "13": "USB_DN", "14": "USB_DP", "15": "IO3", "17": "IO9", "19": "IO11",
       "27": "IO0", "40": "GND", "41": "GND"}
M = place("U2", "ESP32-S3-WROOM-1", "RF_Module", "ESP32-S3-WROOM-1", 13.75, 11, 90, mod)
usb = {"A1": "GND", "B12": "GND", "A12": "GND", "B1": "GND", "A4": "VBUS", "B9": "VBUS", "A9": "VBUS", "B4": "VBUS",
       "A5": "CC1", "B5": "CC2", "A6": "USB_DP", "B6": "USB_DP", "A7": "USB_DN", "B7": "USB_DN", "S1": "GND"}
place("J1", "USB-C", "Connector_USB", "USB_C_Receptacle_GCT_USB4085", 22.45, 35.5, 0, usb)
place("U1", "AP2112K-3.3", "Package_TO_SOT_SMD", "SOT-23-5", 14, 36, 0, {"1": "VBUS", "2": "GND", "3": "VBUS", "5": "3V3"})
two("C1", "10u", "C8", 10, 37.5, 90, "VBUS", "GND")
two("C2", "10u", "C8", 20.6, 28.5, 0, "3V3", "GND")
two("C3", "100n", "C", 20.6, 26.5, 0, "3V3", "GND")
two("R1", "5.1k", "R", 22.4, 31.5, 90, "CC1", "GND")
two("R2", "5.1k", "R", 26.7, 41.0, 90, "CC2", "GND", flip=True)
two("R3", "10k", "R", 8.2, 27.0, 90, "3V3", "EN")
two("C4", "1u", "C", 8.2, 30.0, 90, "EN", "GND")
place("SW1", "EN", "Button_Switch_SMD", "SW_SPST_TL3342", 14.5, 30.2, 0, {"1": "EN", "2": "GND"})
place("SW2", "BOOT", "Button_Switch_SMD", "SW_SPST_TL3342", 30.5, 4.6, 90, {"1": "IO0", "2": "GND"})
two("R4", "1k", "R", 11.5, 41.0, 0, "3V3", "LEDA")
two("D1", "PWR", "D", 15.0, 41.0, 0, "GND", "LEDA")
def header(ref, n, x, y, rot, names):
    return place(ref, f"{n}pin", "Connector_PinHeader_2.54mm", f"PinHeader_1x{n:02d}_P2.54mm_Vertical", x, y, rot,
                 {str(i + 1): nm for i, nm in enumerate(names)})
header("J2", 6, 9.76, 23.5, 90, ["3V3", "IO4", "IO6", "IO15", "IO17", "IO8"])
header("J3", 3, 31.0, 12.91, 0, ["IO11", "IO9", "IO3"])
header("J4", 3, 3.0, 37.0, 0, ["VBUS", "GND", "3V3"])

# -------------- outline / keepout ---------------
def seg_shape(a, b, layer, w=0.1):
    s = pcbnew.PCB_SHAPE(board); s.SetShape(pcbnew.SHAPE_T_SEGMENT)
    s.SetStart(P(*a)); s.SetEnd(P(*b)); s.SetLayer(layer); s.SetWidth(mm(w)); board.Add(s)
c = [(0, 0), (W, 0), (W, H), (0, H), (0, 0)]
for a, b in zip(c, c[1:]): seg_shape(a, b, pcbnew.Edge_Cuts)

if "--dump" in sys.argv:
    for f in board.GetFootprints():
        for p in f.Pads():
            print(f.GetReference(), p.GetNumber(), p.GetNetname(), round(pcbnew.ToMM(p.GetPosition().x) - OX, 2), round(pcbnew.ToMM(p.GetPosition().y) - OY, 2))
    sys.exit()

# -------------- routing ---------------
R = RT.Router(board, OX, OY, W, H)
R.add_pads()
R.keepout(0, 0, 7.3, 35.3)     # module's own antenna keep-out extends to x<7, y<35
for l in range(2): R.multi[l][:] |= (R.own[l] == -1)

def fixed(name, layer, a, b, w):
    t = pcbnew.PCB_TRACK(board); t.SetStart(P(*a)); t.SetEnd(P(*b)); t.SetWidth(mm(w))
    t.SetLayer((pcbnew.F_Cu, pcbnew.B_Cu)[layer]); t.SetNetCode(net(name).GetNetCode()); board.Add(t)
    n = int(max(abs(b[0] - a[0]), abs(b[1] - a[1])) / R.res) + 1
    path = []
    for k in range(n + 1):
        x = a[0] + (b[0] - a[0]) * k / n; y = a[1] + (b[1] - a[1]) * k / n
        i, j = R.cell(x, y); path.append((layer, i, j))
    R.commit(R.nid(name), name, path)
    R.copper[name].difference_update(path)
    R.ties.append((name, a, set(path)))
# connector row-B ties (pads are too tight for the grid router)
fixed("USB_DP", 0, (25.0, 35.5), (25.85, 36.85), 0.25)
fixed("USB_DN", 1, (25.85, 35.5), (25.0, 36.85), 0.25)
fixed("VBUS", 0, (23.3, 35.5), (23.3, 36.85), 0.3)
fixed("VBUS", 0, (27.55, 35.5), (27.55, 36.85), 0.3)
fixed("GND", 0, (22.45, 35.5), (22.45, 36.85), 0.3)
fixed("GND", 0, (28.4, 35.5), (28.4, 36.85), 0.3)
bpads = [(25.85, 36.85), (25.0, 36.85), (23.3, 36.85), (27.55, 36.85)]
for nm in ("USB_DP", "USB_DN", "VBUS"):
    R.pads[nm] = [p for p in R.pads[nm] if not any(abs(p[5] - bx) < 0.05 and abs(p[6] - by) < 0.05 for bx, by in bpads)]
RT.gnd_vias(R)
power = ["VBUS", "3V3"]
sig = [n for n in R.pads if n not in ("GND", "VBUS", "3V3")]
def hpwl(n):
    ps = R.pads[n]; xs = [p[5] for p in ps]; ys = [p[6] for p in ps]; return (max(xs) - min(xs)) + (max(ys) - min(ys))
order = power + sorted(sig, key=hpwl)
failed = RT.route_all(R, order)
print("failed:", failed)

# -------------- silk, zone ---------------
def text(s, x, y, size=0.8, layer=pcbnew.F_SilkS):
    t = pcbnew.PCB_TEXT(board); t.SetText(s); t.SetPosition(P(x, y)); t.SetLayer(layer)
    t.SetTextSize(VECTOR2I(mm(size), mm(size))); t.SetTextThickness(mm(0.15)); board.Add(t)
text("ESP32-S3 DevKit", 10.5, 42.8, 0.8)
for i, nm in enumerate(["3V3", "IO4", "IO6", "IO15", "IO17", "IO8"]): pass

ko = pcbnew.ZONE(board)
ko.SetIsRuleArea(True); ko.SetDoNotAllowCopperPour(True); ko.SetDoNotAllowTracks(True); ko.SetDoNotAllowVias(True)
ko.SetDoNotAllowPads(False); ko.SetDoNotAllowFootprints(False)
_ls = pcbnew.LSET(pcbnew.F_Cu); _ls.AddLayer(pcbnew.B_Cu); ko.SetLayerSet(_ls); ol = ko.Outline(); ol.NewOutline()
for x, y in [(0, 0), (7.3, 0), (7.3, 35.3), (0, 35.3)]: ol.Append(mm(OX + x), mm(OY + y))
board.Add(ko)
z = pcbnew.ZONE(board); z.SetLayer(pcbnew.B_Cu); z.SetNet(net("GND"))
ol = z.Outline(); ol.NewOutline()
for x, y in [(0.2, 0.2), (W - 0.2, 0.2), (W - 0.2, H - 0.2), (0.2, H - 0.2)]: ol.Append(mm(OX + x), mm(OY + y))
z.SetMinThickness(mm(0.2)); z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
board.Add(z)

out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "esp32s3_usbc_devboard.kicad_pcb")
board.Save(out)
b2 = pcbnew.LoadBoard(out); b2.BuildConnectivity()
pcbnew.ZONE_FILLER(b2).Fill(b2.Zones()); pcbnew.SaveBoard(out, b2)
print("wrote", out)
