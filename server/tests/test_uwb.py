"""UWB tag/anchor support (wireembedd/uwb.py): the DWM3000's design rules, its antenna keep-out on the board and in the
case, and the firmware stubs (dw3000.h, BLEDevice.h) the tag's and anchor's reference sketches compile against.

The part comes from the catalogue cache in fixtures/uwb/catalog (EasyEDA's C5299931 and the JLCPCB searches it needs),
so nothing here goes to the network; a cache miss fails loudly instead."""
from __future__ import annotations

import asyncio
import copy
import json
import shutil
from pathlib import Path

import httpx
import pytest

from wireembedd import catalog, db as dbmod, device, device_rules, firmware_check as fc, uwb
from wireembedd.config import settings

FIX = Path(__file__).parent / "fixtures" / "uwb"
DOC = {
    "schema": "fw.device/1", "title": "UWB tag", "board": {"holes": True},
    "nodes": [
        {"id": "U1", "kind": "module", "module": "113991114", "edge": "-y"},
        {"id": "U2", "kind": "chip", "lcsc": "C5299931", "label": "DWM3000", "edge": "+y"},
        {"id": "R1", "kind": "resistor", "value": "100k", "package": "0603"},
        {"id": "C1", "kind": "capacitor", "value": "10uF", "package": "0805"},
        {"id": "C2", "kind": "capacitor", "value": "100nF", "package": "0603"},
        {"id": "LED1", "kind": "led", "color": "green"},
        {"id": "R2", "kind": "resistor", "value": "1k", "package": "0603"},
    ],
    "nets": [
        {"name": "V3V3", "pins": ["U1.V3V3", "U2.VDD3V3", "U2.VDD1", "C1.1", "C2.1"]},
        {"name": "GND", "pins": ["U1.GND", "U2.VSS", "C1.2", "C2.2", "R1.2", "LED1.K"]},
        {"name": "UWB_SCK", "pins": ["U1.SCK", "U2.SPICLK"]},
        {"name": "UWB_MISO", "pins": ["U1.MISO", "U2.SPIMISO"]},
        {"name": "UWB_MOSI", "pins": ["U1.MOSI", "U2.SPIMOSI"]},
        {"name": "UWB_CS", "pins": ["U1.D1", "U2.SPICSn"]},
        {"name": "UWB_RST", "pins": ["U1.D0", "U2.RSTn"]},
        {"name": "UWB_IRQ", "pins": ["U1.D3", "U2.GPIO8", "R1.1"]},
        {"name": "LED", "pins": ["U1.RX", "R2.1"]},
        {"name": "LED_A", "pins": ["R2.2", "LED1.A"]},
    ],
}


@pytest.fixture
def offline(tmp_path, monkeypatch):
    monkeypatch.setattr(settings(), "data_dir", tmp_path)
    shutil.copytree(FIX / "catalog", tmp_path / "catalog")

    def refuse(request):
        raise AssertionError(f"network call in an offline test: {request.url}")

    monkeypatch.setattr(catalog, "_transport", httpx.MockTransport(refuse))

    class NoClient:
        def __init__(self, *a, **k):
            raise AssertionError("EasyEDA is not cached for this part")

    monkeypatch.setattr(catalog.httpx, "AsyncClient", NoClient)
    return tmp_path


def resolved(doc: dict) -> tuple[dict, dict]:
    doc, issues = device.normalize(doc)
    assert not issues
    parts, more = asyncio.run(device.resolve(doc))
    assert not more, more
    return doc, parts


def findings(doc: dict) -> dict[str, str]:
    d, parts = resolved(doc)
    return {f["code"]: f["severity"] for f in device_rules.check(d, parts)}


def edit(**changes) -> dict:
    """DOC with nets replaced by name ({'UWB_SCK': [...]}) or dropped (None), and node fields changed ({'U2': {...}})."""
    d = copy.deepcopy(DOC)
    for name, pins in changes.pop("nets", {}).items():
        d["nets"] = [n for n in d["nets"] if n["name"] != name] + ([{"name": name, "pins": pins}] if pins else [])
    for nid, fields in changes.pop("nodes", {}).items():
        node = next(n for n in d["nodes"] if n["id"] == nid)
        for k, v in fields.items():
            if v is None:
                node.pop(k, None)
            else:
                node[k] = v
    for extra in changes.pop("add", []):
        d["nodes"].append(extra)
    return d


def test_the_part_is_the_data_sheets(offline):
    _, parts = resolved(DOC)
    p = parts["U2"]
    assert uwb.is_uwb({"kind": "chip", "lcsc": "C5299931"}, p) and p["mpn"].startswith("DWM3000")
    labels = {q["num"]: q["name"] for q in p["pins"]}
    # Qorvo DWM3000 data sheet Rev B, Table 2
    assert (labels["1"], labels["3"], labels["5"], labels["6"], labels["17"], labels["20"], labels["22"]) == (
        "EXTON", "RSTn", "VDD1", "VDD3V3", "SPICSn", "SPICLK", "GPIO8")
    # the pads end where the land pattern's ground area does, the antenna beyond (Figure 14)
    top = max(v[1] + v[3] / 2 for v in p["pads"].values())
    assert abs(top - 6.65) < 0.01 and top < uwb.ANTENNA[1]


