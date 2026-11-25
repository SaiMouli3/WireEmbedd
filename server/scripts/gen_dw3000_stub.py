"""Build firmware_stubs/dw3000.h: the application-facing interface of the Makerfabs DW3000 Arduino library (declarations,
types and constant values only), read from the library's headers. Run with: python -I gen_dw3000_stub.py <src dir> <out>."""
import re
import sys
from pathlib import Path

src, out = Path(sys.argv[1]), Path(sys.argv[2])


def clean(name: str) -> str:
    t = (src / name).read_text(errors="ignore")
    t = re.sub(r"/\*.*?\*/", "", t, flags=re.S)
    t = re.sub(r"//[^\n]*", "", t)
    return t.replace("\\\n", " ")


def defines(text: str, keep=lambda n: True) -> list[str]:
    rows = []
    for m in re.finditer(r"^[ \t]*#define[ \t]+(\w+)(\([^)]*\))?([^\n]*)$", text, re.M):
        name, args, body = m.group(1), m.group(2) or "", m.group(3).strip()
        if name.startswith("_") or name.endswith("_H_") or name.endswith("_H") or not keep(name):
            continue
        rows.append(f"#define {name}{args} {body}".rstrip())
    return rows


def typedefs(text: str) -> list[str]:
    out_ = []
    for m in re.finditer(r"\btypedef\b[^;{]*(\{(?:[^{}]|\{[^{}]*\})*\})?[^;]*;", text):
        out_.append(" ".join(m.group(0).split()))
    return out_


def protos(text: str, pat: str) -> list[str]:
    body = re.sub(r"\{(?:[^{}]|\{[^{}]*\})*\}", ";", text)  # drop any inline bodies and struct bodies
    rows = []
    for m in re.finditer(r"(?:^|;|\n)\s*((?:extern\s+)?(?:const\s+)?[A-Za-z_][\w \t\*]*?\b(" + pat + r")\s*\([^;{}]*\))\s*;", body):
        decl = " ".join(m.group(1).split())
        if decl.startswith(("static", "return", "typedef", "#")) or "=" in decl.split("(")[0]:
            continue
        rows.append(decl + ";")
    return list(dict.fromkeys(rows))


api = clean("dw3000_device_api.h")
regs = clean("dw3000_regs.h")
vals = clean("dw3000_vals.h")
shared_def = clean("dw3000_shared_defines.h")
shared_fn = clean("dw3000_shared_functions.h")
port = clean("dw3000_port.h")
uart = clean("dw3000_uart.h")
types = clean("dw3000_types.h")

REG = re.compile(r"^(SYS_STATUS|SYS_STATUS_HI|RX_FINFO|TX_FCTRL|SYS_ENABLE_LO|SYS_ENABLE_HI|RX_TIME|TX_TIME|SYS_TIME|DEV_ID|CHAN_CTRL|SYS_CFG|"
                 r"RX_FWTO|DX_TIME|RX_TTCKI|RX_TTCKO|CIA_DIAG|STS_CFG|PANADR|SYS_STATE)_")
lines = [
    "// DW3000 (Qorvo/Decawave) Arduino library as ported by NConcepts for Makerfabs' ESP32 UWB DW3000 boards:",
    "// https://github.com/Makerfabs/Makerfabs-ESP32-UWB-DW3000 (Dw3000/src, library 0.1). Interface stub for the compile check:",
    "// the application-facing declarations, types and constant values of dw3000.h and what it includes; no implementation.",
    "// Sketches include it as #include \"dw3000.h\" (the library's examples) or <dw3000.h>.",
    "#pragma once",
    "#include <stdint.h>",
    "#include <stddef.h>",
    "#include <string.h>",
    "#include <stdio.h>",
    "#include <Arduino.h>",
    "",
    "// dw3000_board_config.h, the ESP32 branch (an nRF52 build takes 14/12/7)",
    "#ifndef DW3000_PIN_RST", "#define DW3000_PIN_RST 27", "#endif",
    "#ifndef DW3000_PIN_IRQ", "#define DW3000_PIN_IRQ 34", "#endif",
    "#ifndef DW3000_PIN_CS", "#define DW3000_PIN_CS 4", "#endif",
    "#define DEFAULT_IRQ DW3000_PIN_IRQ", "#define DEFAULT_RST DW3000_PIN_RST", "#define DEFAULT_SS DW3000_PIN_CS",
    "#ifndef FALSE", "#define FALSE 0", "#endif", "#ifndef TRUE", "#define TRUE 1", "#endif",
    "",
    "// dw3000_types.h",
    *typedefs(types),
    "",
    "// dw3000_device_api.h: constants",
    *defines(api, lambda n: not n.startswith("DECA_")),
    "",
    "// dw3000_device_api.h: types",
    *typedefs(api),
    "",
    "// dw3000_regs.h: register ids, offsets and bit masks",
    *defines(regs),
    "",
    "// dw3000_vals.h",
    *defines(vals),
    "",
    "// dw3000_shared_defines.h",
    *defines(shared_def),
    *typedefs(shared_def),
    "",
    "// dw3000_device_api.h: functions",
    *protos(api, r"dwt_\w+"),
    "",
    "// dw3000_port.h",
    *typedefs(port),
    *protos(port, r"spiBegin|spiSelect|Sleep|reset|softReset|idle|port_\w+|wakeup_device_with_io|enableClock|enableDebounceClock|"
                  r"writetospi|readfromspi|setBit|getBit"),
    "",
    "// dw3000_shared_functions.h",
    *protos(shared_fn, r"\w+"),
    "",
    "// dw3000_uart.h",
    *protos(uart, r"UART_\w+|test_run_info"),
    "",
    "// dw3000_config_options.h: the examples' error-counter indices and timing constants",
    *defines(clean("dw3000_config_options.h"), lambda n: not n.startswith("EXAMPLES_")),
    "// dw3000_config_options.cpp",
    "extern dwt_txconfig_t txconfig_options;",
    "extern dwt_txconfig_t txconfig_options_ch9;",
    "extern dwt_config_t config_options;",
    "extern char dist_str[16];",
    "",
]
out.write_text("\n".join(lines) + "\n")
print(out, len(lines), "lines")

mac = clean("dw3000_mac_802_15_4.h")
mac_lines = [
    "// dw3000_mac_802_15_4.h of the same library (802.15.4 MAC header helpers for its AES examples): interface stub.",
    "#pragma once",
    '#include "dw3000.h"',
    *defines(mac),
    *typedefs(mac),
    *protos(mac, r"\w+"),
]
(out.parent / "dw3000_mac_802_15_4.h").write_text("\n".join(mac_lines) + "\n")
print(out.parent / "dw3000_mac_802_15_4.h", len(mac_lines), "lines")
