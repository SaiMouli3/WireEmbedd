"""Measurable hardware requirements: parsed from issue and specification text, judged against a design's evidence,
and compared with the requirements a design was generated for, so a changed requirement marks that result stale.

Pure functions only (no database, no I/O): atlassian.py stores and serves what these return.

A requirement: {id, kind, text, source, limit?, axis?}. Ids are stable per kind ('max_width', 'usb_access', ...) so that
changing a limit is a change of that requirement, not a removal and an addition. Lines that read like requirements but
match no measurable kind become 'manual' items (id from their text) that a person signs off.
"""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any

AXES = {"width": 0, "length": 1, "depth": 1, "height": 2, "thickness": 2}
NUM = r"(\d+(?:[.,]\d+)?)"
# "Maximum enclosure width: 65 mm", "max width 65mm", "width ≤ 65 mm", "enclosure width must not exceed 65 mm",
# "width must be at most 65 mm", "width under 65 mm"
_MAX_DIM = [
    re.compile(rf"\bmax(?:imum|\.)?\s+(?:enclosure\s+|case\s+|device\s+|overall\s+)?(?P<a>width|length|depth|height|thickness)\b[^0-9\n]{{0,20}}(?P<n>{NUM})\s*mm", re.I),
    re.compile(rf"\b(?:enclosure\s+|case\s+|device\s+|overall\s+)?(?P<a>width|length|depth|height|thickness)\b\s*(?:≤|<=|<|of\s+at\s+most|at\s+most|must\s+not\s+exceed|must\s+be\s+(?:at\s+most|under|below|less\s+than)|under|below|no\s+more\s+than)\s*(?P<n>{NUM})\s*mm", re.I),
    # "must be under 60 mm wide", "no more than 20 mm thick"
    re.compile(rf"(?:≤|<=|<|at\s+most|under|below|less\s+than|no\s+more\s+than)\s*(?P<n>{NUM})\s*mm\s+(?P<a>wide|long|deep|tall|high|thick)\b", re.I),
]
_ADJ = {"wide": "width", "long": "length", "deep": "length", "tall": "height", "high": "height", "thick": "height"}
_USB = re.compile(r"\busb(?:[- ]?c)?\b[^.\n]{0,40}\b(?:accessible|reachable|exposed|open|access)\b|\baccess(?:ible)?\b[^.\n]{0,30}\busb", re.I)
_FIRMWARE = re.compile(r"\bfirmware\b[^.\n]{0,40}\bcompil|\bcompil\w*\b[^.\n]{0,30}\bfirmware\b", re.I)
_HW_TEST = re.compile(r"\btested\s+on\s+(?:real\s+|physical\s+)?hardware\b|\b(?:physical|hardware)\s+(?:test|verification|validation)\b", re.I)
_REQ_LINE = re.compile(r"\b(must|shall|should|is\s+required|are\s+required)\b", re.I)
_BULLET = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s+")

KIND_LABEL = {
    "max_dim": "Maximum {axis}: {limit:g} mm",
    "usb_access": "USB connector accessible",
    "firmware": "Firmware compiles",
    "hw_test": "Tested on physical hardware",
}


def _num(s: str) -> float:
    return float(s.replace(",", "."))


def parse(text: str, source: str = "issue") -> list[dict[str, Any]]:
    """Every requirement in this text, in order of first appearance; a later statement of the same kind wins."""
    found: dict[str, dict[str, Any]] = {}
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        hit = False
        for rx in _MAX_DIM:
            for m in rx.finditer(line):
                axis = m.group("a").lower()
                axis = _ADJ.get(axis, axis)
                axis = "length" if axis == "depth" else "height" if axis == "thickness" else axis
                found[f"max_{axis}"] = {"id": f"max_{axis}", "kind": "max_dim", "axis": axis, "limit": _num(m.group("n")),
                                        "text": line[:300], "source": source}
                hit = True
        for rid, rx in (("usb_access", _USB), ("firmware", _FIRMWARE), ("hw_test", _HW_TEST)):
            if rx.search(line):
                found[rid] = {"id": rid, "kind": rid, "text": line[:300], "source": source}
                hit = True
        if not hit and _REQ_LINE.search(line) and (_BULLET.match(raw) or len(line) < 160):
            body = _BULLET.sub("", line).strip()
            if len(body) >= 8 and not body.endswith(":"):
                rid = "m_" + hashlib.sha1(body.lower().encode()).hexdigest()[:8]
                found[rid] = {"id": rid, "kind": "manual", "text": body[:300], "source": source}
    return list(found.values())


