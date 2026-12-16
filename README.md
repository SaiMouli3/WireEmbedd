<p align="center">
  <img src="docs/assets/wireembedd-atlassian-banner.jpg" alt="WireEmbedd — From requirements to real-world design. Exploded hardware prototype with Jira, Confluence, and Rovo integrations, built with Atlassian Forge." width="100%" />
</p>

<h1 align="center">WireEmbedd</h1>

<p align="center">
  <strong>Hardware starts with a requirement.</strong><br />
  Design the circuit. Shape the enclosure. Check the firmware.<br />
  <strong>Keep every revision connected to the team in Jira, Confluence, and Rovo.</strong>
</p>

<p align="center">
  <a href="#atlassian-integration"><img src="https://img.shields.io/badge/Atlassian_Integration-0052CC?style=for-the-badge" alt="Atlassian integration" /></a>&nbsp;
  <a href="#what-you-can-build"><img src="https://img.shields.io/badge/Features-172B4D?style=for-the-badge" alt="Features" /></a>&nbsp;
  <a href="#local-setup"><img src="https://img.shields.io/badge/Quick_Start-0052CC?style=for-the-badge" alt="Quick start" /></a>&nbsp;
  <a href="#configuration"><img src="https://img.shields.io/badge/Configuration-172B4D?style=for-the-badge" alt="Configuration" /></a>&nbsp;
  <a href="#development-checks"><img src="https://img.shields.io/badge/Development-172B4D?style=for-the-badge" alt="Development" /></a>
</p>

---

**WireEmbedd turns ideas, photos, measurements, and written requirements into editable hardware designs.** Work on a circuit board, a printable enclosure, and firmware in one browser workspace, then inspect the results and export the files.

The Atlassian Forge app brings that workspace into your team's process: generate from a Jira issue, import a Confluence specification, and ask Rovo which prototypes need attention. When a requirement changes, the design's review shows what changed and how the existing design measures up.

<p align="center">
  <strong>Requirements → Design → Evidence → Review → Revision</strong>
</p>

## Atlassian integration

### One prototype. A shared engineering workflow.

<table>
  <tr>
    <td valign="top" width="33%">
      <h3>Jira · Design &amp; track</h3>
      <p>Generate a prototype from an issue. Follow progress, inspect requirement checks, and request a revised design from the issue panel.</p>
      <p>The <strong>Hardware designs</strong> project page groups issues by design status.</p>
    </td>
    <td valign="top" width="33%">
      <h3>Confluence · Specify &amp; report</h3>
      <p>Import a specification into the design's requirements. Publish a report with dimensions, verdicts, firmware results, a bill of materials, and a preview.</p>
      <p>Keep the specification and its design evidence together.</p>
    </td>
    <td valign="top" width="33%">
      <h3>Rovo · Ask &amp; review</h3>
      <p>Ask <strong>WireEmbedd Reviewer</strong> what needs review or what blocks a prototype.</p>
      <p>Its actions retrieve design status, changed requirements, failed checks, and items awaiting a person's verification.</p>
    </td>
  </tr>
</table>

### When the requirement changes, the review changes with it

A design keeps a snapshot of the requirements it was generated for. Changing a dimension limit marks that design **outdated**, preserves the previous requirement, and checks the current design against the new value. The Jira update trigger also posts a comment describing the change.

Here is a recorded run, Jira issue **HW-4**, *Desk temperature and humidity monitor*. The generated enclosure measured **58 × 60.2 × 21.3 mm**. The team then relaxed the length limit from 60 mm to 65 mm:

| Requirement | First check: length under 60 mm | After the edit: length under 65 mm |
| :--- | :--- | :--- |
| Maximum width: 80 mm | **Passed** · 58 mm ≤ 80 mm | **Passed** |
| Maximum length | **Failed** · 60.2 mm > 60 mm | **Passed · Stale** · 60.2 mm ≤ 65 mm, “Was: Maximum length: 60 mm” |
| Maximum height: 30 mm | **Passed** · 21.3 mm ≤ 30 mm | **Passed** |
| USB connector accessible | **Passed** · MCU on a board edge, reachable through the case wall | **Passed** |
| Firmware compiles | **Passed** · 0 errors | **Passed** |
| Tested on physical hardware | **Awaiting verification** | **Awaiting verification** |

<p align="center">
  <img src="docs/img/jira-evidence.jpg" alt="The WireEmbedd design panel on Jira issue HW-4: the requirements and evidence table, with maximum length 65 mm marked Passed and Stale and the previous 60 mm limit shown" width="80%" />
</p>
<p align="center"><sub>The issue panel on HW-4 after the edit. Length passes against 65 mm and is marked Stale, because the design was generated for 60 mm.</sub></p>

Rewording a measurable requirement without changing its meaning keeps the result current. Human sign-offs belong to a specific design version; a new version needs a new verification.

**[Forge setup, permissions, and integration details →](atlassian/README.md)**

### Try the review loop

Create a Jira issue with a concrete design brief:

