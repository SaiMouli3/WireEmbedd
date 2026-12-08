"""The Forge bridge end to end, with the design job faked: sync a Jira issue, generate, see the review table, change a
limit (the result goes stale and is judged against the new limit), sign off a hardware test, revise, publish a report,
and ask what needs review, as Rovo would."""
from __future__ import annotations

import httpx
import pytest

from wireembedd import atlassian, db as dbmod, device_store
from wireembedd.app import app
from wireembedd.config import settings

SECRET = "test-secret"
AUTH = {"Authorization": f"Bearer {SECRET}"}
SITE = "cloud-1"
ISSUE = ("Design a USB-C weather station with an OLED.\nMaximum enclosure width: 65 mm\n"
         "- USB connector must be accessible\n- Firmware must compile\n- Must be tested on physical hardware")


@pytest.fixture
async def client(tmp_path, monkeypatch):
    monkeypatch.setattr(settings(), "data_dir", tmp_path)
    monkeypatch.setattr(settings(), "atlassian_secret", SECRET)
    monkeypatch.setattr(settings(), "public_url", "https://we.test")
    monkeypatch.setattr(settings(), "meta_api_key", "test-key")
    (tmp_path / "files").mkdir()
    await dbmod.close_db()
    prompts: list[str] = []
    width = {"mm": 62.0}

    async def fake_job(user, project, body):
        """What a finished design leaves: a device version with an edge USB module and compiled firmware, its case."""
        db = await dbmod.get_db()
        prompts.append(body.text)
        jid = dbmod.new_id("j_")
        t = dbmod.now()
        await db.insert("jobs", {"id": jid, "project_id": project["id"], "user_id": user["id"], "kind": "design", "status": "done",
                                 "created_at": t, "finished_at": t})
        doc = {"schema": "fw.device/1", "title": "Weather", "board": {"holes": True},
               "nodes": [{"id": "U1", "kind": "module", "module": "XIAO_ESP32C3", "edge": "-y"}, {"id": "D1", "kind": "accessory", "accessory": "oled_096"}],
               "nets": [], "firmware": {"lang": "arduino", "files": {"main.ino": "void setup(){}"}, "check": {"ok": True, "tool": "zig c++", "errors": []}}}
        version = await device_store.save(project["id"], doc, author="agent", summary="designed")
        n = (await db.one("SELECT COUNT(*) AS n FROM programs WHERE project_id = ?", project["id"]))["n"] + 1
        await db.insert("programs", {"project_id": project["id"], "version": n, "source": "//", "checks": {
            # stats.size is the print plate (base and lid side by side); the case's own size is enclosure.summary.case_mm
            "stats": {"size": [2 * width["mm"] + 10, 48.0, 20.0]}, "enclosure": {"summary": {"case_mm": [width["mm"], 48.0, 22.0]}}},
                                     "created_at": t})
        (tmp_path / "files" / project["id"]).mkdir(exist_ok=True)
        (tmp_path / "files" / project["id"] / "cover.png").write_bytes(b"\x89PNG fake")
        await db.execute("UPDATE projects SET cover = ?, version = ? WHERE id = ?", f"{project['id']}/cover.png", version, project["id"])
        return jid

    monkeypatch.setattr("wireembedd.agent.runner.start_design_job", fake_job)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        c.prompts, c.width = prompts, width  # type: ignore[attr-defined]
        yield c
    await dbmod.close_db()


def rows(st: dict) -> dict:
    return {r["id"]: r for r in st["review"]["rows"]}


