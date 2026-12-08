<p align="center">
  <img src="docs/assets/wireembedd-atlassian-banner.png" alt="WireEmbedd — From requirements to real-world design. Exploded hardware prototype with Jira, Confluence, and Rovo integrations, built with Atlassian Forge." width="100%" />
</p>

<h1 align="center">Hardware starts with a requirement.</h1>

<p align="center">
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

For example, a design with a **62 mm enclosure** would produce these results:

| Requirement | Original: maximum width 65 mm | Revised: maximum width 55 mm |
| :--- | :--- | :--- |
| Enclosure width | **Passed** · 62 mm ≤ 65 mm | **Failed · Stale** · 62 mm > 55 mm |
| Previous requirement | Current design basis | Preserved as “Was: Maximum width: 65 mm” |
| Next step | Continue reviewing the design | Generate a revised design |

Rewording a measurable requirement without changing its meaning keeps the result current. Human sign-offs belong to a specific design version; a new version needs a new verification.

**[Forge setup, permissions, and integration details →](atlassian/README.md)**

### Try the review loop

Create a Jira issue with a concrete design brief:

```text
Design a USB-C weather station with an OLED.
Maximum enclosure width: 65 mm
- USB connector must be accessible
- Firmware must compile
- Must be tested on physical hardware
```

1. Open the **WireEmbedd design** issue panel and optionally import a Confluence specification.
2. Select **Generate design** and follow the board, enclosure, and firmware progress.
3. Inspect the requirement-to-evidence table. Hardware testing stays **Awaiting verification** until a person signs it off.
4. Change the maximum width to **55 mm**. Inspect the outdated state and the new width verdict.
5. Select **Generate revised design**, then **Publish design report** to Confluence.
6. Open **Hardware designs** in the Jira project, or ask Rovo: **“What still needs review?”**

Generated dimensions and check results depend on the run. The 62 mm comparison above illustrates the review behavior.

## Inside the studio

<p align="center">
  <img src="docs/img/schematic.jpg" alt="WireEmbedd studio showing a weather-station schematic, AI engineering conversation, component properties, and design checks" width="100%" />
</p>

<p align="center"><sub>The browser workspace: an editable schematic, design conversation, and inspection panels.</sub></p>

<table>
  <tr>
    <th width="33%">Circuit board</th>
    <th width="33%">Enclosure</th>
    <th width="33%">Firmware</th>
  </tr>
  <tr>
    <td><img src="docs/img/board.jpg" alt="PCB editor with component placement and top and bottom copper traces" width="100%" /></td>
    <td><img src="docs/img/case.jpg" alt="Transparent 3D enclosure preview showing the board and display inside the case" width="100%" /></td>
    <td><img src="docs/img/firmware.jpg" alt="Weather-station firmware editor with a successful compilation check" width="100%" /></td>
  </tr>
  <tr>
    <td valign="top">Inspect placement, connections, and routing.</td>
    <td valign="top">Review the board fit and connector openings.</td>
    <td valign="top">Read, copy, and download the generated source.</td>
  </tr>
</table>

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

```bash
docker build -f Containerfile -t wireembedd .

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
