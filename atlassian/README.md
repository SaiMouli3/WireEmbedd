# WireEmbedd for Jira, Confluence and Rovo

A Forge app that turns a Jira issue into a hardware prototype (circuit board, 3D-printed enclosure and firmware) and keeps
checking that design against the issue's requirements. When a requirement changes, the integration marks the earlier
result stale, re-checks the current design against the new value, and comments on the issue.

Codegeist 2026 category: **Specialized Industries** (hardware and manufacturing). It also qualifies for the Rovo bonus
prize through the agent and its actions.

## What it does

| Product | Module | What the person sees |
| --- | --- | --- |
| Jira | `jira:issuePanel` (UI Kit) | The *WireEmbedd design* panel: the design's state (current or outdated), a preview, generation progress, the requirement-to-evidence table, **Generate design** / **Generate revised design**, and **Mark verified** for checks only a person can do |
| Jira | `jira:projectPage` (UI Kit) | *Hardware designs*: every issue of the project in a column by where its prototype stands (no design, generating, needs attention, needs checks, meets requirements), with the design version, counts and what changed |
| Jira | `trigger` on `avi:jira:updated:issue` | When the description of a linked issue changes a requirement, a comment lists what changed and what the current design now fails |
| Confluence | REST v2 from the panel | **Import specification** reads requirements from a Confluence page. **Publish design report** creates a page with verdicts, dimensions, firmware result, BOM, the preview and test evidence, under the specification page |
| Rovo | `rovo:agent` and two `action` modules | *WireEmbedd Reviewer* answers questions like "What still needs review?" and "What blocks this prototype?" |

### Requirements it measures

The server parses these from the issue description and the specification. The issue wins when both state the same one.

| Written as | Checked against |
| --- | --- |
| `Maximum enclosure width: 65 mm`, `width ≤ 65 mm`, `height must not exceed 25 mm`, `must be under 60 mm long`, `no more than 20 mm thick` (width, length/depth, height) | Size of the assembled enclosure's bounding box (X × Y × Z), not its print layout; the board size if no enclosure has been built yet |
| `USB connector must be accessible` | A USB-C part or MCU module placed on a board edge, which the case opens onto |
| `Firmware must compile` | The firmware check run on the design's source |
| `Must be tested on physical hardware` | Always *Awaiting verification* until a person marks it verified for this design version |
| Any other bullet with *must*, *shall* or *should* | Treated like the hardware test: a person signs it off |

A sign-off belongs to the design version it was given for. After a revision, the item goes back to *Awaiting verification*.

### How staleness works

Each generation stores a snapshot of the requirements it was asked to meet. A requirement's fingerprint is its kind,
axis and limit, so rewording a line doesn't invalidate anything but changing 65 mm to 55 mm does. Once a generation
finishes, its snapshot becomes the design's *basis*. If a requirement later differs from that basis, its row is marked
**Stale** and shows the old value ("Was: Maximum width: 65 mm"). The current design is also checked against the new
value (for example, *Failed: 62 mm enclosure > 55 mm*). **Generate revised design** sends the model the list of changes,
so it revises the existing design rather than starting over.

## Architecture

```
Jira issue panel (UI Kit) ─ invoke ─▶ resolver (src/index.js) ─┐
Hardware designs page (UI Kit) ─ invoke ─▶ resolver ───────────┤
Jira trigger (issue updated) ──────▶ onIssueUpdated ───────────┤  @forge/api fetch, Bearer secret
Rovo agent ── actions ────────────▶ rovoReview / rovoStatus ──┤
                                                               ▼
                         WireEmbedd server  /api/atlassian/*  (server/wireembedd/atlassian.py)
                          ├─ reqs.py: parse, fingerprint, evaluate, staleness   (pure, tested)
                          ├─ design agent: board + enclosure + firmware (existing engine)
                          └─ evidence: device doc, PCB checks, enclosure program checks
Resolver ─ asUser ─▶ Jira REST v3 (issue, comments) and Confluence REST v2 (pages, spaces)
```

- **Authentication.** Forge functions call the server with `Authorization: Bearer <FW_ATLASSIAN_SECRET>`. Each Atlassian site (cloud id) gets its own service user and its own links, so one site never sees another's designs.
- **Preview images.** These are the only browser-loaded URLs. They are HMAC-signed with the same secret and expire (6 hours in Jira, 90 days in published reports).
- **Opening a design.** A design generated from Jira is view-only for anyone with its link, so *Open in WireEmbedd* and the Confluence report work for the whole team. It is never listed in the public gallery, and only the site's service user can change it.
- **Product APIs.** The panel calls Jira and Confluence as the viewing user, so it only reads pages that user can see. The trigger and Rovo actions run as the app.

## Atlassian layer and design engine

WireEmbedd is a new project, started on November 24, 2026. Our team wrote both halves, using open-source libraries and ideas from open-source hardware tools.

