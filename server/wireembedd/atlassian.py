"""The bridge the Forge app (atlassian/) calls: a Jira issue linked to a WireEmbedd design, its requirements from the
issue and a Confluence specification, design generation, revision-aware validation, a Confluence report and the review
list Rovo reads.

Every call is a server-to-server POST from a Forge function with `Authorization: Bearer <FW_ATLASSIAN_SECRET>` and the
site's cloud id; each site gets one service user (tier FW_ATLASSIAN_TIER), and its links never reach another site's.
The preview image is the one GET a browser makes (a Jira panel's <Image>): a URL signed with the same secret that expires.

A design is judged against the requirements it was generated for (the snapshot stored with the job that made it):
when the issue or the specification changes a requirement later, that result is stale, and the table says what the
requirement was and how the current design fares against the new one (reqs.review).
"""
from __future__ import annotations

import hashlib
import hmac
import html
import json
import time
import weakref
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from . import reqs
from .config import settings
from .db import get_db, new_id, now

router = APIRouter()

SCHEMA = """
CREATE TABLE IF NOT EXISTS atl_links (
  cloud_id TEXT NOT NULL, issue_key TEXT NOT NULL, project_id TEXT, title TEXT NOT NULL DEFAULT '',
  issue_text TEXT NOT NULL DEFAULT '', spec TEXT NOT NULL DEFAULT '{}', reqs TEXT NOT NULL DEFAULT '[]',
  verified TEXT NOT NULL DEFAULT '{}', reports TEXT NOT NULL DEFAULT '[]', updated_at REAL NOT NULL,
  PRIMARY KEY (cloud_id, issue_key)
);
CREATE TABLE IF NOT EXISTS atl_jobs (
  job_id TEXT PRIMARY KEY, cloud_id TEXT NOT NULL, issue_key TEXT NOT NULL, snapshot TEXT NOT NULL, revision INTEGER NOT NULL,
  created_at REAL NOT NULL
);
"""
JSON_FIELDS = ("spec", "reqs", "verified", "reports", "snapshot")
PREVIEW_TTL_S = 6 * 3600
REPORT_IMAGE_TTL_S = 90 * 86400
_ready: weakref.WeakSet = weakref.WeakSet()


async def _db():
    db = await get_db()
    if db not in _ready:
        assert db.conn
        await db.conn.executescript(SCHEMA)
        await db.conn.commit()
        _ready.add(db)
    return db


