"""UWB ranging with the Qorvo DWM3000 module: what a device needs from it, in one place.

A tag and an anchor are the same board: a XIAO ESP32 with a DWM3000 (fab-soldered, LCSC C5299931 'DWM3000TR13', or C3028890)
on its SPI bus. They measure the distance between them by two-way ranging over UWB (channel 5, 6.5 GHz); the tag tells a phone
over Bluetooth LE, so any Android phone reads it with no UWB of its own. Direct phone UWB (FiRa) is a different module and
stack (Qorvo DWM3001C with Qorvo's firmware) and is not this.

Facts (DWM3000 Data Sheet Rev B, May 2021, and the parts' EasyEDA footprint, which agree to 0.01 mm):
- 22.7 x 13.0 x 2.69 mm, 24 castellated pins. In the footprint's frame (rotation 0) the pads span y -6.15..6.775 and the
  ceramic antenna end y 6.775..16.55 (the 9.775 mm 'non-ground' area of the land pattern, Figure 14), x -6.5..6.5.
- Antenna keep-out (section 6.1, Figure 10): no copper and no metal on either side of the board, above or below, over the
  antenna end and d = 10 mm to each side of it ('d should ideally be 10 mm'). Here the module sits on a board edge with its
  antenna to the rim (the first scheme); WireEmbedd keeps every layer's copper out of that band and tells the case.
- VDD3V3 (pins 6, 7) 2.5-3.6 V; VDD1 (pin 5, the always-on supply) 1.62-3.6 V, tied to the same 3.3 V in Figure 11.
  Current from 3.3 V: 40 mA TX / 50 mA RX on channel 5, 45 / 55 mA on channel 9, 12-20 mA idle, 850 nA sleep.
- SPI slave, mode 0 here (SPIPOL/SPIPHA sampled on GPIO5/GPIO6 at power-up: leave them unconnected), up to 38 MHz; the
  library runs 2 MHz then 8 MHz. IRQ (GPIO8, pin 22) is active high, floats in sleep: 100 kOhm to GND (Figure 11).
  RSTn (pin 3) is open drain: pulled low to reset, otherwise left floating, never driven high. EXTON (pin 1) is an output.
  WAKEUP (pin 2) may be tied to GND when unused. Antenna delay is not calibrated at the factory (section 2.3).
- Library: the Makerfabs DW3000 Arduino library (NConcepts' port of Qorvo's API), #include "dw3000.h". spiBegin(irq, rst)
  calls SPI.begin() with no pins, so the module must be on the board's default SPI pins (a XIAO's SCK, MISO, MOSI);
  spiSelect(cs) then resets it (rst 0xFF: a soft reset, no RSTn wire needed). Ranging examples: ex_06a_ss_twr_initiator
  (the tag) and ex_06b_ss_twr_responder (the anchor), about 10 cm once the antenna delay is calibrated.
"""
from __future__ import annotations

import re
from typing import Any

LCSC = ("C5299931", "C3028890")
MPN = re.compile(r"^DWM3000", re.I)
NAME = "Qorvo DWM3000 UWB transceiver module"
BODY_MM = (13.0, 22.7, 2.69)
ANTENNA = (-6.5, 6.775, 6.5, 16.55)       # footprint frame, rotation 0: the antenna end (no copper under it)
KEEPOUT_D = 10.0                          # datasheet 6.1, Figure 10
KEEPOUT = (ANTENNA[0] - KEEPOUT_D, ANTENNA[1], ANTENNA[2] + KEEPOUT_D, ANTENNA[3])
EDGE_LEN = KEEPOUT[2] - KEEPOUT[0]        # 33 mm of its edge: nothing else on that stretch
PAD_CLEAR_MM = 0.25                       # the band starts this far past the top pads' copper (they end at 6.65, the land at 6.775)
CURRENT_MA = 55                           # channel 9 receive, the worst case from 3.3 V
SUPPLY_V = (2.5, 3.6)
IRQ_PULLDOWN_OHM = (47e3, 220e3)          # 100k recommended; anything that keeps the floating pin low without loading it