```text
Battery-powered temperature and humidity monitor for my desk. It shows the readings on a small
OLED screen and sends them to my phone over Bluetooth.

The enclosure must be under 80 mm wide.
The enclosure must be under 60 mm long.
Height must be under 30 mm.
USB-C must be accessible for charging.
Firmware must compile.
Must be tested on hardware on a real desk.
```

1. Open the **WireEmbedd design** issue panel and optionally import a Confluence specification.
2. Select **Generate design** and follow the board, enclosure, and firmware progress.
3. Inspect the requirement-to-evidence table. Hardware testing stays **Awaiting verification** until a person signs it off.
4. Change a limit in the description, for example the length to **65 mm**. Inspect the Stale mark, the previous value, and the new verdict.
5. Select **Generate revised design**, then **Publish design report** to Confluence.
6. Open **Hardware designs** in the Jira project, or ask Rovo: **“What still needs review?”**

Generated dimensions and check results vary from run to run; the HW-4 figures above come from one recorded run.

## What you can build

| Workflow | Work with | Take away |
| :--- | :--- | :--- |
| **Printable parts** | Parametric geometry and editable dimensions | STL and 3MF files |
| **Circuit boards** | Component selection, schematic editing, placement, routing, and design checks | Board previews and manufacturing files |
| **Enclosures** | Board dimensions, mounting features, and connector positions | Printable cases shaped around the electronics |
| **Firmware** | Code drafts, compilation checks, and circuit simulation | Source code and software test evidence |
| **UWB distance tags** | DWM3000 tag and anchor designs, antenna keep-outs, ranging firmware, and a Bluetooth phone page | Designs to prototype and test on hardware |
| **Design review** | Saved sessions, versions, replays, and visual inspection | A design history the team can revisit |

> **Design evidence has a scope.** Geometry checks, compilation, and simulation describe software results. A physical prototype still needs hardware testing. Available workflows also depend on configured model services and installed tools.

## How it fits together

```mermaid
flowchart LR
    J["Jira · issues & project board"] --> F["Atlassian Forge"]
    C["Confluence · specifications & reports"] <--> F
    R["Rovo · review questions"] --> F
    F <--> A["WireEmbedd API"]
    W["Browser studio"] <--> A
    A <--> D["Design agent & requirement checks"]
    D --> P["PCB · Enclosure · Firmware"]
    A <--> S["SQLite & project files"]
```

The **SvelteKit** studio talks to a **FastAPI** backend. The design agent uses separate geometry and PCB workers, while the Forge bridge collects evidence for Jira, Confluence, and Rovo.