def _load(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if row:
        for k in JSON_FIELDS:
            if isinstance(row.get(k), str):
                row[k] = json.loads(row[k])
    return row


# ------------------------------------------------------------------ auth
def _secret() -> str:
    s = settings().atlassian_secret
    if not s:
        raise HTTPException(503, "the Atlassian integration is not configured (FW_ATLASSIAN_SECRET)")
    return s


async def forge_caller(request: Request) -> None:
    got = request.headers.get("authorization", "")
    if not hmac.compare_digest(got.encode(), f"Bearer {_secret()}".encode()):
        raise HTTPException(401, "bad integration token")


async def site_user(cloud_id: str) -> dict[str, Any]:
    """The service user of this Jira/Confluence site, made on its first call."""
    db = await get_db()
    uid = "u_atl_" + hashlib.sha256(cloud_id.encode()).hexdigest()[:16]
    user = await db.one("SELECT * FROM users WHERE id = ?", uid)
    if not user:
        await db.insert("users", {"id": uid, "tier": settings().atlassian_tier, "name": f"Atlassian site {cloud_id[:8]}", "created_at": now()})
        user = await db.one("SELECT * FROM users WHERE id = ?", uid)
    return user  # type: ignore[return-value]


def sign(project_id: str, ttl: int = PREVIEW_TTL_S) -> str:
    exp = int(time.time()) + ttl
    sig = hmac.new(_secret().encode(), f"{project_id}:{exp}".encode(), hashlib.sha256).hexdigest()[:32]
    base = settings().public_url.rstrip("/")
    return f"{base}/api/atlassian/preview/{project_id}?exp={exp}&sig={sig}"


# ------------------------------------------------------------------ models
class IssueRef(BaseModel):
    cloud_id: str = Field(min_length=1, max_length=100)
    issue_key: str = Field(min_length=1, max_length=40, pattern=r"^[A-Za-z][A-Za-z0-9_]*-\d+$")


class Spec(BaseModel):
    page_id: str = Field(max_length=40)
    title: str = Field("", max_length=300)
    url: str = Field("", max_length=1000)
    text: str = Field("", max_length=60000)
    space_id: str = Field("", max_length=40)


class SyncBody(IssueRef):
    title: str = Field("", max_length=300)
    text: str = Field("", max_length=60000)
    spec: Spec | None = None
    # the issue-updated trigger fires for every issue of the site: it syncs only issues already linked here
    only_existing: bool = False


class GenerateBody(IssueRef):
    note: str = Field("", max_length=4000)


class VerifyBody(IssueRef):
    requirement_id: str = Field(max_length=40)
    by: str = Field("", max_length=120)
    note: str = Field("", max_length=500)
    undo: bool = False


class ReportDone(IssueRef):
    page_id: str = Field(max_length=40)
    url: str = Field("", max_length=1000)
    design_version: int | None = None


class SiteRef(BaseModel):
    cloud_id: str = Field(min_length=1, max_length=100)
    issue_keys: list[str] = Field(default_factory=list, max_length=50)


# ------------------------------------------------------------------ link and evidence
async def get_link(cloud_id: str, issue_key: str) -> dict[str, Any] | None:
    db = await _db()
    return _load(await db.one("SELECT * FROM atl_links WHERE cloud_id = ? AND issue_key = ?", cloud_id, issue_key.upper()))


def requirements_of(issue_text: str, spec: dict[str, Any] | None) -> list[dict[str, Any]]:
    """The specification's requirements, then the issue's: the issue is where a change is made, so it wins."""
    return reqs.merge(reqs.parse((spec or {}).get("text") or "", "confluence"), reqs.parse(issue_text, "jira"))


async def evidence(project_id: str | None) -> dict[str, Any]:
    """What the latest design shows: its version, enclosure and board size, USB connector, firmware check."""
    if not project_id:
        return {}
    from . import device_store, pcb_store

    db = await get_db()
    p = await db.one("SELECT version, cover, status, pack FROM projects WHERE id = ?", project_id)
    ev: dict[str, Any] = {"cover": (p or {}).get("cover")}
    row = await device_store.latest(project_id)
    prog = await db.one("SELECT version, checks FROM programs WHERE project_id = ? ORDER BY version DESC LIMIT 1", project_id)
    if row:
        ev["design_version"] = int(row["version"])
    elif prog:
        ev["design_version"] = int(prog["version"])
    # the case itself (assembled), not the print plate its base and lid lie on side by side
    checks = (prog or {}).get("checks") or {}
    size = ((checks.get("enclosure") or {}).get("summary") or {}).get("case_mm") or (checks.get("stats") or {}).get("size")
    if isinstance(size, list) and len(size) == 3:
        ev["enclosure_mm"] = [round(float(v), 1) for v in size]
    board = await pcb_store.get(project_id)
    bmm = (((board or {}).get("checks") or {}).get("counts") or {}).get("board_mm")
    if isinstance(bmm, (list, tuple)) and len(bmm) >= 2:
        ev["board_mm"] = [round(float(v), 1) for v in bmm[:2]]
    doc = (row or {}).get("doc") or {}
    if row:
        nodes = doc.get("nodes") or []
        usb = [n for n in nodes if n.get("kind") == "usb_c" or (n.get("kind") == "module" and n.get("module"))]
        on_edge = next((n for n in usb if n.get("edge")), None)
        pick = on_edge or (usb[0] if usb else None)
        ev["usb"] = {"present": bool(usb), "edge": (pick or {}).get("edge"),
                     "part": f"{pick['id']} ({pick.get('label') or pick.get('module') or 'USB-C'})" if pick else None}
        chk = (doc.get("firmware") or {}).get("check")
        if isinstance(chk, dict) and chk.get("tool") not in (None, "none"):
            errs = chk.get("errors") or []
            ev["firmware"] = {"checked": True, "ok": bool(chk.get("ok")) and not errs, "tool": chk.get("tool"), "errors": len(errs),
                              "first": (errs[0].get("msg") if errs and isinstance(errs[0], dict) else None)}
        else:
            ev["firmware"] = {"checked": False}
        ev["bom"] = [{"ref": n.get("id"), "kind": n.get("kind"), "part": n.get("module") or n.get("accessory") or n.get("value") or n.get("label") or "",
                      "lcsc": n.get("lcsc") or ""} for n in nodes if n.get("kind") != "hole"][:40]
    return ev


async def progress(project_id: str | None) -> dict[str, Any] | None:
    """The latest design job: its state, the stage it is in and, when it ended, its summary."""
    if not project_id:
        return None
    db = await get_db()
    job = await db.one("SELECT id, status, created_at, finished_at FROM jobs WHERE project_id = ? ORDER BY created_at DESC LIMIT 1", project_id)
    if not job:
        return None
    evs = await db.all("SELECT type, data FROM events WHERE project_id = ? AND job_id = ? AND type IN ('job.stage', 'agent.status', 'job.finished') "
                       "ORDER BY seq DESC LIMIT 1", project_id, job["id"])
    stages = await db.one("SELECT COUNT(*) AS n FROM events WHERE project_id = ? AND job_id = ? AND type = 'job.stage'", project_id, job["id"])
    last = evs[0] if evs else None
    data = (last or {}).get("data") or {}
    running = job["status"] in ("running", "waiting")
    return {"job_id": job["id"], "status": job["status"], "running": running,
            "stage": data.get("label") or data.get("text") if running else None,
            "steps": (stages or {}).get("n", 0),
            "summary": data.get("summary") if last and last["type"] == "job.finished" else None,
            "elapsed_s": round((job["finished_at"] or now()) - job["created_at"])}


async def basis(cloud_id: str, issue_key: str) -> tuple[dict[str, Any] | None, int | None]:
    """The requirements the current design was generated for: the snapshot of the latest job that finished well."""
    db = await _db()
    row = await db.one(
        "SELECT a.snapshot, a.revision FROM atl_jobs a JOIN jobs j ON j.id = a.job_id WHERE a.cloud_id = ? AND a.issue_key = ? "
        "AND j.status = 'done' ORDER BY a.created_at DESC LIMIT 1", cloud_id, issue_key)
    return (json.loads(row["snapshot"]), row["revision"]) if row else (None, None)


async def status_of(link: dict[str, Any]) -> dict[str, Any]:
    ev = await evidence(link.get("project_id"))
    snap, revision = await basis(link["cloud_id"], link["issue_key"])
    review = reqs.review(link["reqs"], ev, snap, link.get("verified") or {})
    prog = await progress(link.get("project_id"))
    base = settings().public_url.rstrip("/")
    return {
        "issue_key": link["issue_key"],
        "linked": bool(link.get("project_id")),
        "project_id": link.get("project_id"),
        "studio_url": f"{base}/d/{link['project_id']}" if link.get("project_id") else None,
        "preview_url": sign(link["project_id"]) if ev.get("cover") else None,
        "design_version": ev.get("design_version"),
        "revision": revision,
        "evidence": {k: ev.get(k) for k in ("enclosure_mm", "board_mm", "usb", "firmware") if ev.get(k) is not None},
        "bom": ev.get("bom") or [],
        "spec": {k: (link.get("spec") or {}).get(k) for k in ("page_id", "title", "url", "space_id")} if link.get("spec") else None,
        "requirements": link["reqs"],
        "review": review,
        "job": prog,
        "reports": link.get("reports") or [],
        "generation_ready": bool(settings().llm_key),
    }


# ------------------------------------------------------------------ routes
@router.post("/api/atlassian/sync", dependencies=[Depends(forge_caller)])
async def sync(body: SyncBody) -> dict[str, Any]:
    """The issue as it is now (and its specification, when one is attached or re-read): requirements re-parsed.
    Returns the status and `changed`: the requirements that moved since the last sync (the trigger comments on them)."""
    db = await _db()
    key = body.issue_key.upper()
    link = await get_link(body.cloud_id, key)
    if not link and body.only_existing:
        return {"issue_key": key, "tracked": False, "changed": []}
    spec = body.spec.model_dump() if body.spec else (link or {}).get("spec") or {}
    new = requirements_of(body.text, spec)
    old = (link or {}).get("reqs")
    moved = reqs.changes(reqs.snapshot(old), new) if old is not None else []
    fields = {"title": body.title, "issue_text": body.text, "spec": spec, "reqs": new, "updated_at": now()}
    if link:
        await db.execute("UPDATE atl_links SET title = ?, issue_text = ?, spec = ?, reqs = ?, updated_at = ? WHERE cloud_id = ? AND issue_key = ?",
                         *fields.values(), body.cloud_id, key)
    else:
        await db.insert("atl_links", {"cloud_id": body.cloud_id, "issue_key": key, **fields})
    out = await status_of(await get_link(body.cloud_id, key))  # type: ignore[arg-type]
    return {**out, "tracked": True, "changed": moved}


@router.post("/api/atlassian/status", dependencies=[Depends(forge_caller)])
async def status(body: IssueRef) -> dict[str, Any]:
    link = await get_link(body.cloud_id, body.issue_key)
    if not link:
        raise HTTPException(404, "this issue is not synced yet")
    return await status_of(link)


def design_prompt(link: dict[str, Any], moved: list[dict[str, Any]], note: str) -> str:
    lines = [f"Design this device end to end (board, enclosure and firmware) for Jira issue {link['issue_key']}: {link['title']}".strip()]
    if link["issue_text"].strip():
        lines += ["", "Issue description:", link["issue_text"].strip()[:6000]]
    spec = link.get("spec") or {}
    if spec.get("text"):
        lines += ["", f"Specification ({spec.get('title') or 'Confluence'}):", spec["text"].strip()[:12000]]
    if link["reqs"]:
        lines += ["", "Hard requirements, each is checked against the result:"]
        lines += [f"- {reqs.label(r)}" for r in link["reqs"]]
    if moved:
        lines += ["", "This is a revision: these requirements changed since the last design, which no longer meets them:"]
        lines += [f"- {c['label']}" + (f" (was: {c['was']})" if c.get("was") else f" ({c['change']})") for c in moved]
        lines.append("Change the existing design as little as needed to meet them.")
    if note.strip():
        lines += ["", note.strip()]
    return "\n".join(lines)


@router.post("/api/atlassian/generate", dependencies=[Depends(forge_caller)])
async def generate(body: GenerateBody) -> dict[str, Any]:
    """Start a design (or a revision of the linked one) for the requirements as they are now."""
    from .agent.runner import start_design_job
    from .models import SendMessage

    if not settings().llm_key:
        raise HTTPException(503, "Design generation is not configured: the WireEmbedd server has no model API key "
                                 "(META_API_KEY, OPENAI_API_KEY, ANTHROPIC_API_KEY, GEMINI_API_KEY, OPENROUTER_API_KEY or HF_TOKEN).")
    db = await _db()
    link = await get_link(body.cloud_id, body.issue_key)
    if not link:
        raise HTTPException(404, "this issue is not synced yet")
    user = await site_user(body.cloud_id)
    prog = await progress(link.get("project_id"))
    if prog and prog["running"]:
        return {"started": False, "job_id": prog["job_id"], "reason": "a design is already being generated"}
    if not link.get("project_id"):
        pid = new_id("p_")
        t = now()
        await db.insert("projects", {"id": pid, "user_id": user["id"], "title": (link["title"] or link["issue_key"])[:120], "pack": "device",
                                     # the panel and the Confluence report link to it: the team can view it, not edit it; never in the gallery
                                     "public": 1, "listed": 0, "created_at": t, "updated_at": t})
        await db.execute("UPDATE atl_links SET project_id = ? WHERE cloud_id = ? AND issue_key = ?", pid, link["cloud_id"], link["issue_key"])
        link["project_id"] = pid
    project = await db.one("SELECT * FROM projects WHERE id = ?", link["project_id"])
    snap, revision = await basis(link["cloud_id"], link["issue_key"])
    moved = reqs.changes(snap, link["reqs"]) if snap is not None else []
    job_id = await start_design_job(user, project, SendMessage(text=design_prompt(link, moved, body.note), effort="auto", language="en"))  # type: ignore[arg-type]
    await db.insert("atl_jobs", {"job_id": job_id, "cloud_id": link["cloud_id"], "issue_key": link["issue_key"],
                                 "snapshot": reqs.snapshot(link["reqs"]), "revision": (revision or 0) + 1, "created_at": now()})
    return {"started": True, "job_id": job_id, "revision": (revision or 0) + 1}


@router.post("/api/atlassian/verify", dependencies=[Depends(forge_caller)])
async def verify(body: VerifyBody) -> dict[str, Any]:
    """A person's sign-off on a requirement only people can check (hardware test, manual items), for this design version."""
    db = await _db()
    link = await get_link(body.cloud_id, body.issue_key)
    if not link:
        raise HTTPException(404, "this issue is not synced yet")
    req = next((r for r in link["reqs"] if r["id"] == body.requirement_id), None)
    if not req or req["kind"] not in ("hw_test", "manual"):
        raise HTTPException(400, "only hardware-test and manual requirements are signed off by hand")
    ev = await evidence(link.get("project_id"))
    if ev.get("design_version") is None:
        raise HTTPException(400, "there is no design to verify yet")
    verified = link.get("verified") or {}
    if body.undo:
        verified.pop(body.requirement_id, None)
    else:
        verified[body.requirement_id] = {"design_version": ev["design_version"], "by": body.by, "note": body.note, "at": now()}
    await db.execute("UPDATE atl_links SET verified = ? WHERE cloud_id = ? AND issue_key = ?", verified, link["cloud_id"], link["issue_key"])
    return await status_of(await get_link(body.cloud_id, body.issue_key))  # type: ignore[arg-type]


STATUS_WORD = {"passed": "Passed", "failed": "Failed", "unknown": "Not measured", "awaiting": "Awaiting verification"}
STATUS_COLOUR = {"passed": "Green", "failed": "Red", "unknown": "Grey", "awaiting": "Yellow"}


def _lozenge(text: str, colour: str) -> str:
    return (f'<ac:structured-macro ac:name="status"><ac:parameter ac:name="colour">{colour}</ac:parameter>'
            f'<ac:parameter ac:name="title">{html.escape(text)}</ac:parameter></ac:structured-macro>')


def report_storage(st: dict[str, Any], title: str) -> str:
    """The design report in Confluence storage format: verdicts, dimensions, firmware, BOM and the preview."""
    e = html.escape
    rv = st["review"]
    parts = [f"<p>Generated by WireEmbedd for <strong>{e(st['issue_key'])}</strong>: {e(title)}. "
             f"Design version {st.get('design_version')}, revision {st.get('revision') or '-'}.</p>"]
    if rv["state"] == "stale":
        parts.append('<ac:structured-macro ac:name="warning"><ac:rich-text-body><p>Requirements changed after this design was generated. '
                     'The rows marked stale were evaluated against the new requirement.</p></ac:rich-text-body></ac:structured-macro>')
    if st.get("preview_url"):
        img = st["preview_url"]
        parts.append(f'<p><ac:image ac:width="480"><ri:url ri:value="{e(img)}" /></ac:image></p>')
    parts.append("<h2>Requirements and evidence</h2><table><tbody><tr><th>Requirement</th><th>Result</th><th>Evidence</th><th>Source</th></tr>")
    for r in rv["rows"]:
        verdict = _lozenge(STATUS_WORD[r["status"]], STATUS_COLOUR[r["status"]]) + (" " + _lozenge("Stale", "Yellow") if r["stale"] else "")
        was = f"<br/><em>was: {e(r['was'])}</em>" if r.get("was") else ""
        parts.append(f"<tr><td>{e(r['requirement'])}{was}</td><td>{verdict}</td><td>{e(r.get('detail') or '')}</td><td>{e(r.get('source') or '')}</td></tr>")
    parts.append("</tbody></table>")
    ev = st["evidence"]
    dims = []
    if ev.get("enclosure_mm"):
        x, y, z = ev["enclosure_mm"]
        dims.append(f"<li>Enclosure: {x:g} × {y:g} × {z:g} mm (width × length × height)</li>")
    if ev.get("board_mm"):
        dims.append(f"<li>Board: {ev['board_mm'][0]:g} × {ev['board_mm'][1]:g} mm</li>")
    if dims:
        parts.append("<h2>Dimensions</h2><ul>" + "".join(dims) + "</ul>")
    fw = ev.get("firmware") or {}
    parts.append("<h2>Firmware</h2><p>" + (e(f"Compiled with {fw.get('tool')}: {fw.get('errors', 0)} error(s).") if fw.get("checked") else "Not compiled yet.") + "</p>")
    if st.get("bom"):
        parts.append("<h2>Bill of materials</h2><table><tbody><tr><th>Ref</th><th>Kind</th><th>Part</th><th>LCSC</th></tr>")
        parts += [f"<tr><td>{e(str(b['ref']))}</td><td>{e(str(b['kind']))}</td><td>{e(str(b['part']))}</td><td>{e(str(b['lcsc']))}</td></tr>" for b in st["bom"]]
        parts.append("</tbody></table>")
    parts.append("<h2>Test evidence</h2><ul>" + "".join(
        f"<li>{e(r['requirement'])}: {e(STATUS_WORD[r['status']])}. {e(r.get('detail') or '')}</li>" for r in rv["rows"]) + "</ul>")
    parts.append("<p><em>Simulation and checks do not show that a physical device works: hardware rows stay open until a person verifies "
                 "them on the built prototype.</em></p>")
    if st.get("studio_url"):
        parts.append(f'<p><a href="{e(st["studio_url"])}">Open the design in WireEmbedd</a></p>')
    return "".join(parts)


@router.post("/api/atlassian/report", dependencies=[Depends(forge_caller)])
async def report(body: IssueRef) -> dict[str, Any]:
    """The Confluence page to publish: title and storage-format body (the Forge function creates the page)."""
    link = await get_link(body.cloud_id, body.issue_key)
    if not link or not link.get("project_id"):
        raise HTTPException(400, "there is no design to report on yet")
    st = await status_of(link)
    if st.get("preview_url"):
        st["preview_url"] = sign(link["project_id"], REPORT_IMAGE_TTL_S)  # the page outlives a panel's short link
    title = f"{link['issue_key']} design report: v{st.get('design_version')}"
    return {"title": title, "storage": report_storage(st, link["title"]), "space_id": (link.get("spec") or {}).get("space_id") or None,
            "parent_id": (link.get("spec") or {}).get("page_id") or None, "design_version": st.get("design_version")}


@router.post("/api/atlassian/report/published", dependencies=[Depends(forge_caller)])
async def report_published(body: ReportDone) -> dict[str, Any]:
    db = await _db()
    link = await get_link(body.cloud_id, body.issue_key)
    if not link:
        raise HTTPException(404, "this issue is not synced yet")
    reports = (link.get("reports") or []) + [{"page_id": body.page_id, "url": body.url, "design_version": body.design_version, "at": now()}]
    await db.execute("UPDATE atl_links SET reports = ? WHERE cloud_id = ? AND issue_key = ?", reports[-20:], link["cloud_id"], link["issue_key"])
    return {"ok": True}


@router.post("/api/atlassian/review", dependencies=[Depends(forge_caller)])
async def review_list(body: SiteRef) -> dict[str, Any]:
    """For Rovo: what needs attention on this site (or in these issues): stale designs, failures, open sign-offs."""
    db = await _db()
    if body.issue_keys:
        keys = [k.upper() for k in body.issue_keys]
        rows = await db.all(f"SELECT * FROM atl_links WHERE cloud_id = ? AND issue_key IN ({', '.join('?' * len(keys))})", body.cloud_id, *keys)
    else:
        rows = await db.all("SELECT * FROM atl_links WHERE cloud_id = ? ORDER BY updated_at DESC LIMIT 50", body.cloud_id)
    items = []
    for row in rows:
        st = await status_of(_load(row))  # type: ignore[arg-type]
        rv = st["review"]
        job = st.get("job") or {}
        items.append({
            "issue_key": st["issue_key"], "title": row["title"], "design_state": rv["state"], "design_version": st.get("design_version"),
            "generating": bool(job.get("running")), "last_job": job.get("status"), "last_job_summary": job.get("summary"),
            "counts": rv["counts"], "preview_url": st.get("preview_url"), "studio_url": st.get("studio_url"),
            "needs_attention": [{"requirement": r["requirement"], "status": r["status"], "stale": r["stale"], "detail": r.get("detail"),
                                 **({"was": r["was"]} if r.get("was") else {})} for r in rv["attention"]],
        })
    return {"items": items, "generation_ready": bool(settings().llm_key)}


@router.get("/api/atlassian/preview/{project_id}")
async def preview(project_id: str, exp: int, sig: str):
    good = hmac.new(_secret().encode(), f"{project_id}:{exp}".encode(), hashlib.sha256).hexdigest()[:32]
    if exp < time.time() or not hmac.compare_digest(good, sig):
        raise HTTPException(403, "expired or bad preview link")
    db = await get_db()
    p = await db.one("SELECT cover FROM projects WHERE id = ?", project_id)
    path = (settings().data_dir / "files" / p["cover"]).resolve() if p and p.get("cover") else None
    if not path or not path.is_file() or (settings().data_dir / "files").resolve() not in path.parents:
        raise HTTPException(404, "no preview yet")
    return FileResponse(path, headers={"Cache-Control": "private, max-age=300", "X-Content-Type-Options": "nosniff"})