SUPPLY = re.compile(r"^VDD3V3(_\d+)?$", re.I)
AON = re.compile(r"^VDD1$", re.I)
GROUND = re.compile(r"^VSS(_\d+)?$|^GND(_\d+)?$", re.I)
SPI = {"SPICLK": "SCK", "SPIMISO": "MISO", "SPIMOSI": "MOSI"}
CS, IRQ, RST, EXTON, WAKEUP = "SPICSn", "GPIO8", "RSTn", "EXTON", "WAKEUP"
STRAP = ("GPIO5", "GPIO6")                # SPIPOL / SPIPHA at power-up


def is_uwb(node: dict[str, Any], part: dict[str, Any] | None) -> bool:
    """A DWM3000 chip node: by its LCSC code or the catalogue's part number."""
    if not isinstance(node, dict) or node.get("kind") != "chip":
        return False
    part = part or {}
    code = str(node.get("lcsc") or part.get("lcsc") or "").upper()
    return code in LCSC or bool(MPN.match(str(part.get("mpn") or "")))


def _turned(box: tuple[float, ...], x: float, y: float, rot: float) -> tuple[float, float, float, float]:
    from .device import _turned as turned

    return turned(box, x, y, rot)  # type: ignore[arg-type]


def centre_of(part: dict[str, Any] | None) -> tuple[float, float]:
    """Where the board puts the footprint's origin, in the catalogue's frame: tscircuit centres an EasyEDA footprint on its
    pads' bounding box (for the DWM3000 that is (0, -0.362) of the catalogue frame), so every local rect shifts by this."""
    pads = (part or {}).get("pads") or {}
    if not isinstance(pads, dict) or not pads:
        return 0.0, 0.0
    v = list(pads.values())
    xs = [p[0] - p[2] / 2 for p in v] + [p[0] + p[2] / 2 for p in v]
    ys = [p[1] - p[3] / 2 for p in v] + [p[1] + p[3] / 2 for p in v]
    return (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2


def keepout_local(part: dict[str, Any] | None) -> tuple[float, float, float, float]:
    """The antenna band in the frame the board places the footprint by: from past the top pads' copper (or the land
    pattern's ground line, whichever is further) to the antenna's end, d to each side."""
    pads = (part or {}).get("pads") or {}
    top = max((p[1] + p[3] / 2 for p in pads.values()), default=ANTENNA[1]) if isinstance(pads, dict) else ANTENNA[1]
    cx, cy = centre_of(part)
    y0 = max(ANTENNA[1], top + PAD_CLEAR_MM)
    return (KEEPOUT[0] - cx, y0 - cy, KEEPOUT[2] - cx, KEEPOUT[3] - cy)


def keepouts(doc: dict[str, Any], parts: dict[str, dict[str, Any]], W: float, H: float) -> list[dict[str, Any]]:
    """The antenna keep-out of every DWM3000 on the board as zones ({kind: 'keepout', layers: top and bottom, rect, of}),
    in the board frame (mm from its centre), where the edge layout (or the designer's place) puts the module; clipped to the
    board. A module that is neither on an edge nor placed has no spot yet and gets none (the rule says so)."""
    from .device import layout_edges, places

    edges = layout_edges(doc, parts, W, H)
    placed = places(doc)
    out = []
    for n in doc.get("nodes") or []:
        if not is_uwb(n, parts.get(n["id"])):
            continue
        p = edges.get(n["id"])
        if p:
            x, y, rot = p["pcbX"], p["pcbY"], float(p.get("pcbRotation") or 0)
        elif n["id"] in placed:
            q = placed[n["id"]]
            x, y, rot = q["x"], q["y"], float(q.get("rot") or 0)
        else:
            continue
        r = _turned(keepout_local(parts.get(n["id"])), x, y, rot)
        r = (max(r[0], -W / 2), max(r[1], -H / 2), min(r[2], W / 2), min(r[3], H / 2))
        if r[2] - r[0] >= 0.5 and r[3] - r[1] >= 0.5:
            out.append({"kind": "keepout", "layers": ["top", "bottom"], "rect": [round(v, 2) for v in r], "of": n["id"]})
    return out


def board_keepout(nid: str, rect_from_centre: list[float], W: float, H: float) -> dict[str, Any]:
    """The same band as board.json states keep-outs (C2: origin at the board's bottom-left, z from its bottom face): the case
    puts no metal there (screws, inserts) and the cell stays out of it."""
    r = rect_from_centre
    return {"id": f"{nid}_antenna", "rect": [round(r[0] + W / 2, 2), round(r[1] + H / 2, 2), round(r[2] + W / 2, 2), round(r[3] + H / 2, 2)],
            "z": [-20, 40], "rule": "no_metal", "src": "ds", "verify": [],
            "note": f"{nid} DWM3000 antenna: no metal above, below or within {KEEPOUT_D:g} mm of it (Qorvo DWM3000 data sheet 6.1)"}


def body_rect(part: dict[str, Any] | None, x: float, y: float, rot: float) -> tuple[float, float, float, float]:
    """The module's own outline on the board (13 x 22.7 mm, the data sheet's), around where the board put its footprint."""
    cx, cy = centre_of(part)
    return _turned((ANTENNA[0] - cx, ANTENNA[3] - BODY_MM[1] - cy, ANTENNA[2] - cx, ANTENNA[3] - cy), x, y, rot)


# ------------------------------------------------------------------ design rules
def rules(g: Any) -> list[dict[str, Any]]:
    """Findings for every DWM3000 in the graph `g` (device_rules._G), as device_rules reports them."""
    from .device_rules import ERROR, WARNING, _f

    out: list[dict[str, Any]] = []
    uwb = [nid for nid, n in g.nodes.items() if is_uwb(n, g.part(nid))]
    for nid in uwb:
        n = g.nodes[nid]
        what = f"{nid} ({NAME})"
        pins = {p["label"]: p["key"] for p in g.pins[nid]}

        def net_of(rx: re.Pattern[str]) -> list[int | None]:
            return [g.net(nid, p["key"]) for p in g.pins[nid] if rx.match(p["label"]) or rx.match(catalog_base(p["label"]))]

        def net_label(label: str) -> int | None:
            key = pins.get(label)
            return g.net(nid, key) if key else None

        # supply: both VDD3V3 pins and VDD1 on one 3.3 V rail
        for label, rx, why in (("VDD3V3", SUPPLY, "the radio's 3 V supply (pins 6 and 7)"), ("VDD1", AON, "its always-on supply (pin 5)")):
            nets = net_of(rx)
            if not nets or any(i is None for i in nets):
                out.append(_f(ERROR, "uwb_supply", nid, f"{what}: {label} is not wired: {why} needs 3.3 V",
                              f"Wire {nid}.{label} to V3V3 (both VDD3V3 pins and VDD1 on the module's 3.3 V, as Qorvo's Figure 11)."))
                continue
            for i in set(nets):
                v = g.volt(i)
                if g.gnd(i) or (v is not None and not (SUPPLY_V[0] <= v <= SUPPLY_V[1])):
                    out.append(_f(ERROR, "uwb_supply", nid, f"{what}: {label} is on {g.name(i)}" + (f" ({v:g} V)" if v is not None else "")
                                  + f": the module takes {SUPPLY_V[0]:g}-{SUPPLY_V[1]:g} V (3.6 V absolute)",
                                  f"Move {nid}.{label} to V3V3; never V5 or VBUS."))
        gnds = net_of(GROUND)
        if not gnds or all(i is None for i in gnds) or not any(i is not None and g.gnd(i) for i in gnds):
            out.append(_f(ERROR, "uwb_ground", nid, f"{what}: its VSS pins are not on GND", f"Wire {nid}.VSS to GND (all five VSS pads are one reference)."))
        # SPI: the library calls SPI.begin() with no pins, so the module's default SPI pins and nothing else
        mods = g.modules
        for label, mod_pin in SPI.items():
            i = net_label(label)
            if i is None:
                out.append(_f(ERROR, "uwb_spi", nid, f"{what}: {label} is not wired", f"Wire {nid}.{label} to the module's {mod_pin}."))
                continue
            on = [(m, p) for m, p in g.gpios(i)]
            if mods and not any(p == mod_pin for _, p in on):
                got = ", ".join(g.pin_txt(m, p) for m, p in on) or "no module pin"
                out.append(_f(ERROR, "uwb_spi", nid, f"{what}: {label} goes to {got}, but the DW3000 library starts the board's default SPI "
                              f"(SPI.begin() with no pins): it must be the module's {mod_pin}",
                              f"Wire {nid}.{label} to {mods[0]}.{mod_pin}."))
        i = net_label(CS)
        if i is None or not g.gpios(i):
            out.append(_f(ERROR, "uwb_cs", nid, f"{what}: SPICSn has no module GPIO", f"Wire {nid}.SPICSn to a free GPIO ({g.free(mods[0]) if mods else 'any'}) "
                          "and pass it to spiSelect()."))
        # IRQ: optional for the polling examples, but floating in sleep: a pull-down when it is used
        i = net_label(IRQ)
        if i is not None:
            if not g.gpios(i):
                out.append(_f(WARNING, "uwb_irq", nid, f"{what}: IRQ (GPIO8) is wired but reaches no module GPIO", f"Wire {nid}.GPIO8 to a free GPIO, or leave it unconnected."))
            pulls = [r for r, key in g.on[i] if g.nodes[r].get("kind") == "resistor" and (j := g.other(r, key)) is not None and g.gnd(j)]
            ok = [r for r in pulls if (ohm := _ohm(g.nodes[r].get("value"))) is not None and IRQ_PULLDOWN_OHM[0] <= ohm <= IRQ_PULLDOWN_OHM[1]]
            if not ok:
                out.append(_f(WARNING, "uwb_irq_pulldown", nid, f"{what}: IRQ (GPIO8) has no 100k pull-down to GND: it floats while the module sleeps and "
                              "fires spurious interrupts (Qorvo, Table 2)", f"Add a 100k resistor from the {g.name(i)} net to GND."))
        # RSTn is open drain: never on a rail
        i = net_label(RST)
        if i is not None and g.power(i):
            out.append(_f(ERROR, "uwb_reset", nid, f"{what}: RSTn is on {g.name(i)}: it is an open-drain output the module pulls low itself, and "
                          "must be left floating or driven only low", f"Take {nid}.RSTn off {g.name(i)}: wire it to a GPIO (the library pulls it low, "
                          "then releases it) or leave it unconnected (pass 0xFF: a soft reset)."))
        i = net_label(EXTON)
        if i is not None and g.power(i):
            out.append(_f(ERROR, "uwb_exton", nid, f"{what}: EXTON is on {g.name(i)}: it is an output (an external enable)", f"Leave {nid}.EXTON unconnected."))
        i = net_label(WAKEUP)
        if i is not None and g.rail(i):
            out.append(_f(WARNING, "uwb_wakeup", nid, f"{what}: WAKEUP is held on {g.name(i)}: the module can never sleep",
                          f"Tie {nid}.WAKEUP to GND, or to a GPIO that pulses it high to wake the module."))
        for label in STRAP:
            i = net_label(label)
            if i is not None and g.power(i):
                out.append(_f(ERROR, "uwb_spi_mode", nid, f"{what}: {label} is on {g.name(i)}: it sets the SPI mode at power-up "
                              f"({'SPIPOL' if label == 'GPIO5' else 'SPIPHA'}); the library expects mode 0", f"Leave {nid}.{label} unconnected."))
        # the antenna: at a board edge, facing out, with its keep-out
        if not n.get("edge") and not n.get("place"):
            out.append(_f(ERROR, "uwb_antenna_edge", nid, f"{what} has no edge: its antenna must sit at the board's rim with {KEEPOUT_D:g} mm of "
                          "copper-free board to each side (Qorvo 6.1), and a part placed anywhere else ends up with copper under it",
                          f'Give {nid} "edge": "+y" (or the edge the concept faces outward); the build turns its antenna to the rim and keeps '
                          "copper out of the band."))
        # nothing metal around it: a cell or a motor near the antenna detunes it
        metal = [m for m, a in g.nodes.items() if a.get("kind") == "accessory" and (g.acc(m).get("kind") == "battery" or a.get("accessory") == "vibration_coin")]
        if metal and n.get("edge"):
            out.append(_f(WARNING, "uwb_metal", nid, f"{what}: {', '.join(metal)} must not lie above or below the antenna (Qorvo: 'do not place "
                          "battery under antenna')", f"Keep {', '.join(metal)} at the far end of the case from {nid}'s {n['edge']} edge; the "
                          "case's keep-out names the band."))
    if len(uwb) > 1:
        out.append(_f(WARNING, "uwb_count", uwb[1], f"{len(uwb)} DWM3000 modules on one board: one board ranges with one; a tag and an anchor are two "
                      "boards of the same design", "Keep one DWM3000; build the board twice and pick the role in firmware."))
    return out


def catalog_base(label: str) -> str:
    from .catalog import base_label

    return base_label(label)


def _ohm(v: Any) -> float | None:
    from .device_rules import _ohms

    return _ohms(v)


# ------------------------------------------------------------------ the phone
# the tag's Bluetooth service: one characteristic, read and notify, the distance in centimetres as text ("--" with no anchor).
# Every UWB tag WireEmbedd designs uses these, so PHONE_PAGE reads any of them.
BLE_SERVICE = "6e400001-b5a3-f393-e0a9-e50e24dcca9e"
BLE_DISTANCE = "6e400003-b5a3-f393-e0a9-e50e24dcca9e"

PHONE_PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>UWB distance</title>
<style>
:root { color-scheme: light dark; --bg: #f6f7f9; --fg: #14171c; --muted: #5d6673; --accent: #0c66e4; }
@media (prefers-color-scheme: dark) { :root { --bg: #111418; --fg: #eef1f5; --muted: #9aa4b1; --accent: #579dff; } }
body { margin: 0; min-height: 100vh; display: grid; place-items: center; background: var(--bg); color: var(--fg);
       font: 16px/1.4 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; }
main { width: min(420px, 100% - 32px); text-align: center; }
#d { font-size: clamp(56px, 22vw, 120px); font-weight: 700; font-variant-numeric: tabular-nums; margin: 12px 0 4px; }
#s { color: var(--muted); min-height: 1.4em; }
button { margin-top: 24px; padding: 14px 22px; font: inherit; font-weight: 600; color: #fff; background: var(--accent);
         border: 0; border-radius: 10px; width: 100%; }
button:disabled { opacity: .5; }
</style></head>
<body><main>
<div id="s">Tap Connect and pick your UWB tag.</div>
<div id="d" aria-live="polite">--</div>
<div style="color:var(--muted)">distance to the anchor</div>
<button id="b">Connect</button>
</main>
<script>
const SERVICE = "__SERVICE__", DISTANCE = "__DISTANCE__";
const d = document.getElementById("d"), s = document.getElementById("s"), b = document.getElementById("b");
function show(v) {
  const cm = parseInt(new TextDecoder().decode(v), 10);
  d.textContent = isNaN(cm) ? "--" : (cm >= 100 ? (cm / 100).toFixed(2) + " m" : cm + " cm");
  s.textContent = isNaN(cm) ? "The tag hears no anchor." : "Live";
}
async function connect() {
  if (!navigator.bluetooth) { s.textContent = "This browser has no Web Bluetooth: open the page in Chrome on Android."; return; }
  b.disabled = true;
  try {
    const dev = await navigator.bluetooth.requestDevice({ filters: [{ services: [SERVICE] }] });
    dev.addEventListener("gattserverdisconnected", () => { s.textContent = "Disconnected."; b.disabled = false; });
    s.textContent = "Connecting to " + (dev.name || "the tag") + "...";
    const gatt = await dev.gatt.connect();
    const ch = await (await gatt.getPrimaryService(SERVICE)).getCharacteristic(DISTANCE);
    ch.addEventListener("characteristicvaluechanged", (e) => show(e.target.value));
    show(await ch.readValue());
    await ch.startNotifications();
  } catch (e) {
    s.textContent = e.name === "NotFoundError" ? "No tag chosen." : "Could not connect: " + e.message;
    b.disabled = false;
  }
}
b.addEventListener("click", connect);
</script>
</body></html>
""".replace("__SERVICE__", BLE_SERVICE).replace("__DISTANCE__", BLE_DISTANCE)


def has_uwb(doc: dict[str, Any]) -> bool:
    return any(isinstance(n, dict) and n.get("kind") == "chip" and str(n.get("lcsc") or "").upper() in LCSC for n in doc.get("nodes") or [])


# ------------------------------------------------------------------ what the designer is told
PROMPT = f"""
## UWB distance (DWM3000): read when asked for UWB, ultra-wideband, a precise distance or indoor position, an item finder
- Part: chip node {{"kind": "chip", "lcsc": "C5299931", "label": "DWM3000", "edge": "+y"}} ({NAME}, fab-soldered; C3028890 is the
  same module). Always on an edge: the build turns its antenna to the rim and keeps every layer's copper out of a band
  {EDGE_LEN:g} mm wide along that edge (antenna + {KEEPOUT_D:g} mm each side, Qorvo 6.1): no other edge part on that stretch, nothing
  placed there, and the cell or a motor never under it.
- MCU: XIAO ESP32-S3 (or C3), its USB-C on the opposite edge. Wiring (Qorvo Figure 11): VDD3V3 and VDD1 to V3V3 with 10uF + 100nF
  at the module; VSS to GND; SPICLK, SPIMISO, SPIMOSI to the module's SCK, MISO, MOSI exactly (the library calls SPI.begin() with no
  pins); SPICSn to a free GPIO; GPIO8 (IRQ) to a free GPIO with 100k to GND; RSTn to a free GPIO (open drain: never to a rail);
  EXTON, WAKEUP, GPIO0-7 unconnected. No strapping pins for these (S3: GPIO0, 3, 45, 46; on a XIAO S3 use D0, D1 and D3, not D2).
- A tag and an anchor are the same board built twice: the role is a firmware choice (a #define, or a button held at boot).
  Supply from 3.3 V: up to 55 mA receiving; on a LiPo, range a few times a second and sleep between (dwt_configuresleep).
- Firmware (Arduino, compile-checked against the real API): #include "dw3000.h" (Makerfabs DW3000 library) and <BLEDevice.h>,
  <BLEServer.h>, <BLE2902.h> (arduino-esp32). setup(): spiBegin(IRQ_PIN, RST_PIN); spiSelect(CS_PIN); delay(2);
  while (!dwt_checkidlerc()) {{}}; dwt_initialise(DWT_DW_INIT); dwt_configure(&config) (channel 5, DWT_PLEN_128, DWT_PAC8, codes 9/9,
  SFD 1, DWT_BR_6M8, DWT_PHRMODE_STD, DWT_PHRRATE_STD, 129 + 8 - 8, DWT_STS_MODE_OFF, DWT_STS_LEN_64, DWT_PDOA_M0);
  dwt_configuretxrf(&txconfig_options); dwt_setrxantennadelay(16385); dwt_settxantennadelay(16385);
  dwt_setlnapamode(DWT_LNA_ENABLE | DWT_PA_ENABLE). The tag is the initiator of single-sided two-way ranging (Qorvo
  ex_06a_ss_twr_initiator: poll, read the response's two timestamps with resp_msg_get_ts, correct with dwt_readclockoffset(),
  distance = tof * SPEED_OF_LIGHT), the anchor the responder (ex_06b: reply at a delayed time dwt_setdelayedtrxtime, timestamps
  set with resp_msg_set_ts). Average a few readings; drop a reply whose sequence number does not match.
- The phone: the tag is a BLE GATT server: BLEDevice::init("<name>"), service {BLE_SERVICE}, characteristic
  {BLE_DISTANCE} with PROPERTY_READ | PROPERTY_NOTIFY and a BLE2902 descriptor, its value the distance in centimetres as text
  (setValue(String(cm)), "--" with no anchor), notify after each range, advertise the service, restart advertising on
  disconnect. Exactly these UUIDs: WireEmbedd's phone page (Chrome on Android, /api/uwb/phone, also phone/ in the package)
  reads any tag that uses them; nRF Connect works too. The phone needs no UWB of its own. Say
  this plainly: a phone measuring UWB distance itself needs a FiRa module (Qorvo DWM3001C) and its own firmware, which this is not.
- Accuracy: about 10 cm after calibrating the antenna delay once (range at a known 1 m and adjust 16385 until it reads 1 m;
  Qorvo 2.3); line of sight ranges reach tens of metres, a wall or a body costs most of it. Put that in the summary.
"""