def test_a_correct_tag_has_no_findings(offline):
    d, parts = resolved(DOC)
    assert device_rules.check(d, parts) == []
    assert not [w for w in device.lint(d, parts) if w["code"] != "board_too_large"]


@pytest.mark.parametrize("changes, code, severity", [
    ({"nets": {"V3V3": ["U1.V3V3", "U2.VDD3V3", "C1.1", "C2.1"]}}, "uwb_supply", "error"),                 # VDD1 left out
    ({"nets": {"V3V3": ["U1.V3V3", "C1.1", "C2.1"], "V5": ["U1.V5", "U2.VDD3V3", "U2.VDD1"]}}, "uwb_supply", "error"),
    ({"nets": {"UWB_SCK": ["U1.SCL", "U2.SPICLK"]}}, "uwb_spi", "error"),                                   # not the default SPI
    ({"nets": {"UWB_CS": None}}, "uwb_cs", "error"),
    ({"nets": {"UWB_IRQ": ["U1.D3", "U2.GPIO8"], "GND": ["U1.GND", "U2.VSS", "C1.2", "C2.2", "LED1.K"]}}, "uwb_irq_pulldown", "warning"),
    ({"nets": {"UWB_RST": None, "V3V3": ["U1.V3V3", "U2.VDD3V3", "U2.VDD1", "C1.1", "C2.1", "U2.RSTn"]}}, "uwb_reset", "error"),
    ({"nets": {"GND": ["U1.GND", "U2.VSS", "C1.2", "C2.2", "R1.2", "LED1.K", "U2.GPIO6"]}}, "uwb_spi_mode", "error"),
    ({"nodes": {"U2": {"edge": None}}}, "uwb_antenna_edge", "error"),
    ({"add": [{"id": "BT1", "kind": "accessory", "accessory": "lipo_1s_500"}]}, "uwb_metal", "warning"),
])
def test_each_mistake_is_named(offline, changes, code, severity):
    got = findings(edit(**changes))
    assert got.get(code) == severity, got


def test_the_keepout_is_the_antenna_band_at_the_rim(offline):
    d, parts = resolved(DOC)
    W, H = 51.0, 55.0
    [z] = uwb.keepouts(d, parts, W, H)
    x0, y0, x1, y1 = z["rect"]
    assert z["layers"] == ["top", "bottom"] and z["of"] == "U2"
    assert round(x1 - x0, 2) == uwb.EDGE_LEN == 33.0      # antenna (13 mm) + 10 mm each side
    assert y1 == H / 2                                     # reaches the +y rim
    # it starts past the pads' copper (tscircuit centres the footprint on its pads: 0.362 mm from the catalogue frame)
    p = device.layout_edges(d, parts, W, H)["U2"]
    top = max(v[1] + v[3] / 2 for v in parts["U2"]["pads"].values()) - uwb.centre_of(parts["U2"])[1]
    assert abs(y0 - (p["pcbY"] + top + uwb.PAD_CLEAR_MM)) < 0.02
    # on the -x edge the band turns with it
    d2, parts2 = resolved(edit(nodes={"U2": {"edge": "-x"}}))
    [z2] = uwb.keepouts(d2, parts2, 60.0, 60.0)
    assert z2["rect"][0] == -30.0 and round(z2["rect"][3] - z2["rect"][1], 2) == 33.0


def test_the_edge_reserves_the_band_and_the_circuit_keeps_copper_out(offline):
    d, parts = resolved(DOC)
    assert device._along(d["nodes"][1], parts["U2"])[0] == uwb.EDGE_LEN
    W, H = device.estimate(d, parts)
    assert W >= uwb.EDGE_LEN + 2 * 7.5                     # the band fits between the corner holes
    tsx = device.compile(d, parts, (W, H))["source"]
    keep = [ln for ln in tsx.splitlines() if "<keepout" in ln]
    assert len(keep) == 1 and 'layers={["top", "bottom"]}' in keep[0] and "width={33}" in keep[0]


# ------------------------------------------------------------------ firmware
def _compiler_works() -> bool:
    r = asyncio.run(fc.check({"schema": "fw.device/1", "nodes": [{"id": "U1", "kind": "module", "module": "113991114"}], "nets": [], "board": {}},
                             {"t.ino": "void setup(){ undefined_call(); } void loop(){}"}, "arduino"))
    return any(e["code"] == "compile" for e in r["errors"])


needs_gxx = pytest.mark.skipif(not _compiler_works(), reason="no GNU-compatible g++ (set FW_GXX): the compile check cannot run here")


@needs_gxx
@pytest.mark.parametrize("sketch", ["uwb_tag.ino", "uwb_anchor.ino"])
def test_reference_firmware_compiles_on_the_tag_board(offline, sketch):
    d, _ = resolved(DOC)
    r = asyncio.run(fc.check(d, {sketch: (FIX / sketch).read_text()}, "arduino"))
    assert r["ok"] and r["errors"] == [], r["errors"]
    assert not [w for w in r["warnings"] if w["code"] in ("pin_unused", "library_unchecked")], r["warnings"]