def merge(*lists: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Requirements from several sources (specification first, then the issue): a later source overrides the same id."""
    out: dict[str, dict[str, Any]] = {}
    for reqs in lists:
        for r in reqs:
            out[r["id"]] = r
    return list(out.values())


def label(r: dict[str, Any]) -> str:
    if r["kind"] == "max_dim":
        return KIND_LABEL["max_dim"].format(axis=r["axis"], limit=r["limit"])
    return KIND_LABEL.get(r["kind"]) or r["text"]


def fingerprint(r: dict[str, Any]) -> str:
    """What the requirement asks, not how it is worded: rewording a line keeps a result, changing a limit does not."""
    key = {k: r.get(k) for k in ("kind", "axis", "limit")} if r["kind"] != "manual" else {"text": r["text"].lower()}
    return hashlib.sha1(json.dumps(key, sort_keys=True).encode()).hexdigest()[:12]


def snapshot(reqs: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {r["id"]: {"fp": fingerprint(r), "label": label(r)} for r in reqs}


def changes(basis: dict[str, dict[str, Any]] | None, reqs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """How the requirements moved since the design was generated: added, changed (with the old wording) and removed."""
    if basis is None:
        return []
    out: list[dict[str, Any]] = []
    now = {r["id"]: r for r in reqs}
    for rid, r in now.items():
        was = basis.get(rid)
        if was is None:
            out.append({"id": rid, "change": "added", "label": label(r)})
        elif was["fp"] != fingerprint(r):
            out.append({"id": rid, "change": "changed", "label": label(r), "was": was["label"]})
    for rid, was in basis.items():
        if rid not in now:
            out.append({"id": rid, "change": "removed", "label": was["label"]})
    return out


def evaluate(r: dict[str, Any], ev: dict[str, Any], verified: dict[str, Any] | None = None) -> dict[str, Any]:
    """One requirement against the design's evidence: {status: passed|failed|unknown|awaiting, detail}.

    ev: {enclosure_mm?: [x, y, z], board_mm?: [w, h], usb?: {present, edge, part}, firmware?: {checked, ok, errors},
         design_version?}. verified: a person's sign-off on this requirement for this design version."""
    k = r["kind"]
    if k == "max_dim":
        size, what = ev.get("enclosure_mm"), "enclosure"
        if not size and ev.get("board_mm"):
            size, what = list(ev["board_mm"]) + [None], "board (no enclosure yet)"
        v = size[AXES[r["axis"]]] if size and len(size) > AXES[r["axis"]] else None
        if v is None:
            return {"status": "unknown", "detail": f"No {r['axis']} measured yet"}
        v = round(float(v), 1)
        if v <= r["limit"]:
            return {"status": "passed", "detail": f"{v:g} mm {what} ≤ {r['limit']:g} mm", "value": v}
        return {"status": "failed", "detail": f"{v:g} mm {what} > {r['limit']:g} mm", "value": v}
    if k == "usb_access":
        u = ev.get("usb")
        if not u:
            return {"status": "unknown", "detail": "No design yet"}
        if not u.get("present"):
            return {"status": "failed", "detail": "The design has no USB connector"}
        if u.get("edge"):
            return {"status": "passed", "detail": f"{u['part']} sits on the {u['edge']} edge, reachable through the case wall"}
        return {"status": "failed", "detail": f"{u['part']} is not placed on a board edge"}
    if k == "firmware":
        fw = ev.get("firmware")
        if not fw or not fw.get("checked"):
            return {"status": "unknown", "detail": "Firmware not compiled yet"}
        if fw.get("ok"):
            return {"status": "passed", "detail": f"Compiled with {fw.get('tool') or 'the firmware checker'}, 0 errors"}
        return {"status": "failed", "detail": f"{fw.get('errors', 0)} compile error(s)" + (f": {fw['first']}" if fw.get("first") else "")}
    # hw_test and manual items: only a person can pass them, and only for the design version they looked at
    if verified and verified.get("design_version") == ev.get("design_version"):
        return {"status": "passed", "detail": f"Verified by {verified.get('by') or 'a reviewer'}" + (f": {verified['note']}" if verified.get("note") else "")}
    if verified:
        return {"status": "awaiting", "detail": f"Verified on design v{verified.get('design_version')}; the design changed since"}
    return {"status": "awaiting", "detail": "Awaiting human verification"}


def review(reqs: list[dict[str, Any]], ev: dict[str, Any], basis: dict[str, dict[str, Any]] | None,
           verified: dict[str, dict[str, Any]] | None = None) -> dict[str, Any]:
    """The review table and the design's standing: current (every requirement as it was generated for), stale (a
    requirement changed since: its row says what it was and how the current design fares now) or none (no design)."""
    moved = {c["id"]: c for c in changes(basis, reqs)}
    rows = []
    for r in reqs:
        res = evaluate(r, ev, (verified or {}).get(r["id"]))
        c = moved.get(r["id"])
        rows.append({"id": r["id"], "requirement": label(r), "source": r.get("source"), **res,
                     "stale": bool(c), **({"was": c.get("was"), "change": c["change"]} if c else {})})
    has_design = ev.get("design_version") is not None
    counts = {s: sum(1 for x in rows if x["status"] == s) for s in ("passed", "failed", "unknown", "awaiting")}
    return {
        "rows": rows,
        "removed": [c for c in moved.values() if c["change"] == "removed"],
        "state": "none" if not has_design else "stale" if moved else "current",
        "counts": counts,
        "attention": [x for x in rows if x["status"] != "passed" or x["stale"]],
    }


if __name__ == "__main__":
    spec = "Design a USB-C weather station with an OLED.\nMaximum enclosure width: 65 mm\n- USB connector must be accessible\n" \
           "- Firmware must compile\n- Must be tested on physical hardware\n- The case must survive a 1 m drop"
    rs = parse(spec)
    assert [r["id"] for r in rs][:4] == ["max_width", "usb_access", "firmware", "hw_test"], rs
    assert rs[0]["limit"] == 65 and rs[-1]["kind"] == "manual"
    ev = {"design_version": 2, "enclosure_mm": [62.0, 48.0, 22.0], "usb": {"present": True, "edge": "-y", "part": "J1 (USB-C)"},
          "firmware": {"checked": True, "ok": True, "tool": "zig c++"}}
    first = review(rs, ev, snapshot(rs))
    assert first["state"] == "current" and first["rows"][0]["status"] == "passed", first
    later = parse(spec.replace("65 mm", "55 mm"))
    second = review(later, ev, snapshot(rs))
    row = second["rows"][0]
    assert second["state"] == "stale" and row["stale"] and row["status"] == "failed" and row["was"] == "Maximum width: 65 mm", row
    assert [r["id"] for r in parse("Acceptance criteria\nRequirement Value\nMaximum enclosure width 65 mm")] == ["max_width"]
    assert [(r["id"], r["limit"]) for r in parse("The enclosure must be under 60 mm wide.\nMust be under 40 mm long.\nno more than 12 mm thick")] \
        == [("max_width", 60), ("max_length", 40), ("max_height", 12)]
    assert parse("width ≤ 40 mm")[0]["limit"] == 40 and parse("height must not exceed 25,5 mm")[0]["limit"] == 25.5
    print("reqs ok")