| Atlassian layer | Design engine |
| --- | --- |
| `atlassian/`: the whole Forge app (manifest, resolver, trigger, Rovo agent and actions, UI Kit panel, ADF/storage text extraction, tests) | Design agent loop and tools (`server/wireembedd/agent/`) |
| `server/wireembedd/atlassian.py`: the Forge bridge API, site isolation, signed previews, evidence collection, Confluence report rendering, Rovo review list | Device graph, PCB placement and routing, enclosure generation (`device.py`, `packages/pcb`, `packages/geom`) |
| `server/wireembedd/reqs.py`: requirement parsing, fingerprints, revision-aware validation | Firmware compile check (`firmware_check.py`) and design rules |
| Clear errors for a missing or rejected model key (`runner.py`, `narrate.py`) | Storage, jobs, events, web studio |
| Tests: `server/tests/test_atlassian.py`, `atlassian/test/*.test.js` | |

## Setup

### 1. Server

The WireEmbedd server must be reachable over HTTPS from Atlassian, for example through the root `Containerfile` and
`deploy/` setup, or a tunnel for development. Add these to its `.env`:

```bash
OPENROUTER_API_KEY=...                # design generation: or META_API_KEY, OPENAI_API_KEY, ANTHROPIC_API_KEY,
                                      # GEMINI_API_KEY, HF_TOKEN; without one the panel says generation isn't configured
FW_PUBLIC_URL=https://wireembedd.example.com
FW_ATLASSIAN_SECRET=$(openssl rand -hex 32)
# FW_ATLASSIAN_TIER=pro               # the daily budget plan of each site's service user
```

### 2. Forge app

You need the Forge CLI, Node.js 22.23+ or 24.22+, and an Atlassian developer site with Jira, Confluence and Rovo.

```bash
cd atlassian
npm install
forge login                                         # or set FORGE_EMAIL and FORGE_API_TOKEN
forge register                                      # writes this app's id into manifest.yml
forge variables set WIREEMBEDD_URL https://wireembedd.example.com
forge variables set --encrypt WIREEMBEDD_SECRET <the same value as FW_ATLASSIAN_SECRET>
export WIREEMBEDD_HOST=wireembedd.example.com       # deploy time: builds the egress permissions
forge deploy
forge install --product jira --site <your-site>.atlassian.net
forge install --product confluence --site <your-site>.atlassian.net
```

`WIREEMBEDD_HOST` is read only when you run `forge deploy`, to fill in the manifest's egress permissions. Changing it
needs a new `forge deploy` and a `forge install --upgrade`.

### 3. Checks

```bash
npm test                                            # in atlassian/: handlers with @forge/api mocked, text extraction
forge lint                                          # manifest and permissions
cd ../server && .venv/bin/python -m pytest tests/test_atlassian.py   # bridge end to end
.venv/bin/python -m wireembedd.reqs                 # requirement parser self-check
```

## Demo script (under 5 minutes)

1. Create a Jira issue, **HW-1 Weather station**, with this description:
   ```
   Design a USB-C weather station with an OLED.
   Maximum enclosure width: 65 mm
   - USB connector must be accessible
   - Firmware must compile
   - Must be tested on physical hardware
   ```
2. In the *WireEmbedd design* panel, paste the link of a Confluence specification page and click **Import specification**.
   Its acceptance criteria join the table, labelled *Spec*.
3. Click **Generate design**. The panel follows progress while the agent builds the board, enclosure and firmware, then shows the preview and the table:

   | Requirement | Result |
   | --- | --- |
   | Maximum width: 65 mm | Passed: 62 mm enclosure ≤ 65 mm |
   | USB connector accessible | Passed |
   | Firmware compiles | Passed |
   | Tested on physical hardware | Awaiting verification |
4. Edit the description to `Maximum enclosure width: 55 mm`. The panel shows **Design outdated**, and the width row shows
   **Stale**, *Was: 65 mm* and *Failed: 62 mm > 55 mm*. Within a few minutes the trigger also comments on the issue.
5. Click **Generate revised design**. The model receives what changed and revises the design, and the table goes back to current.
6. Click **Publish design report**. A Confluence page appears under the specification, and the issue gets a comment linking to it.
7. Open the project's **Hardware designs** page (Jira project navigation, under *More* if it is hidden). Each issue sits
   in a column by where its prototype stands; an issue with a stale or failed requirement is under *Needs attention*.
8. In Rovo chat, choose *WireEmbedd Reviewer* and ask **"What still needs review?"**

## Limits

- Requirements are parsed with patterns, not a model: the supported phrasings are listed above. Anything else written as
  a *must* becomes a manual sign-off item rather than being dropped.
- *Passed* means the design meets the requirement in software (geometry, placement, compilation). Hardware rows stay
  open until a person verifies them on a built prototype.
- Jira can take up to a few minutes to deliver product events, so the comment can lag. The panel re-reads the issue every time it opens.