@needs_gxx
def test_misused_uwb_and_ble_calls_fail_the_compile(offline):
    d, _ = resolved(DOC)
    bad = ('#include "dw3000.h"\n#include <BLEDevice.h>\nvoid setup(){ dwt_starttx(); }\n'
           'void loop(){ std::string v = BLEDevice::createServer()->createService("x")->createCharacteristic("y", 1)->getValue(); }\n')
    r = asyncio.run(fc.check(d, {"bad.ino": bad}, "arduino"))
    msgs = " ".join(e["msg"] for e in r["errors"] if e["code"] == "compile")
    assert "dwt_starttx" in msgs


@needs_gxx
def test_ble_is_esp32_only():
    doc = {"schema": "fw.device/1", "nodes": [{"id": "U1", "kind": "module", "module": "SC0918"}], "nets": [], "board": {}}
    r = asyncio.run(fc.check(doc, {"t.ino": "#include <BLEDevice.h>\nvoid setup(){ BLEDevice::init(\"x\"); } void loop(){}"}, "arduino"))
    assert any("arduino-esp32's BLE library" in e["msg"] for e in r["errors"])


# ------------------------------------------------------------------ the real board (PCB worker)
BUNDLE = Path(__file__).resolve().parents[2] / "packages" / "pcb" / "dist" / "pcb-worker.mjs"


@pytest.mark.skipif(not BUNDLE.exists(), reason="the PCB worker bundle is not built (packages/pcb: npm run bundle)")
def test_the_tag_builds_clean_with_no_copper_in_the_antenna_band(offline):
    from wireembedd import deviceapi, device_store, pcb, pcb_store

    async def run():
        await dbmod.close_db()
        db = await dbmod.get_db()
        t = dbmod.now()
        await db.insert("users", {"id": "u_uwb", "tier": "admin", "created_at": t})
        await db.insert("projects", {"id": "p_uwb", "user_id": "u_uwb", "title": "UWB tag", "pack": "device", "created_at": t, "updated_at": t})
        d, _ = device.normalize(DOC)
        parts, _ = await device.resolve(d)
        v = await device_store.save("p_uwb", d, author="agent", summary="uwb")
        try:
            res = await deviceapi.build_device("p_uwb", d, device_version=v)
        finally:
            await pcb.close()
        return d, parts, res

    d, parts, res = asyncio.run(run())
    assert res["drc_ok"], res.get("build", {}).get("errors")
    folder = pcb_store.artifact_path("p_uwb", res["pcb_version"], "board.json").parent
    cj = json.loads((folder / "circuit.json").read_text())
    W, H = res["size_mm"]
    [z] = uwb.keepouts(d, parts, W, H)
    r = z["rect"]
    inside = [pt for e in cj if e.get("type") == "pcb_trace" for pt in e.get("route", []) if r[0] <= pt["x"] <= r[2] and r[1] <= pt["y"] <= r[3]]
    inside += [e for e in cj if e.get("type") == "pcb_via" and r[0] <= e["x"] <= r[2] and r[1] <= e["y"] <= r[3]]
    assert inside == [] and any(e.get("type") == "pcb_trace" for e in cj)
    board = json.loads((folder / "board.json").read_text())
    u2 = next(c for c in board["components"] if c["id"] == "U2")
    assert u2["access"] == "none" and "plug" not in u2 and (u2["w"], u2["d"]) == (13.0, 22.7)   # no hole in the case wall
    [k] = [k for k in board["keepouts"] if k["id"] == "U2_antenna"]
    assert k["rule"] == "no_metal" and k["rect"][3] == H and round(k["rect"][2] - k["rect"][0], 2) == 33.0


# ------------------------------------------------------------------ the phone
def test_the_phone_page_reads_the_tags_service():
    tag = (FIX / "uwb_tag.ino").read_text()
    assert f'"{uwb.BLE_SERVICE}"' in tag and f'"{uwb.BLE_DISTANCE}"' in tag   # the reference tag speaks what the page reads
    page = uwb.PHONE_PAGE
    assert uwb.BLE_SERVICE in page and uwb.BLE_DISTANCE in page and "__SERVICE__" not in page
    assert "requestDevice" in page and "startNotifications" in page and "<script src" not in page
    assert uwb.BLE_SERVICE in uwb.PROMPT and uwb.BLE_DISTANCE in uwb.PROMPT


async def test_the_server_serves_the_phone_page():
    from wireembedd.app import app

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        r = await c.get("/api/uwb/phone")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html") and uwb.BLE_SERVICE in r.text
    assert "default-src 'none'" in r.headers["content-security-policy"]


def test_only_uwb_devices_get_the_phone_page():
    assert uwb.has_uwb(DOC) and not uwb.has_uwb({"nodes": [{"id": "U1", "kind": "module", "module": "113991114"}]})