async def test_requirement_change_marks_the_design_stale_and_a_revision_clears_it(client):
    assert (await client.post("/api/atlassian/status", json={"cloud_id": SITE, "issue_key": "HW-1"})).status_code == 401
    st = (await client.post("/api/atlassian/sync", headers=AUTH, json={"cloud_id": SITE, "issue_key": "hw-1", "title": "Weather station", "text": ISSUE})).json()
    assert st["review"]["state"] == "none" and [r["id"] for r in st["requirements"]] == ["max_width", "usb_access", "firmware", "hw_test"]

    gen = (await client.post("/api/atlassian/generate", headers=AUTH, json={"cloud_id": SITE, "issue_key": "HW-1"})).json()
    assert gen["started"] and gen["revision"] == 1
    assert "Maximum width: 65 mm" in client.prompts[0] and "HW-1" in client.prompts[0]
    st = (await client.post("/api/atlassian/status", headers=AUTH, json={"cloud_id": SITE, "issue_key": "HW-1"})).json()
    r = rows(st)
    assert st["review"]["state"] == "current" and st["revision"] == 1
    assert r["max_width"]["status"] == "passed" and "62 mm" in r["max_width"]["detail"]
    assert r["usb_access"]["status"] == "passed" and r["firmware"]["status"] == "passed"
    assert r["hw_test"]["status"] == "awaiting"
    assert st["preview_url"].startswith("https://we.test/api/atlassian/preview/")

    # the limit drops to 55 mm in Jira: the old pass is stale, and the current design fails the new limit
    st = (await client.post("/api/atlassian/sync", headers=AUTH, json={"cloud_id": SITE, "issue_key": "HW-1", "title": "Weather station",
                                                                         "text": ISSUE.replace("65 mm", "55 mm")})).json()
    assert st["changed"] == [{"id": "max_width", "change": "changed", "label": "Maximum width: 55 mm", "was": "Maximum width: 65 mm"}]
    r = rows(st)
    assert st["review"]["state"] == "stale" and r["max_width"]["stale"] and r["max_width"]["status"] == "failed"
    assert r["max_width"]["was"] == "Maximum width: 65 mm" and not r["usb_access"]["stale"]

    # a person signs off the hardware test on this design version
    st = (await client.post("/api/atlassian/verify", headers=AUTH, json={"cloud_id": SITE, "issue_key": "HW-1", "requirement_id": "hw_test",
                                                                           "by": "Dana", "note": "bench test ok"})).json()
    assert rows(st)["hw_test"]["status"] == "passed"
    bad = await client.post("/api/atlassian/verify", headers=AUTH, json={"cloud_id": SITE, "issue_key": "HW-1", "requirement_id": "max_width"})
    assert bad.status_code == 400

    # Rovo: what still needs review?
    items = (await client.post("/api/atlassian/review", headers=AUTH, json={"cloud_id": SITE})).json()["items"]
    assert items[0]["design_state"] == "stale" and items[0]["needs_attention"][0]["requirement"] == "Maximum width: 55 mm"

    # the revision is told what changed; the narrower design passes, the old sign-off no longer covers it
    client.width["mm"] = 52.0
    gen = (await client.post("/api/atlassian/generate", headers=AUTH, json={"cloud_id": SITE, "issue_key": "HW-1"})).json()
    assert gen["revision"] == 2 and "was: Maximum width: 65 mm" in client.prompts[1]
    st = (await client.post("/api/atlassian/status", headers=AUTH, json={"cloud_id": SITE, "issue_key": "HW-1"})).json()
    r = rows(st)
    assert st["review"]["state"] == "current" and r["max_width"]["status"] == "passed" and not r["max_width"]["stale"]
    assert r["hw_test"]["status"] == "awaiting" and "changed since" in r["hw_test"]["detail"]

    rep = (await client.post("/api/atlassian/report", headers=AUTH, json={"cloud_id": SITE, "issue_key": "HW-1"})).json()
    assert rep["title"].startswith("HW-1 design report") and "<table>" in rep["storage"] and "Maximum width: 55 mm" in rep["storage"]
    assert "XIAO_ESP32C3" in rep["storage"] and "<script" not in rep["storage"]
    ok = await client.post("/api/atlassian/report/published", headers=AUTH, json={"cloud_id": SITE, "issue_key": "HW-1", "page_id": "123",
                                                                                   "url": "https://x/wiki/123", "design_version": 2})
    assert ok.json() == {"ok": True}

    # another site never sees this link
    other = await client.post("/api/atlassian/status", headers=AUTH, json={"cloud_id": "cloud-2", "issue_key": "HW-1"})
    assert other.status_code == 404


async def test_preview_link_is_signed_and_expires(client):
    await client.post("/api/atlassian/sync", headers=AUTH, json={"cloud_id": SITE, "issue_key": "HW-2", "title": "t", "text": ISSUE})
    await client.post("/api/atlassian/generate", headers=AUTH, json={"cloud_id": SITE, "issue_key": "HW-2"})
    st = (await client.post("/api/atlassian/status", headers=AUTH, json={"cloud_id": SITE, "issue_key": "HW-2"})).json()
    path = st["preview_url"].replace("https://we.test", "")
    got = await client.get(path)
    assert got.status_code == 200 and got.content.startswith(b"\x89PNG")
    assert (await client.get(path.replace("sig=", "sig=0"))).status_code == 403
    pid = st["project_id"]
    assert (await client.get(f"/api/atlassian/preview/{pid}?exp=1&sig={atlassian.sign(pid).split('sig=')[1]}")).status_code == 403


async def test_off_without_a_secret(client, monkeypatch):
    monkeypatch.setattr(settings(), "atlassian_secret", "")
    assert (await client.post("/api/atlassian/review", headers=AUTH, json={"cloud_id": SITE})).status_code == 503


async def test_generate_says_when_the_model_key_is_missing(client, monkeypatch):
    await client.post("/api/atlassian/sync", headers=AUTH, json={"cloud_id": SITE, "issue_key": "HW-3", "title": "t", "text": ISSUE})
    for key in ("meta", "openai", "gemini", "anthropic", "openrouter", "huggingface"):   # a key in .env must not leak in
        monkeypatch.setattr(settings(), f"{key}_api_key", "")
    res = await client.post("/api/atlassian/generate", headers=AUTH, json={"cloud_id": SITE, "issue_key": "HW-3"})
    assert res.status_code == 503 and "META_API_KEY" in res.json()["detail"]
    st = (await client.post("/api/atlassian/status", headers=AUTH, json={"cloud_id": SITE, "issue_key": "HW-3"})).json()
    assert st["generation_ready"] is False


def test_a_rejected_key_is_not_called_an_outage():
    import httpx as hx
    from openai import AuthenticationError
    from wireembedd.agent import runner

    req = hx.Request("POST", "https://api.test/v1/responses")
    e = AuthenticationError("Unauthorized", response=hx.Response(401, request=req), body=None)
    assert "rejected this server's API key" in runner.crash_summary(e, "e_1", "en")