Forge requests use a shared server secret, and each Atlassian site has its own service user and design links. Preview URLs are signed and expire. See the [integration architecture](atlassian/README.md#architecture) for the access model.

<details>
<summary><strong>Explore the repository</strong></summary>

| Path | Responsibility |
| :--- | :--- |
| [`atlassian/`](atlassian/) | Forge manifest, Jira panels, Confluence actions, Rovo agent, and tests |
| [`web/`](web/) | SvelteKit interface, editors, 3D previews, and replay player |
| [`server/wireembedd/`](server/wireembedd/) | FastAPI routes, agent tools, storage, and integrations |
| [`server/wireembedd/reqs.py`](server/wireembedd/reqs.py) | Requirement parsing, fingerprints, evidence evaluation, and staleness |
| [`server/wireembedd/atlassian.py`](server/wireembedd/atlassian.py) | Forge bridge, site isolation, reports, and review evidence |
| [`packages/geom/`](packages/geom/) | Shared TypeScript geometry engine and design checks |
| [`packages/pcb/`](packages/pcb/) | PCB processing pipeline and worker bundle |
| [`server/tests/`](server/tests/) | Backend tests and fixtures |
| [`deploy/`](deploy/) | Container deployment, HTTPS proxy, and smoke checks |
| [`infra/`](infra/) | Optional model infrastructure |

The submission-specific Forge app, bridge, and requirement tracking build on the existing WireEmbedd design engine. [New work and reused components →](atlassian/README.md#new-work-versus-reused-code)

</details>

## Local setup

### Prerequisites

| Dependency | Requirement |
| :--- | :--- |
| **Node.js** | 24 or later |
| **Python** | 3.12 or later |
| **Model provider** | At least one supported provider key for AI generation |

Run the following commands from the repository root on macOS or Linux.

### 1. Configure a model provider

```bash
cp .env.example .env
```

Edit `.env` and set **one** provider key: `META_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`, `OPENROUTER_API_KEY`, or `HF_TOKEN`. Keep the file private. The app selects that provider's configured default models; use `FW_LLM_PROVIDER` to choose when several keys are present.

Photo measurement with SAM 3.1 requires Meta. Other image and audio features also depend on provider support. See [`.env.example`](.env.example) for the full configuration.

### 2. Install the workspace and PCB worker

```bash
npm ci

# PCB dependencies are installed separately from the root workspace.
npm --prefix packages/pcb ci --ignore-scripts
npm --prefix packages/pcb run bundle
```

### 3. Install the backend

```bash
python3 -m venv server/.venv
server/.venv/bin/python -m pip install -e './server[dev]'
```

### 4. Start the API and studio

**Terminal 1 — API**

```bash
cd server
.venv/bin/python -m uvicorn wireembedd.app:app --host 127.0.0.1 --port 8400
```

**Terminal 2 — studio, from the repository root**

```bash
npm run dev
```

Open **[localhost:5400](http://localhost:5400)**. Vite forwards API and file requests to port `8400`; set `FW_API` if the backend uses a different address.

<details>
<summary><strong>Windows setup</strong></summary>

The root [`dev.ps1`](dev.ps1) script provides a development launcher. When setting up manually, virtual-environment executables are under `server\.venv\Scripts\` instead of `server/.venv/bin/`.

</details>

### Connect Jira, Confluence, and Rovo

The Forge app also needs the Forge CLI, an Atlassian developer site, and a WireEmbedd API reachable over **HTTPS**. Configure the API's `FW_PUBLIC_URL` and `FW_ATLASSIAN_SECRET`, then set the matching URL and secret in Forge.

**[Follow the complete Atlassian installation guide →](atlassian/README.md#setup)**

## Configuration

Settings live in [`.env.example`](.env.example) and [`server/wireembedd/config.py`](server/wireembedd/config.py).

| Setting | Purpose |
| :--- | :--- |
| `FW_LLM_PROVIDER` | Select the model provider when multiple keys are configured |
| `FW_PUBLIC_URL` | Public address used in share links and return links |
| `FW_DATA_DIR` | Database and generated-file storage; defaults to the repository's `data/` directory |
| `FW_DAILY_BUDGET_USD` | Shared daily model spending limit |
| `FW_ATLASSIAN_SECRET` | Shared secret for the Forge bridge; match Forge's `WIREEMBEDD_SECRET` |
| `FW_ATLASSIAN_TIER` | Budget tier for each Atlassian site's service user |

<details>
<summary><strong>Optional tools and integrations</strong></summary>

| Tool or setting | Enables |
| :--- | :--- |
| **C++ compiler** | Native firmware compilation checks |
| **OrcaSlicer** · `FW_ORCA_BIN`, `FW_ORCA_PROFILES` | Print preparation and slicing |
| **FFmpeg** | Media processing |
| `FW_OPEN_BASE_URL`, `FW_OPEN_API_KEY`, `FW_OPEN_MODEL` | An optional compatible endpoint for selected model roles |
| `FW_TELEGRAM_TOKEN` | Telegram integration |

Back up `FW_DATA_DIR` to retain uploaded files, generated assets, and saved projects.

</details>

## Development checks

Run from the repository root after installing dependencies:

```bash
# Geometry: types and tests
npm run check
npm test

# Web: Svelte/TypeScript checks, tests, and production build
npm run check -w web
npm run test -w web
npm run build

# PCB pipeline
npm --prefix packages/pcb test

# Forge handlers and text extraction
npm --prefix atlassian ci
npm --prefix atlassian test
```

Run backend checks from `server/`:

```bash
cd server
.venv/bin/python -m pytest

# Focused checks for the Atlassian bridge and requirement parser
.venv/bin/python -m pytest tests/test_atlassian.py
.venv/bin/python -m wireembedd.reqs
```

Forge manifest and permission validation: run `forge lint` from `atlassian/` with the Forge CLI configured. Live API tests require credentials and explicit opt-in through `FW_LIVE_TESTS=1`; some test groups also need external tools.

## Deployment

### Container

The root [`Containerfile`](Containerfile) packages the web interface, PCB worker, and Python API. It runs as an unprivileged user on port `8000`, with persistent storage at `/app/data`.

Each GitHub release publishes the image to GitHub Container Registry, so you can pull it instead of building:

```bash
docker pull ghcr.io/saimouli3/wireembedd:latest
docker tag ghcr.io/saimouli3/wireembedd:latest wireembedd
```

Or build it yourself:

```bash
docker build -f Containerfile -t wireembedd .
```

Then run it:

```bash
docker run --rm \
  -p 127.0.0.1:8000:8000 \
  --env-file .env \
  -e FW_PUBLIC_URL=http://localhost:8000 \
  -v wireembedd-data:/app/data \
  wireembedd
```

### HTTPS with Compose

Copy [`deploy/.env.template`](deploy/.env.template) to `deploy/.env`, set your domain and provider credentials, and run:

```bash
cd deploy
docker compose up -d --build
```

The [Compose configuration](deploy/compose.yaml) adds Caddy for HTTPS and supplies an OrcaSlicer download for Linux x86-64. Direct container builds omit the slicer unless `ORCA_APPIMAGE_URL` is supplied as a build argument. The [release workflow](.github/workflows/container.yml) builds and publishes the container image to GitHub Container Registry.

---

<p align="center">
  <strong>From the first requirement to the next revision.</strong><br />
  Circuit board · Printable enclosure · Firmware · Design evidence
</p>

## License

MIT. See [LICENSE](LICENSE).
